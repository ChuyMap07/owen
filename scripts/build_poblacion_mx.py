"""Arma las tablas y contornos de `owen/resources/censo_mx/` (mapas de población de México) con archivos de INEGI.

Uso:
    python3 scripts/build_poblacion_mx.py --iter2020 <carpeta con iter_XX_cpv2020_csv.zip o iter_nalcsv20.zip>
        --iter2010 <carpeta con iter_XXdbf10.zip> --marco <carpeta con 00ent.shp y 00mun.shp>
        --migracion <migracion_2020.csv: CVE,INMIG,EMIG,SALDO> [--out owen/resources/censo_mx]

- ITER 2020: una fila por localidad, con los totales del municipio (LOC=0000) y del estado (MUN=000) y del país
  (ENTIDAD=00). Se guardan sólo las columnas que usan los mapas.
- ITER 2010 (DBF por estado): población total de estados y municipios en 2010 (para el crecimiento).
- Marco Geoestadístico integrado: contornos simplificados (estados 800 m, municipios 250 m) en EPSG:6372, con la
  superficie calculada ANTES de simplificar.
Sólo usa la biblioteca estándar y GDAL/OGR (el de QGIS sirve).
"""

import argparse
import csv
import glob
import io
import os
import re
import struct
import sys
import zipfile

KEEP = ["POBTOT", "POBFEM", "POBMAS", "P_3YMAS", "P3YM_HLI", "POB_AFRO", "P_5YMAS", "P_12YMAS", "PEA", "POCUPADA",
        "PDESOCUP", "PRESOE15", "PNACOE"]
AGES = ["0A4", "5A9", "10A14", "15A19", "20A24", "25A29", "30A34", "35A39", "40A44", "45A49", "50A54", "55A59",
        "60A64", "65A69", "70A74", "75A79", "80A84", "85YMAS"]
PYR = ["P_%s_%s" % (g, s) for g in AGES for s in ("M", "F")]


def num(v):
    v = (v or "").strip()
    if v in ("", "*", "N/D"):
        return None
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return None


def dms(text):
    """«102°17'46.659" W» → grados decimales (negativo al oeste/sur)."""
    m = re.match(r"\s*(\d+)\D+(\d+)\D+([\d.]+)\D*([NSEWO])?", text or "")
    if not m:
        return None
    d = int(m.group(1)) + int(m.group(2)) / 60.0 + float(m.group(3)) / 3600.0
    west = re.search(r"[WOS]\s*$", text.strip()) is not None
    return round(-d if west else d, 6)


def iter_rows(zpath):
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv") and "diccionario" not in n.lower()]
        names.sort(key=lambda n: ("conjunto_de_datos" not in n.lower(), n))
        raw = z.read(names[0])
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    for row in csv.DictReader(io.StringIO(text)):
        yield {k.strip().upper(): v for k, v in row.items() if k}


def read_2020(folder):
    states, muns, locs = {}, {}, {}
    zips = sorted(glob.glob(os.path.join(folder, "*.zip")))
    if not zips:
        sys.exit("No hay ZIP del ITER 2020 en %s" % folder)
    for z in zips:
        for row in iter_rows(z):
            ent, mun, loc = row["ENTIDAD"].zfill(2), row["MUN"].zfill(3), row["LOC"].zfill(4)
            pob = num(row.get("POBTOT"))
            if mun == "000" and loc == "0000":
                rec = {"CVEGEO": ent, "NOMBRE": row.get("NOM_ENT", "").strip()}
                rec.update({k: num(row.get(k)) for k in KEEP + PYR})
                if ent == "00":
                    rec["NOMBRE"] = "Estados Unidos Mexicanos"
                states[ent] = rec
            elif loc == "0000":
                rec = {"CVEGEO": ent + mun, "NOMBRE": row.get("NOM_MUN", "").strip(),
                       "ENTIDAD": row.get("NOM_ENT", "").strip()}
                rec.update({k: num(row.get(k)) for k in KEEP})
                muns[ent + mun] = rec
            elif loc not in ("9998", "9999") and pob and pob >= 2500:
                locs[ent + mun + loc] = {"CVEGEO": ent + mun + loc, "NOMBRE": row.get("NOM_LOC", "").strip(),
                                         "MUNICIPIO": row.get("NOM_MUN", "").strip(),
                                         "ENTIDAD": row.get("NOM_ENT", "").strip(), "POBTOT": pob,
                                         "LON": dms(row.get("LONGITUD")), "LAT": dms(row.get("LATITUD"))}
    for key, rec in locs.items():          # población urbana por estado y municipio
        for k, tab in ((key[:2], states), (key[:5], muns)):
            if k in tab:
                tab[k]["POB_URB"] = (tab[k].get("POB_URB") or 0) + rec["POBTOT"]
    nat = states.get("00")
    if nat is not None:
        nat["POB_URB"] = sum(r["POBTOT"] for r in locs.values())
    return states, muns, locs


