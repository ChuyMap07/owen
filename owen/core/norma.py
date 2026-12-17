"""Plantilla de mapa con norma (A2): cálculos puros, sin QGIS.

Un mapa «tipo INEGI» para entregar en clase: marco (neatline), mapa con cuadrícula UTM y coordenadas geográficas en el
borde, y un bloque marginal con título, mapa de ubicación, simbología, escala gráfica y numérica, norte y créditos
(proyección, datum, fuente tomada de los datos y fecha). Aquí se calculan las medidas de cada bloque en la hoja, la
escala «redonda», la zona UTM y los textos; `tools/normed_layout_tools.py` los pone en QGIS.
"""

import datetime
import math

# Escalas «redondas» (como las series de INEGI: 1:50 000, 1:250 000…) por cada potencia de 10.
_SCALE_STEPS = (1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 7.5)

MONTHS = {
    "es": ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
           "noviembre", "diciembre"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"),
    "pt": ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
           "novembro", "dezembro"),
    "fr": ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
           "novembre", "décembre"),
}

TEXTS = {
    "es": {"scale": "Escala 1:%s", "proj": "Proyección: %s", "datum": "Datum: %s", "source": "Fuente: %s.",
           "made": "Elaboró: %s", "date": "Fecha: %s", "own": "elaboración propia", "legend": "Simbología",
           "location": "Localización", "utm": "UTM zona %d%s", "grid": "Cuadrícula UTM cada %s m; coordenadas "
           "geográficas en el borde.", "of": "%s de %s"},
    "en": {"scale": "Scale 1:%s", "proj": "Projection: %s", "datum": "Datum: %s", "source": "Source: %s.",
           "made": "Made by: %s", "date": "Date: %s", "own": "own elaboration", "legend": "Legend",
           "location": "Location", "utm": "UTM zone %d%s", "grid": "UTM grid every %s m; geographic coordinates "
           "on the border.", "of": "%s %s"},
    "pt": {"scale": "Escala 1:%s", "proj": "Projeção: %s", "datum": "Datum: %s", "source": "Fonte: %s.",
           "made": "Elaborou: %s", "date": "Data: %s", "own": "elaboração própria", "legend": "Legenda",
           "location": "Localização", "utm": "UTM zona %d%s", "grid": "Grade UTM a cada %s m; coordenadas "
           "geográficas na borda.", "of": "%s de %s"},
    "fr": {"scale": "Échelle 1:%s", "proj": "Projection : %s", "datum": "Datum : %s", "source": "Source : %s.",
           "made": "Réalisé par : %s", "date": "Date : %s", "own": "élaboration propre", "legend": "Légende",
           "location": "Localisation", "utm": "UTM zone %d%s", "grid": "Quadrillage UTM tous les %s m ; "
           "coordonnées géographiques en bordure.", "of": "%s %s"},
}


def texts(lang=None):
    return TEXTS.get(lang or "es", TEXTS["es"])


def nice_scale(denominator):
    """Escala «redonda» igual o mayor que `denominator` (así todo lo pedido cabe): 47 310 → 50 000."""
    try:
        d = float(denominator)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(d) or d <= 0:
        return None
    mag = 10 ** math.floor(math.log10(d))
    for step in _SCALE_STEPS + (10,):
        value = step * mag
        if value >= d * 0.999:
            return int(round(value))
    return int(round(10 * mag))


def group_thousands(n, lang=None):
    """50000 → «50 000» (espacio fino de la norma; en inglés con coma)."""
    s = "{:,}".format(int(round(n)))
    return s if (lang or "es") == "en" else s.replace(",", " ")


def utm_zone(lon, lat):
    """(zona, hemisferio «N»/«S», EPSG WGS 84) para un punto en grados."""
    lon = ((float(lon) + 180.0) % 360.0) - 180.0
    zone = int(math.floor((lon + 180.0) / 6.0)) + 1
    zone = min(max(zone, 1), 60)
    north = float(lat) >= 0
    return zone, "N" if north else "S", (32600 if north else 32700) + zone


def utm_label(zone, hemi, lang=None):
    return texts(lang)["utm"] % (zone, hemi)


def date_text(date=None, lang=None):
    date = date or datetime.date.today()
    names = MONTHS.get(lang or "es", MONTHS["es"])
    return texts(lang)["of"] % (names[date.month - 1], date.year)


def credits_lines(projection, datum, sources, author=None, date=None, lang=None, grid_m=None):
    """Bloque de créditos, una línea por dato (la fuente sale de los datos del mapa)."""
    t = texts(lang)
    lines = []
    if projection:
        lines.append(t["proj"] % projection)
    if datum:
        lines.append(t["datum"] % datum)
    if grid_m:
        lines.append(t["grid"] % group_thousands(grid_m, lang))
    lines.append(t["source"] % ("; ".join(sources) if sources else t["own"]))
    if author:
        lines.append(t["made"] % author)
    lines.append(t["date"] % date_text(date, lang))
    return lines


def auto_orientation(extent_w, extent_h):
    """Hoja horizontal si el área es más ancha que alta (con el bloque marginal a la derecha), vertical si no."""
    try:
        return "horizontal" if float(extent_w) >= float(extent_h) * 0.85 else "vertical"
    except (TypeError, ValueError, ZeroDivisionError):
        return "horizontal"


