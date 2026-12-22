"""Diferencias planas exactas y peticiones con y sin autorización de dibujo."""
from owen.core.point_shifts import measure
from owen.providers.rules import parse_intent

old = [("1", (0, 0)), ("01", (1, 2)), ("X", (2, 1)), ("Z", None)]
new = [("1", (3, 4)), ("01", (1, -4)), ("Y", (1, 5)), ("Z", (1, 2))]
stats, rows = measure(old, new, 5)
assert stats == dict(measured=2, moved=1, missing=1, added=1, removed=1)
assert rows[0].key == "01" and rows[0].azimuth == 180 and rows[0].north == -6
assert measure(new, old, 5)[1][0].azimuth == 0
assert not measure(old, old, 0)[1]
for d, xy in enumerate(((0,1), (1,0), (0,-1), (-1,0))):
    assert measure([(1, (0,0))], [(1,xy)], 0)[1][0].azimuth == d*90
for source, limit in ((old*2, 1), (old, -1), (old, float("nan")), ([(" ", (1,2))], 0),
                      ([(1, (float("inf"),2))], 0), ([(i, (0,1)) for i in range(5001)], 0)):
    try:
        measure(source, new, limit)
        raise AssertionError
    except ValueError:
        pass
ctx = "Capas:\n- Enero [id=ene] vector/Point, campos: FOLIO:String\n- Junio [id=jun] vector/Point, campos: FOLIO:String"
for phrase in ("Mide desplazamientos entre Enero y Junio por folio, más de 1,5 m",
               "Measure point shifts between Enero and Junio by folio over 1.5 meters",
               "Medir deslocamentos entre Enero e Junio por folio mais de 1,5 metros",
               "Mesurer les déplacements entre Enero et Junio par folio plus de 1,5 mètres"):
    kind, plan = parse_intent(phrase, ctx)
    assert kind == "plan" and plan["steps"] == [dict(tool="measure_point_shifts",
        args=dict(before="ene", after="jun", key="FOLIO", threshold_m=1.5))], plan
phrase = "Mapa de desplazamientos entre Junio y Enero por folio, más de 0 m"
step = parse_intent(phrase, ctx)[1]["steps"][0]
assert step["tool"] == "map_point_shifts" and step["args"]["before"] == "jun"
for bad in (phrase.replace("0 m", "-1 m"), phrase.split(",")[0], phrase.replace("folio", "otro"),
            phrase.replace("0 m", "2 grados"), phrase.replace("0 m", "1 km")):
    assert parse_intent(bad, ctx)[0] == "ask_info"
print("OK 1 BAD 0")