def dbf_rows(raw):
    """Lector mínimo de DBF (dBase III): genera dicts de texto."""
    nrec, hlen, rlen = struct.unpack("<IHH", raw[4:12])
    fields, pos = [], 32
    while raw[pos] != 0x0D:
        name = raw[pos:pos + 11].split(b"\0")[0].decode("latin-1").strip().upper()
        flen = raw[pos + 16]
        fields.append((name, flen))
        pos += 32
    for i in range(nrec):
        off = hlen + i * rlen
        rec = raw[off:off + rlen]
        if rec[:1] == b"*":
            continue
        p, row = 1, {}
        for name, flen in fields:
            row[name] = rec[p:p + flen].decode("latin-1").strip()
            p += flen
        yield row


def read_2010(folder):
    out = {}
    for z in sorted(glob.glob(os.path.join(folder, "*.zip"))):
        with zipfile.ZipFile(z) as zz:
            names = [n for n in zz.namelist() if n.lower().endswith(".dbf")]
            if names:
                rows = dbf_rows(zz.read(names[0]))
            else:
                names = [n for n in zz.namelist() if n.lower().endswith((".txt", ".csv"))]
                text = zz.read(names[0]).decode("latin-1")
                delim = "\t" if text.count("\t") > text.count(",") else ","
                rows = ({k.strip().upper(): v for k, v in r.items() if k}
                        for r in csv.DictReader(io.StringIO(text), delimiter=delim))
            for row in rows:
                ent = str(row.get("ENTIDAD", "")).strip().zfill(2)
                mun = str(row.get("MUN", "")).strip().zfill(3)
                loc = str(row.get("LOC", "")).strip().zfill(4)
                if loc != "0000":
                    continue
                key = ent if mun == "000" else ent + mun
                out[key] = num(row.get("POBTOT"))
    if "00" not in out and out:
        out["00"] = sum(v for k, v in out.items() if len(k) == 2 and v)
    return out


def read_migration(path):
    out = {}
    with open(path, encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            out[row["CVE"].zfill(2)] = {k: num(row[k]) for k in ("INMIG", "EMIG", "SALDO")}
    return out


def write_csv(path, rows, cols):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if r.get(c) is None else r.get(c) for c in cols])


def build_geometry(marco, out, areas):
    from osgeo import ogr, osr
    gpkg = os.path.join(out, "mexico_contornos.gpkg")
    if os.path.exists(gpkg):
        os.remove(gpkg)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(gpkg)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    for name, shp, key, tol in (("estados", "00ent.shp", "CVE_ENT", 800.0), ("municipios", "00mun.shp", None, 250.0)):
        path = glob.glob(os.path.join(marco, "**", shp), recursive=True)
        if not path:
            sys.exit("No encontré %s en %s" % (shp, marco))
        src = ogr.Open(path[0])
        lyr = src.GetLayer(0)
        dst = ds.CreateLayer(name, srs, ogr.wkbMultiPolygon, ["FID=fid"])
        dst.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString))
        dst.CreateField(ogr.FieldDefn("AREA_KM2", ogr.OFTReal))
        ds.StartTransaction()
        for f in lyr:
            cve = f.GetField("CVEGEO") or f.GetField(key)
            g = f.GetGeometryRef()
            areas[cve] = round(g.GetArea() / 1e6, 3)
            s = g.SimplifyPreserveTopology(tol)
            if s is None or s.IsEmpty():
                s = g
            s = ogr.ForceToMultiPolygon(s)
            o = ogr.Feature(dst.GetLayerDefn())
            o.SetField("CVEGEO", cve)
            o.SetField("AREA_KM2", areas[cve])
            o.SetGeometry(s)
            dst.CreateFeature(o)
        ds.CommitTransaction()
    ds.ExecuteSQL("VACUUM")
    ds = None
    return gpkg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iter2020", required=True)
    ap.add_argument("--iter2010", required=True)
    ap.add_argument("--marco", required=True)
    ap.add_argument("--migracion", required=True)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "owen", "resources", "censo_mx"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    states, muns, locs = read_2020(a.iter2020)
    old = read_2010(a.iter2010)
    mig = read_migration(a.migracion)
    areas = {}
    build_geometry(a.marco, a.out, areas)
    areas["00"] = round(sum(v for k, v in areas.items() if len(k) == 2), 3)
    for tab in (states, muns):
        for k, r in tab.items():
            r["POB2010"] = old.get(k)
            r["AREA_KM2"] = areas.get(k)
            r.update(mig.get(k, {}) if len(k) == 2 else {})
    scols = ["CVEGEO", "NOMBRE", "AREA_KM2", "POB2010"] + KEEP + ["POB_URB", "INMIG", "EMIG", "SALDO"] + PYR
    mcols = ["CVEGEO", "NOMBRE", "ENTIDAD", "AREA_KM2", "POB2010"] + KEEP + ["POB_URB"]
    write_csv(os.path.join(a.out, "entidades.csv"), [states[k] for k in sorted(states)], scols)
    write_csv(os.path.join(a.out, "municipios.csv"), [muns[k] for k in sorted(muns)], mcols)
    write_csv(os.path.join(a.out, "localidades_urbanas.csv"), [locs[k] for k in sorted(locs)],
              ["CVEGEO", "NOMBRE", "MUNICIPIO", "ENTIDAD", "POBTOT", "LON", "LAT"])
    print("estados %d, municipios %d (con 2010: %d), localidades urbanas %d" % (
        len(states), len(muns), sum(1 for r in muns.values() if r.get("POB2010")), len(locs)))


if __name__ == "__main__":
    main()
