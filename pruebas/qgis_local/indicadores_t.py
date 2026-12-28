"""Comprobar geometrías superpuestas, bordes compartidos, zonas vacías y tasas sin población."""
import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtWidgets import QMainWindow
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider
from owen.tools.qgis_tools import QgisTools


def layer(name, uri, data):
    obj = QgsVectorLayer(uri, name, "memory")
    assert obj.isValid()
    for wkt, attrs in data:
        feature = QgsFeature(obj.fields())
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        feature.setAttributes(attrs)
        assert obj.dataProvider().addFeatures([feature])[0]
    obj.updateExtents()
    return QgsProject.instance().addMapLayer(obj)


def box(x, width):
    return "POLYGON((%d 0,%d 0,%d 100,%d 100,%d 0))" % (x, x+width, x+width, x, x)


def test():
    base = "Polygon?crs=EPSG:6933"
    zones = layer("Distritos", base + "&field=nombre:string&field=poblacion:integer",
                  [(box(0, 100), ["Sur", 200]), (box(100, 100), ["Norte", 0]), (box(200, 100), ["Este", 200])])
    layer("Vegetación", base + "&field=tipo:string", [(box(0, 40), ["Manglar"]), (box(30, 20), ["Manglar"]),
                                                      (box(100, 75), ["Manglar"])])
    layer("Clínicas", "Point?crs=EPSG:6933&field=camas:integer",
          [("POINT(10 40)", [4]), ("POINT(15 20)", [2]), ("POINT(105 20)", [7])])
    window, canvas = QMainWindow(), QgsMapCanvas()
    tools = QgisTools(SimpleNamespace(mainWindow=lambda: window, mapCanvas=lambda: canvas,
                                      mapCanvases=lambda: [canvas], activeLayer=lambda: None))
    run = tools.registry.execute
    project = QgsProject.instance()
    initial = set(project.mapLayers())
    context = "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + tools.project_context()
    for request, field, expected in [
        ("¿Qué distrito tiene mayor proporción de manglar?", "cobertura_pct", [50, 75, 0]),
        ("Calcula la superficie de manglar por distrito", "cobertura_ha", [.5, .75, 0]),
        ("Colorea las camas por mil habitantes por distrito", "tasa_1000", [30, None, 0]),
    ]:
        provider = HybridProvider(RulesProvider())
        provider.full_context = context + "\n" + tools.values_context()
        plan = json.loads(provider.chat([dict(role="system", content=context), dict(role="user", content=request)]))
        assert plan["action"] == "tools", plan
        first, second, last = plan["steps"]
        result = run(first["tool"], first["args"])
        target = project.mapLayer(result["layer_id"])
        run(second["tool"], dict(second["args"], layer=target.id()))
        rows = run(last["tool"], dict(last["args"], layer=target.id()))
        values = {f["nombre"]: f[field] for f in target.getFeatures()}
        for label, want in zip(("Sur", "Norte", "Este"), expected):
            assert values[label] == want if want is None else abs(values[label] - want) < 1e-6, values
        if field == "cobertura_pct":
            assert rows["rows"][0]["nombre"] == "Norte", rows
        if field == "tasa_1000":
            assert target.renderer().type() == "graduatedSymbol"
            run("undo_last_change", {})
        run("undo_last_change", {})
        run("undo_last_change", {})
        assert set(project.mapLayers()) == initial and field not in zones.fields().names()


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        test()
        print("OK · porcentajes, hectáreas, tasas y deshacer sin cambiar las capas originales")
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
