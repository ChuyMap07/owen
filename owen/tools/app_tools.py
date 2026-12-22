"""Usar las opciones que los complementos activos exponen a QGIS.

Owen lee solo los menús y barras de herramientas de QGIS (los de complementos incluidos), lanza la entrada que
pidas, lee la ventana que se abrió (campos, listas, casillas, pestañas) y la llena; tú revisas y presionas
Aceptar. Con `describe_plugin` también lee la descripción, los algoritmos de Processing y las funciones de Python
de un complemento (para el modo Código). Los algoritmos de Processing de los complementos ya se usan con las
herramientas de Processing de siempre.
"""

import inspect
import re
import sys
import time

from ..core.text import normalize, similarity
from .registry import Param, ToolError

RISK_READ, RISK_VIEW, RISK_EDIT = "read", "view", "edit"
SEP = " › "
_LAST = {"before": set(), "docks": set(), "path": None, "time": 0.0}
_FIELDS = {}          # nombre del campo -> widget (de la última ventana leída)
_WINDOW = {"w": None}
SKIP_MENUS = {"owen"}  # no se lanza a sí mismo


def _clean(text):
    t = (text or "").replace("&&", "\x00").replace("&", "").replace("\x00", "&")
    return re.sub(r"\s+", " ", t.replace("…", "").replace("...", "")).strip()


# ============================================================ complementos y sus acciones
def plugin_names():
    """{clave del complemento: nombre visible} de los complementos de Python activos."""
    try:
        from qgis.utils import active_plugins, pluginMetadata
    except ImportError:
        return {}
    out = {}
    for key in active_plugins:
        try:
            name = pluginMetadata(key, "name")
        except Exception:  # noqa: BLE001
            name = None
        out[key] = name if name and "__error__" not in str(name) else key
    return out


def _actions_of_plugins():
    """id(QAction) -> clave del complemento, buscando las acciones que cada complemento guarda en sí mismo."""
    try:
        from qgis.PyQt.QtWidgets import QAction
    except ImportError:
        from qgis.PyQt.QtGui import QAction
    try:
        from qgis.utils import plugins
    except ImportError:
        return {}
    owner = {}

    def visit(value, key, depth=0):
        if isinstance(value, QAction):
            owner.setdefault(id(value), key)
        elif depth < 2 and isinstance(value, (list, tuple, set)):
            for v in value:
                visit(v, key, depth + 1)
        elif depth < 2 and isinstance(value, dict):
            for v in value.values():
                visit(v, key, depth + 1)
    for key, obj in list(plugins.items()):
        try:
            for value in vars(obj).values():
                visit(value, key)
        except TypeError:
            continue
    return owner


def collect_actions():
    """[{ruta, texto, complemento, atajo, activa, accion}] de menús y barras de herramientas de QGIS."""
    from qgis.PyQt.QtWidgets import QToolBar
    from qgis.utils import iface
    if iface is None:
        return []
    mw = iface.mainWindow()
    names = plugin_names()
    owner = _actions_of_plugins()
    by_name = {}
    for k, name in names.items():
        for label in (normalize(k), normalize(name)):
            by_name.setdefault(label, set()).add(k)
    seen, out = set(), []

    def plugin_for(act, path):
        key = owner.get(id(act))
        if key is None:
            for part in path[1:3]:
                matches = by_name.get(normalize(part), set())
                if len(matches) == 1:
                    key = next(iter(matches))
                    break
        return key

    def add(act, path, where):
        if id(act) in seen or not path[-1]:
            return
        if any(normalize(p) in SKIP_MENUS for p in path):
            return
        seen.add(id(act))
        key = plugin_for(act, path)
        out.append({"ruta": SEP.join(path), "texto": path[-1], "complemento": names.get(key), "clave": key,
                    "atajo": act.shortcut().toString() or None, "activa": act.isEnabled(), "donde": where,
                    "accion": act})

    def walk(menu, path, depth=0):
        if depth > 6:
            return
        for act in menu.actions():
            if act.isSeparator():
                continue
            text = _clean(act.text())
            sub = act.menu()
            if sub is not None:
                walk(sub, path + [text], depth + 1)
            elif text:
                add(act, path + [text], "menú")
    for top in mw.menuBar().actions():
        if top.menu() is not None:
            walk(top.menu(), [_clean(top.text())])
    for tb in mw.findChildren(QToolBar):
        title = _clean(tb.windowTitle()) or tb.objectName()
        for act in tb.actions():
            if act.isSeparator():
                continue
            text = _clean(act.text()) or _clean(act.toolTip())
            menu = act.menu() or _button_menu(tb, act)
            if menu is not None:
                walk(menu, [title, text or title])
            elif text:
                add(act, [title, text], "barra")
    return out


