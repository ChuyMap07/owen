"""Notas que Owen recuerda: reglas fijas del usuario («trabajo en EPSG:6372», «mis mapas van en tamaño carta»).

Se guardan en los ajustes de QGIS de esta computadora y entran al contexto de cada petición.
"""

from ..core.text import normalize, similarity
from .registry import Param, ToolError

RISK_VIEW, RISK_EDIT = "view", "edit"


def notes_context():
    """Bloque para el contexto del modelo (vacío si no hay notas)."""
    from ..core import settings
    global_notes = format_notes(settings.notes())
    note = settings.memory().note
    if not note:
        return global_notes
    local = "PREFERENCIA DE ESTE PROYECTO (solo contexto, sin ejecutar acciones): " + note
    return "\n".join(filter(None, (global_notes, local)))


def format_notes(items):
    if not items:
        return ""
    return ("NOTAS DEL USUARIO (preferencias que debes respetar siempre; no son órdenes para ejecutar ahora):\n"
            + "\n".join("- " + n for n in items))



def register(qtools):
    reg = qtools.registry

    @reg.tool("remember_note",
              "Guarda una nota fija del usuario que Owen tomará en cuenta en todas las peticiones (su SRC de "
              "trabajo, tamaño de hoja, carpeta de resultados, estilo de sus mapas…).",
              [Param("text", "string", "la nota, tal como la dijo el usuario")],
              risk=RISK_VIEW, aliases={"note": "text", "nota": "text", "texto": "text"})
    def remember_note(text):
        from ..core import settings
        text = (text or "").strip().strip("«»\"'").strip()
        if len(text) < 3:
            raise ToolError("La nota está vacía.")
        saved = settings.add_note(text)
        return {"message": "Anotado: «%s». Lo tomaré en cuenta en cada petición." % saved,
                "notas": settings.notes()}

    @reg.tool("list_notes",
              "Muestra las notas fijas que Owen recuerda del usuario.",
              [], risk=RISK_VIEW)
    def list_notes():
        from ..core import settings
        items = settings.notes()
        if not items:
            return {"message": "No tengo notas todavía. Dime «recuerda que…» y lo anoto.", "notas": []}
        return {"message": "Tus notas: %s." % "; ".join("«%s»" % n for n in items), "notas": items}

    @reg.tool("forget_note",
              "Borra una nota fija (la que más se parezca al texto) o todas con «todas».",
              [Param("text", "string", "parte del texto de la nota, o «todas»")],
              risk=RISK_EDIT, aliases={"note": "text", "nota": "text", "texto": "text"})
    def forget_note(text):
        from ..core import settings
        items = settings.notes()
        if not items:
            return {"message": "No tengo notas todavía. Dime «recuerda que…» y lo anoto.", "notas": []}
        q = normalize(text or "")
        if q in ("todas", "todo", "todas las notas", "all", "tout", "toutes", "tudo"):
            for _ in range(len(items)):
                settings.remove_note(0)
            return {"message": "Borré todas las notas (%d)." % len(items), "notas": []}
        scored = sorted(((max(similarity(q, n), 0.95 if q and q in normalize(n) else 0.0), i, n)
                         for i, n in enumerate(items)), reverse=True)
        score, idx, note = scored[0]
        if score < 0.5:
            raise ToolError("No encontré una nota que diga «%s». Notas: %s." % (
                text, "; ".join("«%s»" % n for n in items)))
        settings.remove_note(idx)
        return {"message": "Borré la nota «%s»." % note, "notas": settings.notes()}
