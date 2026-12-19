import os, sys, json, traceback
sys.path.insert(0,os.environ.get("OWEN_PLUGINS","/tmp/qt44/plugins"))
from qgis.core import *
from qgis.gui import QgsMapCanvas, QgsMessageBar, QgsLayerTreeView, QgsLayerTreeMapCanvasBridge
app=QgsApplication([],True); app.initQgis()
from processing.core.Processing import Processing; Processing.initialize()
from qgis.PyQt.QtWidgets import QMainWindow, QToolBar, QDockWidget, QWidget, QVBoxLayout
from qgis.PyQt.QtCore import QTimer, Qt
from qgis.core import QgsLayerTreeModel
import qgis.utils as qu
mw=QMainWindow(); mbar=mw.menuBar(); plugm=mbar.addMenu("&Complementos"); vecm=mbar.addMenu("&Vectorial"); mbar.addMenu("&Web")
tb=QToolBar("Complementos"); mw.addToolBar(tb)
canvas=QgsMapCanvas(); bar=QgsMessageBar(); c=QWidget(); lay=QVBoxLayout(c); lay.addWidget(bar); lay.addWidget(canvas); mw.setCentralWidget(c)
root=QgsProject.instance().layerTreeRoot(); bridge=QgsLayerTreeMapCanvasBridge(root, canvas)
view=QgsLayerTreeView(); ltm=QgsLayerTreeModel(root); view.setModel(ltm)
mw.resize(1400,900); mw.show()
class Iface:
    def __init__(s): s.active=None; s.handlers=[]
    def mainWindow(s): return mw
    def mapCanvas(s): return canvas
    def mapCanvases(s): return [canvas]
    def messageBar(s): return bar
    def layerTreeView(s): return view
    def activeLayer(s): return s.active
    def setActiveLayer(s,l): s.active=l; return True
    def _menu(s, top, name, act):
        for a in top.actions():
            if a.menu() and a.text()==name: a.menu().addAction(act); return
        top.addMenu(name).addAction(act)
    def addPluginToMenu(s,name,act): s._menu(plugm,name,act)
    def addPluginToVectorMenu(s,name,act): s._menu(vecm,name,act)
    def removePluginMenu(s,name,act): pass
    def removePluginVectorMenu(s,name,act): pass
    def addToolBarIcon(s,act): tb.addAction(act)
    def removeToolBarIcon(s,act): tb.removeAction(act)
    def addDockWidget(s,area,d): mw.addDockWidget(area,d)
    def removeDockWidget(s,d): mw.removeDockWidget(d)
    def registerCustomDropHandler(s,h): s.handlers.append(h)
    def unregisterCustomDropHandler(s,h): pass
    def showAttributeTable(s,l,*a): print("  [attr table]", l.name())
    def openLayoutDesigner(s,l): print("  [designer]", l.name())
iface=Iface(); qu.iface=iface
ok=[]
QgsApplication.messageLog().messageReceived.connect(lambda m,t,l: print('LOG',t,m[:300].replace(chr(10),' '),flush=True) if l>=1 else None)
mod=__import__("owen"); ow=mod.classFactory(iface); ow.initGui()
from qgis.PyQt.QtCore import QTimer
import numpy as np, random
from osgeo import gdal, osr
"""Laboratorio de SIG 1 (2.42.0): las herramientas nuevas y las ampliadas, con datos sintéticos (otro lugar y otros
nombres que los de las prácticas). Correr con el entorno de pruebas/qgis_local/q44env.sh."""
res = []


def t(name, tool, args, check=None):
    try:
        r = R.execute(tool, args)
        good = True if check is None else bool(check(r))
        res.append((name, good))
        print("OK " if good else "XX ", name, "|", str(r.get("message", r))[:260], flush=True)
        return r
    except Exception as e:  # noqa: BLE001
        res.append((name, False))
        print("XX ", name, "EXC", repr(e)[:400], flush=True)
        traceback.print_exc()