def _button_menu(toolbar, act):
    """Menú de un botón desplegable puesto en la barra con addWidget (p. ej. Índices INEGI): su acción no tiene
    menu(), pero el QToolButton sí. Sin esto, las opciones de esos complementos no se encontraban."""
    try:
        from qgis.PyQt.QtWidgets import QToolButton
        w = toolbar.widgetForAction(act)
        if isinstance(w, QToolButton) and w.menu() is not None:
            return w.menu()
        if w is not None:
            for b in w.findChildren(QToolButton):
                if b.menu() is not None:
                    return b.menu()
    except Exception:  # noqa: BLE001
        pass
    return None


_VERBS = re.compile(r"^(?:cargar?|carga|abrir?|abre|agregar?|agrega|anadir|anade|anade|mostrar?|muestra|ejecutar?|"
                    r"ejecuta|lanzar?|lanza|load|open|add|show|run|carregar|abrir|adicionar|charger|ouvrir|"
                    r"ajouter)\s+(?:el |la |los |las |the |o |a |os |as |le |les |l )?(?:capa |layer |couche )?(?:de )?")


def plugin_actions(plugin, actions=None):
    """Entradas de menú del complemento `plugin` (por nombre visible o clave, tolerante a faltas)."""
    actions = collect_actions() if actions is None else actions
    p = normalize(plugin)
    p = re.sub(r"^(?:el |la )?(?:complemento|plugin)s? (?:de |del )?", "", p).strip()
    if not p:
        return []
    out = [a for a in actions if a["complemento"] and (p in normalize(a["complemento"]) or
                                                      similarity(p, a["complemento"]) > 0.8)]
    return out


def _is_generic_open(action, plugin):
    a = normalize(action or "")
    a = re.sub(r"^(?:abrir?|abre|lanzar?|lanza|iniciar?|inicia|open|launch|start|ouvrir)\s*", "", a)
    a = re.sub(r"^(?:el |la |the |o |le )?(?:complemento|plugin)?\s*(?:de |del |of )?", "", a).strip()
    p = normalize(plugin or "")
    return not a or a in p or p in a


def find_action(query, actions=None):
    """La acción que mejor coincide con `query` (ruta completa o parte de ella): (acción, puntuación)."""
    actions = collect_actions() if actions is None else actions
    best, score = _find_action(query, actions)
    stripped = _VERBS.sub("", normalize(query)).strip()
    if score < 0.9 and stripped and stripped != normalize(query):   # «cargar zonas utm» → «zonas utm»
        b2, s2 = _find_action(stripped, actions)
        if s2 > score:
            best, score = b2, s2
    return best, score


def _find_action(query, actions):
    q = normalize(query).replace(">", "›")
    best, score = None, 0.0
    for a in actions:
        ruta = normalize(a["ruta"])
        if q == ruta:
            return a, 1.0
        parts = [p.strip() for p in q.split("›") if p.strip()]
        if parts and all(p in ruta for p in parts):
            s = 0.9 + 0.05 * (normalize(a["texto"]) == parts[-1])
        else:
            s = max(similarity(q, a["texto"]), similarity(q, ruta) * 0.95,
                    similarity(q, "%s %s" % (a["complemento"] or "", a["texto"])))
        if s > score:
            best, score = a, s
    return best, score


