from owen.core.sql_assistant import build, choices, quote

cols = {"tasa": "numeric(6,3)", "grupo": "varchar", "archivo": "bytea"}
assert choices("stats", cols, []) == ["tasa"]
assert choices("group", cols, []) == ["tasa", "grupo"]
assert quote('A "B"') == '"A ""B"""'
assert 'FROM "Área"."Capa"' in build("Área", "Capa", cols, [], "count")
assert 'AVG("tasa")' in build("A", "B", cols, [], "stats", "tasa")
assert "LIMIT 25" in build("A", "B", cols, [], "group", "grupo")
assert 'ST_IsValid("geom", 0)' in build("A", "B", cols, ["geom"], "geometry", "geom")
for op, key in [("other","tasa"), ("stats","grupo"), ("geometry","geom"), ("group","inventado")]:
    try:
        build("A", "B", cols, [], op, key)
        raise AssertionError
    except ValueError:
        pass
print("11 / 11")
