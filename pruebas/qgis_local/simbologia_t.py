"""Simbología avanzada dentro de Owen (2.80.0): los efectos, los relieves, el .lyrx, el 3D compartido y Procesos, sin ventana."""
import os
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsVectorLayer
from owen.core import i18n, maps, settings, symbology
from owen.tools import symbology_tools as T
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

i18n._STATE["lang"] = "es"
app = QgsApplication([], True)
app.initQgis()
gdal.UseExceptions()
from processing.core.Processing import Processing  # noqa: E402 - necesita la aplicación
Processing.initialize()
ok = total = 0


def check(name, got, extra=""):
    global ok, total
    total += 1
    ok += bool(got)
    if not got:
        print("MAL", name, extra)


def run(tool, **args):
    return qt.registry.execute(tool, args)


def fails(name, text, tool, **args):
    try:
        check(name, False, "no falló: %s" % (run(tool, **args),))
    except ToolError as exc:
        check(name, text in str(exc), str(exc))


def look(layer):
    """Cómo se ve la capa, en texto: sirve para saber si deshacer la dejó igual."""
    from qgis.PyQt.QtXml import QDomDocument
    doc = QDomDocument()
    from qgis.core import QgsReadWriteContext
    return doc_text(layer.renderer().save(doc, QgsReadWriteContext())), layer.blendMode(), layer.featureBlendMode()


def doc_text(element):
    from qgis.PyQt.QtXml import QDomDocument
    doc = QDomDocument()
    doc.appendChild(doc.importNode(element, True))
    return doc.toString()


def vector(name, kind, shapes):
    layer = QgsVectorLayer("%s?crs=EPSG:32614&field=nombre:string&field=ELEV:double" % kind, name, "memory")
    feats = []
    for i, wkt in enumerate(shapes):
        f = QgsFeature(layer.fields())
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        f.setAttributes(["n%d" % i, 100.0 * (i + 1)])
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    layer.updateExtents()
    return layer