_BASE_KEYWORDS = []
_NOT_KEYWORDS = {"owen", "copiloto", "processing", "grass provider", "grassprovider", "grass"}


def update_keywords():
    """El enrutador reconoce los nombres de los complementos instalados («abre QuickMapServices»)."""
    from ..core import router
    if not _BASE_KEYWORDS:
        _BASE_KEYWORDS.extend(router.KEYWORDS.get("menus", []))
    extra = {normalize(n) for n in plugin_names().values() if n and len(n) > 4}
    router.KEYWORDS["menus"] = sorted(set(_BASE_KEYWORDS) | {e for e in extra if e not in _NOT_KEYWORDS})


# ============================================================ leer y llenar ventanas
def _visible_windows():
    from qgis.PyQt.QtWidgets import QApplication
    return {id(w): w for w in QApplication.topLevelWidgets() if w.isVisible()}


def _visible_docks():
    from qgis.PyQt.QtWidgets import QDockWidget
    from qgis.utils import iface
    return {id(d): d for d in iface.mainWindow().findChildren(QDockWidget) if d.isVisible()}


def _target_window():
    from qgis.PyQt.QtWidgets import QApplication
    from qgis.utils import iface
    w = QApplication.activeModalWidget()
    if w is not None:
        return w
    mw = iface.mainWindow()
    new = [w for k, w in _visible_windows().items() if k not in _LAST["before"] and w is not mw]
    if new:
        return new[-1]
    docks = [d for k, d in _visible_docks().items() if k not in _LAST["docks"]]
    if docks:
        return docks[-1]
    w = _WINDOW.get("w")
    try:
        if w is not None and w.isVisible():
            return w
    except RuntimeError:
        pass
    w = QApplication.activeWindow()
    if w is not None and w is not mw:
        return w
    return None


def _title(w):
    return _clean(w.windowTitle()) or w.objectName() or type(w).__name__


def _label_map(root):
    """id(widget) -> texto de su etiqueta (QFormLayout, buddy de QLabel o la etiqueta de la izquierda)."""
    from qgis.PyQt.QtWidgets import QFormLayout, QLabel
    labels = {}
    for form in root.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            li = form.itemAt(row, _role(QFormLayout, "LabelRole"))
            fi = form.itemAt(row, _role(QFormLayout, "FieldRole"))
            if li and fi and li.widget() is not None and fi.widget() is not None:
                labels[id(fi.widget())] = _clean(getattr(li.widget(), "text", lambda: "")())
    lab_widgets = [l for l in root.findChildren(QLabel) if l.isVisibleTo(root) and _clean(l.text())]
    for lab in lab_widgets:
        if lab.buddy() is not None:
            labels.setdefault(id(lab.buddy()), _clean(lab.text()))
    return labels, lab_widgets


def _role(cls, name):
    v = getattr(cls, name, None)
    return v if v is not None else getattr(cls.ItemRole, name)


def _near_label(widget, root, lab_widgets):
    """Etiqueta en la misma fila a la izquierda, o justo arriba."""
    try:
        p = widget.mapTo(root, widget.rect().topLeft())
    except Exception:  # noqa: BLE001
        return None
    best, dist = None, 1e9
    for lab in lab_widgets:
        q = lab.mapTo(root, lab.rect().topLeft())
        dy = abs((q.y() + lab.height() / 2) - (p.y() + widget.height() / 2))
        if dy < max(12, widget.height() / 2) and q.x() + lab.width() <= p.x() + 8:
            d = p.x() - (q.x() + lab.width())
        elif 0 <= p.y() - (q.y() + lab.height()) < 30 and abs(q.x() - p.x()) < 60:
            d = 200 + p.y() - q.y()
        else:
            continue
        if d < dist:
            best, dist = lab, d
    return _clean(best.text()).rstrip(":") if best is not None and dist < 400 else None


