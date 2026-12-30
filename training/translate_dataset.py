"""Hace multilingüe el conjunto de entrenamiento: traduce una parte de las conversaciones (lo que escribe el
usuario y el campo "message" de Owen) al inglés, portugués y francés con un traductor local (M2M100 1.2B, licencia
MIT) y les añade la instrucción de idioma que Owen pone en el prompt cuando el usuario no escribe en español.

No se traducen: nombres de herramientas, argumentos, nombres de capas y campos (entre comillas), rutas, códigos
EPSG, URLs, código ni los resultados de herramientas (en Owen siempre llegan en español).

Uso (en Colab, con GPU, después de generate_dataset.py):
    python training/translate_dataset.py --fraction 0.35
Escribe las conversaciones traducidas como filas nuevas (las originales en español se conservan).
"""

import argparse
import hashlib
import json
import os
import random
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
MODEL = "facebook/m2m100_1.2B"
LANGS = (("en", 0.45), ("pt", 0.30), ("fr", 0.25))

# Debe coincidir con owen/core/i18n.reply_line (no se importa para no depender de QGIS).
_PROMPT_NAME = {"en": "inglés (English)", "pt": "portugués (Português)", "fr": "francés (Français)"}


def reply_line(code):
    return ("IDIOMA DE RESPUESTA: el usuario escribe en %s. Escribe en %s el campo \"message\" (y las preguntas). "
            "Los nombres de herramientas, capas, campos e ids no se traducen." % (_PROMPT_NAME[code], _PROMPT_NAME[code]))


# Mensajes de "usuario" que en realidad genera Owen: no se traducen.
_INTERNAL = ("RESULTADOS DE HERRAMIENTAS", "ERROR DE FORMATO", "PLAN RECHAZADO", "Bien. Ahora sigue tu plan",
             "DOCUMENTACIÓN RELEVANTE", "PISTAS DE ERRORES")

# Lo que se protege con marcadores antes de traducir.
_PROTECT = re.compile(
    r"```.*?```"                                  # bloques de código
    r"|`[^`\n]+`"                                 # código en línea
    r"|\]\([^)\s]+\)"                             # destino de enlaces markdown
    r"|https?://\S+"                              # URLs
    r"|'[^'\n]{1,80}'|«[^»\n]{1,80}»|\"[^\"\n]{1,80}\""   # nombres entre comillas
    r"|[A-Za-z]:[\\/][^\s,;)]+|(?:/[\w.\-]+){2,}"  # rutas
    r"|\b(?:EPSG|ESRI):\d+\b"                     # códigos de SRC
    r"|\b[a-z]+(?:_[a-z0-9]+)+\b"                 # nombres_de_herramientas y campos con guion bajo
    r"|\b[a-z]+:[a-z]\w+\b"                       # ids de algoritmos (native:buffer)
    r"|\[\[\w+\]\]|\{\w+\}",                      # plantillas
    re.S)


_LAYER = re.compile(r"^(?:- |Capa activa: )(.+?) \[id=", re.M)
_FIELDS = re.compile(r"campos: (.+)$", re.M)


def project_names(system):
    """Nombres de capas y campos del proyecto (del prompt) para no traducirlos aunque vayan sin comillas."""
    names = set(_LAYER.findall(system))
    for line in _FIELDS.findall(system):
        names.update(f.split(":")[0].strip() for f in line.split(", ") if ":" in f)
    names = {n for n in names if len(n) >= 3}
    if not names:
        return None
    alt = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.compile(r"(?<![\w])(?:%s)(?![\w])" % alt, re.I)


def mask(text, names=None):
    found = []

    def keep(m):
        found.append(m.group(0))
        return "ZQ%dQZ" % (len(found) - 1)
    text = _PROTECT.sub(keep, text)
    if names is not None:
        text = names.sub(keep, text)
    return text, found


def unmask(text, found):
    for i, value in enumerate(found):
        token = "ZQ%dQZ" % i
        if text.count(token) != 1:
            return None
        text = text.replace(token, value)
    return text if "ZQ" not in text else None


