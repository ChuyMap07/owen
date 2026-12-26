"""Preferencias, rutas de datos y construcción del proveedor."""

import os

from qgis.core import QgsApplication, QgsSettings

from ..installer.manager import Installer
from ..installer.system import recommend_model, total_ram_gb
from ..providers.hybrid import HybridProvider
from ..providers.llamacpp import LlamaCppProvider
from ..providers.ollama import DEFAULT_URL, OllamaProvider
from ..providers.rules import RulesProvider
from . import persona as personas
from .feedback import FailureLog
from .memory import ProjectMemory, project_key

_PREFIX = "owen/"
_OLD_PREFIX = "copiloto/"   # versiones anteriores (nombre interno «copiloto»)
PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MODE_LOCAL = "local"     # motor integrado llama.cpp (recomendado)
MODE_RULES = "rules"     # sólo reglas, 0 MB
MODE_OLLAMA = "ollama"   # avanzado: Ollama ya instalado por el usuario


def get(key, default=None):
    return QgsSettings().value(_PREFIX + key, default)


def set_(key, value):
    QgsSettings().setValue(_PREFIX + key, value)


def data_dir():
    """<perfil>/owen. Si existe la carpeta de versiones anteriores (<perfil>/copiloto), se renombra una vez."""
    base = QgsApplication.qgisSettingsDirPath()
    new, old = os.path.join(base, "owen"), os.path.join(base, "copiloto")
    if not os.path.exists(new) and os.path.isdir(old):
        try:
            os.rename(old, new)
            _fix_paths(new, old)
        except OSError:          # en uso (p. ej. el complemento viejo sigue cargado): se sigue usando la vieja
            return old
    return new


def _fix_paths(new, old):
    """Corrige rutas absolutas guardadas que apuntaban a la carpeta vieja."""
    olds = {old, old.replace("\\", "/"), old.replace("/", "\\")}
    news = {old: new, old.replace("\\", "/"): new.replace("\\", "/"), old.replace("/", "\\"): new.replace("/", "\\")}
    for name in os.listdir(new):
        p = os.path.join(new, name)
        if not (os.path.isfile(p) and name.lower().endswith((".json", ".ini", ".txt"))):
            continue
        try:
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            continue
        fixed = text
        for o in olds:
            fixed = fixed.replace(o, news[o])
            fixed = fixed.replace(o.replace("\\", "\\\\"), news[o].replace("\\", "\\\\"))   # dentro de JSON
        if fixed != text:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(fixed)


def migrate_settings():
    """Copia una vez las preferencias guardadas con el prefijo viejo «copiloto/» al nuevo «owen/»."""
    s = QgsSettings()
    if s.value(_PREFIX + "migrated", "") == "1":
        return
    old_dir = os.path.join(QgsApplication.qgisSettingsDirPath(), "copiloto")
    new_dir = os.path.join(QgsApplication.qgisSettingsDirPath(), "owen")
    s.beginGroup(_OLD_PREFIX.rstrip("/"))
    keys = s.allKeys()
    values = {k: s.value(k) for k in keys}
    s.endGroup()
    for k, v in values.items():
        if s.value(_PREFIX + k) is None:
            if isinstance(v, str):
                for o, n in ((old_dir, new_dir), (old_dir.replace("\\", "/"), new_dir.replace("\\", "/"))):
                    v = v.replace(o, n)
            s.setValue(_PREFIX + k, v)
    s.setValue(_PREFIX + "migrated", "1")


def heavy_dir():
    """Carpeta para lo pesado de Owen (modelos y archivos temporales) fuera del disco del sistema.

    Por omisión es «<carpeta de descargas>/Owen_datos» (las descargas ya viven ahí, p. ej. en D:). Se puede
    fijar otra con el ajuste «heavy_dir», o «off» para dejarlo todo en el perfil de QGIS. "" = sin carpeta.
    """
    value = str(get("heavy_dir", "") or "").strip()
    if value.lower() == "off":
        return ""
    if value:
        return value
    root = download_dir()
    return os.path.join(root, "Owen_datos") if root else ""


def models_dir():
    heavy = heavy_dir()
    return os.path.join(heavy, "modelos") if heavy else os.path.join(data_dir(), "models")


def temp_dir():
    heavy = heavy_dir()
    return os.path.join(heavy, "temporal") if heavy else ""