def _kind(w):
    from qgis.PyQt import QtWidgets as W
    names = [c.__name__ for c in type(w).__mro__]
    if "QgsFileWidget" in names:
        return "archivo"
    if "QgsProjectionSelectionWidget" in names:
        return "src"
    if "QgsMapLayerComboBox" in names:
        return "capa"
    if "QgsFieldComboBox" in names:
        return "campo"
    if isinstance(w, W.QComboBox):
        return "lista"
    if isinstance(w, (W.QSpinBox, W.QDoubleSpinBox)):
        return "numero"
    if isinstance(w, W.QCheckBox):
        return "casilla"
    if isinstance(w, W.QRadioButton):
        return "opcion"
    if isinstance(w, W.QLineEdit):
        return "texto"
    if isinstance(w, (W.QPlainTextEdit, W.QTextEdit)):
        return "texto_largo"
    if isinstance(w, W.QAbstractSlider) and not isinstance(w, W.QScrollBar):
        return "deslizador"
    if isinstance(w, W.QTabWidget):
        return "pestanas"
    if isinstance(w, W.QGroupBox) and w.isCheckable():
        return "grupo"
    return None


def _inside_compound(w, root):
    """Un QLineEdit que es parte de una lista, un número o un selector de archivo no es un campo aparte."""
    from qgis.PyQt import QtWidgets as W
    p = w.parent()
    while p is not None and p is not root:
        names = [c.__name__ for c in type(p).__mro__]
        if isinstance(p, (W.QComboBox, W.QAbstractSpinBox)) or "QgsFileWidget" in names or \
                "QgsProjectionSelectionWidget" in names:
            return True
        p = p.parent()
    return False


def _value(w, kind):
    try:
        if kind == "archivo":
            return w.filePath()
        if kind == "src":
            return w.crs().authid()
        if kind == "capa":
            lyr = w.currentLayer()
            return lyr.name() if lyr else None
        if kind in ("lista", "campo"):
            return w.currentText()
        if kind == "numero":
            return w.value()
        if kind in ("casilla", "opcion", "grupo"):
            return w.isChecked()
        if kind == "texto":
            return w.text()
        if kind == "texto_largo":
            return w.toPlainText()[:200]
        if kind == "deslizador":
            return w.value()
        if kind == "pestanas":
            return w.tabText(w.currentIndex())
    except Exception:  # noqa: BLE001
        return None
    return None


def read_fields(root):
    from qgis.PyQt.QtWidgets import QAbstractButton, QDialogButtonBox, QLineEdit, QPushButton, QWidget
    _FIELDS.clear()
    if root.window().property("owenPrivate"):
        raise ToolError("Esta ventana contiene datos privados y no admite automatización.")
    labels, lab_widgets = _label_map(root)
    fields, used = [], {}
    for w in root.findChildren(QWidget):
        if w.window().property("owenPrivate") or (isinstance(w, QLineEdit) and
                w.echoMode() != getattr(QLineEdit, "EchoMode", QLineEdit).Normal):
            continue
        kind = _kind(w)
        if kind is None or not w.isVisibleTo(root) or (kind == "texto" and _inside_compound(w, root)):
            continue
        if kind in ("casilla", "opcion"):
            name = _clean(w.text())
        elif kind == "grupo":
            name = _clean(w.title())
        else:
            name = labels.get(id(w)) or _near_label(w, root, lab_widgets)
            if not name and kind == "texto":
                name = _clean(w.placeholderText())
            if not name:
                name = _clean(w.toolTip())[:40] or w.objectName() or kind
        name = name.rstrip(":").strip() or kind
        n = used.get(name, 0) + 1
        used[name] = n
        key = name if n == 1 else "%s #%d" % (name, n)
        info = {"campo": key, "tipo": kind, "valor": _value(w, kind), "activo": w.isEnabled()}
        if kind in ("lista", "campo", "capa"):
            info["opciones"] = [w.itemText(i) for i in range(min(w.count(), 30))]
        if kind == "numero":
            info["rango"] = [w.minimum(), w.maximum()]
        if kind == "pestanas":
            info["opciones"] = [w.tabText(i) for i in range(w.count())]
        fields.append(info)
        _FIELDS[key] = (w, kind)
    buttons = []
    for b in root.findChildren(QAbstractButton):
        if isinstance(b, QPushButton) and b.isVisibleTo(root) and _clean(b.text()):
            buttons.append(_clean(b.text()))
    for box in root.findChildren(QDialogButtonBox):
        for b in box.buttons():
            t = _clean(b.text())
            if t and t not in buttons:
                buttons.append(t)
    return fields, buttons


