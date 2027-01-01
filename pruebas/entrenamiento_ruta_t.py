"""Ruta 1.7B de v15 a v19. Sin red, GPU ni acceso al Drive del usuario."""
import datetime
import hashlib
import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "training"), str(root)]
import hacer_cuadernos as books
import preparar_mapas as gen
import familias_decisiones as decisiones
import familias_planes as planes
import familias_revision as revision
import familias_campo as campo
import train
import translate_dataset as tr
from export_gguf import write_result


def reject(call):
    try:
        call()
    except (ValueError, RuntimeError):
        return
    raise AssertionError("Se aceptó una ejecución incompatible.")


def connect(code, drive, version, folder=""):
    # Probar el código generado desde la elección del modelo. El montaje de Colab se omite.
    env = dict(DRIVE=drive, VERSION=version, ANTES=books.VERSIONS[version]["desde"], EJECUCION_ANTERIOR=folder,
               json=json, hashlib=hashlib)
    exec(code[code.index("def completo("):code.index("# Se continúa la ejecución")], env)
    return env["previo"]


def check_v16(cells):
    for t4, expected in ((False, "A100"), (True, "T4")):
        path = root / "entrenamiento" / ("owen_v16_t4_colab.ipynb" if t4 else "owen_v16_colab.ipynb")
        book = json.loads(path.read_text(encoding="utf8"))
        assert book == json.loads(books.notebook("v16", t4=t4))
        assert book["metadata"]["accelerator"] == "GPU" and book["metadata"]["colab"]["gpuType"] == expected
        assert cells == ["".join(c["source"]) for c in book["cells"] if c["cell_type"] == "code"]
    code = "\n".join(cells)
    assert "'--colab-gpu', TARJETA" in code and "CUDA_VISIBLE_DEVICES'] = '0'" not in code
    assert "shutil.rmtree(punto)" not in code and "for n in PARTES}" in code
    block = cells[0][cells[0].index("import re\n"):cells[0].index("drive.mount(")]
    t4 = "0, GPU-1, Tesla T4\n"
    both = t4 + "1, GPU-2, NVIDIA A100-SXM4-40GB\n"

    def choose(inventory, visible=None):
        environ = {} if visible is None else {"CUDA_VISIBLE_DEVICES": visible}
        env = dict(os=SimpleNamespace(environ=environ), subprocess=subprocess)
        with patch.object(subprocess, "check_output", return_value=inventory,
                          side_effect=FileNotFoundError if inventory is None else None):
            exec(block, env)
        return env["TARJETA"], environ["CUDA_VISIBLE_DEVICES"]

    assert choose(both) == ("A100", "GPU-2")
    assert choose(t4) == choose(both, "0") == choose(both, "GPU-1") == ("T4", "GPU-1")
    for unavailable in (None, "", "0, GPU-1, NVIDIA T400", "0, GPU-1, L4"):
        reject(lambda: choose(unavailable))
    reject(lambda: choose(both, "-1"))
    # Dos sesiones con distinta tarjeta deben encontrar una única carpeta abierta en Drive.
    resume = cells[0][cells[0].index("# Se continúa la ejecución"):]
    with TemporaryDirectory() as folder:
        args = dict(DRIVE=Path(folder), VERSION="v16", ANTES="v15", previo="modelo", huella_previo="abc",
                    json=json, datetime=datetime)
        first = dict(args, nombre_gpu="A100")
        exec(resume, first)
        home = first["SALIDA"]
        home.mkdir()
        (home / "ejecucion.json").write_text(json.dumps(first["ficha"]))
        second = dict(args, nombre_gpu="T4")
        exec(resume, second)
        assert second["SALIDA"] == home and second["ficha"]["sesiones_gpu"] == ["A100", "T4"]
        reject(lambda: exec(resume, dict(second, huella_previo="otro")))
        (home / "resultado.json").write_text("{}")
        reject(lambda: exec(resume, second))


