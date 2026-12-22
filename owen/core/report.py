"""Informe técnico: arma los bloques del documento con cifras que se pueden rastrear (puro, sin QGIS).

Reglas del informe:
- Cada cifra lleva una referencia [R#] a una tabla con la capa, la operación y la fecha y hora en que se calculó.
- Lo que nadie ha dado (objetivo, conclusiones, fuente de una capa) aparece como PENDIENTE, no se inventa.
- Lo que escribe el autor se presenta como suyo, no como resultado de Owen.
"""

import json
import re

from .i18n import tr, translate_text
from .text import normalize
from .worklog import describe_args

KINDS = {"polygon": "polígonos", "line": "líneas", "point": "puntos", "raster": "ráster", "table": "tabla"}


def slug(text):
    return re.sub(r"[^\w\-]+", "_", normalize(text)).strip("_")[:60] or "informe"


def number(value, unit=""):
    """Cifra legible: enteros con separador y decimales según el tamaño."""
    if value is None:
        return "—"
    if isinstance(value, float) and not value.is_integer():
        digits = 0 if abs(value) >= 10000 else 1 if abs(value) >= 100 else 2 if abs(value) >= 1 else 4
        text = "{:,.{d}f}".format(value, d=digits)
    else:
        text = "{:,}".format(int(value))
    return "%s %s" % (text, unit) if unit else text


def area(m2):
    """(valor, unidad) en hectáreas o km² según el tamaño."""
    return (m2 / 1e6, "km²") if m2 >= 1e7 else (m2 / 1e4, "ha") if m2 >= 1e3 else (m2, "m²")


def length(m):
    return (m / 1000.0, "km") if m >= 1000 else (m, "m")


class Figures:
    """Reúne las cifras y les da su clave de rastreo (R1, R2…)."""

    def __init__(self):
        self.items = []

    def add(self, layer, layer_id, what, value, unit, operation, when, key):
        fig = {"id": "R%d" % (len(self.items) + 1), "layer": layer, "layer_id": layer_id, "what": what, "value": value,
               "unit": unit, "operation": operation, "when": when, "key": key}
        self.items.append(fig)
        return fig


# Cada cifra: (qué es, cómo se calculó). Se escriben en español y se traducen al armar el documento.
SENTENCES = {
    "count_polygon": "Número de polígonos: %s", "count_line": "Número de líneas: %s", "count_point": "Número de puntos: %s",
    "count_table": "Número de registros: %s", "area": "La superficie total es de %s", "length": "La longitud total es de %s",
    "min": "El valor mínimo de «{field}» es %s", "mean": "El promedio de «{field}» es %s",
    "max": "El valor máximo de «{field}» es %s", "sum": "La suma de «{field}» es %s", "rmin": "El valor mínimo es %s",
    "rmean": "El promedio es %s", "rmax": "El valor máximo es %s",
}


def sentence(fig, lang=None):
    template = SENTENCES.get(fig["key"][0])
    if not template:
        return None
    field = fig["key"][1] if len(fig["key"]) > 1 else ""
    text = tr(template, lang).replace("{field}", str(field))
    return "%s [%s]." % (text % ("**%s**" % number(fig["value"], fig["unit"])), fig["id"])


def limits(layers, lang=None):
    """Límites que se deducen de los datos, sin opinar sobre el tema."""
    t = lambda s: tr(s, lang)  # noqa: E731
    out = []
    for lay in layers:
        n = lay["name"]
        if not lay.get("crs"):
            out.append(t("«%s» no tiene sistema de coordenadas definido: sus medidas no son confiables.") % n)
        if lay.get("filter"):
            out.append(t("«%s» tiene un filtro activo: las cifras sólo cuentan lo que pasa el filtro.") % n)
        if lay.get("editing"):
            out.append(t("«%s» tenía cambios sin guardar cuando se hizo el informe.") % n)
        if lay.get("temporary"):
            out.append(t("«%s» es una capa temporal: guárdala para que el informe se pueda repetir.") % n)
        if lay.get("invalid"):
            out.append(t("Geometrías inválidas en «%s»: %s. El área o la longitud pueden variar.") % (n, number(lay["invalid"])))
        if lay.get("empty"):
            out.append(t("Registros sin geometría en «%s»: %s. No se midieron.") % (n, number(lay["empty"])))
        if lay.get("skipped"):
            out.append(t("«%s» es muy grande: no calculé sus superficies ni sus clases.") % n)
        if lay.get("resolution"):
            out.append(t("«%s» tiene celdas de %s: no distingue detalles más pequeños.") % (n, lay["resolution"]))
        for note in lay.get("notes") or []:
            out.append("«%s»: %s" % (n, translate_text(note, lang)))
    crs = sorted({lay["crs"] for lay in layers if lay.get("crs")})
    if len(crs) > 1:
        out.append(t("Las capas usan %d sistemas de coordenadas distintos (%s). Las medidas se hicieron sobre el elipsoide para que sean comparables.")
                   % (len(crs), ", ".join(crs)))
    return out


