from dataclasses import replace
from owen.core.site_rank import compare, rank, Site
from owen.providers.rules import parse_intent

sites = [Site(i, (i, 0), v, 10, 10-v, False) for i, v in enumerate([1, 5, 5, 10])]
sites.append(Site(6, (6, 0), 400, 500, 0, True))
rows, used = rank(sites, [25, 50, 25])
assert [s.rank for s in rows] == [1, 2, 2, 4, None]
assert [s.score for s in rows] == [100, 44.444444, 44.444444, 0, None]
assert used == {"demand": 50, "road": 50}
assert rank(list(reversed(sites)), [25, 50, 25])[0] == rows
for weights in ([0, 100, 0], [-1, 100, 1], [30, 50, 10]):
    try:
        rank(sites, weights)
        raise AssertionError
    except ValueError:
        pass
base, used, cases, ranges = compare(sites, [25, 50, 25])
assert base == rows and len(cases) == 3 and 6 not in ranges
assert all(s.weights[1] == 50 and s.effective[1] == 0 and s.leaders == (3,) for s in cases)
assert ranges[3].first == 3 and ranges[3].best == ranges[3].worst == 1
assert ranges[1].best == ranges[1].worst == 2
assert len(compare(sites, [100, 0, 0])[2]) == 1
assert len(compare(sites, [95, 0, 5], 10)[2]) == 2
assert len(compare(sites, [25, 50, 25], 30)[2]) == 1
conflict = [Site(200, (), 100, 0, 0, False), Site(100, (), 0, 100, 0, False)]
base, used, cases, ranges = compare(conflict, [50, 50, 0])
assert [s.leaders for s in cases] == [(100, 200), (100,), (200,)]
assert ranges[200].first == 2 and ranges[100].worst == 2
assert (ranges[100].low, ranges[100].high) == (40, 60)
vary = [replace(conflict[0], road=100), conflict[1], replace(sites[-1], score=99, rank=1)]
review = compare(vary, [40, 35, 25])
assert compare(vary[::-1], [40, 35, 25]) == review and review[0][-1].rank is None
assert len({s.weights for s in review[2]}) == 7 and all(sum(s.weights) == 100 for s in review[2])
assert len(compare(vary, [40, 60, 0])[2]) == 3
for values, delta in ((sites, 0), (sites, 101), (sites, True), (sites, 1.5), (sites+sites, 10)):
    try:
        compare(values, [40, 35, 25], delta)
        raise AssertionError
    except ValueError:
        pass
for text in ("Prioriza sitios para una escuela", "Encuentra las mejores zonas para construir un hospital en Reynosa",
             "Compara escenarios de sitios", "Analiza la sensibilidad de mis ubicaciones",
             "¿Qué pasa si cambio los pesos de los sitios?", "Compare site scenarios",
             "Comparar cenários de locais", "Comparer les scénarios de sites",
             "Rank sites", "Priorize locais", "Classer les sites"):
    kind, plan = parse_intent(text)
    assert kind == "plan" and plan["steps"] == [{"tool": "open_site_planner", "args": {}}], plan
print("OK 1 BAD 0")
