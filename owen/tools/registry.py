"""Registro de herramientas tipadas (sin dependencias de QGIS).

Cada herramienta declara sus parámetros y su nivel de riesgo:

- ``read``: sólo lectura; se ejecuta automáticamente.
- ``view``: cambia la vista/selección pero no los datos ni el estilo; automática.
- ``edit``: cambia estilo, filtros o crea capas; requiere confirmación.
"""

RISK_READ = "read"
RISK_VIEW = "view"
RISK_EDIT = "edit"
AUTO_RISKS = (RISK_READ, RISK_VIEW)

_TYPES = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
}


# Nombres que los modelos usan en lugar del parámetro real (sólo se aplican si la herramienta tiene el real).
GLOBAL_ALIASES = {
    "capa": "layer", "layer_id": "layer", "layer_name": "layer", "layername": "layer", "nombre_capa": "layer",
    "input": "layer", "input_layer": "layer",
    "campo": "field", "field_name": "field", "column": "field", "columna": "field", "atributo": "field",
    "valores": "values", "value": "values", "valor": "values",
    "expresion": "expression", "filter": "expression", "filtro": "expression", "where": "expression",
    "condicion": "expression", "query": "expression",
    "colour": "color", "nombre": "name", "nuevo_nombre": "new_name", "newname": "new_name",
    "ruta": "path", "archivo": "path", "file": "path", "filename": "path", "output_path": "path",
    "formato": "format", "texto": "text", "titulo": "title", "escala": "scale", "opacidad": "opacity",
    "transparencia": "opacity", "rampa": "ramp", "color_ramp": "ramp", "clases": "classes", "metodo": "method",
    "limite": "limit", "distancia": "distance_m", "distance": "distance_m", "posicion": "position",
    "salida": "output_name", "output": "output_name", "nombre_salida": "output_name",
}
_TRUE = ("true", "verdadero", "si", "sí", "yes", "1", "on", "activado")
_FALSE = ("false", "falso", "no", "0", "off", "desactivado")


def _plain(text):
    import unicodedata
    text = unicodedata.normalize("NFKD", str(text))
    return "".join(c for c in text if not unicodedata.combining(c)).strip().lower()


def _closest_name(key, candidates):
    """Parámetro real que corresponde a `key` salvo mayúsculas, guiones o un error de dedo; si no, None."""
    import difflib
    squash = lambda t: _plain(t).replace("_", "").replace("-", "").replace(" ", "")  # noqa: E731
    k = squash(key)
    for cand in candidates:
        if squash(cand) == k:
            return cand
    close = [c for c in candidates if len(k) >= 5 and difflib.SequenceMatcher(None, k, squash(c)).ratio() >= 0.86]
    return close[0] if len(close) == 1 else None


def _closest_enum(value, enum):
    import difflib
    if not isinstance(value, str):
        return None
    v = _plain(value)
    options = [(e, _plain(e)) for e in enum if isinstance(e, str)]
    for e, n in options:
        if n == v:
            return e
    inside = [e for e, n in options if n and (n in v.split() or v in n.split())]
    if len(inside) == 1:
        return inside[0]
    close = [e for e, n in options if difflib.SequenceMatcher(None, v, n).ratio() >= 0.8]
    return close[0] if len(close) == 1 else None


def _coerce(value, type_):
    """Convierte lo evidente al tipo declarado («5» → 5, «sí» → True, 3 → «3», valor suelto → lista)."""
    if type_ == "integer":
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, str):
            try:
                number = float(value.replace(",", ".").strip())
                return int(number) if number.is_integer() else value
            except ValueError:
                return value
    elif type_ == "number" and isinstance(value, str):
        try:
            return float(value.replace(",", ".").strip())
        except ValueError:
            pass
        import re
        scale = re.fullmatch(r"\s*1\s*:\s*(\d{1,3}(?:[ .,]\d{3})+|\d+)\s*", value)
        if scale:                                # «1:50 000» → 50000 (escalas)
            return float(re.sub(r"[ .,]", "", scale.group(1)))
        return value
    elif type_ == "boolean" and isinstance(value, str):
        v = _plain(value)
        return True if v in _TRUE else False if v in _FALSE else value
    elif type_ == "boolean" and isinstance(value, int) and not isinstance(value, bool) and value in (0, 1):
        return bool(value)
    elif type_ == "string" and isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)
    elif type_ == "string" and isinstance(value, list) and len(value) == 1 and isinstance(value[0], str):
        return value[0]
    elif type_ == "array" and isinstance(value, (str, int, float)) and not isinstance(value, bool):
        return [value]
    elif type_ == "object" and isinstance(value, str):
        import json
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else value
        except ValueError:
            return value
    return value


class ToolError(Exception):
    """Error accionable que se muestra al usuario y se devuelve al modelo."""


class Param:
    def __init__(self, name, type_, description, required=True, default=None, enum=None):
        self.name = name
        self.type = type_
        self.description = description
        self.required = required
        self.default = default
        self.enum = enum


