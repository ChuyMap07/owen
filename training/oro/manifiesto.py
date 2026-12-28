"""Un renglón por carta: de qué PDF salió, con qué lector y qué se leyó. Avisa de los GeoPackage hechos con otro lector o corridos por el datum.

    python training/oro/manifiesto.py salida.csv <carpeta de .gpkg y .json regenerados> <carpetas con los PDF, separadas por ;> [<carpetas de .gpkg anteriores, separadas por ;>]
"""
import collections
import csv
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

from osgeo import ogr

ogr.UseExceptions()
HERE = os.path.dirname(os.path.abspath(__file__))
KEY = re.compile(r"([A-I]\d\d-[A-F]\d\d)")
READER = ("pdfmap", "structures", "structure_symbols")
KINDS = ("falla", "falla_normal", "falla_inversa", "falla_lateral", "falla_fractura", "fractura", "cabalgadura", "lineamiento")


def reader():
    """Versión del complemento y huella del código que lee las cartas: dos GeoPackage sólo se comparan si coincide."""
    core = os.path.join(HERE, "..", "..", "owen", "core")
    mark = hashlib.sha256(b"".join(open(os.path.join(core, n + ".py"), "rb").read() for n in READER)).hexdigest()[:12]
    version = re.search(r"^version=(.+)$", open(os.path.join(core, "..", "metadata.txt"), encoding="utf-8").read(), re.M)[1]
    commit = subprocess.run(["git", "-C", HERE, "log", "-1", "--format=%h", "--"] + [os.path.join(core, n + ".py") for n in READER], capture_output=True, text=True).stdout.strip()
    return version, commit, mark


def files(folders, ending):
    return {KEY.search(os.path.basename(f))[1]: f for d in (folders or "").split(";") if d for f in glob.glob(os.path.join(d, "*" + ending)) if KEY.search(os.path.basename(f))}


def content(path):
    ds = ogr.Open(path)
    units, lines = ds.GetLayerByName("unidades"), ds.GetLayerByName("estructuras")
    count, km = collections.Counter(), collections.Counter()
    for f in lines or []:
        count[f["tipo"]] += 1
        km[f["tipo"]] += f.GetGeometryRef().Length() / 1000
    return {"unidades": len(units), "extension": units.GetExtent(), "tipos": count, "km": km}


def edition(pdf):
    try:
        import pymupdf
        page = pymupdf.open(pdf)
        text = page[0].get_text()
        m = re.search(r"EDICI[ÓO]N[^\n]{0,40}?\b((?:19|20)\d\d)\b|\b((?:19|20)\d\d)\b[^\n]{0,30}EDICI", text, re.I)
        made = (page.metadata.get("creationDate") or "")[2:10]
        return (m[1] or m[2]) if m else "", made
    except ImportError:
        return "", ""


def main(out, new, pdfs, old=""):
    version, commit, mark = reader()
    news, pdf, olds = files(new, ".gpkg"), files(pdfs, ".pdf"), files(old, ".gpkg")
    rows = []
    for key in sorted(news):
        info = json.load(open(news[key][:-5] + ".json", encoding="utf-8"))
        c = content(news[key])
        blob = open(pdf[key], "rb").read()
        year, made = edition(pdf[key])
        faults = {k: v for k, v in c["tipos"].items() if re.match("falla|fractura|cabalg|lineamiento", k or "")}
        row = {"carta": key, "fuente": "https://mapserver.sgm.gob.mx/Cartas_Online/geologia/" + os.path.basename(pdf[key]), "edicion": year, "pdf_creado": made,
               "pdf_sha256": hashlib.sha256(blob).hexdigest(), "pdf_bytes": len(blob), "lector": version, "lector_commit": commit, "lector_huella": mark,
               "parametros": "target=ITRF2008; ocr=si; mediciones=no", "datum": info["datum"], "datum_leido": info["datum_found"], "desplazamiento": info["shift"] or "",
               "epsg": info["epsg_out"], "zona_utm": info["epsg_out"] - 6366 + 11, "error_m": round(info["rms_m"], 2), "unidades": c["unidades"],
               "fallas": sum(faults.values()), "km_fallas": round(sum(c["km"][k] for k in faults), 1), "tipos": "; ".join("%s %d" % kv for kv in c["tipos"].most_common())}
        if old:
            row.update(anterior="", corrida_x_m="", corrida_y_m="", fallas_antes="", estado="sin version anterior")
            if key in olds:
                b = content(olds[key])
                dx, dy = c["extension"][0] - b["extension"][0], c["extension"][2] - b["extension"][2]
                was = sum(v for k, v in b["tipos"].items() if re.match("falla|fractura|cabalg|lineamiento", k or ""))
                state = "identica" if max(abs(dx), abs(dy)) < 0.5 and b["tipos"] == c["tipos"] else "obsoleta: datum" if max(abs(dx), abs(dy)) >= 0.5 else "obsoleta: lector"
                row.update(anterior=os.path.basename(olds[key]), corrida_x_m=round(dx, 1), corrida_y_m=round(dy, 1), fallas_antes=was, estado=state)
        rows.append(row)
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "cartas;", dict(collections.Counter(r.get("estado", "") for r in rows)), "; datum", dict(collections.Counter((r["datum"], bool(r["desplazamiento"])) for r in rows)))


if __name__ == "__main__":
    main(*sys.argv[1:])