for number in range(15, 20):
    version = f"v{number}"
    before = f"v{number - 1}"
    info = books.VERSIONS[version]
    assert info["desde"] == before and 3000 <= info["base"] <= 5000
    prefixes = [mod.PREFIX for mod, _ in gen.families(version)]
    assert len(prefixes) == len(set(prefixes))
    assert {"planes_", "cadenas_", "diario_", "sigue_"} <= set(prefixes)
    assert ("revision_" in prefixes) == (number >= 16)
    assert ("campo_" in prefixes) == (number >= 17)
    assert gen.revised(version)
    cells = ["".join(c["source"]) for c in json.loads(books.notebook(version))["cells"] if c["cell_type"] == "code"]
    code = "\n".join(cells)
    assert not re.findall(r"@[A-Z_]+@", code)
    source = {15: books.REVISION_V15, 16: books.REVISION_V16}.get(number, books.REVISION_RUTA)
    assert re.fullmatch("[a-f0-9]{40}", source) and source in books.readme()
    assert source in code and "owen-entrenamiento.zip" not in code
    assert f"'--conversations', {info['base']}" in code and "examen + 60" in code
    assert code.count("'training/train.py'") == 1 and "'--init-adapter', previo" in code
    assert "'--epochs', '1'" in code and "'--base'" not in code and "4b-" not in code.lower()
    assert "estrena.json" in code and "reserva_por_familia" in code
    assert ("reserva_por_pasos" in code) == (number in (15, 16))
    if number == 16:
        check_v16(cells)
    if number in (15, 16):
        assert books.REVISION_RUTA not in code and f"owen-{version}-fuentes.zip" in code
        # Una copia anterior de codigo.zip puede conocer la versión con otra mezcla de datos.
        guard = code[code.index("carpetas = [p for p in raiz"):code.index("if VERSION not in json.loads")]
        with TemporaryDirectory() as folder:
            config = Path(folder) / "training" / "versiones.json"
            config.parent.mkdir()
            env = dict(raiz=Path(folder), VERSION=version, json=json, hashlib=hashlib, paquete=b"datos", ficha={})
            old = dict(info, familias=["planes", "informes"])
            old.pop("generadores", None)
            config.write_text(json.dumps({version: old}))
            reject(lambda: exec(guard, env))
            config.write_text(json.dumps(books.VERSIONS))
            exec(guard, env)
            assert env["ficha"]["codigo_sha256"] == hashlib.sha256(b"datos").hexdigest()
    else:
        assert "get('base')" in code
    with TemporaryDirectory() as folder:
        home = Path(folder)
        run = home / ("owen-entrenamiento-" + before) / "20261231-131415"
        model = "owen-1.7b-" + before
        adapter = run / (model + "-lora")
        adapter.mkdir(parents=True)
        (adapter / "adapter_config.json").write_text("{}")
        weights = adapter / "adapter_model.safetensors"
        weights.write_bytes(b"prueba")
        reject(lambda: connect(cells[0], home, version))
        report = run / "resultado.json"
        report.write_text(json.dumps({"catalog_entry": {"id": model + "-otro"}}))
        reject(lambda: connect(cells[0], home, version))
        data = {"catalog_entry": {"id": model}}
        if number == 16:
            report.write_text(json.dumps(data))
            reject(lambda: connect(cells[0], home, version))
        if number > 15:
            data["adaptador_sha256"] = train.adapter_digest(adapter)
        report.write_text(json.dumps(data))
        assert connect(cells[0], home, version) == adapter
        if number > 15:
            weights.write_bytes(b"han cambiado")
            reject(lambda: connect(cells[0], home, version))


def rounds_for(version, family):
    rounds = next(r[0] for m, r in gen.families(version) if m.PREFIX == family + "_")
    return round(rounds * books.VERSIONS[version].get("base", 5000) / 5000)


def check_decisions(examples):
    cases = {c.topic: c for c in examples}
    assert set(cases) == set(decisiones.TOPICS)
    assert len({c.context for c in cases.values()}) == 1
    assert len({c.request for c in cases.values()}) == len(cases)
    assert not cases["aclarar"].steps
    for key, tool in (("contar", "count_features"), ("seleccionar", "select_features"), ("extraer", "extract_to_new_layer"),
                      ("dentro", "clip_layer"), ("fuera", "difference_layers"), ("cruzar", "intersect_layers")):
        assert cases[key].steps[0]["tool"] == tool
    assert "value_field" not in cases["frecuencia"].steps[0]["args"]
    assert cases["suma"].steps[0]["args"]["stat"] == "suma"
    assert cases["suma"].steps[0]["args"]["value_field"] in cases["suma"].context
    assert cases["cruzar"].steps[-1]["args"]["layer"] == "{paso-2.1}"
    assert [s["args"]["layer"] for s in cases["filtrar"].steps[1:]] == ["{paso-1.1}"] * 2


