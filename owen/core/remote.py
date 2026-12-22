"""Autorización de un plan de Telegram. El riesgo declarado por la herramienta no basta."""
from dataclasses import dataclass
import hmac
import math
import os
import re
import secrets
import unicodedata

from .i18n import tr
from .remote_flow import LIMIT, RESULT
from .schema import Step
from .text import normalize

READ = {"list_layers", "inspect_layer", "count_features", "find_features", "field_statistics"}
APPROVE = {"buffer_layer", "set_layer_color", "set_layer_visibility", "export_layer"}
DENIED = "Esta operación requiere revisión en el escritorio. No se ejecutó el plan."
STALE = "La propuesta caducó o cambiaron los datos. Envía una petición nueva."
BLOCKED = "Owen respondió en QGIS. El envío de ese texto al teléfono está restringido."
SECRET = re.compile(r"(?:https?://|file:|www\.|[a-z]:[\\/]|\\\\|/(?:home|users|tmp|var|etc)/|"
                    r"\b(?:password|passwd|token|api[_ -]?key|bearer|secret|contraseña|clave)\b|"
                    r"[0-9]{5,}:[\w-]{20,}|[A-Za-z0-9_-]{36,}|/aprobar\b)", re.I)


def safe_text(value, limit=120):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or SECRET.search(value):
        raise ValueError
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") for c in value):
        raise ValueError
    return value


def answer(text, share):
    if share:
        try:
            return safe_text(" ".join(text.splitlines()), 1500)
        except (AttributeError, ValueError):
            pass
    return tr(BLOCKED)


def _check(condition):
    if not condition:
        raise ValueError


def _binding(layer):
    from .result_review import _local
    from ..tools.version_tools import columns
    _check(layer.isValid() and _local(layer) and not layer.isEditable() and not layer.subsetString())
    fields = columns(layer)
    _check(len(fields) == len(layer.fields()))
    return (layer.id(), layer.name(), layer.source(), layer.featureCount(), layer.crs().toWkt(),
            tuple(fields.items()))


def _resolve(tools, ref):
    layer = tools.resolve_layer(ref, vector=True)
    # Una coincidencia aproximada o ambigua sólo se puede decidir en el escritorio.
    if ref != layer.id() and normalize(ref) not in tools.ACTIVE_REFS + tools.LAST_REFS:
        same = [l for l in tools.project.mapLayers().values() if normalize(l.name()) == normalize(ref)]
        _check(len(same) == 1 and same[0].id() == layer.id())
    return layer


@dataclass
class Action:
    step: Step
    layer: object
    stamp: tuple
    preview: str
    pending: bool = False

    def valid(self, tools):
        if self.layer is not None and (tools.project.mapLayer(self.step.args["layer"]) is not self.layer
                                       or _binding(self.layer) != self.stamp):
            return False
        if self.step.tool == "export_layer":
            path = self.step.args["path"]
            return os.path.realpath(path) == path and not os.path.lexists(path) and os.path.isdir(os.path.dirname(path))
        return True


def prepare(tools, step, folder, linked=False):
    name = step.tool
    _check(name in READ | APPROVE)
    args = {k: v for k, v in tools.registry.get(name).validate(step.args).items() if v is not None}
    if name == "list_layers":
        return Action(Step(name, {}), None, (), tr("Listar capas"))
    _check(args.get("layer") and not args.get("expression") and not args.get("only_selected") and not args.get("values"))
    if linked:
        _check(name in ("inspect_layer", "count_features", "set_layer_color", "export_layer")
               and not args.get("field"))
        layer, stamp, title = None, (), tr("Resultado del buffer")
    else:
        layer = _resolve(tools, args["layer"])
        stamp = _binding(layer)
        args["layer"] = layer.id()
        title = safe_text(layer.name(), 80)
        _check(0 <= layer.featureCount() <= 250000)
    if args.get("field"):
        field = safe_text(args["field"], 80)
        names = layer.fields().names()
        if field not in names:
            matches = [n for n in names if normalize(n) == normalize(field)]
            _check(len(matches) == 1)
            args["field"] = safe_text(matches[0], 80)
    if name == "count_features":
        _check(not args.get("field"))
    if name == "field_statistics":
        _check(layer.fields().field(args["field"]).isNumeric())
    if name == "find_features":
        safe_text(args["text"])
    if name == "buffer_layer":
        distance, unit = args["distance"], args.get("unit", "m")
        _check(unit in ("m", "km") and type(distance) in (int, float) and math.isfinite(distance)
               and 0 < distance * (1000 if unit == "km" else 1) <= 100000)
        detail = tr("Crear buffer de %s %s") % (distance, unit)
        if args.get("dissolve"):
            detail += " · "+tr("Disolver")
    elif name == "set_layer_color":
        color = safe_text(args["color"], 28)
        opacity = args.get("opacity", 1.0)
        _check(0 <= opacity <= 1 and re.fullmatch(r"#[0-9a-fA-F]{6}|[a-zA-ZáéíóúñÁÉÍÓÚÑ ]+", color))
        detail = tr("Color %s · opacidad %s") % (color, opacity)
    elif name == "set_layer_visibility":
        detail = tr("Mostrar capa" if args["visible"] else "Ocultar capa")
    elif name == "export_layer":
        _check(folder and not args.get("path") and not args.get("overwrite"))
        fmt = args.get("format", "gpkg").lower()
        _check(fmt in ("gpkg", "geojson") and os.path.isdir(folder) and os.path.realpath(folder) == folder)
        file = "owen_"+secrets.token_hex(8)+"."+fmt
        args.update(path=os.path.join(folder, file), format=fmt, add_to_project=False, overwrite=False)
        detail = tr("Exportar la capa completa a la carpeta autorizada · %s") % file
    else:
        detail = tr({"inspect_layer": "Inspeccionar capa", "count_features": "Contar entidades",
                     "field_statistics": "Estadísticas", "find_features": "Buscar entidades"}[name])
        if args.get("field"):
            detail += " · "+args["field"]
    return Action(Step(name, args), layer, stamp, detail+" · "+title, linked)


