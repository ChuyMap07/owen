"""Diagrama de Owen: los pasos de la conversación como cajas conectadas, para verlos, cambiarlos y repetirlos (puro, sin QGIS).

- `LIVE` es el diagrama que se dibuja solo: el chat le avisa qué propone, qué está ejecutando y qué salió (ui/chat_dock.py).
- Una caja es un paso: herramienta, datos y las capas que dio. Si usa el resultado de otra caja se escribe `{sale-3.1}`: «la
  primera capa que dio la caja 3». A diferencia de los procedimientos (`{paso-2.1}`, relativo), la referencia no cambia aunque se
  agreguen o quiten cajas. `compile` la convierte a la forma de los procedimientos, que es la que sabe ejecutar el chat.
- Guardar un diagrama es guardar un procedimiento (core/procedures.py): mismo archivo, mismas reglas de seguridad.
- `graph` calcula dónde va cada cosa. La ventana (ui/diagram.py) sólo dibuja.
"""

import json
import re

from . import procedures as P
from .text import normalize

REF = re.compile(r"^\{sale-(\d+)(?:\.(\d{1,2})|:(path|folder|layout))\}$")
_STEP = re.compile(r"^\{paso-(\d{1,2})(?:\.(\d{1,2})|:(path|folder|layout))\}$")
MAX_BOXES, MAX_PILLS, MAX_SAVED = 200, 6, 1000000
# Estados: propuesta (falta aceptar el plan), new, run, ok, changed (se cambió algo suyo o de lo que usa), warn, error
NAME = [lambda box: box["tool"]]          # la ventana pone aquí el nombre legible de cada caja
DIRTY = ("new", "changed", "error")


class DiagramError(ValueError):
    pass


