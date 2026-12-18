from owen.core.field_review import review
from owen.providers.rules import parse_intent
from owen.providers.review_rules import to_spanish_phrase

for phrase in ["revisa antes de salir a campo", "check my QField project", "revise meu projeto de campo",
               "vérifie mon projet de terrain"]:
    for s in (phrase, to_spanish_phrase(phrase)):
        kind, val = parse_intent(s, "")
        assert kind == "plan" and val["steps"][0]["tool"] == "review_field_project", (s, kind, val)
assert to_spanish_phrase("revisa el proyecto") is None
r = dict(name="Puntos", crs="", valid=True, vector=True, file="/privado/a.gpkg",
         size=2**31, editable=True, absolute=True)
for lang, word in zip(["es", "en", "pt", "fr"], ["capas", "layers", "camadas", "couches"]):
    report = review([r, dict(r, editable=False)], "EPSG:4326", lang)
    assert report["size_bytes"] == r["size"] and "/privado" not in report["message"]
    assert word in report["message"].lower()
    assert {i["code"] for i in report["issues"]} == {"heavy", "absolute", "form", "crs", "multi", "readonly"}
print("OK 21 BAD 0")
