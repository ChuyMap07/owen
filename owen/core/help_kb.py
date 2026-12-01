"""Ayuda de QGIS para el modo Ayuda: búsqueda por palabras (con raíces en español) en la ayuda incluida
(resources/ayuda_qgis.json) y en la ayuda de los algoritmos de Processing. Puro salvo `processing_docs`.
"""

import json
import math
import os
import re

from .text import normalize

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_STOP = set("de la el los las un una unos unas y o en a con por para que como se mi mis tu su sus del al es "
            "lo le les me hay hacer hago puedo quiero necesito cual cuales donde cuando qgis capa capas mapa mapas "
            "map uso usar uso basado agrego agregar creo crear configuro configurar the and for with "
            "you your can this that are from".split())
_CACHE = {}


def _stem(w):
    for suf in ("aciones", "acion", "amiento", "mente", "ndo", "ar", "er", "ir", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            w = w[:-len(suf)]
            break
    if len(w) > 4 and w[-1] in "aeo":   # georreferencio / georreferenciar / georreferencia
        w = w[:-1]
    return w


def tokens(text):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", normalize(text or "")) if w not in _STOP and len(w) > 1]


def local_docs():
    if "local" not in _CACHE:
        try:
            with open(os.path.join(_HERE, "resources", "ayuda_qgis.json"), encoding="utf-8") as fh:
                _CACHE["local"] = json.load(fh)
        except (OSError, ValueError):
            _CACHE["local"] = []
    return _CACHE["local"]


def processing_docs():
    """Ayuda de los algoritmos instalados (nombre, grupo y descripción corta). Requiere QGIS."""
    if "proc" in _CACHE:
        return _CACHE["proc"]
    docs = []
    try:
        from qgis.core import QgsApplication
        for alg in QgsApplication.processingRegistry().algorithms():
            try:
                helptext = re.sub(r"<[^>]+>", " ", alg.shortHelpString() or "")
            except Exception:  # noqa: BLE001
                helptext = ""
            docs.append({"title": "%s (%s)" % (alg.displayName(), alg.id()),
                         "keywords": "%s %s %s" % (alg.group() or "", " ".join(alg.tags() or []), alg.id()),
                         "text": ("Caja de herramientas de Processing › %s › %s. %s"
                                  % (alg.group() or "", alg.displayName(), helptext.strip()))[:900],
                         "url": "", "alg": alg.id()})
    except Exception:  # noqa: BLE001 - fuera de QGIS
        pass
    _CACHE["proc"] = docs
    return docs


def manual():
    """Manual de usuario de QGIS (inglés, con menús en español) y diccionario español->inglés."""
    if "manual" not in _CACHE:
        import gzip
        try:
            with gzip.open(os.path.join(_HERE, "resources", "manual_qgis.json.gz"), "rt", encoding="utf-8") as fh:
                data = json.load(fh)
            for c in data["chunks"]:
                c.setdefault("keywords", c.get("page", ""))
            _CACHE["manual"] = (data["chunks"], data.get("es_en", {}))
        except (OSError, ValueError, KeyError):
            _CACHE["manual"] = ([], {})
    return _CACHE["manual"]


def english_query(query):
    """Pregunta en español + su traducción palabra por palabra al inglés (para buscar en el manual)."""
    _chunks, dic = manual()
    words = re.findall(r"[a-z0-9]+", normalize(query or ""))
    extra = []
    for i, w in enumerate(words):
        two = " ".join(words[i:i + 2])
        for key in (two, w):
            if key in dic:
                extra += dic[key]
                break
    return (query or "") + " " + " ".join(extra)


def search(query, docs, k=4, min_rel=0.0):
    """BM25 sencillo sobre título (x3), palabras clave (x2) y texto."""
    q = tokens(query)
    if not q or not docs:
        return []
    key = id(docs)
    idx = _CACHE.setdefault("idx", {})
    if key not in idx:
        index = []
        df = {}
        for d in docs:
            toks = tokens(d.get("title", "")) * 3 + tokens(d.get("keywords", "")) * 2 + tokens(d.get("text", ""))
            tf = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            index.append((tf, len(toks)))
            for t in tf:
                df[t] = df.get(t, 0) + 1
        avg = sum(n for _tf, n in index) / max(1, len(index))
        idx[key] = (index, df, avg)
    index, df, avg = idx[key]
    n = len(docs)
    scored = []
    for d, (tf, length) in zip(docs, index):
        s = 0.0
        for t in set(q):
            f = tf.get(t)
            if not f:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * length / avg))
        if s > 0:
            scored.append((s, d))
    scored.sort(key=lambda x: -x[0])
    if min_rel == "scores":
        return scored[:k]
    if scored and min_rel:
        top = scored[0][0]
        scored = [(sc, d) for sc, d in scored if sc >= min_rel * top]
    return [d for _s, d in scored[:k]]


def curated_answer(query):
    """Respuesta directa (sin modelo, al instante) si la duda coincide claramente con una entrada de la ayuda
    curada en español; None si no hay una coincidencia clara."""
    scored = search(query, local_docs(), 2, min_rel="scores")
    if not scored:
        return None
    top = scored[0][0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    if not ((top >= 9 and top - second >= 2.5) or (top >= 6 and second < 0.6 * top) or
            (top >= 4.5 and second < 0.6 * top)):
        return None
    d = scored[0][1]
    msg = "**%s**\n\n%s" % (d["title"], d["text"])
    if d.get("url"):
        msg += "\n\n[Ayuda de QGIS](%s)" % d["url"]
    return msg


def find(query, k=4, with_processing=True, with_manual=True):
    """Lo más relevante de la ayuda incluida, del manual de QGIS y de los algoritmos."""
    local = search(query, local_docs(), k, min_rel=0.6)
    man = []
    if with_manual:
        chunks, _dic = manual()
        man = search(english_query(query), [c for c in chunks if not c.get("alg")], 3)
    proc = search(query, processing_docs(), 2) if with_processing else []
    seen, out = set(), []
    for d in local[:3] + man + proc + local[3:]:
        key = (d["title"], d.get("text", "")[:40])
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out[:k + 3]


def as_context(docs, limit=4200):
    parts = []
    for d in docs:
        title = d["title"] if d.get("page") in (None, d["title"]) else "%s › %s" % (d["page"], d["title"])
        note = " (manual de QGIS, en inglés: responde en el idioma del usuario)" if "page" in d else ""
        parts.append("### %s%s\n%s%s" % (title, note, d["text"][:1100],
                                         ("\n(Ayuda: %s)" % d["url"]) if d.get("url") else ""))
    text = "\n\n".join(parts)
    return text[:limit]


def answer(query):
    """Respuesta sin modelo: la entrada más parecida de la ayuda, o None."""
    local = search(query, local_docs(), 2)
    docs = local or find(query, k=2)
    if not docs:
        return None
    d = docs[0]
    if "page" in d:   # del manual (en inglés)
        msg = ("**%s › %s** (del manual de QGIS; sin el modelo local no puedo traducirlo)\n\n%s"
               % (d["page"], d["title"], d["text"][:1500]))
    else:
        msg = "**%s**\n\n%s" % (d["title"], d["text"])
    if d.get("url"):
        msg += "\n\n[Ayuda de QGIS](%s)" % d["url"]
    if len(docs) > 1:
        msg += "\n\nTambién te puede servir: %s" % docs[1]["title"]
    return msg
