"""Capa de datos estructurales (rumbos y echados): de los símbolos dibujados en la carta y de las tablas de sus
informes, con la misma georreferencia y reproyección que los contactos.

Convención: «rumbo» y «dir_echado» son azimuts (0–360°); el rumbo sigue la regla de la mano derecha (el echado
inclina a la derecha del rumbo) cuando se sabe hacia dónde inclina. Los de la carta se miden sobre su cuadrícula UTM.
"""

import math

LAYER = "datos_estructurales"
FIELDS = (("fuente", "s"), ("tipo", "s"), ("rumbo", "r"), ("echado", "r"), ("dir_echado", "r"), ("rumbo_txt", "s"),
          ("echado_txt", "s"), ("dato", "s"), ("estacion", "s"), ("unidad", "s"), ("roca", "s"), ("observacion", "s"), ("nota", "s"), ("x_original", "r"),
          ("y_original", "r"), ("datum", "s"), ("documento", "s"), ("pagina", "i"), ("cita", "s"), ("liga", "s"))
NAMES = {"estratificacion": "Rumbo y echado de estratificación", "foliacion": "Foliación",
         "pseudoestratificacion": "Pseudoestratificación", "falla": "Plano de falla", "fractura": "Fractura medida",
         "veta": "Veta o dique", "mineral": "Cuerpo mineral", "flujo": "Flujo de lava", "contacto": "Contacto",
         "pliegue": "Eje de pliegue", "lineacion": "Lineación",
         "sin especificar": "Rumbo y echado (sin especificar)"}


def azimuth(dx, dy):
    return math.degrees(math.atan2(dx, dy)) % 360


def quadrant(az):
    """312 → «N48°W», como se escribe en los informes en español."""
    a = az % 180
    if a < 0.5 or a > 179.5:
        return "N-S"
    if abs(a - 90) < 0.5:
        return "E-W"
    return "N%.0f°E" % a if a < 90 else "N%.0f°W" % (180 - a)


def cardinal(az):
    return ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((az % 360 + 22.5) // 45) % 8]


def from_chart(marks, apply_xy, source=None):
    """Símbolos de structure_symbols.measures -> renglones de la capa. ``apply_xy(x, y)`` lleva de página a UTM."""
    rows = []
    for m in marks:
        x, y = apply_xy(m["x"], m["y"])
        (ax, ay), (bx, by) = (apply_xy(*p) for p in m["bar"])
        strike = azimuth(bx - ax, by - ay) % 180
        way, note = None, ""
        if m["dir"] is not None:
            tx, ty = apply_xy(m["x"] + m["dir"][0], m["y"] + m["dir"][1])
            side = azimuth(tx - x, ty - y)
            way = min(((strike + 90) % 360, (strike - 90) % 360), key=lambda a: abs((a - side + 180) % 360 - 180))
            strike = (way - 90) % 360
        dip = m["echado"]
        if dip is None:
            note = "la carta no trae legible el número del echado"
        elif dip == 90:
            way, strike = None, strike % 180
        rows.append(dict({"fuente": "carta", "tipo": "foliacion" if m["tipo"] == "foliacion" else "estratificacion",
                          "rumbo": round(strike, 1), "echado": dip,
                          "dir_echado": None if way is None else round(way, 1), "rumbo_txt": quadrant(strike),
                          "echado_txt": "" if dip is None else "%d°%s" % (dip, cardinal(way) if way is not None else ""),
                          "nota": note, "x_original": round(x, 1), "y_original": round(y, 1)}, **(source or {})))
    return rows


def same_measure(a, b, dist=60.0, deg=6.0):
    """¿El símbolo de la carta y el renglón del informe son la misma medición?"""
    if math.hypot(a["X"] - b["X"], a["Y"] - b["Y"]) > dist or a["echado"] is None or b["echado"] is None:
        return False
    return abs(a["echado"] - b["echado"]) <= 2 and abs((a["rumbo"] - b["rumbo"] + 90) % 180 - 90) <= deg


def merge(chart, report):
    """Junta las dos fuentes; si una medición está en ambas gana la del informe, que trae estación y texto."""
    cell = {}
    for r in report:
        cell.setdefault((int(r["X"] // 100), int(r["Y"] // 100)), []).append(r)
    keep = []
    for c in chart:
        k = (int(c["X"] // 100), int(c["Y"] // 100))
        near = (r for i in (-1, 0, 1) for j in (-1, 0, 1) for r in cell.get((k[0] + i, k[1] + j), ()))
        if not any(same_measure(c, r) for r in near):
            keep.append(c)
    return report + keep


def choose(chart, report, prefer="informe"):
    """Qué mediciones van en la capa. Manda el PDF del informe; los símbolos dibujados en la carta sólo entran si el
    informe no trae mediciones o si se piden («carta», «ambos»)."""
    if prefer == "carta":
        return chart
    if prefer == "ambos":
        return merge(chart, report)
    return report or chart


def write(ds, srs, rows):
    """Escribe la capa en un GeoPackage abierto; cada renglón trae X, Y ya en el SRC de salida."""
    from osgeo import ogr
    types = {"s": ogr.OFTString, "r": ogr.OFTReal, "i": ogr.OFTInteger}
    lyr = ds.CreateLayer(LAYER, srs, ogr.wkbPoint)
    for name, kind in FIELDS:
        lyr.CreateField(ogr.FieldDefn(name, types[kind]))
    for r in rows:
        ft = ogr.Feature(lyr.GetLayerDefn())
        g = ogr.Geometry(ogr.wkbPoint)
        g.AddPoint_2D(r["X"], r["Y"])
        ft.SetGeometry(g)
        for name, _kind in FIELDS:
            if r.get(name) not in (None, ""):
                ft.SetField(name, r[name])
        lyr.CreateFeature(ft)
    return len(rows)
