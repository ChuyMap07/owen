from bateria import CTX
from owen.providers.rules import parse_intent
for text, tool, place in [
        ("climograma WorldClim en -70.66, -33.45", "make_climograph", {"point": [-70.66, -33.45]}),
        ("clasifica el clima WorldClim de cuenca", "classify_climate", {"area": "cuenca"}),
        ("climograma CHIRPS 2020 de cuenca", "make_climograph", {"area": "cuenca", "rain_year": 2020})]:
    kind, plan = parse_intent(text, CTX)
    assert kind == "plan" and plan["steps"][0] == dict(tool=tool, args=dict(place, source="worldclim")), plan
assert parse_intent("climograma CHIRPS de cuenca", CTX)[0] == "ask_info"
print("OK 4 BAD 0")