def apply_temp_dir():
    """Los archivos temporales de Owen (Python) y de los procesos que lanza (gdalwarp, ogr2ogr…) van a
    `temp_dir()`; si Procesos de QGIS no tiene carpeta temporal propia, también la usa. Devuelve la carpeta o ""."""
    import tempfile
    folder = temp_dir()
    if not folder:
        return ""
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        return ""
    tempfile.tempdir = folder
    for key in ("TMP", "TEMP", "TMPDIR"):
        os.environ[key] = folder
    try:
        s = QgsSettings()
        for key in ("Processing/Configuration/TEMP_PATH2", "Processing/Configuration/TEMP_PATH"):
            if s.value(key) not in (None, ""):
                break
        else:
            s.setValue("Processing/Configuration/TEMP_PATH2", folder)
    except Exception:  # noqa: BLE001 - nunca impedir que cargue
        pass
    return folder


def installer():
    return Installer(data_dir(), os.path.join(PLUGIN_DIR, "resources", "catalog.json"),
                     os.path.join(PLUGIN_DIR, "bundled"), models_dir())


_current_memory = None
_memory_connected = False


def _drop_memory():
    global _current_memory
    _current_memory = None


def can_remember(value):
    """Evita aprender rutas, correos, credenciales reconocibles y cadenas de conexión."""
    import re
    from .share import anonymize
    if isinstance(value, str):
        return not re.search(r"(?i)://|(?:^|\s)(?:authcfg|dbname|host|service)\s*=", value) and anonymize(value) == value
    if isinstance(value, dict):
        return (not {"code", "sql", "query", "connection", "uri"}.intersection(value)
                and anonymize(value) == value and all(can_remember(v) for v in value.values()))
    return not isinstance(value, (list, tuple)) or all(can_remember(v) for v in value)


def memory():
    from qgis.core import QgsProject
    global _current_memory, _memory_connected
    project = QgsProject.instance()
    if not _memory_connected:
        project.cleared.connect(_drop_memory)
        _memory_connected = True
    key = project_key(project.fileName())
    if _current_memory is None or _current_memory.key != key:
        _current_memory = ProjectMemory(data_dir(), key, can_remember)
        if key:
            _current_memory.note = str(get("project_notes/" + key, "") or "")
    return _current_memory


def set_project_note(mem, text):
    if mem is not memory() or not can_remember(text):
        return False
    mem.note = text.strip()[:350]
    if mem.key:
        set_("project_notes/" + mem.key, mem.note)
    return True


def failures():
    return FailureLog(os.path.join(data_dir(), "fallos.jsonl"))


def selftest_path():
    return os.path.join(PLUGIN_DIR, "resources", "autoexamen.jsonl")


def mode():
    m = get("mode", MODE_LOCAL) or MODE_LOCAL
    if OFFICIAL_ONLY and m == MODE_OLLAMA:
        return MODE_LOCAL
    return m


# Interfaz sencilla: sin tarjetas de bienvenida, sin «Enfoque» y con el razonamiento elegido solo.
SIMPLE_UI = True

# Por ahora sólo se usa el modelo entrenado de Owen: sin lista de modelos, «Desde archivo…» ni Ollama.
OFFICIAL_ONLY = True


def persona(inst=None):
    """Con quién se está hablando (core/persona.py). Owen, salvo que se haya elegido a otro asistente publicado y su
    modelo ya esté en el equipo: mientras se descarga, o si se borró, se sigue con Owen."""
    key = str(get("assistant", "") or "owen")
    if key == "owen" or not OFFICIAL_ONLY:
        return personas.OWEN
    try:
        inst = inst or installer()
        if key in inst.official_ids() and inst.has_assistant(key):
            return personas.KNOWN[key]
    except Exception:  # noqa: BLE001 - sin catálogo: el de siempre
        pass
    return personas.OWEN


def model_id(inst=None):
    inst = inst or installer()
    if OFFICIAL_ONLY:
        return inst.official_id(persona(inst).key)
    chosen = get("model_id", "")
    ids = [m["id"] for m in inst.models()]
    if chosen in ids:
        return chosen
    return recommend_model(inst.models(), total_ram_gb(), inst.default_model_id()) or inst.default_model_id()


def tool_api(inst=None):
    """Qué herramientas ve el modelo: 1 = las de siempre (v7 se entrenó con ellas); 2 = las generales
    (core/toolset.py). Lo dice el catálogo del modelo con «tool_api»; el ajuste «tool_api» lo fuerza (pruebas)."""
    forced = str(get("tool_api", "") or "").strip()
    if forced in ("1", "2"):
        return int(forced)
    try:
        inst = inst or installer()
        mid = model_id(inst)
        for m in inst.models():
            if m.get("id") == mid:
                return int(m.get("tool_api", 1) or 1)
    except Exception:  # noqa: BLE001 - sin catálogo: lo de siempre
        pass
    return 1


