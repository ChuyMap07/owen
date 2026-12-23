"""Vuelve a tomar las capturas del manual (owen/resources/manual/img) con la interfaz de este repositorio.

Con un QGIS de prueba (ver pruebas/qgis_local/q44env.sh), sin ventana y al doble de tamaño:
    QT_SCALE_FACTOR=2 QT_QPA_PLATFORM=offscreen python3 scripts/capturas_manual.py [carpeta de salida] [--vista]
Con --vista guarda además el propio manual (Configuración › Manual, la ventana y el PDF) en tema oscuro y claro, para
revisarlo. estilos.jpg, dashboard.jpg y qfield.png son mapas y capturas reales: se cambian a mano."""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
OUT = args[0] if args else os.path.join(ROOT, "owen", "resources", "manual", "img")
os.makedirs(OUT, exist_ok=True)
os.environ.setdefault("QGIS_CUSTOM_CONFIG_PATH", tempfile.mkdtemp())     # nunca el perfil de la persona
with open(os.path.join(ROOT, "pruebas", "qgis_local", "fuentes_t.py"), encoding="utf-8") as fh:
    base = fh.read().split("mod=__import__")[0]
sys.path.insert(0, ROOT)
os.environ["OWEN_PLUGINS"] = ROOT
exec(base)  # noqa: S102 - el QGIS mínimo de las pruebas: app, iface, mw
from qgis.PyQt.QtGui import QColor, QFont, QPalette  # noqa: E402

app.setStyle("Fusion")  # noqa: F821
app.setFont(QFont("Selawik", 9))  # noqa: F821 - la hermana libre de Segoe UI
from owen.core import i18n  # noqa: E402
i18n._STATE["lang"] = "es"

COLORS = {
    True: dict(Window="#2b2b2b", WindowText="#eeeeee", Base="#222222", Text="#eeeeee", Button="#3a3a3a",
               ButtonText="#eeeeee", Highlight="#10b981", ToolTipBase="#333333", ToolTipText="#eeeeee",
               PlaceholderText="#8a8a8a"),
    False: dict(Window="#f0f0f0", WindowText="#111111", Base="#ffffff", Text="#111111", Button="#e8e8e8",
                ButtonText="#111111", Highlight="#10b981", PlaceholderText="#777777")}


def dark(on):
    p = QPalette()
    for k, v in COLORS[on].items():
        p.setColor(getattr(getattr(QPalette, "ColorRole", QPalette), k), QColor(v))
    app.setPalette(p)  # noqa: F821
    mw.setPalette(p)  # noqa: F821


def snap(widget, name, width=0):
    for _ in range(8):
        app.processEvents()  # noqa: F821
        time.sleep(.03)
    image = widget.grab().toImage()
    if width and image.width() > width:
        image = image.scaledToWidth(width, getattr(Qt, "TransformationMode", Qt).SmoothTransformation)  # noqa: F821
    image.save(os.path.join(OUT, name + ".png"))


def diagram_panel(chat):
    """El diagrama con un análisis ya hecho, sin ejecutarlo."""
    from qgis.core import QgsProject, QgsVectorLayer
    from owen.core.diagram import LIVE
    from owen.core.schema import Step
    from owen.ui.diagram import DiagramPanel
    ids = {}
    for name, kind in (("Escuelas", "Point"), ("Municipios", "Polygon"), ("Buffer 500 m Escuelas", "Polygon"),
                       ("Municipios recortados", "Polygon")):
        layer = QgsVectorLayer(kind + "?crs=EPSG:32614&field=region:string", name, "memory")
        QgsProject.instance().addMapLayer(layer)
        ids[name] = {"id": layer.id(), "name": name, "kind": kind.lower(), "fields": ["region"]}
    rows = [("buffer_layer", {"layer": "Escuelas", "distance": 500}, "Buffer 500 m Escuelas"),
            ("clip_layer", {"layer": "Municipios", "mask": "Buffer 500 m Escuelas"}, "Municipios recortados")]
    LIVE.begin("Municipios a menos de 500 m de una escuela")
    for box, (tool, args, out) in zip(LIVE.take([Step(t, a) for t, a, _o in rows]), rows):
        LIVE.done(box[0], args, {v: ids[v] for v in args.values() if v in ids}, [(ids[out]["id"], out)], {},
                  {ids[out]["id"]: "polygon"})
    panel = DiagramPanel(chat)
    panel.resize(1080, 330)
    panel.show()
    for _ in range(12):
        app.processEvents()  # noqa: F821
        time.sleep(.02)
    panel.view.nodes["b1"].setSelected(True)
    return panel


