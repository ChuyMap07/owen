"""Gráficas con los datos de una capa (barras, pastel, histograma, dispersión, líneas), como las gráficas del
asistente de ArcGIS Pro. Se ven en el chat y se guardan como PNG (sirven para un layout con add_layout_picture).

Usa matplotlib si está (QGIS lo incluye casi siempre); si no, dibuja barras/histograma/pastel con Qt.
"""

import re
import math
import os
import time

from .registry import Param, ToolError

RISK_READ = "read"
KINDS = ("barras", "pastel", "histograma", "dispersion", "lineas")
_KIND_ALIASES = {"bar": "barras", "barra": "barras", "columnas": "barras", "pie": "pastel", "pay": "pastel",
                 "dona": "pastel", "hist": "histograma", "histogram": "histograma", "scatter": "dispersion",
                 "puntos": "dispersion", "dispersión": "dispersion", "line": "lineas", "linea": "lineas",
                 "líneas": "lineas", "tendencia": "lineas"}
PALETTE = ["#0f766e", "#2563eb", "#d97706", "#dc2626", "#7c3aed", "#059669", "#db2777", "#4b5563", "#65a30d",
           "#0891b2", "#ea580c", "#9333ea"]


def aggregate(pairs, agg):
    """pairs: [(categoría, valor)] -> [(categoría, resultado)] ordenado de mayor a menor."""
    groups = {}
    for k, v in pairs:
        groups.setdefault(k, []).append(v)
    out = []
    for k, vals in groups.items():
        nums = [float(v) for v in vals if isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v))]
        if agg == "conteo":
            r = len(vals)
        elif not nums:
            continue
        elif agg == "promedio":
            r = sum(nums) / len(nums)
        elif agg == "maximo":
            r = max(nums)
        elif agg == "minimo":
            r = min(nums)
        else:
            r = sum(nums)
        out.append((k, r))
    out.sort(key=lambda kv: -kv[1])
    return out


