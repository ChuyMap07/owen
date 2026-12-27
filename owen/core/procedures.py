"""Procedimientos: los pasos que ya hizo Owen, guardados para repetirlos con otros datos y para compartirlos (puro, sin QGIS).

- Se graban de un plan que ya funcionó. Las capas, claves, lugares y valores que se usaron pasan a ser *entradas*.
- Un paso que usa la capa que salió de otro se escribe `{paso-2.1}`: «la primera capa que dio el paso de dos antes». La referencia es
  relativa, así que sigue siendo correcta si el procedimiento va después de otros pasos o se repite varias veces.
- Un archivo ajeno es un dato, no un programa: sólo puede nombrar herramientas de la lista de Owen, nunca código, SQL ni órdenes del
  sistema, y se revisa y se muestra antes de guardarlo. Al usarlo pasa por la misma tarjeta de confirmación que cualquier plan.
"""

import hashlib
import json
import os
import re

from .text import normalize

FORMAT = 1
EXT = ".owen.json"
MAX_STEPS, MAX_REPEAT, MAX_BYTES = 40, 10, 400000
TOKEN = re.compile(r"^\{paso-(\d{1,2})(?:\.(\d{1,2})|:(path|folder|layout))\}$")
INPUT = re.compile(r"^\{([a-z][a-z0-9_]{0,40})\}$")
KINDS = {"polygon": "polígonos", "line": "líneas", "point": "puntos", "raster": "ráster", "table": "tabla"}
TYPES = ("capa", "claves", "lugar", "archivo", "campo", "numero", "texto")
# Lo que no tiene sentido repetir: consultas, ayuda y las propias herramientas de procedimientos.
SKIP = re.compile(r"^(?:list_|describe_|search_|suggest_|explain_|inspect_|open_(?:layout|algorithm|plugin|attribute)|zoom_|undo_|show_feature|"
                  r"save_procedure|run_procedure|delete_procedure|export_procedure|import_procedure|preview_|verify_result|check_report|work_log|"
                  r"clear_work_log|geoai_status|find_(?:data|color)|compare_data|set_class_mode|remember_|forget_|read_open|project_next)")
# Código, bases de datos, otros programas y borrados: nunca dentro de un procedimiento.
FORBIDDEN = re.compile(r"pyqgis|sql|postgis|db_|^install_|^run_app|^fill_open|^open_plugin|^delete_|^manage_map$|^remove_layer$|^remove_layout|"
                       r"^open_symbology$|^send_|^save_as_model$|^save_project$|^run_(?:recipe|procedure)$|^connect_")
_ALG = re.compile(r"^(?:native|qgis|gdal|3d|grass|grass7|saga|sagang|pdal):[\w.\-]+$")
_ALG_NO = re.compile(r"sql|script|download|filedownloader|httprequest|shellexecute|openurl|raiseexception|deletefile|savelog", re.I)
_ALG_KEYS = re.compile(r"^(?:EXTRA|OPTIONS|CREATION_OPTIONS|GRASS_.*|SCRIPT.*|EXPRESSION_PYTHON)$", re.I)
_SECRET = re.compile(r"pass|token|secret|api_?key|contrase|credential|authcfg", re.I)
_LAYER_KEYS = re.compile(r"^(?:layers?|dem|basins|line|avoid|area|before|after|left|right|image|streams|rivers|basin|overlay|points?|lines|break_lines|polygons|mask|raster|"
                         r"nir|red|geology|vegetation|landuse|population|sites|services|roads|exclude|related|network|outlet|table|child|parent|other|other_layer|near_layer|context_layer|"
                         r"extent_layer|samples|reference|target|source_layer|join|grid|zone|INPUT|OVERLAY|LAYERS?|MASK|POLYGONS|POINTS|INPUT_2|JOIN)$")
