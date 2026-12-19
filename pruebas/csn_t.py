"""CSV sintético. No se distribuyen observaciones del CSN."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen.core import csn
from owen.providers.rules import parse_intent

raw = (b"datetime,lon,lat,depth,mag,mag_error,mag_type,mag_agency,author,id_ori,MWconv\n"
       b"2020-02-02 04:30:00,-71,-33,,5.9,,Mb,,X,001,5.5\n"
       b"2021-01-01 02:22:00,-72,-31,13,4,,Mw,,Y,002,4.0\n")
rows, first, last = csn.parse(raw, "2020-02-01", "2020-02-03")
assert (first, last, len(rows)) == ("2020-02-02", "2021-01-01", 1)
assert rows[0]["profundidad"] is None and rows[0]["magnitud"] == 5.5
assert rows[0]["fecha_utc"] == "2020-02-02T04:30:00"
assert rows[0]["fuente"] == "CSN"
assert csn.parse(raw, "2023-01-01", "2023-12-31")[0] == []
for broken in (b"<html>", b"datetime,lon,lat,depth,MWconv,id_ori\n"):
    try:
        csn.parse(broken, "2020-01-01", "2021-01-01")
    except ValueError:
        continue
    raise AssertionError("Se aceptó una respuesta inválida")
for text, source in (("sismos del CSN de Chile en 2020", "csn"), ("sismos de Chile en 2020", "usgs")):
    plan = parse_intent(text, "")[1]["steps"][0]
    assert plan["args"]["provider"] == source
assert parse_intent("sismos del CSN de Perú", "")[0] == "ask_info"
print("10 / 10")
