"""Bitácora del proyecto: qué hizo Owen, con qué capas y cuándo. De aquí sale la metodología de los informes.

Se guarda en este equipo (`<datos de Owen>/bitacora/<proyecto>.jsonl`). No contiene la conversación: sólo la herramienta,
sus parámetros, las capas que salieron y la fecha. Mientras el proyecto no se ha guardado, vive en la memoria y pasa al
archivo en cuanto el proyecto tiene nombre. Módulo puro (sin QGIS).
"""

import json
import os
import re
import shutil
from datetime import datetime

MAX = 2000                 # operaciones que se conservan por proyecto
_SECRET = re.compile(r"pass|clave_api|api_?key|token|secret|contrase", re.I)
_URL_SECRET = re.compile(r"(?i)((?:key|token|password|pwd|apikey|access_token|sig|signature)=)[^&\s'\"]+")
_URL_USER = re.compile(r"(?i)(\w+://)[^/@\s]+:[^/@\s]+@")
# Lo que no cambia ni mide nada: no aporta a la metodología.
_SKIP = re.compile(r"^(?:list_|describe_|search_|find_(?:data|color)|zoom_|open_(?:layout|algorithm|plugin|attribute)|show_feature|"
                   r"suggest_|undo_|read_open|fill_open|run_app|compare_data|explain_|set_class_mode|remember_|forget_|"
                   r"inspect_|sample_distinct|clear_selection|select_features$|write_report$|check_report$|work_log$|clear_work_log$|"
                   r"set_map_view|rename_map_view|show_maps$|manage_map$|project_next|geoai_status|verify_result$|route_standards$|open_symbology$)")


def _clean(value, depth=0):
    if isinstance(value, str):
        value = _URL_USER.sub(r"\1", _URL_SECRET.sub(r"\1…", value))
        return value if len(value) <= 240 else value[:237] + "…"
    if isinstance(value, dict):
        return {str(k): "…" if _SECRET.search(str(k)) else _clean(v, depth + 1) for k, v in list(value.items())[:30]
                if depth < 3}
    if isinstance(value, (list, tuple)):
        return [_clean(v, depth + 1) for v in list(value)[:30]] if depth < 3 else []
    return value if isinstance(value, (int, float, bool)) or value is None else str(value)[:120]


def entry(tool, args, result=None, names=None, now=None):
    """Una operación lista para guardar; None si no aporta a la metodología. `names`: id de capa → nombre."""
    if _SKIP.match(tool):
        return None
    names = names or {}
    result = result if isinstance(result, dict) else {}

    def named(v):
        if isinstance(v, str):
            return names.get(v, v)
        return [named(x) for x in v] if isinstance(v, (list, tuple)) else v
    args = {k: named(v) for k, v in (args or {}).items() if v not in (None, "", [], {})}
    if tool in ("run_pyqgis", "run_postgis_sql"):            # el código puede traer datos ajenos al informe
        args = {}
    layers = [str(x) for x in (result.get("layers") or []) if isinstance(x, str)][:20]
    out = {"when": (now or datetime.now()).isoformat(timespec="seconds"), "tool": tool, "args": _clean(args), "layers": layers}
    message = result.get("message")
    if isinstance(message, str) and message:
        out["message"] = _clean(" ".join(message.split()))
    return out


class Worklog:
    def __init__(self, folder):
        self._folder = folder          # función: la carpeta de datos puede cambiar
        self.pending = []
        self.last = None               # proyecto en uso: al «Guardar como» su historia sigue en el archivo nuevo

    def path(self, key):
        return os.path.join(self._folder(), "bitacora", key + ".jsonl") if key else None

    def add(self, row, key=None):
        if row:
            self.pending.append(row)
            del self.pending[:-MAX]
            self.flush(key)

    def flush(self, key):
        path = self.path(key)
        if key and self.last and key != self.last and not os.path.exists(path):
            try:
                shutil.copyfile(self.path(self.last), path)
            except OSError:
                pass
        self.last = key or self.last
        if not path or not self.pending:
            return
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as fh:
                fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in self.pending)
            self.pending = []
        except OSError:                # disco lleno o sin permiso: se queda en la memoria
            pass

    def forget_session(self):
        """Otro proyecto: lo que no se guardó no debe pasar a la bitácora del siguiente."""
        self.pending, self.last = [], None

    def rows(self, key=None):
        self.flush(key)
        path, out = self.path(key), []
        if path and os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(row, dict) and row.get("tool") and row.get("when"):
                        out.append(row)
        return (out + self.pending)[-MAX:]

    def clear(self, key=None):
        self.pending = []
        path = self.path(key)
        if path and os.path.isfile(path):
            os.remove(path)


def lineage(rows, layer, limit=12):
    """Operaciones que llevaron a `layer`: las que la crearon y, hacia atrás, las que crearon sus entradas."""
    wanted, picked = {layer}, []

    def mentions(value):
        if isinstance(value, str):
            return [value]
        return [x for v in value for x in mentions(v)] if isinstance(value, (list, tuple)) else []
    for i in range(len(rows) - 1, -1, -1):
        row = rows[i]
        if not wanted.intersection(row.get("layers") or []):
            continue
        picked.append(i)
        for v in (row.get("args") or {}).values():
            wanted.update(mentions(v))
        if len(picked) >= limit:
            break
    return [rows[i] for i in reversed(picked)]


def describe_args(args):
    """«distance = 500; layer = Ríos» para la tabla de metodología."""
    out = []
    for k, v in (args or {}).items():
        if isinstance(v, (list, tuple)):
            v = ", ".join(map(str, v))
        elif isinstance(v, dict):
            v = ", ".join("%s: %s" % kv for kv in v.items())
        elif isinstance(v, bool):
            v = "sí" if v else "no"
        text = str(v)
        out.append("%s = %s" % (k, text if len(text) <= 90 else text[:87] + "…"))
    return "; ".join(out)
