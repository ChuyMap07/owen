"""Owen v11. Las configuraciones son parámetros, sin acceso a nombres de herramienta ni rutas."""
from owen.core import automations as flow


def fails(func, *args):
    try:
        func(*args)
    except ValueError:
        return True
    return False


assert flow.valid_label("Zona de influencia 500 m") and not flow.valid_label("a/b")
assert flow.load('{"A":{"kind":"quality"}}') == {"A": {"kind": "quality"}}
assert fails(flow.load, '["quality"]')
assert fails(flow.load, '{"A":{"kind":"quality","steps":[]}}')
assert fails(flow.load, '{"A":{"kind":"run_pyqgis"}}')
assert fails(flow.load, '{"A":{"kind":"project","epsg":"4326"}}')
assert fails(flow.validate, {"kind": "buffer", "meters": float("nan"), "dissolve": True})
assert fails(flow.validate, {"kind": "buffer", "meters": 0.001, "dissolve": False})
assert fails(flow.validate, {"kind": "terrain", "percent": 1})
assert fails(flow.plan, {"kind": "quality"}, ["a", "a"])
assert fails(flow.plan, {"kind": "quality"}, [])
assert fails(flow.plan, {"kind": "quality"}, ["x%d" % i for i in range(flow.MAX_LAYERS+1)])
assert fails(flow.plan, {"kind": "quality"}, [""])
assert flow.plan({"kind": "project", "epsg": 32614}, ["a"])[1].args["crs"] == "EPSG:32614"
steps = flow.plan({"kind": "terrain", "percent": True}, ["x", "y"])
assert [s.tool for s in steps] == ["verify_result", "slope", "hillshade"] * 2
assert steps[1].args == dict(dem="x", unit="porcentaje") and steps[-1].args == {"dem": "y"}
assert flow.plan(dict(kind="buffer", meters=70, dissolve=True), ["id"])[1].args == {
    "layer": "id", "distance": 70, "unit": "m", "dissolve": True}
print("17 / 17")
