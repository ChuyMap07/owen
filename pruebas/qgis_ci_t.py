"""Las pruebas antiguas en QGIS imprimen algunas excepciones y devuelven código cero."""
from scripts.qgis_ci import passed

assert passed(0, "OK trama\nTOTAL 4 / 4\n")
assert passed(0, "RESULTADO 40/40")
for error in ("MAL estación", "ERR visor", "XX capa", "?? desconocida", "RESULTADO 39/40",
              "Traceback (most recent call last):", "TOTAL 0 / 0"):
    assert not passed(0, "OK primero\n" + error)
assert not passed(1, "OK datos")
assert not passed(0, "")
print("11 / 11")