rng = random.Random(14)
assert "decisiones_" not in {m.PREFIX for m, _ in gen.families("v14")}
assert "decisiones_" in gen.new_prefixes("v15")
for family in ("diario", "cadenas"):
    assert rounds_for("v15", family) >= rounds_for("v14", family)
assert rounds_for("v15", "mapas") >= rounds_for("v14", "mapas") - 1
check_decisions(decisiones.reserved())
for part in range(3):
    check_decisions(decisiones.examples(part, 8, rng))
    plans = {x.topic: x for x in planes.examples(part, 8, rng)}
    assert [s["tool"] for s in plans["limite"].steps] == ["buffer_layer", "clip_layer"]
    assert [s["tool"] for s in plans["origen"].steps] == ["clip_layer", "buffer_layer"]
    assert plans["comprobar"].steps[-1]["args"]["layer"] == "{paso-2.1}"
    assert not plans["distancia"].steps
    field = {x.topic: x for x in campo.examples(part, 3, rng)}
    assert len(field["seleccion"].steps) == 1 and field["seleccion"].steps[0]["tool"] == "select_by_location"
    assert field["distancia"].steps[-1]["tool"] == "verify_result"

g = gen.v11.setup()
for ex in revision.reserved():
    rows = gen.rows_of(g, ex, revision.PREFIX, rng, 3, describe=True)
    if hasattr(ex, "retry"):
        for row in rows:
            msgs = row["messages"]
            assert any('"ok": false' in m["content"] for m in msgs[:-1])
            assert ex.retry[0] not in json.loads(msgs[-1]["content"]).get("steps", [])
    target = json.loads(rows[-1]["messages"][-1]["content"])
    if ex.topic in ("ambigua", "ausente"):
        assert target["action"] == "ask" and not target.get("steps")
    if ex.topic == "orden":
        assert target["steps"][0]["args"]["order_by"] == "vol_seco"

with TemporaryDirectory() as folder:
    out = Path(folder)
    model = "owen-1.7b-v15"
    lora = out / (model + "-lora")
    lora.mkdir()
    weights = lora / "adapter_model.bin"
    weights.write_bytes(b"prueba")
    cache = out / "predicciones.json"
    calls = []

    def predict(msgs):
        calls.append(msgs)
        return str(len(calls))

    read, save = train.cached_predictions(predict, cache, lora, 7680)
    assert read(["petición", "oro"]) == "1"
    save()
    read, save = train.cached_predictions(predict, cache, lora, 7680)
    assert read(["petición", "otra referencia"]) == "1" and len(calls) == 1
    assert read(["otra petición", "oro"]) == "2"
    read, _ = train.cached_predictions(predict, cache, lora, 4096)
    assert read(["petición", "oro"]) == "3"
    weights.write_bytes(b"otro modelo")
    read, _ = train.cached_predictions(predict, cache, lora, 7680)
    assert read(["petición", "oro"]) == "4"

    def evaluation(*scores):
        steps = [0, 1, 2, 3, 4]
        return dict(overall={"args": 40}, report="", reserva={
            str(k): dict(familia="planes", pasos=n, ok=ok) for k, (n, ok) in enumerate(zip(steps, scores))})

    before = evaluation(False, True, False, True, None)
    after = evaluation(True, False, True, False, True)
    write_result(str(out), model, str(weights), before, after)
    result = json.loads((out / "resultado.json").read_text())
    assert result["adaptador_sha256"] == train.sha256(weights)
    groups = result["reserva_por_pasos"]
    assert groups["varios pasos"] == dict(n=2, antes=1, despues=1, ganadas=1, perdidas=1, omitidas=1)
    assert groups["un paso"]["perdidas"] == groups["sin pasos"]["ganadas"] == 1
    assert sum(g["n"] for g in groups.values()) == result["reserva_por_familia"]["planes"]["n"] == 4
    sample = out / "muestra.jsonl"
    gen.v11.write(sample, [{"meta": {"template": "examen_planes_limite"}}, {"meta": {"template": "planes_limite"}}])
    initial = tr.plan(sample, 1, random.Random(1))
    assert len(initial) == 1 and initial[0][1]["meta"]["template"] == "planes_limite"
    gen.v11.write(sample, [{"meta": {"template": "planes_origen"}}])
    assert tr.plan(sample, 1, random.Random(1))[0][0] != initial[0][0]

print("OK 5 BAD 0")
