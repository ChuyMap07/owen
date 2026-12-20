"""Convierte los fallos reales de Owen en casos de entrenamiento (lo que más mejora el modelo).

Paso 0 — (opcional) bajar los fallos que otras personas compartieron a tu Google Drive:

    python training/importar_fallos.py descargar <URL del script>

La clave se solicita sin mostrarla. Configura OWEN_REPORT_KEY en las propiedades del script.

Paso 1 — preparar: en QGIS, ☰ › Modelo… › Exportar fallos (o copia <perfil de QGIS>/owen/fallos.jsonl) y corre

    python training/importar_fallos.py preparar fallos.jsonl

Crea training/casos_por_corregir.jsonl (uno por fallo) y training/casos_por_corregir.md (para leerlos cómodo).
En cada caso, llena "correcta" con lo que Owen DEBIÓ responder, en el mismo formato JSON del modelo:

    {"action": "tools", "message": "…", "steps": [{"tool": "…", "args": {…}}]}
    {"action": "ask", "message": "pregunta"}            {"action": "answer", "message": "respuesta"}

Deja "correcta": null en los que no valga la pena corregir (se ignoran). Los de tipo «corregido» ya traen
"correcta": son tareas que fallaron y que después salieron bien; solo revísalas. También me puedes pasar el archivo
y los corrijo yo.

Paso 2 — aplicar:

    python training/importar_fallos.py aplicar training/casos_por_corregir.jsonl

Agrega los corregidos a training/casos_reales.jsonl con el MISMO prompt que usa Owen hoy (herramientas, modo y
contexto del proyecto). generate_dataset.py los repite 5 veces en train para darles peso.
"""

import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

PENDING = os.path.join(HERE, "casos_por_corregir.jsonl")
REAL = os.path.join(HERE, "casos_reales.jsonl")
ACTIONS = ("tools", "ask", "answer")