def _qt_chart(kind, labels, values, title, path, xlabel="", ylabel="", xs=None, ys=None):
    """Gráfica sencilla con QPainter (sin matplotlib)."""
    from qgis.PyQt.QtCore import QRectF, Qt
    from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter, QPen
    W, H = 900, 560
    fmt = getattr(QImage, "Format_ARGB32", None) or QImage.Format.Format_ARGB32
    img = QImage(W, H, fmt)
    img.fill(QColor("white"))
    p = QPainter(img)
    aa = getattr(QPainter, "Antialiasing", None) or QPainter.RenderHint.Antialiasing
    p.setRenderHint(aa)
    bold = QFont("Arial", 14)
    bold.setBold(True)
    p.setFont(bold)
    center = getattr(Qt, "AlignCenter", None) or Qt.AlignmentFlag.AlignCenter
    p.drawText(QRectF(0, 8, W, 30), center, title)
    p.setFont(QFont("Arial", 9))
    if kind == "pastel":
        total = sum(values) or 1.0
        rect = QRectF(60, 70, 420, 420)
        start = 90 * 16
        for i, v in enumerate(values):
            span = -int(round(v / total * 360 * 16))
            p.setBrush(QColor(PALETTE[i % len(PALETTE)]))
            p.setPen(QPen(QColor("white"), 1))
            p.drawPie(rect, start, span)
            start += span
            p.fillRect(QRectF(520, 80 + i * 24, 14, 14), QColor(PALETTE[i % len(PALETTE)]))
            p.setPen(QColor("black"))
            p.drawText(QRectF(542, 76 + i * 24, 340, 22), 0, "%s — %.1f%%" % (labels[i], 100.0 * v / total))
    elif kind == "dispersion":
        left, top, right, bottom = 90, 60, W - 30, H - 90
        xs, ys = list(xs or []), list(ys or [])
        x0, x1 = (min(xs), max(xs)) if xs else (0, 1)
        y0, y1 = (min(ys), max(ys)) if ys else (0, 1)
        x1, y1 = (x1 if x1 > x0 else x0 + 1), (y1 if y1 > y0 else y0 + 1)
        p.setPen(QPen(QColor("#9ca3af"), 1))
        for t in range(6):
            y = bottom - (bottom - top) * t / 5.0
            x = left + (right - left) * t / 5.0
            p.drawLine(int(left), int(y), int(right), int(y))
            p.drawText(QRectF(0, y - 9, left - 6, 18), int(getattr(Qt, "AlignRight", 2)) | 0x80,
                       "{:,.4g}".format(y0 + (y1 - y0) * t / 5.0))
            p.drawText(QRectF(x - 50, bottom + 4, 100, 18), center, "{:,.4g}".format(x0 + (x1 - x0) * t / 5.0))
        p.setPen(QPen(QColor(PALETTE[0]), 1))
        p.setBrush(QColor(PALETTE[0]))
        for x, y in zip(xs, ys):
            px = left + (right - left) * (x - x0) / (x1 - x0)
            py = bottom - (bottom - top) * (y - y0) / (y1 - y0)
            p.drawEllipse(QRectF(px - 3, py - 3, 6, 6))
        p.setPen(QColor("black"))
        p.drawText(QRectF(left, H - 40, right - left, 22), center, xlabel)
        p.save()
        p.translate(14, (top + bottom) / 2)
        p.rotate(-90)
        p.drawText(QRectF(-200, -10, 400, 20), center, ylabel)
        p.restore()
    else:
        left, top, right, bottom = 90, 60, W - 30, H - 120
        vmax = max(values) if values else 1.0
        vmax = vmax if vmax > 0 else 1.0
        p.setPen(QPen(QColor("#9ca3af"), 1))
        for t in range(6):
            y = bottom - (bottom - top) * t / 5.0
            p.drawLine(int(left), int(y), int(right), int(y))
            p.drawText(QRectF(0, y - 9, left - 6, 18), int(getattr(Qt, "AlignRight", 2)) | 0x80,
                       "{:,.0f}".format(vmax * t / 5.0) if vmax >= 100 else "%.2g" % (vmax * t / 5.0))
        n = max(1, len(values))
        bw = (right - left) / n
        prev = None
        for i, v in enumerate(values):
            h = (bottom - top) * v / vmax
            if kind == "lineas":
                pt = (left + i * bw + bw / 2, bottom - h)
                p.setPen(QPen(QColor(PALETTE[0]), 2))
                if prev is not None:
                    p.drawLine(int(prev[0]), int(prev[1]), int(pt[0]), int(pt[1]))
                p.setBrush(QColor(PALETTE[0]))
                p.drawEllipse(QRectF(pt[0] - 3, pt[1] - 3, 6, 6))
                prev = pt
            else:
                p.fillRect(QRectF(left + i * bw + bw * 0.12, bottom - h, bw * 0.76, h), QColor(PALETTE[0]))
            p.save()
            p.translate(left + i * bw + bw / 2, bottom + 6)
            p.rotate(45 if n > 6 else 0)
            p.setPen(QColor("black"))
            p.drawText(QRectF(-60 if n <= 6 else 0, 0, 120, 18), center if n <= 6 else 0, str(labels[i])[:22])
            p.restore()
        p.drawText(QRectF(left, H - 28, right - left, 22), center, xlabel)
    p.end()
    img.save(path)


