"""Buscador mundial de datos (v14): buscar y comparar fuentes, bajar las que no piden cuenta y conectar servicios.

- find_data_sources: qué hay de un tema en una zona.
- compare_data_sources: ficha de cada una y qué cuidar antes de cruzarlas.
- download_world_data: recorta en el servidor y guarda en `<descargas>/Mundo_Datos/<fuente>/`.
- connect_data_service: ver `service_tools`.
"""
from datetime import date
import json
import os
from pathlib import Path
import re

from ..core import world_catalog as catalog
from ..core import world_data as data
from ..core.i18n import tr
from ..core.text import normalize
from .registry import Param, RISK_EDIT, ToolError

RISK_READ = "read"
FOLDER = "Mundo_Datos"
_ZONE = "vista del mapa, capa, carta, estado, país, ciudad o municipio, «oeste,sur,este,norte» o «lat, lon, 5 km»"


def _folder(key):
    from .conabio_tools import _root
    folder = Path(_root()) / FOLDER / key
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _path(folder, name, ext):
    slug = re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_")[:70] or "zona"
    path, i = folder / (slug + ext), 2
    while path.exists():
        path, i = folder / ("%s_%d%s" % (slug, i, ext)), i + 1
    return str(path)


def _note(path, key, zone, what):
    """Junto al archivo queda de dónde salió: lo lee el bloque de fuente de los mapas (map_review)."""
    e = catalog.entry(key) or {}
    note = {"fuente": data.CREDITS[key], "datos": what, "zona": zone.name, "rectangulo": [round(v, 6) for v in zone.box],
            "consulta": date.today().isoformat(), "licencia": e.get("license"), "pagina": e.get("url"), "cuidado": e.get("note")}
    Path(re.sub(r"\.\w+$", ".json", path)).write_text(json.dumps(note, ensure_ascii=False, indent=1), encoding="utf-8")


def _add(qtools, path, title, key, sub=None):
    from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer
    if path.endswith(".gpkg"):
        lyr = QgsVectorLayer("%s|layername=%s" % (path, sub), title, "ogr")
    else:
        lyr = QgsRasterLayer(path, title)
    if not lyr.isValid():
        raise ToolError("Se descargó, pero QGIS no pudo abrir %s." % path)
    md = lyr.metadata()
    md.setRights([data.CREDITS[key]])
    lyr.setMetadata(md)
    return lyr


def _publish(qtools, layers):
    from qgis.core import QgsProject
    project = QgsProject.instance()
    for lyr in layers:
        project.addMapLayer(lyr, False)
    root = project.layerTreeRoot()
    for i, lyr in enumerate(layers):          # sueltas arriba, en el orden recibido (pedido del usuario)
        root.insertLayer(i, lyr)
        qtools.mark_result(lyr)
    ids = [x.id() for x in layers]

    def undo():
        for lid in ids:
            if project.mapLayer(lid):
                project.removeMapLayer(lid)
    qtools._push_undo(", ".join(x.name() for x in layers), undo)


# ------------------------------------------------------------------ estilos
def _simple(lyr, shape, **props):
    from qgis.core import QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsSingleSymbolRenderer
    maker = {"point": QgsMarkerSymbol, "line": QgsLineSymbol, "polygon": QgsFillSymbol}[shape]
    lyr.setRenderer(QgsSingleSymbolRenderer(maker.createSimple(props)))


def _roads(lyr):
    from qgis.core import QgsLineSymbol, QgsRuleBasedRenderer
    root = QgsRuleBasedRenderer.Rule(None)
    groups = [("Autopistas y principales", "\"clase\" IN ('motorway','trunk','primary')", "#c2571a", "0.9"),
              ("Secundarias", "\"clase\" IN ('secondary','tertiary')", "#d9a441", "0.6"),
              ("Vías de tren", "\"tipo\" = 'rail'", "#4a4a4a", "0.5"), ("Calles y caminos", "ELSE", "#8d949e", "0.3")]
    for label, rule, color, width in groups:
        sym = QgsLineSymbol.createSimple({"line_color": color, "line_width": width, "capstyle": "round"})
        r = QgsRuleBasedRenderer.Rule(sym, 0, 0, rule, tr(label))
        root.appendChild(r)
    lyr.setRenderer(QgsRuleBasedRenderer(root))


