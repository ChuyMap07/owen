from owen.core.site_rank import rank, Site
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
for text in ("Prioriza sitios para una escuela", "Encuentra las mejores zonas para construir un hospital en Reynosa",
             "Rank sites", "Priorize locais", "Classer les sites"):
    kind, plan = parse_intent(text)
    assert kind == "plan" and plan["steps"] == [{"tool": "open_site_planner", "args": {}}], plan
print("OK 1 BAD 0")
