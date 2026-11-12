"""Pruebas de integración con QGIS real (sin interfaz). Se omiten si no hay PyQGIS.

Ejecutar (Linux con QGIS instalado):
    QT_QPA_PLATFORM=offscreen python3 -m unittest tests/integration/test_qgis_tools.py -v
"""

import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsField, QgsGeometry, QgsPrintLayout, QgsProject,
                           QgsVectorLayer)
    from qgis.gui import QgsMapCanvas
    from qgis.PyQt.QtCore import Qt, QVariant
    HAVE_QGIS = True
except ImportError:  # pragma: no cover
    HAVE_QGIS = False

APP = None


def setUpModule():
    global APP
    if not HAVE_QGIS or APP is not None:
        return
    APP = QgsApplication([], False)
    APP.initQgis()
    sys.path.append("/usr/share/qgis/python/plugins")
    from processing.core.Processing import Processing
    Processing.initialize()


class FakeIface:
    def __init__(self):
        self.canvas = QgsMapCanvas()
        self.opened = []

    def mapCanvas(self):
        return self.canvas

    active = None

    def activeLayer(self):
        return self.active

    def layerTreeView(self):
        raise AttributeError("sin interfaz")

    def openLayoutDesigner(self, layout):
        self.opened.append(layout.name())

    def mainWindow(self):
        return None


def make_states():
    lyr = QgsVectorLayer("MultiPolygon?crs=EPSG:6372", "Estados de Mexico", "memory")
    pr = lyr.dataProvider()
    pr.addAttributes([QgsField("NOMGEO", QVariant.String), QgsField("POB", QVariant.Int),
                      QgsField("REGION", QVariant.String)])
    lyr.updateFields()
    data = [("Ciudad de México", 9200000, "Centro"), ("Tamaulipas", 3500000, "Norte"),
            ("Jalisco", 8300000, "Occidente"), ("México", 16900000, "Centro")]
    feats = []
    for i, (name, pob, reg) in enumerate(data):
        f = QgsFeature(lyr.fields())
        x = 2000000 + i * 100000
        f.setGeometry(QgsGeometry.fromWkt("MULTIPOLYGON(((%d 1000000, %d 1000000, %d 1090000, %d 1090000, %d 1000000)))"
                                          % (x, x + 90000, x + 90000, x, x)))
        f.setAttributes([name, pob, reg])
        feats.append(f)
    pr.addFeatures(feats)
    lyr.updateExtents()
    return lyr