def _bool(v):
    if isinstance(v, bool):
        return v
    return normalize(str(v)) in ("1", "si", "true", "verdadero", "activar", "activo", "marcar", "yes", "on", "x")


def _set(w, kind, value):
    from qgis.core import QgsCoordinateReferenceSystem, QgsProject
    if kind == "archivo":
        w.setFilePath(str(value))
    elif kind == "src":
        crs = QgsCoordinateReferenceSystem(str(value))
        if not crs.isValid():
            raise ToolError("SRC no válido: %s" % value)
        w.setCrs(crs)
    elif kind == "capa":
        lyr = QgsProject.instance().mapLayer(str(value))
        if lyr is None:
            cands = [l for l in QgsProject.instance().mapLayers().values()
                     if normalize(l.name()) == normalize(str(value))]
            lyr = cands[0] if cands else None
        if lyr is None:
            idx = _best_item(w, value)
            w.setCurrentIndex(idx)
        else:
            w.setLayer(lyr)
    elif kind in ("lista", "campo"):
        if kind == "campo" and w.findText(str(value)) >= 0:
            w.setField(str(value))
        else:
            idx = _best_item(w, value)
            if idx < 0 and w.isEditable():
                w.setEditText(str(value))
            else:
                w.setCurrentIndex(idx)
    elif kind == "numero":
        v = float(value)
        if v < w.minimum() or v > w.maximum():
            raise ToolError("%s está fuera del rango (%g a %g)." % (value, w.minimum(), w.maximum()))
        w.setValue(v if hasattr(w, "decimals") else int(round(v)))
    elif kind in ("casilla", "opcion", "grupo"):
        w.setChecked(_bool(value))
    elif kind == "texto":
        w.setText(str(value))
    elif kind == "texto_largo":
        w.setPlainText(str(value))
    elif kind == "deslizador":
        w.setValue(int(float(value)))
    elif kind == "pestanas":
        idx = _best_tab(w, value)
        w.setCurrentIndex(idx)


def _best_item(combo, value):
    target = normalize(str(value))
    best, score = -1, 0.0
    for i in range(combo.count()):
        s = similarity(target, combo.itemText(i))
        if normalize(combo.itemText(i)) == target:
            return i
        if s > score:
            best, score = i, s
    if score < 0.6:
        raise ToolError("«%s» no está en la lista. Opciones: %s" % (
            value, ", ".join(combo.itemText(i) for i in range(min(combo.count(), 15)))))
    return best


def _best_tab(tabs, value):
    for i in range(tabs.count()):
        if normalize(tabs.tabText(i)) == normalize(str(value)):
            return i
    scores = [similarity(str(value), tabs.tabText(i)) for i in range(tabs.count())]
    if not scores or max(scores) < 0.6:
        raise ToolError("No hay una pestaña «%s»." % value)
    return scores.index(max(scores))


def _field_for(name):
    if name in _FIELDS:
        return _FIELDS[name]
    n = normalize(name)
    for k, v in _FIELDS.items():
        if normalize(k) == n:
            return v
    scored = sorted(((similarity(name, k), k) for k in _FIELDS), reverse=True)
    if scored and scored[0][0] >= 0.7:
        return _FIELDS[scored[0][1]]
    return None