_EXACT = {"area", "zone", "parent", "point", "related", "reference", "before", "after", "table", "other", "grid", "population", "services", "sites", "roads", "exclude"}     # también pueden ser otra cosa
_PLACE = {"states": "lugar", "state": "lugar", "country": "lugar", "zone": "lugar", "place": "lugar", "municipality": "lugar", "station": "claves",
          "codes": "claves", "stations": "claves"}
_TEXT = {"title", "text", "author", "subtitle", "titulo", "output_name", "name", "course"}
_FIELD = re.compile(r"field|campo|^by$|^FIELDS?$", re.I)


class ProcedureError(ValueError):
    pass


# --------------------------------------------------------------------------- grabar

class Recorder:
    """Lo que Owen hizo en cada petición de esta conversación, con las capas que entraron y salieron."""

    def __init__(self):
        self.turns = []

    def begin(self):
        if not self.turns or self.turns[-1]:
            self.turns.append([])
        del self.turns[:-20]

    def note(self, tool, args, inputs, made, extra=None):
        """`inputs`: {texto usado: ficha de la capa}; `made`: [(id, nombre)] de las capas nuevas, en orden."""
        if not self.turns:
            self.turns.append([])
        self.turns[-1].append({"tool": tool, "args": json.loads(json.dumps(args, ensure_ascii=False, default=str)), "inputs": inputs or {},
                               "made": list(made or []), "extra": extra or {}})

    def clear(self):
        self.turns = []

    def last(self, turns=1):
        """Los pasos útiles de las últimas `turns` peticiones que hicieron algo."""
        useful = [[r for r in t if not SKIP.match(r["tool"])] for t in self.turns]
        return [r for t in [t for t in useful if t][-max(1, turns):] for r in t]


RECORD = Recorder()
PENDING = {"path": None}         # archivo ajeno que ya se revisó y espera el «impórtalo»


def refs(args):
    """Todos los textos de unos argumentos con el nombre de su parámetro."""
    out = []

    def walk(key, value):
        if isinstance(value, str):
            out.append((key, value))
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(k, v)
        elif isinstance(value, (list, tuple)):
            for v in value:
                walk(key, v)
    walk("", args)
    return out


def layerish(key):
    return bool(_LAYER_KEYS.match(key or ""))


def fuzzy(key):
    """¿El parámetro siempre es una capa? Entonces también vale un nombre aproximado o «capa activa»."""
    return layerish(key) and key not in _EXACT


def order_made(result, new):
    """Capas nuevas ({id: nombre}) en el orden en que las nombra el resultado y luego las demás por nombre."""
    names = [x for x in ((result or {}).get("layers") or []) if isinstance(x, str)] if isinstance(result, dict) else []
    left, out = dict(new), []
    for wanted in names:
        lid = next((i for i, n in left.items() if n == wanted or i == wanted), None)
        if lid:
            out.append((lid, left.pop(lid)))
    return out + sorted(left.items(), key=lambda kv: (normalize(kv[1]), kv[0]))


def extras(result):
    out = {}
    if isinstance(result, dict):
        for key in ("path", "folder", "layout"):
            if isinstance(result.get(key), str) and result[key]:
                out[key] = result[key]
    return out


def _is_path(value):
    return bool(re.match(r"^(?:[A-Za-z]:[\\/]|\.\.?[\\/]|/[\w.~-]+/|~/|\\\\|file:|https?://)", value))


