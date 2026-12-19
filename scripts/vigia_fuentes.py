"""Consultas de identificación y formato. No instala Owen ni abre QGIS."""
import datetime as dt
import json
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen.core import conabio, countries, inegi, sgm, smn, ssn

OK = "disponible"
FAIL = "error"
SKIP = "no verificable desde GitHub"
MEXICO = {"INEGI", "SGM", "SMN", "CONABIO", "SSN"}


def read(url):
    req = urllib.request.Request(url, headers={"User-Agent": inegi.UA})
    with urllib.request.urlopen(req, timeout=20, context=countries._ssl_context()) as response:
        return response.read(512000)


def ficha():
    return bool(json.loads(read(inegi.FICHA_API % "794551151600"))["info"]["generales"])


def geologia():
    return bool(json.loads(read(sgm.SERVICE + "?f=json"))["layers"])


def estaciones():
    return read(smn.CATALOG_URL).startswith(b"PK\x03\x04")


def biodiversidad():
    return conabio.exists(read(conabio.describe_url("ramsar16gw")).decode("utf-8", "replace"))


def recientes():
    content = read(ssn.RSS_URL).lower()
    return b"<rss" in content and b"<channel" in content


def wfs(key):
    source = countries.COUNTRIES[key]
    params = {"service": "WFS", "request": "DescribeFeatureType", "version": "1.1.0",
              "typeName": source["themes"]["rios"][0][1]}
    return conabio.exists(read(source["server"] + "?" + urllib.parse.urlencode(params)).decode("utf-8", "replace"))


def brasil():
    return wfs("br")


def argentina():
    return wfs("ar")


def arcgis(key):
    layer = countries.COUNTRIES[key]["themes"]["curvas"][0][1]
    return bool(json.loads(read(layer + "?f=json"))["fields"])


def peru():
    return arcgis("pe")


def colombia():
    return arcgis("co")


def usgs():
    return read(ssn.USGS_URL + "?format=csv&limit=1").startswith(b"time,latitude,longitude,depth,mag,")


def emsc():
    return read(ssn.EMSC_URL + "?format=text&limit=1").lower().startswith(b"#eventid|time|latitude|longitude")


PROBES = {"INEGI": ficha, "SGM": geologia, "SMN": estaciones, "CONABIO": biodiversidad, "SSN": recientes,
          "IBGE": brasil, "IGN Argentina": argentina, "IGN Perú": peru, "IGAC": colombia, "USGS": usgs, "EMSC": emsc}


def check(name, probe):
    try:
        return OK if probe() else FAIL
    except urllib.error.HTTPError as exc:
        if name in MEXICO and exc.code in (403, 451):
            return SKIP
    except (KeyError, IndexError, TypeError, ValueError, OSError):
        pass
    return FAIL


def repeated(current, previous, today):
    if previous.get("date") != (today - dt.timedelta(days=7)).isoformat():
        return []
    return sorted(k for k, status in current.items() if status == FAIL and previous["results"].get(k) == FAIL)


def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    path = Path("vigia/estado.json")
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    current = {}
    for name, probe in PROBES.items():
        current[name] = check(name, probe)
        print(name, current[name], flush=True)
    failures = repeated(current, previous, today)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"date": today.isoformat(), "results": current}), encoding="utf-8")
    path.with_name("avisos.json").write_text(json.dumps(failures), encoding="utf-8")


if __name__ == "__main__":
    main()
