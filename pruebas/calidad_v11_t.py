"""La calidad declarada nunca supera las comprobaciones de la muestra."""
import json
from types import SimpleNamespace
from owen.core.result_review import compare, _local
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider

vec = dict(valid=True, kind="vector", crs="EPSG:32614", count=500, sample=128, empty=0, invalid=0, complex=0)
notes, warnings = compare(vec, dict(count=500))
assert not warnings and "128" in " ".join(notes)
assert compare(vec, dict(count=501))[1]
assert not compare(vec, dict(count=-1))[1]
assert compare(vec, dict(crs="EPSG:6372"))[1]
assert compare(dict(vec, geographic=True), dict(metric=True))[1]
assert compare(dict(vec, bad_extent=True))[1]
assert compare(dict(vec, empty=1))[1]
assert compare(dict(vec, invalid=2))[1]
assert "sin validar" in " ".join(compare(dict(vec, complex=3))[0])
assert not compare(dict(valid=True, kind="table"))[1]
assert compare(dict(valid=False))[1]
assert "parcial" in " ".join(compare(dict(vec, skipped=True))[0])
for source in ("https://ejemplo/datos.tif", "/vsicurl/ejemplo.tif", "/tmp/source.vrt", "//host/test.gpkg"):
    assert not _local(SimpleNamespace(providerType=lambda: "gdal", source=lambda: source))
raster = dict(valid=True, crs="EPSG:32614", kind="raster", sample=4096, used=1, min=120, max=120)
assert compare(raster, {"slope": "degrees"})[1]
assert not compare(raster, {"slope": "percent"})[1]
assert compare(dict(raster, min=-1), {"slope": "percent"})[1]
assert compare(dict(raster, used=0))[1]
assert not compare(raster)[1]
for lang, text, args in (("es", "Verifica el último resultado", {}),
                         ("en", "Check the active layer", {"layer": "capa activa"}),
                         ("pt", "Verifique o último resultado", {}),
                         ("fr", "Vérifie la couche active", {"layer": "capa activa"})):
    model = HybridProvider(RulesProvider())
    model.reply_lang = lang
    answer = json.loads(model.chat([{"role": "user", "content": text}]))
    assert answer.get("steps") == [{"tool": "verify_result", "args": args}], answer
print("25 / 25")
