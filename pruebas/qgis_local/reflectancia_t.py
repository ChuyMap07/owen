"""Regresión radiométrica reproducible con GDAL y QGIS, sin imágenes externas."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsProject, QgsRasterLayer
from owen.tools.qgis_tools import QgisTools
from owen.tools.reflectance import _parse_xml, calculate, compatible
from owen.tools.registry import ToolError


def raster(path, values, kind=gdal.GDT_UInt16, start=500000, scale=None, grid=(4, 1, 30)):
    width, height, size = grid
    data = np.array(values, dtype="float64").reshape(-1, height, width)
    ds = gdal.GetDriverByName("GTiff").Create(str(path), width, height, len(data), kind)
    ds.SetGeoTransform((start, size, 0, 2100000, 0, -size))
    s = osr.SpatialReference()
    s.ImportFromEPSG(32614)
    ds.SetProjection(s.ExportToWkt())
    for i, a in enumerate(data, 1):
        b = ds.GetRasterBand(i)
        if scale:
            b.SetScale(scale[0])
            b.SetOffset(scale[1])
        b.WriteArray(a)
    ds.FlushCache()
    return ds


def reject(func, *args):
    try:
        func(*args)
    except ToolError:
        return
    raise AssertionError("Se aceptaron datos incompatibles")


def test(folder):
    root = Path(folder)
    for encoding in ("utf-8", "utf-16"):
        reject(_parse_xml, (" " * 5000 + "<!DOCTYPE producto><producto/>").encode(encoding))
    reject(_parse_xml, "<producto>")
    assert _parse_xml("<producto><nombre>Datos</nombre></producto>").findtext("nombre") == "Datos"
    scene = "LC09_L2SP_027046_20250301_20250306_02_T1"
    tools = QgisTools(None)
    run = tools.registry.execute
    path = lambda b: root / (scene + "_SR_B%d.TIF" % b)
    dn = [11000, 9000, 13000, 10000, 18000, 16000, 14000]
    for i, v in enumerate(dn, 1):
        raster(path(i), [v, v, v, 0])
    raster(root / (scene + "_QA_PIXEL.TIF"), [64, 8, 16, 1])
    project = QgsProject.instance()
    def layer(p):
        l = QgsRasterLayer(str(p), p.stem)
        assert l.isValid()
        return project.addMapLayer(l).id()
    nir, red = layer(path(5)), layer(path(4))
    key = run("ndvi", {"nir": nir, "red": red})["layer_id"]
    ds = gdal.Open(project.mapLayer(key).source())
    assert ds.GetMetadataItem("OWEN_INDEX") == "NDVI"
    assert "QA_PIXEL" in ds.GetMetadataItem("OWEN_METHOD")
    v = ds.ReadAsArray()[0]
    assert abs(v[0] - 0.5945945946) < 1e-6 and np.all(v[1:] == -9999), v
    reject(run, "ndvi", {"nir": red, "red": nir})
    run("load_landsat", {"folder": folder, "name": "Pila"})
    _, b, g, r, n, s, t = [x * 0.0000275 - 0.2 for x in dn]
    ratio = lambda x, y: (x - y) / (x + y)
    values = dict(ndvi=ratio(n, r), ndwi=ratio(g, n), mndwi=ratio(g, s), ndsi=ratio(g, s),
                  ndbi=ratio(s, n), ndmi=ratio(n, s), nbr=ratio(n, t), bsi=ratio(s+r, n+b),
                  evi=2.5*(n-r)/(n+6*r-7.5*b+1), savi=1.5*(n-r)/(n+r+0.5))
    for name, target in values.items():
        result = run("spectral_index", {"layer": "Pila", "index": name})
        pixels = gdal.Open(result["path"]).ReadAsArray()[0]
        assert abs(pixels[0]-target) < 1e-6 and np.all(pixels[1:] == -9999), (name, pixels)
    # Reflectancia ya corregida, denominador cero y escala GDAL explícita.
    f = raster(root/"flotante.tif", [[n, 0, n, n], [r, 0, r, r]], gdal.GDT_Float32)
    calc = lambda d: calculate("ndvi", {"nir": (d, 1), "red": (d, 2)})[0][0]
    assert np.isnan(calc(f)[1]) and np.isclose(calc(f)[0], v[0])
    u = raster(root/"escalado.tif", [[18000]*4, [10000]*4], scale=(0.0000275, -0.2))
    assert np.isclose(calc(u)[0], v[0])
    # Guardar DN como Float32 y renombrar el archivo no convierte los valores en reflectancia.
    raw = [[18000]*4, [10000]*4]
    reject(calc, raster(root/"renombrado.tif", raw, gdal.GDT_Float32))
    scaled = raster(root/"corregido.tif", raw, gdal.GDT_Float32, scale=(0.0000275, -0.2))
    assert np.isclose(calc(scaled)[0], v[0])
    notes = calculate("ndvi", {"nir": (f, 1), "red": (f, 2)})[1]
    assert any("provisional" in note for note in notes) and any("sin máscara" in note for note in notes)
    generic = raster(root/"digital.tif", raw)
    reject(calculate, "ndvi", {"nir": (f, 1), "red": (generic, 2)})
    other = raster(root/"otra.tif", [1]*4, start=500001)
    reject(calculate, "ndvi", {"nir": (f, 1), "red": (other, 1)})
    reject(calc, raster(root/"vacio.tif", [0]*8))
    reject(compatible, ["Landsat L1 TOA", "Landsat L2 SR"])
    l1 = scene.replace("L2SP", "L1TP")
    inputs = {k: (raster(root/(l1 + "_B%d.TIF" % i), [dn[i-1]]*4), 1)
              for k, i in (("nir", 5), ("red", 4))}
    reject(calculate, "ndvi", inputs)
    (root/(l1+"_MTL.txt")).write_text("SUN_ELEVATION = 30\n" + "".join(
        "REFLECTANCE_MULT_BAND_%d = 0.00002\nREFLECTANCE_ADD_BAND_%d = -0.1\n" % (i, i) for i in (4, 5)))
    assert np.isclose(calculate("ndvi", inputs)[0][0, 0], ratio(.52, .2))
    prefix = "T14QMG_20250101T120000"
    (root/"MTD_MSIL2A.xml").write_text(
        '<root><BOA_QUANTIFICATION_VALUE>10000</BOA_QUANTIFICATION_VALUE>'
        '<BOA_ADD_OFFSET band_id="7">-1000</BOA_ADD_OFFSET>'
        '<BOA_ADD_OFFSET band_id="3">-1000</BOA_ADD_OFFSET></root>')
    inputs = {k: (raster(root/(prefix + "_B0%d_10m.tif" % i), [x]*4), 1)
              for k, i, x in (("nir", 8, 6000), ("red", 4, 2000))}
    raster(root/(prefix+"_SCL_20m.tif"), [4, 9, 3, 11])
    out = calculate("ndvi", inputs)[0][0]
    assert np.allclose(out, [2/3, np.nan, np.nan, 2/3], equal_nan=True), out
    # La máscara de 20 m tiene que cubrir bloques de 2 × 2 píxeles de 10 m en la estructura SAFE.
    safe = root / "producto.SAFE"
    data = safe / "GRANULE" / "tesela" / "IMG_DATA"
    for resolution in ("R10m", "R20m"):
        (data / resolution).mkdir(parents=True)
    inputs = {k: (raster(data / "R10m" / (prefix + "_B0%d_10m.tif" % i), [x]*8, grid=(4, 2, 10)), 1)
              for k, i, x in (("nir", 8, 6000), ("red", 4, 2000))}
    reject(calculate, "ndvi", inputs)  # No tomar el XML de otro producto fuera de la carpeta SAFE.
    (safe / "MTD_MSIL2A.xml").write_bytes((root / "MTD_MSIL2A.xml").read_bytes())
    clear, notes = calculate("ndvi", inputs)
    assert np.allclose(clear, 2/3) and all("sin máscara" in note for note in notes)
    raster(data / "R20m" / (prefix + "_SCL_20m.tif"), [4, 9], grid=(2, 1, 20))
    masked, notes = calculate("ndvi", inputs)
    assert all("SCL" in note for note in notes)
    assert np.allclose(masked[:, :2], 2/3) and np.isnan(masked[:, 2:]).all()
    # Un píxel extremo calibrado no invalida una escena entera. Sin escala conserva la protección.
    blue = raster(root / "azul.tif", [23000, 1000, 4000, 7000], scale=(0.0001, -0.1))
    red = raster(root / "rojo.tif", [4000]*4, scale=(0.0001, -0.1))
    nir = raster(root / "nir.tif", [6000]*4, scale=(0.0001, -0.1))
    evi, notes = calculate("evi", {"nir": (nir, 1), "red": (red, 1), "blue": (blue, 1)})
    assert np.isclose(evi[0, 0], 2.5*(.5-.3)/(.5+6*.3-7.5*2.2+1))
    assert any("fuera de [-2, 2]" in n for n in notes)
    unknown = raster(root / "sin_escala.tif", [23000]*4)
    reject(calculate, "savi", {"nir": (unknown, 1), "red": (unknown, 1)})
    print("OK · 10 índices, Landsat L1/L2, Sentinel-2 SAFE, QA_PIXEL, SCL a 20 m, escalas y mallas")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
