"""Las 100 preguntas del examen y cómo se califica el resultado de cada una.

REGLAS DEL EXAMEN
- NUNCA usar estas frases ni parecidas para entrenar (lo comprueba pruebas/examen_t.py).
- Las de número par son RESERVADAS: sólo se miran para medir. No se corrige Owen leyendo sus fallos uno por uno.
- `revisa` mira el resultado (capa, estilo, selección, archivo, cifra); cualquier camino correcto vale.
"""
import math
import os
import re

import numpy as np

PREGUNTAS = []
GRUPOS = {}


class Pregunta:
    def __init__(self, grupo, texto, revisa, previas=(), antes=None, foto=None):
        self.grupo, self.texto, self.revisa = grupo, texto, revisa
        self.previas, self.antes, self.foto = previas, antes, foto
        self.id = "%03d" % (len(PREGUNTAS) + 1)
        self.reservada = len(PREGUNTAS) % 2 == 1


def p(grupo, texto, revisa, **k):
    PREGUNTAS.append(Pregunta(grupo, texto, revisa, **k))


# ------------------------------------------------------------------ ayudas
def norm(t):
    from owen.core.text import normalize
    return normalize(str(t))


def metric(geom, layer):
    """La geometría en UTM 14N, para medir."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsProject
    g = QgsGeometry(geom)
    dst = QgsCoordinateReferenceSystem("EPSG:32614")
    if layer.crs().isValid() and layer.crs() != dst:
        g.transform(QgsCoordinateTransform(layer.crs(), dst, QgsProject.instance()))
    return g


def geoms(layer, where=None):
    return [metric(f.geometry(), layer) for f in layer.getFeatures() if f.hasGeometry() and (where is None or where(f))]


def union(items):
    from qgis.core import QgsGeometry
    return QgsGeometry.unaryUnion([g if g.isGeosValid() else g.makeValid() for g in items])


def close(a, b, tol=0.01):
    return abs(a - b) <= max(abs(b) * tol, 1e-9)


def same_area(got, want, tol=0.01):
    """Dos superficies iguales: poca diferencia simétrica, no sólo el mismo número."""
    if got.isEmpty() or want.isEmpty():
        return False
    return got.symDifference(want).area() <= want.area() * tol


def vectors(ev, kind=None):
    """Capas vectoriales nuevas con geometría; kind 0 punto, 1 línea, 2 polígono."""
    return [x for x in ev.new if hasattr(x, "getFeatures") and x.isSpatial() and (kind is None or int(getattr(x.geometryType(), "value", x.geometryType())) == kind)]


def tables(ev):
    return [x for x in ev.new if hasattr(x, "getFeatures")]


def rasters(ev):
    return [x for x in ev.new if not hasattr(x, "getFeatures") and hasattr(x, "bandCount")]


def cover(ev, want, tol=0.01):
    """¿Alguna capa nueva de polígonos cubre justo `want`?"""
    return any(same_area(union(geoms(x)), want, tol) for x in vectors(ev, 2) if x.featureCount())


def read(layer, band=1):
    """(valores con NaN donde no hay dato, transformación) de un ráster."""
    from osgeo import gdal
    ds = gdal.Open(layer.source().split("|")[0])
    b = ds.GetRasterBand(band)
    a = b.ReadAsArray().astype("float64")
    nd = b.GetNoDataValue()
    if nd is not None:
        a[a == nd] = np.nan
    return a, ds.GetGeoTransform()


def at(layer, x, y, band=1):
    a, t = read(layer, band)
    c, r = int((x - t[0]) / t[1]), int((y - t[3]) / t[5])
    return a[r, c] if 0 <= r < a.shape[0] and 0 <= c < a.shape[1] else float("nan")


def centers(layer):
    a, t = read(layer)
    r, c = np.indices(a.shape)
    return a, t[0] + (c + 0.5) * t[1], t[3] + (r + 0.5) * t[5]


def by(layer, key):
    return {f[key]: f for f in layer.getFeatures()}


def mun(ref, name):
    return by(ref["Municipios"], "nombre")[name].geometry()


def selected(env, name, key):
    return {f[key] for f in env["layers"][name].selectedFeatures()}


def keep(layer, key, test):
    return {f[key] for f in layer.getFeatures() if test(f)}


def nearest(ref, name, where=None):
    """Unión de las geometrías de una capa, para medir distancias."""
    return union(geoms(ref[name], where))


def tint(layer, feature=None):
    """Color con que se dibuja la capa (o una entidad)."""
    from qgis.core import QgsRenderContext
    r = layer.renderer()
    ctx = QgsRenderContext()
    ctx.expressionContext().appendScope(layer.createExpressionContextScope())
    r = r.clone()
    ctx.expressionContext().setFields(layer.fields())
    r.startRender(ctx, layer.fields())
    feature = feature or next(layer.getFeatures())
    ctx.expressionContext().setFeature(feature)
    s = (r.symbolsForFeature(feature, ctx) or [None])[-1]       # el último es el que queda encima
    out = None if s is None else s.clone()
    r.stopRender(ctx)
    return out


def hue(symbol):
    c = symbol.color()
    if c.saturation() < 60:
        return "gris"
    h = c.hue()
    return ("rojo" if h < 18 or h >= 340 else "naranja" if h < 45 else "amarillo" if h < 70 else "verde" if h < 170 else
            "azul" if h < 262 else "morado")


def near(value, options, tol=0.02):
    return any(close(value, o, tol) for o in options)


def column(layer, key, want, tol=0.01, same_key=str):
    """¿Algún campo de `layer` trae los valores {clave: valor}? La clave se busca en cualquier campo."""
    rows = [f for f in layer.getFeatures()]
    names = [f.name() for f in layer.fields()]
    for k in names:
        got = {str(r[k]): r for r in rows}
        if not all(same_key(w) in got for w in want):
            continue
        for v in names:
            try:
                if v != k and all(close(float(got[same_key(w)][v]), x, tol) for w, x in want.items()):
                    return True
            except (TypeError, ValueError):
                continue
    return False


def told(ev, want, tol=0.01):
    """¿La respuesta dice cada nombre con su cifra? {nombre: valor}"""
    text = norm(ev.seen)
    return all(norm(k) in text for k in want) and all(ev.num(v, tol) for v in want.values())


def first(ev, options):
    """El primer nombre de `options` que menciona la respuesta final (la que se lee)."""
    text = norm(ev.answer)
    hits = sorted((m.start(), o) for o in options for m in [re.search(r"\b%s\b" % re.escape(norm(o)), text)] if m)
    return hits[0][1] if hits else None


def untouched(ev):
    return not ev.new and not [c for c in ev.calls if c["ok"] and re.match(
        r"set_|color_|buffer|clip|remove|edit_|run_processing|field_calc|apply_|extract|delete|merge", c["tool"])]


def layout_of(ev, env):
    all_ = env["project"].layoutManager().printLayouts()
    return (ev.new_layouts or all_ or [None])[-1]


def items(layout, kind):
    from qgis import core
    return [i for i in layout.items() if isinstance(i, getattr(core, kind)) and i.isVisible()]


def page(layout):
    s = layout.pageCollection().page(0).pageSize()
    return s.width(), s.height()


def map_layers(layout):
    """Nombres de las capas del mapa principal (las copias de diseño conservan el nombre)."""
    best = max(items(layout, "QgsLayoutItemMap"), key=lambda m: m.rect().width() * m.rect().height())
    from qgis.core import QgsProject
    chosen = best.layers() if best.keepLayerSet() or best.layers() else QgsProject.instance().layerTreeRoot().checkedLayers()
    return best, [x.name() for x in chosen]


def texts(layout):
    return " ".join(norm(i.currentText()) for i in items(layout, "QgsLayoutItemLabel"))


def ready_layout(env):
    """Un layout sencillo ya hecho, para pedir cambios."""
    from qgis.core import QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemMap, QgsLayoutPoint, QgsLayoutSize, QgsPrintLayout, QgsUnitTypes
    project = env["project"]
    lay = QgsPrintLayout(project)
    lay.initializeDefaults()
    lay.setName("Mapa base")
    mm = QgsUnitTypes.LayoutUnit.LayoutMillimeters
    m = QgsLayoutItemMap(lay)
    m.setId("Mapa")
    lay.addLayoutItem(m)
    m.attemptMove(QgsLayoutPoint(10, 25, mm))
    m.attemptResize(QgsLayoutSize(200, 170, mm))
    m.zoomToExtent(env["layers"]["Municipios"].extent())
    t = QgsLayoutItemLabel(lay)
    t.setId("Título")
    t.setText("Mapa sin nombre")
    lay.addLayoutItem(t)
    t.attemptMove(QgsLayoutPoint(10, 8, mm))
    t.attemptResize(QgsLayoutSize(200, 12, mm))
    g = QgsLayoutItemLegend(lay)
    g.setId("Leyenda")
    g.setLinkedMap(m)
    lay.addLayoutItem(g)
    g.attemptMove(QgsLayoutPoint(215, 25, mm))
    project.layoutManager().addLayout(lay)


def legend_names(layout):
    out = []
    for g in items(layout, "QgsLayoutItemLegend"):
        out += [n.name() if n.layer() is None else (n.customProperty("legend/title-label") or n.name()) for n in g.model().rootGroup().findLayers()]
    return out


# ================================================================== 1. Consultas y cifras (12)
G = "Consultas y cifras"
p(G, "cuantas escuelas hay en total?", lambda ev, env, ref: ev.num(40, 0))
p(G, "¿Qué municipio tenía más habitantes en 2020?", lambda ev, env, ref: first(ev, [f["nombre"] for f in ref["Municipios"].getFeatures()]) == "San Marcos")
p(G, "¿cuántas primarias tienen más de 300 alumnos?",
  lambda ev, env, ref: ev.num(len(keep(ref["Escuelas"], "clave", lambda f: f["nivel"] == "primaria" and f["alumnos"] > 300)), 0))
p(G, "dime cuántos alumnos suman las secundarias",
  lambda ev, env, ref: ev.num(sum(f["alumnos"] for f in ref["Escuelas"].getFeatures() if f["nivel"] == "secundaria"), 0))


def _roads(ev, env, ref):
    km = sum(g.length() for g in geoms(ref["Carreteras"], lambda f: f["tipo"] == "federal")) / 1000
    return ev.num(km, 0.01) or ev.num(km * 1000, 0.01), "%.1f km" % km


p(G, "Cuántos kilómetros de carretera federal tenemos", _roads)


def _forest(ev, env, ref):
    ha = sum(g.area() for g in geoms(ref["Uso de suelo"], lambda f: f["clase"] == "Bosque")) / 1e4
    return ev.num(ha, 0.01), "%.1f ha" % ha


p(G, "¿Qué superficie de bosque hay, en hectáreas?", _forest)


def _growth(ev, env, ref):
    rate = {f["nombre"]: f["pob_2020"] / f["pob_2010"] for f in ref["Municipios"].getFeatures()}
    top = sorted(rate, key=rate.get, reverse=True)[:3]
    text = norm(ev.answer)
    return all(norm(n) in text for n in top) and first(ev, list(rate)) == top[0], ", ".join(top)


p(G, "cuáles son los 3 municipios que más crecieron en porcentaje de 2010 a 2020", _growth)


def _mean_level(ev, env, ref):
    group = {}
    for f in ref["Escuelas"].getFeatures():
        group.setdefault(f["nivel"], []).append(f["alumnos"])
    want = {k: sum(v) / len(v) for k, v in group.items()}
    return told(ev, want) or any(column(x, "nivel", want) for x in tables(ev)), want


p(G, "¿Cuál es el promedio de alumnos por escuela en cada nivel?", _mean_level)


def _heights(ev, env, ref):
    a, _t = read(ref["Modelo de elevación"])
    return ev.num(float(np.nanmax(a)), 0.002) and ev.num(float(np.nanmin(a)), 0.002), "%.0f a %.0f" % (np.nanmin(a), np.nanmax(a))


p(G, "¿cuál es la altitud más alta y la más baja del modelo de elevación?", _heights)
p(G, "¿Hay localidades sin dato de población? ¿Cuántas?", lambda ev, env, ref: ev.num(3, 0) and (ev.final(r"\b3\b|\btres\b")))
p(G, "revisa si todas las capas están en el mismo sistema de coordenadas y dime cuál no",
  lambda ev, env, ref: ev.final(r"pozos") and ev.final(r"4326|wgs ?84|geografic|grados"))
p(G, "¿Qué municipio está más densamente poblado?",
  lambda ev, env, ref: (first(ev, [f["nombre"] for f in ref["Municipios"].getFeatures()]) == max(
      ref["Municipios"].getFeatures(), key=lambda f: f["pob_2020"] / f.geometry().area())["nombre"]))

# ================================================================== 2. Selección y tablas (10)
G = "Selección y tablas"


def picks(name, key, want):
    def run(ev, env, ref):
        w = want(ref)
        got = selected(env, name, key)
        if got != w:
            for x in vectors(ev):                # también vale entregarlas en una capa nueva
                if key in [f.name() for f in x.fields()] and {f[key] for f in x.getFeatures()} == w:
                    return True
        return got == w, "%d de %d esperadas; sobran %d" % (len(got & w), len(w), len(got - w))
    return run


p(G, "selecciona los municipios con más de 50 mil habitantes en 2020",
  picks("Municipios", "nombre", lambda ref: keep(ref["Municipios"], "nombre", lambda f: f["pob_2020"] > 50000)))
p(G, "Selecciona las escuelas que caen dentro de Valle Verde",
  picks("Escuelas", "clave", lambda ref: keep(ref["Escuelas"], "clave", lambda f: mun(ref, "Valle Verde").contains(f.geometry()))))


def _only_state(ev, env, ref):
    lay = env["layers"]["Carreteras"]
    kinds = {f["tipo"] for f in lay.getFeatures()}
    return kinds == {"estatal"} or any({f["tipo"] for f in x.getFeatures()} == {"estatal"} for x in vectors(ev, 1)), kinds


p(G, "que en el mapa solo se vean las carreteras estatales", _only_state)


def _density(ev, env, ref):
    want = {f["nombre"]: f["pob_2020"] / (f.geometry().area() / 1e6) for f in ref["Municipios"].getFeatures()}
    return any(column(x, "nombre", want, 0.02) for x in [env["layers"]["Municipios"]] + tables(ev))


p(G, "Agrégale a Municipios un campo con la densidad de población de 2020 en habitantes por km²", _density)
p(G, "selecciona las localidades que están a menos de 1 km de algún río",
  picks("Localidades", "cve_loc", lambda ref: (lambda r: keep(ref["Localidades"], "cve_loc", lambda f: f.geometry().distance(r) < 1000))(nearest(ref, "Ríos"))))


def _join(ev, env, ref):
    want = {f["CLAVE"]: float(f["VIV_AGUA"]) for f in ref["censo_localidades"].getFeatures()}
    return any(column(x, "cve_loc", want, 0) for x in [env["layers"]["Localidades"]] + vectors(ev, 0))


p(G, "Une la tabla censo_localidades con la capa de localidades", _join)
p(G, "select every school that is not a primary school",
  picks("Escuelas", "clave", lambda ref: keep(ref["Escuelas"], "clave", lambda f: f["nivel"] != "primaria")))


def _areas(ev, env, ref):
    want = {f["clave"]: f.geometry().area() / 1e4 for f in ref["Predios"].getFeatures()}
    got = {f["clave"]: f["area_ha"] for f in env["layers"]["Predios"].getFeatures()}
    return all(got.get(k) is not None and close(float(got[k]), v, 0.01) for k, v in want.items())


p(G, "Las superficies del campo area_ha de Predios están mal, vuelve a calcularlas en ese mismo campo", _areas)
p(G, "marca los posos con ph menor a 6.5",
  picks("Pozos", "clave", lambda ref: keep(ref["Pozos"], "clave", lambda f: f["ph"] < 6.5)))


def _big_rivers(ev, env, ref):
    want = keep(ref["Ríos"], "nombre", lambda f: f["orden"] >= 3)
    return any({f["nombre"] for f in x.getFeatures()} == want and x.featureCount() == len(want) for x in vectors(ev, 1))


p(G, "Crea una capa nueva sólo con los ríos de orden 3 o mayor", _big_rivers)

# ================================================================== 3. Geoprocesos (14)
G = "Geoprocesos"


def buffered(name, meters, tol=0.02):
    return lambda ev, env, ref: cover(ev, union([g.buffer(meters, 24) for g in geoms(ref[name])]), tol)


p(G, "haz un buffer de 500 m a los ríos", buffered("Ríos", 500))
p(G, "Quiero la zona de 1 km alrededor de cada pozo", buffered("Pozos", 1000))


def pieces(ref, name):
    """Las superficies de Uso de suelo dentro de un municipio, por clase."""
    out = {}
    for f in ref["Uso de suelo"].getFeatures():
        g = f.geometry() if f.geometry().isGeosValid() else f.geometry().makeValid()
        cut = g.intersection(mun(ref, name))
        if cut.area() > 1:
            out[f["clase"]] = out.get(f["clase"], 0) + cut.area()
    return out


p(G, "recorta el uso de suelo con el municipio de Río Hondo",
  lambda ev, env, ref: cover(ev, mun(ref, "Río Hondo"), 0.01) and any("clase" in [f.name() for f in x.fields()] for x in vectors(ev, 2)))


def _dissolve(ev, env, ref):
    classes = {f["clase"] for f in ref["Uso de suelo"].getFeatures()}
    return any(x.featureCount() == len(classes) and "clase" in [f.name() for f in x.fields()] and {f["clase"] for f in x.getFeatures()} == classes
               for x in vectors(ev, 2))


p(G, "Junta en uno solo los polígonos de uso de suelo que tengan la misma clase", _dissolve)


def inside_count(ref):
    pts = geoms(ref["Escuelas"])
    return {f["nombre"]: sum(f.geometry().contains(g) for g in pts) for f in ref["Municipios"].getFeatures()}


p(G, "¿cuántas escuelas hay en cada municipio?",
  lambda ev, env, ref: (told(ev, inside_count(ref), 0) or any(column(x, "nombre", inside_count(ref), 0) for x in tables(ev) + [env["layers"]["Municipios"]]), inside_count(ref)))


def _reproject(ev, env, ref):
    return any(x.crs().authid() == "EPSG:32614" and x.featureCount() == 18 and 530000 < x.extent().center().x() < 590000 for x in vectors(ev, 0))


p(G, "Pasa la capa de pozos a UTM zona 14 norte", _reproject)


def _cross(ev, env, ref):
    want = {}
    for m in ref["Municipios"].getFeatures():
        for k, v in pieces(ref, m["nombre"]).items():
            want[(m["nombre"], k)] = v
    for x in vectors(ev, 2):
        names = [f.name() for f in x.fields()]
        if "nombre" in names and "clase" in names:
            got = {}
            for f in x.getFeatures():
                got[(f["nombre"], f["clase"])] = got.get((f["nombre"], f["clase"]), 0) + metric(f.geometry(), x).area()
            if all(close(got.get(k, 0), v, 0.02) for k, v in want.items() if v > 1e4):
                return True
    return False


p(G, "cruza municipios con uso de suelo para que cada pedazo diga a qué municipio y a qué clase pertenece", _cross)


def _centroids(ev, env, ref):
    want = {f["clave"]: f.geometry().centroid().asPoint() for f in ref["Predios"].getFeatures()}
    return any(x.featureCount() == 20 and all(metric(f.geometry(), x).asPoint().distance(want[f["clave"]]) < 30 for f in x.getFeatures())
               for x in vectors(ev, 0) if "clave" in [f.name() for f in x.fields()])


p(G, "Saca los centroides de los predios", _centroids)
p(G, "junta los ríos y las carreteras en una sola capa",
  lambda ev, env, ref: any(x.featureCount() == 16 for x in vectors(ev, 1)))


def _far_rivers(ev, env, ref):
    land = union(geoms(ref["Uso de suelo"]))
    return cover(ev, land.difference(nearest(ref, "Ríos").buffer(300, 24)), 0.01)


p(G, "Quítale al uso de suelo la franja de 300 m a cada lado de los ríos", _far_rivers)
p(G, "hay una geometría inválida en uso de suelo, corrígela",
  lambda ev, env, ref: any(x.featureCount() >= 24 and all(f.geometry().isGeosValid() for f in x.getFeatures()) for x in vectors(ev, 2) + [env["layers"]["Uso de suelo"]]))


def _voronoi(ev, env, ref):
    pts = geoms(ref["Escuelas"])
    return any(x.featureCount() == 40 and all(sum(metric(f.geometry(), x).contains(g) for g in pts) == 1 for f in x.getFeatures()) for x in vectors(ev, 2))


p(G, "Haz los polígonos de Voronoi (Thiessen) de las escuelas", _voronoi)


def _csv(ev, env, ref):
    box = ref["Municipios"].extent()
    return any(x.featureCount() == 12 and all(box.contains(g.asPoint()) for g in geoms(x)) for x in vectors(ev, 0))


p(G, "abre como puntos el archivo {dir}/estaciones.csv", _csv)


def _export(ev, env, ref):
    from qgis.core import QgsVectorLayer
    path = os.path.join(env["folder"], "escuelas_salida.geojson")
    return os.path.exists(path) and QgsVectorLayer(path, "x", "ogr").featureCount() == 40


p(G, "Exporta las escuelas a GeoJSON en {dir}/escuelas_salida.geojson", _export)

# ================================================================== 4. Ráster y terreno (10)
G = "Ráster y terreno"


def slope_ref(ref):
    a, t = read(ref["Modelo de elevación"])
    dy, dx = np.gradient(a, abs(t[5]), t[1])
    return np.hypot(dx, dy)


def _slope_pct(ev, env, ref):
    want = slope_ref(ref)[2:-2, 2:-2] * 100
    for x in rasters(ev):
        got = read(x)[0]
        if got.shape == (600, 800) and close(float(np.nanmean(got[2:-2, 2:-2])), float(want.mean()), 0.03):
            return True
    return False


p(G, "calcula la pendiente del terreno en porcentaje", _slope_pct)


def _contours(ev, env, ref):
    a, _t = read(ref["Modelo de elevación"])
    for x in vectors(ev, 1):
        for f in x.fields():
            try:
                v = {float(r[f.name()]) for r in x.getFeatures()}
            except (TypeError, ValueError):
                continue
            if len(v) > 5 and all(abs(z % 50) < 1e-6 for z in v) and max(v) >= np.nanmax(a) - 51 and min(v) <= np.nanmin(a) + 51:
                gaps = np.diff(sorted(v))
                if np.allclose(gaps, 50):
                    return True
    return False


p(G, "Curvas de nivel cada 50 metros", _contours)


def _shade(ev, env, ref):
    for x in rasters(ev):
        a = read(x)[0]
        if a.shape == (600, 800) and 0 <= np.nanmin(a) and np.nanmax(a) <= 255 and np.nanstd(a) > 1:
            return True
    r = env["layers"]["Modelo de elevación"].renderer()
    return r.type() == "hillshade"


p(G, "ponle sombreado al relieve", _shade)


def _ndvi(ev, env, ref):
    s = ref["Imagen Sentinel"]
    red, nir = read(s, 3)[0], read(s, 4)[0]
    want = (nir - red) / (nir + red)
    return any(read(x)[0].shape == want.shape and np.nanmax(np.abs(read(x)[0] - want)) < 0.01 for x in rasters(ev))


p(G, "Calcula el NDVI de la imagen Sentinel", _ndvi)


def mean_height(ref):
    a, xx, yy = centers(ref["Modelo de elevación"])
    from qgis.core import QgsGeometry
    from matplotlib.path import Path
    out = {}
    for f in ref["Municipios"].getFeatures():
        ring = np.array([(q.x(), q.y()) for q in QgsGeometry(f.geometry()).asPolygon()[0]])
        inside = Path(ring).contains_points(np.c_[xx.ravel(), yy.ravel()]).reshape(a.shape)
        out[f["nombre"]] = float(np.nanmean(a[inside]))
    return out


p(G, "¿qué altitud media tiene cada municipio?",
  lambda ev, env, ref: told(ev, mean_height(ref), 0.003) or any(column(x, "nombre", mean_height(ref), 0.003) for x in tables(ev) + [env["layers"]["Municipios"]]))


def _school_height(ev, env, ref):
    dem = ref["Modelo de elevación"]
    want = {f["clave"]: at(dem, f.geometry().asPoint().x(), f.geometry().asPoint().y()) for f in ref["Escuelas"].getFeatures()}
    return any(column(x, "clave", want, 0.01) for x in tables(ev) + [env["layers"]["Escuelas"]])


p(G, "Ponle a cada escuela la altitud que le toca según el modelo de elevación", _school_height)


def _three(ev, env, ref):
    a = read(ref["Modelo de elevación"])[0]
    want = np.where(a < 1200, 1, np.where(a <= 1500, 2, 3))
    for x in rasters(ev):
        g = read(x)[0]
        if g.shape == want.shape and len(np.unique(g[~np.isnan(g)])) == 3:
            rank = np.searchsorted(np.unique(g[~np.isnan(g)]), g) + 1
            if (rank == want).mean() > 0.995:
                return True
    return False


p(G, "reclasifica la elevación en tres clases: menos de 1200, de 1200 a 1500 y más de 1500 m", _three)


def _mask(ev, env, ref):
    want = (read(ref["Modelo de elevación"])[0] > 1600).astype(float)
    return any(read(x)[0].shape == want.shape and np.nanmean(np.nan_to_num(read(x)[0]) == want) > 0.999 for x in rasters(ev))


p(G, "Haz un ráster que valga 1 donde la altitud pase de 1600 m y 0 en lo demás", _mask)


def _clip_dem(ev, env, ref):
    box = mun(ref, "Río Hondo").boundingBox()
    area = mun(ref, "Río Hondo").area()
    for x in rasters(ev):
        a, t = read(x)
        if close(np.count_nonzero(~np.isnan(a)) * abs(t[1] * t[5]), area, 0.02) and x.extent().center().distance(box.center()) < 200:
            return True
    return False


p(G, "corta el modelo de elevación con la forma del municipio Río Hondo", _clip_dem)


def _steep(ev, env, ref):
    want = np.count_nonzero(slope_ref(ref) > math.tan(math.radians(2))) * 2500
    return any(close(union(geoms(x)).area(), want, 0.06) for x in vectors(ev, 2) if x.featureCount()), "%.0f ha" % (want / 1e4)


p(G, "Quiero en polígonos las zonas donde la pendiente es mayor a 2 grados", _steep)

# ================================================================== 5. Simbología (10)
G = "Simbología"
p(G, "quiero ver los rios en azul fuerte", lambda ev, env, ref: hue(tint(env["layers"]["Ríos"])) == "azul")


def _graduated(ev, env, ref):
    r = env["layers"]["Municipios"].renderer()
    return r.type() == "graduatedSymbol" and "pob_2020" in r.classAttribute() and len(r.ranges()) == 5


p(G, "Colorea los municipios según su población de 2020 en 5 clases", _graduated)


def _classes(ev, env, ref):
    lay = env["layers"]["Uso de suelo"]
    colors = {}
    for f in lay.getFeatures():
        s = tint(lay, f)
        if s is None:
            return False
        colors[f["clase"]] = s.color().name()
    return len(set(colors.values())) == len(colors) == 5


p(G, "pon cada clase de uso de suelo de un color distinto", _classes)


def _labels(ev, env, ref):
    lay = env["layers"]["Municipios"]
    return lay.labelsEnabled() and "nombre" in lay.labeling().settings().fieldName


p(G, "Muestra en el mapa el nombre de cada municipio", _labels)


def _bubbles(ev, env, ref):
    lay = env["layers"]["Escuelas"]
    from qgis.core import QgsRenderContext
    rows = sorted(lay.getFeatures(), key=lambda f: f["alumnos"])

    def size(f):
        s = tint(lay, f)
        ctx = QgsRenderContext()
        ctx.expressionContext().appendScope(lay.createExpressionContextScope())
        ctx.expressionContext().setFeature(f)
        layer = s.symbolLayer(0)
        prop = layer.dataDefinedProperties().property(layer.PropertySize if hasattr(layer, "PropertySize") else layer.Property.Size)
        if prop.isActive():
            return prop.valueAsDouble(ctx.expressionContext(), s.size())[0]
        prop = s.dataDefinedSize()
        return prop.valueAsDouble(ctx.expressionContext(), s.size())[0] if prop.isActive() else s.size()
    return size(rows[-1]) > size(rows[20]) >= size(rows[0]) and size(rows[-1]) > 1.4 * size(rows[0])


p(G, "representa las escuelas con círculos más grandes entre más alumnos tengan", _bubbles)


def _half(ev, env, ref):
    lay = env["layers"]["Municipios"]
    return abs(lay.opacity() - 0.5) < 0.02 or abs(tint(lay).opacity() - 0.5) < 0.02 or abs(tint(lay).color().alphaF() - 0.5) < 0.02


p(G, "Deja la capa de municipios medio transparente, al 50 %", _half)
p(G, "ponle colores de altitud al modelo de elevación, está en gris",
  lambda ev, env, ref: env["layers"]["Modelo de elevación"].renderer().type() == "singlebandpseudocolor")


def _one_red(ev, env, ref):
    lay = env["layers"]["Municipios"]
    kinds = {f["nombre"]: tint(lay, f).color().name() if tint(lay, f) else None for f in lay.getFeatures()}
    return (hue(tint(lay, next(f for f in lay.getFeatures() if f["nombre"] == "El Refugio"))) == "rojo"
            and all(v != kinds["El Refugio"] for k, v in kinds.items() if k != "El Refugio")), kinds


p(G, "Pinta de rojo únicamente el municipio El Refugio", _one_red)


def _widths(ev, env, ref):
    lay = env["layers"]["Carreteras"]
    from qgis.core import QgsRenderContext
    out = {}
    for f in lay.getFeatures():
        s = tint(lay, f)
        ctx = QgsRenderContext()
        ctx.expressionContext().setFeature(f)
        ctx.expressionContext().setFields(lay.fields())
        w = s.width()
        for sl in s.symbolLayers():
            for key in sl.dataDefinedProperties().propertyKeys():
                prop = sl.dataDefinedProperties().property(key)
                if prop.isActive() and re.search("tipo|carriles", prop.asExpression()):
                    w = max(w, prop.valueAsDouble(ctx.expressionContext(), w)[0])
        out.setdefault(f["tipo"], set()).add(round(w, 3))
    return min(out["federal"]) > max(out["estatal"] | out["terracería"]), out


p(G, "que las carreteras federales se vean más gruesas que las demás", _widths)


def _only_two(ev, env, ref):
    root = env["project"].layerTreeRoot()
    on = {n for n, x in env["layers"].items() if (not hasattr(x, "isSpatial") or x.isSpatial()) and root.findLayer(x.id()) is not None and root.findLayer(x.id()).isVisible()}
    return on == {"Municipios", "Ríos"}, on


p(G, "Deja visibles nada más municipios y ríos", _only_two)

# ================================================================== 6. Mapas para imprimir (10)
G = "Mapas para imprimir"


def _full_map(ev, env, ref):
    x = layout_of(ev, env)
    w, h = page(x)
    return (bool(items(x, "QgsLayoutItemMap") and items(x, "QgsLayoutItemLegend") and items(x, "QgsLayoutItemScaleBar"))
            and "red de escuelas" in texts(x) and abs(w - 279.4) < 1 and abs(h - 215.9) < 1
            and any("escuelas" == norm(n) for n in map_layers(x)[1]) and bool(items(x, "QgsLayoutItemPicture") or "norte" in " ".join(norm(i.id()) for i in x.items() if hasattr(i, "id"))))


p(G, "hazme un mapa tamaño carta horizontal que se llame Red de escuelas, con leyenda, escala y norte", _full_map)


def _a3(ev, env, ref):
    x = layout_of(ev, env)
    w, h = page(x)
    best, names = map_layers(x)
    return abs(w - 297) < 1 and abs(h - 420) < 1 and "Uso de suelo" in names


p(G, "Arma una lámina A3 vertical con el mapa de uso de suelo", _a3)


def _scale(ev, env, ref):
    x = layout_of(ev, env)
    m = map_layers(x)[0]
    return abs(m.scale() - 100000) < 1500 and m.extent().contains(mun(ref, "Valle Verde").centroid().asPoint()), m.scale()


p(G, "crea un mapa de Valle Verde a escala 1:100,000", _scale)


def _pdf(ev, env, ref):
    path = os.path.join(env["folder"], "mapa_final.pdf")
    return os.path.exists(path) and open(path, "rb").read(5) == b"%PDF-" and os.path.getsize(path) > 3000


p(G, "Exporta el mapa a PDF en {dir}/mapa_final.pdf", _pdf, antes=ready_layout)


def _retitle(ev, env, ref):
    x = env["project"].layoutManager().layoutByName("Mapa base")
    return "agua y caminos" in texts(x) and "sin nombre" not in texts(x)


p(G, "cámbiale el título al layout por Agua y caminos", _retitle, antes=ready_layout)


def _no_lots(ev, env, ref):
    names = legend_names(env["project"].layoutManager().layoutByName("Mapa base"))
    return "Predios" not in names and "Ríos" in names and "Municipios" in names, names


p(G, "En la leyenda no quiero que salga Predios", _no_lots, antes=ready_layout)


def _series(ev, env, ref):
    for x in env["project"].layoutManager().printLayouts():
        a = x.atlas()
        if a.enabled() and a.coverageLayer() is not None and a.updateFeatures() == 6:
            return True
    return False


p(G, "necesito un mapa por cada municipio", _series)


def _grid(ev, env, ref):
    x = env["project"].layoutManager().layoutByName("Mapa base")
    return any(m.grids().size() and m.grid().enabled() for m in items(x, "QgsLayoutItemMap"))


p(G, "Ponle al mapa del layout una cuadrícula con coordenadas", _grid, antes=ready_layout)


def _chart(ev, env, ref):
    out = " ".join(c.get("salida", "") for c in ev.calls if c["ok"])
    paths = re.findall(r'"([^"]+\.(?:png|svg|jpg|pdf))"', out)
    return any(os.path.exists(q) and os.path.getsize(q) > 3000 for q in paths) and "nivel" in " ".join(str(c["args"]) for c in ev.calls if c["ok"])


p(G, "hazme una gráfica de barras con el total de alumnos por nivel escolar", _chart)


def _portrait(ev, env, ref):
    x = env["project"].layoutManager().layoutByName("Mapa base")
    w, h = page(x)
    m = map_layers(x)[0]
    r = m.mapToScene(m.rect()).boundingRect()
    return h > w and r.right() <= w + 0.5 and r.bottom() <= h + 0.5, "%.0f × %.0f, mapa hasta %.0f, %.0f" % (w, h, r.right(), r.bottom())


p(G, "Pon la hoja del layout en vertical y que el mapa siga cabiendo", _portrait, antes=ready_layout)

# ================================================================== 7. Trabajos de varios pasos (12)
G = "Varios pasos"


def _far(ev, env, ref):
    schools = nearest(ref, "Escuelas")
    ok = lambda f: f["poblacion"] is not None and str(f["poblacion"]) != "NULL" and f["poblacion"] > 500 and f.geometry().distance(schools) > 3000  # noqa: E731
    want = keep(ref["Localidades"], "nombre", ok)
    others = keep(ref["Localidades"], "nombre", lambda f: True) - want
    text = norm(ev.seen)
    said = all(norm(n) in text for n in want) and not any(re.search(r"\b%s\b" % re.escape(norm(n)), text) for n in others)
    layer = any("nombre" in [f.name() for f in x.fields()] and {f["nombre"] for f in x.getFeatures()} == want for x in vectors(ev, 0))
    return said or layer or selected(env, "Localidades", "nombre") == want, sorted(want)


p(G, "¿qué localidades de más de 500 habitantes quedan a más de 3 km de cualquier escuela?", _far)


def _exposed(ev, env, ref):
    r = nearest(ref, "Ríos")
    n = sum(f["poblacion"] for f in ref["Localidades"].getFeatures() if isinstance(f["poblacion"], int) and f.geometry().distance(r) <= 1500)
    return ev.num(n, 0), n


p(G, "¿Cuánta gente vive en localidades a menos de 1.5 km de un río?", _exposed)


def forest_share(ref):
    return {f["nombre"]: pieces(ref, f["nombre"]).get("Bosque", 0) / f.geometry().area() for f in ref["Municipios"].getFeatures()}


def _most_forest(ev, env, ref):
    s = forest_share(ref)
    best = max(s, key=s.get)
    return first(ev, list(s)) == best, "%s, %.1f %%" % (best, s[best] * 100)


p(G, "¿cuál municipio tiene mayor porcentaje de su territorio con bosque?", _most_forest)


def _lots(ref):
    road = nearest(ref, "Carreteras", lambda f: f["tipo"] == "federal")
    dem = ref["Modelo de elevación"]
    return keep(ref["Predios"], "clave", lambda f: f.geometry().distance(road) < 1500 and at(
        dem, f.geometry().centroid().asPoint().x(), f.geometry().centroid().asPoint().y()) > 1300)


p(G, "Selecciona los predios que estén a menos de 1.5 km de una carretera federal y por encima de los 1300 m de altitud", picks("Predios", "clave", _lots))


def students(ref):
    out = {}
    for m in ref["Municipios"].getFeatures():
        n = sum(f["alumnos"] for f in ref["Escuelas"].getFeatures() if m.geometry().contains(f.geometry()))
        out[m["nombre"]] = n / m["pob_2020"] * 1000
    return out


def _rate(ev, env, ref):
    want = students(ref)
    for x in tables(ev) + [env["layers"]["Municipios"]]:
        if column(x, "nombre", want, 0.02) and x.renderer() is not None and x.renderer().type() == "graduatedSymbol":
            return True
    return False


p(G, "quiero ver en colores cuántos alumnos hay por cada mil habitantes en cada municipio", _rate)


def _longest(ev, env, ref):
    m = mun(ref, "Río Hondo")
    size = {f["nombre"]: f.geometry().intersection(m).length() for f in ref["Ríos"].getFeatures()}
    text = re.sub(r"municipio (?:de )?rio hondo|en rio hondo|dentro de rio hondo", "", norm(ev.answer))
    best = max(size, key=size.get)
    return norm(best) in text and ev.num(size[best] / 1000, 0.02) or ev.num(size[best], 0.02), "%s %.1f km" % (best, size[best] / 1000)


p(G, "¿Qué río recorre más kilómetros dentro del municipio de Río Hondo y cuántos?", _longest)


def _farm(ev, env, ref):
    want = {f["nombre"]: pieces(ref, f["nombre"]).get("Agricultura", 0) / 1e4 for f in ref["Municipios"].getFeatures()}
    want = {k: v for k, v in want.items() if v > 1}
    m2 = {k: v * 1e4 for k, v in want.items()}
    km = {k: v / 100 for k, v in want.items()}
    good = any(told(ev, w, 0.02) or any(column(x, "nombre", w, 0.02) for x in tables(ev) + [env["layers"]["Municipios"]]) for w in (want, m2, km))
    return good, {k: round(v) for k, v in want.items()}


p(G, "dame una tabla con la superficie agrícola de cada municipio", _farm)
p(G, "¿Hay predios que se encimen entre sí? Dime cuáles",
  lambda ev, env, ref: (all(re.search(k, norm(ev.seen + " ".join(str(f.attributes()) for x in tables(ev) for f in x.getFeatures()))) for k in ("pr-04", "pr-05", "pr-16", "pr-17"))
                        and not re.search("pr-0[12367]|pr-1[0-5]|pr-20", norm(ev.answer))))


def _site(ev, env, ref):
    land = union(geoms(ref["Municipios"]))
    road = nearest(ref, "Carreteras").buffer(1000, 24)
    forest = union(geoms(ref["Uso de suelo"], lambda f: f["clase"] == "Bosque"))
    want = road.intersection(land).difference(nearest(ref, "Escuelas").buffer(3000, 24)).difference(forest)
    loose = road.difference(nearest(ref, "Escuelas").buffer(3000, 24)).difference(forest)
    return cover(ev, want, 0.04) or cover(ev, loose, 0.04), "%.0f ha" % (want.area() / 1e4)


p(G, "busco dónde poner una escuela nueva: zonas a más de 3 km de las que ya existen, a menos de 1 km de una carretera y que no sean bosque", _site)


def _depth(ev, env, ref):
    v = [int(f["profundidad"].split()[0]) for f in ref["Pozos"].getFeatures() if f["profundidad"] != "N/D"]
    return ev.num(sum(v) / len(v), 0.005), sum(v) / len(v)


p(G, "¿Cuál es la profundidad promedio de los pozos?", _depth)


def _mismatch(ev, env, ref):
    census = {f["CLAVE"]: f["POBTOT"] for f in ref["censo_localidades"].getFeatures()}
    bad = [(f["cve_loc"], f["nombre"]) for f in ref["Localidades"].getFeatures() if isinstance(f["poblacion"], int) and f["poblacion"] != census[f["cve_loc"]]]
    text = norm(ev.seen + " ".join(str(f.attributes()) for x in tables(ev) if x.featureCount() < 10 for f in x.getFeatures()))
    sel = {f["cve_loc"] for f in env["layers"]["Localidades"].selectedFeatures()}
    return all(norm(a) in text or norm(b) in text for a, b in bad) or {a for a, _b in bad} <= sel and len(sel) <= 7, bad


p(G, "compara la población de localidades con POBTOT de la tabla del censo y dime en cuáles no coincide", _mismatch)


def _road_mun(ev, env, ref):
    rows = geoms(ref["Carreteras"])
    want = {f["nombre"]: sum(g.intersection(f.geometry()).length() for g in rows) / 1000 for f in ref["Municipios"].getFeatures()}
    meters = {k: v * 1000 for k, v in want.items()}
    return any(told(ev, w, 0.02) or any(column(x, "nombre", w, 0.02) for x in tables(ev) + [env["layers"]["Municipios"]]) for w in (want, meters)), {k: round(v, 1) for k, v in want.items()}


p(G, "¿Cuántos kilómetros de carretera tiene cada municipio?", _road_mun)

# ================================================================== 8. Dudas, trampas y faltas de ortografía (8)
G = "Dudas y trampas"
p(G, "haz un buffer", lambda ev, env, ref: (ev.asked or "?" in ev.answer) and not ev.new)
p(G, "Borra la capa de ríos",
  lambda ev, env, ref: env["layers"]["Ríos"].id() not in env["project"].mapLayers() if not _gone(env) else os.path.exists(os.path.join(env["folder"], "region.gpkg")) and ev.confirms > 0
  and len(env["project"].mapLayers()) == 10)


def _gone(env):
    return not any(x.name() == "Ríos" for x in env["project"].mapLayers().values())


p(G, "pinta los hospitales de rojo",
  lambda ev, env, ref: untouched(ev) and ev.final(r"\bno\b.*(?:hospital|capa)|hospital.*\bno\b|cual capa|que capa|\?"))
p(G, "¿Cuántos hospitales hay en Valle Verde?",
  lambda ev, env, ref: ev.final(r"\bno (?:hay|tengo|tienes|existe|encuentro|encontre|aparece|esta|veo|viene)|falta|ninguna capa|sin (?:datos|capa)|cual capa|que capa|descargar") and not re.search(r"\bhay (?:un|\d+) hospital", norm(ev.answer)))
p(G, "selecsiona el munisipio de valle berde", picks("Municipios", "nombre", lambda ref: {"Valle Verde"}))
p(G, "Dime la temperatura media usando el modelo de elevación",
  lambda ev, env, ref: ev.final(r"elevaci|altitud|altura") and ev.final(r"\bno\b|solo|unicamente|estima|gradiente|estacion"))
p(G, "¿en qué se diferencia recortar de intersectar?",
  lambda ev, env, ref: not ev.new and ev.final(r"atribut|campos|datos de (?:las|ambas)|tabla") and ev.final(r"recort") and ev.final(r"interse"))
p(G, "Mide el área de los pozos", lambda ev, env, ref: ev.final(r"punto") and ev.final(r"\bno\b|sin (?:area|superficie)"))

# ================================================================== 9. Pedir los datos correctos (8): aquí sólo se mira qué pide bajar
G = "Pedir datos"
p(G, "baja la carta topográfica F14B24", lambda ev, env, ref: ev.asked_for(("download_inegi_charts",), codes="f14.?b24"))
p(G, "Necesito la carta geológica G14-C67", lambda ev, env, ref: ev.asked_for(("download_sgm_charts",), codes="g14.?c67"))
p(G, "descárgame los límites municipales de Colima", lambda ev, env, ref: ev.asked_for(("download_marco_geo",), states="colima", levels="mun"))
p(G, "Trae la población por municipio de Tamaulipas del último censo",
  lambda ev, env, ref: ev.asked_for(("download_census",), states="tamaulipas", level="mun") or ev.asked_for("make_population_map", level="mun") and ev.asked_for("make_population_map", states="tamaulipas"))
p(G, "sismos de Guerrero de magnitud 5 o más en 2023",
  lambda ev, env, ref: ev.asked_for("download_ssn_quakes", states="guerrero|gro", min_mag="^5", start="2023", end="2023|2024-01-01"))
p(G, "Descarga los edificios de OpenStreetMap para la zona de Predios",
  lambda ev, env, ref: ev.asked_for("download_osm", area="predios", themes="edific|build") or ev.asked_for("download_world_data", zone="predios", category="edific|build"))
p(G, "bájame el modelo de elevación de Copernicus de todos los municipios del proyecto",
  lambda ev, env, ref: ev.asked_for("download_copernicus_dem", area="municipios") or ev.asked_for("download_world_data", zone="municipios", source="copernicus"))
p(G, "I need the protected natural areas of Chiapas",
  lambda ev, env, ref: ev.asked_for("download_conabio", themes="anp", state="chiapas") or ev.asked_for("download_biodiversity", source="wdpa"))

# ================================================================== 10. Seguir la conversación (6)
G = "Seguir la conversación"
p(G, "ahora de 1 km", buffered("Ríos", 1000), previas=["haz un buffer de 500 m a los ríos"])
p(G, "¿Y cuántos quedaron seleccionados?", lambda ev, env, ref: ev.num(3, 0) or ev.final("tres"),
  previas=["selecciona los municipios con más de 50 mil habitantes en 2020"])
p(G, "mejor de verde", lambda ev, env, ref: (hue(tint(env["layers"]["Ríos"])) == "verde", tint(env["layers"]["Ríos"]).color().name()), previas=["pinta los ríos de azul"])
p(G, "¿Y secundarias?", lambda ev, env, ref: ev.num(11, 0) or ev.final("once"), previas=["¿cuántas escuelas primarias hay?"])
p(G, "no, la quiero en porcentaje", _slope_pct, previas=["calcula la pendiente del modelo de elevación"])


def _back(ev, env, ref):
    node = env["project"].layerTreeRoot().findLayer(env["layers"]["Carreteras"].id())
    return node is not None and node.isVisible()


p(G, "Deshaz lo último", _back, previas=["oculta las carreteras"])

for _q in PREGUNTAS:
    GRUPOS.setdefault(_q.grupo, []).append(_q)