with TemporaryDirectory() as folder:
    n, cell = 160, 25
    y, x = np.mgrid[0:n, 0:n]
    z = (900 + 600 * np.exp(-((x - 80) ** 2 + (y - 70) ** 2) / 900) + 90 * np.sin(x / 9.0) * np.cos(y / 11.0)).astype("float32")
    path = os.path.join(folder, "mde.tif")
    ds = gdal.GetDriverByName("GTiff").Create(path, n, n, 1, gdal.GDT_Float32)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32614)
    ds.SetProjection(srs.ExportToWkt())
    ds.SetGeoTransform((500000, cell, 0, 2500000, 0, -cell))
    ds.GetRasterBand(1).SetNoDataValue(-9999)
    ds.GetRasterBand(1).WriteArray(z)
    ds = None
    project = QgsProject.instance()
    dem = QgsRasterLayer(path, "Sierra")
    project.setCrs(dem.crs())
    pts = vector("Pozos", "Point", ["Point(%d 2498000)" % (500500 + 300 * i) for i in range(5)])
    lines = vector("Rios", "LineString", ["LineString(500500 %d, 502000 %d, 503500 %d)" % (2497000 + 200 * i, 2497300 + 200 * i, 2497000 + 200 * i) for i in range(4)])
    polys = vector("Predios", "Polygon", ["Polygon((%d 2498500, %d 2498500, %d 2499500, %d 2499500, %d 2498500))" % (a, a + 800, a + 800, a, a)
                                          for a in (500500, 501300, 502100)])
    project.addMapLayers([dem, pts, lines, polys])
    qt = QgisTools(None)
    with patch.object(settings, "download_dir", lambda *a, **k: folder), patch.object(settings, "system_downloads", lambda *a, **k: folder):
        # ---- los 27 efectos, cada uno en una capa de su tipo, y deshacer
        from owen.simbologia.core import recipes
        check("mismas recetas que el panel", set(T.RECIPES) == set(recipes.CATALOG), set(T.RECIPES) ^ set(recipes.CATALOG))
        for key in T.RECIPES:
            fits = [l for l in (pts, lines, polys) if key in recipes.available(l)]
            check("tiene capa: " + key, fits)
            for layer in fits:
                before = look(layer)
                try:
                    r = run("apply_symbol_recipe", layer=layer.name(), recipe=key, **({"field": "ELEV"} if key in recipes.NEEDS_FIELD else {}))
                    changed = look(layer) != before
                    check("%s cambia %s" % (key, layer.name()), changed, r)
                    qt.undo_last() if hasattr(qt, "undo_last") else run("undo_last_change")
                    check("%s se deshace en %s" % (key, layer.name()), look(layer) == before)
                except Exception as exc:  # noqa: BLE001
                    check("%s en %s" % (key, layer.name()), False, "%s: %s" % (type(exc).__name__, exc))
        fails("efecto de otra geometría", "no sirve para", "apply_symbol_recipe", layer="Predios", recipe="cometa")
        fails("pide el campo", "¿Con qué campo", "apply_symbol_recipe", layer="Predios", recipe="tanaka")
        fails("Tanaka no va con líneas", "curvas iluminadas del MDE", "apply_symbol_recipe", layer="Rios", recipe="tanaka")
        r = run("apply_symbol_recipe", layer="Pozos", recipe="luciernaga", color="azul")
        check("avisa del fondo oscuro", "oscuro" in r["message"], r)
        check("respeta el color puesto", pts.customProperty("owen_color") == pts.renderer().symbol().color().name())
        run("undo_last_change")
        # ---- los ocho relieves
        for style in T.RELIEF:
            count = len(project.mapLayers())
            try:
                r = run("terrain_style", dem="Sierra", style=style)
            except Exception as exc:  # noqa: BLE001
                check("relieve " + style, False, "%s: %s" % (type(exc).__name__, exc))
                continue
            check("relieve " + style, len(project.mapLayers()) == count + len(r["layers"]) and all(
                l.isValid() for l in project.mapLayers().values()), r)
            if style == "terrazas":
                from qgis.core import QgsRenderContext, QgsSymbolLayerUtils
                stack = project.mapLayersByName(r["layers"][0])[0]
                context = QgsRenderContext()
                context.setExpressionContext(stack.createExpressionContext())
                fill = stack.renderer().symbol().symbolLayer(0)
                props, seen = fill.dataDefinedProperties(), []
                for f in stack.getFeatures():
                    context.expressionContext().setFeature(f)
                    values = [props.property(k).value(context.expressionContext(), None)[0] for k in props.propertyKeys()]
                    lift = next(QgsSymbolLayerUtils.toPoint(v)[0].y() for v in values if str(v).startswith("0,"))
                    seen.append((f["ELEV_MIN"], lift, next(str(v) for v in values if not str(v).startswith("0,"))))
                seen.sort()
                check("las terrazas suben de verdad", seen[0][1] == 0 and seen[-1][1] < -40, (seen[0], seen[-1]))
                check("cada terraza con su color", len({s[2] for s in seen}) == len({s[0] for s in seen}), seen)
            check("guardado " + style, os.path.isdir(r["folder"]) and r["folder"].startswith(os.path.join(folder, "Relieve")), r["folder"])
            run("undo_last_change")
            check("deshacer " + style, len(project.mapLayers()) == count and not project.layerTreeRoot().findGroups(), len(project.mapLayers()))
        fails("no es un MDE", "no es un ráster", "terrain_style", dem="Predios", style="grafito")
        fails("terrazas absurdas", "demasiados escalones", "terrain_style", dem="Sierra", style="terrazas", interval=0.01)
        with patch.object(T, "MAX_CELLS", 5000):
            r = run("terrain_style", dem="Sierra", style="grafito")
            check("un modelo enorme se aligera", "celdas" in r["message"], r["message"])
            run("undo_last_change")
        # ---- .lyrx
        r = run("export_arcgis_style", layer="Predios")
        check("lyrx", os.path.getsize(r["path"]) > 500 and r["path"].endswith(".lyrx"), r)
        fails("no pisa archivos", "Ya existe", "export_arcgis_style", layer="Predios", path=r["path"])
        check("segundo nombre", run("export_arcgis_style", layer="Predios")["path"] != r["path"])
        from owen.simbologia.core import arcgis_import
        renderer, _config, _notes = arcgis_import.renderer_from_lyrx(r["path"], polys)
        check("el .lyrx se puede leer de vuelta", renderer is not None and renderer.type() == polys.renderer().type(), renderer)
    # ---- el 3D: una sola configuración por capa, la lean desde un panel o desde el otro
    from owen.core import symbol3d
    try:
        import qgis._3d  # noqa: F401
        has_3d = True
    except ImportError:
        has_3d = False
    from qgis.core import Qgis
    has_3d = has_3d and Qgis.QGIS_VERSION_INT >= 34200            # antes, Owen no cambia el 3D de una capa
    if has_3d:
        from owen.simbologia import simbologia_3d
        from owen.simbologia.simbologia_3d import engine
        run("style_3d", layer="Predios", height="40")
        check("Owen guarda el suyo", polys.customProperty(symbol3d.KEY) and not polys.customProperty(symbol3d.ADVANCED_KEY))
        seen = simbologia_3d.stored_options(polys)
        check("la pestaña 3D lee lo de Owen", seen and "40" in str(seen), seen)
        engine.apply_to_layer(polys, engine.load_options(polys))
        check("la pestaña 3D toma el lugar", polys.customProperty(symbol3d.ADVANCED_KEY) and not polys.customProperty(symbol3d.KEY))
        back = symbol3d.read(polys)
        check("Owen lee lo de la pestaña 3D", back and "40" in str(back), back)
        # un detalle que sólo tiene la pestaña 3D sobrevive a los cambios del panel sencillo y a tender y levantar la capa
        engine.apply_to_layer(polys, {**engine.DEFAULTS, "extrusion": "max", "expression": "ELEV", "exaggeration": 2.0, "material": "glossy", "faces": "walls",
                                      "color_source": "single", "color": "#80aa3311"})
        symbol3d.apply(polys, dict(symbol3d.read(polys), offset=12.0))
        kept = engine.load_options(polys)
        check("el panel sencillo conserva lo fino", [kept[k] for k in ("offset", "extrusion", "expression", "exaggeration", "material", "faces", "color")]
              == [12.0, "max", "ELEV", 2.0, "glossy", "walls", "#80aa3311"], kept)
        symbol3d.apply(polys, dict(symbol3d.read(polys), enabled=False))
        check("tendida no tiene 3D", polys.renderer3D() is None and engine.load_options(polys) is None)
        symbol3d.apply(polys, dict(symbol3d.read(polys), enabled=True))
        check("al levantarla vuelve igual", engine.load_options(polys) == kept and not polys.customProperty(symbol3d.PAUSED_KEY), engine.load_options(polys))
        symbol3d.apply(polys, dict(symbol3d.read(polys), height="", height_value=7.0))
        now = engine.load_options(polys)
        check("otra altura no arrastra la exageración de antes", (now["expression"], now["exaggeration"], now["faces"]) == ("7", 1.0, "walls"), now)
        engine.remove_from_layer(polys)
        check("quitar limpia los dos", not polys.customProperty(symbol3d.ADVANCED_KEY) and not polys.customProperty(symbol3d.KEY) and polys.renderer3D() is None)
# ---- encendido, apagado y el complemento suelto
fails("sin panel avisa cómo encenderlo", "Configuración", "open_symbology")
with patch.object(maps, "other_active", lambda name: name == symbology.STANDALONE):
    check("con el suelto activo no enciende", symbology.start(object()) is False)
    fails("con el suelto activo manda a su botón", "suelto", "open_symbology")
registry = QgsApplication.processingRegistry()
symbology.start_provider()
provider = registry.providerById("simbologia_avanzada")
check("Procesos sin ventana", provider is not None and len(provider.algorithms()) == 19, provider and len(provider.algorithms()))
symbology.start_provider()
symbology.stop_provider()
check("Procesos se retira", registry.providerById("simbologia_avanzada") is None)
print("RESULTADO %d / %d" % (ok, total), flush=True)
os._exit(0 if ok == total else 1)
