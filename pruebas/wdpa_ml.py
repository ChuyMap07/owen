from owen.providers.rules import parse_intent
ctx = "- WDPA 2025 [id=w] vector/Polygon, campos: ISO3:String, IUCN_CAT:String\n- cuenca [id=c] vector/Polygon"
for text, key, val in [("filtra WDPA de Perú", "country", "PER"), ("WDPA para país KEN", "country", "KEN"),
                       ("áreas protegidas WDPA en cuenca", "area", "c")]:
    kind, plan = parse_intent(text, ctx)
    assert kind == "plan" and plan["steps"][0]["args"][key] == val, plan
assert parse_intent("WDPA Perú", "")[0] == "ask_info"
print("OK 4 BAD 0")