class Translator:
    def __init__(self, batch=24, device=None):
        import torch
        from transformers import M2M100ForConditionalGeneration, M2M100Tokenizer
        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = M2M100Tokenizer.from_pretrained(MODEL)
        self.tok.src_lang = "es"
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        self.model = M2M100ForConditionalGeneration.from_pretrained(MODEL, torch_dtype=dtype).to(self.device).eval()
        big = self.device == "cuda" and torch.cuda.get_device_properties(0).total_memory > 38e9
        if big:
            batch = max(batch, 96)   # A100/G4: lotes más grandes
        self.batch = batch
        self.beams = 3 if big else 1   # en T4/L4 la búsqueda simple es ~2.5× más rápida
        self.cache = {}

    def lines(self, lines, code):
        todo = sorted({l for l in lines if (l, code) not in self.cache}, key=len)
        for i in range(0, len(todo), self.batch):
            chunk = todo[i:i + self.batch]
            enc = self.tok(chunk, return_tensors="pt", padding=True, truncation=True, max_length=400).to(self.device)
            with self.torch.no_grad():
                out = self.model.generate(**enc, forced_bos_token_id=self.tok.get_lang_id(code),
                                          max_new_tokens=420, num_beams=self.beams)
            for src, dst in zip(chunk, self.tok.batch_decode(out, skip_special_tokens=True)):
                self.cache[(src, code)] = dst
        return [self.cache[(l, code)] for l in lines]


_WORDS = re.compile(r"[A-Za-zÁÉÍÓÚÑáéíóúñü]{3,}")


def _translatable(line):
    return len(_WORDS.findall(line)) >= 1


def translate_text(tr, text, code, names=None):
    """Traduce `text` línea por línea respetando el markdown; None si algún marcador se perdió."""
    rows = text.split("\n")
    jobs = []
    for i, row in enumerate(rows):
        lead = re.match(r"^\s*(?:[-*•]\s+|\d+[.)]\s+|#+\s+|>\s*)?", row).group(0)
        body = row[len(lead):]
        masked, found = mask(body, names)
        if _translatable(re.sub(r"ZQ\d+QZ", "", masked)):
            jobs.append((i, lead, masked, found))
    if not jobs:
        return text
    outs = tr.lines([j[2] for j in jobs], code)
    for (i, lead, _masked, found), out in zip(jobs, outs):
        back = unmask(out, found)
        if back is None:
            return None
        rows[i] = lead + back
    return "\n".join(rows)


def _texts(row):
    """Textos que se traducirían de una conversación (para pedirlos todos juntos al traductor)."""
    for m in row["messages"]:
        if m["role"] == "user" and isinstance(m["content"], str) and not m["content"].startswith(_INTERNAL):
            yield m["content"].partition("\n[Imagen adjunta")[0]
        elif m["role"] == "assistant":
            try:
                msg = json.loads(m["content"]).get("message")
            except (ValueError, AttributeError):
                msg = None
            if msg:
                yield msg


def prefetch(tr, batch):
    """Traduce de una vez todas las líneas de varias conversaciones (la GPU trabaja con lotes llenos)."""
    by_lang = {}
    for row, code in batch:
        system = next((m["content"] for m in row["messages"] if m["role"] == "system"), "")
        names = project_names(system)
        for text in _texts(row):
            for line in text.split("\n"):
                lead = re.match(r"^\s*(?:[-*•]\s+|\d+[.)]\s+|#+\s+|>\s*)?", line).group(0)
                masked, _found = mask(line[len(lead):], names)
                if _translatable(re.sub(r"ZQ\d+QZ", "", masked)):
                    by_lang.setdefault(code, []).append(masked)
    for code, lines in by_lang.items():
        tr.lines(lines, code)


def translate_conversation(tr, row, code):
    msgs = []
    system = next((m["content"] for m in row["messages"] if m["role"] == "system"), "")
    names = project_names(system)
    for m in row["messages"]:
        m = dict(m)
        if m["role"] == "system":
            m["content"] = m["content"] + "\n\n" + reply_line(code)
        elif m["role"] == "user" and isinstance(m["content"], str) and not m["content"].startswith(_INTERNAL):
            head, sep, tail = m["content"].partition("\n[Imagen adjunta")   # la nota de la imagen queda igual
            out = translate_text(tr, head, code, names)
            if out is None:
                return None
            m["content"] = out + sep + tail
        elif m["role"] == "assistant":
            try:
                data = json.loads(m["content"])
            except ValueError:
                return None
            if data.get("message"):
                out = translate_text(tr, data["message"], code, names)
                if out is None:
                    return None
                data["message"] = out
            m["content"] = json.dumps(data, ensure_ascii=False)
        msgs.append(m)
    meta = dict(row.get("meta") or {})
    meta["lang"] = code
    meta["traducida"] = True
    return {"messages": msgs, "meta": meta}