def _style_vector(lyr, key, shape):
    if key == "calles":
        _roads(lyr)
    elif key == "edificios":
        _simple(lyr, shape, color="#d9b99b", outline_color="#8c6d52", outline_width="0.1")
    elif key == "agua":
        look = {"point": dict(color="#2b7bba", size="1.6", outline_style="no"), "line": dict(line_color="#2b7bba", line_width="0.4"),
                "polygon": dict(color="#a9d3ee", outline_color="#2b7bba", outline_width="0.15")}
        _simple(lyr, shape, **look[shape])
    elif key == "limites":
        _simple(lyr, shape, style="no", outline_color="#5a4a78", outline_width="0.45")
    elif key == "lugares":
        _simple(lyr, shape, color="#b5307a", size="1.8", outline_color="#ffffff", outline_width="0.2")


def _year_ramp(first, last):
    """Años de pérdida: amarillo (antes) → rojo oscuro (reciente)."""
    from qgis.PyQt.QtGui import QColor
    a, b, c = QColor("#ffe08a"), QColor("#ef6c2f"), QColor("#7a0c1e")
    out = []
    for y in range(first, last + 1):
        t = (y - first) / max(1, last - first) * 2
        p, q, t = (a, b, t) if t <= 1 else (b, c, t - 1)
        out.append(QColor(*[int(getattr(p, k)() + (getattr(q, k)() - getattr(p, k)()) * t) for k in ("red", "green", "blue")]).name())
    return out


# ------------------------------------------------------------------ descargas
def _vector(qtools, key, zone, category, level, load):
    from .world_fetch import vectors, wait
    kind = data.place_kind(category) if category and key == "lugares" else None
    if category and key == "lugares" and not kind:
        raise ToolError("No tengo la categoría «%s». Prueba con: %s." % (category, ", ".join(data.PLACES)))
    level = data.level_in(level) or (level if level in data.LEVELS else "municipios") if key == "limites" else None
    title = data.LEVEL_NAMES[level] if level else kind.capitalize() if kind else data.VECTORS[key][0]
    out = _path(_folder(key), "%s_%s" % (kind or level or key, zone.name), ".gpkg")
    iso = zone.iso if key == "limites" else None
    try:
        r = wait(lambda: vectors(key, zone.wkt(), zone.box, out, kind, level, iso), tr(title))
    except BaseException:
        if os.path.exists(out):
            os.remove(out)
        raise
    total = sum(r["layers"].values())
    if not total:
        raise ToolError("Overture Maps no tiene %s en %s." % (title.lower(), zone.name))
    _note(out, key, zone, "Overture Maps, edición %s" % r["edition"])
    layers = []
    if load:
        order = [s for s in ("point", "line", "polygon") if s in r["layers"]]
        extra = {"point": " (puntos)", "line": " (líneas)", "polygon": " (polígonos)"}
        for shape in order:
            lyr = _add(qtools, out, "%s · %s%s" % (tr(title), zone.name, tr(extra[shape]) if len(order) > 1 else ""), key,
                       "%s_%s" % (key, shape))
            _style_vector(lyr, key, shape)
            layers.append(lyr)
        _publish(qtools, layers)
    text = tr("%s de %s: %s elementos de Overture Maps, edición %s.") % (tr(title), zone.name, data.number(total), r["edition"])
    if key == "limites":
        text += " " + tr("No son límites oficiales. Para un trámite usa los del instituto de cada país.")
    else:
        text += " " + tr(catalog.entry(key)["note"]) if catalog.entry(key) else ""
    return text, layers, [out]


def _table(rows):
    return "\n".join("- %s: %s ha" % (tr(a), data.number(b)) for a, b in rows)


