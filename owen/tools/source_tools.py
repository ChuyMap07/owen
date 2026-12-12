"""Fuentes de datos: descargar información oficial a la computadora del usuario.

Primera fuente: INEGI (cartas topográficas 1:50 000 en SHP, la edición más reciente). La primera vez se le pregunta
al usuario dónde guardar (por omisión su carpeta Descargas); cada carta llega ya descomprimida en una carpeta con
su clave (p. ej. «Descargas/H13A11») y con un LEEME_Owen.txt con las ligas de INEGI.

La red y la descompresión corren en otro hilo; QGIS sigue respondiendo y «Detener» cancela.
"""

import os
import threading
import time

from .registry import Param, ToolError

RISK_READ = "read"


def ask_download_dir(parent=None, force=False):
    """Carpeta de descargas. La primera vez (o con `force`) le pregunta al usuario; None si cancela."""
    from ..core import settings
    from ..core.i18n import tr
    current = settings.download_dir()
    if current and not force:
        try:                     # la carpeta elegida se borró o es una memoria sin conectar: se vuelve a crear
            os.makedirs(current, exist_ok=True)
            return current
        except OSError:
            pass
    downloads = settings.system_downloads()
    try:
        from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox
        from qgis.utils import iface
    except ImportError:
        return downloads
    parent = parent or (iface.mainWindow() if iface else None)
    box = QMessageBox(parent)
    box.setWindowTitle(tr("Owen · Descargas"))
    box.setIcon(QMessageBox.Icon.Question if hasattr(QMessageBox, "Icon") else QMessageBox.Question)
    box.setText(tr("¿Guardo lo que descargue de las fuentes de datos (INEGI…) en tu carpeta Descargas?"))
    box.setInformativeText(downloads + "\n\n" + tr("Cada carta llega ya descomprimida, en una carpeta con su clave. "
                                                  "Puedes cambiarlo después en Configuración → Fuentes de datos."))
    role = getattr(QMessageBox, "ButtonRole", QMessageBox)
    yes = box.addButton(tr("Sí, en Descargas"), role.AcceptRole)
    other = box.addButton(tr("Elegir otra carpeta…"), role.ActionRole)
    box.addButton(tr("Cancelar"), role.RejectRole)
    box.setDefaultButton(yes)
    (getattr(box, "exec", None) or box.exec_)()
    clicked = box.clickedButton()
    if clicked is yes:
        path = downloads
    elif clicked is other:
        path = QFileDialog.getExistingDirectory(parent, tr("Carpeta para las descargas"), current or downloads)
        if not path:
            return None
    else:
        return None
    path = os.path.normpath(path)
    settings.set_download_dir(path)
    return path


def _in_thread(func):
    """Ejecuta `func()` en otro hilo sin congelar QGIS. Devuelve su resultado o vuelve a lanzar su error."""
    box = {}

    def work():
        try:
            box["value"] = func()
        except BaseException as exc:  # noqa: BLE001 - se vuelve a lanzar en el hilo principal
            box["error"] = exc

    t = threading.Thread(target=work, daemon=True)
    t.start()
    try:
        from qgis.PyQt.QtCore import QCoreApplication
        pump = QCoreApplication.processEvents if QCoreApplication.instance() else None
    except ImportError:
        pump = None
    while t.is_alive():
        if pump:
            pump()
        t.join(0.05)
    if "error" in box:
        raise box["error"]
    return box.get("value")


