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
        """Valida y completa argumentos. Lanza ToolError con mensaje legible."""
        if args is None:
            args = {}
        if not isinstance(args, dict):
            raise ToolError("Los argumentos de '%s' deben ser un objeto." % self.name)
        if self.aliases:
            args = dict(args)
            for alias, real in self.aliases.items():
                if alias in args and real not in args:
                    args[real] = args.pop(alias)
        known = {p.name for p in self.params}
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
            value = args[p.name]
            expected = _TYPES[p.type]
            if p.type == "integer" and isinstance(value, float) and value.is_integer():
                value = int(value)
            if p.type == "number" and isinstance(value, str):
                try:
                    value = float(value)
                except ValueError:
                    pass
            if p.type == "array" and isinstance(value, (str, int, float)):
                value = [value]
            if isinstance(value, bool) and p.type in ("integer", "number"):
                raise ToolError("'%s' debe ser numérico." % p.name)
            if not isinstance(value, expected):
                raise ToolError("'%s' debe ser de tipo %s." % (p.name, p.type))
            if p.enum and value not in p.enum:
                raise ToolError("'%s' debe ser uno de: %s" % (p.name, ", ".join(map(str, p.enum))))
            clean[p.name] = value
        return clean

    def describe(self):
        parts = []
        for p in self.params:
            enum = "=" + "|".join(map(str, p.enum)) if p.enum else ""
            parts.append("%s%s:%s%s" % (p.name, "" if p.required else "?", p.type, enum))
        return "- %s(%s) [%s]: %s" % (self.name, ", ".join(parts), self.risk, self.description)


class ToolRegistry:
    def __init__(self):
        self._tools = {}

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
        return tool.func(**clean)