def build(records, name, description="", author="", version="", created=""):
    """Convierte los pasos grabados en un procedimiento con entradas."""
    name = " ".join(str(name or "").split())
    if not 2 <= len(name) <= 80 or not re.search(r"\w", name):
        raise ProcedureError("Ponle un nombre de 2 a 80 letras.")
    if not records:
        raise ProcedureError("Todavía no hay pasos que guardar. Primero pide algo, revisa que salga bien y luego guárdalo.")
    if len(records) > MAX_STEPS:
        raise ProcedureError("Son %d pasos y el máximo es %d. Guarda menos peticiones." % (len(records), MAX_STEPS))
    inputs, layers, made, steps, extra_values, ids = [], {}, {}, [], {}, set()

    def add(base, kind, label, value=None, **more):
        same = [e for e in inputs if e["tipo"] == kind and e["valor"] == value and kind in ("claves", "lugar", "archivo", "campo", "texto")
                and e["base"] == base]
        if same:
            return "{%s}" % same[0]["id"]
        base_id = re.sub(r"[^a-z0-9_]", "", normalize(base).replace(" ", "_"))[:30] or "valor"
        if not base_id[0].isalpha():
            base_id = "v_" + base_id
        used, key, i = {e["id"] for e in inputs}, base_id, 2
        if kind == "capa":
            key, i = base_id + "1", 2
        while key in used:
            key, i = "%s%s%d" % (base_id, "" if kind == "capa" else "_", i), i + 1
        repeated = sum(1 for e in inputs if e["base"] == base) if kind != "capa" else 0
        label = "%s %d" % (label, repeated + 1) if repeated else label
        inputs.append(dict({"id": key, "tipo": kind, "nombre": label, "valor": value, "base": base}, **more))
        return "{%s}" % key

    for n, rec in enumerate(records):
        tool = rec["tool"]
        if FORBIDDEN.search(tool):
            raise ProcedureError("El paso «%s» no se puede guardar: los procedimientos no llevan código, SQL, borrados ni otros programas." % tool)
        used_layers = []

        def convert(key, value, top, tool=tool, rec=rec, n=n, used=used_layers):
            if _SECRET.search(key or ""):
                raise ProcedureError("El paso «%s» lleva una clave o contraseña y no se puede guardar." % tool)
            if isinstance(value, dict):
                return {k: convert(k, v, False) for k, v in value.items()}
            if isinstance(value, list):
                if value and key in _PLACE and all(isinstance(v, (str, int)) for v in value):
                    return add(key, _PLACE[key], _label(key), value)
                return [convert(key, v, False) for v in value]
            if isinstance(value, bool) or value is None:
                return value
            if isinstance(value, (int, float)):
                return add(key, "numero", _label(key), value, paso=n + 1) if top or key.isupper() else value
            if value in made and (value in ids or layerish(key) and value not in rec["inputs"]):
                step, k = made[value]
                return "{paso-%d.%d}" % (n - step, k)
            info = rec["inputs"].get(value)
            if info and (layerish(key) or value == info["id"]):
                if info["id"] in made:
                    step, k = made[info["id"]]
                    return "{paso-%d.%d}" % (n - step, k)
                if info["id"] not in layers:
                    layers[info["id"]] = add("capa", "capa", info["name"], clase=info["kind"], campos=[])
                entry = next(e for e in inputs if "{%s}" % e["id"] == layers[info["id"]])
                used.append((entry, info))
                return layers[info["id"]]
            if key == "layout" and any(e["tipo"] == "texto" and e["valor"] == value for e in inputs):
                return "{%s}" % next(e["id"] for e in inputs if e["tipo"] == "texto" and e["valor"] == value)
            if value in extra_values and (layerish(key) or key == "layout" or _is_path(value)):
                step, k = extra_values[value]
                return "{paso-%d:%s}" % (n - step, k)
            if key in _PLACE:
                return add(key, _PLACE[key], _label(key), value)
            if _is_path(value):
                return add("archivo", "archivo", os.path.basename(value.rstrip("/\\")) or _label(key), value)
            if top and normalize(key) in _TEXT:
                return add(key, "texto", _label(key), value)
            return value
        # primero lo que nombra capas: los campos se comprueban contra ellas
        raw = rec["args"]
        first = {k: convert(k, v, True) for k, v in raw.items() if layerish(k) or k == "parameters"}
        args = {k: first[k] if k in first else convert(k, v, True) for k, v in raw.items()}
        for key, value in refs(raw):
            for entry, info in used_layers:
                fields = info.get("fields") or []
                hit = [value] if _FIELD.search(key) and value in fields else [f for f in re.findall(r'"([^"]+)"', value) if f in fields]
                for f in hit:
                    if f not in entry["campos"]:
                        entry["campos"].append(f)
        steps.append({"tool": tool, "args": args})
        for k, (lid, lname) in enumerate(rec["made"], 1):
            made[lid] = made[lname] = (n, k)
            ids.add(lid)
        for k, value in rec["extra"].items():
            extra_values[value] = (n, k)
    for e in inputs:
        e.pop("base")
        if e["tipo"] == "capa":
            e.pop("valor")
    proc = {"formato": FORMAT, "nombre": name, "descripcion": str(description or "")[:500], "autor": str(author or "")[:80], "creado": created,
            "owen_minimo": version, "entradas": inputs, "pasos": steps}
    proc["huella"] = fingerprint(proc)
    return proc