def _land(qtools, zone, year, year2, load):
    from . import rkit
    from .world_fetch import clip, counts, land_change, wait
    if year and year2 and year > year2:
        year, year2 = year2, year
    if year and year == year2:
        year2 = None
    folder = _folder("cobertura")

    def one(y):
        got, urls = data.land_urls(zone.box, y)
        path = _path(folder, "cobertura_%s_%d" % (zone.name, got), ".tif")
        clip("cobertura", urls, zone.wkt(), zone.box, path, 0, pixel=10, source_nodata=0)
        return got, path

    def work():
        done = [one(year)] + ([one(year2)] if year2 else [])
        if len(done) == 1:
            return done, counts(done[0][1]), None
        change = _path(folder, "cambios_%s_%d_%d" % (zone.name, done[0][0], done[1][0]), ".tif")
        pairs = land_change(done[0][1], done[1][1], change)
        return done, pairs, change
    done, stats, change = wait(work, tr("Cobertura del suelo"))
    for y, path in done:
        _note(path, "cobertura", zone, "Cobertura de %d" % y)
    layers = []
    if load:
        for y, path in reversed(done):
            lyr = _add(qtools, path, "%s %d · %s" % (tr("Cobertura"), y, zone.name), "cobertura")
            rkit.paletted(lyr, list(data.LAND), [tr(v[0]) for v in data.LAND.values()], [v[1] for v in data.LAND.values()])
            layers.append(lyr)
        if change:
            lyr = _add(qtools, change, "%s %d–%d · %s" % (tr("Cambios"), done[0][0], done[1][0], zone.name), "cobertura")
            rkit.paletted(lyr, list(data.CHANGES), [tr(v[0]) for v in data.CHANGES.values()], [v[1] for v in data.CHANGES.values()])
            layers.insert(0, lyr)
        _publish(qtools, layers)
    names = {k: v[0] for k, v in data.LAND.items()}
    if not change:
        ha = data.hectares(stats, 10)
        text = tr("Cobertura del suelo de %s en %d:") % (zone.name, done[0][0]) + "\n" + _table(
            [(names[k], v) for k, v in sorted(ha.items(), key=lambda t: -t[1]) if k in names])
        return text, layers, [p for _y, p in done]
    _note(change, "cobertura", zone, "Cambios de %d a %d" % (done[0][0], done[1][0]))
    before, after = {}, {}
    for (a, b), n in stats.items():
        if a in names and b in names and 10 not in (a, b):       # donde hubo nubes en un año no se compara
            before[a] = before.get(a, 0) + n / 100.0
            after[b] = after.get(b, 0) + n / 100.0
    rows = sorted(set(before) | set(after), key=lambda k: -abs(after.get(k, 0) - before.get(k, 0)))
    text = tr("Cobertura del suelo de %s, de %d a %d:") % (zone.name, done[0][0], done[1][0])
    for k in rows:
        x, y = before.get(k, 0), after.get(k, 0)
        text += "\n- " + tr("%s: de %s a %s ha (%s ha)") % (tr(names[k]), data.number(x), data.number(y),
                                                             ("+" if y >= x else "−") + data.number(abs(y - x)))
    text += "\n" + tr("Una computadora clasificó las imágenes de cada año: comprueba los cambios pequeños con una imagen.")
    return text, layers, [p for _y, p in done] + [change]


