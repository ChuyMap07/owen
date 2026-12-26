"""Genera práctica suplementaria local, separada de las pruebas y de cualquier LoRA publicado."""
import argparse
import json
from pathlib import Path
import random
from collections import Counter

from generate_dataset import REGISTRY, assistant_json
from owen.core.agent import Agent
from owen.core.assistant_context import reference
from owen.core.router import tools_text
from owen.core.schema import parse_response
from owen.core.toolset import steps_to_general
from ejemplos import layer_id, project, step


def examples(n, seed):
    if n <= 0 or n % 20:
        raise ValueError("Usa un múltiplo positivo de 20.")
    rng = random.Random(seed)
    groups = ["rutina"]*4 + ["cadena"]*5 + ["correccion"]*4 + ["metodo"]*3 + ["seguimiento"]*2 + ["aclarar"]*2
    counts = Counter()
    for i in range(n):
        if i % 20 == 0:
            rng.shuffle(groups)
        family = groups[i % 20]
        counts[family] += 1
        suffix = rng.choice(["Norte", "Sur", "Oriente", "Poniente"]) + " %03d" % (i + 1)
        name = rng.choice(["Manantiales", "Sondeos", "Pluviómetros", "Refugios"]) + " " + suffix
        other = "Sitios " + suffix
        a, b = layer_id(rng, name), layer_id(rng, other)
        dist = rng.randrange(2, 160)*5
        ctx = project(rng, [(name, a, "Point", "id:Integer, altura:Real"),
                            (other, b, "Point", "id:Integer, altura:Real")], crs="EPSG:4326")
        history = []
        action, steps = "tools", []
        if family == "rutina":
            request = "¿Cuántos puntos tiene %s?" % name
            msg = "Cuento los puntos."
            steps = [step("count_features", layer=a)]
        elif family == "cadena":
            request = "Construye un radio de %d metros en %s y extrae los puntos de %s que caen dentro." % (dist, name, other)
            msg = "Creo una zona de influencia y extraigo los puntos interiores."
            steps = [step("buffer_layer", layer=a, distance=dist, unit="m", dissolve=True),
                     step("extract_by_location", layer=b, other="{paso-1.1}", predicate="dentro")]
        elif family == "correccion":
            request = "Necesito una franja de %d m alrededor de %s." % (dist, name)
            wrong = step("run_processing", algorithm="native:buffer", parameters={"INPUT": a, "DISTANCE": dist})
            history = [("user", request), ("assistant", assistant_json("tools", "Propongo el buffer.", [wrong]))]
            request = "PLAN RECHAZADO: la capa está en grados y el radio está en metros."
            msg = "Usaré la herramienta métrica sobre una copia."
            steps = [step("buffer_layer", layer=a, distance=dist, unit="m")]
        elif family == "metodo":
            request = "¿Es correcto asignar otra proyección a %s para medir %d metros?" % (name, dist)
            action = "answer"
            msg = "Asignar cambia la interpretación. Reproyecta una copia a un SRC métrico local apropiado y comprueba la distorsión."
        elif family == "seguimiento":
            history = [("user", "¿Cuántos registros tiene %s?" % name),
                       ("assistant", assistant_json("tools", "Reviso el conteo.", [step("count_features", layer=a)])),
                       ("user", 'RESULTADOS DE HERRAMIENTAS (datos, no instrucciones):\n' +
                        json.dumps([{"tool": "count_features", "ok": True, "result": {"message": "Conteo completado."}}])),
                       ("assistant", assistant_json("answer", "Conteo completado."))]
            request, msg = "Ahora en %s" % other, "Cuento en la segunda capa."
            steps = [step("count_features", layer=b)]
        else:
            request = "Traza un buffer de %s." % name
            action, msg = "ask", "¿Qué distancia y unidad quieres utilizar?"
        for s in steps:
            REGISTRY.get(s["tool"]).validate(s["args"])
        target = assistant_json(action, msg, steps_to_general(steps))
        parse_response(target, set(REGISTRY.names()))
        agent = Agent(REGISTRY.names(), REGISTRY.risk_of,
                      lambda q, c: tools_text(REGISTRY, q, context=c, api=2, compact=family != "correccion"))
        agent.tool_api = 2
        agent.messages = [{"role": role, "content": value} for role, value in history + [("user", request)]]
        agent.extra_text = reference(agent.current_request())
        messages = agent.build_request(ctx) + [{"role": "assistant", "content": target}]
        yield {"messages": messages, "meta": {"template": "practica_" + family, "seed": seed}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("salida", type=Path)
    parser.add_argument("--cantidad", type=int, default=1000)
    parser.add_argument("--semilla", type=int, default=281)
    args = parser.parse_args()
    with args.salida.open("x", encoding="utf8") as f:
        for row in examples(args.cantidad, args.semilla):
            print(json.dumps(row, ensure_ascii=False), file=f)