_LABELS = {"distance": "Distancia", "codes": "Claves", "state": "Estado", "states": "Estados", "country": "País", "zone": "Zona", "place": "Lugar",
           "title": "Título", "text": "Texto", "author": "Autor", "threshold": "Límite", "interval": "Intervalo", "classes": "Clases",
           "output_name": "Nombre del resultado", "scale": "Escala", "station": "Estación", "stations": "Estaciones", "name": "Nombre", "max_height": "Altura máxima",
           "opacity": "Opacidad", "size": "Tamaño", "width": "Ancho", "subtitle": "Subtítulo"}


def _label(key):
    return _LABELS.get(key, str(key).replace("_", " ").lower())


# --------------------------------------------------------------------------- revisar

def fingerprint(proc):
    body = json.dumps([proc.get("entradas"), proc.get("pasos")], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def check(proc, tools=None, version="", foreign=False):
    """Comprueba un procedimiento completo y lo devuelve limpio (sólo las claves conocidas). `tools`: nombres que tiene Owen."""
    def bad(text):
        raise ProcedureError("El procedimiento no se puede usar: %s" % text)
    if not isinstance(proc, dict) or proc.get("formato") != FORMAT:
        bad("no es un archivo de procedimientos de Owen o es de una versión más nueva.")
    name, steps, inputs = proc.get("nombre"), proc.get("pasos"), proc.get("entradas")
    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 80 or re.search(r"[\x00-\x1f<>]", name):
        bad("el nombre no es válido.")
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS or not isinstance(inputs, list) or len(inputs) > 80:
        bad("no tiene pasos o tiene demasiados.")
    need = str(proc.get("owen_minimo") or "")
    if version and need and _version(need) > _version(version):
        bad("necesita Owen %s o posterior y tienes %s." % (need[:20], version))
    ids, clean_inputs = set(), []
    for e in inputs:
        if not isinstance(e, dict) or not re.fullmatch(r"[a-z][a-z0-9_]{0,40}", str(e.get("id"))) or e.get("tipo") not in TYPES or e["id"] in ids:
            bad("una entrada está mal escrita.")
        ids.add(e["id"])
        item = {"id": e["id"], "tipo": e["tipo"], "nombre": str(e.get("nombre") or e["id"])[:120]}
        if e["tipo"] == "capa":
            if e.get("clase") not in KINDS:
                bad("la entrada «%s» no dice qué tipo de capa es." % item["nombre"])
            item.update(clase=e["clase"], campos=[str(c)[:80] for c in (e.get("campos") or [])][:40])
        else:
            value = e.get("valor")
            values = value if isinstance(value, list) else [value]
            if len(values) > 200 or not all(v is None or isinstance(v, (str, int, float)) and len(str(v)) <= 400 for v in values):
                bad("el valor de «%s» no es válido." % item["nombre"])
            item["valor"] = None if e["tipo"] == "archivo" and foreign else value
            if isinstance(e.get("paso"), int):
                item["paso"] = e["paso"]
        clean_inputs.append(item)
    clean_steps = []
    for n, s in enumerate(steps, 1):
        if not isinstance(s, dict) or not isinstance(s.get("tool"), str) or not isinstance(s.get("args"), dict):
            bad("el paso %d está mal escrito." % n)
        tool = s["tool"]
        if FORBIDDEN.search(tool) or SKIP.match(tool):
            bad("el paso %d usa «%s», que no se permite en procedimientos." % (n, tool[:60]))
        if tools is not None and tool not in tools:
            bad("esta versión de Owen no tiene la herramienta «%s» del paso %d." % (tool[:60], n))
        _check_args(s["args"], n, ids, bad, foreign)
        if tool == "run_processing":
            alg = str(s["args"].get("algorithm") or "")
            params = s["args"].get("parameters")
            if not _ALG.match(alg) or _ALG_NO.search(alg):
                bad("el paso %d usa el algoritmo «%s», que no se permite." % (n, alg[:60]))
            if not isinstance(params, dict) or any(_ALG_KEYS.match(str(k)) and v not in (None, "", []) for k, v in params.items()):
                bad("el paso %d lleva opciones avanzadas del algoritmo, que no se permiten." % n)
        clean_steps.append({"tool": tool, "args": s["args"]})
    out = {"formato": FORMAT, "nombre": name.strip(), "descripcion": str(proc.get("descripcion") or "")[:500], "autor": str(proc.get("autor") or "")[:80],
           "creado": str(proc.get("creado") or "")[:20], "owen_minimo": need[:20], "entradas": clean_inputs, "pasos": clean_steps}
    groups = proc.get("grupos")          # peticiones de las que salió cada paso; sólo para dibujarlo como diagrama
    if isinstance(groups, list) and len(groups) == len(steps) and all(isinstance(g, str) for g in groups):
        out["grupos"] = [re.sub(r"[\x00-\x1f<>]", " ", g)[:120] for g in groups]
    out["huella"] = fingerprint(out)
    if foreign:
        out["origen"] = "archivo"
        out["cambiado"] = bool(proc.get("huella")) and proc["huella"] != fingerprint(proc)
    elif proc.get("origen") == "archivo":
        out["origen"] = "archivo"
    return out


def safe_algorithm(args):
    """¿Es un geoproceso que se puede repetir desde un archivo ajeno?"""
    alg, params = str(args.get("algorithm") or ""), args.get("parameters") or {}
    return bool(_ALG.match(alg) and not _ALG_NO.search(alg) and isinstance(params, dict)
                and not any(_ALG_KEYS.match(str(k)) and v not in (None, "", []) for k, v in params.items()))


def _version(text):
    return tuple(int(x) for x in re.findall(r"\d+", str(text))[:3])


_HIDDEN = re.compile(r"\|\s*layername|/vsi|<\?xml|<!doctype|https?://|file:|dbname\s*=|\bogr:|\b(?:env|eval|eval_template|load_layer|base64_file|file_path)\s*\(", re.I)


def _check_args(args, n, ids, bad, foreign):
    if len(json.dumps(args, ensure_ascii=False, default=str)) > 20000:
        bad("el paso %d tiene demasiados datos." % n)

    def keys(value, depth=0):
        if depth > 8:
            bad("el paso %d tiene demasiados datos." % n)
        if isinstance(value, dict):
            if any(_SECRET.search(str(k)) for k in value):
                bad("el paso %d lleva una clave o contraseña." % n)
        for v in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
            keys(v, depth + 1)
    keys(args)
    for _key, v in refs(args):
        token, entry = TOKEN.match(v), INPUT.match(v)
        if token and not 1 <= int(token[1]) < n:
            bad("el paso %d usa el resultado de un paso que no existe." % n)
        if entry and entry[1] not in ids:
            bad("el paso %d usa una entrada que no existe: %s." % (n, entry[1]))
        if foreign and _is_path(v):
            bad("el paso %d lleva escrita una ruta o dirección. Debe ser una entrada." % n)
        if foreign and _HIDDEN.search(v):
            bad("el paso %d lleva una fuente de datos escondida." % n)


def permissions(proc, risk_of=None):
    """Qué toca un procedimiento, para decirlo antes de aceptarlo."""
    tools = [s["tool"] for s in proc["pasos"]]
    out = []
    if any(re.match(r"download_|load_basemap|add_basemap|geocode|search_zone|satellite_change|mineral_targets|gold_targets|import_web|find_places", t) for t in tools):
        out.append("se conecta a Internet para bajar datos públicos")
    if any(e["tipo"] == "archivo" for e in proc["entradas"]):
        out.append("lee archivos que tú elijas")
    if any(re.match(r"export_|write_|save_|download_|make_layers_permanent", t) for t in tools):
        out.append("guarda archivos en tus carpetas de resultados o de descargas")
    if risk_of and any(risk_of(t) == "edit" for t in tools):
        out.append("crea o cambia capas y layouts del proyecto; se puede deshacer")
    return out


def describe(proc, step_name=None, risk_of=None):
    """Texto para el chat y la ventana: qué necesita, qué hace y qué toca."""
    name_of = step_name or (lambda t: t)
    lines = ["Procedimiento «%s»%s." % (proc["nombre"], " de %s" % proc["autor"] if proc.get("autor") else "")]
    if proc.get("descripcion"):
        lines.append(proc["descripcion"])
    need = [e for e in proc["entradas"] if e["tipo"] in ("capa", "claves", "lugar", "archivo")]
    if need:
        lines.append("Necesita:")
        for e in need:
            if e["tipo"] == "capa":
                extra = " con los campos %s" % ", ".join(e["campos"]) if e["campos"] else ""
                lines.append("- Una capa de %s%s (se grabó con «%s»)" % (KINDS[e["clase"]], extra, e["nombre"]))
            else:
                lines.append("- %s%s" % (e["nombre"], " (si no dices, %s)" % show(e["valor"]) if e.get("valor") not in (None, "", []) else ""))
    free = [e for e in proc["entradas"] if e["tipo"] in ("numero", "texto", "campo")]
    if free:
        lines.append("Puedes cambiar: %s." % ", ".join("%s (%s)" % (e["nombre"], show(e["valor"])) for e in free[:12]))
    lines.append("Pasos:")
    lines += ["%d. %s" % (i, name_of(s["tool"])) for i, s in enumerate(proc["pasos"], 1)]
    touches = permissions(proc, risk_of)
    if touches:
        lines.append("Al usarlo: %s." % "; ".join(touches))
    return "\n".join(lines)


def show(value):
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value)


