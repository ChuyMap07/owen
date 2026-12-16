"""Modo clase (A3): activarlo o desactivarlo desde el chat y «¿cómo lo hago a mano?» (guía del último turno)."""

from qgis.core import QgsProject

from ..core import settings, teach
from ..core.i18n import tr
from .registry import RISK_READ, RISK_VIEW, Param


def _name_of(ref):
    layer = QgsProject.instance().mapLayer(ref) if isinstance(ref, str) else None
    return layer.name() if layer is not None else ref


def register(qtools):
    reg = qtools.registry

    @reg.tool("set_class_mode",
              "Activa o desactiva el modo clase: Owen explica cada paso que hace (qué y por qué) y al final da los "
              "pasos para hacerlo a mano en QGIS.",
              [Param("enabled", "boolean", "true = activar, false = desactivar", required=False, default=True)],
              risk=RISK_VIEW, aliases={"on": "enabled", "activar": "enabled", "active": "enabled"})
    def set_class_mode(enabled=True):
        on = bool(enabled)
        settings.set_class_mode(on)
        if on:
            return {"message": "Modo clase activado: en cada paso te explico qué hago y por qué, y al final te doy "
                               "los pasos para hacerlo a mano en QGIS. Para quitarlo: «desactiva el modo clase»."}
        return {"message": "Modo clase desactivado."}

    @reg.tool("explain_last_steps",
              "Explica lo que Owen hizo en la petición anterior (qué y por qué) y da los pasos para hacerlo a mano "
              "en QGIS, con los menús.", [], risk=RISK_READ)
    def explain_last_steps():
        steps = teach.LAST["steps"]
        lang = teach.LANG[0]
        if not steps:
            return {"message": tr("Todavía no he hecho nada en esta conversación que pueda explicar. Pídeme una "
                                  "tarea y luego «¿cómo lo hago a mano?».", lang)}
        text = teach.explain_all(steps, _name_of, teach.LAST["titles"], lang)
        return {"message": text or tr("Lo último que hice sólo fueron consultas: no hay pasos que explicar.", lang),
                "translated": True}
