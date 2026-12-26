"""Owen y María (core/persona.py): quién se puede elegir, de quién es cada archivo de modelo, el nombre en los mensajes y en
las instrucciones, y que actualizar a uno no borre al otro. Sin QGIS ni Internet: python3 pruebas/asistentes_ml.py"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from owen.core import persona as P  # noqa: E402
from owen.core.prompts import build_system_prompt  # noqa: E402
from owen.installer.manager import Installer  # noqa: E402

ok = bad = 0
M = P.KNOWN["maria"]


def check(name, got, want):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", repr(got), "esperado", repr(want))


def entry(i, who=None):
    e = {"id": i, "name": i, "file": i + ".gguf", "url": "https://x/" + i, "sha256": "0" * 64}
    return dict(e, assistant=who) if who else e


today = {"catalog_version": 1, "default_model": "owen-v11", "runtime": {"tag": "b1", "assets": {}},
         "models": [entry("owen-v11"), entry("owen-v10")]}
both = dict(today, models=today["models"] + [entry("maria-v2", "maria"), entry("maria-v1", "maria")],
            assistants=[{"key": "maria", "model": "maria-v2"}])

# María sólo existe cuando su modelo está publicado
check("hoy sólo Owen", P.offered(today), {"owen": "owen-v11"})
check("con las dos", P.offered(both), {"owen": "owen-v11", "maria": "maria-v2"})
check("sin su modelo no", P.offered(dict(today, assistants=[{"key": "maria", "model": "maria-v2"}])), {"owen": "owen-v11"})
check("modelo de otro no", P.offered(dict(today, assistants=[{"key": "maria", "model": "owen-v10"}])), {"owen": "owen-v11"})
check("desconocido no", P.offered(dict(both, assistants=[{"key": "pepe", "model": "maria-v2"}])), {"owen": "owen-v11"})
check("lista dañada", P.offered(dict(both, assistants=["x", None])), {"owen": "owen-v11"})
with open(os.path.join(ROOT, "owen", "resources", "catalog.json"), encoding="utf-8") as fh:
    check("el catálogo del complemento no la ofrece", list(P.offered(json.load(fh))), ["owen"])

# de quién es cada archivo
check("archivo de Owen", P.owner(both, "owen-v10.gguf"), "owen")
check("archivo de María", P.owner(both, "maria-v1.gguf"), "maria")
check("a medias", P.owner(both, "maria-v2.gguf.part"), "maria")
check("ya no está en el catálogo", P.owner(today, "maria-4b-v0.gguf"), "maria")
check("otro cualquiera", P.owner(both, "qwen3.gguf"), "owen")

# cada quien borra sólo sus versiones anteriores
root = tempfile.mkdtemp()
cat = os.path.join(root, "catalog.json")
with open(cat, "w", encoding="utf-8") as fh:
    json.dump(both, fh)
inst = Installer(os.path.join(root, "owen"), cat)
os.makedirs(inst.models_dir)


def put(*names):
    for n in os.listdir(inst.models_dir):
        os.remove(os.path.join(inst.models_dir, n))
    for n in names:
        open(os.path.join(inst.models_dir, n), "w").close()


def have():
    return sorted(os.listdir(inst.models_dir))


put("owen-v11.gguf", "maria-v2.gguf")
check("conviven", inst.cleanup_old_models(), [])
check("siguen los dos", have(), ["maria-v2.gguf", "owen-v11.gguf"])
put("owen-v11.gguf", "owen-v10.gguf", "maria-v2.gguf", "maria-v1.gguf")
check("limpia lo viejo de cada uno", sorted(inst.cleanup_old_models()), ["maria-v1.gguf", "owen-v10.gguf"])
check("quedan los dos nuevos", have(), ["maria-v2.gguf", "owen-v11.gguf"])
put("owen-v11.gguf", "maria-v1.gguf")
check("actualizar a Owen no toca a María", inst.remove_others("owen-v11"), [])
check("Owen al día", inst.update_pending("owen"), False)
check("María tiene una nueva", inst.update_pending("maria"), True)
check("María está instalada", inst.has_assistant("maria"), True)
put("owen-v10.gguf", "maria-v2.gguf")
check("Owen tiene una nueva", inst.update_pending(), True)
put("maria-v2.gguf")
check("tener a María no es una actualización de Owen", inst.update_pending(), False)
put("owen-v11.gguf")
check("sin María", inst.has_assistant("maria"), False)
check("sin María no hay actualización", inst.update_pending("maria"), False)
check("oficial de cada quien", [inst.official_id(), inst.official_id("maria"), inst.official_id("nadie")],
      ["owen-v11", "maria-v2", "owen-v11"])

# el nombre en los mensajes: el complemento sigue siendo Owen
for text, want in (
        ("¡Listo! Owen ya funciona sin Internet.", "¡Listo! María ya funciona sin Internet."),
        ("El cerebro de Owen", "El cerebro de María"),
        ("<b>Owen</b>", "<b>María</b>"),
        ("Abrí el manual de Owen. También está en Configuración › Manual.",) * 2,
        ("esta versión de Owen (2.81)",) * 2,
        ("Está en D:/Owen/datos y en Owen_datos",) * 2,
        ("La capa «Owen» tiene 3 elementos",) * 2,
        ("Usa `Owen` así",) * 2):
    check("voz: " + text, P.voice(text, M), want)
check("Owen no cambia nada", P.voice("Owen", P.OWEN), "Owen")

# cuando le hablan por su nombre
for text, want in (
        ("María, descarga la carta F14B24", "descarga la carta F14B24"),
        ("maria descarga la carta F14B24", "descarga la carta F14B24"),
        ("oye María, ¿cuántas escuelas hay?", "¿cuántas escuelas hay?"),
        ("Hola María", "Hola"),
        ("hola maría pinta los ríos", "pinta los ríos"),
        ("María Cleofas es una isla",) * 2,
        ("Mariana, haz un mapa",) * 2,
        ("acércate a Santa María",) * 2,
        ("María Magdalena, Nayarit",) * 2):
    check("le hablan: " + text, P.without_call(text, M), want)
check("con Owen se queda", P.without_call("Owen, haz un mapa", P.OWEN), "Owen, haz un mapa")

# instrucciones del modelo
a, b = build_system_prompt("t", "c"), build_system_prompt("t", "c", name="María")
check("Owen, igual que siempre", a.startswith("Eres Owen, un asistente GIS"), True)
check("María sólo cambia el nombre", b, a.replace("Eres Owen,", "Eres María,", 1))

# publicar su modelo no sustituye al de Owen
gguf = os.path.join(root, "maria-v1.gguf")
open(gguf, "w").close()
make = [sys.executable, os.path.join(ROOT, "training", "make_catalog_entry.py"), gguf, "--assistant", "maria", "--id", "maria-v1",
        "--name", "María 4B v1"]
r = subprocess.run(make + ["--url", "https://x/maria-v1.gguf"], capture_output=True, text=True, encoding="utf-8")
check("entrada del catálogo", json.loads(r.stdout)["assistant"] if r.returncode == 0 else r.stderr, "maria")
r = subprocess.run(make + ["--url", "https://x/otro.gguf"], capture_output=True, text=True, encoding="utf-8")
check("nombre de archivo que se confunde", r.returncode != 0, True)

for who in P.KNOWN.values():
    if who.key != "owen":       # las capas del retrato animado
        folder = os.path.join(ROOT, "owen", "resources", os.path.dirname(who.logo))
        check("capas de " + who.name, [n for n in ("frente", "blanco", "iris", "piel", "ceja_i", "ceja_d", "luces")
                                       if not os.path.exists(os.path.join(folder, n + ".png"))], [])
    check("logo de " + who.name, os.path.exists(os.path.join(ROOT, "owen", "resources", who.logo)), True)
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
