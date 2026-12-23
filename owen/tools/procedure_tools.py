"""Procedimientos (v17): guardar los pasos que ya funcionaron, repetirlos con otros datos y compartirlos."""

import os
from datetime import date

from ..core import procedures
from .registry import RISK_EDIT, RISK_READ, Param, ToolError


def layer_info(layer):
    """Ficha de una capa para saber si sirve como entrada."""
    from qgis.core import QgsRasterLayer, QgsVectorLayer
    if isinstance(layer, QgsRasterLayer):
        kind, fields = "raster", []
    elif isinstance(layer, QgsVectorLayer):
        value = layer.geometryType()
        kind = {0: "point", 1: "line", 2: "polygon"}.get(int(getattr(value, "value", value)), "table")
        fields = layer.fields().names()
    else:
        return None
    return {"id": layer.id(), "name": layer.name(), "kind": kind, "fields": fields}


def snapshot(qtools, args):
    """Antes de un paso: ids de las capas del proyecto y fichas de las que usan estos argumentos."""
    layers = qtools.project.mapLayers()
    by_name = {}
    for layer in layers.values():
        by_name.setdefault(layer.name(), layer)
    inputs = {}
    for key, value in procedures.refs(args):
        layer = layers.get(value)
        if layer is None and procedures.layerish(key):
            layer = by_name.get(value)
        if layer is None and procedures.fuzzy(key):
            try:                                   # «capa activa», «municipios»…
                layer = qtools.resolve_layer(value)
            except (ToolError, AttributeError, RuntimeError, TypeError):
                layer = None
        info = layer_info(layer) if layer is not None else None
        if info:
            inputs[value] = info
    return set(layers), inputs


def finish(qtools, before, tool, args, inputs, result, record=True):
    """Después de un paso: (capas nuevas en orden, rutas) y lo anota para poder guardarlo."""
    from .qgis_tools import own_layers
    new = {layer.id(): layer.name() for layer in own_layers(qtools.project) if layer.id() not in before}
    made, extra = procedures.order_made(result, new), procedures.extras(result)
    if record:
        procedures.RECORD.note(tool, args, inputs, made, extra)
    return made, extra


def kinds(qtools, made):
    """{id: tipo} de las capas nuevas."""
    infos = [layer_info(layer) for layer in (qtools.project.mapLayer(i) for i, _n in made) if layer is not None]
    return {x["id"]: x["kind"] for x in infos if x}


def advance(steps, i, made, extra):
    """El paso i terminó: escribe sus capas en los pasos que las esperan."""
    for k in range(i + 1, len(steps)):
        steps[k].args = procedures.resolve(steps[k].args, k - i, made, extra)


def expand(qtools, args):
    """Pasos de run_procedure con las capas y valores de ahora."""
    from ..core import plugin_update
    from .qgis_tools import own_layers
    reg = qtools.registry
    _path, proc = procedures.find(args.get("name"))
    proc = procedures.check(proc, set(reg.names()), plugin_update.version())
    layers = []
    for ref in args.get("layers") or []:
        info = layer_info(qtools.resolve_layer(ref))
        if info and info["id"] not in [x["id"] for x in layers]:
            layers.append(info)
    values = dict(args.get("values") or {})
    if args.get("codes"):
        values.setdefault("claves", args["codes"])
    active = qtools.iface.activeLayer() if qtools.iface is not None else None
    mine = [x for x in (layer_info(layer) for layer in own_layers(qtools.project)) if x]
    steps = procedures.fill(proc, layers, values, mine, active.id() if active is not None else None)
    return [(s["tool"], s["args"]) for s in steps]


def lean(reg, records):
    """Los pasos sin los valores que la herramienta ya pone sola."""
    out = []
    for r in records:
        usual = {q.name: q.default for q in reg.get(r["tool"]).params if q.default is not None}
        out.append(dict(r, args={k: v for k, v in r["args"].items() if usual.get(k) != v or type(usual.get(k)) is not type(v)}))
    return out