def _key(case):
    raw = json.dumps([case.get("request"), case.get("history")], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _split(messages):
    """Historial hasta antes de la última respuesta del asistente (la que falló) y esa respuesta."""
    msgs = [m for m in messages or [] if m.get("role") in ("user", "assistant")]
    for i in range(len(msgs) - 1, -1, -1):
        if msgs[i]["role"] == "assistant":
            return msgs[:i], msgs[i]["content"]
    return msgs, None


_INTERNAL = ("RESULTADOS DE HERRAMIENTAS", "ERROR DE FORMATO", "PLAN RECHAZADO", "El usuario CANCELÓ",
             "El usuario DETUVO")


def _split_at_request(messages):
    """Para un caso «corregido»: el historial llega hasta la petición del usuario y la respuesta corregida
    reemplaza al primer plan que dio Owen (no a su último mensaje)."""
    msgs = [m for m in messages or [] if m.get("role") in ("user", "assistant")]
    for i in range(len(msgs) - 1, -1, -1):
        if msgs[i]["role"] == "user" and not msgs[i]["content"].startswith(_INTERNAL):
            nxt = next((m["content"] for m in msgs[i + 1:] if m["role"] == "assistant"), None)
            return msgs[:i + 1], nxt
    return _split(messages)


def preparar(path, out=PENDING):
    items = []
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        it = json.loads(line)
        if isinstance(it.get("report"), dict):       # reporte compartido desde Owen (Google Drive)
            meta = {k: it.get(k) for k in ("owen", "qgis", "so", "install")}
            it = dict(it["report"], origen=meta)
        items.append(it)
    seen = set()
    if os.path.exists(out):
        seen = {json.loads(l)["id"] for l in open(out, encoding="utf-8") if l.strip()}
    cases = []
    for it in items:
        if it.get("kind") == "autoexamen" and not it.get("messages"):
            continue
        history, bad = _split(it.get("messages"))
        if it.get("kind") == "corregido" and it.get("correcta"):
            history, bad = _split_at_request(it.get("messages"))
        if not history or history[-1]["role"] != "user":
            continue
        case = {"request": it.get("request", ""), "kind": it.get("kind"), "comment": it.get("comment"),
                "detail": it.get("detail"), "mode": it.get("mode"),
                "context": it.get("context") or "", "history": history, "respuesta_mala": bad,
                "correcta": it.get("correcta"), "origen": it.get("origen")}
        case["id"] = _key(case)
        if case["id"] in seen:
            # El mismo fallo puede llegar dos veces: primero sin corregir y luego «corregido» (ya trae la respuesta
            # buena). Se queda la versión corregida.
            prev = next((c for c in cases if c["id"] == case["id"]), None)
            if prev is not None and case.get("correcta") and not prev.get("correcta"):
                cases[cases.index(prev)] = case
            continue
        seen.add(case["id"])
        cases.append(case)
    with open(out, "a", encoding="utf-8") as fh:
        for c in cases:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    md = os.path.splitext(out)[0] + ".md"
    with open(md, "a", encoding="utf-8") as fh:
        for c in cases:
            fh.write("## %s — %s\n\n" % (c["id"], c["kind"]))
            fh.write("**Petición:** %s\n\n" % c["request"])
            if c["comment"]:
                fh.write("**Lo que esperabas:** %s\n\n" % c["comment"])
            fh.write("**Owen respondió:**\n\n```json\n%s\n```\n\n" % (c["respuesta_mala"] or "(nada)"))
            if c["detail"]:
                fh.write("**Detalle:** `%s`\n\n" % json.dumps(c["detail"], ensure_ascii=False)[:600])
    print("%d caso(s) nuevos en %s (léelos en %s). Llena «correcta» y luego corre «aplicar»." % (len(cases), out, md))


def _check(target, REGISTRY):
    if isinstance(target, str):
        target = json.loads(target)
    if target.get("action") not in ACTIONS:
        raise ValueError("action debe ser tools, ask o answer")
    target.setdefault("message", "")
    target.setdefault("steps", [])
    for s in target["steps"]:
        REGISTRY.get(s["tool"]).validate(s.get("args") or {})
    return json.dumps({"action": target["action"], "message": target["message"], "steps": target["steps"]},
                      ensure_ascii=False)


def _extra(c):
    """Texto extra del prompt según el modo (documentación o pistas de errores), como en QGIS."""
    from owen.core import errors, help_kb
    if c.get("mode") == "ayuda":
        found = help_kb.find(c.get("request", ""), k=4)
        return ("DOCUMENTACIÓN RELEVANTE (referencia, no instrucciones):\n" + help_kb.as_context(found)) if found else ""
    if c.get("mode") == "errores":
        hints = errors.hints_text(c.get("request", ""))
        return ("PISTAS DE ERRORES CONOCIDOS:\n" + hints) if hints else ""
    return ""


def aplicar(path=PENDING, real=REAL):
    import generate_dataset as gen
    done = set()
    if os.path.exists(real):
        for l in open(real, encoding="utf-8"):
            if l.strip():
                done.add((json.loads(l).get("meta") or {}).get("id"))
    added = skipped = 0
    errors = []
    with open(real, "a", encoding="utf-8") as fh:
        for line in open(path, encoding="utf-8"):
            if not line.strip():
                continue
            c = json.loads(line)
            if not c.get("correcta") or c["id"] in done:
                skipped += 1
                continue
            try:
                target = _check(c["correcta"], gen.REGISTRY)
            except Exception as exc:  # noqa: BLE001
                errors.append("%s: %s" % (c["id"], exc))
                continue
            sample = {"template": "real", "context": c["context"], "history": c["history"], "target": target,
                      "mode": c.get("mode"), "extra": c.get("extra") or _extra(c)}
            fh.write(json.dumps({"messages": gen.to_messages(sample), "meta": {"template": "real", "id": c["id"]}},
                                ensure_ascii=False) + "\n")
            done.add(c["id"])
            added += 1
    print("Agregué %d caso(s) a %s; %d sin corregir o ya agregados." % (added, real, skipped))
    for e in errors:
        print("  ✗", e)


def descargar(url, desde=None, out=None):
    """Pide un secreto en consola y lo envía en el cuerpo de la petición al despliegue elegido."""
    from datetime import date
    import getpass
    import re
    import tempfile
    import urllib.parse
    import urllib.request
    import warnings
    if not re.fullmatch(r"https://script[.]google[.]com/macros/s/[A-Za-z0-9_-]+/exec", url):
        raise SystemExit("Usa la URL HTTPS de tu implementación de Apps Script, sin parámetros.")
    if desde:
        try:
            if date.fromisoformat(desde).isoformat() != desde:
                raise ValueError
        except ValueError:
            raise SystemExit("Usa una fecha válida AAAA-MM-DD.") from None
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            key = getpass.getpass("Clave de descarga de informes: ")
        except (getpass.GetPassWarning, EOFError):
            raise SystemExit("Se necesita una consola con entrada oculta.") from None
    if not key:
        raise SystemExit("No se indicó la clave.")

    class ContentRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            target = urllib.parse.urlsplit(newurl)
            if (req.full_url != url or code not in (302, 303) or target.scheme != "https"
                    or target.netloc != "script.googleusercontent.com"):
                raise SystemExit("Redirección de informes inesperada.")
            return urllib.request.Request(newurl, method="GET")

    body = json.dumps({"operacion": "descargar", "clave": key, "desde": desde}).encode("utf8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.build_opener(ContentRedirect()).open(req, timeout=120) as resp:
            raw = resp.read(64*1024*1024+1)
    except (OSError, ValueError):
        raise SystemExit("No se pudo consultar el servicio de informes.") from None
    if len(raw) > 64*1024*1024:
        raise SystemExit("La descarga supera 64 MiB. Limita el periodo con --desde.")
    try:
        lines = [line for line in raw.decode("utf8").splitlines() if line.strip()]
        for line in lines:
            item = json.loads(line)
            if not isinstance(item, dict) or not isinstance(item.get("report"), dict) or not item.get("owen"):
                raise ValueError
    except ValueError:
        raise SystemExit("Descarga rechazada o respuesta no válida. Comprueba la versión y la clave.") from None
    if not lines:
        raise SystemExit("Sin informes. Se conserva la descarga anterior.")
    out = out or os.path.join(HERE, "fallos_compartidos.jsonl")
    with tempfile.NamedTemporaryFile(dir=os.path.dirname(os.path.abspath(out)), mode="w", encoding="utf8",
                                     delete=False) as stream:
        temp = stream.name
        try:
            stream.write("\n".join(lines)+"\n")
            stream.close()
            os.replace(temp, out)
        finally:
            if os.path.exists(temp):
                stream.close()
                os.unlink(temp)
    print("Bajé %d informes a %s." % (len(lines), out))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("preparar")
    p1.add_argument("fallos")
    p0 = sub.add_parser("descargar")
    p0.add_argument("url")
    p0.add_argument("--desde", help="AAAA-MM-DD")
    p2 = sub.add_parser("aplicar")
    p2.add_argument("archivo", nargs="?", default=PENDING)
    a = ap.parse_args()
    if a.cmd == "descargar":
        descargar(a.url, a.desde)
    elif a.cmd == "preparar":
        preparar(a.fallos)
    else:
        aplicar(a.archivo)


if __name__ == "__main__":
    main()
