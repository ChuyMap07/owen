"""El panel Simbología avanzada desde el chat: abrirlo donde se necesita, aplicar sus recetas cartográficas, crear sus sombreados de
relieve y guardar la simbología de una capa para ArcGIS Pro. El trabajo lo hace `simbologia/`; ver `core/symbology.py`."""

import os
import re

from ..core import symbology
from ..core.i18n import tr
from ..core.text import normalize
from . import map_effects
from .registry import RISK_EDIT, RISK_VIEW, Param, ToolError

RELIEF = {"grafito": "Sombreado grafito", "cromatico": "Sombreado cromático", "ambiental": "Sombreado ambiental",
          "bruma": "Bruma en los valles", "guijarros": "Guijarros", "achurado": "Achurado por orientación",
          "terrazas": "Terrazas con falso 3D", "tanaka": "Curvas iluminadas (Tanaka)", "oblicuo": "Relieve oblicuo"}
MAX_CELLS = 9_000_000          # los sombreados calculan con la matriz completa en memoria
RECIPES = ("luciernaga", "destello", "orbe", "sombra", "borde", "rio", "cometa", "iluminar", "achurado", "tanaka", "costa", "punteado",
           "acuarela", "papel", "banda", "humo", "oleaje", "madera", "cruz", "rayado", "generalizar", "montanas", "cerros", "arboles",
           "cubos", "despegado", "velo")