def main():
    from owen.core import settings
    from owen.core.schema import Step
    from owen.ui import chat_view
    from owen.ui.chat_dock import ChatDock
    from owen.ui.manual_view import ManualDialog
    from owen.ui.setup_dialog import SetupDialog
    from owen.ui.sources_dialog import SourcesDialog
    settings.set_("download_dir", "D:/Descargas")
    chat_view.StartCard.needed = staticmethod(lambda: False)

    def dock(height):
        d = ChatDock(iface, plugin.get_tools(), lambda: None, None)  # noqa: F821
        d.setFloating(True)
        d.resize(380, height)

        class Model:
            label, ctx, max_tokens = "Owen 1.7B v11", 8192, 700
        d.provider.model = Model()
        d.provider.model_ready = lambda: True
        d.provider.status = lambda: (True, "Listo")
        d.show()
        d.refresh_status()
        return d
    if "--vista" not in sys.argv:
        d = dock(580)
        snap(d, "panel")
        d.close()
        d = dock(440)
        d.chat.add_user("Pinta las curvas de nivel según su altura y ponles etiquetas")
        d.chat.add_plan("Voy a pintar las curvas por altura y a etiquetarlas.", [
            Step("set_graduated_style", {"layer": "Curvas de nivel F14B24", "field": "ELEVACION", "classes": 5}),
            Step("set_labels", {"layer": "Curvas de nivel F14B24", "field": "ELEVACION", "size": 7})])
        snap(d, "plan")
        d.close()
        snap(diagram_panel(dock(440)), "diagrama", 1200)
        d = SourcesDialog(plugin.get_tools(), mw)  # noqa: F821
        d.resize(960, 640)
        d.show()
        snap(d, "fuentes", 1200)
        d.close()
        d = SetupDialog(mw)  # noqa: F821
        d.show()
        snap(d, "configuracion", 1200)
        d.close()
        return
    for on in (True, False):
        dark(on)
        name = "oscuro" if on else "claro"
        d = SetupDialog(mw)  # noqa: F821
        d.show()
        d.show_page("manual")
        snap(d, name + "_1_temas")
        for i, key in enumerate(("02_panel", "08_mexico", "20_configuracion", "22_funciones", "23_novedades")):
            d.manual.open_chapter(key)
            snap(d, "%s_2_%s" % (name, key))
        d.manual.find.setText("captcha")
        d.manual._search()
        snap(d, name + "_3_buscar")
        d.close()
        d = ManualDialog(mw)  # noqa: F821
        d.show()
        d.view.open_chapter("10_mapas")
        d.view.say(d.view.note_text)
        snap(d, name + "_4_ventana")
        d.close()
    from owen.ui.manual_view import write_pdf
    write_pdf(os.path.join(OUT, "Manual de Owen.pdf"))


dark(True)       # antes de cargar Owen: algunas ventanas toman los colores al importarse
plugin = __import__("owen").classFactory(iface)  # noqa: F821
plugin.initGui()


def run():
    code = 1
    try:
        main()
        print("Capturas en", OUT, flush=True)
        code = 0
    except Exception:  # noqa: BLE001
        traceback.print_exc()  # noqa: F821
    os._exit(code)


QTimer.singleShot(300, run)  # noqa: F821
app.exec()  # noqa: F821