def min_plugin(inst=None):
    """La versión mínima del complemento que pide el catálogo para el modelo instalado ('' = ninguna)."""
    try:
        from .plugin_update import required
        inst = inst or installer()
        return required(inst.catalog(), model_id(inst))
    except Exception:  # noqa: BLE001 - sin catálogo: sin requisito
        return ""


def ollama_url():
    return get("ollama_url", DEFAULT_URL) or DEFAULT_URL


def ollama_model():
    return get("ollama_model", "qwen3:1.7b") or "qwen3:1.7b"


def learning_enabled():
    return str(get("learning", "true")).lower() == "true"


def code_enabled():
    return True   # siempre activo: Owen puede escribir PyQGIS cuando no hay herramienta para algo


def class_mode():
    """Modo clase: Owen explica cada paso y al final da los pasos para hacerlo a mano en QGIS."""
    return str(get("class_mode", "false")).lower() == "true"


def set_class_mode(on):
    set_("class_mode", "true" if on else "false")


def glide_enabled():
    """Zoom suave del lienzo cuando Owen acerca o aleja."""
    return str(get("glide", "true")).lower() == "true"


def notes():
    """Notas fijas del usuario («trabajo en EPSG:6372») que Owen toma en cuenta en cada petición."""
    import json
    try:
        data = json.loads(get("notes", "[]") or "[]")
    except ValueError:
        data = []
    return [str(n) for n in data if str(n).strip()][:30]


def _save_notes(items):
    import json
    set_("notes", json.dumps(items[:30], ensure_ascii=False))


def add_note(text):
    text = " ".join(str(text).split())[:240]
    items = notes()
    if text and text.lower() not in [n.lower() for n in items]:
        items.append(text)
        _save_notes(items)
    return text


def remove_note(index):
    items = notes()
    if 0 <= index < len(items):
        items.pop(index)
        _save_notes(items)


def mascot_enabled():
    """Búho animado (mira el cursor, parpadea, reacciona). Apagado = búho quieto."""
    return str(get("mascot", "true")).lower() == "true"


def prewarm_enabled():
    """Arrancar el modelo en segundo plano al abrir QGIS (más rápido al preguntar; usa ~2 GB de RAM)."""
    return str(get("prewarm", "true")).lower() == "true"


def system_downloads():
    """La carpeta Descargas del sistema (C:\\Users\\<usuario>\\Downloads en Windows)."""
    try:
        from qgis.PyQt.QtCore import QStandardPaths
        loc = getattr(QStandardPaths, "StandardLocation", QStandardPaths).DownloadLocation
        path = QStandardPaths.writableLocation(loc)
        if path:
            return path
    except Exception:  # noqa: BLE001
        pass
    import os
    return os.path.join(os.path.expanduser("~"), "Downloads")


def download_dir():
    """Carpeta para lo que Owen descarga de fuentes de datos (INEGI…); "" = todavía no se le preguntó al usuario."""
    return str(get("download_dir", "") or "")


def set_download_dir(path):
    set_("download_dir", str(path or ""))


def first_run_done():
    return str(get("first_run_done", "false")).lower() == "true"


def make_provider():
    rules = RulesProvider()
    m = mode()
    if m == MODE_RULES:
        return HybridProvider(rules, None)
    if m == MODE_OLLAMA:
        return HybridProvider(rules, OllamaProvider(ollama_model(), ollama_url()))
    inst = installer()
    return HybridProvider(rules, LlamaCppProvider(inst, model_id(inst), os.path.join(data_dir(), "logs")))


# ------------------------------------------------------------------ Enfoque y voz
def disabled_tools():
    from .focus import parse
    return parse(get("disabled_tools", "") or "")


def set_disabled_tools(names):
    from .focus import dump
    set_("disabled_tools", dump(names))


def voice_value(key, default=None):
    v = get("voice/" + key, None)
    return default if v is None or v == "" else v


def voice_bool(key, default=False):
    return str(voice_value(key, "true" if default else "false")).lower() == "true"


def set_voice(key, value):
    set_("voice/" + key, str(value).lower() if isinstance(value, bool) else value)