def blocks(pw, ph, margin=10.0, frame=8.0, gap=5.0):
    """Medidas (x, y, ancho, alto en mm) de cada bloque de la hoja.

    - neatline: marco exterior a `margin` del borde.
    - map: el mapa, separado del marco `frame` mm para las coordenadas del borde.
    - panel: bloque marginal (a la derecha en hoja horizontal, abajo en vertical) con título, ubicación, simbología,
      escala, norte y créditos.
    """
    m = float(margin)
    inner_w, inner_h = pw - 2 * m, ph - 2 * m
    out = {"neatline": (m, m, inner_w, inner_h)}
    if pw >= ph:            # horizontal: bloque marginal a la derecha
        panel_w = max(58.0, min(80.0, inner_w * 0.27))
        map_w = inner_w - panel_w - gap - 2 * frame
        map_h = inner_h - 2 * frame
        out["map"] = (m + frame, m + frame, map_w, map_h)
        px = m + frame + map_w + frame + gap
        pw_ = m + inner_w - px - 3.0
        py = m + 3.0
        ph_ = inner_h - 6.0
        out["panel"] = (px, py, pw_, ph_)
        title_h = 20.0
        inset_h = min(pw_ * 0.80, ph_ * 0.30)
        credits_h = 34.0
        scale_h = 18.0
        legend_h = ph_ - title_h - inset_h - credits_h - scale_h - 4 * 3.0
        y = py
        out["title"] = (px, y, pw_, title_h)
        y += title_h + 3.0
        out["inset"] = (px, y, pw_, inset_h)
        y += inset_h + 3.0
        out["legend"] = (px, y, pw_, max(20.0, legend_h))
        y += max(20.0, legend_h) + 3.0
        out["scale"] = (px, y, pw_ - 16.0, scale_h)
        out["north"] = (px + pw_ - 13.0, y, 13.0, 13.0)
        y += scale_h + 3.0
        out["credits"] = (px, y, pw_, credits_h)
        out["side"] = "right"
    else:                   # vertical: bloque marginal abajo en tres columnas
        panel_h = max(62.0, min(85.0, inner_h * 0.28))
        map_w = inner_w - 2 * frame
        map_h = inner_h - panel_h - gap - 2 * frame
        out["map"] = (m + frame, m + frame, map_w, map_h)
        py = m + frame + map_h + frame + gap
        ph_ = m + inner_h - py - 3.0
        px = m + 3.0
        pw_ = inner_w - 6.0
        out["panel"] = (px, py, pw_, ph_)
        col = (pw_ - 2 * 4.0) / 3.0
        title_h = 16.0
        out["title"] = (px, py, col, title_h)
        out["legend"] = (px, py + title_h + 2.0, col, ph_ - title_h - 2.0)
        inset = min(col, ph_)
        out["inset"] = (px + col + 4.0 + (col - inset) / 2.0, py, inset, ph_)
        x3 = px + 2 * (col + 4.0)
        out["scale"] = (x3, py, col - 15.0, 18.0)
        out["north"] = (x3 + col - 13.0, py, 13.0, 13.0)
        out["credits"] = (x3, py + 21.0, col, ph_ - 21.0)
        out["side"] = "bottom"
    return out


def inset_extent(main, context=None, factor=6.0, max_ratio=400.0):
    """Rectángulo (xmin, ymin, xmax, ymax) del mapa de ubicación.

    Si hay un `context` (p. ej. el país que contiene el centro del mapa) y no es desproporcionado frente al mapa
    principal (`max_ratio` veces su lado), se usa ése; si no, el mapa principal ampliado `factor` veces."""
    x0, y0, x1, y1 = main
    w, h = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    if context:
        cx0, cy0, cx1, cy1 = context
        cw, ch = cx1 - cx0, cy1 - cy0
        if cw > w * 1.5 or ch > h * 1.5:
            if max(cw / w, ch / h) <= max_ratio:
                pad = 0.04 * max(cw, ch)
                return (cx0 - pad, cy0 - pad, cx1 + pad, cy1 + pad)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    half = max(w, h) * factor / 2.0
    return (cx - half, cy - half, cx + half, cy + half)


def grid_interval_m(width_m, lines=4):
    """Intervalo de la cuadrícula UTM en metros «redondo» (1, 2, 2.5, 5 × 10^n) para unas `lines` líneas."""
    from .paper import nice_interval
    return nice_interval(width_m, lines)


# Intervalos de la cuadrícula geográfica en grados: 1', 2', 5', 10', 15', 20', 30', 1°, 2°, 5°, 10°, 15°, 30°.
_GEO_STEPS = (1 / 60.0, 2 / 60.0, 5 / 60.0, 10 / 60.0, 15 / 60.0, 20 / 60.0, 0.5, 1.0, 2.0, 5.0, 10.0, 15.0, 30.0)


def geo_interval(span_deg, lines=4):
    """Intervalo en grados (minutos «redondos») para unas `lines` divisiones de `span_deg`."""
    try:
        raw = float(span_deg) / float(lines)
    except (TypeError, ValueError, ZeroDivisionError):
        return 1.0
    if not math.isfinite(raw) or raw <= 0:
        return 1.0
    for step in _GEO_STEPS:
        if step >= raw:
            return step
    return _GEO_STEPS[-1]


def bar_segment(ground_m, segments=2):
    """Largo «redondo» de cada segmento de la escala gráfica (en metros) para que `segments` segmentos quepan en
    `ground_m` metros del terreno (el ancho disponible). Redondea hacia abajo: 1, 2, 2.5, 5 × 10^n."""
    try:
        raw = float(ground_m) / float(segments)
    except (TypeError, ValueError, ZeroDivisionError):
        return 1000.0
    if not math.isfinite(raw) or raw <= 0:
        return 1000.0
    mag = 10 ** math.floor(math.log10(raw))
    best = mag
    for f in (1, 2, 2.5, 5):
        if f * mag <= raw:
            best = f * mag
    return float(best)
