"""Modelos y temporales fuera del disco del sistema (2.49.1): el instalador lee la carpeta de siempre
(<perfil>/owen/models) y la nueva (<descargas>/Owen_datos/modelos), instala en la nueva y pasa los modelos
sin cortar el que está en uso. Sin QGIS ni Internet: python3 pruebas/modelos_carpeta_ml.py"""
import json
import os
import sys
import tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.installer.manager import Installer

ok = bad = 0


def check(name, got, want):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


root = tempfile.mkdtemp()
data, heavy = os.path.join(root, "perfil", "owen"), os.path.join(root, "D", "Owen_datos", "modelos")
os.makedirs(os.path.join(data, "models"))
cat = os.path.join(root, "catalog.json")
json.dump({"catalog_version": 1, "default_model": "owen-v10", "runtime": {"tag": "b1", "assets": {}},
           "models": [{"id": "owen-v10", "name": "v10", "file": "owen-v10.gguf", "url": "https://x/v10.gguf",
                       "sha256": "0" * 64},
                      {"id": "owen-v9", "name": "v9", "file": "owen-v9.gguf", "url": "https://x/v9.gguf",
                       "sha256": "0" * 64}]}, open(cat, "w"))
old = os.path.join(data, "models", "owen-v10.gguf")
open(old, "wb").write(b"m" * 1000)

same = Installer(data, cat)
check("sin carpeta nueva = la de siempre", same.models_dir, os.path.join(data, "models"))
check("move_models sin carpeta nueva no hace nada", same.move_models(), ([], 0))

inst = Installer(data, cat, models_dir=heavy)
check("lee el modelo de la carpeta vieja", inst.model_path("owen-v10"), old)
check("instalado", inst.model_installed("owen-v10"), True)
check("uno nuevo iría a la carpeta nueva", inst.model_path("owen-v9"), os.path.join(heavy, "owen-v9.gguf"))
check("no hay otros", inst.installed_others(), [])
moved, freed = inst.move_models()
check("movido", moved, ["owen-v10.gguf"])
check("liberado", freed, 1000)
check("ya no está en la vieja", os.path.exists(old), False)
check("ahora lo lee de la nueva", inst.model_path("owen-v10"), os.path.join(heavy, "owen-v10.gguf"))
check("tamaño igual", os.path.getsize(os.path.join(heavy, "owen-v10.gguf")), 1000)
check("sin .moving", [n for n in os.listdir(heavy) if n.endswith(".moving")], [])
check("segunda vez nada", inst.move_models(), ([], 0))

# copia vieja que quedó (Windows no dejó borrarla): se borra la siguiente vez; la nueva manda
open(old, "wb").write(b"m" * 1000)
check("con las dos, la nueva manda", inst.model_path("owen-v10"), os.path.join(heavy, "owen-v10.gguf"))
check("la vieja cuenta como sobrante", inst.installed_others(), [old])
check("se quita en la siguiente", inst.move_models(), ([], 1000))
# versión anterior en la carpeta vieja: la limpia cleanup_old_models
open(os.path.join(data, "models", "owen-v9.gguf"), "wb").write(b"v" * 10)
check("v9 vieja sobra", inst.installed_others(), [os.path.join(data, "models", "owen-v9.gguf")])
check("cleanup la borra", inst.cleanup_old_models(), ["owen-v9.gguf"])
inst.delete_model("owen-v10")
check("delete_model borra en las dos", os.path.exists(os.path.join(heavy, "owen-v10.gguf")), False)
print("%d / %d" % (ok, ok + bad))
