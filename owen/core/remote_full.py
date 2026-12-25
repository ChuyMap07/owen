"""Control completo desde el teléfono: el dueño puede pedir casi todo lo que pide en el chat de QGIS.

Se diferencia del control sencillo (`remote.py`) en que no hay lista de operaciones permitidas sino una de
prohibidas. Lo que sólo consulta o mueve la vista corre solo, igual que en el escritorio. Todo lo que cambia algo
se enseña paso por paso en el teléfono y espera el botón «Aceptar».
"""
import os
import re
import secrets

from .i18n import tr, translate_text
from .remote import Proposal, _check
from .text import normalize

# Ejecutan código o SQL, instalan programas, borran datos o abren ventanas que nadie podría contestar desde lejos.
DESK_ONLY = {
    "run_pyqgis", "write_pyqgis_script", "run_postgis_sql", "preview_db_sql", "import_to_postgis", "db_tables",
    "list_db_connections", "install_ai_package", "install_dwg_reader", "open_plugin_tool", "open_symbology", "run_app_action",
    "fill_open_window", "read_open_window", "open_algorithm", "open_site_planner", "edit_fields", "delete_layout",
    "manage_map", "delete_procedure", "import_procedure", "clear_work_log",
}
DIRECT = {"undo_last_change"}         # lo pide de forma expresa y sólo quita lo último que hizo Owen
MINUTES = 10
MAX_STEPS = 20
DENIED = "«%s» sólo se puede hacer frente a QGIS. No ejecuté nada."
_REMOTE_PATH = re.compile(r"^\s*(?:[a-z][a-z0-9+.-]+://|\\\\|//|/vsi)", re.I)
_SECRET = re.compile(r"\b[0-9]{5,}:[\w-]{20,}")
_PATH = re.compile(r"(?:(?<![\w/])[A-Za-z]:[\\/]|\\\\|(?<![\w/:.])/(?:home|users|tmp|var|mnt|media|root|opt|private)/)"
                   r"(?:(?![.,;:] )[^\n«»\"'|<>*?])*", re.I)


class DeskOnly(ValueError):
    def __init__(self, tool):
        super().__init__(tool)
        self.tool = tool


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


def check(registry, step):
    """Devuelve el riesgo del paso o lanza DeskOnly si hay que hacerlo en el escritorio."""
    risk = registry.risk_of(step.tool)
    if (step.tool in DESK_ONLY or risk not in ("read", "view", "edit") or step.args.get("overwrite")
            or any(_REMOTE_PATH.match(s) for s in _strings(step.args))):
        raise DeskOnly(step.tool)
    return risk


class _Action:
    pending = False

    def __init__(self, step, preview):
        self.step, self.preview = step, preview

    def valid(self, _tools):
        return True


class FullProposal(Proposal):
    """Misma aprobación de un solo uso que el control sencillo, sin atarse a una capa concreta: entre pasos la
    revisión de siempre de Owen (`checks`, `result_review`) sigue vigilando los datos."""
    def __init__(self, tools, steps, session, title):
        _check(1 <= len(steps) <= MAX_STEPS)
        risks = [check(tools.registry, s) for s in steps]
        self.actions = [_Action(s, title(s)) for s in steps]
        changes = any(r == "edit" and s.tool not in DIRECT for r, s in zip(risks, steps))
        self.code = secrets.token_hex(4) if changes else ""
        self.button_id = secrets.token_hex(12) if changes else ""
        self.until = session.clock()+60*MINUTES
        self.session = session
        self.project = tools.project.fileName()
        self.changed = False
        self.signals = []

    def bind_result(self, *_):
        return True

    def valid(self, tools):
        return not self.changed and not self.session.closed and self.project == tools.project.fileName()

    def prompt(self):
        rows = [a.preview for a in self.actions]
        if len(rows) > 1:
            rows = ["%d. %s" % (i, r) for i, r in enumerate(rows, 1)]
        return clean("\n".join(rows), 3000)+"\n\n"+tr("¿Lo hago? Tienes %d minutos para contestar.") % MINUTES