def _codes_from_layer(qtools, layer, selected_only=True):
    lyr = qtools.resolve_layer(layer, vector=True)
    from ..core import inegi
    names = [f.name() for f in lyr.fields()]
    pref = [n for n in names if n.upper() in ("CLAVE", "CVE_CARTA", "CVE", "CLAVE_CART", "CARTA", "CODIGO")]
    feats = list(lyr.selectedFeatures()) if selected_only and lyr.selectedFeatureCount() else []
    if not feats:
        if lyr.featureCount() > inegi.MAX_CHARTS:
            raise ToolError("Selecciona en «%s» las cartas que quieres (tiene %d) y vuelve a pedirlo."
                            % (lyr.name(), lyr.featureCount()))
        feats = list(lyr.getFeatures())
    codes = []
    for f in feats:
        for n in pref + [n for n in names if n not in pref]:
            c = inegi.valid_code(f[n]) if isinstance(f[n], str) else None
            if c:
                if c not in codes:
                    codes.append(c)
                break
    if not codes:
        raise ToolError("La capa «%s» no tiene un campo con claves de carta (p. ej. CLAVE = H13A11)." % lyr.name())
    return codes


def download_charts(codes, root, qtools=None, notify=None, cancelled=None):
    """Baja varias cartas; devuelve el dict de resultado de la herramienta."""
    from ..core import inegi
    root = os.path.normpath(root)        # «D:/Descargas» → «D:\Descargas» (sin diagonales mezcladas)
    results, errors = [], []
    total = len(codes)
    for i, code in enumerate(codes):
        if cancelled and cancelled():
            break
        base = 100.0 * i / total

        def step(text, frac=0.0, _b=base):
            if notify:
                notify(_b + 100.0 * frac / total, text)

        from ..core.i18n import tr
        step(tr("INEGI: busco %s…") % code)
        try:
            info = _in_thread(lambda c=code: inegi.find_chart(c))
            step((tr("INEGI: bajo %s (%s MB)…") % (code, info["size_mb"])) if info.get("size_mb")
                 else tr("INEGI: bajo %s…") % code, 0.1)

            def prog(got, whole, c=code):
                frac = (got / whole) if whole else 0.5
                step(tr("INEGI: bajo %s… %.1f MB") % (c, got / 1048576.0), 0.1 + 0.8 * min(frac, 1.0))
            out = _in_thread(lambda inf=info: inegi.download_chart(inf, root, progress=prog, cancelled=cancelled))
            results.append(dict(info, **out))
        except inegi.Cancelled:
            break
        except inegi.InegiError as exc:
            errors.append((code, str(exc)))
        except Exception as exc:  # noqa: BLE001
            errors.append((code, "error inesperado: %s" % exc))
    message = inegi.summary(results, errors, root)
    if cancelled and cancelled() and len(results) + len(errors) < total:
        message += "\nDetenido: faltaron %d carta(s)." % (total - len(results) - len(errors))
    if not results and errors and not (cancelled and cancelled()):
        raise ToolError(message)
    return {"message": message, "folder": root,
            "charts": [{"code": r["code"], "title": r["title"], "edition": r["edition"], "folder": r["folder"],
                        "page_url": r["page_url"], "download_url": r["download_url"],
                        "already_downloaded": r.get("already", False), "shapefiles": len(r["shapefiles"])}
                       for r in results],
            "errors": [{"code": c, "error": e} for c, e in errors]}


def load_layers(items, add_field=True):
    """Agrega al mapa las capas de las cartas: grupo «INEGI › <tema>» y cada capa con el nombre de su carta
    («Curvas de nivel H13A11») y un campo virtual «carta» para distinguirlas aunque después se unan."""
    from qgis.core import QgsField, QgsProject, QgsVectorLayer
    from ..core import inegi
    try:
        from qgis.PyQt.QtCore import QMetaType
        string_type = QMetaType.Type.QString
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QVariant
        string_type = QVariant.String
    proj = QgsProject.instance()
    root = proj.layerTreeRoot()
    group = root.findGroup("INEGI") or root.insertGroup(0, "INEGI")
    loaded, bad = [], []
    for it in items:
        name = inegi.layer_name(it, items)
        sub = group.findGroup(it["label"]) or group.addGroup(it["label"])
        old = [l for l in sub.findLayers() if l.name() == name]
        if old:                                   # ya estaba cargada: no se duplica
            loaded.append((old[0].layerId(), name, False))
            continue
        lyr = QgsVectorLayer(it["shp"], name, "ogr")
        if not lyr.isValid():
            bad.append(name)
            continue
        if add_field and lyr.fields().indexOf("carta") < 0:
            try:
                lyr.addExpressionField("'%s'" % it["code"], QgsField("carta", string_type))
            except Exception:  # noqa: BLE001 - el campo es una ayuda, no debe impedir cargar la capa
                pass
        proj.addMapLayer(lyr, False)
        sub.addLayer(lyr)
        loaded.append((lyr.id(), name, True))
    return loaded, bad


