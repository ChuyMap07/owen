"""Compara la lectura de herramientas y las respuestas locales, sin ejecutar los planes.

python scripts/medir_modelo.py --motor RUTA_LLAMA_SERVER --modelo RUTA_GGUF
Se puede repetir con otra compilación del servidor o con --clasificador RUTA_GGUF.
Con --espacial compara reglas, híbrido y modelo en un proyecto simulado de tres capas.
Nunca accede al historial del usuario. El modelo y el servidor deben ser de confianza.
"""
import argparse
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "training")]
from specs import load_registry
from owen.core.agent import Agent, budget_for
from owen.core.router import tools_text
from owen.core.schema import response_schema
from owen.providers.hybrid import HybridProvider
from owen.providers.llamacpp import LlamaCppProvider, SERVER
from owen.providers.rules import RulesProvider

PROMPT = "descarga las curvas de nivel y los ríos de la carta F14B24"
CONTEXT = "SRC del mapa: EPSG:4326\nCapas del proyecto: ninguna\nLayouts: ninguno"
SPATIAL = "Extrae Parajes con cota > 50 a menos de 200 m de Vías y a más de 500 m de Pozos"
LAYERS = """SRC del mapa: EPSG:32614
- Parajes [id=p] vector/Point, SRC EPSG:32614, campos: cota:Double
- Vías [id=v] vector/LineString, SRC EPSG:32614
- Pozos [id=a] vector/Point, SRC EPSG:32614"""
EXPECTED = [
    {"tool": "extract_to_new_layer", "args": {"layer": "p", "expression": '"cota" > 50'}},
    {"tool": "buffer_layer", "args": {"layer": "v", "distance": 200, "unit": "m", "dissolve": True}},
    {"tool": "extract_by_location", "args": {"layer": "{paso-2.1}", "other": "{paso-1.1}", "predicate": "dentro"}},
    {"tool": "buffer_layer", "args": {"layer": "a", "distance": 500, "unit": "m", "dissolve": True}},
    {"tool": "extract_by_location", "args": {"layer": "{paso-2.1}", "other": "{paso-1.1}", "predicate": "fuera"}},
]


def request(api, spatial=False):
    if api == 0:
        return ([{"role": "system", "content": "Elige la categoría de herramientas para resolver la petición."},
                 {"role": "user", "content": PROMPT}],
                {"type": "object", "properties": {"categoria": {"type": "string",
                 "enum": ["fuentes", "layout", "geoprocesos", "clima", "estilo", "otros"]}},
                 "required": ["categoria"], "additionalProperties": False})
    prompt, context = (SPATIAL, LAYERS) if spatial else (PROMPT, CONTEXT)
    reg = load_registry()
    tools = tools_text(reg, prompt, context=context, api=api)
    agent = Agent(reg.names(), reg.risk_of, tools, budget_tokens=budget_for(8192))
    agent.tool_api = api
    agent.start_turn(prompt)
    return agent.build_request(context), response_schema()


def server_memory():
    """MiB residentes al terminar el turno y pico acumulado si el sistema lo proporciona."""
    try:
        import psutil
    except ImportError:
        return "", ""
    try:
        info = psutil.Process(SERVER._proc.pid).memory_info()
    except (psutil.Error, AttributeError):
        return "", ""
    peak = getattr(info, "peak_wset", None)
    return round(info.rss / 1048576, 1), round(peak / 1048576, 1) if peak is not None else ""


def bench(executable, model, api, repeat, mode="modelo", spatial=False):
    installer = SimpleNamespace(server_path=lambda: str(executable.resolve()), model_path=lambda _: str(model.resolve()),
                                runtime_installed=executable.is_file, model_installed=lambda _: model.is_file(),
                                model=lambda _: {"name": model.name, "ctx": 8192})
    messages, schema = request(api, spatial)
    with TemporaryDirectory() as folder:
        provider = LlamaCppProvider(installer, model.stem, folder, temperature=0, max_tokens=700 if api else 40)
        if mode != "modelo":
            provider = HybridProvider(RulesProvider(), provider if mode == "híbrido" else None)
        try:
            for i in range(repeat + 1):
                t = time.perf_counter()
                raw = provider.chat(messages, schema)
                seconds = round(time.perf_counter()-t, 4)
                if not i and SERVER.running() and SERVER.log_path:
                    for line in Path(SERVER.log_path).read_text(encoding="utf-8", errors="replace").splitlines():
                        if "offloaded" in line or "using device" in line:
                            print(line[:160], flush=True)
                exact = False
                try:
                    response = json.loads(raw)
                    tools = ",".join(s["tool"] for s in response.get("steps", [])) or response.get("categoria", "-")
                    exact = response.get("action") == "tools" and response.get("steps") == EXPECTED
                except (ValueError, KeyError, TypeError, AttributeError):
                    tools = "respuesta inválida"
                yield (executable.parent.name, model.name, api, "fría" if i == 0 else "caliente", i,
                       sum(len(m["content"]) for m in messages), len(raw), seconds, tools, *server_memory(),
                       mode, getattr(provider, "last_route", "model"), int(exact) if spatial else "")
        finally:
            SERVER.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--motor", type=Path, required=True)
    parser.add_argument("--modelo", type=Path, required=True)
    parser.add_argument("--clasificador", type=Path)
    parser.add_argument("--api", type=int, choices=(1, 2), help="Medir una sola API de herramientas")
    parser.add_argument("--espacial", action="store_true", help="Comparar tres modos con la API 2 y dos distancias")
    parser.add_argument("--repeticiones", type=int, default=2)
    parser.add_argument("--salida", type=Path, default=Path("tiempos.csv"))
    args = parser.parse_args()
    if args.repeticiones < 1:
        parser.error("Usa al menos una repetición caliente")
    if args.espacial and (args.api == 1 or args.clasificador):
        parser.error("El ensayo espacial usa la API 2 sin clasificador")
    with args.salida.open("x", encoding="utf-8-sig", newline="") as f:
        csvout = csv.writer(f)
        csvout.writerow(["motor", "modelo", "api", "caché", "turno", "caracteres", "respuesta", "segundos", "plan",
                         "rss_motor_MiB", "pico_motor_MiB", "modo", "ruta", "plan_espacial_exacto"])
        apis = [args.api] if args.api else [1, 2]
        if args.clasificador:
            apis.append(0)
        runs = ([(2, mode) for mode in ("reglas", "híbrido", "modelo")] if args.espacial
                else [(api, "modelo") for api in apis])
        for api, mode in runs:
            for row in bench(args.motor, args.modelo if api else args.clasificador, api, args.repeticiones, mode, args.espacial):
                csvout.writerow(row)
                f.flush()
                print(row, flush=True)
