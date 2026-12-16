"""Protocolo estructurado entre el modelo y el complemento.

El modelo SIEMPRE responde con un objeto JSON:

    {"action": "tools",  "message": "...", "steps": [{"tool": "...", "args": {...}}]}
    {"action": "ask",    "message": "pregunta aclaratoria"}
    {"action": "answer", "message": "respuesta final al usuario"}
"""

import json
import re

ACTIONS = ("tools", "ask", "answer")

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": list(ACTIONS)},
        "message": {"type": "string"},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tool": {"type": "string"},
                    "args": {"type": "object"},
                },
                "required": ["tool", "args"],
            },
        },
    },
    "required": ["action", "message"],
}


def response_schema(tool_names=None):
    """Esquema de respuesta que además limita 'tool' a las herramientas existentes.

    Con decodificación restringida (llama.cpp/Ollama) el modelo ya no puede inventar nombres de herramienta,
    que era una causa frecuente de reintentos.
    """
    if not tool_names:
        return RESPONSE_SCHEMA
    import copy
    schema = copy.deepcopy(RESPONSE_SCHEMA)
    schema["properties"]["steps"]["items"]["properties"]["tool"]["enum"] = sorted(tool_names)
    return schema


class ParseError(Exception):
    pass


class UnknownToolError(ParseError):
    """El modelo pidió una herramienta que esta versión de Owen no tiene (ver core/plugin_update.py)."""

    def __init__(self, message, name):
        super().__init__(message)
        self.name = name


class Step:
    def __init__(self, tool, args):
        self.tool = tool
        self.args = args or {}

    def to_dict(self):
        return {"tool": self.tool, "args": self.args}

    def __repr__(self):
        return "Step(%r, %r)" % (self.tool, self.args)


class ModelResponse:
    def __init__(self, action, message="", steps=None):
        self.action = action
        self.message = message or ""
        self.steps = steps or []


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def _extract_json(text):
    text = _FENCE.sub("", text.strip())
    try:
        return json.loads(text)
    except ValueError:
        pass
    # Último recurso: primer objeto {...} balanceado del texto.
    start = text.find("{")
    if start < 0:
        raise ParseError("La respuesta no contiene JSON.")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except ValueError as exc:
                    raise ParseError("JSON inválido: %s" % exc)
    raise ParseError("JSON incompleto.")


def parse_response(text, known_tools=None):
    data = _extract_json(text or "")
    if not isinstance(data, dict):
        raise ParseError("Se esperaba un objeto JSON.")
    action = data.get("action")
    # Tolerancia: algunos modelos devuelven {"tool": ..., "args": ...} directamente.
    if action is None and "tool" in data:
        data = {"action": "tools", "message": "", "steps": [data]}
        action = "tools"
    if action not in ACTIONS:
        raise ParseError("'action' debe ser una de %s." % ", ".join(ACTIONS))
    message = data.get("message") or ""
    if not isinstance(message, str):
        message = str(message)
    steps = []
    if action == "tools":
        raw_steps = data.get("steps") or []
        if not isinstance(raw_steps, list) or not raw_steps:
            raise ParseError("La acción 'tools' requiere una lista 'steps' no vacía.")
        for raw in raw_steps:
            if not isinstance(raw, dict) or not isinstance(raw.get("tool"), str):
                raise ParseError("Cada paso necesita 'tool' (texto) y 'args' (objeto).")
            name = raw["tool"].strip()
            if known_tools is not None and name not in known_tools:
                raise UnknownToolError("Herramienta desconocida '%s'. Disponibles: %s"
                                       % (name, ", ".join(sorted(known_tools))), name)
            args = raw.get("args") or {}
            if not isinstance(args, dict):
                raise ParseError("'args' de '%s' debe ser un objeto." % name)
            steps.append(Step(name, args))
    elif not message.strip():
        raise ParseError("Las acciones 'ask' y 'answer' requieren 'message'.")
    return ModelResponse(action, message, steps)