def build(data, lang=None, step_name=None):
    """(bloques, pendientes). `data`: title, author, date, project, objective, conclusions, notes, zone, ellipsoid, layers,
    figures, tables {capa: [(clase, cifra, porcentaje)]}, images [(ruta, ancho, alto, pie)], log, sources."""
    t = lambda s: tr(s, lang)  # noqa: E731
    pending, blocks = [], []
    figures = data["figures"]
    name_of = step_name or (lambda tool: tool)

    def todo(text):
        pending.append(text)
        blocks.append(("todo", "**%s** %s" % (t("PENDIENTE:"), text)))
    blocks.append(("title", data["title"]))
    blocks.append(("subtitle", " · ".join(x for x in (data.get("author"), data["date"], data.get("project")) if x)))
    if not data.get("author"):
        todo(t("Escribe quién elaboró el informe."))
    images = list(data.get("images") or [])
    if images:
        path, w, h, caption = images.pop(0)
        blocks += [("image", path, w, h, caption), ("caption", "%s 1. %s" % (t("Figura"), caption))]
    blocks.append(("h1", "1. " + t("Objetivo")))
    if data.get("objective"):
        blocks.append(("p", data["objective"]))
    else:
        todo(t("Escribe qué pregunta contesta este trabajo y para quién es."))
    blocks.append(("h1", "2. " + t("Zona y datos")))
    if data.get("zone"):
        blocks.append(("p", data["zone"]))
    rows = []
    for lay in data["layers"]:
        kind = t(KINDS.get(lay["kind"], lay["kind"]))
        rows.append([lay["name"], kind, lay.get("crs") or "—", lay.get("source") or "**%s**" % t("PENDIENTE:"), lay.get("license") or "—",
                     lay.get("stamp") or "—"])
    blocks.append(("table", [t("Capa"), t("Tipo"), t("SRC"), t("Fuente"), t("Licencia"), t("Fecha del archivo")], rows,
                   [2.4, 1, 1.2, 2.6, 1.4, 1.2]))
    unknown = [lay["name"] for lay in data["layers"] if not lay.get("source")]
    if unknown:
        todo(t("No sé de dónde salieron estas capas: %s. Escribe su fuente y su fecha.") % ", ".join("«%s»" % n for n in unknown))
    blocks.append(("h1", "3. " + t("Metodología")))
    log = data.get("log") or []
    if log:
        blocks.append(("p", t("Estas son las operaciones que Owen hizo en el proyecto, en orden.")))
        blocks.append(("table", ["#", t("Fecha y hora"), t("Operación"), t("Parámetros"), t("Resultado")],
                       [[i, r["when"].replace("T", " ")[:16], name_of(r["tool"]), describe_args(r.get("args")),
                         ", ".join(r.get("layers") or []) or "—"] for i, r in enumerate(log, 1)], [0.4, 1.3, 1.9, 3.4, 2]))
        blocks.append(("p", t("Las operaciones hechas a mano en QGIS no aparecen en esta tabla.")))
    else:
        todo(t("Owen no tiene operaciones registradas en este proyecto. Describe cómo se obtuvieron las capas."))
    blocks.append(("h1", "4. " + t("Resultados")))
    for lay in data["layers"]:
        mine = [f for f in figures if f["layer_id"] == lay["id"]]
        lines = [s for s in (sentence(f, lang) for f in mine) if s]
        table = (data.get("tables") or {}).get(lay["id"]) or []
        if not lines and not table:
            continue
        blocks.append(("h2", lay["name"]))
        if lines:
            blocks.append(("p", " ".join(lines)))
        if table:
            head = t("Superficie") if table[0][1]["unit"] in ("km²", "ha", "m²") else t("Longitud") if table[0][1]["unit"] in ("km", "m") else t("Cantidad")
            blocks.append(("table", [lay.get("field") or t("Clase"), head, "%", t("Rastreo")],
                           [[c, number(f["value"], f["unit"]), "%.1f" % p, "[%s]" % f["id"]] for c, f, p in table], [4, 2, 1, 1]))
    if not figures:
        todo(t("No hay cifras: ninguna capa se pudo medir."))
    for i, (path, w, h, caption) in enumerate(images, 2):
        blocks += [("image", path, w, h, caption), ("caption", "%s %d. %s" % (t("Figura"), i, caption))]
    if data.get("notes"):
        blocks += [("h2", t("Observaciones del autor")), ("p", data["notes"]),
                   ("p", t("Este texto lo escribió el autor. Owen no lo comprobó."))]
    blocks.append(("h1", "5. " + t("Límites")))
    found = limits(data["layers"], lang)
    found.append(t("Las superficies y longitudes se midieron sobre el elipsoide %s y pueden diferir un poco de las de otro programa.")
                 % (data.get("ellipsoid") or "WGS 84"))
    blocks.append(("list", found))
    blocks.append(("h1", "6. " + t("Conclusiones")))
    if data.get("conclusions"):
        blocks.append(("p", data["conclusions"]))
    else:
        todo(t("Escribe tus conclusiones. Owen no las redacta porque dependen de tu criterio."))
    blocks.append(("h1", t("Referencias")))
    if data.get("sources"):
        blocks.append(("list", data["sources"]))
    else:
        todo(t("Agrega las referencias de los datos."))
    blocks.append(("h1", t("Anexo. Rastreo de las cifras")))
    blocks.append(("p", t("Cada clave [R] del texto lleva a una fila de esta tabla. Para comprobarlas después, pide a Owen «revisa las cifras del informe».")))
    blocks.append(("table", [t("Clave"), t("Capa"), t("Qué es"), t("Valor"), t("Cómo se calculó"), t("Consulta")],
                   [["#" + f["id"], f["layer"], translate_text(f["what"], lang), number(f["value"], f["unit"]), translate_text(f["operation"], lang),
                     f["when"].replace("T", " ")[:16]] for f in figures], [0.7, 2, 1.8, 1.4, 2.6, 1.2]))
    return blocks, pending


def compare(old, new):
    """[(cifra guardada, valor de ahora o None)] de las que ya no coinciden. `new`: {(capa, clave): valor}."""
    out = []
    for f in old:
        now = new.get((f["layer_id"], json.dumps(f["key"], ensure_ascii=False)))
        same = now is not None and abs(now - f["value"]) <= max(abs(f["value"]) * 1e-6, 1e-6)
        if not same:
            out.append((f, now))
    return out