# ============================================================ información de un complemento (modo Código)
def plugin_info(key, max_items=40):
    from qgis.core import QgsApplication
    from qgis.utils import plugins, pluginMetadata
    meta = {}
    for field in ("name", "version", "description", "about", "homepage", "author"):
        try:
            v = pluginMetadata(key, field)
            if v and "__error__" not in str(v):
                meta[field] = str(v)[:600]
        except Exception:  # noqa: BLE001
            pass
    algs = []
    for alg in QgsApplication.processingRegistry().algorithms():
        mod = type(alg).__module__ or ""
        prov = alg.provider()
        if mod.split(".")[0] == key or (prov and normalize(meta.get("name", key)) in normalize(prov.name())):
            algs.append({"id": alg.id(), "nombre": alg.displayName()})
    api = []
    obj = plugins.get(key)
    if obj is not None:
        for name, member in inspect.getmembers(type(obj), inspect.isfunction):
            if name.startswith("_") or name in ("initGui", "unload"):
                continue
            try:
                ps = list(inspect.signature(member).parameters.values())[1:]   # sin self
                sig = "(%s)" % ", ".join(str(x) for x in ps)
            except (TypeError, ValueError):
                sig = "(…)"
            doc = (inspect.getdoc(member) or "").split("\n")[0][:120]
            api.append("plugins['%s'].%s%s%s" % (key, name, sig, ("  # " + doc) if doc else ""))
    mod = sys.modules.get(key)
    if mod is not None:
        for sub in sorted(m for m in sys.modules if m.startswith(key + ".") and m.count(".") <= 2):
            module = sys.modules.get(sub)
            for name, member in inspect.getmembers(module, lambda x: inspect.isfunction(x) or inspect.isclass(x)):
                if name.startswith("_") or getattr(member, "__module__", "") != sub:
                    continue
                try:
                    sig = str(inspect.signature(member))
                except (TypeError, ValueError):
                    sig = ""
                doc = (inspect.getdoc(member) or "").split("\n")[0][:100]
                api.append("%s.%s%s%s" % (sub, name, sig, ("  # " + doc) if doc else ""))
                if len(api) >= max_items:
                    break
            if len(api) >= max_items:
                break
    return meta, algs[:40], api[:max_items]


