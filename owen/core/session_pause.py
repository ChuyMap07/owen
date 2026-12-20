"""Una pausa por archivo de proyecto. Sólo datos tipados y referencias locales opacas."""
import hashlib
import json
import os
import re

from .memory import project_key
from .result_review import _local
from .resume import Checkpoint, project_state
from .schema import Step

_FIELDS = {"list_layers": set(), "crs_report": set(), "verify_result": {"layer"}, "inspect_layer": {"layer"},
           "reproject_layer": {"layer", "crs"}, "buffer_layer": {"layer", "distance", "unit", "dissolve"},
           "slope": {"dem", "unit"}, "hillshade": {"dem", "azimuth", "altitude", "z_factor", "multidirectional"}}
_DEFAULTS = {"buffer_layer": {"unit": "m", "dissolve": False}, "slope": {"unit": "grados"},
             "hillshade": {"azimuth": 315, "altitude": 45, "z_factor": 1, "multidirectional": False}}


def key(project):
    digest = project_key(project.fileName())
    return "pause/v1/" + digest if digest else None


def _digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def _number(x, low, high):
    return type(x) in (float, int) and low <= x <= high


def typed(tool, args):
    if not isinstance(tool, str) or tool not in _FIELDS or not isinstance(args, dict):
        raise ValueError
    a = {**_DEFAULTS.get(tool, {}), **args}
    if set(a) != _FIELDS[tool]:
        raise ValueError
    if tool == "buffer_layer" and (a["unit"] != "m" or not _number(a["distance"], 0.01, 1000000)
                                   or type(a["dissolve"]) is not bool):
        raise ValueError
    if tool == "slope" and a["unit"] not in ("grados", "porcentaje"):
        raise ValueError
    if tool == "hillshade" and (not _number(a["azimuth"], 0, 360) or not _number(a["altitude"], 0, 90)
                                or not _number(a["z_factor"], 0.001, 1000) or type(a["multidirectional"]) is not bool):
        raise ValueError
    if tool == "reproject_layer" and not re.fullmatch(r"EPSG:[1-9][0-9]{3,5}", str(a["crs"])):
        raise ValueError
    return a


def _fingerprint(layer):
    if (not layer or not layer.isValid() or layer.providerType() == "memory" or not _local(layer)
            or getattr(layer, "isEditable", lambda: False)() or getattr(layer, "selectedFeatureCount", lambda: 0)()):
        raise ValueError
    source = layer.source()
    path, _, options = source.partition("|")
    source = [os.path.normcase(os.path.realpath(path)), options]
    files = [path]
    if path.lower().endswith(".shp"):
        files += [path[:-4]+s for s in (".dbf", ".shx", ".prj", ".cpg")]
    if path.lower().endswith(".gpkg"):
        files.append(path+"-wal")
    times = [(s.st_size, s.st_mtime_ns) for s in (os.stat(f) for f in files if os.path.exists(f))]
    return _digest([layer.id(), layer.name(), source, layer.crs().authid() or layer.crs().toWkt(), times,
                    getattr(layer, "subsetString", lambda: "")()])


def _context(project):
    if not key(project):
        raise ValueError
    return _digest([key(project), project.crs().authid() or project.crs().toWkt()])


def encode(cp, tools):
    if (not cp or cp.state != project_state(tools) or not 1 <= len(cp.remaining) <= 24
            or not 0 <= cp.done <= 99):
        raise ValueError
    project = tools.project
    pending = []
    for step in cp.remaining:
        args = typed(step.tool, step.args)
        for k in ("layer", "dem"):
            if k in args:
                layer = project.mapLayer(args[k])
                if layer is None:
                    from .text import normalize
                    if normalize(args[k]) in tools.ACTIVE_REFS or normalize(args[k]) in tools.LAST_REFS:
                        raise ValueError
                    matches = project.mapLayersByName(args[k])
                    if len(matches) != 1 or tools.resolve_layer(args[k]) != matches[0]:
                        raise ValueError
                    layer = matches[0]
                args[k] = _fingerprint(layer)
        pending.append([step.tool, args])
    return json.dumps([_context(project), cp.done, pending], allow_nan=False)


def decode(raw, tools):
    if not isinstance(raw, str) or len(raw) > 16384:
        raise ValueError
    project = tools.project
    context, done, pending = json.loads(raw)
    if (context != _context(project) or type(done) is not int or not 0 <= done <= 99
            or not isinstance(pending, list) or not 1 <= len(pending) <= 24):
        raise ValueError
    matches = {}
    for lid, layer in project.mapLayers().items():
        try:
            matches[_fingerprint(layer)] = lid
        except (ValueError, OSError):
            continue
    steps = []
    for tool, options in pending:
        args = typed(tool, options)
        for k in ("layer", "dem"):
            if k in args:
                if args[k] not in matches:
                    raise ValueError
                args[k] = matches[args[k]]
        steps.append(Step(tool, args))
    return Checkpoint(done, done+len(steps), tuple(steps), project_state(tools))


ERRORS = (ValueError, KeyError, TypeError, OverflowError, OSError, AttributeError, RecursionError, RuntimeError)