def _folder(name):
    """Carpeta nueva para las capas del relieve: la de resultados, la de descargas o una temporal."""
    from qgis.core import QgsProject
    from ..core import settings
    chosen = QgsProject.instance().readEntry("owen", "output_folder", "")[0]
    root = chosen if chosen and os.path.isdir(chosen) else settings.download_dir()
    if not root:
        import tempfile
        return tempfile.mkdtemp(prefix="owen_relieve_")
    base = os.path.join(root, "Relieve", re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_") or "relieve")
    path, i = base, 2
    while os.path.exists(path):
        path, i = "%s_%d" % (base, i), i + 1
    os.makedirs(path)
    return path


def _lighter(layer, folder):
    """(capa, factor): el mismo MDE con celdas más grandes si no cabe en memoria."""
    from osgeo import gdal
    from qgis.core import QgsRasterLayer
    from . import rkit
    cells = layer.width() * layer.height()
    if cells <= MAX_CELLS:
        return layer, 1.0
    factor = (cells / MAX_CELLS) ** 0.5
    path = os.path.join(folder, "mde.tif")
    out = gdal.Translate(path, rkit.source_path(layer), width=int(layer.width() / factor), height=int(layer.height() / factor),
                         resampleAlg="average", creationOptions=["COMPRESS=DEFLATE", "TILED=YES"])
    if out is None:
        raise ToolError("No pude preparar el modelo de elevación.")
    out = None  # noqa: F841 - cierra el archivo
    return QgsRasterLayer(path, layer.name()), factor


def register(qtools):
    reg = qtools.registry

    @reg.tool("open_symbology",
              "Abre el panel Simbología avanzada (al estilo de ArcGIS Pro) con una capa, para que la persona ajuste el estilo a mano.",
              [Param("layer", "string", "capa (por defecto la activa)", required=False),
               Param("tab", "string", "pestaña", required=False, enum=list(symbology.PLACES))], risk=RISK_VIEW)
    def open_symbology(layer=None, tab=None):
        if symbology.panel() is None:
            if symbology.standalone_active():
                raise ToolError("Está activo el complemento Simbología avanzada suelto: usa su botón, arriba de las capas.")
            raise ToolError("El panel Simbología avanzada está apagado. Enciéndelo en Configuración › General › Simbología avanzada.")
        target = qtools.resolve_layer(layer) if layer else qtools.iface.activeLayer()
        shown = symbology.show(target, tab)
        text = tr("Abrí Simbología avanzada con «%s».") % target.name() if target is not None else tr("Abrí Simbología avanzada. Elige una capa.")
        if tab and not shown:
            text += " " + tr("La pestaña %s no aplica a esa capa.") % tab
        return {"message": text}

    @reg.tool("apply_symbol_recipe",
              "Aplica a una capa vectorial un efecto cartográfico listo: luciernaga (brillo), destello, orbe (esfera de vidrio), sombra, borde, "
              "rio (se ensancha), cometa, iluminar, achurado, tanaka (curvas iluminadas), costa, punteado, acuarela, papel (recortado), banda "
              "(mapa político), humo, oleaje, madera (grabado), cruz (punto de cruz), rayado, generalizar, montanas, cerros, arboles, cubos, "
              "despegado, velo (desvanece lo de afuera).",
              [Param("layer", "string", "capa vectorial"), Param("recipe", "string", "efecto", enum=list(RECIPES)),
               Param("color", "string", "color; sin decirlo, el del efecto", required=False),
               Param("size", "number", "tamaño: 1 = normal, 2 = doble", required=False, default=1),
               Param("field", "string", "campo numérico, sólo para tanaka (altitud) y cubos (valor)", required=False),
               Param("keep_classes", "boolean", "conservar las clases y colores que ya tiene la capa", required=False, default=True)],
              risk=RISK_EDIT, aliases={"capa": "layer", "receta": "recipe", "efecto": "recipe", "effect": "recipe", "campo": "field"})
    def apply_symbol_recipe(layer, recipe, color=None, size=1, field=None, keep_classes=True):
        from ..simbologia.compat import geometry_kind
        from ..simbologia.core import recipes
        from .style_tools import _color
        lyr = qtools.resolve_layer(layer, vector=True)
        title, _help, own, kinds = recipes.CATALOG[recipe]
        kind = geometry_kind(lyr)
        if kind not in kinds:
            if recipe == "tanaka" and kind == "line":
                raise ToolError("Las curvas iluminadas se dibujan con el terreno, no con líneas. Pídeme «haz curvas iluminadas del MDE».")
            fits = [recipes.CATALOG[k][0] for k in recipes.available(lyr)]
            raise ToolError("«%s» no sirve para «%s». Para esa capa puedes usar: %s." % (title, lyr.name(), ", ".join(fits)))
        if recipe in recipes.NEEDS_FIELD:
            numeric = [f.name() for f in lyr.fields() if f.isNumeric()]
            field = qtools._field(lyr, field) if field else next((f for f in numeric if f.upper() == "ELEV_MIN"), None)
            if field not in numeric:
                raise ToolError("¿Con qué campo numérico de «%s»? Tiene: %s." % (lyr.name(), ", ".join(numeric[:15]) or tr("ninguno")))
        keep = keep_classes is not False and not color and recipe not in recipes.WHOLE_LAYER and recipes.has_classes(lyr)
        before = lyr.renderer().clone() if lyr.renderer() else None
        blend, features = lyr.blendMode(), lyr.featureBlendMode()
        try:
            recipes.apply_recipe(lyr, recipe, _color(color) if color else own, max(0.1, min(10.0, float(size or 1))), keep_classes=keep,
                                 elevation_field=field)
        except (recipes.RecipeError, ValueError) as exc:
            raise ToolError(str(exc)) from exc

        def undo():
            if before is not None:
                lyr.setRenderer(before.clone())
            lyr.setBlendMode(blend)
            lyr.setFeatureBlendMode(features)
            qtools._refresh(lyr)
        qtools._push_undo(tr("estilo de '%s'") % lyr.name(), undo)
        if color:
            _respect(lyr)
        qtools._refresh(lyr)
        text = tr("«%s» con el efecto %s.") % (lyr.name(), tr(title))
        if keep:
            text += " " + tr("Conservé sus clases y colores.")
        if recipe in ("luciernaga", "destello"):
            text += " " + tr("Luce mejor sobre un fondo oscuro.")
        return {"message": text, "layers": [lyr.name()]}

    @reg.tool("terrain_style",
              "Relieve artístico desde un modelo de elevación: grafito, cromatico (tres luces), ambiental, bruma (niebla en los valles), "
              "guijarros, achurado (trazos según la orientación), terrazas (falso 3D en el mapa), tanaka (curvas iluminadas) u oblicuo (montañas levantadas).",
              [Param("dem", "string", "modelo de elevación (ráster)"), Param("style", "string", "tipo", enum=list(RELIEF)),
               Param("interval", "number", "metros entre terrazas o curvas; sin decirlo, se elige", required=False)],
              risk=RISK_EDIT, aliases={"layer": "dem", "mde": "dem", "estilo": "style", "tipo": "style", "intervalo": "interval"})
    def terrain_style(dem, style, interval=None):
        from qgis.core import QgsProject, QgsRasterBandStats, QgsRasterLayer, QgsVectorLayer
        from ..simbologia.core import recipes, terrain
        layer = qtools.resolve_layer(dem)
        if not isinstance(layer, QgsRasterLayer):
            raise ToolError("«%s» no es un ráster. El relieve necesita un modelo de elevación." % layer.name())
        if layer.bandCount() != 1:
            raise ToolError("«%s» tiene %d bandas: parece una imagen, no un modelo de elevación." % (layer.name(), layer.bandCount()))
        folder = _folder("%s_%s" % (layer.name(), style))
        source, factor = _lighter(layer, folder)
        try:
            if style in ("terrazas", "tanaka"):
                stats = source.dataProvider().bandStatistics(1, QgsRasterBandStats.Stats.All if hasattr(QgsRasterBandStats, "Stats") else QgsRasterBandStats.All)
                span = stats.maximumValue - stats.minimumValue
                if not span > 0:
                    raise ToolError("«%s» no tiene desniveles." % layer.name())
                step = float(interval or _nice(span / 14))
                if not step > 0 or span / step > 150:
                    raise ToolError("Con %g m saldrían demasiados escalones. Prueba con %g m." % (step, _nice(span / 14)))
                out = QgsVectorLayer(terrain.contour_polygons(source, folder, step), "%s — %s" % (tr(RELIEF[style]), layer.name()), "ogr")
                if not out.isValid():
                    raise ToolError("No pude abrir el relieve que calculé.")
                if style == "tanaka":
                    recipes.apply_recipe(out, "tanaka", recipes.CATALOG["tanaka"][2], elevation_field="ELEV_MIN")
                else:
                    terrain.style_stack(out, "ELEV_MIN", max(1e-6, span / 60.0))      # la más alta queda a 60 puntos de la base
                made = [out]
            elif style == "oblicuo":
                made = [terrain.oblique_dem(source, folder)]
            elif style == "achurado":
                made = [terrain.aspect_hachures(source, folder)]
            else:
                build = {"grafito": terrain.build_graphite, "cromatico": terrain.build_chromatic, "ambiental": terrain.build_ambient,
                         "bruma": terrain.build_mist, "guijarros": terrain.build_pebbles}[style]
                made = [x[0] for x in build(source, folder)]
        except terrain.TerrainError as exc:
            raise ToolError(str(exc)) from exc
        project = QgsProject.instance()
        root = project.layerTreeRoot()
        name = "%s — %s" % (tr(RELIEF[style]), layer.name())
        group = root.insertGroup(0, name) if len(made) > 1 else None
        for item in reversed(made):                 # `made` va de abajo hacia arriba
            project.addMapLayer(item, False)
        for item in made:
            group.insertLayer(0, item) if group is not None else root.insertLayer(0, item)
            qtools.mark_result(item)
        ids = [x.id() for x in made]

        def undo():
            project.removeMapLayers([i for i in ids if project.mapLayer(i) is not None])
            found = root.findGroup(name) if group is not None else None
            if found is not None and not found.children():
                found.parent().removeChildNode(found)
        qtools._push_undo(tr(RELIEF[style]), undo)
        text = tr("Listo: «%s» con «%s».") % (tr(RELIEF[style]), layer.name())
        if style == "tanaka":
            text += " " + tr("Una curva cada %g m.") % step
        if style == "terrazas":
            text += " " + tr("Una terraza cada %g m.") % step
        if style == "oblicuo":
            text += " " + tr("Las montañas se ven levantadas, así que ya no coincide exactamente con las otras capas.")
        if factor > 1.01:
            text += " " + tr("El modelo es muy grande: usé celdas %.1f veces mayores.") % factor
        return {"message": text, "layers": [x.name() for x in made], "folder": folder}

    @reg.tool("use_arcgis_gallery",
              "Símbolos y esquemas de color del ArcGIS Pro instalado en la computadora. Sin `name` trae la galería a QGIS (una vez). Con capa y "
              "nombre pone ese símbolo (kind=symbol) o ese esquema de color a un ráster o a una capa por clases (kind=ramp).",
              [Param("layer", "string", "capa", required=False), Param("name", "string", "símbolo o esquema que se busca, p. ej. «Hospital»", required=False),
               Param("kind", "string", "qué se busca", required=False, enum=["symbol", "ramp"], default="symbol"),
               Param("size", "number", "tamaño del símbolo en mm", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "symbol": "name", "simbolo": "name", "ramp": "name", "nombre": "name", "tamano": "size"})
    def use_arcgis_gallery(layer=None, name=None, kind="symbol", size=None):
        from ..core import arcgis_names
        from ..simbologia.compat import geometry_kind
        from ..simbologia.core.arcgis_gallery import RAMP
        from qgis.core import QgsRasterLayer, QgsSingleSymbolRenderer
        library, source = symbology.gallery()
        if library is None or not name and source and library.outdated(source):
            if not source:
                raise ToolError("No encontré ArcGIS Pro en esta computadora. Owen no trae símbolos de Esri: los lee del ArcGIS Pro que tengas instalado.")
            if not symbology.bring_gallery():
                raise ToolError("El panel Simbología avanzada está apagado. Enciéndelo en Configuración › General › Simbología avanzada.")
            return {"message": tr("Estoy trayendo la galería de tu ArcGIS Pro. El avance se ve en Simbología avanzada; cuando termine, pídeme el símbolo.")}
        if not name:
            kinds = [(k, len(library.entries(k))) for k in ("point", "line", "polygon", RAMP)]
            return {"message": tr("La galería de ArcGIS Pro ya está en tu QGIS: %d símbolos de punto, %d de línea, %d de polígono y %d esquemas de color.")
                    % tuple(n for _k, n in kinds)}
        lyr = qtools.resolve_layer(layer) if layer else qtools.iface.activeLayer()
        if lyr is None:
            raise ToolError("¿A qué capa se lo pongo?")
        raster = isinstance(lyr, QgsRasterLayer)
        if raster:
            kind = "ramp"
        wanted = RAMP if kind == "ramp" else geometry_kind(lyr)
        found = arcgis_names.search(library.entries(wanted), name)
        if not found:
            near = arcgis_names.categories(library.categories(wanted))
            raise ToolError("No encontré «%s» en la galería de ArcGIS Pro. Sus nombres están en el idioma de tu ArcGIS. Categorías: %s."
                            % (name, ", ".join(near) or tr("ninguna")))
        key, label, _category = found[0]
        before = lyr.renderer().clone() if lyr.renderer() else None
        if kind == "ramp":
            _use_ramp(lyr, library.ramp(key), raster)
        else:
            symbol = library.symbol(key)
            if symbol is None:
                raise ToolError("No pude leer ese símbolo de la galería.")
            if size:
                size = max(0.1, min(60.0, float(size)))
                if hasattr(symbol, "setSize"):
                    symbol.setSizeUnit(map_effects.render_mm())
                    symbol.setSize(size)
                elif hasattr(symbol, "setWidth"):
                    symbol.setWidth(size)
            lyr.setRenderer(QgsSingleSymbolRenderer(symbol))
        _respect(lyr)

        def undo():
            if before is not None:
                lyr.setRenderer(before.clone())
            qtools._refresh(lyr)
        qtools._push_undo(tr("estilo de '%s'") % lyr.name(), undo)
        qtools._refresh(lyr)
        text = tr("«%s» con «%s» de la galería de ArcGIS Pro.") % (lyr.name(), label)
        others = list(dict.fromkeys(e[1] for e in found[1:] if e[1] != label))[:6]
        if others:
            text += " " + tr("También hay:") + " " + ", ".join(others) + "."
        return {"message": text, "layers": [lyr.name()]}

    @reg.tool("export_arcgis_style", "Guarda la simbología, las etiquetas y los filtros de una capa como archivo .lyrx para ArcGIS Pro.",
              [Param("layer", "string", "capa"), Param("path", "string", "archivo .lyrx; sin decirlo, junto a tus resultados", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "archivo": "path", "output": "path"})
    def export_arcgis_style(layer, path=None):
        from ..core import settings
        from ..simbologia.core import lyrx_export
        from qgis.core import QgsProject
        lyr = qtools.resolve_layer(layer)
        if not path:
            folder = QgsProject.instance().readEntry("owen", "output_folder", "")[0]
            if not folder or not os.path.isdir(folder):
                folder = settings.download_dir() or settings.system_downloads()
            slug = re.sub(r"[^\w\-]+", "_", lyr.name()).strip("_") or "capa"
            path, i = os.path.join(folder, slug + ".lyrx"), 2
            while os.path.exists(path):
                path, i = os.path.join(folder, "%s_%d.lyrx" % (slug, i)), i + 1
        path = os.path.expanduser(str(path))
        if not path.lower().endswith(".lyrx"):
            path += ".lyrx"
        if not os.path.isdir(os.path.dirname(path) or "."):
            raise ToolError("No existe la carpeta «%s»." % os.path.dirname(path))
        if os.path.exists(path):
            raise ToolError("Ya existe «%s». Dime otro nombre." % path)
        try:
            notes = lyrx_export.export_lyrx(lyr, path)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        text = tr("Guardé la simbología de «%s» para ArcGIS Pro.") % lyr.name()
        if notes:
            text += "\n" + tr("No pasó igual:") + " " + "; ".join(str(x) for x in notes) + "."
        return {"message": text, "path": path, "files": [path]}


def _respect(lyr):
    """Color pedido por la persona: `design_map` no lo cambia."""
    r = lyr.renderer()
    if r is not None and r.type() == "singleSymbol" and r.symbol() is not None:
        lyr.setCustomProperty("owen_color", r.symbol().color().name())


def _use_ramp(lyr, ramp, raster):
    """El esquema de color en un ráster de una banda (continuo, con sus valores actuales) o en las clases que ya tiene una capa."""
    from qgis.core import QgsColorRampShader, QgsRasterBandStats, QgsRasterShader, QgsSingleBandPseudoColorRenderer
    if ramp is None:
        raise ToolError("No pude leer ese esquema de color de la galería.")
    if not raster:
        renderer = lyr.renderer().clone() if lyr.renderer() else None
        if renderer is None or renderer.type() not in ("graduatedSymbol", "categorizedSymbol"):
            raise ToolError("«%s» no tiene clases. Primero píntala por un campo y después le pongo el esquema de color." % lyr.name())
        renderer.updateColorRamp(ramp)
        lyr.setRenderer(renderer)
        return
    if lyr.bandCount() != 1:
        raise ToolError("«%s» tiene %d bandas: un esquema de color sirve para rásteres de una banda." % (lyr.name(), lyr.bandCount()))
    old = lyr.renderer()
    low, high = (old.classificationMin(), old.classificationMax()) if old is not None and old.type() == "singlebandpseudocolor" else (None, None)
    if low is None or not low < high:
        every = QgsRasterBandStats.Stats.All if hasattr(QgsRasterBandStats, "Stats") else QgsRasterBandStats.All
        stats = lyr.dataProvider().bandStatistics(1, every, lyr.extent(), 250000)
        low, high = stats.minimumValue, stats.maximumValue
    if not low < high:
        raise ToolError("«%s» tiene un solo valor." % lyr.name())
    function = QgsColorRampShader(low, high, ramp)
    function.classifyColorRamp()
    shader = QgsRasterShader(low, high)
    shader.setRasterShaderFunction(function)
    renderer = QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), 1, shader)
    renderer.setClassificationMin(low)
    renderer.setClassificationMax(high)
    lyr.setRenderer(renderer)


def _nice(value):
    """1, 2, 2.5 o 5 por una potencia de 10, cerca de `value`."""
    from math import floor, log10
    power = 10.0 ** floor(log10(value))
    return min((k * power for k in (1, 2, 2.5, 5, 10)), key=lambda x: abs(x - value))
