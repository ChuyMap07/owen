"""El plan usa las salidas reales de Processing y permite deshacer cada copia."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtWidgets import QMainWindow

from owen.core import checks, plan_review, procedures, result_review, settings, share, toolset
from owen.core.agent import Agent, CONFIRM
from owen.core.schema import Step
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider
from owen.tools import background, procedure_tools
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


def pause_in_chat(tools, points, lines, folder):
    """Detener después de crear dos capas y confirmar sólo los dos pasos restantes."""
    from owen.ui.chat_dock import ChatDock
    from owen.core import i18n
    i18n._STATE["lang"] = "es"
    plan = [
        Step("extract_to_new_layer", dict(layer=points.id(), expression='"POBTOT" > 150 AND "altura" < 200')),
        Step("buffer_layer", dict(layer=lines.id(), distance=500, unit="m", dissolve=True)),
        Step("extract_by_location", dict(layer="{paso-2.1}", other="{paso-1.1}", predicate="dentro")),
        Step("query_features", dict(layer="{paso-1.1}", fields=["clave"])),
    ]
    ran = []
    advance = procedure_tools.advance

    def pause(steps, i, made, extra):
        advance(steps, i, made, extra)
        ran.append(steps[i].tool)
        if len(ran) == 2:
            background.cancel_current()

    def finish():
        for _ in range(50):
            QgsApplication.processEvents()
            if dock._exec is None:
                return
        raise AssertionError("El plan no se detuvo")

    with patch.object(settings, "data_dir", return_value=folder), patch.object(
            settings, "mode", return_value=settings.MODE_RULES), patch.object(share, "flush_async"):
        dock = ChatDock(None, tools, lambda: None)
        dock.agent.start_turn("Lista los Caseríos filtrados a menos de 500 m de Acequias")
        dock.agent.full_context = tools.project_context()
        originals = set(tools.project.mapLayers())
        with patch.object(dock, "_ask_model") as model, patch.object(procedure_tools, "advance", side_effect=pause):
            dock._run_steps(plan)
            finish()
            assert dock._checkpoint and dock._checkpoint.done == 2, dock.agent.messages[-1]
            created = set(tools.project.mapLayers()) - originals
            assert len(created) == 2
            dock.review_button.click()
            assert dock._pending and len(dock._pending) == 2 and len(ran) == 2
            args = dock._pending[0].args
            assert {args["layer"], args["other"]} == created
            dock._plan_card.b_run.click()
            finish()
            assert ran == [s.tool for s in plan] and not model.called
            message = dock.agent.messages[-1]["content"]
            assert "4 de 4" in message and "clave: 1" in message, message
        dock.close()
        for _ in set(tools.project.mapLayers()) - originals:
            tools.registry.execute("undo_last_change", {})
        assert set(tools.project.mapLayers()) == originals


def test(folder):
    window, canvas = QMainWindow(), QgsMapCanvas()
    tools = QgisTools(SimpleNamespace(mainWindow=lambda: window, mapCanvas=lambda: canvas,
                                      mapCanvases=lambda: [canvas], activeLayer=lambda: None))
    project, reg = tools.project, tools.registry
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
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
    # Geometrías inventadas. Hay tres escuelas en total, sólo dos dentro del primer polígono.
    schools = layer("Point?crs=EPSG:32614&field=clave:integer&field=alumnos:integer&field=pendiente_pct:double",
                    "Escuelas", [("POINT(500020 2100500)", [1, 80, 6]),
                                 ("POINT(500040 2100600)", [2, 160, 10]),
                                 ("POINT(500320 2100400)", [3, 140, 20])])
    states = layer("Polygon?crs=EPSG:32614&field=NOMGEO:string", "Estados", [
        ("POLYGON((500000 2100000,500200 2100000,500200 2101000,500000 2101000,500000 2100000))", ["Colima"]),
        ("POLYGON((500200 2100000,500600 2100000,500600 2101000,500200 2101000,500200 2100000))", ["Jalisco"])])
    originals = set(project.mapLayers())

    def execute(text, history=None):
        context = "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + tools.project_context()
        agent = Agent(reg.names(), reg.risk_of, "")
        agent.tool_api = toolset.API_GENERAL
        agent.expand = lambda name, args: toolset.expand(name, args, reg)
        agent.full_context = context
        agent.review = lambda request, steps, enabled: plan_review.review(request, steps, tools, enabled)
        if history is not None:
            agent.messages = list(history)
        agent.start_turn(text)
        provider = HybridProvider(RulesProvider())
        provider.full_context = context + "\n" + tools.values_context()
        proposal = provider.chat([dict(role="system", content=context)] + agent.messages)
        decision = agent.on_model_output(proposal)
        assert decision.kind == CONFIRM, (decision.kind, decision.message)
        steps = decision.steps
        results = []
        assert set(project.mapLayers()) == originals
        for i, step in enumerate(steps):
            assert not procedures.pending(step.args), step.args
            assert not checks.pre_check(step, tools)
            before, inputs = procedure_tools.snapshot(tools, step.args)
            expected = result_review.expectation(step, tools)
            result = reg.execute(step.tool, step.args)
            results.append(dict(tool=step.tool, ok=True, result=result))
            made, extra = procedure_tools.finish(tools, before, step.tool, step.args, inputs, result, record=False)
            procedure_tools.advance(steps, i, made, extra)
            warning = checks.post_check(step, result, tools, [lid for lid, _ in made], expected)
            assert not warning, warning
        if history is not None:
            agent.record_results(results)
            agent.record_answer("Listo")
            history[:] = agent.messages
        if step.tool == "design_map":
            layout = project.layoutManager().layoutByName(result["layout"])
            assert layout and step.args["layers"] == [step.args["layer"]]
            result = [f["clave"] for f in project.mapLayer(step.args["layer"]).getFeatures()]
            reg.execute("undo_last_change", {})
            assert not project.layoutManager().layouts()
        elif made:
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
    history = []
    assert execute(source + " y ".join([zone, near, far]), history) == [3]
    assert sorted(execute("Ahora a 510 m de Acequias", history)) == [3, 5]
    assert execute(source + " y ".join([far, near, zone])) == [3]
    assert execute("¿Cuántos Caseríos hay a menos de 500 m de Acequias y fuera de Humedal?")["count"] == 1
    assert sorted(execute("Extrae Caseríos dentro de Humedal y a menos de 500 m de Acequias")) == [3, 6]
    assert execute("Lista Caseríos con POBTOT > 150 dentro de Humedal")["matched"] == 3
    assert execute("Cuenta Caseríos con altura < 200 a menos de 500 m de Acequias y a más de 25 m de Veredas")["count"] == 0
    assert execute("¿Cuántas escuelas hay dentro de Colima?")["count"] == 2
    assert execute("Cuenta Escuelas con alumnos >= 100 dentro de Colima")["count"] == 1
    assert execute("¿Cuántas escuelas hay fuera de Colima?")["count"] == 1
    # Processing puede cambiar el orden de las filas. Verificar las claves y su multiplicidad.
    found = execute("Extrae Escuelas con alumnos > 50 a menos de 400 m de Acequias y fuera de Jalisco")
    assert sorted(found) == [1, 2], found
    mapped = execute("Identifica las Escuelas con alumnos > 50 a menos de 400 m de Acequias, "
                     "con pendiente inferior al 15 % y fuera de Jalisco y genera un mapa para imprimir")
    assert sorted(mapped) == [1, 2], mapped
    far_rows = execute("¿Qué Escuelas con alumnos > 100 quedan a más de 100 m de cualquier acequia?")
    assert far_rows["matched"] == 1 and far_rows["rows"][0]["clave"] == 3, far_rows
    inside = execute("Crea un radio de 90 metros en Acequias y extrae los puntos de Escuelas que caen dentro.")
    assert sorted(inside) == [1, 2], inside
    outside = execute("Haz un buffer de 0,09 km alrededor de Acequias y extrae los puntos de Escuelas que quedan fuera.")
    assert outside == [3], outside
    assert schools.featureCount() == 3 and states.featureCount() == 2 and not states.subsetString()
    # Un SRC incompatible en cualquiera de las dos capas impide la consulta espacial.
    location = Step("extract_by_location", dict(layer=points.id(), other=lines.id()))
    for source in (points, lines):
        original = source.crs()
        source.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
        assert checks.pre_check(location, tools)
        source.setCrs(original)
    pause_in_chat(tools, points, lines, folder)
    print("OK 24 BAD 0 · confirmación, pausa, distancias, zonas por atributo, filtros, conteo, mapa, deshacer y SRC")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        # python-qgis.bat en Windows sólo añade el directorio python de QGIS.
        sys.path.append(str(Path(QgsApplication.pkgDataPath()) / "python" / "plugins"))
        from processing.core.Processing import Processing
        Processing.initialize()
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
