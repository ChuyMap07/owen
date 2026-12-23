"""El diagrama de pasos en QGIS: se dibuja con el chat, se cambia, se conecta con el ratón, se repite y se guarda."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsRectangle, QgsVectorLayer
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtCore import QPoint, Qt
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QComboBox, QInputDialog, QLineEdit, QMainWindow

from owen.core import diagram as D, i18n, procedures as P, settings, share
from owen.core.agent import CONFIRM, Decision
from owen.core.schema import Step
from owen.tools import diagram_fields as F
from owen.tools.qgis_tools import QgisTools

ok = n = 0
LEFT = getattr(Qt, "MouseButton", Qt).LeftButton


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:700])


class Iface:
    def __init__(self):
        self.window = QMainWindow()
        self.canvas = QgsMapCanvas(self.window)
        self.window.setCentralWidget(self.canvas)
        self.window.resize(1300, 900)
        self.active = None

    def mapCanvas(self):
        return self.canvas

    def mapCanvases(self):
        return [self.canvas]

    def activeLayer(self):
        return self.active

    def setActiveLayer(self, layer):
        self.active = layer
        return True

    def mainWindow(self):
        return self.window

    def addDockWidget(self, area, dock):
        self.window.addDockWidget(area, dock)

    def removeDockWidget(self, dock):
        self.window.removeDockWidget(dock)


def layer(name, kind, count):
    out = QgsVectorLayer("%s?crs=EPSG:32614&field=nivel:string" % kind, name, "memory")
    rows = []
    for i in range(count):
        x, y = 560000 + 3000 * i, 2885000
        f = QgsFeature(out.fields())
        f.setAttributes(["AB"[i % 2]])
        f.setGeometry(QgsGeometry.fromWkt("POINT(%d %d)" % (x, y)) if kind == "Point" else QgsGeometry.fromRect(
            QgsRectangle(x - 1500, y - 1500, x + 1500, y + 1500)))
        rows.append(f)
    out.dataProvider().addFeatures(rows)
    out.updateExtents()
    QgsProject.instance().addMapLayer(out)
    return out


def pump(seconds=0.12):
    end = time.time() + seconds
    while time.time() < end:
        QgsApplication.processEvents()
        time.sleep(0.005)


def wait(chat):
    end = time.time() + 40
    while chat.busy and time.time() < end:
        QgsApplication.processEvents()
        time.sleep(0.005)
    pump()
    if chat.busy:
        raise AssertionError("el chat no terminó")


def plan(chat, title, steps, apply=True):
    """Lo mismo que hace el chat cuando el modelo propone un plan."""
    D.LIVE.begin(title)
    chat.agent.start_turn(title)
    chat._show_plan(Decision(CONFIRM, title, [Step(t, a) for t, a in steps]))
    pump()
    if apply:
        chat._plan_card.b_run.click()
        wait(chat)


def drag(view, a, b):
    """Jala con el ratón de un punto a otro del lienzo."""
    port = view.viewport()
    QTest.mousePress(port, LEFT, pos=a)
    for k in range(1, 9):
        QTest.mouseMove(port, QPoint(a.x() + (b.x() - a.x()) * k // 8, a.y() + (b.y() - a.y()) * k // 8))
        pump(0.02)
    QTest.mouseRelease(port, LEFT, pos=b)
    pump()


def area(lay):
    return sum(f.geometry().area() for f in lay.getFeatures())


def main(folder):
    from processing.core.Processing import Processing
    Processing.initialize()
    from owen.ui import diagram as U
    from owen.ui.chat_dock import ChatDock
    i18n._STATE["lang"] = "es"
    project, live = QgsProject.instance(), D.LIVE
    P.folder = lambda: os.path.join(folder, "procs")
    settings.set_("download_dir", folder)
    esc, mun = layer("Escuelas", "Point", 4), layer("Municipios", "Polygon", 3)
    tools = QgisTools(Iface())
    reg = tools.registry
    chat = ChatDock(tools.iface, tools, lambda: None)
    for w in (chat, tools.iface.window):
        w.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
        w.show()
    try:
        live.clear(False)
        # 1) se abre desde el chat, sin gastar el modelo
        chat._send_text("abre el diagrama")
        pump()
        dock = U._DOCK["dock"]
        check("se abre con una frase", dock is not None and dock.isVisible() and not chat.busy)
        panel, view = dock.panel, dock.panel.view
        check("vacío no hay nada que ejecutar", not panel.b_run.isEnabled() and not panel.b_save.isEnabled())

        # 2) se dibuja con el plan y con lo que se ejecuta
        steps = [("buffer_layer", {"layer": "Escuelas", "distance": 200}), ("clip_layer", {"layer": "Municipios", "mask": "{paso-1.1}"}),
                 ("dissolve_layer", {"layer": "{paso-1.1}", "field": "nivel"})]
        plan(chat, "Zona de las escuelas", steps, apply=False)
        check("la propuesta ya se ve", [b["state"] for b in live.boxes] == ["offer"] * 3 and len([k for k in view.nodes if k.startswith("b") and "." not in k]) == 3, list(view.nodes))
        chat._plan_card.cancel.emit()
        pump()
        check("cancelar la quita", not live.boxes and not [k for k in view.nodes])
        plan(chat, "Zona de las escuelas", steps)
        one, two, three = [b["id"] for b in live.boxes]
        check("terminaron bien", [b["state"] for b in live.boxes] == ["ok"] * 3, [(b["state"], b["error"]) for b in live.boxes])
        check("encadenadas", live.box(two)["args"]["mask"] == D.ref(one) and live.box(three)["args"]["layer"] == D.ref(two), live.boxes)
        check("sin ids del chat", live.box(one)["args"]["layer"] == esc.id(), live.box(one)["args"])
        first = [m["id"] for b in live.boxes for m in b["made"]]
        check("sabe qué capa dio cada una", len(first) == 3 and all(project.mapLayer(i) for i in first), first)
        chat._ask_model = lambda *a, **k: chat._set_busy(False)
        chat._set_busy(False)

        # 3) cambiar un dato en el formulario y repetir, sustituyendo lo anterior
        view.nodes["b%d" % one].setSelected(True)
        pump()
        form = panel.form
        check("sale su formulario", form.isVisible() and any(w.text() == "200" for w in form.findChildren(QLineEdit)))
        edit = next(w for w in form.findChildren(QLineEdit) if w.text() == "200")
        edit.setText("mucho")
        edit.editingFinished.emit()
        check("un dato malo no se guarda y se explica", live.box(one)["args"]["distance"] == 200 and form.error.isVisible() and form.error.text(), form.error.text())
        edit.setText("450")
        edit.editingFinished.emit()
        pump()
        check("las tres quedan por ejecutar", live.dirty() == {one, two, three} and "3" in panel.b_run.text(), panel.b_run.text())
        panel.a_replace.setChecked(True)
        panel.b_run.click()
        wait(chat)
        now = [m["id"] for b in live.boxes for m in b["made"]]
        zone = project.mapLayer(live.box(one)["made"][0]["id"])
        check("se repitió con el dato nuevo", zone and abs(area(zone) / (4 * 3.1416 * 450 ** 2) - 1) < 0.04, zone and area(zone))
        check("quitó sólo sus capas anteriores", not any(project.mapLayer(i) for i in first) and project.mapLayer(esc.id()) and len(set(now) | {esc.id(), mun.id()})
              == len(project.mapLayers()), list(project.mapLayers()))
        check("sin cajas repetidas", len(live.boxes) == 3 and all(b["state"] == "ok" for b in live.boxes))
        panel.a_replace.setChecked(False)

        # 4) agregar un paso y conectarlo con el ratón
        picker = U.StepPicker(panel)
        picker.find.setText("centroides")
        got = picker.list.item(0).data(U.ROLE)
        check("el buscador encuentra", got[0] == "centroids" or "centroid" in json.dumps(got[1]), got)
        rows = [picker.list.item(i).data(U.ROLE)[0] for i in range(picker.list.count())]
        picker.find.setText("")
        check("no ofrece código ni SQL", not any(D.locked(r[0][2]) for r in picker._CACHE["rows"]) and rows)
        picker.close()
        panel._added("clip_layer", {}, None, None)
        pump()
        four = live.boxes[-1]["id"]
        check("faltan sus capas", len(F.missing(reg, live.box(four))) == 2, F.missing(reg, live.box(four)))
        panel.run([four])
        check("no corre incompleta", not chat.busy and "le falta una capa" in panel.status.text(), panel.status.text())
        view.scene_.clearSelection()
        view.follow = True
        panel.form.hide()
        pump()
        view.resetTransform()
        view.scale(0.45, 0.45)
        view.centerOn(view.scene_.itemsBoundingRect().center())
        view.follow = False
        pump()
        pill, box = view.nodes["b%d.1" % one], view.nodes["b%d" % four]
        a = view.mapFromScene(pill.right())
        b = view.mapFromScene(box.sceneBoundingRect().center())
        with patch.object(U, "_run_menu", lambda menu, _pos: menu.actions()[-1].trigger()):      # elige «Usar como: máscara»
            drag(view, a, b)
        check("jalar conecta", D.ref(one) in live.box(four)["args"].values(), live.box(four)["args"])
        layer_row = next(r for r in F.fields(reg, live.box(four)) if r["path"] == ("layer",))
        live.set(four, ("layer",), mun.id(), panel.info(mun.id()))
        check("ofrece las capas del proyecto y los resultados", {"Municipios"} <= {c[0] for c in form.choices(live.box(four), layer_row)}
              and any(c[0].startswith("↳") for c in form.choices(live.box(four), layer_row)), form.choices(live.box(four), layer_row))
        before = len(project.mapLayers())
        panel.b_run.click()
        wait(chat)
        check("corre sólo lo nuevo", len(project.mapLayers()) == before + 1 and live.box(four)["state"] == "ok", (len(project.mapLayers()) - before, live.box(four)))

        # 5) un algoritmo de QGIS como caja
        panel._added("run_processing", {"algorithm": "native:centroids", "parameters": {}}, view.nodes["b%d.1" % two].node, None)
        five = live.boxes[-1]["id"]
        pump()
        check("se conectó solo", D.ref(two) in json.dumps(live.box(five)["args"]), live.box(five)["args"])
        check("con sus datos en el formulario", {"parameters"} <= {r["path"][0] for r in F.fields(reg, live.box(five))} and len(form.findChildren(QComboBox)) >= 1)
        panel.run_from([five])
        wait(chat)
        check("y corre", live.box(five)["state"] == "ok" and live.box(five)["made"], live.box(five))

        # 6) quitar, deshacer y capas borradas
        project.removeMapLayer(live.box(one)["made"][0]["id"])
        pump()
        live.set(two, ("mask",), live.box(two)["args"]["mask"])
        panel.run([two])
        wait(chat)
        check("si falta la capa de la que sale, la vuelve a hacer", live.box(one)["state"] == "ok" and project.mapLayer(live.box(one)["made"][0]["id"]), live.box(one))
        view.scene_.clearSelection()
        view.nodes["b%d" % five].setSelected(True)
        count = len(project.mapLayers())
        QTest.keyClick(view, getattr(Qt, "Key", Qt).Key_Delete)
        pump()
        check("Supr quita la caja, no las capas", live.box(five) is None and len(project.mapLayers()) == count)
        panel.undo()
        check("Ctrl+Z la regresa", live.box(five) is not None)

        # 7) un fallo se ve en su caja
        plan(chat, "Falla", [("dissolve_layer", {"layer": "Municipios", "field": "no_existe"})])
        chat._set_busy(False)
        bad = live.boxes[-1]
        check("el error queda en la caja", bad["state"] == "error" and bad["error"], bad)
        check("y no se repite solo", bad["id"] not in live.dirty())
        live.remove([bad["id"]])

        # 8) guardar como procedimiento y volver a abrirlo
        view.scene_.clearSelection()
        with patch.object(QInputDialog, "getText", return_value=("Mi zona", True)):
            panel.save()
        _path, proc = P.find("Mi zona")
        check("se guardó", len(proc["pasos"]) == len(live.boxes) and esc.id() not in json.dumps(proc), panel.status.text())
        live.clear()
        chat._send_text("abre el procedimiento «Mi zona» como diagrama")
        pump()
        check("se abre con sus cajas", len(live.boxes) == len(proc["pasos"]) and live.boxes[0]["args"].get("layer") == esc.id(), live.boxes[:1])
        panel.run_main()
        wait(chat)
        check("y se ejecuta completo", all(b["state"] == "ok" for b in live.boxes), [(b["tool"], b["state"], b["error"]) for b in live.boxes])

        # 9) imagen y Modelador de QGIS
        image = panel.picture()
        check("imagen", image.width() > 800 and image.save(os.path.join(folder, "d.png")))
        if os.environ.get("OWEN_CAPTURE"):
            image.save(os.environ["OWEN_CAPTURE"])
        with patch.object(QInputDialog, "getText", return_value=("Modelo de prueba", True)), patch.object(U, "open_modeler", return_value=True) as opened:
            panel.to_modeler()
        path = opened.call_args[0][0] if opened.call_args else ""
        from qgis.core import QgsProcessingModelAlgorithm
        model = QgsProcessingModelAlgorithm()
        check("modelo de QGIS válido", path and model.fromFile(path) and len(model.childAlgorithms()) >= 4, (path, panel.status.text()))
        if path:
            os.remove(path)

        # 10) lo que lleva código sólo se ve
        locked = live._new("run_pyqgis", {"code": "1"}, live._turn(), "ok")
        live.changed()
        pump()
        check("código: ni se ejecuta ni se edita", locked["id"] not in live.dirty() and "chat" in chat.run_diagram([locked["id"]], "x", False))
        check("sin errores al redibujar", "b%d" % locked["id"] in view.nodes)
        chat.new_conversation()
        pump()
        check("conversación nueva: vacío", not live.boxes)
        U.close()
        check("cerrar deja de escuchar", not live.listeners and U._DOCK["dock"] is None, live.listeners)
    finally:
        U.close()
        chat.close()
        chat.deleteLater()
        QgsApplication.processEvents()


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    sys.excepthook = lambda k, v, t: (check("excepción", False, v), __import__("traceback").print_exception(k, v, t))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        with patch.object(settings, "data_dir", return_value=str(Path(tmp))), patch.object(settings, "mode", return_value=settings.MODE_RULES), \
                patch.object(share, "flush_async"):
            main(tmp)
    print("RESULTADO %d / %d" % (ok, n))
    sys.stdout.flush()
    os._exit(ok != n)