# --------------------------------------------------------------------------- usar

def _match_layers(needs, given, project, active):
    """Asigna capas a entradas: primero las que se nombraron, luego la del mismo nombre, la activa o la única posible."""
    used, out = set(), {}

    def fits(e, lay):
        return lay["kind"] == e["clase"] and lay["id"] not in used
    for lay in given:
        e = next((e for e in needs if e["id"] not in out and fits(e, lay)), None)
        if e is None:
            wanted = ", ".join(KINDS[e["clase"]] for e in needs) or "ninguna capa"
            raise ProcedureError("«%s» es una capa de %s y este procedimiento necesita: %s." % (lay["name"], KINDS.get(lay["kind"], lay["kind"]), wanted))
        out[e["id"]] = lay
        used.add(lay["id"])
    for e in needs:
        if e["id"] in out:
            continue
        options = [lay for lay in project if fits(e, lay)]
        pick = [lay for lay in options if normalize(lay["name"]) == normalize(e["nombre"])] or [lay for lay in options if lay["id"] == active] \
            or (options if len(options) == 1 else [])
        if not pick:
            extra = " con los campos %s" % ", ".join(e["campos"]) if e["campos"] else ""
            names = ", ".join("«%s»" % lay["name"] for lay in options[:8])
            raise ProcedureError("Falta una capa de %s%s, en lugar de «%s». %s" % (
                KINDS[e["clase"]], extra, e["nombre"], "Dime cuál: %s." % names if names else "Cárgala primero."))
        out[e["id"]] = pick[0]
        used.add(pick[0]["id"])
    for e in needs:
        lay = out[e["id"]]
        if e["campos"]:
            have = {normalize(f) for f in lay.get("fields") or []}
            missing = [c for c in e["campos"] if normalize(c) not in have]
            if missing:
                raise ProcedureError("A «%s» le faltan los campos %s, que usa este procedimiento." % (lay["name"], ", ".join(missing)))
    return out