def _forest(qtools, zone, year, year2, load):
    from . import rkit
    from .world_fetch import clip, forest_loss, wait
    folder = _folder("bosque")
    cover, loss = _path(folder, "arbolado_2000_" + zone.name, ".tif"), _path(folder, "perdida_" + zone.name, ".tif")

    def work():
        last, a, b = data.forest_urls(zone.box)
        clip("bosque", a, zone.wkt(), zone.box, cover, 255, pixel=30)
        clip("bosque", b, zone.wkt(), zone.box, loss, 255, pixel=30)
        return last, forest_loss(cover, loss)
    last, (trees, years) = wait(work, tr("Pérdida de arbolado"))
    first, end = max(2001, min(year or 2001, year2 or last)), min(last, max(year2 or last, year or 2001))
    ha = {y: v * 0.09 for y, v in years.items()}
    total = sum(v for y, v in ha.items() if first <= y <= end)
    _note(cover, "bosque", zone, "Arbolado en 2000")
    _note(loss, "bosque", zone, "Año de pérdida, 2001 a %d" % last)
    layers = []
    if load:
        a = _add(qtools, loss, "%s %d–%d · %s" % (tr("Pérdida de arbolado"), first, end, zone.name), "bosque")
        rkit.paletted(a, [y - 2000 for y in range(first, end + 1)], [str(y) for y in range(first, end + 1)], _year_ramp(first, end))
        b = _add(qtools, cover, "%s · %s" % (tr("Arbolado en 2000 (%)"), zone.name), "bosque")
        rkit.ramp(b, [(0, "#f7f7f2", "0"), (30, "#cfe3bf", "30"), (60, "#7fb56b", "60"), (100, "#22613a", "100")])
        layers = [a, b]
        _publish(qtools, layers)
    text = tr("%s perdió %s ha de arbolado de %d a %d.") % (zone.name, data.number(total), first, end)
    base = trees * 0.09
    if base:
        text += " " + tr("En el año 2000 tenía %s ha con al menos 30 %% de copa: es el %s %%.") % (
            data.number(base), data.number(100 * total / base))
    top = sorted(((v, y) for y, v in ha.items() if first <= y <= end), reverse=True)[:3]
    if top and first != end:
        text += "\n" + tr("Años con más pérdida: %s.") % ", ".join("%d (%s ha)" % (y, data.number(v)) for v, y in top)
    text += "\n" + tr(catalog.entry("hansen")["note"])
    return text, layers, [loss, cover]


def _water(qtools, zone, load):
    from . import rkit
    from .world_fetch import clip, wait, water_time
    out = _path(_folder("agua_superficial"), "agua_" + zone.name, ".tif")

    def work():
        clip("agua_superficial", data.water_urls(zone.box), zone.wkt(), zone.box, out, 255, pixel=30, source_nodata=255)
        return water_time(out)
    c = {k: v * 0.09 for k, v in wait(work, tr("Agua superficial")).items()}
    _note(out, "agua_superficial", zone, "Frecuencia de agua, 1984 a 2021")
    layers = []
    if load:
        lyr = _add(qtools, out, "%s · %s" % (tr("Agua superficial 1984–2021 (%)"), zone.name), "agua_superficial")
        rkit.ramp(lyr, [(1, "#f3c9a5", "1"), (25, "#c9a7c7", "25"), (50, "#8c8fd0", "50"), (100, "#1d4fa3", "100")])
        lyr.dataProvider().setUserNoDataValue(1, _zero_range())
        layers = [lyr]
        _publish(qtools, layers)
    text = tr("Agua superficial de %s entre 1984 y 2021:") % zone.name + "\n" + _table(
        [("Agua casi siempre (90 % del tiempo o más)", c["siempre"]), ("Agua a veces (10 a 89 %)", c["a veces"]),
         ("Agua rara vez (menos de 10 %)", c["rara vez"])])
    return text + "\n" + tr(catalog.entry("gsw")["note"]), layers, [out]


def _zero_range():
    from qgis.core import QgsRasterRange
    return [QgsRasterRange(0, 0)]