def register(qtools):
    reg = qtools.registry

    @reg.tool("download_inegi_charts",
              "Descarga de INEGI cartas topográficas 1:50 000 en SHP (la edición más reciente) a la computadora, ya "
              "descomprimidas, cada una en una carpeta con su clave (p. ej. H13A11) dentro de Descargas. Recibe las "
              "claves o una capa índice con sus cartas seleccionadas. Al final da un resumen con las ligas de INEGI. "
              "Necesita Internet.",
              [Param("codes", "array", "claves de las cartas, p. ej. [\"H13A11\", \"G14C15\"]", required=False),
               Param("layer", "string", "capa índice de cartas (usa sus entidades seleccionadas)", required=False)],
              risk=RISK_READ,
              aliases={"cartas": "codes", "claves": "codes", "carta": "codes", "clave": "codes", "code": "codes",
                       "charts": "codes", "sheets": "codes", "indice": "layer", "index_layer": "layer"})
    def download_inegi_charts(codes=None, layer=None):
        from ..core import inegi
        from . import background
        if isinstance(codes, str):
            codes = inegi.codes_in(codes) or [codes]
        wanted, bad = [], []
        for c in codes or []:
            v = inegi.valid_code(c)
            if v:
                if v not in wanted:
                    wanted.append(v)
            else:
                bad.append(str(c))
        if layer and not wanted:
            wanted = _codes_from_layer(qtools, layer)
        if bad and not wanted:
            raise ToolError("«%s» no parece clave de carta 1:50 000 de INEGI (son como H13A11: letra, dos "
                            "números, letra A-D y dos números)." % ", ".join(bad))
        if not wanted:
            raise ToolError("Dime las claves de las cartas (p. ej. H13A11) o selecciónalas en una capa índice.")
        if len(wanted) > inegi.MAX_CHARTS:
            raise ToolError("Son %d cartas; bájalas de %d en %d como máximo." % (len(wanted), inegi.MAX_CHARTS,
                                                                                inegi.MAX_CHARTS))
        root = ask_download_dir()
        if not root:
            raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
        t0 = time.time()
        out = download_charts(wanted, root, qtools=qtools, notify=background._notify,
                              cancelled=background.cancel_requested)
        if bad:
            out["message"] += "\nIgnoré %s: no tiene forma de clave." % ", ".join(bad)
        out["seconds"] = round(time.time() - t0, 1)
        return out

    def settings_downloads():
        from ..core import settings
        return settings.system_downloads()

    def _charts():
        from ..core import inegi, settings
        root = settings.download_dir()
        root = os.path.normpath(root) if root else root
        return root, inegi.downloaded(root)

    def _codes(codes):
        from ..core import inegi
        if isinstance(codes, str):
            codes = inegi.codes_in(codes) or [codes]
        return [inegi.valid_code(c) or str(c).upper() for c in codes or []]

    @reg.tool("list_inegi_downloads",
              "Cartas de INEGI ya descargadas en la computadora y las capas (temas) que trae cada una: curvas de "
              "nivel, corrientes de agua, caminos, localidades…",
              [Param("codes", "array", "sólo estas claves (si no, todas)", required=False)],
              risk=RISK_READ, aliases={"cartas": "codes", "claves": "codes", "carta": "codes", "code": "codes"})
    def list_inegi_downloads(codes=None):
        from ..core import inegi
        root, charts = _charts()
        want = _codes(codes)
        charts = [c for c in charts if not want or c["code"] in want]
        if not charts:
            raise ToolError("Todavía no hay cartas de INEGI descargadas en «%s». Primero pídeme «descarga las "
                            "cartas …»." % (root or settings_downloads()))
        rows, lines = [], []
        for c in charts:
            labels = []
            for shp in c["shapefiles"]:
                label = inegi.theme_of(inegi.layer_key(shp)[0])[1]
                if label not in labels:
                    labels.append(label)
            rows.append({"code": c["code"], "folder": c["folder"], "themes": labels})
            lines.append("- **%s**: %s" % (c["code"], ", ".join(labels)))
        return {"message": "Cartas de INEGI descargadas en «%s» (%d):\n\n%s" % (root, len(charts), "\n".join(lines)),
                "charts": rows}

    @reg.tool("load_inegi_layers",
              "Carga al mapa capas de las cartas de INEGI YA DESCARGADAS: un tema (curvas de nivel, corrientes de "
              "agua/ríos, caminos, vialidades, localidades, cuerpos de agua, escuelas…) de todas las cartas o de "
              "las claves indicadas. Cada capa lleva el nombre de su carta («Curvas de nivel H13A11»), un campo "
              "«carta» y va en el grupo «INEGI › <tema>». No descarga nada.",
              [Param("what", "string", "qué cargar: tema(s), p. ej. «curvas de nivel» o «ríos y caminos»; "
                                       "«todo» = todas las capas"),
               Param("codes", "array", "claves de las cartas (si no, todas las descargadas)", required=False)],
              risk="view",
              aliases={"tema": "what", "temas": "what", "theme": "what", "themes": "what", "capas": "what",
                       "layers": "what", "que": "what", "layer": "what", "cartas": "codes", "claves": "codes",
                       "carta": "codes", "code": "codes", "charts": "codes"})
    def load_inegi_layers(what, codes=None):
        from ..core import inegi
        root, charts = _charts()
        if not charts:
            raise ToolError("Todavía no hay cartas de INEGI descargadas en «%s». Primero pídeme «descarga las "
                            "cartas …»." % (root or settings_downloads()))
        want = _codes(codes)
        unknown = [c for c in want if c not in [x["code"] for x in charts]]
        if want and len(unknown) == len(want):
            raise ToolError("No tengo descargadas %s. Descargadas: %s. ¿Las descargo?" % (
                ", ".join(unknown), ", ".join(c["code"] for c in charts)))
        found, missing, wanted = inegi.layers_for(charts, what, want or None)
        if not found:
            raise ToolError("No encontré «%s» en las cartas descargadas (%s)." % (
                what, ", ".join(c["code"] for c in charts if not want or c["code"] in want)))
        loaded, bad = load_layers(found)
        new = [lid for lid, _n, fresh in loaded if fresh]
        if new:
            from qgis.core import QgsProject
            qtools._push_undo("capas de INEGI", lambda ids=list(new): QgsProject.instance().removeMapLayers(ids))
        labels = []
        for it in found:
            if it["label"] not in labels:
                labels.append(it["label"])
        names = [n for _lid, n, _f in loaded]
        msg = "Cargué %d capa(s) en el grupo «INEGI»: %s." % (len(names), ", ".join("«%s»" % n for n in names))
        if len(new) < len(loaded):
            msg += " %d ya estaban en el mapa." % (len(loaded) - len(new))
        if missing:
            msg += " Sin %s: %s." % (" ni ".join(l.lower() for l in labels), ", ".join(missing))
        if unknown:
            msg += " No están descargadas: %s." % ", ".join(unknown)
        if bad:
            msg += " QGIS no pudo abrir: %s." % ", ".join(bad)
        return {"message": msg, "layers": new, "loaded": names}