def fill(proc, layers=(), values=None, project=(), active=None):
    """Pasos listos para ejecutar. `layers`: capas nombradas; con un solo hueco de capa y varias capas se repite por cada una.
    `values`: {id, nombre o parámetro de la entrada: valor}."""
    needs = [e for e in proc["entradas"] if e["tipo"] == "capa"]
    layers = list(layers)
    batches = [layers]
    if len(needs) == 1 and len(layers) > 1:
        if len(layers) > MAX_REPEAT:
            raise ProcedureError("Son %d capas y se puede repetir con %d como máximo." % (len(layers), MAX_REPEAT))
        batches = [[lay] for lay in layers]
    given = {normalize(str(k)): v for k, v in (values or {}).items() if v not in (None, "", [])}
    fixed = {}
    for e in proc["entradas"]:
        if e["tipo"] == "capa":
            continue
        value = next((given.pop(k) for k in (normalize(e["id"]), normalize(e["nombre"])) if k in given), None)
        if value is None:
            same = [x for x in proc["entradas"] if x["tipo"] == e["tipo"]]
            if len(same) == 1:
                value = given.pop({"claves": "claves", "lugar": "lugar", "archivo": "archivo", "numero": "numero", "texto": "titulo"}.get(e["tipo"], ""), None)
        if value is None:
            value = e.get("valor")
        if value in (None, "", []):
            raise ProcedureError("Falta un dato: %s." % e["nombre"])
        if e["tipo"] == "numero":
            try:
                value = float(str(value).replace(",", "."))
            except ValueError:
                raise ProcedureError("«%s» debe ser un número." % e["nombre"])
            if not abs(value) < 1e15:
                raise ProcedureError("«%s» debe ser un número." % e["nombre"])
            value = int(value) if value.is_integer() and not isinstance(e.get("valor"), float) else value
        elif isinstance(e.get("valor"), list) and not isinstance(value, list):
            value = [v for v in re.split(r"\s*[,;]\s*", str(value)) if v]
        elif not isinstance(e.get("valor"), list) and isinstance(value, list):
            value = value[0]
        fixed[e["id"]] = value
    if given:
        raise ProcedureError("«%s» no es un dato de este procedimiento. Los que tiene son: %s." % (
            next(iter(given)), ", ".join(e["nombre"] for e in proc["entradas"]) or "ninguno"))
    steps = []
    for batch in batches:
        chosen = _match_layers(needs, batch, project, active)
        data = dict(fixed, **{k: lay["id"] for k, lay in chosen.items()})
        steps += [{"tool": s["tool"], "args": _swap(s["args"], data)} for s in proc["pasos"]]
    if len(steps) > MAX_STEPS * 2:
        raise ProcedureError("Son %d pasos en total. Repítelo con menos capas." % len(steps))
    return steps


