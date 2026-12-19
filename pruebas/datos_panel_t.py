from owen.core.data_access import connection_name, table_name, new_table, field_hint

assert connection_name(["campo"]) == "campo"
assert connection_name(["campo", "urbano"], "URBANO") == "urbano"
for names, choice in [([], ""), (["a", "b"], None), (["privada"], "otra"), (["ABC", "abc"], "Abc")]:
    try:
        connection_name(names, choice)
        raise AssertionError("Se eligió una conexión sin identificarla.")
    except ValueError:
        pass
assert table_name("Área de estudio") == "area_de_estudio"
assert new_table("parcelas_2026") and not new_table("dos nombres")
assert not new_table("uno.dos") and not new_table("x"*64)
assert field_hint(["ESTE", "Latitud"], ["latitud"]) == "Latitud"
print("OK 10 BAD 0")

from owen.core.join_review import compare, advise
from owen.providers.rules import parse_intent
result = compare(["001", "002", "002", "A", None, " X "], [1, "002", "002", "X", None])
assert result["matched"] == 2 and result["spaces"] == result["padding"] == result["repeated"] == 1
assert result["empty_table"] == result["empty"] == 1 and not result["ready"]
assert not compare([], [])["ready"] and compare(["X","X"], ["X"])["ready"]
assert "002" not in str(result) and "Excel" in advise({"layers": 0})[0]
ctx = """Capas:
- parcelas [id=p] vector/Polygon, campos: CODIGO:String, clave:String
- censo [id=t] vector/NoGeometry, campos: CLAVE:String, CVE:String"""
for phrase in ["revisa antes de unir parcelas con censo por clave", "¿puedo unir parcelas con censo?",
               "preview join parcelas with censo on clave"]:
    step = parse_intent(phrase, ctx)[1]["steps"][0]
    assert step["tool"] == "preview_join" and step["args"]["table_field"] == "CLAVE", step
assert parse_intent("¿Qué puedo hacer con mi proyecto?", ctx)[1]["steps"][0]["tool"] == "project_next_steps"
assert parse_intent("revisa antes de unir parcelas con censo por CODIGO = CVE",ctx)[1]["steps"][0]["args"]["layer_field"] == "CODIGO"
assert parse_intent("puedo unir parcelas con censo por clave",ctx.replace("censo", "otra"))[0] == "ask_info"
print("OK 10 BAD 0")