# ============================================================ herramientas
def register(qtools):
    from . import plugin_catalog
    plugin_catalog.register(qtools)
    reg = qtools.registry

    @reg.tool("list_app_actions",
              "Lista las entradas de los menús y barras de herramientas de QGIS, incluidas las de TODOS los "
              "complementos instalados (no necesitan estar adaptados a Owen). Filtra por texto o complemento.",
              [Param("contains", "string", "texto a buscar en el nombre o la ruta del menú", required=False),
               Param("plugin", "string", "nombre del complemento", required=False),
               Param("limit", "integer", "máximo de resultados", required=False, default=30)],
              risk=RISK_READ, aliases={"text": "contains", "query": "contains", "complemento": "plugin"})
    def list_app_actions(contains=None, plugin=None, limit=30):
        acts = collect_actions()
        if plugin:
            p = normalize(plugin)
            acts = [a for a in acts if a["complemento"] and (p in normalize(a["complemento"]) or
                                                            similarity(p, a["complemento"]) > 0.8)]
        if contains:
            c = normalize(contains)
            exact = [a for a in acts if c in normalize(a["ruta"])]
            acts = exact or sorted((a for a in acts if similarity(c, a["texto"]) > 0.6),
                                   key=lambda a: -similarity(c, a["texto"]))
        if not contains and not plugin:
            counts = {}
            for a in acts:
                if a["complemento"]:
                    counts[a["complemento"]] = counts.get(a["complemento"], 0) + 1
            return {"message": "%d entradas de menú; %d complementos con menú propio." % (len(acts), len(counts)),
                    "complementos": [{"complemento": k, "entradas": v} for k, v in sorted(counts.items())]}
        rows = [{k: a[k] for k in ("ruta", "complemento", "atajo", "activa")} for a in acts[:int(limit or 30)]]
        return {"message": "%d entrada(s)%s." % (len(acts), "" if len(acts) <= len(rows) else
                                                 " (muestro %d)" % len(rows)), "acciones": rows}

    @reg.tool("run_app_action",
              "Lanza una entrada de menú o botón de QGIS o de CUALQUIER complemento instalado (abre su ventana o "
              "ejecuta su acción), por su ruta o su nombre. Úsala para complementos que no tienen herramienta "
              "propia en Owen. Después, read_open_window lee la ventana que se abrió.",
              [Param("action", "string", "ruta del menú (p. ej. «Web › QuickMapServices › Settings») o nombre"),
               Param("plugin", "string", "complemento donde buscar la opción (opcional)", required=False)],
              risk=RISK_EDIT, aliases={"ruta": "action", "name": "action", "menu": "action", "path": "action",
                                       "opcion": "action", "complemento": "plugin", "accion": "action"})
    def run_app_action(action, plugin=None):
        from qgis.PyQt.QtCore import QTimer
        acts = collect_actions()
        if plugin:
            mine = [a for a in acts if normalize(plugin) in (
                normalize(a.get("clave")), normalize(a.get("complemento")))]
            if not mine or len({a.get("clave") or a["complemento"] for a in mine}) != 1:
                raise ToolError("Indica la clave exacta de un complemento activo con menú propio.")
            query = normalize(action).replace(">", "›")
            acts = [a for a in mine if query == normalize(a["ruta"])]
            if not acts and _is_generic_open(action, plugin) and "›" not in query:
                opts = list(dict.fromkeys(a["texto"] for a in mine))
                return {"message": "El complemento %s está listo. Opciones: %s." % (
                    mine[0]["complemento"], "; ".join(opts[:12])),
                    "complemento": mine[0]["complemento"], "opciones": opts[:30]}
            acts = acts or [a for a in mine if query == normalize(a["texto"])]
            if len(acts) != 1:
                raise ToolError("Indica una opción única del complemento por su ruta completa.")
            action = acts[0]["ruta"]
        elif "›" in action or ">" in action:
            acts = [a for a in acts if normalize(a["ruta"]) == normalize(action).replace(">", "›")]
            if len(acts) != 1:
                raise ToolError("La ruta ya no está disponible o tiene varias coincidencias.")
        found, score = find_action(action, acts)
        if found is None or score < 0.72:
            close = sorted(acts, key=lambda a: -similarity(action, a["texto"]))[:5]
            raise ToolError("No encontré «%s» en los menús. Parecidas: %s" % (
                action, "; ".join(a["ruta"] for a in close) or "ninguna"))
        if not found["activa"]:
            raise ToolError("«%s» está desactivada ahora (puede requerir una capa seleccionada o en edición)."
                            % found["ruta"])
        _LAST.update(before=set(_visible_windows()), docks=set(_visible_docks()), path=found["ruta"],
                     time=time.time())
        _WINDOW["w"] = None
        act = found["accion"]
        # Diferido: si abre una ventana modal, Owen no se queda esperando a que la cierres.
        QTimer.singleShot(0, act.trigger)
        return {"message": "Lancé «%s»%s." % (found["ruta"], " (complemento %s)" % found["complemento"]
                                              if found["complemento"] else ""),
                "ruta": found["ruta"], "complemento": found["complemento"]}

    @reg.tool("read_open_window",
              "Lee la ventana o panel que se abrió (por ejemplo, el de un complemento lanzado con run_app_action): "
              "su título, campos con su tipo y valor actual, opciones de las listas, pestañas y botones.",
              [Param("window", "string", "título de la ventana (opcional; por defecto la última que se abrió)",
                     required=False)],
              risk=RISK_READ, aliases={"title": "window", "ventana": "window"})
    def read_open_window(window=None):
        from qgis.PyQt.QtWidgets import QApplication
        QApplication.processEvents()
        w = None
        if window:
            cands = list(_visible_windows().values()) + list(_visible_docks().values())
            scored = sorted(cands, key=lambda x: -similarity(window, _title(x)))
            if scored and similarity(window, _title(scored[0])) >= 0.6:
                w = scored[0]
        w = w or _target_window()
        if w is None:
            raise ToolError("No veo ninguna ventana abierta. Si la acción tarda, espera un momento y vuelve a "
                            "intentarlo.")
        _WINDOW["w"] = w
        fields, buttons = read_fields(w)
        return {"message": "Ventana «%s»: %d campo(s)." % (_title(w), len(fields)), "ventana": _title(w),
                "campos": fields[:60], "botones": buttons[:15]}

    @reg.tool("fill_open_window",
              "Llena campos de la ventana abierta (la que leyó read_open_window): textos, números, listas, capas, "
              "campos, archivos, SRC, casillas y pestañas. NO presiona Aceptar/Ejecutar: el usuario revisa y lo "
              "presiona.",
              [Param("values", "object", "{nombre del campo: valor}, con los nombres que dio read_open_window"),
               Param("tab", "string", "pestaña que se debe mostrar (opcional)", required=False)],
              risk=RISK_VIEW, aliases={"campos": "values", "fields": "values", "valores": "values",
                                       "pestana": "tab"})
    def fill_open_window(values, tab=None):
        w = _WINDOW.get("w")
        try:
            alive = w is not None and w.isVisible()
        except RuntimeError:
            alive = False
        if not alive:
            w = _target_window()
            if w is None:
                raise ToolError("No hay una ventana abierta para llenar.")
            read_fields(w)
            _WINDOW["w"] = w
        elif not _FIELDS:
            read_fields(w)
        done, failed = [], []
        if tab:
            tabs = [v for v in _FIELDS.values() if v[1] == "pestanas"]
            if tabs:
                try:
                    _set(tabs[0][0], "pestanas", tab)
                    read_fields(w)
                    done.append("pestaña «%s»" % tab)
                except ToolError as exc:
                    failed.append(str(exc))
        for name, value in (values or {}).items():
            f = _field_for(name)
            if f is None:
                failed.append("no hay un campo «%s»" % name)
                continue
            widget, kind = f
            if not widget.isEnabled():
                failed.append("«%s» está desactivado" % name)
                continue
            try:
                _set(widget, kind, value)
                done.append("%s = %s" % (name, value))
            except (ToolError, ValueError, TypeError) as exc:
                failed.append("%s: %s" % (name, exc))
        if not done and failed:
            raise ToolError("; ".join(failed))
        msg = "Llené %d campo(s) en «%s»: %s." % (len(done), _title(w), "; ".join(done))
        if failed:
            msg += " No pude: %s." % "; ".join(failed)
        msg += " Revisa y presiona tú el botón para ejecutar (Aceptar, Ejecutar…) cuando esté bien."
        return {"message": msg, "llenados": done, "fallidos": failed}

    @reg.tool("describe_plugin",
              "Describe un complemento instalado: para qué sirve, sus entradas de menú, sus algoritmos de "
              "Processing y sus funciones de Python públicas (para escribir código que lo use).",
              [Param("plugin", "string", "nombre del complemento")],
              risk=RISK_READ, aliases={"name": "plugin", "complemento": "plugin"})
    def describe_plugin(plugin):
        names = plugin_names()
        key = None
        p = normalize(plugin)
        for k, n in names.items():
            if p in (normalize(k), normalize(n)):
                key = k
                break
        if key is None:
            scored = sorted(names.items(), key=lambda kv: -max(similarity(plugin, kv[0]), similarity(plugin, kv[1])))
            if scored and max(similarity(plugin, scored[0][0]), similarity(plugin, scored[0][1])) >= 0.6:
                key = scored[0][0]
        if key is None:
            raise ToolError("No hay un complemento activo llamado «%s». Activos: %s" % (
                plugin, ", ".join(sorted(names.values()))[:600]))
        meta, algs, api = plugin_info(key)
        menu = [a["ruta"] for a in collect_actions() if a["complemento"] == names.get(key, key)][:20]
        return {"message": "Complemento «%s» %s." % (meta.get("name", key), meta.get("version", "")),
                "descripcion": meta.get("description"), "acerca_de": meta.get("about"), "menus": menu,
                "algoritmos": algs, "python": api, "clave": key}
