"""Los fallos aislados, intervalos incompletos y bloqueos regionales no crean avisos."""
from datetime import date
from urllib.error import HTTPError
from unittest.mock import patch
from scripts import vigia_fuentes as v

today = date(2026, 12, 14)
previous = {"date": "2026-12-07", "results": {"IGAC": v.FAIL, "INEGI": v.FAIL, "SMN": v.OK}}
current = {"IGAC": v.FAIL, "INEGI": v.SKIP, "SMN": v.FAIL}
assert v.repeated(current, previous, today) == ["IGAC"]
assert not v.repeated(current, {}, today)
assert not v.repeated(current, previous, date(2026, 12, 21))
assert not v.repeated(current, previous, date(2026, 12, 7))
assert len(v.PROBES) == 11
with patch.object(v, "read", return_value=b"<html>error</html>"):
    assert all(v.check(name, probe) == v.FAIL for name, probe in v.PROBES.items())
with patch.object(v, "read", side_effect=HTTPError("url", 403, "", {}, None)):
    assert v.check("SMN", v.estaciones) == v.SKIP
    assert v.check("IGAC", v.colombia) == v.FAIL
with patch.object(v, "read", return_value=b'{"layers": [1]}'):
    assert v.check("SGM", v.geologia) == v.OK
print("9 / 9")