def pick_lang(rng):
    x, acc = rng.random(), 0.0
    for code, w in LANGS:
        acc += w
        if x < acc:
            return code
    return LANGS[-1][0]


def plan(path, fraction, rng):
    """Qué conversaciones se traducen y a qué idioma (fijo con la semilla, para poder retomar)."""
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    # La reserva se repone en el idioma original al verificar los datos.
    rows = [r for r in rows if (r.get("meta") or {}).get("lang") in (None, "es")
            and not (r.get("meta") or {}).get("template", "").startswith("examen")]
    selected = []
    for row in rows:
        if rng.random() < fraction:
            lang = pick_lang(rng)
            # Si cambia el orden o se omite una fila, un índice ya no identifica la traducción.
            key = hashlib.sha256(json.dumps([lang, row], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            selected.append((key, row, lang))
    return selected


def load_cache(path):
    done = {}
    if path and os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                row = json.loads(line)
            except ValueError:
                continue          # última línea a medias si la sesión se cortó
            done[(row.get("split"), row.get("idx"))] = row
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fraction", type=float, default=0.35, help="parte de las conversaciones que se traduce")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--cache", help="archivo .jsonl donde se va guardando lo traducido (p. ej. en Drive); "
                                    "si la sesión se corta, se retoma desde ahí")
    ap.add_argument("--limit", type=int, help="sólo para probar: máximo de conversaciones por archivo")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    splits = (("train", args.fraction), ("val", args.fraction), ("test", args.fraction * 0.7))
    plans = {name: plan(os.path.join(DATA, name + ".jsonl"), frac, rng) for name, frac in splits}
    if args.limit:
        plans = {k: v[:args.limit] for k, v in plans.items()}
    cache = load_cache(args.cache)
    pending = sum(1 for name, items in plans.items() for i, _r, _c in items if (name, i) not in cache)
    print("Por traducir: %d conversaciones (ya guardadas: %d)" % (pending, len(cache)), flush=True)

    if pending:
        tr = Translator()
        out = open(args.cache, "a", encoding="utf-8") if args.cache else None
        n = 0
        for name, items in plans.items():
            todo = [(i, row, code) for i, row, code in items if (name, i) not in cache]
            for k in range(0, len(todo), 32):
                prefetch(tr, [(row, code) for _i, row, code in todo[k:k + 32]])
                for i, row, code in todo[k:k + 32]:
                    res = translate_conversation(tr, row, code)
                    rec = dict(res or {}, split=name, idx=i, lost=res is None)
                    cache[(name, i)] = rec
                    if out:
                        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        out.flush()
                    n += 1
                    if n % 50 == 0:
                        print("  %d / %d" % (n, pending), flush=True)
                tr.cache.clear()
        if out:
            out.close()

    for name, items in plans.items():
        path = os.path.join(DATA, name + ".jsonl")
        rows, lost = [], 0
        for i, _row, _code in items:
            rec = cache.get((name, i))
            if not rec or rec.get("lost"):
                lost += 1
                continue
            rows.append({"messages": rec["messages"], "meta": rec["meta"]})
        # Fuera sólo las traducciones de una vuelta anterior: las escritas a mano en otro idioma se quedan.
        base = [l for l in open(path, encoding="utf-8")
                if l.strip() and not (json.loads(l).get("meta") or {}).get("traducida")]
        mixed = base + [json.dumps(r, ensure_ascii=False) + "\n" for r in rows]
        random.Random(args.seed).shuffle(mixed)
        with open(path, "w", encoding="utf-8") as fh:
            fh.writelines(mixed)
        counts = {}
        for r in rows:
            counts[r["meta"]["lang"]] = counts.get(r["meta"]["lang"], 0) + 1
        print("%s.jsonl: %d originales + %s traducidas (descartadas por perder nombres: %d)" % (name, len(base), counts, lost))


if __name__ == "__main__":
    main()
