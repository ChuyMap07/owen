# El manual dentro de QGIS: página de Configuración, ventana aparte, buscador, peticiones al chat y PDF.
import os, sys, tempfile, traceback
sys.path.insert(0, os.environ.get("OWEN_PLUGINS", "/tmp/qt44/plugins"))
HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "fuentes_t.py"), encoding="utf-8") as fh:
    exec(fh.read().split("mod=__import__")[0])
from qgis.PyQt.QtCore import QUrl
from owen.core import i18n
i18n._STATE["lang"] = "es"
ow = __import__("owen").classFactory(iface); ow.initGui()
qu.plugins["owen"] = ow
good, wrong = [], []


def check(name, value):
    (good if value else wrong).append(name)
    if not value:
        print("BAD", name, flush=True)


def run():
    try:
        from owen.core import manual
        from owen.ui import manual_view as MV
        from owen.ui.setup_dialog import SetupDialog
        MV.QDesktopServices.openUrl = staticmethod(lambda url: opened.append(url.toString()) or True)
        opened = []
        # el manual conoce todas las funciones registradas de verdad, con nombre legible
        names = set(ow.get_tools().registry.names())
        told = {t for ch in manual.chapters() for t in ch["tools"]}
        check("todas las funciones registradas: %s" % sorted(names - told), not names - told)
        labels = MV.auto()["labels"]
        check("con nombre legible: %s" % sorted(told - set(labels)), not told - set(labels))

        d = SetupDialog(mw)
        d.show_page("manual")
        view = d.manual
        row = d.nav.currentRow()
        check("página Manual en el menú", d.nav.item(row).text() == "Manual")
        check("con icono", not d.nav.item(row).icon().isNull())
        check("una tarjeta por capítulo", len(view.cards) == len(manual.chapters()))
        check("empieza en los temas", view.stack.currentIndex() == 0)
        for ch in manual.chapters():
            view.cards[ch["id"]].click()
            text = view.text.toPlainText()
            check("abre " + ch["id"], ch["title"] in text and "{{" not in text and "**" not in text)
        view.b_prev.click()
        check("anterior", view.current == manual.chapters()[-2]["id"])
        view.b_home.click()
        check("todos los temas", view.stack.currentIndex() == 0)
        view.open_chapter("02_panel")
        check("la captura se ve", any(w > 100 for w in view.text.widths.values()))

        view.find.setText("captcha")
        view._search()
        check("busca", "Sismos" in view.text.toPlainText())
        view._clicked(QUrl("ir:08_mexico#" + manual.anchor("Sismos (SSN)")))
        check("un resultado abre su capítulo", view.current == "08_mexico")
        view.find.setText("zzzxxy")
        view._search()
        check("avisa si no encuentra", "No encontré" in view.text.toPlainText())
        view.find.setText("<b>")
        view._search()
        view.b_home.click()

        # una petición pasa al chat, sin enviarse y sin borrar un borrador
        dock = ow.main.ensure_dock()
        first, second = "Descarga la carta F14B24", "Abre D:/Datos/á & «x» 100%.gdb"
        view._clicked(QUrl.fromEncoded(manual.request_link(first).encode()))
        check("petición en la caja", dock.input.toPlainText() == first)
        check("no se envió sola", not dock.busy and first not in dock._sent)
        view._clicked(QUrl.fromEncoded(manual.request_link(second).encode()))
        check("la siguiente la sustituye", dock.input.toPlainText() == second)
        dock.input.setPlainText("mi borrador")
        view._clicked(QUrl.fromEncoded(manual.request_link(first).encode()))
        check("respeta un borrador", dock.input.toPlainText() == "mi borrador")
        check("y la deja copiada", app.clipboard().text() == first)
        view._clicked(QUrl("https://github.com/ChuyMap07/owen"))
        check("los enlaces de fuera van al navegador", opened == ["https://github.com/ChuyMap07/owen"])

        # abrir aparte cierra Configuración y sigue en el mismo capítulo
        view.open_chapter("10_mapas")
        view.b_window.click()
        check("abrir aparte", d.manual_after == "10_mapas" and not d.isVisible())
        w = ow.open_manual("10_mapas")
        check("ventana sin bloquear", w.isVisible() and not w.isModal() and w.view.current == "10_mapas")
        w.close()
        check("una sola ventana", ow.open_manual() is w and w.isVisible())
        w.close()
        dock.input.setPlainText("abre el manual de Owen")
        dock._on_send_clicked()
        check("se abre desde el chat", w.isVisible() and not dock.busy)

        out = os.path.join(tempfile.mkdtemp(), "Manual ñ.pdf")
        check("PDF", w.view.save_pdf(out) == out and os.path.getsize(out) > 200000)
        check("PDF en una carpeta que no existe", w.view.save_pdf("/no/existe/x.pdf") == "")

        i18n._STATE["lang"] = "en"
        e = MV.ManualDialog(mw)
        check("en otro idioma avisa que está en español", any(
            "Spanish" in x.text() for x in e.findChildren(MV.QLabel)))
        i18n._STATE["lang"] = "es"
        ow.unload()
        check("al desactivar Owen se cierra", MV._WINDOW["dialog"] is None)
    except Exception:
        traceback.print_exc()
        wrong.append("excepción")
    print("OK %d BAD %d" % (len(good), len(wrong)), flush=True)
    os._exit(1 if wrong else 0)


QTimer.singleShot(300, run)
app.exec()
