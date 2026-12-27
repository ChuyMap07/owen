"""El evaluador de entrenamiento acepta reformulaciones acotadas y conserva los datos."""
import json
from owen.core import selftest
from training.scoring import score, summarize


def response(message, action="answer"):
    return json.dumps(dict(action=action, message=message, steps=[]))


cases = [
    ("answer", "Hay 12 entidades.", "La capa contiene 12 registros", True),
    ("answer", "Hay 12 escuelas", "Se encontraron 12 escuelas.", True),
    ("answer", "Hay 12 entidades", "En total hay 12 elementos.", True),
    ("answer", "Hay 12 entidades", "Son 12 entidades.", True),
    ("answer", "Hay 12 entidades en Colima", "Se encontraron 12 registros en Colima.", True),
    ("answer", "El SRC es EPSG:32614.", "El sistema de referencia de coordenadas es EPSG:32614", True),
    ("answer", "La capa tiene 5 puntos.", "Hay 5 puntos", True),
    ("answer", "La capa tiene 5 puntos.", "No hay 5 puntos", False),
    ("answer", "Hay 12 entidades", "Hay 12 entidades y 4 sin datos", False),
    ("answer", "Hay 12 entidades", "Hay 21 elementos", False),
    ("answer", "Hay 12 escuelas", "Hay 12 hospitales", False),
    ("answer", "Hay 12 entidades en Colima", "Se encontraron 12 registros en Jalisco.", False),
    ("answer", "Hay 12 puntos", "Hay 12 polígonos", False),
    ("answer", "Son 50 metros", "Son 50 km", False),
    ("answer", "La superficie es 15.2 ha", "La superficie es 152 ha", False),
    ("answer", "Hay 12 entidades", "Hay casi 12 entidades", False),
    ("answer", "La operación terminó", "La operación no terminó", False),
    ("answer", "El SRC es EPSG:32614", "El SRC es EPSG:32615", False),
    ("answer", "Capa «Rio_A»", "Capa «rio_a»", False),
    ("answer", "A está dentro de B.", "B está dentro de A.", False),
    ("ask", "¿Qué capa quieres usar?", "¿Cuál es la capa que deseas utilizar?", True),
    ("ask", "¿Qué capa quieres usar?", "Indica el nombre de la capa, por favor.", True),
    ("ask", "¿Qué capa quieres usar?", "¿Con qué capa deseas trabajar?", True),
    ("ask", "¿Qué campo quieres usar?", "¿Qué capa quieres usar?", False),
    ("ask", "¿Qué distancia y unidad quieres utilizar?", "Dime la distancia y la unidad.", True),
    ("ask", "¿Qué distancia y unidad quieres utilizar?", "¿Qué distancia quieres usar?", False),
    ("ask", "¿Qué capa quieres usar?", "¿Qué capa quieres eliminar?", False),
    ("ask", "¿Qué capa quieres usar?", "¿Qué capa de polígonos quieres usar?", False),
]
results = []
for action, gold, pred, correct in cases:
    compared = score(response(gold, action), response(pred, action))
    assert compared["args"] == correct and compared["tools"] == correct, (gold, pred, compared)
    results.append((action, compared))
assert not score(response("Hay 12 entidades"), response("Hay 12 entidades", "ask"))["args"]
assert summarize(results)["n"] == len(cases)
item = {"messages": [{"role": "user", "content": "¿Cuántos puntos hay?"},
                     {"role": "assistant", "content": response("Hay 12 puntos.")}]}
assert not selftest.run(lambda *_: response("Se encontraron 12 puntos"), [item])[1]
assert selftest.run(lambda *_: response("Se encontraron 13 puntos"), [item])[1]
print("OK %d BAD 0" % (len(cases) + 4))
