from owen.providers.rules import parse_intent
for phrase, value in [("afloramientos", "afloramientos"), ("uso de suelo", "uso_suelo"), ("daños", "riesgos"),
                      ("muestreo de suelos", "suelos"), ("árboles", "arboles"), ("GPS", "gps")]:
    kind, plan = parse_intent("prepara QField para "+phrase, "")
    assert kind == "plan" and plan["steps"][0]["args"]["template"] == value, plan
for phrase, tool in [("genera fichas", "field_report"), ("recibe", "import_field_data")]:
    kind, plan = parse_intent(phrase+' de QField "/tmp/carpeta"', "")
    assert plan["steps"][0] == dict(tool=tool, args=dict(folder="/tmp/carpeta")), plan
assert parse_intent("recibe los datos de campo", "")[0] == "ask_info"
ctx = "- cuenca [id=c] vector/Polygon, campos: n:String\n- ortofoto [id=r] raster"
assert parse_intent("prepara QField para GPS en cuenca con apoyos INEGI, CEM, SGM y USV", ctx)[1][
    "steps"][0]["args"] == dict(template="gps", area="c", support=["inegi", "cem", "sgm", "usv"])
assert parse_intent("prepara QField para árboles en cuenca con mapa base ortofoto", ctx)[1][
    "steps"][0]["args"] == dict(template="arboles", area="c", basemap=["r"])
assert parse_intent("prepara QField para GPS con apoyos INEGI", "")[0] == "ask_info"
assert "support" not in parse_intent("prepara QField para uso de suelo", "")[1]["steps"][0]["args"]
assert parse_intent("prepara QField para GPS en cuenca con apoyos INEGI sin CEM", ctx)[0] == "ask_info"
print("OK 14 BAD 0")