def clean(text, limit=3500, markdown=False, translate=True):
    """Texto para el teléfono: traducido, sin Markdown ni carpetas del equipo, y sin nada con forma de credencial."""
    text = str(text or "")
    if translate:
        text = translate_text(text)
    text = _SECRET.sub("…", text)
    text = _PATH.sub(lambda m: _short(m[0]), text)
    text = re.sub(r"\[([^\]]+)\]\((?!https?:)[^)]*\)", r"\1", text)
    if not markdown:
        text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m[1] or m[2], text)
        text = re.sub(r"^#{1,6}\s+", "", text, flags=re.M).replace("`", "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0]+"…"


def _short(path):
    """«D:/Descargas/mapa.pdf» → «mapa.pdf». El texto que siga a la extensión se conserva."""
    m = re.match(r"(.*[\\/])([^\\/]*?\.[A-Za-z0-9]{1,8}\b)(.*)$", path, re.S)
    if m:
        return m[2]+m[3]
    tail = re.split(r"[\\/]", path.rstrip("\\/. "))[-1]
    return "«%s»" % tail+path[len(path.rstrip(" .")):] if tail else "…"


# ------------------------------------------------------------------ archivos para el teléfono
_READY = {".png", ".jpg", ".jpeg", ".pdf", ".svg", ".gif", ".mp4", ".xlsx", ".docx", ".html"}
_DATA = {".gpkg", ".geojson", ".kml", ".kmz", ".csv", ".zip", ".tif", ".tiff", ".dxf", ".qgz"}
_EXPORTS = {"export_layer", "export_layout", "export_atlas", "export_map_image", "save_products", "package_project"}


def files_of(results):
    """(para mandar solos, los demás): archivos que anotaron las herramientas de este turno. Los datos descargados
    no se mandan sin pedirlos, porque una sola carta de INEGI son decenas de capas."""
    auto, rest = [], []
    for r in results:
        data = r.get("result")
        if not r.get("ok") or not isinstance(data, dict):
            continue
        found = [data.get(k) for k in ("path", "paths", "files", "image", "html", "csv")]
        for path in _strings(found):
            ext = os.path.splitext(path)[1].lower()
            if ext not in _READY | _DATA or not os.path.isabs(path) or not os.path.isfile(path):
                continue
            target = auto if ext in _READY or r["tool"] in _EXPORTS else rest
            if path not in auto and path not in rest:
                target.append(path)
    return auto, rest


# ------------------------------------------------------------------ «mándame…»
_SEND = r"(?:por favor )?(?:me )?(?:manda|mandame|mandas|envia|enviame|envias|pasame|pasas|comparteme|compartes|ensename|muestrame) (?:me )?"
_END = r"(?: por favor)?"
_FMT = {"geopackage": "gpkg", "gpkg": "gpkg", "geojson": "geojson", "kml": "kml", "csv": "csv", "excel": "xlsx",
        "xlsx": "xlsx"}


def send_intent(text):
    """Lo que se pide recibir en el teléfono: («map»,), («files»,), («layout», nombre, formato) o («layer», nombre,
    formato). None si la frase es otra cosa: esa la contesta Owen como siempre."""
    raw = re.sub(r"[¿?¡!.]+", " ", text)
    n = re.sub(r"\s+", " ", normalize(raw)).strip()
    if re.fullmatch(_SEND+r"(?:el |la |una )?(?:mapa|vista(?: del mapa)?|(?:captura|foto|imagen)(?: del mapa)?)"
                    r"(?: actual| como (?:va|esta|quedo))?"+_END, n) or re.fullmatch(
                        r"como (?:va|esta|quedo) el mapa", n):
        return ("map",)
    if re.fullmatch(_SEND+r"(?:el |los |lo |la |ese |esos )?(?:archivos?|resultados?|ultimos? archivos?|que hiciste)"
                    +_END, n):
        return ("files",)
    m = re.fullmatch(_SEND+r"(?:el |la )?(?:(?:pdf|imagen) (?:de |del )?)?(?:el |la )?(?:layout|diseno|lamina|composicion)"
                     r"(?: (?:de |del |llamad[oa] )?(.+?))??(?: (?:en|como) (pdf|png|imagen))?"+_END, n)
    if m:
        return "layout", m[1] or "", "png" if m[2] in ("png", "imagen") else "pdf"
    if re.fullmatch(_SEND+r"el pdf"+_END, n):
        return "layout", "", "pdf"
    m = re.fullmatch(_SEND+r"la capa (.+?)(?: (?:en|como|a) ("+"|".join(_FMT)+r"))?"+_END, n)
    if m:
        return "layer", m[1], _FMT[m[2] or "gpkg"]
    return None


YES = {"si", "si hazlo", "acepto", "aceptar", "dale", "hazlo", "ok", "okay", "adelante", "va", "sale", "yes", "sim", "oui"}
NO = {"no", "cancela", "cancelar", "cancelalo", "mejor no", "detente", "para", "nao", "non"}


def reply_to_plan(text):
    """«ok», «cancel» o None (una petición distinta)."""
    n = normalize(re.sub(r"[¿?¡!.,]+", " ", text)).strip()
    return "ok" if n in YES else "cancel" if n in NO else None
