from owen.providers.rules import parse_intent
ctx = "- WDPA 2025 [id=w] vector/Polygon, campos: ISO3:String, IUCN_CAT:String\n- cuenca [id=c] vector/Polygon"
for text, key, val in [("filtra WDPA de Perú", "country", "PER"), ("WDPA para país KEN", "country", "KEN"),
                       ("áreas protegidas WDPA en cuenca", "area", "c")]:
    kind, plan = parse_intent(text, ctx)
    assert kind == "plan" and plan["steps"][0]["args"][key] == val, plan
assert parse_intent("WDPA Perú", "")[0] == "ask_info"
# Fuera de México, «áreas protegidas» usa la WDPA; México sigue en CONABIO.
kind, plan = parse_intent("áreas protegidas de Perú", ctx)
assert kind == "plan" and plan["steps"][0]["tool"] == "download_biodiversity" and plan["steps"][0]["args"]["country"] == "PER", plan
kind, msg = parse_intent("áreas protegidas de Costa Rica", "")
assert kind == "ask_info" and "protectedplanet" in msg["message"], msg
kind, plan = parse_intent("áreas protegidas de Colima", "")
assert kind == "plan" and plan["steps"][0]["tool"] == "download_conabio", plan
print("OK 7 BAD 0")