def _mpl_chart(kind, labels, values, title, path, xlabel="", ylabel="", xs=None, ys=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 5.6), dpi=110)
    if kind == "barras":
        horizontal = len(labels) > 8
        if horizontal:
            ax.barh([str(x) for x in labels][::-1], values[::-1], color=PALETTE[0])
            ax.set_xlabel(ylabel)
        else:
            ax.bar([str(x) for x in labels], values, color=PALETTE[0])
            ax.set_ylabel(ylabel)
            ax.set_xlabel(xlabel)
            plt.setp(ax.get_xticklabels(), rotation=30 if len(labels) > 4 else 0, ha="right" if len(labels) > 4
                     else "center")
        ax.grid(axis="x" if horizontal else "y", alpha=0.3)
    elif kind == "pastel":
        ax.pie(values, labels=[str(x) for x in labels], autopct="%1.1f%%", colors=PALETTE[:len(values)],
               startangle=90, counterclock=False, wedgeprops={"edgecolor": "white"})
        ax.axis("equal")
    elif kind == "histograma":
        ax.hist(values, bins=min(30, max(5, int(math.sqrt(len(values))))), color=PALETTE[0], edgecolor="white")
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Frecuencia")
        ax.grid(axis="y", alpha=0.3)
    elif kind == "dispersion":
        ax.scatter(xs, ys, s=14, alpha=0.7, color=PALETTE[1])
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.grid(alpha=0.3)
    else:
        ax.plot([str(x) for x in labels], values, marker="o", color=PALETTE[0])
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.grid(alpha=0.3)
        plt.setp(ax.get_xticklabels(), rotation=30 if len(labels) > 6 else 0, ha="right")
    from matplotlib.ticker import FuncFormatter
    fmt = FuncFormatter(lambda v, _p: "{:,.0f}".format(v) if abs(v) >= 1000 else "{:g}".format(v))
    if kind != "pastel":
        if kind == "barras" and len(labels) > 8:
            ax.xaxis.set_major_formatter(fmt)
        else:
            ax.yaxis.set_major_formatter(fmt)
        if kind in ("dispersion", "histograma"):
            ax.xaxis.set_major_formatter(fmt)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title(title, fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def register(qtools):
    reg = qtools.registry

    @reg.tool("make_chart",
              "Hace una gráfica con los datos de una capa y la muestra en el chat (PNG): barras o pastel de un valor "
              "por categoría (suma, promedio, conteo…), histograma de un campo numérico, dispersión entre dos "
              "campos, o líneas (p. ej. por año).",
              [Param("layer", "string", "capa"),
               Param("kind", "string", "barras, pastel, histograma, dispersion o lineas", required=False,
                     default="barras"),
               Param("category_field", "string", "campo de categorías / eje X (barras, pastel, líneas, dispersión)",
                     required=False),
               Param("value_field", "string", "campo numérico (si no se da, se cuentan entidades)", required=False),
               Param("aggregate", "string", "suma, promedio, conteo, maximo o minimo", required=False,
                     default="suma"),
               Param("top", "integer", "mostrar solo las N categorías mayores", required=False),
               Param("title", "string", "título", required=False),
               Param("only_selected", "boolean", "solo las entidades seleccionadas", required=False, default=False),
               Param("value_fields", "array", "barras de varias series: varios campos numéricos (una serie por "
                     "campo)", required=False),
               Param("series_field", "string", "barras de varias series: campo cuyos valores son las series (p. ej. "
                     "sector), contando o sumando value_field", required=False),
               Param("stacked", "boolean", "barras apiladas (si no, agrupadas)", required=False, default=False)],
              risk=RISK_READ, aliases={"campos": "value_fields", "fields": "value_fields", "series": "series_field",
                                       "apilado": "stacked", "apiladas": "stacked", "stack": "stacked", "capa": "layer", "tipo": "kind", "type": "kind", "chart": "kind",
                                       "x": "category_field", "field": "category_field", "categoria": "category_field",
                                       "group_field": "category_field", "y": "value_field", "valor": "value_field",
                                       "stat": "aggregate", "agg": "aggregate", "limit": "top", "titulo": "title"})
    def make_chart(layer, kind="barras", category_field=None, value_field=None, aggregate="suma", top=None,
                   title=None, only_selected=False, value_fields=None, series_field=None, stacked=False):
        from ..core import settings
        lyr = qtools.resolve_layer(layer, vector=True)
        if isinstance(value_fields, str):
            value_fields = [x.strip() for x in re.split(r"[,;]| y ", value_fields) if x.strip()]
        if (value_fields and len(value_fields) > 1) or series_field:
            return _series_chart(lyr, category_field, value_fields, series_field, value_field, aggregate, stacked,
                                 title, only_selected, top)
        kind = _KIND_ALIASES.get(str(kind or "barras").lower(), str(kind or "barras").lower())
        if kind not in KINDS:
            raise ToolError("Tipo de gráfica desconocido «%s». Usa: %s." % (kind, ", ".join(KINDS)))
        agg = {"sum": "suma", "mean": "promedio", "avg": "promedio", "media": "promedio", "count": "conteo",
               "max": "maximo", "máximo": "maximo", "min": "minimo", "mínimo": "minimo"}.get(
            str(aggregate or "suma").lower(), str(aggregate or "suma").lower())
        names = [f.name() for f in lyr.fields()]
        for fld in (category_field, value_field):
            if fld and fld not in names:
                raise ToolError("'%s' no tiene el campo '%s'. Campos: %s" % (lyr.name(), fld, ", ".join(names)))
        feats = lyr.getSelectedFeatures() if only_selected else lyr.getFeatures()
        xs, ys, labels, values = [], [], [], []
        if kind == "histograma":
            fld = value_field or category_field
            if not fld:
                raise ToolError("Para un histograma dime el campo numérico.")
            values = [float(f[fld]) for f in feats if isinstance(f[fld], (int, float))]
            if not values:
                raise ToolError("El campo '%s' no tiene valores numéricos." % fld)
            ttl = title or "Distribución de %s (%s)" % (fld, lyr.name())
            xl, yl = fld, "Frecuencia"
        elif kind == "dispersion":
            if not (category_field and value_field):
                raise ToolError("Para dispersión dime dos campos numéricos (X y Y).")
            for f in feats:
                a, b = f[category_field], f[value_field]
                if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                    xs.append(float(a))
                    ys.append(float(b))
            if len(xs) < 2:
                raise ToolError("No hay suficientes pares numéricos de %s y %s." % (category_field, value_field))
            ttl = title or "%s vs %s" % (value_field, category_field)
            xl, yl = category_field, value_field
            values = ys
        else:
            if not category_field:
                raise ToolError("Dime el campo de categorías (por ejemplo el nombre o el tipo).")
            if not value_field:
                agg = "conteo"
            pairs = [(f[category_field] if f[category_field] not in (None, "") else "(vacío)",
                      f[value_field] if value_field else 1) for f in feats]
            data = aggregate_pairs = aggregate_fn(pairs, agg)
            if kind == "lineas":
                data = sorted(aggregate_pairs, key=lambda kv: str(kv[0]))
            if top:
                data = data[:int(top)] if kind != "lineas" else data[-int(top):]
            elif kind == "pastel" and len(data) > 10:
                rest = sum(v for _k, v in data[9:])
                data = data[:9] + [("Otros", rest)]
            elif kind == "barras" and len(data) > 40:
                data = data[:40]
            if not data:
                raise ToolError("No hay datos para graficar.")
            labels = [str(k) for k, _v in data]
            values = [v for _k, v in data]
            agg_word = {"suma": "Total de", "promedio": "Promedio de", "conteo": "Número de entidades",
                        "maximo": "Máximo de", "minimo": "Mínimo de"}[agg]
            ttl = title or ("%s %s por %s" % (agg_word, value_field, category_field) if value_field
                            else "%s por %s" % (agg_word, category_field))
            xl, yl = category_field, ("%s %s" % (agg_word, value_field)).strip() if value_field else "Entidades"
        folder = os.path.join(settings.data_dir(), "graficas")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "grafica_%s_%03d.png" % (time.strftime("%Y%m%d_%H%M%S"),
                                                             int(time.time() * 1000) % 1000))
        try:
            _mpl_chart(kind, labels, values, ttl, path, xl, yl, xs, ys)
            engine = "matplotlib"
        except ImportError:
            if kind == "histograma":
                labels, values = _hist_bins(values)
            _qt_chart(kind, labels, values, ttl, path, xl, yl, xs, ys)
            engine = "qt"
        summary = ""
        if labels and kind in ("barras", "pastel", "lineas"):
            summary = " Mayor: %s (%s)." % (labels[0], "{:,.2f}".format(values[0]).rstrip("0").rstrip("."))
        return {"message": "Hice la gráfica «%s» con %d %s.%s Se guardó en %s (puedes ponerla en un layout)." % (
            ttl, len(values), "valores" if kind in ("histograma", "dispersion") else "categorías", summary, path),
            "image": path, "engine": engine}

    def _series_chart(lyr, category_field, value_fields, series_field, value_field, aggregate, stacked, title,
                      only_selected, top):
        from ..core import settings
        if not category_field:
            raise ToolError("Dime el campo de categorías (eje X), por ejemplo el nombre de la entidad.")
        cat = qtools._field(lyr, category_field)
        feats = list(lyr.getSelectedFeatures() if only_selected else lyr.getFeatures())
        table = {}
        if series_field:
            ser = qtools._field(lyr, series_field)
            val = qtools._field(lyr, value_field) if value_field else None
            for f in feats:
                k = f[cat] if f[cat] not in (None, "") else "(vacío)"
                s_ = f[ser] if f[ser] not in (None, "") else "(vacío)"
                v = 1.0 if val is None else (float(f[val]) if isinstance(f[val], (int, float)) else 0.0)
                table.setdefault(str(k), {}).setdefault(str(s_), 0.0)
                table[str(k)][str(s_)] += v
            series = sorted({s_ for row in table.values() for s_ in row})
            what = ("número de %s" % lyr.name()) if val is None else ("%s" % val)
        else:
            flds = [qtools._field(lyr, f) for f in value_fields]
            for f in feats:
                k = str(f[cat] if f[cat] not in (None, "") else "(vacío)")
                row = table.setdefault(k, {})
                for fl in flds:
                    v = f[fl]
                    row[fl] = row.get(fl, 0.0) + (float(v) if isinstance(v, (int, float)) else 0.0)
            series = flds
            what = ", ".join(flds)
        cats = sorted(table, key=lambda k: -sum(table[k].values()))
        if top:
            cats = cats[:int(top)]
        if not cats:
            raise ToolError("No hay datos para graficar.")
        data = [[table[c].get(s_, 0.0) for c in cats] for s_ in series]
        ttl = title or "%s por %s" % (_cap(what), cat)
        folder = os.path.join(settings.data_dir(), "graficas")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "grafica_%s_%03d.png" % (time.strftime("%Y%m%d_%H%M%S"),
                                                             int(time.time() * 1000) % 1000))
        try:
            _mpl_series(cats, series, data, ttl, path, cat, stacked)
            engine = "matplotlib"
        except ImportError:
            _qt_series(cats, series, data, ttl, path, stacked)
            engine = "qt"
        return {"message": "Hice la gráfica de barras %s «%s»: %d categorías y %d series (%s). Se guardó en %s "
                           "(puedes ponerla en un layout)." % ("apiladas" if stacked else "agrupadas", ttl, len(cats),
                                                                len(series), ", ".join(series[:8]), path),
                "image": path, "engine": engine}

    return reg