class Tool:
    def __init__(self, name, description, params, risk, func, aliases=None):
        self.name = name
        self.description = description
        self.params = params
        self.risk = risk
        self.func = func
        self.aliases = aliases or {}

    def validate(self, args):
        """Valida y completa argumentos. Lanza ToolError con mensaje legible.

        Es tolerante con los deslices típicos de un modelo pequeño: nombres de parámetro en español o
        parecidos («capa», «layer_name», «campo»), números y booleanos escritos como texto, y valores de una
        lista cerrada con otra grafía («Arriba», «hasta arriba»). Lo que no se puede interpretar sí es un error.
        """
        if args is None:
            args = {}
        if not isinstance(args, dict):
            raise ToolError("Los argumentos de '%s' deben ser un objeto." % self.name)
        known = {p.name for p in self.params}
        args = dict(args)
        # El modelo a veces anida los argumentos: {"action": …, "parameters": {"complemento": …}}. Si la
        # herramienta no tiene un parámetro con ese nombre, se aplanan (sin pisar lo que ya venía arriba).
        for wrap in ("parameters", "params", "parametros", "args", "arguments"):
            inner = args.get(wrap)
            if wrap not in known and isinstance(inner, dict):
                del args[wrap]
                for k, v in inner.items():
                    args.setdefault(k, v)
        for alias, real in list(self.aliases.items()) + list(GLOBAL_ALIASES.items()):
            if alias in args and alias not in known and real in known and real not in args:
                args[real] = args.pop(alias)
        for key in [k for k in args if k not in known]:
            match = _closest_name(key, known - set(args))
            if match is not None:
                args[match] = args.pop(key)
            elif args[key] in (None, "", [], {}):
                del args[key]  # relleno vacío inventado por el modelo
        unknown = sorted(set(args) - known)
        if unknown:
            raise ToolError("Parámetros desconocidos para '%s': %s. Usa sólo: %s"
                            % (self.name, ", ".join(unknown), ", ".join(p.name for p in self.params)))
        clean = {}
        for p in self.params:
            if p.name not in args or args[p.name] in (None, ""):
                if p.required:
                    raise ToolError("Falta el parámetro obligatorio '%s' en '%s'." % (p.name, self.name))
                clean[p.name] = p.default
                continue
            value = _coerce(args[p.name], p.type)
            expected = _TYPES[p.type]
            if isinstance(value, bool) and p.type in ("integer", "number"):
                raise ToolError("'%s' debe ser numérico." % p.name)
            if not isinstance(value, expected):
                raise ToolError("'%s' debe ser de tipo %s." % (p.name, p.type))
            if p.enum and value not in p.enum:
                value = _closest_enum(value, p.enum)
                if value is None:
                    raise ToolError("'%s' debe ser uno de: %s" % (p.name, ", ".join(map(str, p.enum))))
            clean[p.name] = value
        return clean

    def signature(self):
        parts = []
        for p in self.params:
            enum = "=" + "|".join(map(str, p.enum)) if p.enum else ""
            parts.append("%s%s:%s%s" % (p.name, "" if p.required else "?", p.type, enum))
        return "- %s(%s) [%s]" % (self.name, ", ".join(parts), self.risk)

    def describe(self):
        return self.signature() + ": " + self.description


class ToolRegistry:
    def __init__(self):
        self._tools = {}
        self.quiet = None          # función(activar): calla las ventanas de QGIS mientras trabaja una herramienta
        self.on_done = None        # aviso de cada operación terminada (bitácora); las que llama otra herramienta no cuentan
        self._depth = 0

    def register(self, tool):
        self._tools[tool.name] = tool
        return tool

    def tool(self, name, description, params=(), risk=RISK_READ, aliases=None):
        """Decorador para registrar funciones como herramientas."""
        def deco(func):
            self.register(Tool(name, description, list(params), risk, func, aliases))
            return func
        return deco

    def get(self, name):
        tool = self._tools.get(name)
        if tool is None:
            raise ToolError("Herramienta desconocida: '%s'." % name)
        return tool

    def names(self):
        return list(self._tools)

    def risk_of(self, name):
        return self.get(name).risk

    def describe_all(self):
        return "\n".join(t.describe() for t in self._tools.values())

    def describe_some(self, names):
        return "\n".join(self._tools[n].describe() for n in names if n in self._tools)

    def execute(self, name, args):
        tool = self.get(name)
        clean = tool.validate(args)
        self._depth += 1
        if self.quiet is not None and self._depth == 1:
            self.quiet(True)
        try:
            result = tool.func(**clean)
        except ToolError as exc:
            from ..core.friendly import polish
            text = polish(str(exc))
            if text == str(exc):
                raise
            raise ToolError(text) from exc
        except Exception as exc:  # noqa: BLE001 - red, archivos bloqueados, disco lleno…: mensaje claro
            from ..core.friendly import message
            text = message(exc)
            if text is None:
                raise
            raise ToolError(text) from exc
        finally:
            self._depth -= 1
            if self.quiet is not None and not self._depth:
                self.quiet(False)
        if self.on_done is not None and not self._depth:
            try:
                self.on_done(name, clean, result)
            except Exception:  # noqa: BLE001 - la bitácora nunca debe echar a perder un resultado
                pass
        return result
