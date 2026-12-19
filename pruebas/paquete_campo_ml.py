from owen.providers.rules import parse_intent
for phrase, value in [("afloramientos", "afloramientos"), ("uso de suelo", "uso_suelo"), ("daños", "riesgos"),
                      ("muestreo de suelos", "suelos"), ("árboles", "arboles"), ("GPS", "gps")]:
    kind, plan = parse_intent("prepara QField para "+phrase, "")
    assert kind == "plan" and plan["steps"][0]["args"]["template"] == value, plan
for phrase, tool in [("genera fichas", "field_report"), ("recibe", "import_field_data")]:
    kind, plan = parse_intent(phrase+' de QField "/tmp/carpeta"', "")
    assert plan["steps"][0] == dict(tool=tool, args=dict(folder="/tmp/carpeta")), plan
assert parse_intent("recibe los datos de campo", "")[0] == "ask_info"
print("OK 9 BAD 0")
