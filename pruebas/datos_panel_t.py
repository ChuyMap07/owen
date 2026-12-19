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