def _copy(value):
    """Copia de listas y diccionarios; lo demás se comparte: algunos datos son objetos de QGIS que no se pueden copiar."""
    if isinstance(value, dict):
        return {k: _copy(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_copy(v) for v in value)
    return value


def ref(box_id, k=1):
    return "{sale-%d.%d}" % (box_id, k) if isinstance(k, int) else "{sale-%d:%s}" % (box_id, k)


def locked(tool):
    """Código, SQL, borrados y otros programas se ven en el diagrama, pero sólo se repiten desde el chat."""
    return bool(P.FORBIDDEN.search(tool))


def walk(args, func):
    """Copia de los argumentos con `func(ruta, valor)` aplicada a cada texto. La ruta es una tupla de claves."""
    def go(path, value):
        if isinstance(value, dict):
            return {k: go(path + (k,), v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [go(path + (i,), v) for i, v in enumerate(value)]
        return func(path, value) if isinstance(value, str) else value
    return go((), args)


def key_of(path):
    """Nombre del parámetro al que pertenece una ruta (los índices de una lista no cuentan)."""
    return next((k for k in reversed(path) if isinstance(k, str)), "")


def get_in(args, path):
    for k in path:
        if isinstance(args, dict):
            args = args.get(k)
        elif isinstance(args, list) and isinstance(k, int) and k < len(args):
            args = args[k]
        else:
            return None
    return args


def set_in(args, path, value):
    """Pone (o quita, con None) un valor dentro de los argumentos."""
    for k in path[:-1]:
        args = args.setdefault(k, {}) if isinstance(args, dict) else args[k]
    last = path[-1]
    if value is not None:
        args[last] = value
    elif isinstance(args, dict):
        args.pop(last, None)
    elif isinstance(last, int) and last < len(args):
        del args[last]


def _saved_box(raw, turns, tools):
    """Una caja leída del proyecto, o None si no se puede usar."""
    tool, args = raw["tool"], raw["args"]
    if (not isinstance(tool, str) or not isinstance(args, dict) or tools is not None and tool not in tools or raw["turn"] not in turns
            or raw["state"] not in ("new", "run", "ok", "changed", "warn", "error")):
        return None
    if locked(tool):
        args = {}
    elif tool == "run_processing" and not P.safe_algorithm(args):
        return None
    made = [{"id": str(m["id"]), "name": str(m["name"])[:200], "kind": str(m["kind"])} for m in raw["made"][:200]]
    inputs = {str(k): {"id": str(k), "name": str(v["name"])[:200], "kind": str(v["kind"]), "fields": [str(x) for x in (v.get("fields") or [])[:200]]}
              for k, v in raw["inputs"].items()}
    return {"id": int(raw["id"]), "tool": tool, "args": walk(args, lambda _p, v: "" if P._HIDDEN.search(v) else v), "turn": raw["turn"],
            "state": "new" if raw["state"] == "run" else raw["state"], "made": made,
            "extra": {k: str(v) for k, v in raw["extra"].items() if k in ("path", "folder", "layout")}, "inputs": inputs, "flow": [],
            "error": str(raw.get("error") or "")[:300], "seconds": None, "foreign": True}


class Diagram:
    def __init__(self):
        self.boxes, self.turns, self.pos = [], [], {}
        self.listeners = []
        self._id = self._turn_id = 0
        self._title = None
        self._offer = []             # [(paso, id de su caja, ¿se creó para esta propuesta?)]
        self._undo = []

    # ------------------------------------------------------------ avisos
    def changed(self):
        for f in list(self.listeners):
            try:
                f()
            except Exception:  # noqa: BLE001 - el dibujo nunca debe detener un paso
                pass

    def box(self, box_id):
        return next((b for b in self.boxes if b["id"] == box_id), None)

    def index(self):
        return {b["id"]: b for b in self.boxes}

    # ------------------------------------------------------------ lo que hace el chat
    def begin(self, title):
        """Otra petición. Su grupo aparece con su primera caja."""
        self._drop_offer()
        self._drop_left(("new",))
        self._title = " ".join(str(title or "").split())[:120]

    def _turn(self):
        if self._title is not None or not self.turns:
            self._turn_id += 1
            self.turns.append({"id": self._turn_id, "title": self._title or ""})
            self._title = None
        return self.turns[-1]["id"]

    def _new(self, tool, args, turn, state):
        self._id += 1
        box = {"id": self._id, "tool": tool, "args": args, "turn": turn, "state": state, "made": [], "extra": {}, "inputs": {},
               "flow": [], "error": "", "seconds": None}
        self.boxes.append(box)
        if len(self.boxes) > MAX_BOXES:
            self._forget(self.boxes[0]["id"])
        return box

    def _link(self, args, used):
        """Cambia los nombres de capa por su id o por la caja que las produjo; devuelve (argumentos, fichas de las capas)."""
        made, extra, infos = {}, {}, {}
        for b in self.boxes:
            made.update({m["id"]: ref(b["id"], k) for k, m in enumerate(b["made"], 1)})
            extra.update({v: ref(b["id"], k) for k, v in b["extra"].items()})

        def swap(path, value):
            key, info = key_of(path), used.get(value)
            if info and (P.layerish(key) or value == info["id"]):
                if info["id"] in made:
                    return made[info["id"]]
                infos[info["id"]] = info
                return info["id"]
            if value in extra and (key == "layout" or P.layerish(key) or P._is_path(value)):
                return extra[value]
            return value
        return walk(args, swap), infos

    def _drop_left(self, states):
        """Pasos del chat que no llegaron a hacer nada (plan detenido, intento que el modelo corrige)."""
        for b in [b for b in self.boxes if b.get("auto") and b["state"] in states and not b["made"]]:
            self._forget(b["id"])

    def propose(self, steps, used=()):
        """Un plan que espera «Aplicar»: sus cajas se ven punteadas. `used`: las capas que nombra cada paso."""
        self._drop_offer()
        if self._title is None:                    # sigue la misma petición: esto sustituye lo que falló
            self._drop_left(("new", "error"))
        ids = []
        for i, step in enumerate(steps):
            if P.SKIP.match(step.tool):
                ids.append(None)
                continue
            args, infos = self._link(step.args, used[i] if i < len(used) else {})

            def earlier(_path, value, i=i, ids=ids):
                m = _STEP.match(value)
                at = i - int(m[1]) if m else -1
                return ref(ids[at], int(m[2]) if m[2] else m[3]) if 0 <= at < i and ids[at] else value
            box = self._new(step.tool, walk(args, earlier), self._turn(), "offer")
            box.update(inputs=infos, auto=True)
            ids.append(box["id"])
        self._offer = [(s, i, True) for s, i in zip(steps, ids)]
        self.changed()
        return ids

    def bind(self, steps, ids):
        """El chat va a ejecutar cajas que ya existen."""
        self._drop_offer()
        self._offer = [(s, i, False) for s, i in zip(steps, ids)]

    def _drop_offer(self):
        offer, self._offer = self._offer, []
        for _s, i, mine in offer:
            b = self.box(i)
            if mine and b and b["state"] == "offer":
                self._forget(i)

    def reject(self):
        self._drop_offer()
        self.changed()

    def take(self, steps, used=()):
        """Los pasos empiezan a ejecutarse: devuelve la caja de cada uno (None = consulta que no se dibuja)."""
        if len(self._offer) != len(steps) or any(a[0] is not b for a, b in zip(self._offer, steps)):
            self.propose(steps, used)
        offer, self._offer = self._offer, []
        for _s, i, _mine in offer:
            b = self.box(i)
            if b:
                b["state"], b["error"] = "new", ""
                b.pop("foreign", None)
        self.changed()
        return [(i, not mine) for _s, i, mine in offer]

    def start(self, box_id):
        b = self.box(box_id)
        if b:
            b["state"], b["error"] = "run", ""
            self.changed()

    def done(self, box_id, args, used, made, extra, kinds=None, flow=(), seconds=None, warning="", keep=False):
        """Terminó. `made`: [(id, nombre)]; `keep`: la caja ya tenía sus datos (se ejecutó desde el diagrama).
        Devuelve los ids de las capas que había dado la vez anterior."""
        b = self.box(box_id)
        if b is None:
            return []
        old = [m["id"] for m in b["made"]]
        linked, infos = self._link(args, used)
        if not keep:
            b["args"] = linked
        b["inputs"].update(infos)
        b["made"] = [{"id": i, "name": n, "kind": (kinds or {}).get(i, "")} for i, n in made]
        b["extra"] = dict(extra or {})
        b["flow"], b["seconds"] = list(flow), seconds
        b["state"], b["error"] = ("warn", str(warning)) if warning else ("ok", "")
        self.changed()
        return [i for i in old if i not in {m["id"] for m in b["made"]}]

    def fail(self, box_id, error):
        b = self.box(box_id)
        if b:
            b["state"], b["error"] = "error", str(error)
            self.changed()

    def clear(self, undo=True):
        if undo and self.boxes:
            self.remember()
        self.boxes, self.turns, self.pos, self._offer, self._title = [], [], {}, [], None
        if not undo:
            self._undo = []
        self.changed()

    # ------------------------------------------------------------ conexiones
    def parents(self, box):
        out = []

        def look(_path, value):
            m = REF.match(value)
            if m and int(m[1]) not in out:
                out.append(int(m[1]))
            return value
        walk(box["args"], look)
        return out

    def descendants(self, box_ids):
        """Todo lo que depende de esas cajas, sin ellas."""
        found, grew = set(box_ids), True
        while grew:
            grew = False
            for b in self.boxes:
                if b["id"] not in found and found & set(self.parents(b)):
                    found.add(b["id"])
                    grew = True
        return found - set(box_ids)

    def order(self, box_ids=None):
        """Cajas en el orden en que se pueden ejecutar; a igualdad, el orden en que se hicieron."""
        left = [b for b in self.boxes if box_ids is None or b["id"] in box_ids]
        ids, out = {b["id"] for b in left}, []
        while left:
            nxt = next((b for b in left if not (set(self.parents(b)) & ids - {x["id"] for x in out})), None)
            if nxt is None:
                raise DiagramError("Hay cajas conectadas en círculo.")
            out.append(nxt)
            left.remove(nxt)
        return out

    def dirty(self):
        """Lo que falta ejecutar: cajas nuevas, cambiadas o con error, y lo que depende de ellas."""
        mine = {b["id"] for b in self.boxes if b["state"] in DIRTY and not locked(b["tool"])
                and not (b.get("auto") and b["state"] == "error")}      # lo que falló en el chat se repite sólo si se corrige o se pide
        return mine | {i for i in self.descendants(mine) if not locked(self.box(i)["tool"])}

    # ------------------------------------------------------------ edición
    def remember(self):
        self._undo.append(_copy((self.boxes, self.turns, self.pos)))
        del self._undo[:-40]

    def can_undo(self):
        return bool(self._undo)

    def undo(self):
        """Deshace el último cambio hecho en el diagrama. Lo que se ejecutó después conserva su resultado."""
        if not self._undo:
            return False
        now = self.index()
        self.boxes, self.turns, self.pos = self._undo.pop()
        for b in self.boxes:
            last = now.get(b["id"])
            if last and last["args"] == b["args"] and last["state"] == "changed" and last["made"] == b["made"]:
                continue                         # sólo estaba pendiente por el cambio que se deshace
            if last and last["args"] == b["args"]:
                b.update({k: last[k] for k in ("made", "extra", "flow", "state", "error", "seconds")})
            elif b["state"] == "ok" and last and last["made"] != b["made"]:
                b["state"] = "changed"
        self._offer = []
        self.changed()
        return True

    def add(self, tool, args=None, title="", at=None):
        self.remember()
        if title and (not self.turns or self.turns[-1]["title"] != title):
            self._title = title
        box = self._new(tool, dict(args or {}), self._turn(), "new")
        if at:
            self.pos["b%d" % box["id"]] = tuple(at)
        self.changed()
        return box["id"]

    def _forget(self, box_id):
        self.boxes = [b for b in self.boxes if b["id"] != box_id]
        used = {b["turn"] for b in self.boxes}
        self.turns = [t for t in self.turns if t["id"] in used]

    def remove(self, box_ids):
        """Quita cajas. Quien usaba su resultado se queda con la capa, si ya existe, o con el hueco."""
        self.remember()
        gone = {b["id"]: b for b in self.boxes if b["id"] in box_ids}
        for b in self.boxes:
            if b["id"] in gone or not set(self.parents(b)) & set(gone):
                continue

            def swap(_path, value, b=b):
                m = REF.match(value)
                if not m or int(m[1]) not in gone:
                    return value
                src = gone[int(m[1])]
                if m[3]:
                    return src["extra"].get(m[3], "")
                k = int(m[2])
                if k > len(src["made"]):
                    b["state"] = "changed"
                    return ""
                lay = src["made"][k - 1]
                b["inputs"][lay["id"]] = {"id": lay["id"], "name": lay["name"], "kind": lay["kind"], "fields": []}
                return lay["id"]
            b["args"] = walk(b["args"], swap)
        for i in gone:
            self._forget(i)
        self.changed()

    def set(self, box_id, path, value, info=None):
        """Cambia un dato de una caja. `info`: ficha de la capa elegida, para poder nombrarla después."""
        b, path = self.box(box_id), tuple(path)
        if b is None or get_in(b["args"], path) == value and type(get_in(b["args"], path)) is type(value):
            return False
        for v in value if isinstance(value, list) else [value]:
            m = REF.match(v) if isinstance(v, str) else None
            if m and (int(m[1]) == box_id or int(m[1]) in self.descendants([box_id])):
                raise DiagramError("No se puede: ese resultado depende de esta misma caja.")
        self.remember()
        set_in(b["args"], path, value)
        for x in info if isinstance(info, list) else [info] if info else []:
            b["inputs"][x["id"]] = x
        self.touch(box_id)
        b["auto"] = False
        self.changed()
        return True

    def touch(self, box_id):
        """La caja cambió: ella y lo que usa su resultado quedan por actualizar."""
        for i in {box_id} | self.descendants([box_id]):
            b = self.box(i)
            if b["state"] in ("ok", "warn", "error"):
                b["state"], b["error"] = "changed", ""

    def duplicate(self, box_id):
        src = self.box(box_id)
        self.remember()
        b = self._new(src["tool"], _copy(src["args"]), src["turn"], "new")
        b["inputs"] = _copy(src["inputs"])
        self.changed()
        return b["id"]

    # ------------------------------------------------------------ ejecutar
    def compile(self, box_ids, alive):
        """(pasos, ids de sus cajas) listos para el chat. `alive(id)`: ¿la capa sigue en el proyecto? Si falta el resultado de una
        caja que no se pidió, esa caja también se ejecuta."""
        ids, grew = set(box_ids), True
        while grew:
            grew = False
            for b in [self.box(i) for i in ids]:
                for path_ref in self._refs(b):
                    src = self.box(path_ref[0])
                    if src is None:
                        raise DiagramError("A «%s» le falta un dato: se quitó la caja que lo daba." % NAME[0](b))
                    if src["id"] not in ids and not self._ready(src, path_ref[1], alive):
                        ids.add(src["id"])
                        grew = True
        boxes = self.order(ids)
        if not boxes:
            raise DiagramError("No hay cajas que ejecutar.")
        if len(boxes) > P.MAX_STEPS:
            raise DiagramError("Son %d pasos y el máximo es %d. Ejecuta el diagrama por partes." % (len(boxes), P.MAX_STEPS))
        at, steps = {b["id"]: n for n, b in enumerate(boxes)}, []
        for n, b in enumerate(boxes):
            if locked(b["tool"]):
                raise DiagramError("«%s» lleva código, SQL o borra datos. Sólo se repite pidiéndolo en el chat." % NAME[0](b))

            def swap(path, value, n=n, b=b):
                m = REF.match(value)
                if not m:
                    if value in b["inputs"] and not alive(value):
                        raise DiagramError("La capa «%s» ya no está en el proyecto. Elige otra en la caja que la usa." % b["inputs"][value]["name"])
                    return value
                src, k = int(m[1]), int(m[2]) if m[2] else m[3]
                if src in at:
                    return "{paso-%d.%d}" % (n - at[src], k) if m[2] else "{paso-%d:%s}" % (n - at[src], k)
                box = self.box(src)
                return box["made"][k - 1]["id"] if m[2] else box["extra"][k]
            steps.append({"tool": b["tool"], "args": walk(b["args"], swap)})
        return steps, [b["id"] for b in boxes]

    def _refs(self, box):
        out = []

        def look(_path, value):
            m = REF.match(value)
            if m:
                out.append((int(m[1]), int(m[2]) if m[2] else m[3]))
            return value
        walk(box["args"], look)
        return out

    @staticmethod
    def _ready(box, k, alive):
        if isinstance(k, int):
            return k <= len(box["made"]) and alive(box["made"][k - 1]["id"])
        return bool(box["extra"].get(k))

    # ------------------------------------------------------------ procedimientos
    def records(self, info_of, box_ids=None):
        """Los pasos en la forma que guarda core/procedures.py. `info_of(id)`: ficha actual de una capa o None."""
        out, chosen = [], {b["id"] for b in self.boxes if box_ids is None or b["id"] in box_ids}
        for b in self.order(box_ids):
            inputs = {}

            def swap(path, value, b=b, inputs=inputs):
                m = REF.match(value)
                if m and int(m[1]) not in chosen:       # lo da una caja que no se guarda: es una capa de partida
                    src, k = self.box(int(m[1])), m[2] and int(m[2])
                    if not src or not k or k > len(src["made"]):
                        raise DiagramError("Una de las cajas usa el resultado de otra que no elegiste. Elige las dos.")
                    made = src["made"][k - 1]
                    inputs[made["id"]] = info_of(made["id"]) or dict(made, fields=[])
                    return made["id"]
                if m:
                    return "/sale/%s/%s" % (m[1], m[2] or m[3])
                if value in b["inputs"]:
                    inputs[value] = info_of(value) or b["inputs"][value]
                elif value == "" and P.layerish(key_of(path)):
                    raise DiagramError("Falta elegir una capa en una de las cajas.")
                return value
            args = walk(b["args"], swap)
            count = max([len(b["made"])] + [k for x in self.boxes for i, k in self._refs(x) if i == b["id"] and isinstance(k, int)])
            made = [("/sale/%d/%d" % (b["id"], k),) * 2 for k in range(1, count + 1)]
            out.append({"tool": b["tool"], "args": args, "inputs": inputs, "made": made,
                        "extra": {k: "/sale/%d/%s" % (b["id"], k) for k in ("path", "folder", "layout")}})
        if not out:
            raise DiagramError("El diagrama está vacío.")
        return out

    def load(self, proc, match=lambda entry: None):
        """Abre un procedimiento como cajas. `match(entrada de capa)`: ficha de la capa del proyecto que le sirve, o None."""
        self.remember()
        groups = proc.get("grupos") or [proc["nombre"]] * len(proc["pasos"])
        ids, values, infos, turns = [], {}, {}, {}
        for e in proc["entradas"]:
            if e["tipo"] == "capa":
                info = match(e)
                values[e["id"]] = info["id"] if info else ""
                if info:
                    infos[info["id"]] = info
            else:
                values[e["id"]] = e.get("valor")

        def fill(value):
            if isinstance(value, dict):
                return {k: fill(v) for k, v in value.items()}
            if isinstance(value, list):
                return [fill(v) for v in value]
            m = P.INPUT.match(value) if isinstance(value, str) else None
            if m and m[1] in values:
                return _copy(values[m[1]]) if values[m[1]] is not None else ""
            m = _STEP.match(value) if isinstance(value, str) else None
            if m:
                return ref(ids[len(ids) - int(m[1])], int(m[2]) if m[2] else m[3])
            return value
        for s, group in zip(proc["pasos"], groups):
            if group not in turns:
                self._title = group or proc["nombre"]
                turns[group] = self._turn()
            box = self._new(s["tool"], fill(s["args"]), turns[group], "new")
            box["inputs"] = {v: infos[v] for _k, v in P.refs(box["args"]) if v in infos}
            ids.append(box["id"])
        self.changed()
        return ids

    def groups(self, box_ids=None):
        """El título de la petición de cada caja, en el orden de `records`."""
        titles = {t["id"]: t["title"] for t in self.turns}
        return [titles.get(b["turn"], "") for b in self.order(box_ids)]

    # ------------------------------------------------------------ guardar con el proyecto
    def dump(self):
        """El diagrama como texto para el archivo del proyecto, o "" si no hay nada que guardar. No lleva código, SQL ni claves."""
        def clean(value, key=""):
            if P._SECRET.search(str(key)):
                return ""
            if isinstance(value, dict):
                return {str(k): clean(v, k) for k, v in value.items()}
            if isinstance(value, (list, tuple)):
                return [clean(v, key) for v in value]
            if value is None or isinstance(value, (bool, int, float, str)):
                return value
            return value.authid() if hasattr(value, "authid") else str(value)
        boxes = [dict({k: clean(b[k]) for k in ("id", "tool", "turn", "state", "made", "extra", "inputs")},
                      args={} if locked(b["tool"]) else clean(b["args"]), error=str(b["error"])[:300])
                 for b in self.boxes if b["state"] != "offer"]
        if not boxes:
            return ""
        text = json.dumps({"formato": 1, "cajas": boxes, "peticiones": self.turns, "lugares": self.pos}, ensure_ascii=False, separators=(",", ":"))
        return text if len(text) <= MAX_SAVED else ""

    def restore(self, text, tools=None):
        """Recupera el diagrama de un proyecto. El archivo puede ser ajeno: lo que no se entiende o no se permite se quita, y
        cada caja enseña su tarjeta la primera vez que se ejecuta (`foreign`). Devuelve cuántas cajas quedaron."""
        self.clear(False)
        try:
            data = json.loads(text) if len(text) <= MAX_SAVED else {}
            if data.get("formato") != 1:
                return 0
            turns = {int(t["id"]): " ".join(str(t["title"]).split())[:120] for t in data["peticiones"]}
            boxes, seen = [], set()
            for raw in data["cajas"][:MAX_BOXES]:
                b = _saved_box(raw, turns, tools)
                if b and b["id"] not in seen:
                    seen.add(b["id"])
                    boxes.append(b)
            for b in boxes:                                  # conexiones con cajas que ya no están
                b["args"] = walk(b["args"], lambda _p, v: "" if REF.match(v) and int(REF.match(v)[1]) not in seen else v)
            used = {b["turn"] for b in boxes}
            pos = {str(k)[:200]: (float(v[0]), float(v[1])) for k, v in list(data["lugares"].items())[:2000]}
            if any(not abs(x) < 1e6 for xy in pos.values() for x in xy):
                pos = {}
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError):
            return 0
        self.boxes, self.pos = boxes, pos
        self.turns = [{"id": i, "title": title} for i, title in sorted(turns.items()) if i in used]
        try:
            self.order()
        except DiagramError:
            self.clear(False)
            return 0
        self._id, self._turn_id = max(seen, default=0), max(turns, default=0)
        self.changed()
        return len(boxes)

    # ------------------------------------------------------------ dibujo
    def graph(self, missing=lambda box: (), makes=lambda box: False):
        """{"nodes": {clave: nodo}, "edges": [(desde, hasta, ruta del dato)], "bands": [grupo]}.

        `missing(caja)`: rutas de las capas obligatorias que faltan. `makes(caja)`: ¿dará una capa cuando se ejecute?"""
        nodes, edges, produced = {}, [], {}
        asked = {(i, k) for b in self.boxes for i, k in self._refs(b)}
        for b in self.order():
            key = "b%d" % b["id"]
            nodes[key] = {"key": key, "type": "step", "box": b, "turn": b["turn"]}
            outs = [("%s.%d" % (key, k), {"type": "layer", "layer": m["id"], "name": m["name"], "kind": m["kind"], "k": k})
                    for k, m in enumerate(b["made"], 1)]
            if len(outs) > MAX_PILLS:                      # muchas capas: las que se usan, las primeras y «+N»
                first = {k for k in range(1, MAX_PILLS)} | {k for i, k in asked if i == b["id"]}
                rest = [o for n, o in enumerate(outs, 1) if n not in first]
                outs = [o for n, o in enumerate(outs, 1) if n in first]
                if rest:
                    outs.append((key + "+", {"type": "more", "count": len(rest), "names": [o[1]["name"] for o in rest]}))
            waiting = {k for i, k in asked if i == b["id"] and isinstance(k, int) and k > len(b["made"])}
            if not b["made"] and makes(b):
                waiting.add(1)
            outs += [("%s.%d" % (key, k), {"type": "layer", "layer": None, "name": "", "kind": "", "k": k}) for k in sorted(waiting)]
            for k in ("layout", "folder", "path"):
                if b["extra"].get(k) and (k != "folder" or not b["extra"].get("path")) or (b["id"], k) in asked:
                    outs.append(("%s:%s" % (key, k), {"type": "file" if k != "layout" else "layout", "name": b["extra"].get(k, ""), "k": k}))
            produced[b["id"]] = outs
        for b in self.boxes:
            key = "b%d" % b["id"]
            seen = set()

            def look(path, value, b=b, key=key, seen=seen):
                m = REF.match(value)
                if m:
                    src = "b%s.%s" % (m[1], m[2]) if m[2] else "b%s:%s" % (m[1], m[3])
                elif value in b["inputs"]:
                    src = "l%d/%s" % (b["turn"], value)
                    nodes.setdefault(src, {"key": src, "type": "layer", "layer": value, "name": b["inputs"][value]["name"],
                                           "kind": b["inputs"][value]["kind"], "turn": b["turn"], "k": 0})
                else:
                    return value
                if src not in seen:
                    seen.add(src)
                    edges.append((src, key, path))
                return value
            walk(b["args"], look)
            for path in missing(b):
                src = "?%d/%s" % (b["id"], "/".join(map(str, path)))
                nodes[src] = {"key": src, "type": "hole", "path": tuple(path), "for": b["id"], "turn": b["turn"], "name": key_of(path)}
                edges.append((src, key, tuple(path)))
            for k, data in produced[b["id"]]:
                nodes[k] = dict(data, key=k, turn=b["turn"], **{"from": b["id"]})
                edges.append((key, k, None))
        edges = [e for e in edges if e[0] in nodes]
        self._place(nodes, edges)
        return {"nodes": nodes, "edges": edges, "bands": self._bands(nodes)}

    COL, ROW, STEP_W, STEP_H, PILL_W, PILL_H = 242, 48, 200, 66, 176, 36

    def _place(self, nodes, edges):
        """Columnas por profundidad (capa → paso → capa…); cada petición es una franja, de arriba abajo en el tiempo."""
        into, out = {}, {}
        for a, b, _p in edges:
            into.setdefault(b, []).append(a)
            out.setdefault(a, []).append(b)
        depth = {}
        for box in self.order():
            key = "b%d" % box["id"]
            sources = into.get(key, [])
            for s in sources:
                depth.setdefault(s, 0)
            depth[key] = max([depth[s] for s in sources], default=-1) + 1
            for k in out.get(key, []):
                depth[k] = depth[key] + 1
        for box in self.order():                           # las capas de partida, junto al paso que las usa
            for s in into.get("b%d" % box["id"], []):
                if nodes[s]["type"] in ("hole",) or s.startswith("l"):
                    depth[s] = min(depth[t] for t in out[s]) - 1
        placed, above = [], 0                              # (izquierda, derecha, abajo) de las franjas ya puestas
        for turn in [t["id"] for t in self.turns]:
            taken, y = {}, {}

            def put(key, want, taken=taken, y=y):
                half = (self.STEP_H if nodes[key]["type"] == "step" else self.PILL_H) / 2.0 + 7
                busy = sorted(taken.setdefault(depth[key], []))
                spots = [want] + [e for a, b in busy for e in (a - half, b + half)]
                free = [s for s in spots if all(s + half <= a + .01 or s - half >= b - .01 for a, b in busy)]
                y[key] = min(free, key=lambda s: (abs(s - want), -s))
                taken[depth[key]].append((y[key] - half, y[key] + half))

            for box in self.order():
                key = "b%d" % box["id"]
                if box["turn"] != turn:
                    continue
                sources = [s for s in into.get(key, []) if nodes[s]["turn"] == turn]
                known = [y[s] for s in sources if s in y]
                fresh = [s for s in sources if s not in y]
                bottom = max([b for col in taken.values() for _a, b in col], default=0)
                size = max(self.STEP_H, len(fresh) * self.ROW, len(out.get(key, [])) * self.ROW)
                want = sum(known) / len(known) if known else bottom + size / 2.0
                put(key, want)
                for group in (fresh, out.get(key, [])):
                    for i, k in enumerate(group):
                        if k not in y:
                            put(k, y[key] + (i - (len(group) - 1) / 2.0) * self.ROW)
            if not y:
                continue
            left, right = min(depth[k] for k in y), max(depth[k] for k in y)      # al lado de la anterior si a lo ancho no se enciman
            top = max([b for a, z, b in placed if a <= right and z >= left] + [above])
            above = top
            low = min(a for col in taken.values() for a, _b in col)
            high = max(b for col in taken.values() for _a, b in col)
            for k, v in y.items():
                n = nodes[k]
                w, h = (self.STEP_W, self.STEP_H) if n["type"] == "step" else (self.PILL_W, self.PILL_H)
                x = depth[k] * self.COL + (self.STEP_W - w) / 2.0
                n.update(w=w, h=h, x=x, y=top + v - low - h / 2.0)
                if k in self.pos:
                    n["x"], n["y"] = self.pos[k]
            placed.append((left, right, top + high - low + 62))

    def _bands(self, nodes):
        out = []
        for t in self.turns:
            mine = [n for n in nodes.values() if n["turn"] == t["id"]]
            if mine:
                x, y = min(n["x"] for n in mine) - 16, min(n["y"] for n in mine) - 32
                out.append({"id": t["id"], "title": t["title"], "x": x, "y": y, "w": max(n["x"] + n["w"] for n in mine) + 16 - x,
                            "h": max(n["y"] + n["h"] for n in mine) + 14 - y})
        return out


LIVE = Diagram()

# --------------------------------------------------------------------------- frases del chat
_ASK = re.compile(r"(?:por favor )?(?:abr(?:e|eme|ir)|muestra(?:me)?|ensena(?:me)?|(?:quiero )?ver|dibuja(?:me)?|open|show(?: me)?|draw|"
                  r"abr[ae]|mostr[ae]|desenhe|ouvre|montre|dessine|mostrar)(?: (?:el|la|un|mi|tu|the|a|my|your|o|um|meu|le|mon|ton))? "
                  r"(?:diagrama|mapa mental|modelador(?: visual)?|diagram|mind map|flowchart|modeler|modelador|diagramme|carte mentale)\b"
                  r"(?P<rest>.*)")
_REST = re.compile(r"(?: (?:de|del|do|da|du|of|with|con|com|avec|d))?(?: (?:los|las|lo|the|os|as|les|tus|your|seus))?"
                   r"(?: (?:owen|pasos|steps|passos|etapas|etapes|flujo|flow|proceso|process|que hiciste|que has hecho|conversacion|conversation|conversa))*"
                   r"(?: (?:de|do|d) owen)?(?: por favor| please)?")
_NAMED = re.compile(r"\b(?:procedimiento|procedure|procedimento)\b\s*[«\"“']?(?P<name>[^«»\"”']+?)[»\"”']?\s*[.!]*$", re.I)

_AS_ONE = re.compile(r"\b(?:procedimiento|procedure|procedimento)\s*[«\"“']?(?P<name>[^«»\"”']+?)[»\"”']?\s+"
                     r"(?:como|as|comme|em|en) (?:un |a |um )?(?:diagrama|diagram|diagramme|mapa mental)\s*[.!]*$", re.I)


_WHAT = r"(?:diagrama|mapa mental|diagram|mind map|flowchart|diagramme|carte mentale)(?: de flujo| visual)?"
_MAKE = (r"(?:(?:me |podrias |puedes |quiero (?:que me )?|can you |could you )*(?:ha(?:z|zme|cer|cerme|ces|gas)|arma(?:me)?|crea(?:me)?|genera(?:me)?|dibuja(?:me)?|pon(?:me|lo|los)?|"
         r"pasa(?:me|lo|los)?|convierte(?:lo|los)?|muestra(?:me|lo|los)?|ensena(?:me|lo|los)?|abre|ver(?:lo|los)?|make|create|draw|show(?: me)?|put|turn|"
         r"faca|crie|mostre|desenhe|coloque|fais|cree|montre|dessine|mets) )")
_DONE = (r"(?:(?:los|las|tus|esos|estos|the|your|those|these|os|seus|esses|les|tes|ces) (?:ultimos |last )?(?:pasos|steps|passos|etapas|etapes)"
         r"(?: (?:que )?(?:hiciste|has hecho|acabas de hacer|seguiste|hizo owen|you (?:did|took|made)|voce fez|que tu as faites))?|"
         r"(?:todo )?(?:lo que|eso que|what|o que|que|ce que) (?:hiciste|has hecho|acabas de hacer|hicimos|hizo owen|you did|you just did|voce fez|tu as fait))")
_FROM_DONE = re.compile(r"(?:por favor |please )?(?:%s(?:(?:un|el|a|the|um|o|le) )?%s (?:de|con|of|with|do|da|com|avec) ?%s|"
                        r"%s?%s (?:como|en|as|in|into|em|comme|dans) (?:(?:un|el|a|the|um|o|le) )?%s)(?: (?:por favor|please))?"
                        % (_MAKE, _WHAT, _DONE, _MAKE, _DONE, _WHAT))


def wants(text):
    """¿Pide ver el diagrama? None = no; "" = el de esta conversación; o el nombre de un procedimiento para abrirlo como diagrama.
    «Abre el diagrama ombrotérmico» o «diagrama de pastel» no son esto."""
    n = re.sub(r"[^\w ]+", " ", normalize(text))
    as_one = _AS_ONE.search(text)
    if as_one:
        return as_one["name"].strip()
    if _FROM_DONE.fullmatch(" ".join(n.split())):
        return ""
    m = _ASK.fullmatch(" ".join(n.split()))
    if m is None:
        return None
    if re.search(r"\b(?:procedimiento|procedure|procedimento)\b", m["rest"]):
        name = _NAMED.search(text)
        return name["name"].strip() if name else None
    return "" if _REST.fullmatch(m["rest"]) else None


_RUN = re.compile(r"(?:por favor |please )?(?:(?:puedes |quiero que |can you |pode )?(?:ejecut(?:a|ar|es|e)|corr(?:e|er|as|a)|ha(?:z|cer|gas)|realiza(?:r)?|repit(?:e|a|as)|repetir|"
                  r"actualiza(?:r)?|run|execute|do|rerun|update|execut(?:a|ar)|roda(?:r)?|faca|faire|fais|lance(?:r)?|executez|relance))"
                  r"(?P<all1> todo| toda| all| tudo| tout)? (?:(?:lo que (?:esta|hay|puse|arme) en|los pasos|las cajas|los cambios|the steps (?:in|of)|os passos|les etapes) )?"
                  r"(?:(?:el|del|de mi|mi|tu|este|ese|the|my|this|o|do|meu|le|du|mon|ce) )?(?:diagrama|mapa mental|diagram|mind map|diagramme|carte mentale)"
                  r"(?P<all2> completo| entero| todo| completa| from scratch| inteiro| complet| en entier| desde el principio| desde cero)?"
                  r"(?: (?:otra vez|de nuevo|again|de novo|a nouveau|encore))?(?: (?:por favor|please|s il te plait))?")
_IT = re.compile(r"(?:ya |ahora |ok |listo |si )*(?:ejecutalo|ejecutala|ejecutalos|correlo|correlos|hazlo|hazlos|run it|do it|execute o|roda isso|execute le|lance le)(?: (?:ya|ahora|now|por favor|please))*")


def wants_run(text, waiting=False):
    """¿Pide ejecutarlo? None = no; "all" = completo; "" = lo que falta (o todo, si no falta nada), igual que el botón.
    `waiting`: el diagrama está a la vista con cajas por ejecutar; entonces «ejecútalo» o «hazlo» también se refieren a él."""
    n = " ".join(re.sub(r"[^\w ]+", " ", normalize(text)).split())
    m = _RUN.fullmatch(n)
    if m:
        return "all" if m["all1"] or m["all2"] else ""
    return "" if waiting and _IT.fullmatch(n) else None


_SAVE = re.compile(r"^\W*(?:por favor |please )?(?:guard(?:a|ar|ame)|salva(?:r)?|save|enregistre(?:r)?|sauvegarde(?:r)?)(?: (?:el|mi|este|the|my|this|o|meu|le|mon|ce))? "
                   r"(?:diagrama|mapa mental|diagram|mind map|diagramme|carte mentale)\b(?P<rest>.*)$", re.I | re.S)


def wants_save(text):
    """¿Pide guardarlo? None = no; ("imagen", ""); o ("nombre", el que dijo o "" para preguntarlo)."""
    m = _SAVE.match(" ".join(text.split()))
    if not m:
        return None
    rest = m["rest"].strip(" .!¡")
    if re.search(r"\b(?:imagen|png|foto|image|picture|imagem)\b", rest, re.I):
        return "imagen", ""
    quoted = re.search(r"[«\"“'](?P<n>[^«»\"”']+)[»\"”']", rest)
    if quoted:
        return "nombre", quoted["n"].strip()
    name = re.match(r"(?:de pasos )?(?:con el nombre(?: de)?|con nombre|como(?: un)?(?: procedimiento)?|as(?: a procedure)?|named|com o nome|comme)\b\s*(?P<n>.*)$", rest, re.I)
    if name:
        return "nombre", name["n"].strip()
    return ("nombre", "") if not rest or re.fullmatch(r"(?:de pasos|de owen|por favor|please)", rest, re.I) else None
