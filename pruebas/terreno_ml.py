from bateria import CTX
from owen.providers.rules import parse_intent

for phrase, tool, args in [
        ("perfil geológico sobre rios con exageración de 3", "terrain_profile", {"line": "rios", "exaggeration": 3}),
        ("cuenca visual de localidades altura 2 m radio 1.5 km", "viewshed", {"height": 2, "radius": 1500}),
        ('georreferencia la imagen "/tmp/a.png" EPSG:32614 [0,0,1,1] [1,0,2,1] [0,1,1,0]',
         "georeference_image", {"image": "/tmp/a.png", "crs": "EPSG:32614"})]:
    kind, plan = parse_intent(phrase, CTX)
    assert kind == "plan", (phrase, plan)
    step = plan["steps"][0]
    assert step["tool"] == tool and args.items() <= step["args"].items(), step
for phrase in ["perfil de terreno", "georreferencia el mapa escaneado", "cuenca visual"]:
    assert parse_intent(phrase, "")[0] == "ask_info"
print("OK 9 BAD 0")