def go():
    global R
    try:
        P = QgsProject.instance(); P.setCrs(QgsCoordinateReferenceSystem("EPSG:6372"))
        R = ow.get_tools().registry
        random.seed(3)
        # municipios (6372) con población y región
        mun = QgsVectorLayer("Polygon?crs=EPSG:6372&field=CVE:string&field=NOMBRE:string&field=POB_TOT:integer&"
                             "field=POB_MAS:integer&field=POB_FEM:integer&field=HOGARES:integer&field=REGION:string",
                             "municipios_son", "memory")
        fs = []
        for i in range(12):
            x = 1200000 + 20000 * (i % 4); y = 1800000 + 20000 * (i // 4)
            g = QgsFeature(mun.fields())
            g.setGeometry(QgsGeometry.fromWkt("POLYGON((%d %d,%d %d,%d %d,%d %d,%d %d))" % (
                x, y, x + 20000, y, x + 20000, y + 20000, x, y + 20000, x, y)))
            m = random.randint(1000, 50000); f_ = random.randint(1000, 50000)
            g.setAttributes(["%03d" % (i + 1), "Mun %d" % (i + 1), m + f_, m, f_, (m + f_) // 4,
                             ["Norte", "Sur", "Sierra"][i % 3]])
            fs.append(g)
        mun.dataProvider().addFeatures(fs); P.addMapLayer(mun)
        edo = QgsVectorLayer("Polygon?crs=EPSG:6372&field=CVE_ENT:string&field=NOMGEO:string", "estados", "memory")
        g = QgsFeature(edo.fields()); g.setGeometry(QgsGeometry.fromWkt(
            "POLYGON((1200000 1800000,1280000 1800000,1280000 1860000,1200000 1860000,1200000 1800000))"))
        g.setAttributes(["26", "Sonora"]); edo.dataProvider().addFeatures([g]); P.addMapLayer(edo)
        loc = QgsVectorLayer("Point?crs=EPSG:6372&field=NOM_LOC:string&field=CVE_ENT:string&field=POBTOT:integer&"
                             "field=COORD:string", "localidades", "memory")
        fs = []
        for i in range(120):
            x = 1200000 + 80000 * random.random(); y = 1800000 + 60000 * random.random()
            g = QgsFeature(loc.fields()); g.setGeometry(QgsGeometry.fromWkt("POINT(%f %f)" % (x, y)))
            g.setAttributes(["San Loc %d" % i if i % 5 == 0 else "Loc %d" % i, "26", random.randint(50, 20000),
                             "29°%02d'%02d\"N 110°%02d'%02d\"W" % (i % 60, (i * 7) % 60, (i * 3) % 60, (i * 11) % 60)])
            fs.append(g)
        loc.dataProvider().addFeatures(fs); P.addMapLayer(loc)
        rios = QgsVectorLayer("LineString?crs=EPSG:6372&field=NOMBRE:string", "rios", "memory")
        car = QgsVectorLayer("LineString?crs=EPSG:6372&field=TIPO:string&field=CARRILES:integer", "carreteras", "memory")
        g = QgsFeature(rios.fields()); g.setGeometry(QgsGeometry.fromWkt("LINESTRING(1200000 1830000,1280000 1830500)"))
        g.setAttributes(["Río Yaqui"]); rios.dataProvider().addFeatures([g])
        fs = []
        for i, x in enumerate((1210000, 1240000, 1270000)):
            g = QgsFeature(car.fields()); g.setGeometry(QgsGeometry.fromWkt("LINESTRING(%d 1800000,%d 1860000)" % (x, x + 500)))
            g.setAttributes(["Federal", 4 if i == 1 else 2]); fs.append(g)
        car.dataProvider().addFeatures(fs); P.addMapLayer(rios); P.addMapLayer(car)
        # tabla sin geometría con texto DMS
        tab = QgsVectorLayer("None?field=CIUDAD:string&field=DESCRIPCION:string", "ciudades_texto", "memory")
        fs = []
        for n, d in (("Hermosillo", "29°04'20\"N 110°57'32\"W"), ("Cd. Obregón", "27°29'00\"N 109°56'00\"W"),
                     ("Seúl", "37°34'00\"N 126°58'41\"E")):
            g = QgsFeature(tab.fields()); g.setAttributes([n, d]); fs.append(g)
        tab.dataProvider().addFeatures(fs); P.addMapLayer(tab)
        # ráster (6372)
        nx = ny = 200; px = 400.0
        a = np.fromfunction(lambda r, c: 100 * np.exp(-((r - 80) ** 2 + (c - 120) ** 2) / 2000.0), (ny, nx))
        path = "/tmp/lab_dens.tif"; ds = gdal.GetDriverByName("GTiff").Create(path, nx, ny, 1, gdal.GDT_Float32)
        ds.SetGeoTransform((1200000, px, 0, 1860000, 0, -px)); s = osr.SpatialReference(); s.ImportFromEPSG(6372)
        ds.SetProjection(s.ExportToWkt()); ds.GetRasterBand(1).WriteArray(a.astype("float32")); ds = None
        ras = QgsRasterLayer(path, "superficie"); P.addMapLayer(ras)
        canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:6372")); canvas.setExtent(edo.extent()); canvas.refresh()

        # 01 escalas
        t("marcador crear", "spatial_bookmark", {"action": "crear", "name": "Sonora", "layer": "estados", "scale": 2000000},
          lambda r: P.bookmarkManager().bookmarks())
        canvas.zoomScale(50000)
        t("marcador ir", "spatial_bookmark", {"action": "ir", "name": "sonora"}, lambda r: abs(canvas.scale() - 2000000) < 200000)
        t("marcador listar", "spatial_bookmark", {"action": "listar"}, lambda r: "Sonora" in r["message"])
        t("visibilidad capa", "set_scale_visibility", {"layer": "localidades", "min_scale": 50000, "max_scale": "1:500 000"},
          lambda r: loc.hasScaleBasedVisibility() and loc.minimumScale() == 500000 and loc.maximumScale() == 50000)
        t("escalas proyecto", "set_project_scales", {"scales": ["1:50 000", 250000]},
          lambda r: 50000.0 in P.viewSettings().mapScales())
        t("zoom nativo", "zoom_native_resolution", {"layer": "superficie"}, lambda r: "1:" in r["message"])
        # 02 tablas
        t("relación", "add_table_relation", {"parent": "estados", "child": "localidades", "parent_field": "CVE_ENT"},
          lambda r: P.relationManager().relations())
        t("formato condicional", "set_conditional_format", {"layer": "localidades", "expression": "\"POBTOT\" > 10000",
                                                            "background": "amarillo"}, lambda r: loc.conditionalStyles().rowStyles())
        t("alias", "set_field_aliases", {"layer": "localidades", "aliases": {"NOM_LOC": "Localidad"}, "hide": ["COORD"]},
          lambda r: loc.attributeDisplayName(0) == "Localidad")
        # 03 calculadora de campos real
        t("calc concatenar", "field_calculator", {"layer": "municipios_son", "field": "Descrip",
                                                  "expression": "\"NOMBRE\" || ' ' || \"REGION\"", "type": "texto",
                                                  "length": 50}, lambda r: next(mun.getFeatures())["Descrip"] == "Mun 1 Norte")
        t("calc área km2", "field_calculator", {"layer": "municipios_son", "field": "Area", "expression": "$area / 1000000",
                                                "type": "decimal", "precision": 2},
          lambda r: abs(next(mun.getFeatures())["Area"] - 400) < 1)
        t("calc densidad", "field_calculator", {"layer": "municipios_son", "field": "Dens_pobl",
                                                "expression": "\"POB_TOT\" / \"Area\""}, None)
        t("calc if", "field_calculator", {"layer": "municipios_son", "field": "Pobl_hog",
                                          "expression": "if(\"POB_TOT\"/\"HOGARES\" < 3.5, 'Alrededor de 3', 'Alrededor de 4')"},
          lambda r: next(mun.getFeatures())["Pobl_hog"] in ("Alrededor de 3", "Alrededor de 4"))
        t("calc where", "field_calculator", {"layer": "municipios_son", "field": "Descrip", "expression": "'Cuerpo de agua'",
                                             "where": "\"REGION\" = 'Sierra'"},
          lambda r: "4 entidad" in r["message"])
        # 04 mapas
        t("diagramas pastel", "set_diagrams", {"layer": "municipios_son", "fields": ["POB_MAS", "POB_FEM"],
                                               "size_field": "POB_TOT", "max_size": 20, "labels": ["Hombres", "Mujeres"]},
          lambda r: mun.diagramRenderer() is not None)
        t("diagramas fijos", "set_diagrams", {"layer": "municipios_son", "fields": "POB_MAS, POB_FEM", "kind": "barras",
                                              "size": 6}, lambda r: mun.diagramRenderer() is not None)
        # 05 capa vacía
        t("capa vacía", "create_empty_layer", {"name": "cabeceras", "geometry": "puntos", "crs": "EPSG:6372",
                                               "fields": [{"name": "nombre", "type": "texto", "length": 40}],
                                               "folder": "/tmp"}, lambda r: P.mapLayersByName("cabeceras"))
        # 07 geoprocesos ampliados
        t("cruces ríos×carreteras", "intersect_layers", {"layer": "rios", "overlay": "carreteras"},
          lambda r: any(l.featureCount() == 3 for l in P.mapLayers().values() if l.name().startswith("Cruces")))
        from owen.tools import background
        def aggregated(_result):
            expected = {}
            for feature in mun.getFeatures():
                group = feature["REGION"]
                expected[group] = expected.get(group, 0) + feature["POB_TOT"]
            output = next(l for l in P.mapLayers().values() if "agregada" in l.name())
            actual = {f["REGION"]: f["POB_TOT"] for f in output.getFeatures()}
            return (background.last_mode == "blocking" and output.featureCount() == 3
                    and "area_km2" in output.fields().names() and actual == expected)
        t("agregar por región", "dissolve_layer", {"layer": "municipios_son", "field": "REGION",
                                                   "sum_fields": ["POB_TOT", "area_km2"]},
          aggregated)
        # 08 selección por distancia
        t("selección a menos de 5 km", "select_by_location", {"layer": "localidades", "other_layer": "carreteras",
                                                              "distance": 5, "unit": "km"},
          lambda r: 0 < loc.selectedFeatureCount() < 120)
        n_in = loc.selectedFeatureCount()
        t("selección fuera de 5 km", "select_by_location", {"layer": "localidades", "other_layer": "carreteras",
                                                            "predicate": "fuera", "distance": 5, "unit": "km"},
          lambda r: loc.selectedFeatureCount() == 120 - n_in)
        car.selectByExpression('"CARRILES" >= 4')
        t("fuera de 50 km de las de 4 carriles (selección)", "select_by_location",
          {"layer": "localidades", "other_layer": "carreteras", "predicate": "fuera", "distance": 20, "unit": "km",
           "only_selected_reference": True}, lambda r: loc.selectedFeatureCount() > 0)
        # 09 ráster
        t("GMS a decimal", "dms_to_decimal", {"layer": "ciudades_texto", "field": "DESCRIPCION"},
          lambda r: abs(next(f for f in P.mapLayersByName("ciudades_texto (coordenadas)")[0].getFeatures())["LON"] + 110.9589) < 0.001)
        t("kernel", "kernel_density", {"layer": "localidades", "radius": 10, "unit": "km", "pixel_size": 1,
                                       "weight_field": "POBTOT", "mask": "estados"},
          lambda r: any(l.name().startswith("Densidad Kernel") for l in P.mapLayers().values()))
        t("estilo discreto", "set_raster_style", {"layer": "superficie", "mode": "discreto", "breaks": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
                                                  "ramp": "Blues"}, lambda r: "10 clases" in r["message"] and "> 90" in r["message"])
        t("estilo intervalo igual", "set_raster_style", {"layer": "superficie", "mode": "discreto", "classes": 5}, None)
        r = t("reclasificar", "reclassify_raster", {"layer": "superficie", "breaks": "<5, 5-20, 20-50, >50"},
              lambda r: "4 clases" in r["message"])
        t("poligonizar", "raster_to_polygons", {"layer": "superficie reclasificado", "dissolve": True},
          lambda r: "polígonos" in r["message"])
        t("reclasificar automático", "reclassify_raster", {"layer": "superficie", "breaks": "5 clases"},
          lambda r: "5 clases" in r["message"])
        # recetas nuevas (se expanden como lo hace el agente)
        from owen.core import recipes as RC
        ok_r = True
        for st in RC.expand("zonas_densidad", layer="localidades", options={"interval": 15}):
            rr = t("receta zonas_densidad · " + st["tool"], st["tool"], st["args"])
            ok_r = ok_r and rr is not None
        isl = QgsVectorLayer("Polygon?crs=EPSG:6372&field=NOMBRE:string", "islas_prueba", "memory")
        fs = []
        for i, (x, y) in enumerate([(1100000, 1700000), (1130000, 1705000)]):
            g = QgsFeature(isl.fields()); g.setGeometry(QgsGeometry.fromWkt(
                "POLYGON((%d %d,%d %d,%d %d,%d %d,%d %d))" % (x, y, x + 8000, y, x + 8000, y + 5000, x, y + 5000, x, y)))
            g.setAttributes(["Isla %d" % i]); fs.append(g)
        isl.dataProvider().addFeatures(fs); P.addMapLayer(isl)
        last = None
        for st in RC.expand("mar_territorial", layer="islas_prueba"):
            last = t("receta mar_territorial · " + st["tool"], st["tool"], st["args"])
        mar = [l for l in P.mapLayers().values() if l.name() != "islas_prueba" and "islas_prueba" in l.name()
               and l.type() == QgsMapLayer.VectorLayer and l.name().endswith("sin islas_prueba")]
        a_mar = sum(f.geometry().area() for f in mar[-1].getFeatures()) if mar else 0
        res.append(("mar territorial = franja sin islas", bool(mar) and 2.0e9 < a_mar < 4.0e9))
        print("OK " if res[-1][1] else "XX ", "área mar territorial km²", round(a_mar / 1e6), flush=True)
        # 11 estadísticas
        esc = QgsVectorLayer("Point?crs=EPSG:6372&field=entidad:string&field=nombre_act:string&field=sector:string",
                             "escuelas", "memory")
        fs = []
        for i in range(60):
            g = QgsFeature(esc.fields()); g.setGeometry(QgsGeometry.fromWkt("POINT(1210000 1810000)"))
            g.setAttributes([["Sonora", "Sinaloa", "Chihuahua"][i % 3], ["Universidad", "Tecnológico"][i % 2],
                             ["Público", "Privado"][(i // 2) % 2]]); fs.append(g)
        esc.dataProvider().addFeatures(fs); P.addMapLayer(esc)
        t("tabla dinámica", "pivot_table", {"layer": "escuelas", "row_field": "nombre_act", "column_field": "entidad"},
          lambda r: "2 filas × 3 columnas" in r["message"])
        t("gráfica apilada", "make_chart", {"layer": "escuelas", "category_field": "entidad", "series_field": "sector",
                                            "stacked": True}, lambda r: os.path.exists(r["image"]))
        t("gráfica 2 campos", "make_chart", {"layer": "municipios_son", "category_field": "NOMBRE",
                                             "value_fields": ["POB_MAS", "POB_FEM"], "stacked": True},
          lambda r: os.path.exists(r["image"]))
        tname = [l.name() for l in P.mapLayers().values() if l.name().startswith("Resumen")][0]
        t("tabla en layout", "add_layout_table", {"layer": tname, "title": "Escuelas por tipo y entidad",
                                                  "source": "DENUE, INEGI"},
          lambda r: P.layoutManager().printLayouts())
        # deshacer lo último no truena
        t("deshacer", "undo_last_change", {}, None)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    finally:
        good = sum(1 for _n, g in res if g)
        print("RESULTADO %d/%d" % (good, len(res)), flush=True)
        app.exit()


QTimer.singleShot(200, go)
app.exec()
# Al salir, Python destruía capas y layouts después que QGIS y a veces se cerraba con «bad_alloc» o segfault
# (las 40 pruebas ya habían pasado). Se limpia el proyecto y se sale sin el desmontaje de Python.
QgsProject.instance().clear()
sys.stdout.flush()
os._exit(0)