def _lights(qtools, zone, year, month, load):
    from . import rkit
    from .world_fetch import clip, float_stats, wait
    folder = _folder("luz_nocturna")

    def work():
        when, url = data.light_url(year, month)
        out = _path(folder, "luz_%s_%s" % (zone.name, when), ".tif")
        clip("luz_nocturna", [url], zone.wkt(), zone.box, out, -9999, kind="Float32")
        return when, out, float_stats(out, -9999)
    when, out, (total, n, top) = wait(work, tr("Luz nocturna"))
    if not n:
        raise ToolError("La zona es más chica que un cuadro de luz nocturna (unos 500 m). Elige una más grande.")
    _note(out, "luz_nocturna", zone, "Promedio mensual de %s" % when)
    layers = []
    if load:
        lyr = _add(qtools, out, "%s %s · %s" % (tr("Luz nocturna"), when, zone.name), "luz_nocturna")
        high = max(5.0, min(top, 60.0))
        rkit.ramp(lyr, [(0, "#0b1026", "0"), (high * 0.1, "#3b2a6b", "%.1f" % (high * 0.1)), (high * 0.4, "#c2571a", "%.0f" % (high * 0.4)),
                        (high, "#ffe9a3", "%.0f" % high)])
        layers = [lyr]
        _publish(qtools, layers)
    text = tr("Luz nocturna de %s en %s: brillo medio %s y máximo %s nW/cm²/sr.") % (
        zone.name, when, "%.1f" % (total / n), "%.1f" % top)
    return text + "\n" + tr(catalog.entry("viirs")["note"]), layers, [out]


def _people(qtools, zone, load):
    from . import rkit
    from .world_fetch import clip, float_stats, wait
    out = _path(_folder("poblacion_malla"), "poblacion_" + zone.name, ".tif")

    def work():
        clip("poblacion_malla", [data.PEOPLE], zone.wkt(), zone.box, out, -9999, source_nodata="nan", kind="Float32")
        return float_stats(out, -9999)
    total, n, top = wait(work, tr("Población estimada"))
    if not n:
        os.remove(out)
        raise ToolError("La cuadrícula de Meta y CIESIN no tiene población en %s. Puede ser un país que no cubre o una zona sin "
                        "edificios." % zone.name)
    _note(out, "poblacion_malla", zone, "Personas estimadas por cuadro")
    layers = []
    if load:
        lyr = _add(qtools, out, "%s · %s" % (tr("Población estimada por cuadro"), zone.name), "poblacion_malla")
        high = max(1.0, min(top, 20.0))
        rkit.ramp(lyr, [(0, "#fff3c9", "0"), (high * 0.25, "#f6b26b", "%.1f" % (high * 0.25)), (high * 0.6, "#d6573d", "%.1f" % (high * 0.6)),
                        (high, "#6b1532", "%.0f" % high)])
        layers = [lyr]
        _publish(qtools, layers)
    shown = data.number(round(total, -1) if total < 1000 else round(total, -2))
    text = tr("En %s viven unas %s personas, según la cuadrícula de Meta y CIESIN.") % (zone.name, shown)
    return text + "\n" + tr(catalog.entry("hrsl")["note"]), layers, [out]


def _years(value):
    return int(value) if value not in (None, "") else None


