"""Compara la lectura de herramientas y las respuestas locales, sin ejecutar los planes.

python scripts/medir_modelo.py --motor RUTA_LLAMA_SERVER --modelo RUTA_GGUF
Se puede repetir con otra compilación del servidor o con --clasificador RUTA_GGUF.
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
from owen.providers.llamacpp import LlamaCppProvider, SERVER

PROMPT = "descarga las curvas de nivel y los ríos de la carta F14B24"
CONTEXT = "SRC del mapa: EPSG:4326\nCapas del proyecto: ninguna\nLayouts: ninguno"


def request(api):
    if api == 0:
        return ([{"role": "system", "content": "Elige la categoría de herramientas para resolver la petición."},
                 {"role": "user", "content": PROMPT}],
                {"type": "object", "properties": {"categoria": {"type": "string",
                 "enum": ["fuentes", "layout", "geoprocesos", "clima", "estilo", "otros"]}},
                 "required": ["categoria"], "additionalProperties": False})
    reg = load_registry()
    tools = tools_text(reg, PROMPT, context=CONTEXT, api=api)
    agent = Agent(reg.names(), reg.risk_of, tools, budget_chars=budget_for(8192))
    agent.tool_api = api
    agent.start_turn(PROMPT)
    return agent.build_request(CONTEXT), response_schema()


def bench(executable, model, api, repeat):
    installer = SimpleNamespace(server_path=lambda: str(executable.resolve()), model_path=lambda _: str(model.resolve()),
                                model=lambda _: {"name": model.name, "ctx": 8192})
    messages, schema = request(api)
    with TemporaryDirectory() as folder:
        provider = LlamaCppProvider(installer, model.stem, folder, temperature=0, max_tokens=700 if api else 40)
        try:
            for i in range(repeat + 1):
                t = time.perf_counter()
                raw = provider.chat(messages, schema)
                seconds = round(time.perf_counter()-t, 2)
                if not i and SERVER.log_path:
                    for line in Path(SERVER.log_path).read_text(encoding="utf-8", errors="replace").splitlines():
                        if "offloaded" in line or "using device" in line:
                            print(line[:160], flush=True)
                try:
                    response = json.loads(raw)
                    tools = ",".join(s["tool"] for s in response.get("steps", [])) or response.get("categoria", "-")
                except (ValueError, KeyError, TypeError):
                    tools = "respuesta inválida"
                yield (executable.parent.name, model.name, api, "fría" if i == 0 else "caliente", i,
                       sum(len(m["content"]) for m in messages), len(raw), seconds, tools)
        finally:
            SERVER.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--motor", type=Path, required=True)
    parser.add_argument("--modelo", type=Path, required=True)
    parser.add_argument("--clasificador", type=Path)
    parser.add_argument("--repeticiones", type=int, default=2)
    parser.add_argument("--salida", type=Path, default=Path("tiempos.csv"))
    args = parser.parse_args()
    if args.repeticiones < 1:
        parser.error("Usa al menos una repetición caliente")
    with args.salida.open("x", encoding="utf-8-sig", newline="") as f:
        csvout = csv.writer(f)
        csvout.writerow(["motor", "modelo", "api", "caché", "turno", "caracteres", "respuesta", "segundos", "plan"])
        for api in ([1, 2, 0] if args.clasificador else [1, 2]):
            for row in bench(args.motor, args.modelo if api else args.clasificador, api, args.repeticiones):
                csvout.writerow(row)
                f.flush()
                print(row, flush=True)