class Proposal:
    """Los cambios encadenados requieren una secuencia explícita y aprobación del lote."""
    def __init__(self, tools, steps, session, sequence=False):
        _check(1 <= len(steps) <= (LIMIT if sequence else 4))
        _check(sequence or all(s.tool in READ for s in steps[:-1]))
        _check(all(s.tool != "export_layer" for s in steps[:-1]))
        self.actions = []
        buffer_seen = False
        for step in steps:
            linked = sequence and normalize(step.args.get("layer")) == RESULT
            _check(not linked or buffer_seen)
            if step.tool == "buffer_layer":
                _check(not buffer_seen)
                buffer_seen = True
            self.actions.append(prepare(tools, step, session.folder, linked))
        self.original_ids = set(tools.project.mapLayers()) if buffer_seen else set()
        self.code = secrets.token_hex(4) if any(s.tool in APPROVE for s in steps) else ""
        self.button_id = secrets.token_hex(12) if self.code else ""
        self.until = session.clock()+120
        self.session = session
        self.project = tools.project.fileName()
        self.changed = False
        self.signals = []
        if self.code:
            for action in self.actions:
                if action.layer is not None:
                    self.watch(action.layer)

    def watch(self, layer):
        if any(source is layer for source, _ in self.signals):
            return
        for name in ("editingStarted", "dataChanged", "willBeDeleted"):
            getattr(layer, name).connect(self.invalidate)
            self.signals.append((layer, name))

    def bind_result(self, tools, ids, result):
        """Sólo la salida recién registrada por este buffer, aunque haya nombres repetidos."""
        pending = [a for a in self.actions if a.pending]
        if not pending:
            return True
        try:
            _check(len(ids) == 1 and ids[0] not in self.original_ids)
            layer = tools.project.mapLayer(ids[0])
            _check(layer is not None and result.get("layers") == [layer.name()])
            stamp = _binding(layer)
            _check(0 < layer.featureCount() <= 250000)
            self.watch(layer)
            for action in pending:
                action.step.args["layer"] = layer.id()
                action.layer, action.stamp, action.pending = layer, stamp, False
            return True
        except Exception:
            self.invalidate()
            return False

    def invalidate(self, *_):
        self.changed = True

    def release(self):
        self.code = ""
        self.button_id = ""
        for layer, name in self.signals:
            try:
                getattr(layer, name).disconnect(self.invalidate)
            except (RuntimeError, TypeError):
                pass
        self.signals.clear()

    def valid(self, tools):
        return (not self.changed and not self.session.closed and self.project == tools.project.fileName()
                and all(a.valid(tools) for a in self.actions))

    def authorize(self, text):
        if self.code and self.session.clock() < self.until and hmac.compare_digest(
                ("/aprobar "+self.code).encode(), text.strip().casefold().encode()):
            self.code = ""
            self.button_id = ""
            return True
        return False

    def keyboard(self):
        if not self.code:
            return None
        return [[{"text": tr(label), "callback_data": "ow:"+action+":"+self.button_id}
                 for action, label in (("ok", "Aceptar"), ("edit", "Modificar"), ("cancel", "Cancelar"))]]

    def button(self, data):
        if not self.code or self.session.closed or self.session.clock() >= self.until:
            return None
        for action in ("ok", "edit", "cancel"):
            if hmac.compare_digest(data.encode(), ("ow:"+action+":"+self.button_id).encode()):
                self.code = self.button_id = ""
                return action

    def prompt(self):
        return ("\n".join(a.preview for a in self.actions)+"\n"+
                tr("Elige una opción en dos minutos. También puedes escribir")+"\n/aprobar "+self.code)


def summary(tool, data):
    """Sólo campos previstos. Nunca reenviar mensajes internos, rutas o filas de atributos."""
    if tool == "list_layers":
        layers = data["layers"]
        names = []
        for row in layers[:15]:
            try:
                names.append(safe_text(row["name"], 70))
            except ValueError:
                names.append("…")
        return tr("Capas del proyecto · %d") % len(layers)+"\n"+", ".join(names)
    if tool == "inspect_layer":
        return tr("%d entidades · %s · %d campos") % (data["features"], safe_text(data["crs"] or "—"), len(data["fields"]))
    if tool == "count_features":
        return tr("Entidades · %d") % data["count"]
    if tool == "find_features":
        return tr("Coincidencias mostradas en QGIS · %d") % len(data["matches"])
    if tool == "field_statistics":
        if not data["count"]:
            return tr("Sin valores numéricos.")
        return tr("N %d · media %g · mínimo %g · máximo %g · suma %g") % tuple(
            data[k] for k in ("count", "mean", "min", "max", "sum"))
    if tool == "export_layer":
        return tr("Exportación terminada · %s") % os.path.basename(data["path"])
    return tr("Cambio aplicado en QGIS.")