def register(qtools):
    from . import background, service_tools
    from .world_zone import resolve
    service_tools.register(qtools)
    reg = qtools.registry

    @reg.tool("find_data_sources",
              "Busca qué fuentes de datos geográficos existen de un tema en una zona del mundo y las compara: qué miden, año, detalle, "
              "licencia y si piden cuenta. No descarga.",
              [Param("topic", "string", "tema: " + ", ".join(catalog.TOPICS)),
               Param("zone", "string", _ZONE, required=False), Param("year", "integer", "año que se necesita", required=False)],
              risk=RISK_READ, aliases={"tema": "topic", "zona": "zone", "area": "zone", "ano": "year"})
    def find_data_sources(topic, zone=None, year=None):
        key = topic if topic in catalog.TOPICS else next(iter(catalog.topics_in(topic)), None)
        if not key:
            raise ToolError("¿Qué tema buscas? Tengo fuentes de: %s." % ", ".join(tr(v[0]) for v in catalog.TOPICS.values()))
        place = resolve(qtools, zone) if zone else None
        rows = catalog.find(key, place.iso if place else "MX", _years(year))
        if place and not place.iso:
            rows = [r for r in catalog.find(key, None, _years(year))]
        text = catalog.listing(key, place.name if place else "", rows)
        catalog.LAST["zone"] = str(zone or "")
        return {"message": text, "sources": list(catalog.LAST["ids"])}

    @reg.tool("compare_data_sources",
              "Compara de 2 a 4 fuentes del catálogo y avisa qué cuidar antes de cruzarlas (fechas, detalle, método y licencia).",
              [Param("sources", "array", "números de la última búsqueda o nombres, p. ej. [1, 3] o [\"censo\", \"worldpop\"]")],
              risk=RISK_READ, aliases={"fuentes": "sources"})
    def compare_data_sources(sources):
        rows = []
        for value in sources[:4]:
            e = catalog.pick(value)
            if e is None:
                raise ToolError("No encuentro la fuente «%s». Primero búscalas, por ejemplo «¿qué datos hay de población en Reynosa?»."
                                % value)
            if e not in rows:
                rows.append(e)
        if len(rows) < 2:
            raise ToolError("Dime dos fuentes distintas para compararlas.")
        return {"message": catalog.comparison(rows)}

    @reg.tool("download_world_data",
              "Baja datos abiertos de cualquier parte del mundo, sin cuenta y sólo de la zona. source: edificios, lugares (category: "
              "farmacias, hospitales, escuelas…), calles, agua (ríos y lagos), uso_suelo, limites (level: pais, estados, municipios, "
              "localidades, colonias), cobertura (10 m, por año desde 2017; con year y year2 mide el cambio), bosque (pérdida de "
              "arbolado desde 2001), agua_superficial (qué tan seguido hubo agua), luz_nocturna (year, month), poblacion_malla "
              "(personas estimadas dentro de la zona).",
              [Param("source", "string", "qué bajar", enum=list(data.VECTORS) + list(data.RASTERS)), Param("zone", "string", _ZONE),
               Param("year", "integer", "año (cobertura, bosque, luz_nocturna)", required=False),
               Param("year2", "integer", "segundo año para medir el cambio", required=False),
               Param("month", "integer", "mes de luz_nocturna, 1 a 12", required=False),
               Param("category", "string", "tipo de lugar", required=False), Param("level", "string", "nivel de los límites", required=False),
               Param("load", "boolean", "añadir al mapa", required=False, default=True)], risk=RISK_EDIT,
              aliases={"fuente": "source", "zona": "zone", "area": "zone", "place": "zone", "categoria": "category", "nivel": "level"})
    def download_world_data(source, zone, year=None, year2=None, month=None, category=None, level=None, load=True):
        place = resolve(qtools, zone)
        if place.box[2] - place.box[0] > 180:
            raise ToolError("La zona cruza el antimeridiano. Pídela en dos partes.")
        year, year2, month = _years(year), _years(year2), _years(month)
        if month and not 1 <= month <= 12:
            raise ToolError("El mes va de 1 a 12.")
        try:
            if source in data.VECTORS:
                text, layers, paths = _vector(qtools, source, place, category, level, load)
            else:
                run = {"cobertura": lambda: _land(qtools, place, year, year2, load),
                       "bosque": lambda: _forest(qtools, place, year, year2, load), "agua_superficial": lambda: _water(qtools, place, load),
                       "luz_nocturna": lambda: _lights(qtools, place, year, month, load),
                       "poblacion_malla": lambda: _people(qtools, place, load)}
                text, layers, paths = run[source]()
        except background.Cancelled:
            raise ToolError("Detuve la descarga. No quedó nada a medias en el mapa.")
        except (RuntimeError, ValueError) as exc:
            if isinstance(exc, ToolError):
                raise
            raise ToolError("No pude bajar %s: %s" % ((data.RASTERS.get(source) or data.VECTORS[source][0]).lower(), str(exc)[:250]))
        if place.note:
            text += "\n" + place.note
        return {"message": text + "\n" + tr("Quedó en %s") % os.path.normpath(os.path.dirname(paths[0])),
                "layers": [x.name() for x in layers], "paths": paths}
