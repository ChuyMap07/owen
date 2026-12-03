# Notas que Owen recuerda en es/en/pt/fr: «recuerda que…» guarda el texto original; listar y borrar.
import os as _o, sys as _s; _d=_o.path.dirname(_o.path.abspath(__file__)); _s.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
CASES = [
 ("es", "recuerda que trabajo en EPSG:6372", "remember_note", "trabajo en EPSG:6372"),
 ("es", "Owen, anota que mis mapas van en tamaño carta", "remember_note", "mis mapas van en tamaño carta"),
 ("es", "¿qué notas tienes?", "list_notes", None),
 ("es", "olvida la nota del EPSG", "forget_note", "epsg"),
 ("es", "borra todas las notas", "forget_note", "todas"),
 ("en", "remember that I work in EPSG:6372", "remember_note", "I work in EPSG:6372"),
 ("en", "what notes do you have?", "list_notes", None),
 ("en", "forget the note about EPSG", "forget_note", "epsg"),
 ("pt", "lembre que eu trabalho em EPSG:6372", "remember_note", "eu trabalho em EPSG:6372"),
 ("pt", "que notas você tem?", "list_notes", None),
 ("pt", "apague todas as notas", "forget_note", "todas"),
 ("fr", "souviens-toi que je travaille en EPSG:6372", "remember_note", "je travaille en EPSG:6372"),
 ("fr", "quelles notes as-tu ?", "list_notes", None),
 ("fr", "oublie la note sur EPSG", "forget_note", "epsg"),
 ("es", "recuerda el último paso que hiciste", None, None),
 ("es", "toma nota de que exporto en GeoPackage", "remember_note", "exporto en GeoPackage"),
]
ok = 0
for lang, t, tool, arg in CASES:
    sp = t if lang == "es" else to_spanish(t, lang, CTX)
    r = parse_intent(sp, CTX)
    steps = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    got = steps[0] if steps else None
    if tool is None:
        good = got is None or got["tool"] != "remember_note"
    else:
        good = got is not None and got["tool"] == tool and (arg is None or got["args"].get("text", "").lower() == arg.lower())
    ok += good
    print("OK" if good else "XX", lang, "|", t, "->", got or r)
print(ok, "/", len(CASES))
