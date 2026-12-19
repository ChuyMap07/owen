from bateria import CTX
from owen.providers.rules import parse_intent
from owen.providers.period_rules import period_intent

ctx = CTX + """- Sentinel-2 2021-06-15 [id=a] raster, 12 bandas
- Sentinel-2 2021-07-15 [id=b] raster, 12 bandas
- Serie 1 [id=u1] vector/Polygon, campos: USO:String
- Serie 2 [id=u2] vector/Polygon, campos: USO:String
"""
for text, first, second, kind in [
        ("compara Sentinel-2 2021-07-15 con 2021-06-15", "a", "b", "imagenes"),
        ("compara uso de suelo de 2023 con 2015", "us15", "us23", "uso"),
        ("compara uso del suelo Serie 1 y Serie 2", "u1", "u2", "uso")]:
    action, p = parse_intent(text, ctx)
    assert action == "plan" and p["steps"][0] == {"tool": "compare_periods",
        "args": dict(before=first, after=second, kind=kind)}, (text, action, p)
for text in ("compara sentinel de 2010 y 2020", "compara uso del suelo", "compara sentinel 2021 y 2021"):
    assert parse_intent(text, ctx)[0] == "ask_info"
assert period_intent("", "compara poblacion", ctx) is None
print("OK 7 BAD 0")