def _swap(value, data):
    if isinstance(value, str):
        m = INPUT.match(value)
        return data[m[1]] if m and m[1] in data else value
    if isinstance(value, list):
        return [_swap(v, data) for v in value]
    if isinstance(value, dict):
        return {k: _swap(v, data) for k, v in value.items()}
    return value


def pending(value):
    """¿Quedan referencias a resultados de otros pasos?"""
    if isinstance(value, str):
        return bool(TOKEN.match(value))
    if isinstance(value, dict):
        return any(pending(v) for v in value.values())
    return isinstance(value, (list, tuple)) and any(pending(v) for v in value)


def resolve(value, distance, made, extra):
    """Cambia `{paso-<distance>.k}` por la capa k que acaba de salir; deja igual las que apuntan a otros pasos."""
    if isinstance(value, str):
        m = TOKEN.match(value)
        if not m or int(m[1]) != distance:
            return value
        if m[3]:
            return extra.get(m[3], value)
        k = int(m[2])
        return made[k - 1][0] if 1 <= k <= len(made) else value
    if isinstance(value, list):
        return [resolve(v, distance, made, extra) for v in value]
    if isinstance(value, dict):
        return {k: resolve(v, distance, made, extra) for k, v in value.items()}
    return value


# --------------------------------------------------------------------------- guardar y compartir