@unittest.skipUnless(HAVE_QGIS, "PyQGIS no disponible")
class QgisToolsTest(unittest.TestCase):
    def setUp(self):
        from copiloto.tools.qgis_tools import QgisTools
        QgsProject.instance().clear()
        self.layer = make_states()
        QgsProject.instance().addMapLayer(self.layer)
        self.iface = FakeIface()
        self.iface.canvas.setDestinationCrs(self.layer.crs())
        self.iface.canvas.setExtent(self.layer.extent())
        self.tools = QgisTools(self.iface)
        self.reg = self.tools.registry

    def run_tool(self, _tool, **args):
        return self.reg.execute(_tool, args)

    def layout(self, name="Mapa"):
        lay = QgsPrintLayout(QgsProject.instance())
        lay.initializeDefaults()
        lay.setName(name)
        QgsProject.instance().layoutManager().addLayout(lay)
        return lay

    # ------------------------------------------------------------- lectura
    def test_read_tools(self):
        self.assertEqual(self.run_tool("list_layers")["layers"][0]["features"], 4)
        info = self.run_tool("inspect_layer", layer="estados")
        self.assertEqual(info["features"], 4)
        found = self.run_tool("find_features", text="ciudad de mexico")["matches"]
        self.assertEqual(found[0]["value"], "Ciudad de México")
        found = self.run_tool("find_features", text="Tamaulipas", layer="estados")["matches"]
        self.assertEqual(found[0]["field"], "NOMGEO")
        vals = self.run_tool("sample_distinct_values", layer="estados", field="region")
        self.assertEqual(vals["total_distinct"], 3)
        stats = self.run_tool("field_statistics", layer="estados", field="POB")
        self.assertEqual(stats["max"], 16900000)
        self.assertIn("Layouts", self.tools.project_context())
        self.assertIn("rename_layout", self.run_tool("describe_tools", names=["rename_layout"])["rename_layout"])

    # ------------------------------------------------------------- estilo
    def test_color_only_entity_and_undo(self):
        before = type(self.layer.renderer()).__name__
        r = self.run_tool("color_features", layer="estados", field="NOMGEO", values=["Ciudad de México"],
                          color="azul")
        self.assertEqual(r["features"], 1)
        self.assertEqual(type(self.layer.renderer()).__name__, "QgsRuleBasedRenderer")
        self.run_tool("undo_last_change")
        self.assertEqual(type(self.layer.renderer()).__name__, before)

    def test_styles(self):
        self.run_tool("set_layer_style", layer="estados", fill_color="verde", stroke_color="negro",
                      stroke_width=0.5, opacity=0.8)
        self.assertAlmostEqual(self.layer.opacity(), 0.8)
        r = self.run_tool("set_categorized_style", layer="estados", field="region")
        self.assertIn("3 categorías", r["message"])
        r = self.run_tool("set_graduated_style", layer="estados", field="pob", classes=3, method="jenks")
        self.assertEqual(type(self.layer.renderer()).__name__, "QgsGraduatedSymbolRenderer")
        self.run_tool("set_labels", layer="estados", field="nomgeo")
        self.assertTrue(self.layer.labelsEnabled())
        self.run_tool("set_labels", layer="estados", enabled=False)
        self.assertFalse(self.layer.labelsEnabled())
        self.run_tool("set_layer_opacity", layer="estados", opacity=50)
        self.assertAlmostEqual(self.layer.opacity(), 0.5)
        self.assertTrue(self.run_tool("list_color_ramps")["ramps"])

    # ------------------------------------------------------------- capas
    def test_layers(self):
        self.run_tool("rename_layer", layer="estados de mexico", new_name="Estados")
        self.assertEqual(self.layer.name(), "Estados")
        self.run_tool("undo_last_change")
        self.assertEqual(self.layer.name(), "Estados de Mexico")
        r = self.run_tool("extract_to_new_layer", layer="estados", field="NOMGEO", values=["Tamaulipas"],
                          output_name="Tamaulipas")
        new = QgsProject.instance().mapLayer(r["layer_id"])
        self.assertEqual(new.featureCount(), 1)
        self.run_tool("set_layer_filter", layer="estados", field="REGION", values=["Centro"])
        self.assertEqual(self.layer.featureCount(), 2)
        self.run_tool("clear_layer_filter", layer="estados")
        self.assertEqual(self.layer.featureCount(), 4)
        self.run_tool("set_project_crs", crs="4326")
        self.assertEqual(QgsProject.instance().crs().authid(), "EPSG:4326")
        self.run_tool("zoom_to_layer", layer="estados")
        self.run_tool("select_features", layer="estados", expression="\"POB\" > 5000000")
        self.assertEqual(self.layer.selectedFeatureCount(), 3)

    # ------------------------------------------------------------- processing
    def test_processing(self):
        found = self.run_tool("search_algorithms", query="buffer")["algorithms"]
        self.assertIn("native:buffer", [a["id"] for a in found])
        desc = self.run_tool("describe_algorithm", algorithm="native:buffer")
        self.assertIn("DISTANCE", [p["name"] for p in desc["parameters"]])
        r = self.run_tool("run_processing", algorithm="native:buffer",
                          parameters={"INPUT": "estados", "DISTANCE": 1000}, output_name="Buffer 1 km")
        self.assertEqual(r["layers"], ["Buffer 1 km"])
        r = self.run_tool("run_processing", algorithm="native:centroids", parameters={"input": "Estados de Mexico"})
        self.assertTrue(r["layers"])
        with self.assertRaises(Exception):
            self.run_tool("run_processing", algorithm="native:truncatetable", parameters={"INPUT": "estados"})
        self.assertEqual(self.layer.featureCount(), 4)

    def test_processing_runs_in_background_and_can_stop(self):
        from copiloto.tools import background
        from copiloto.tools.registry import ToolError
        background.reset_cancel()
        seen = []
        background.set_progress_listener(lambda pct, name: seen.append(pct))
        try:
            r = self.run_tool("run_processing", algorithm="native:buffer",
                              parameters={"INPUT": "estados", "DISTANCE": 500}, output_name="Buffer bg")
            self.assertEqual(background.last_mode, "task")  # corrió como tarea de QGIS, sin congelar
            self.assertEqual(r["layers"], ["Buffer bg"])
            out = QgsProject.instance().mapLayersByName("Buffer bg")[0]
            self.assertEqual(out.featureCount(), 4)
            from qgis.PyQt.QtCore import QCoreApplication
            self.assertIs(out.thread(), QCoreApplication.instance().thread())  # capa usable en el hilo principal
            self.assertTrue(seen)
            # «Detener» antes de empezar: no corre y no crea capas
            n = len(QgsProject.instance().mapLayers())
            background.cancel_current()
            with self.assertRaises(ToolError) as cm:
                self.run_tool("run_processing", algorithm="native:centroids", parameters={"INPUT": "estados"})
            self.assertIn("Detenido", str(cm.exception))
            self.assertEqual(len(QgsProject.instance().mapLayers()), n)
            # «Detener» a mitad del algoritmo (desde el aviso de progreso)
            background.reset_cancel()
            pts = QgsVectorLayer("Point?crs=EPSG:6372", "muchos puntos", "memory")
            feats = []
            for i in range(20000):
                f = QgsFeature(pts.fields())
                f.setGeometry(QgsGeometry.fromWkt("POINT(%d %d)" % (2000000 + i * 10, 1000000)))
                feats.append(f)
            pts.dataProvider().addFeatures(feats)
            QgsProject.instance().addMapLayer(pts)
            n = len(QgsProject.instance().mapLayers())
            background.set_progress_listener(lambda pct, name: background.cancel_current() if 0 < pct < 100 else None)
            with self.assertRaises(ToolError) as cm:
                self.run_tool("run_processing", algorithm="native:buffer",
                              parameters={"INPUT": "muchos puntos", "DISTANCE": 50, "SEGMENTS": 30})
            self.assertIn("Detenido", str(cm.exception))
            self.assertEqual(len(QgsProject.instance().mapLayers()), n)
        finally:
            background.set_progress_listener(None)
            background.reset_cancel()

    # ------------------------------------------------------------- layout
    def test_layout_full(self):
        self.run_tool("create_layout", name="Mapa", size="carta", orientation="horizontal")
        lay = QgsProject.instance().layoutManager().layoutByName("Mapa")
        self.assertIsNotNone(lay)
        self.run_tool("rename_layout", new_name="Mapa de Tamaulipas")
        self.assertEqual(lay.name(), "Mapa de Tamaulipas")
        r = self.run_tool("set_layout_page_size", size="carta", orientation="vertical")
        self.assertAlmostEqual(r["width_mm"], 215.9)
        r = self.run_tool("add_layout_guides", offsets_mm=[2, 6])
        self.assertEqual(r["guides_added"], 8)
        self.run_tool("add_layout_label", text="Estados de México", item_id="Título")
        self.run_tool("set_layout_label_text", text="México 2024")
        self.run_tool("add_layout_legend", position="abajo-izquierda")
        self.run_tool("add_layout_scalebar")
        self.run_tool("add_layout_north_arrow")
        self.run_tool("add_map_grid", interval=50000)
        self.run_tool("set_layout_map", scale=5000000)
        self.run_tool("set_layout_map", extent_layer="estados")
        self.run_tool("move_layout_item", item="leyenda", position="abajo-derecha")
        items = self.run_tool("list_layout_items")["items"]
        kinds = sorted(i["kind"] for i in items)
        self.assertEqual(kinds, ["label", "legend", "map", "north", "scalebar"])
        self.run_tool("remove_layout_item", item="norte")
        self.run_tool("duplicate_layout", new_name="Copia")
        self.assertEqual(len(QgsProject.instance().layoutManager().printLayouts()), 2)
        self.run_tool("delete_layout", layout="Copia")
        self.run_tool("undo_last_change")
        self.assertEqual(len(QgsProject.instance().layoutManager().printLayouts()), 2)
        with tempfile.TemporaryDirectory() as tmp:
            for fmt in ("pdf", "png"):
                path = os.path.join(tmp, "out.%s" % fmt)
                self.run_tool("export_layout", layout="Mapa de Tamaulipas", format=fmt, path=path, dpi=50)
                self.assertGreater(os.path.getsize(path), 1000)
            with self.assertRaises(Exception):
                self.run_tool("export_layout", layout="Mapa de Tamaulipas", format="pdf",
                              path=os.path.join(tmp, "out.pdf"))
        self.assertEqual(self.tools.registry.execute("list_layouts", {})["layouts"][0]["guides"], 8)

    def test_layout_designer_tools(self):
        """Herramientas que usa Owen dentro del diseñador: tamaño relativo, hoja completa y mapa a una entidad."""
        from copiloto.tools import layout_tools
        self.run_tool("create_layout", name="Diseño", size="carta", orientation="horizontal")
        lay = QgsProject.instance().layoutManager().layoutByName("Diseño")
        self.run_tool("add_layout_legend", position="centro")
        legend = layout_tools.resolve_item(lay, "leyenda")
        w0, h0 = legend.sizeWithUnits().width(), legend.sizeWithUnits().height()
        cx0 = legend.positionWithUnits().x() + w0 / 2
        self.run_tool("move_layout_item", item="leyenda", scale_percent=150)
        self.assertAlmostEqual(legend.sizeWithUnits().width(), w0 * 1.5, places=1)
        self.assertAlmostEqual(legend.positionWithUnits().x() + legend.sizeWithUnits().width() / 2, cx0, places=1)
        mp = layout_tools.resolve_item(lay, "mapa")
        self.run_tool("move_layout_item", item="mapa", fill_page=True)
        self.assertAlmostEqual(mp.sizeWithUnits().width(), 279.4 - 20, places=1)
        self.assertAlmostEqual(mp.positionWithUnits().x(), 10, places=1)
        self.run_tool("move_layout_item", item="leyenda", position="abajo-derecha")
        self.assertGreater(legend.positionWithUnits().x(), 150)
        # Acercar el mapa del layout a una entidad (Jalisco), no a toda la capa
        self.run_tool("set_layout_map", extent_layer="estados", field="NOMGEO", values=["Jalisco"])
        ext = mp.extent()
        self.assertLess(ext.width(), self.layer.extent().width())
        self.assertTrue(ext.contains(QgsGeometry.fromWkt("POINT(2245000 1045000)").asPoint()))
        with self.assertRaises(Exception):
            self.run_tool("set_layout_map", extent_layer="estados", field="NOMGEO", values=["Narnia"])
        # Contexto del diseñador: lista los elementos
        ctx = layout_tools.designer_context_for(lay)
        self.assertIn("EL USUARIO ESTÁ EN EL DISEÑADOR DEL LAYOUT 'Diseño'", ctx)
        self.assertIn("leyenda", ctx)
        self.assertIn("mapa", ctx)

    def test_layout_shapes(self):
        from qgis.core import QgsLayoutItemPolyline, QgsLayoutItemShape
        from copiloto.tools import layout_tools
        self.run_tool("create_layout", name="Formas", size="carta", orientation="horizontal")
        lay = QgsProject.instance().layoutManager().layoutByName("Formas")
        n0 = len(layout_tools._items(lay))
        self.run_tool("add_layout_shape", shape="rectángulo", fill_color="amarillo", opacity=0.5,
                      position="arriba-derecha", width_mm=50, height_mm=20)
        self.run_tool("add_layout_shape", shape="círculo", width_mm=30, stroke_color="rojo")
        self.run_tool("add_layout_shape", shape="triangulo")
        self.run_tool("add_layout_shape", shape="flecha", width_mm=40, position="abajo-izquierda")
        self.run_tool("add_layout_shape", shape="linea", width_mm=60)
        shapes = [i for i in lay.items() if isinstance(i, QgsLayoutItemShape)]
        lines = [i for i in lay.items() if isinstance(i, QgsLayoutItemPolyline)]
        self.assertEqual(len(shapes), 3)
        self.assertEqual(len(lines), 2)
        circle = next(i for i in shapes if i.id() == "elipse")
        self.assertAlmostEqual(circle.sizeWithUnits().width(), circle.sizeWithUnits().height())
        rect = next(i for i in shapes if i.id() == "rectángulo")
        self.assertGreater(rect.positionWithUnits().x(), 150)
        self.assertAlmostEqual(rect.symbol().color().alpha(), 127, delta=1)
        # Recuadro alrededor de la leyenda, debajo de ella
        self.run_tool("add_layout_legend")
        legend = layout_tools.resolve_item(lay, "leyenda")
        # La leyenda nueva ya tiene su tamaño real y queda dentro de la hoja (antes medía 0 x 0 y se salía)
        self.assertGreater(legend.sizeWithUnits().width(), 5)
        self.assertLessEqual(legend.positionWithUnits().y() + legend.sizeWithUnits().height(), 215.9)
        self.run_tool("add_layout_shape", around_item="leyenda", margin_mm=3)
        frame = next(i for i in lay.items() if isinstance(i, QgsLayoutItemShape) and i.id().startswith("Recuadro"))
        self.assertAlmostEqual(frame.positionWithUnits().x(), legend.positionWithUnits().x() - 3, places=1)
        self.assertAlmostEqual(frame.sizeWithUnits().width(), legend.sizeWithUnits().width() + 6, places=1)
        self.assertLess(frame.zValue(), legend.zValue())
        self.assertEqual(len(layout_tools._items(lay)), n0 + 7)
        with self.assertRaises(Exception):
            self.run_tool("add_layout_shape", shape="estrella")
        self.run_tool("undo_last_change")  # se puede deshacer
        self.assertEqual(len(layout_tools._items(lay)), n0 + 6)

    def test_layer_by_name(self):
        """Capas con nombres de archivo/INEGI se reconocen por cómo las dice el usuario."""
        for name in ("Rios_INEGI_2020", "LOC_RUR_2020", "ne_10m_admin_0_countries", "Escuelas primarias"):
            lyr = QgsVectorLayer("Point?crs=EPSG:6372", name, "memory")
            QgsProject.instance().addMapLayer(lyr)
        for said, expected in (("los ríos", "Rios_INEGI_2020"), ("la capa de localidades rurales", "LOC_RUR_2020"),
                               ("países", "ne_10m_admin_0_countries"), ("escuelas", "Escuelas primarias"),
                               ("estados", "Estados de Mexico"), ("Escuelas primarias.shp", "Escuelas primarias")):
            self.assertEqual(self.tools.resolve_layer(said).name(), expected, said)
        with self.assertRaises(Exception):
            self.tools.resolve_layer("hospitales")
        r = self.run_tool("set_layer_visibility", layer="rios", visible=False)
        self.assertIn("Rios_INEGI_2020", str(r))

    def test_add_map_to_existing_layout(self):
        lay = self.layout("Hoja")
        self.run_tool("add_layout_map", extent_layer="estados")
        self.run_tool("open_layout")
        self.assertEqual(self.iface.opened, ["Hoja"])
        self.assertEqual(len([i for i in self.run_tool("list_layout_items")["items"] if i["kind"] == "map"]), 1)

    def test_training_specs_up_to_date(self):
        import json
        spec_path = os.path.join(ROOT, "training", "tool_specs.json")
        with open(spec_path, encoding="utf-8") as fh:
            saved = {t["name"]: t for t in json.load(fh)}
        for name in self.reg.names():
            tool = self.reg.get(name)
            self.assertIn(name, saved, "Ejecuta training/export_tool_specs.py")
            self.assertEqual(saved[name]["description"], tool.description,
                             "%s cambió: ejecuta training/export_tool_specs.py" % name)
            self.assertEqual([p["name"] for p in saved[name]["params"]], [p.name for p in tool.params])

    def test_v11_views_active_layer_style_grid_basemap(self):
        from qgis.PyQt.QtWidgets import QDockWidget, QMainWindow
        from qgis.gui import QgsMapCanvas
        # Un segundo lienzo dentro de un panel, como hacen las vistas 2D o MultiMap.
        win = QMainWindow()
        dock = QDockWidget("Mapa 2", win)
        extra = QgsMapCanvas()
        dock.setWidget(extra)
        win.addDockWidget(Qt.RightDockWidgetArea, dock)
        win.show()
        self.iface.canvas.show()
        views = self.run_tool("list_map_views")["views"]
        names = [v["name"] for v in views]
        self.assertIn("Mapa principal", names)
        self.assertIn("Mapa 2", names)
        self.run_tool("rename_map_view", view="Mapa 2", new_name="Norte")
        self.assertEqual(dock.windowTitle(), "Norte")
        with self.assertRaises(Exception):
            self.run_tool("rename_map_view", view="principal", new_name="X")
        self.assertIn("Lienzos", self.tools.project_context())
        # «capa activa»
        self.iface.active = self.layer
        r = self.run_tool("run_processing", name="native:centroids", inputs={"INPUT": "capa activa"})
        self.assertTrue(r["layers"])
        self.assertIn("Capa activa: Estados de Mexico [id=", self.tools.project_context())
        # estilo automático: por región (3 grupos) y etiquetas con el nombre
        r = self.run_tool("auto_style", layer="mi capa")
        self.assertEqual(type(self.layer.renderer()).__name__, "QgsCategorizedSymbolRenderer")
        self.assertTrue(self.layer.labelsEnabled())
        self.assertIn("REGION", r["message"])
        # cuadrícula con intervalo automático
        self.run_tool("create_layout", name="Mapa", size="carta")
        r = self.run_tool("add_map_grid")
        self.assertGreater(r["interval"], 0)
        # mapas base: sinónimos y QuickMapServices
        n0 = len(QgsProject.instance().mapLayers())
        self.run_tool("add_basemap", name="mapa mundial")
        self.assertEqual(len(QgsProject.instance().mapLayers()), n0 + 1)
        from qgis.core import QgsApplication
        qms = os.path.join(QgsApplication.qgisSettingsDirPath(), "python", "plugins", "quick_map_services",
                           "data_sources", "prueba_qms")
        os.makedirs(qms, exist_ok=True)
        with open(os.path.join(qms, "metadata.ini"), "w") as fh:
            fh.write("[general]\nid = prueba_qms\ntype = TMS\n[ui]\nalias = Mapa Prueba QMS\n"
                     "[tms]\nurl = https://example.com/{z}/{x}/{y}.png\n")
        self.assertIn("qms: Mapa Prueba QMS", self.run_tool("list_basemaps")["basemaps"])
        self.run_tool("add_basemap", name="mapa prueba qms")
        self.assertTrue(any(l.name() == "Mapa Prueba Qms" for l in QgsProject.instance().mapLayers().values()))
        import shutil
        shutil.rmtree(os.path.dirname(qms))
        win.close()

    def test_knowledge_algorithms_exist(self):
        from qgis.core import QgsApplication
        from copiloto.core.gis_knowledge import ALGORITHMS
        reg = QgsApplication.processingRegistry()
        missing = []
        for alg_id, label, kind, _rx, num, roles in ALGORITHMS:
            candidates = (alg_id, alg_id.replace("qgis:", "native:"), alg_id.replace("native:", "qgis:"))
            alg = next((reg.algorithmById(c) for c in candidates if reg.algorithmById(c) is not None), None)
            if alg is None:
                missing.append(alg_id)
                continue
            names = {p.name() for p in alg.parameterDefinitions()}
            needed = set(roles.values()) if roles else ({"LAYERS"} if kind == "merge" else {"INPUT"})
            if num:
                needed.add(num[0])
            self.assertTrue(needed <= names, "%s: faltan %s (tiene %s)" % (alg_id, needed - names, names))
        self.assertEqual(missing, [])

    def test_select_by_location_and_export(self):
        from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer
        pts = QgsVectorLayer("Point?crs=EPSG:6372&field=NOMBRE:string", "escuelas", "memory")
        feats = []
        for name, x in (("dentro", 2010000), ("fuera", 1500000)):
            f = QgsFeature(pts.fields())
            f.setGeometry(QgsGeometry.fromWkt("POINT(%d 1050000)" % x))
            f.setAttributes([name])
            feats.append(f)
        pts.dataProvider().addFeatures(feats)
        QgsProject.instance().addMapLayer(pts)
        r = self.run_tool("select_by_location", layer="escuelas", other_layer="estados", predicate="dentro")
        self.assertEqual(r["selected"], 1)
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "esc.gpkg")
            r = self.run_tool("export_layer", layer="escuelas", format="geopackage", path=out, only_selected=True)
            self.assertTrue(os.path.exists(out))
            saved = [l for l in QgsProject.instance().mapLayers().values() if l.name() == "escuelas (gpkg)"]
            self.assertEqual(saved[0].featureCount(), 1)
            with self.assertRaises(Exception):
                self.run_tool("export_layer", layer="escuelas", format="gpkg", path=out)
            self.run_tool("export_layer", layer="escuelas", format="shp", path=os.path.join(tmp, "esc"))
            self.assertTrue(os.path.exists(os.path.join(tmp, "esc.shp")))

    def test_rules_with_context_run_on_real_qgis(self):
        """Petición -> reglas (con el contexto real) -> herramienta real: papeles de capa correctos."""
        from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer
        from copiloto.core.agent import AUTO, CONFIRM, Agent
        from copiloto.core.router import tools_text
        from copiloto.providers.rules import RulesProvider
        pts = QgsVectorLayer("Point?crs=EPSG:6372&field=NOMBRE:string", "escuelas", "memory")
        f = QgsFeature(pts.fields())
        f.setGeometry(QgsGeometry.fromWkt("POINT(2010000 1050000)"))
        f.setAttributes(["E1"])
        pts.dataProvider().addFeatures([f])
        QgsProject.instance().addMapLayer(pts)
        agent = Agent(self.reg.names(), self.reg.risk_of, lambda req: tools_text(self.reg, req))
        agent.start_turn("cuenta cuántas escuelas hay en cada estado")
        out = RulesProvider().chat(agent.build_request(self.tools.project_context()))
        decision = agent.on_model_output(out)
        self.assertIn(decision.kind, (AUTO, CONFIRM))
        step = decision.steps[0]
        self.assertEqual(step.args["parameters"]["POINTS"], pts.id())
        self.assertEqual(step.args["parameters"]["POLYGONS"], self.layer.id())
        r = self.reg.execute(step.tool, step.args)
        counted = QgsProject.instance().mapLayersByName(r["layers"][0])[0]
        values = sorted(f["NUM_PUNTOS"] for f in counted.getFeatures())
        self.assertEqual(values, [0, 0, 0, 1])

    def test_code_tool_disabled_by_default(self):
        from copiloto.tools.registry import ToolError
        with self.assertRaises(ToolError):
            self.run_tool("run_pyqgis", code="print(1)", explanation="x")


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAVE_QGIS, "PyQGIS no disponible")
class WatershedWorkflowTest(unittest.TestCase):
    """Lista de tareas del usuario -> planificador -> 10 herramientas reales, de punta a punta."""

    REQUEST = """Inspecciona todos los archivos.
Comprueba sus sistemas de coordenadas.
Organiza las capas en grupos.
Calcula pendientes del terreno.
Genera un sombreado del relieve.
Calcula la densidad de drenaje.
Calcula estadísticas de uso de suelo y vegetación dentro de la cuenca.
Identifica las localidades próximas a la red hidrográfica.
Genera mapas temáticos de los resultados.
Guarda todos los productos en una estructura organizada de carpetas."""

    def setUp(self):
        from osgeo import gdal, osr
        from qgis.core import QgsFeature, QgsGeometry, QgsRasterLayer, QgsVectorLayer
        from copiloto.tools.qgis_tools import QgisTools
        QgsProject.instance().clear()
        self.tmp = tempfile.TemporaryDirectory()
        QgsProject.instance().setFileName(os.path.join(self.tmp.name, "cuenca.qgz"))
        crs = "EPSG:6372"
        # DEM 100x100 celdas de 100 m con una ladera
        dem_path = os.path.join(self.tmp.name, "mde.tif")
        ds = gdal.GetDriverByName("GTiff").Create(dem_path, 100, 100, 1, gdal.GDT_Float32)
        ds.SetGeoTransform((2000000, 100, 0, 1010000, 0, -100))
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(6372)
        ds.SetProjection(srs.ExportToWkt())
        band = ds.GetRasterBand(1)
        import struct
        band.WriteRaster(0, 0, 100, 100, b"".join(struct.pack("f", 1000 + x * 3 + y * 2) for y in range(100)
                                                 for x in range(100)))
        ds = None

        def vlayer(geom, name, wkts, field=None, values=None):
            lyr = QgsVectorLayer("%s?crs=%s%s" % (geom, crs, "&field=%s:string" % field if field else ""),
                                 name, "memory")
            feats = []
            for i, wkt in enumerate(wkts):
                f = QgsFeature(lyr.fields())
                f.setGeometry(QgsGeometry.fromWkt(wkt))
                if field:
                    f.setAttributes([values[i]])
                feats.append(f)
            lyr.dataProvider().addFeatures(feats)
            lyr.updateExtents()
            return lyr

        layers = [
            vlayer("MultiPolygon", "Cuenca Rio Lerma",
                   ["MULTIPOLYGON(((2001000 1001000, 2009000 1001000, 2009000 1009000, 2001000 1009000, 2001000 1001000)))"]),
            vlayer("MultiLineString", "Red hidrografica",
                   ["MULTILINESTRING((2000000 1005000, 2010000 1005000))",
                    "MULTILINESTRING((2005000 1000000, 2005000 1010000))"]),
            vlayer("MultiPolygon", "USV Serie VII",
                   ["MULTIPOLYGON(((2000000 1000000, 2005000 1000000, 2005000 1010000, 2000000 1010000, 2000000 1000000)))",
                    "MULTIPOLYGON(((2005000 1000000, 2010000 1000000, 2010000 1010000, 2005000 1010000, 2005000 1000000)))"],
                   "DESCRIPCIO", ["Agricultura de temporal", "Bosque de pino"]),
            vlayer("Point", "Localidades", ["POINT(2002000 1005200)", "POINT(2008000 1008000)", "POINT(2005300 1002000)"],
                   "NOMBRE", ["San Juan", "La Loma", "El Puente"]),
            QgsRasterLayer(dem_path, "MDE 15m"),
        ]
        for lyr in layers:
            self.assertTrue(lyr.isValid(), lyr.name())
            QgsProject.instance().addMapLayer(lyr)
        QgsProject.instance().setCrs(QgsCoordinateReferenceSystem("EPSG:6372"))
        self.iface = FakeIface()
        self.tools = QgisTools(self.iface)

    def tearDown(self):
        QgsProject.instance().clear()
        self.tmp.cleanup()

    def test_full_workflow(self):
        from copiloto.core.agent import CONFIRM, Agent
        from copiloto.core.router import tools_text
        from copiloto.providers.rules import RulesProvider
        reg = self.tools.registry
        agent = Agent(reg.names(), reg.risk_of, lambda req: tools_text(reg, req))
        agent.start_turn(self.REQUEST)
        decision = agent.on_model_output(RulesProvider().chat(agent.build_request(self.tools.project_context())))
        self.assertEqual(decision.kind, CONFIRM)
        self.assertEqual(len(decision.steps), 10)
        results = {}
        for step in decision.steps:
            results[step.tool] = reg.execute(step.tool, step.args)
        # Medición elipsoidal (más precisa que la plana del dato sintético): ±1 %
        self.assertAlmostEqual(results["drainage_density"]["river_length_km"], 16.0, delta=0.2)
        self.assertAlmostEqual(results["drainage_density"]["basin_area_km2"], 64.0, delta=0.8)
        self.assertAlmostEqual(results["drainage_density"]["drainage_density_km_km2"], 0.25, delta=0.01)
        cats = {c["categoria"]: c["porcentaje"] for c in results["landuse_stats"]["categories"]}
        self.assertAlmostEqual(cats["Bosque de pino"], 50.0, places=1)
        self.assertEqual(results["near_features"]["count"], 2)  # San Juan (200 m) y El Puente (300 m)
        self.assertEqual(len(results["thematic_maps"]["layouts"]), 4)
        groups = results["organize_layers"]["groups"]
        self.assertIn("Resultados", groups)
        self.assertIn("Ráster", groups)
        folder = results["save_products"]["folder"]
        self.assertTrue(folder.startswith(self.tmp.name))
        for sub, ext in (("mapas", ".pdf"), ("raster", ".tif"), ("vectores", ".gpkg"), ("tablas", ".csv")):
            files = os.listdir(os.path.join(folder, sub))
            self.assertTrue(any(f.endswith(ext) for f in files), "%s vacío: %s" % (sub, files))
        self.assertIn("warnings", results["crs_report"])
