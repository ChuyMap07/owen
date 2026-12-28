"""Zonas de alteración de una carta del SGM, con el lector del PR 195 (`owen/core/alteration.py`) sin cambios.

    python training/oro/alteracion_leer.py <carta.pdf> <carta.json> <salida.json>

carta.json es lo que deja el lector de Owen (frame, T, shift, epsg_src, epsg_out). La salida, {"epsg": …, "zonas": [WKT, …]}, está en el mismo
sistema que las medidas de la carta. Una carta sin rayado deja una lista vacía, y cuenta en la prueba."""
import json
import os
import sys

import pymupdf
from osgeo import ogr, osr

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from owen.core import alteration

osr.UseExceptions()
ogr.UseExceptions()


def read(pdf, info):
    """[WKT] de las zonas de la carta, en `info["epsg_out"]`."""
    t, (x0, y0, x1, y1) = info["T"], info["frame"]
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)):
        ring.AddPoint_2D(t[0] * x + t[1] * y + t[2], t[3] * x + t[4] * y + t[5])
    sheet = ogr.Geometry(ogr.wkbPolygon)
    sheet.AddGeometry(ring)
    found = alteration.extract(pymupdf.open(pdf)[0].get_drawings(), {"T": t, "frame": info["frame"], "clip": sheet})
    refs = []
    for code in (info["epsg_src"], info["epsg_out"]):
        refs.append(osr.SpatialReference())
        refs[-1].ImportFromEPSG(int(code))
        refs[-1].SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    go, out = osr.CoordinateTransformation(*refs), []
    for g, _labels in found:
        if info["shift"]:                                    # el desplazamiento oficial que trae la propia carta
            wkb = ogr.CreateGeometryFromWkt(g.ExportToWkt())
            move(wkb, *info["shift"])
            g = wkb
        else:
            g.Transform(go)
        out.append(g.ExportToWkt())
    return out


def move(g, dx, dy):
    if g.GetGeometryCount():
        for i in range(g.GetGeometryCount()):
            move(g.GetGeometryRef(i), dx, dy)
    else:
        for i in range(g.GetPointCount()):
            x, y = g.GetPoint(i)[:2]
            g.SetPoint_2D(i, x + dx, y + dy)


def main(pdf, sheet, out):
    with open(sheet, encoding="utf-8") as fh:
        info = json.load(fh)
    zones = read(pdf, info)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"epsg": int(info["epsg_out"]), "zonas": zones}, fh)
    print(os.path.basename(out)[:-5], len(zones), "zonas, %.1f km2" % sum(ogr.CreateGeometryFromWkt(z).GetArea() / 1e6 for z in zones), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