def folder():
    try:
        from . import settings
        return os.path.join(settings.data_dir(), "procedimientos")
    except Exception:  # noqa: BLE001 - sin QGIS (pruebas de reglas)
        return None


def _slug(name):
    return re.sub(r"[^\w-]+", "_", normalize(name)).strip("_")[:60] or "procedimiento"


def read(path):
    if os.path.getsize(path) > MAX_BYTES:
        raise ProcedureError("El archivo es demasiado grande para ser un procedimiento.")
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return json.load(fh)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise ProcedureError("El archivo no es un procedimiento de Owen o está dañado.")


def library(root=None):
    """[(ruta, procedimiento)] por nombre; los archivos dañados se saltan."""
    root, out = root or folder(), []
    if root and os.path.isdir(root):
        for f in sorted(os.listdir(root)):
            if f.endswith(EXT):
                try:
                    out.append((os.path.join(root, f), check(read(os.path.join(root, f)))))
                except (OSError, ProcedureError):
                    continue
    return sorted(out, key=lambda x: normalize(x[1]["nombre"]))


def find(name, root=None):
    """(ruta, procedimiento) por su nombre exacto o el único parecido."""
    from .text import similarity
    items, n = library(root), normalize(str(name or ""))
    exact = [x for x in items if normalize(x[1]["nombre"]) == n]
    close = exact or [x for x in items if n and (n in normalize(x[1]["nombre"]) or similarity(n, normalize(x[1]["nombre"])) >= 0.8)]
    if len(close) == 1:
        return close[0]
    names = ", ".join("«%s»" % x[1]["nombre"] for x in items)
    if not items:
        raise ProcedureError("No tienes procedimientos guardados. Haz algo con Owen y luego pide «guarda los pasos como procedimiento «Mi mapa»».")
    raise ProcedureError(("Hay varios parecidos a «%s». " if close else "No encuentro el procedimiento «%s». ") % name + "Tienes: %s." % names)


def save(proc, root=None, replace=False):
    root = root or folder()
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, _slug(proc["nombre"]) + EXT)
    if os.path.exists(path):
        if not replace:
            raise ProcedureError("Ya tienes un procedimiento llamado «%s». Usa otro nombre o pide reemplazarlo." % proc["nombre"])
        os.makedirs(os.path.join(root, "anteriores"), exist_ok=True)
        os.replace(path, os.path.join(root, "anteriores", os.path.basename(path)))       # la versión anterior no se pierde
    _write(path, {k: v for k, v in proc.items() if k != "cambiado"})
    return path


def _write(path, proc):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(proc, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def shareable(proc):
    """Copia para compartir: sin rutas de este equipo."""
    out = json.loads(json.dumps(proc, ensure_ascii=False))
    out.pop("origen", None)
    for e in out["entradas"]:
        if e["tipo"] == "archivo":
            e["valor"] = None
    out["huella"] = fingerprint(out)
    return out


def context_line(items):
    if not items:
        return ""
    parts = []
    for _path, p in items[:8]:
        need = [KINDS[e["clase"]] if e["tipo"] == "capa" else e["nombre"].lower() for e in p["entradas"] if e["tipo"] != "archivo"][:4]
        parts.append("«%s»%s" % (p["nombre"], " (%s)" % ", ".join(need) if need else ""))
    return "Procedimientos guardados (run_procedure): " + "; ".join(parts) + (" (+%d)" % (len(items) - 8) if len(items) > 8 else "")