def _cap(s):
    s = str(s)
    return s[:1].upper() + s[1:]


def _mpl_series(cats, series, data, title, path, xlabel, stacked):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 5.6), dpi=110)
    x = list(range(len(cats)))
    n = len(series)
    bottom = [0.0] * len(cats)
    width = 0.8 if stacked else 0.8 / max(1, n)
    for i, (name, vals) in enumerate(zip(series, data)):
        color = PALETTE[i % len(PALETTE)]
        if stacked:
            ax.bar(x, vals, 0.8, bottom=bottom, label=name, color=color, edgecolor="#333333", linewidth=0.4)
            bottom = [b + v for b, v in zip(bottom, vals)]
        else:
            ax.bar([xi - 0.4 + width * (i + 0.5) for xi in x], vals, width, label=name, color=color,
                   edgecolor="#333333", linewidth=0.4)
    ax.set_xticks(x)
    ax.set_xticklabels([str(c) for c in cats], rotation=30 if len(cats) > 4 else 0,
                       ha="right" if len(cats) > 4 else "center")
    ax.set_xlabel(xlabel)
    ax.grid(axis="y", alpha=0.3)
    ax.legend(fontsize=8)
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def _qt_series(cats, series, data, title, path, stacked):
    from qgis.PyQt.QtCore import QRectF, Qt
    from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter
    w, h = 990, 616
    img = QImage(w, h, getattr(QImage, "Format_ARGB32", None) or QImage.Format.Format_ARGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setFont(QFont("Sans", 13))
    p.drawText(QRectF(0, 8, w, 30), int(getattr(Qt, "AlignCenter", None) or Qt.AlignmentFlag.AlignCenter), title)
    left, right, top, bottom = 70, 180, 50, 110
    totals = [sum(col) for col in zip(*data)] if stacked else [max(col) for col in zip(*data)]
    vmax = max(totals) or 1.0
    ph = h - top - bottom
    slot = (w - left - right) / max(1, len(cats))
    p.setFont(QFont("Sans", 8))
    for j, c in enumerate(cats):
        base = 0.0
        for i, vals in enumerate(data):
            v = vals[j]
            p.setBrush(QColor(PALETTE[i % len(PALETTE)]))
            if stacked:
                y0 = top + ph * (1 - (base + v) / vmax)
                p.drawRect(QRectF(left + j * slot + slot * 0.1, y0, slot * 0.8, ph * v / vmax))
                base += v
            else:
                bw = slot * 0.8 / len(data)
                p.drawRect(QRectF(left + j * slot + slot * 0.1 + i * bw, top + ph * (1 - v / vmax), bw, ph * v / vmax))
        p.save()
        p.translate(left + j * slot + slot / 2, h - bottom + 8)
        p.rotate(35)
        p.drawText(0, 10, str(c)[:22])
        p.restore()
    for i, name in enumerate(series):
        p.setBrush(QColor(PALETTE[i % len(PALETTE)]))
        p.drawRect(QRectF(w - right + 15, top + i * 20, 12, 12))
        p.drawText(int(w - right + 32), int(top + i * 20 + 11), str(name)[:22])
    p.drawText(5, top + 5, "{:,.0f}".format(vmax))
    p.drawText(5, top + ph, "0")
    p.end()
    img.save(path)


aggregate_fn = aggregate


def _hist_bins(values, n=12):
    lo, hi = min(values), max(values)
    if hi == lo:
        return [str(lo)], [len(values)]
    w = (hi - lo) / n
    counts = [0] * n
    for v in values:
        counts[min(n - 1, int((v - lo) / w))] += 1
    return ["%.3g" % (lo + i * w) for i in range(n)], counts
