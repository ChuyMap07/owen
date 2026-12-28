"""¿Qué líneas de la carta delatan una mina ya conocida? Cuántas pasan a menos de 60 m de un símbolo con oro, contra los símbolos corridos 1.5 km.

    python training/oro/fracturas.py <carpeta de .gpkg> <carpeta de sitios .csv>"""
import collections
import csv
import glob
import math
import os
import random
import sys

from osgeo import ogr

NEAR, SHIFT, SHORT = 60.0, 1500.0, 900.0


def cloud(points):
    out = ogr.Geometry(ogr.wkbMultiPoint)
    for x, y in points:
        p = ogr.Geometry(ogr.wkbPoint)
        p.AddPoint_2D(x, y)
        out.AddGeometry(p)
    return out


def main(charts, sites):
    random.seed(0)
    count = collections.defaultdict(lambda: [0, 0, 0])
    for f in sorted(glob.glob(os.path.join(sites, "*.csv"))):
        with open(f, encoding="utf-8") as fh:
            mines = [(float(r["x"]), float(r["y"])) for r in csv.DictReader(fh) if r["au"] == "1" and r["evidencia"] == "simbolo"]
        ds = ogr.Open(os.path.join(charts, os.path.basename(f)[:-4] + ".gpkg"))
        layer = ds.GetLayerByName("estructuras") if ds else None
        if not mines or layer is None:
            continue
        here = cloud(mines)
        for line in layer:
            g, a = line.GetGeometryRef(), random.random() * 2 * math.pi
            c = count[line["tipo"] + (", menos de 900 m" if g.Length() < SHORT else "")]
            c[0] += 1
            c[1] += g.Distance(here) < NEAR
            c[2] += g.Distance(cloud([(x + SHIFT * math.cos(a), y + SHIFT * math.sin(a)) for x, y in mines])) < NEAR
    print("%-42s %7s %10s %14s" % ("línea", "cuántas", "junto a Au", "con el corrido"))
    for name, (n, near, moved) in sorted(count.items(), key=lambda v: -v[1][1]):
        if n > 40:
            print("%-42s %7d %5d %.1f%% %7d %.1f%%" % (name, n, near, 100 * near / n, moved, 100 * moved / n))


if __name__ == "__main__":
    main(*sys.argv[1:3])
