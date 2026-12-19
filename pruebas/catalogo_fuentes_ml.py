import json
from pathlib import Path
from tempfile import TemporaryDirectory

from owen.core import countries as c
from owen.core import source_catalog as cat

raw = json.loads(cat.FILE.read_text(encoding="utf-8"))
base = cat.bundled()
assert set(base) == {"pe", "br", "ar", "co"}
ar = raw["countries"]["ar"]
ar["server"] += "/actualizado"
ar["index"]["url"] = ar["server"]
ar["folder"] = "../../ign"
calls = []


def download():
    calls.append(1)
    return json.dumps(raw).encode()


with TemporaryDirectory() as folder:
    updated = cat.load(folder, True, download)
    assert updated["ar"]["server"] == ar["server"]
    assert updated["ar"]["folder"] == "IGN_Argentina"
    assert cat.load(folder, True, download) == updated and len(calls) == 1
    previous = c.COUNTRIES
    try:
        c.load_catalog(folder)
        urls = []

        def fake(url):
            urls.append(url)
            return b'{"features":[]}'

        c.fetch_layer(c.COUNTRIES["ar"]["themes"]["rios"][0], [-60, -39, -59, -38], opener=fake)
        assert urls[0].startswith(ar["server"] + "?")
    finally:
        c.COUNTRIES = previous
    for bad in (b"{", b"[]" , b"x" * (cat.LIMIT+1), b'{"version":1}', b'null',
                download().replace(b"https://wms.ign.gob.ar", b"http://example.org"),
                download().replace(b"mapas.igac.gov.co", b"127.0.0.1"),
                download().replace(b"ign:cartas_50000", b"ign:cartas/50")):
        (Path(folder) / "fuentes.check").unlink()
        assert cat.load(folder, True, lambda: bad) == updated
        assert cat.load(folder) == updated
    (Path(folder) / "fuentes.json").write_bytes(b"{")
    assert cat.load(folder) == base
print("OK 22 BAD 0")
