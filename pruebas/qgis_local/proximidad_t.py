"""El plan usa las salidas reales de Processing y permite deshacer cada copia."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtWidgets import QMainWindow

from owen.core import checks, plan_review, procedures, result_review, toolset
from owen.core.agent import Agent, CONFIRM
from owen.core.schema import Step
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider
from owen.tools import procedure_tools
from owen.tools.qgis_tools import QgisTools


def layer(uri, name, rows):
    lyr = QgsVectorLayer(uri, name, "memory")
    assert lyr.isValid()
    for wkt, attrs in rows:
        feature = QgsFeature(lyr.fields())
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        feature.setAttributes(attrs)
        assert lyr.dataProvider().addFeatures([feature])[0]
    lyr.updateExtents()
    return QgsProject.instance().addMapLayer(lyr)


def test():
    window, canvas = QMainWindow(), QgsMapCanvas()
    tools = QgisTools(SimpleNamespace(mainWindow=lambda: window, mapCanvas=lambda: canvas,
                                      mapCanvases=lambda: [canvas], activeLayer=lambda: None))
    project, reg = tools.project, tools.registry
    # Dos líneas cercanas. El primer punto cae en ambos buffers y sólo debe contarse una vez.
    lines = layer("LineString?crs=EPSG:32614", "Acequias",
                  [("LINESTRING(%d 2100000, %d 2101000)" % (x, x), []) for x in (500000, 500030)])
    layer("LineString?crs=EPSG:32614", "Veredas", [("LINESTRING(500010 2100000, 500010 2101000)", [])])
    # La clave 2 queda sobre el borde oeste, ni estrictamente dentro ni fuera.
    layer("Polygon?crs=EPSG:32614", "Humedal",
          [("POLYGON((500030 2100200,500535 2100200,500535 2100800,500030 2100800,500030 2100200))", [])])
    rows = [(20, 151, 199), (30, 150, 150), (40, 180, 200), (600, 250, 180),
            (530, 155, 140), (50, 155, None)]
    points = layer("Point?crs=EPSG:32614&field=clave:integer&field=POBTOT:integer&field=altura:double",
                   "Caseríos", [("POINT(%d 2100500)" % (500000 + x), [i, pop, h])
                                for i, (x, pop, h) in enumerate(rows, 1)])
    originals = set(project.mapLayers())

    def execute(text):
        context = "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + tools.project_context()
        agent = Agent(reg.names(), reg.risk_of, "")
        agent.tool_api = toolset.API_GENERAL
        agent.expand = lambda name, args: toolset.expand(name, args, reg)
        agent.full_context = context
        agent.review = lambda request, steps, enabled: plan_review.review(request, steps, tools, enabled)
        agent.start_turn(text)
        proposal = HybridProvider(RulesProvider()).chat([dict(role="system", content=context)] + agent.messages)
        decision = agent.on_model_output(proposal)
        assert decision.kind == CONFIRM, (decision.kind, decision.message)
        steps = decision.steps
        assert set(project.mapLayers()) == originals
        for i, step in enumerate(steps):
            assert not procedures.pending(step.args), step.args
            assert not checks.pre_check(step, tools)
            before, inputs = procedure_tools.snapshot(tools, step.args)
            expected = result_review.expectation(step, tools)
            result = reg.execute(step.tool, step.args)
            made, extra = procedure_tools.finish(tools, before, step.tool, step.args, inputs, result, record=False)
            procedure_tools.advance(steps, i, made, extra)
            warning = checks.post_check(step, result, tools, [lid for lid, _ in made], expected)
            assert not warning, warning
        if made:
            result = [f["clave"] for f in project.mapLayer(made[0][0]).getFeatures()]
        for _ in set(project.mapLayers()) - originals:
            reg.execute("undo_last_change", {})
        assert set(project.mapLayers()) == originals
        assert points.featureCount() == len(rows) and not points.subsetString() and not points.selectedFeatureCount()
        return result

    request = "Caseríos con más de 150 habitantes y altura menor a 200 a menos de 500 m de Acequias"
    assert execute("Extrae " + request) == [1]
    assert execute("Extrae " + request.replace("menos de 500 m", "más de 0.5 km")) == [4]
    assert execute("¿Cuántos " + request + "?")["count"] == 1
    assert execute("Cuenta " + request.replace("150", "500"))["count"] == 0
    assert execute("Lista " + request.replace("menor a", "<="))["matched"] == 2
    # Mismo conjunto al cambiar el orden de las tres condiciones espaciales.
    source = "Extrae Caseríos con POBTOT > 150 y altura <= 200 "
    zone = "dentro de Humedal"
    near = "a menos de 500 m de Acequias"
    far = "a más de 25 m de Veredas"
    assert execute(source + " y ".join([zone, near, far])) == [3]
    assert execute(source + " y ".join([far, near, zone])) == [3]
    assert execute("¿Cuántos Caseríos hay a menos de 500 m de Acequias y fuera de Humedal?")["count"] == 1
    assert sorted(execute("Extrae Caseríos dentro de Humedal y a menos de 500 m de Acequias")) == [3, 6]
    assert execute("Lista Caseríos con POBTOT > 150 dentro de Humedal")["matched"] == 3
    assert execute("Cuenta Caseríos con altura < 200 a menos de 500 m de Acequias y a más de 25 m de Veredas")["count"] == 0
    # Un SRC incompatible en cualquiera de las dos capas impide la consulta espacial.
    location = Step("extract_by_location", dict(layer=points.id(), other=lines.id()))
    for source in (points, lines):
        original = source.crs()
        source.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        assert checks.pre_check(location, tools)
        source.setCrs(original)
    print("OK 13 BAD 0 · confirmación, distancias y zonas, filtros, límites, nulos, recuento, lista, deshacer y SRC")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        # python-qgis.bat en Windows sólo añade el directorio python de QGIS.
        sys.path.append(str(Path(QgsApplication.pkgDataPath()) / "python" / "plugins"))
        from processing.core.Processing import Processing
        Processing.initialize()
        test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