def register(qtools):
    reg = qtools.registry
    reg.procedure_expand = lambda args: expand(qtools, args)       # core/toolset.py lo cambia por sus pasos

    def step_name(tool):
        from ..ui.chat_view import step_title
        return step_title(tool, {})

    def guard(func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except procedures.ProcedureError as exc:
            raise ToolError(str(exc))
        except OSError as exc:
            raise ToolError("No pude leer o guardar el procedimiento: %s" % (exc.strerror or exc))

    @reg.tool("save_procedure",
              "Guarda los pasos que Owen acaba de hacer como un procedimiento con nombre, para repetirlo con otras capas, claves o valores.",
              [Param("name", "string", "nombre"), Param("description", "string", "para qué sirve", required=False),
               Param("turns", "integer", "cuántas peticiones anteriores incluir", required=False, default=1),
               Param("replace", "boolean", "reemplazar el que tenga ese nombre", required=False, default=False)],
              risk=RISK_EDIT, aliases={"nombre": "name", "descripcion": "description", "title": "name"})
    def save_procedure(name, description=None, turns=1, replace=False):
        from ..core import plugin_update
        records = lean(reg, procedures.RECORD.last(int(turns or 1)))
        proc = guard(procedures.build, records, name, description, "", plugin_update.version(), date.today().isoformat())
        proc = guard(procedures.check, proc, set(reg.names()))
        path = guard(procedures.save, proc, None, bool(replace))
        return {"message": "Guardé el procedimiento «%s» con %d pasos.\n%s\n\nPara usarlo escribe «usa el procedimiento %s con la capa…»." % (
            proc["nombre"], len(proc["pasos"]), procedures.describe(proc, step_name, reg.risk_of), proc["nombre"]), "path": path}

    @reg.tool("list_procedures", "Procedimientos guardados por el usuario: nombre y qué necesita cada uno.", [])
    def list_procedures():
        items = procedures.library()
        if not items:
            return {"message": "No tienes procedimientos guardados. Haz algo con Owen y luego pide «guarda los pasos como procedimiento «Mi mapa»»."}
        lines = []
        for _path, p in items:
            need = [procedures.KINDS[e["clase"]] if e["tipo"] == "capa" else e["nombre"].lower() for e in p["entradas"] if e["tipo"] in ("capa", "claves", "lugar")]
            lines.append("- «%s»: %d pasos%s" % (p["nombre"], len(p["pasos"]), "; necesita %s" % ", ".join(need) if need else ""))
        return {"message": "Tienes %d procedimientos:\n%s" % (len(items), "\n".join(lines)), "procedures": [p["nombre"] for _x, p in items]}

    @reg.tool("describe_procedure", "Qué hace un procedimiento guardado, qué necesita y qué toca.", [Param("name", "string", "nombre")],
              aliases={"nombre": "name"})
    def describe_procedure(name):
        _path, proc = guard(procedures.find, name)
        return {"message": procedures.describe(proc, step_name, reg.risk_of)}

    @reg.tool("run_procedure",
              "Repite un procedimiento guardado con otros datos. layers = capas en el orden en que las pide (con una sola entrada de capa y "
              "varias capas se repite con cada una); codes = claves; values = otros valores, p. ej. {\"distance\": 300}.",
              [Param("name", "string", "nombre"), Param("layers", "array", "capas", required=False), Param("codes", "array", "claves", required=False),
               Param("values", "object", "otros valores", required=False)],
              risk=RISK_EDIT, aliases={"nombre": "name", "layer": "layers", "capas": "layers", "claves": "codes", "valores": "values"})
    def run_procedure(name, layers=None, codes=None, values=None):
        """Normalmente el plan ya lo desarmó en sus pasos; aquí llega si faltó un dato (y entonces sale el motivo) o desde la batería."""
        from ..core.schema import Step
        steps = [Step(t, a) for t, a in guard(expand, qtools, {"name": name, "layers": layers, "codes": codes, "values": values})]
        done, made_names = [], []
        for i, step in enumerate(steps):
            if procedures.pending(step.args):
                raise ToolError("El paso %d necesita una capa que un paso anterior no produjo." % (i + 1))
            before, inputs = snapshot(qtools, step.args)
            result = reg.execute(step.tool, step.args)
            made, extra = finish(qtools, before, step.tool, step.args, inputs, result, record=False)
            advance(steps, i, made, extra)
            made_names += [n for _i, n in made]
            done.append("%d. %s" % (i + 1, (result.get("message") if isinstance(result, dict) else None) or step_name(step.tool)))
        return {"message": "\n".join(done), "layers": made_names}

    @reg.tool("export_procedure",
              "Exporta un procedimiento a un archivo para compartirlo (sin rutas de este equipo).",
              [Param("name", "string", "nombre"), Param("folder", "string", "carpeta (vacío = la de descargas)", required=False)],
              risk=RISK_EDIT, aliases={"nombre": "name", "carpeta": "folder", "path": "folder"})
    def export_procedure(name, folder=None):
        source, proc = guard(procedures.find, name)
        if not folder:
            from .source_tools import ask_download_dir
            root = ask_download_dir()
            if not root:
                raise ToolError("Selecciona primero la carpeta de descargas.")
            folder = os.path.join(root, "Procedimientos")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, os.path.basename(source))
        i = 2
        while os.path.exists(path):
            path, i = os.path.join(folder, os.path.basename(source).replace(procedures.EXT, "_%d%s" % (i, procedures.EXT))), i + 1
        guard(procedures._write, path, procedures.shareable(proc))
        return {"message": "Exporté «%s» a %s. No lleva rutas de tu equipo, pero sí los nombres de las capas con que se grabó. Quien lo reciba lo "
                           "importa desde su Owen." % (proc["nombre"], path), "path": path}

    def load_foreign(path):
        from ..core import plugin_update
        if not path or not os.path.isfile(path):
            raise ToolError("No encuentro el archivo «%s»." % path)
        return guard(lambda: procedures.check(procedures.read(path), set(reg.names()), plugin_update.version(), foreign=True))

    @reg.tool("preview_procedure_file", "Revisa un archivo de procedimiento ajeno sin guardarlo: qué hace, qué necesita y qué toca.",
              [Param("path", "string", "archivo .owen.json")], risk=RISK_READ, aliases={"archivo": "path", "file": "path"})
    def preview_procedure_file(path):
        procedures.PENDING["path"] = None
        proc = load_foreign(path)
        procedures.PENDING["path"] = path
        note = "\nEl archivo se modificó después de exportarse." if proc["cambiado"] else ""
        return {"message": "Revisé el archivo. Todavía no lo guardo.\n%s%s\n\nSi estás de acuerdo escribe «impórtalo»." % (
            procedures.describe(proc, step_name, reg.risk_of), note)}

    @reg.tool("import_procedure", "Guarda un procedimiento de un archivo que ya se revisó con preview_procedure_file.",
              [Param("path", "string", "archivo .owen.json", required=False), Param("replace", "boolean", "reemplazar el que tenga ese nombre",
                                                                                      required=False, default=False)],
              risk=RISK_EDIT, aliases={"archivo": "path", "file": "path"})
    def import_procedure(path=None, replace=False):
        path = path or procedures.PENDING["path"]
        if not path:
            raise ToolError("Primero dime qué archivo reviso: «importa el procedimiento «D:/Descargas/mapa.owen.json»».")
        proc = load_foreign(path)
        saved = guard(procedures.save, proc, None, bool(replace))
        procedures.PENDING["path"] = None
        return {"message": "Importé el procedimiento «%s» con %d pasos. Antes de cada uso verás sus pasos y tendrás que aceptarlos." % (
            proc["nombre"], len(proc["pasos"])), "path": saved}

    @reg.tool("delete_procedure", "Borra un procedimiento guardado (no toca capas ni resultados).", [Param("name", "string", "nombre")],
              risk=RISK_EDIT, aliases={"nombre": "name"})
    def delete_procedure(name):
        path, proc = guard(procedures.find, name)
        guard(os.remove, path)
        return {"message": "Borré el procedimiento «%s». Tus capas y resultados siguen igual." % proc["nombre"]}
