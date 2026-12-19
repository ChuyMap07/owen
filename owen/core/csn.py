"""Catálogo histórico MWconv del Centro Sismológico Nacional de la Universidad de Chile."""
import csv
import datetime
import io

from . import ssn

URL = "https://owl.csn.uchile.cl/catalogo_csn.csv"
TERMS = "https://sismologia.cl/accesos/uso-de-datos.html"
CREDIT = ("Centro Sismológico Nacional de la Universidad de Chile. Catálogo histórico MWconv. "
          "Uso académico o de divulgación con atribución. Otros usos requieren autorización escrita. " + TERMS)
COLUMNS = {"datetime", "lon", "lat", "depth", "MWconv", "id_ori"}


def parse(raw, start, end):
    """Devuelve los eventos en UTC y la cobertura observada, no la fecha del archivo."""
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not COLUMNS.issubset(rows.fieldnames or []):
        raise ValueError("Cambió el formato del catálogo histórico del CSN.")
    first = last = None
    records = []
    for row in rows:
        try:
            t = datetime.datetime.fromisoformat(row["datetime"])
        except (TypeError, ValueError):
            continue
        date = t.date().isoformat()
        first = min(first or date, date)
        last = max(last or date, date)
        if not start <= date <= end:
            continue
        rec = ssn._record(date, t.time().isoformat(), row["lat"], row["lon"], row["depth"],
                          row["MWconv"], utc=t.isoformat(), fuente="CSN", autor=row.get("author"),
                          tipo_mag="MWconv", ev_id=row["id_ori"])
        if rec and -90 <= rec["latitud"] <= 90 and -180 <= rec["longitud"] <= 180:
            records.append(rec)
    if not last:
        raise ValueError("No hay fechas válidas en el catálogo del CSN.")
    return records, first, last
