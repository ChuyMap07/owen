"""Contrastar los diez índices contra los metadatos de una ventana Landsat y otra Sentinel-2.

Ejecutar con el Python de QGIS. Entrada: una carpeta por producto sin mezclar escenas.
No se escriben bandas ni se modifica el proyecto. Para Sentinel se requiere la misma extensión
a 10 y 20 m. Los índices con SWIR se evalúan a 20 m con B8A y medias de 2 x 2 para el visible.
"""
import argparse
import re
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from osgeo import gdal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen.tools.reflectance import calculate


def single(root, suffix):
    found = [p for p in root.rglob("*") if p.name.upper().endswith(suffix.upper())]
    if len(found) != 1:
        raise ValueError("Se esperaba un archivo terminado en " + suffix)
    return found[0]


def reference(index, a):
    x, y = a[:2]
    top, bottom = x-y, x+y
    if index == "savi":
        top, bottom = 1.5*(x-y), x+y+0.5
    if index == "evi":
        top, bottom = 2.5*(x-y), x+6*y-7.5*a[2]+1
    if index == "bsi":
        top, bottom = (x+y)-(a[2]+a[3]), x+y+a[2]+a[3]
    return np.divide(top, bottom, out=np.full_like(top, np.nan), where=np.abs(bottom) > 1e-12)


def window(path, x, y, size):
    ds = gdal.Open(str(path))
    if not (0 <= x <= ds.RasterXSize-size and 0 <= y <= ds.RasterYSize-size):
        raise ValueError("La ventana no cabe en " + path.name)
    mem = gdal.Translate("", ds, format="MEM", srcWin=[x, y, size, size])
    mem.SetDescription(str(path))
    return mem


def verify(folder, sensor, x, y, size, scratch):
    sentinel = sensor == "S2"
    bands = (dict(blue="02", green="03", red="04", nir="08", swir1="11", swir2="12") if sentinel else
             dict(blue="2", green="3", red="4", nir="5", swir1="6", swir2="7"))
    if sentinel:
        xml = ET.parse(single(folder, "MTD_MSIL2A.xml"))
        quant = float(xml.find(".//{*}BOA_QUANTIFICATION_VALUE").text)
        offsets = {int(e.get("band_id")): float(e.text) for e in xml.findall(".//{*}BOA_ADD_OFFSET")}
        order = "01 02 03 04 05 06 07 08 8A 09 10 11 12".split()
        if x % 2 or y % 2 or size % 2:
            raise ValueError("Usa píxeles pares para alinear la malla de 20 m.")
        quality = single(folder, "_SCL_20m.tif")
    else:
        text = single(folder, "_MTL.txt").read_text(encoding="utf8")
        block = text.split("GROUP = LEVEL2_SURFACE_REFLECTANCE_PARAMETERS", 1)[1].split("END_GROUP", 1)[0]
        mtl = dict(re.findall(r"(\w+) = (\S+)", block))
        quality = single(folder, "_QA_PIXEL.TIF")
    # Sólo archivos locales de una escena. Leer la máscara una vez sin reutilizar la máscara de Owen.
    qa = gdal.Open(str(quality))
    if not sentinel:
        # El lector busca QA_PIXEL junto a la banda. Usar la misma ventana, sin alterar los archivos del usuario.
        gdal.Translate(str(scratch / quality.name), qa, srcWin=[x, y, size, size])
    q = (qa.ReadAsArray(x//2, y//2, size//2, size//2) if sentinel else qa.ReadAsArray(x, y, size, size))
    valid = (np.isin(q, [2, 4, 5, 6, 7, 11]) if sentinel else
             np.logical_and.reduce([(q & (1 << bit)) == 0 for bit in range(5)]))
    for index, roles in (("ndvi", "nir red"), ("savi", "nir red"), ("evi", "nir red blue"),
                         ("ndwi", "green nir"), ("mndwi", "green swir1"), ("ndsi", "green swir1"),
                         ("ndbi", "swir1 nir"), ("ndmi", "nir swir1"), ("nbr", "nir swir2"),
                         ("bsi", "swir1 red nir blue")):
        coarse = sentinel and "swir" in roles
        inputs, arrays = {}, []
        for role in roles.split():
            num = "8A" if role == "nir" and coarse else bands[role]
            ratio = 2 if num in ("8A", "11", "12") else 1
            suffix = "_B%s_%dm.tif" % (num, 10*ratio) if sentinel else "_SR_B%s.TIF" % num
            src = single(folder, suffix)
            ds = window(src, x//ratio, y//ratio, size//ratio)
            if not sentinel:
                ds.SetDescription(str(scratch / src.name))
            if coarse and ratio == 1:
                # Conservar la codificación entera y la calibración del XML del producto.
                ds = gdal.Translate("", ds, format="MEM", width=size//2, height=size//2, resampleAlg="average")
                ds.SetDescription(str(src))
            dn = ds.ReadAsArray().astype(float)
            if sentinel:
                mask = valid if coarse else np.repeat(np.repeat(valid, 2, axis=0), 2, axis=1)
                ref = (dn + offsets[order.index(num)]) / quant
            else:
                mask = valid
                ref = dn * float(mtl["REFLECTANCE_MULT_BAND_" + num]) + float(mtl["REFLECTANCE_ADD_BAND_" + num])
            arrays.append(np.where(mask & (dn != 0), ref, np.nan))
            inputs[role] = (ds, 1)
        expected = reference(index, arrays)
        got, notes = calculate(index, inputs)
        if not all(("SCL" if sentinel else "QA_PIXEL") in note for note in notes[:len(inputs)]):
            raise AssertionError("No se aplicó la máscara de calidad.")
        np.testing.assert_allclose(got, expected, rtol=1e-6, atol=1e-6, equal_nan=True)
        print(sensor, index, int(np.isfinite(got).sum()), got.size, "%.3g" % np.nanmax(np.abs(got-expected)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sensor", choices=("L9", "S2"))
    parser.add_argument("carpeta", type=Path)
    parser.add_argument("--ventana", nargs=3, type=int, metavar=("X", "Y", "LADO"), default=(0, 0, 1024))
    args = parser.parse_args()
    gdal.UseExceptions()
    with tempfile.TemporaryDirectory() as temp:
        verify(args.carpeta, args.sensor, *args.ventana, Path(temp))
