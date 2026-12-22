"""Intenciones completas o rechazo del lote. No requiere QGIS."""
from types import SimpleNamespace

from owen.core import remote, remote_flow as flow


parts = flow.parts("Lista capas; crea un buffer de 0,5 km de la capa Escuelas, luego pinta el resultado de rojo "
                   "y exporta el resultado en GeoJSON.")
steps = list(map(flow.parse, parts))
assert [s.tool for s in steps] == ["list_layers", "buffer_layer", "set_layer_color", "export_layer"]
assert steps[1].args == {"layer": "Escuelas", "distance": 0.5, "unit": "km"}
assert steps[2].args["layer"] == steps[3].args["layer"] == flow.RESULT
assert steps[3].args["format"] == "geojson"
assert flow.parse("Muestra la capa Escuelas y centros").args["layer"] == "Escuelas y centros"
for clause in ("quita la capa Escuelas", "crea un buffer de 1,000 m de A", "no pinta la capa A de azul",
               "exporta el resultado a /tmp/ruta", "pinta el resultado de verde y borra todo"):
    try:
        flow.parse(clause)
        raise AssertionError(clause)
    except ValueError:
        pass
for actions, seq in ((steps, False), (steps[2:], True), (steps[:1]*7, True), (steps[::-1], True)):
    try:
        remote.Proposal(None, actions, SimpleNamespace(folder=""), sequence=seq)
        raise AssertionError
    except ValueError:
        pass
print("OK 1 BAD 0")
