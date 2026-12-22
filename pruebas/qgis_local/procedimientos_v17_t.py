"""Procedimientos en QGIS: se graban desde el chat, se repiten con otras capas, se comparten y la ventana arma la petición."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtCore import Qt

from owen.core import i18n, procedures as P, settings, share, teach
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

ok = n = 0


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:700])


class Iface:
    def __init__(self):
        self.canvas = QgsMapCanvas()

    def mapCanvas(self):
        return self.canvas

    def mapCanvases(self):
        return [self.canvas]

    def activeLayer(self):
        return None

    def setActiveLayer(self, _layer):
        return True

    def mainWindow(self):
        return self.canvas


def points(name, count, x0):
    layer = QgsVectorLayer("Point?crs=EPSG:32614&field=nivel:string", name, "memory")
    rows = []
    for i in range(count):
        f = QgsFeature(layer.fields())
        f.setAttributes(["A" if i % 2 else "B"])
        f.setGeometry(QgsGeometry.fromWkt("POINT(%d 2885000)" % (x0 + 3000 * i)))
        rows.append(f)
    layer.dataProvider().addFeatures(rows)
    layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)
    return layer


def area(layer):
    return sum(f.geometry().area() for f in layer.getFeatures())


def wait(dock):
    end = time.time() + 30
    while time.time() < end:
        QgsApplication.processEvents()
        if not dock.busy:
            return
        time.sleep(0.01)
    raise AssertionError("el chat no terminó")


def say(dock, text, apply=True):
    """Escribe en el chat; las reglas contestan sin modelo. Devuelve los pasos propuestos."""
    dock._send_text(text)
    end = time.time() + 30
    while time.time() < end:
        QgsApplication.processEvents()
        if dock._pending or not dock.busy:
            break
        time.sleep(0.01)
    steps = [s.to_dict() for s in dock._pending or []]
    if dock._pending and apply:
        dock._plan_card.b_run.click()
        wait(dock)
    return steps


def main(folder):
    from processing.core.Processing import Processing
    Processing.initialize()
    from owen.ui.chat_dock import ChatDock
    from owen.ui.procedures import Procedures
    i18n._STATE["lang"] = "es"
    project = QgsProject.instance()
    P.folder = lambda: os.path.join(folder, "procs")
    settings.set_("download_dir", folder)
    a = points("Escuelas", 4, 560000)
    b = points("Hospitales", 3, 590000)
    c = points("Museos", 2, 620000)
    tools = QgisTools(Iface())
    reg = tools.registry
    dock = ChatDock(None, tools, lambda: None)
    dock.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dock.show()
    try:
        # 1) grabar: dos pasos encadenados pedidos en el chat
        dock.agent.start_turn("prueba")
        P.RECORD.begin()
        from owen.core.agent import CONFIRM, Decision
        from owen.core.schema import Step
        plan = [Step("buffer_layer", {"layer": a.id(), "distance": 200}), Step("polygon_areas", {"layer": "{paso-1.1}"}),
                Step("set_layer_color", {"layer": "{paso-2.1}", "color": "#336699"})]
        before = set(project.mapLayers())
        dock._show_plan(Decision(CONFIRM, "x", plan))
        check("la tarjeta explica la capa que viene", "paso-1" not in "".join(w.text() for w in dock._plan_card.findChildren(__import__("qgis.PyQt.QtWidgets", fromlist=["x"]).QLabel)))
        dock._plan_card.b_run.click()
        wait(dock)
        made = [project.mapLayer(i) for i in set(project.mapLayers()) - before]
        check("los pasos encadenados corren", len(made) >= 1 and len(P.RECORD.last()) == 3, (len(made), P.RECORD.turns))
        steps = say(dock, "guarda los pasos como procedimiento «Zona de servicio»")
        check("pide confirmar el guardado", steps and steps[0]["tool"] == "save_procedure", steps)
        _path, proc = P.find("Zona de servicio")
        check("quedó relativo", proc["pasos"][1]["args"]["layer"] == "{paso-1.1}" and proc["pasos"][2]["args"]["layer"].startswith("{paso-2."), proc["pasos"])
        check("sin ids del proyecto", a.id() not in json.dumps(proc), proc)
        check("entradas", [e["tipo"] for e in proc["entradas"]] == ["capa", "numero"], proc["entradas"])

        # 2) repetir con otra capa y otra distancia
        known = set(project.mapLayers())
        steps = say(dock, "usa el procedimiento «Zona de servicio» con Hospitales, distancia 500")
        check("enseña todos los pasos", [s["tool"] for s in steps] == ["buffer_layer", "polygon_areas", "set_layer_color"], steps)
        check("con la otra capa", steps and steps[0]["args"]["layer"] == b.id() and steps[0]["args"]["distance"] == 500, steps)
        new = [project.mapLayer(i) for i in set(project.mapLayers()) - known]
        zone = [x for x in new if x.featureCount() in (1, 3) and x.geometryType() == made[0].geometryType()]
        check("resultado correcto", zone and abs(area(zone[0]) - 3 * 3.1416 * 500 ** 2) < 3 * 3.1416 * 500 ** 2 * 0.03, [area(z) for z in zone])

        # 3) varias capas de una vez
        known = set(project.mapLayers())
        steps = say(dock, "usa el procedimiento «Zona de servicio» con «Hospitales», «Museos»")
        new = [project.mapLayer(i) for i in set(project.mapLayers()) - known]
        check("repite por cada capa", len(steps) == 6 and len(new) >= 2 and not dock._pending, (len(steps), [x.name() for x in new]))
        areas = sorted(round(area(x) / (3.1416 * 200 ** 2)) for x in new if x.isValid())
        check("cada una con lo suyo", areas[:2] == [2, 3], areas)

        # 4) si falta algo se pregunta antes de mostrar el plan
        say(dock, "usa el procedimiento «Zona de servicio» con altura = «3», distance = «mucho»")
        check("dato malo: no hay plan", not dock._pending and not dock.busy)
        last = json.loads(dock.agent.messages[-1]["content"]) if dock.agent.messages[-1]["role"] == "assistant" else {}
        check("lo explica", last.get("action") == "ask" and "número" in last.get("message", ""), last)

        steps = say(dock, "usa el procedimiento «Zona de servicio» con Bibliotecas")
        check("no usa otra capa en silencio", not steps and "Bibliotecas" in dock.agent.messages[-1]["content"], (steps, dock.agent.messages[-1]))

        # 5) un paso que no produce la capa esperada se detiene con un motivo claro
        P.save(P.check({"formato": 1, "nombre": "Roto", "entradas": [], "pasos": [
            {"tool": "set_layer_color", "args": {"layer": "Museos", "color": "#ff0000"}}, {"tool": "polygon_areas", "args": {"layer": "{paso-1.1}"}}]}))
        say(dock, "usa el procedimiento «Roto»")
        text = json.dumps(dock.agent.messages[-4:], ensure_ascii=False)
        check("explica que falta la capa", "no produjo" in text, text)

        # 6) compartir
        out = reg.execute("export_procedure", {"name": "Zona de servicio", "folder": folder})["path"]
        check("exportado", os.path.isfile(out) and folder not in Path(out).read_text(encoding="utf-8"))
        reg.execute("delete_procedure", {"name": "Zona de servicio"})
        check("borrado", [p["nombre"] for _x, p in P.library()] == ["Roto"])
        seen = reg.execute("preview_procedure_file", {"path": out})
        check("primero sólo revisa", "Todavía no lo guardo" in seen["message"] and len(P.library()) == 1, seen)
        steps = say(dock, "impórtalo")
        check("luego lo guarda", steps and P.find("Zona de servicio")[1]["origen"] == "archivo", steps)
        evil = json.loads(Path(out).read_text(encoding="utf-8"))
        evil["pasos"].append({"tool": "run_pyqgis", "args": {"code": "1"}})
        Path(out).write_text(json.dumps(evil), encoding="utf-8")
        try:
            reg.execute("import_procedure", {"path": out})
            check("rechaza código ajeno", False)
        except ToolError as exc:
            check("rechaza código ajeno", "no se permite" in str(exc), exc)
        check("contexto", "Zona de servicio" in tools.project_context())

        # 7) la ventana
        win = Procedures(tools)
        win.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
        win.show()
        win.list.setCurrentRow([p["nombre"] for _x, p in win.items].index("Zona de servicio"))
        field = win.inputs["capa1"]
        names = [field.itemText(k) for k in range(field.count())]
        check("sólo ofrece capas que sirven", {"Escuelas", "Hospitales", "Museos"} <= set(names) and not any("200" in x for x in names), names)
        field.setCurrentIndex(names.index("Museos"))
        win.inputs["distance"].setText("350")
        for _ in range(4):
            QgsApplication.processEvents()
        if os.environ.get("OWEN_CAPTURE"):
            win.grab().save(os.environ["OWEN_CAPTURE"])
        win._use()
        check("escribe la petición", win.phrase == "usa el procedimiento «Zona de servicio» con «Museos», distance = «350»", win.phrase)
        steps = say(dock, win.phrase, apply=False)
        check("y el chat la entiende", steps and steps[0]["args"]["layer"] == c.id() and steps[0]["args"]["distance"] == 350, steps)
        dock._plan_card.cancel.emit()
        with patch.object(win, "_ask", return_value=True):
            win._delete()
        check("borrar desde la ventana", len(win.items) == 1)

        # 8) sin el chat (batería): los pasos corren uno por uno
        P.save(proc)
        res = reg.execute("run_procedure", {"name": "Zona de servicio", "layers": ["Museos"], "values": {"distance": 100}})
        check("directo", len(res["layers"]) >= 1 and "3. " in res["message"], res)
        check("modo clase lo ignora", "run_procedure" in teach.SKIP)
        dock.new_chat() if hasattr(dock, "new_chat") else None
    finally:
        dock.close()
        dock.deleteLater()
        QgsApplication.processEvents()


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        with patch.object(settings, "data_dir", return_value=tmp), patch.object(settings, "mode", return_value=settings.MODE_RULES), \
                patch.object(share, "flush_async"):
            main(tmp)
    print("RESULTADO %d / %d" % (ok, n))
    sys.stdout.flush()
    os._exit(ok != n)
