"""Aviso «Actualiza el complemento» (C3, 2.37.0) sin QGIS: versiones, catálogo, herramienta desconocida vs. error de
dedo y lo que hace el agente. Correr desde la raíz: python3 pruebas/actualizar_ml.py"""
import json
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import plugin_update as U
from owen.core.agent import ERROR, RETRY, Agent
from owen.core.i18n import translate_text

ok = bad = 0


def check(name, got, want):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


check("versión de metadata", U.version() == open("owen/metadata.txt").read().split("version=")[1].split()[0], True)
check("más vieja", U.older("2.36.0", "2.37.0"), True)
check("igual", U.older("2.37.0", "2.37"), False)
check("10 > 9", U.older("2.10.0", "2.9.5"), False)
check("sin dato", U.older("", "3.0.0"), False)
cat = {"min_plugin": "2.31.0", "models": [{"id": "owen-1.7b", "min_plugin": "2.37.0"}, {"id": "otro", "min_plugin": "9.0"}]}
check("requerida del modelo", U.required(cat, "owen-1.7b"), "2.37.0")
check("requerida general", U.required({"min_plugin": "2.31.0", "models": [{"id": "x"}]}, "x"), "2.31.0")
check("sin requisito", U.required({"models": [{"id": "x"}]}, "x"), "")
check("aviso del catálogo", "2.37.0" in U.catalog_notice("2.36.0", "2.37.0"), True)
check("sin aviso", U.catalog_notice("2.37.0", "2.37.0"), "")
known = {"download_conabio", "download_land_use", "add_layer", "buffer_layer"}
check("nueva", U.looks_new("download_glaciers", known), True)
check("error de dedo", U.looks_new("download_conabi", known), False)
check("conocida", U.looks_new("add_layer", known), False)
check("no parece herramienta", U.looks_new("Haz un buffer", known), False)

out = json.dumps({"action": "tools", "message": "", "steps": [{"tool": "download_glaciers", "args": {}}]})
typo = json.dumps({"action": "tools", "message": "", "steps": [{"tool": "buffer_layr", "args": {}}]})


def agent(have="2.36.0", need=""):
    a = Agent(known, lambda t: "read", "")
    a.plugin_version, a.min_plugin = have, need
    a.messages = [{"role": "user", "content": "baja los glaciares"}]
    return a


a = agent(need="2.37.0")
d = a.on_model_output(out)
check("modelo más nuevo: aviso al primer intento", (d.kind, "Actualiza el complemento" in d.message), (ERROR, True))
check("menciona la versión", "2.37.0" in d.message and "download_glaciers" in d.message, True)
a = agent()
kinds = [a.on_model_output(out).kind for _ in range(3)]
check("sin requisito: reintenta y luego avisa", kinds, [RETRY, RETRY, ERROR])
a = agent()
for _ in range(3):
    d = a.on_model_output(out)
check("mensaje final", "Actualiza el complemento" in d.message, True)
a = agent(need="2.37.0")
d = a.on_model_output(typo)
check("error de dedo: reintenta", d.kind, RETRY)
for _ in range(2):
    d = a.on_model_output(typo)
check("error de dedo: mensaje de siempre", "Actualiza el complemento" in d.message, False)

for code in ("en", "pt", "fr"):
    t = translate_text(U.unknown_tool_notice("download_glaciers", "2.36.0", "2.37.0"), code)
    check("traducido " + code, "Actualiza" not in t and "download_glaciers" in t and "2.37.0" in t, True)
    t = translate_text(U.catalog_notice("2.36.0", "2.37.0"), code)
    check("catálogo traducido " + code, "necesita" not in t and "2.37.0" in t, True)

print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
