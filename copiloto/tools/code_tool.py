"""Modo avanzado (opcional): ejecutar código PyQGIS escrito por el modelo, como «execute_code» de un MCP.

Desactivado por defecto. Cuando está activo, el código SIEMPRE se muestra completo y se
ejecuta sólo si el usuario lo confirma. No se puede deshacer automáticamente.
"""

import contextlib
import io
import traceback

from .registry import Param, ToolError

RISK_CODE = "code"
MAX_OUTPUT = 3000


def enabled():
    try:
        from ..core import settings
        return settings.code_enabled()
    except Exception:  # noqa: BLE001
        return False


def register(qtools):
    reg = qtools.registry

    @reg.tool("run_pyqgis",
              "ÚLTIMO RECURSO si ninguna otra herramienta sirve: ejecuta código Python/PyQGIS en QGIS. "
              "Disponibles: iface, project (QgsProject), canvas, processing y todo qgis.core. "
              "Usa print() para devolver información. No borres ni sobrescribas archivos.",
              [Param("code", "string", "código Python completo"),
               Param("explanation", "string", "qué hace el código, en una frase")], risk=RISK_CODE)
    def run_pyqgis(code, explanation):
        if not enabled():
            raise ToolError("El modo código está desactivado. Actívalo en «Modelo…» si quieres permitirlo.")
        import processing
        import qgis.core as qcore
        from qgis.core import QgsProject
        namespace = {name: getattr(qcore, name) for name in dir(qcore) if name.startswith("Qgs") or name == "Qgis"}
        namespace.update({"iface": qtools.iface, "project": QgsProject.instance(),
                          "canvas": qtools.iface.mapCanvas(), "processing": processing, "__name__": "copiloto_code"})
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                exec(compile(code, "<copiloto>", "exec"), namespace)  # noqa: S102 - confirmado por el usuario
        except Exception:  # noqa: BLE001
            tb = traceback.format_exc(limit=3)
            raise ToolError("El código falló:\n%s" % tb[-MAX_OUTPUT:])
        finally:
            qtools.iface.mapCanvas().refresh()
        text = out.getvalue()
        return {"message": "Código ejecutado: %s" % explanation,
                "output": text[-MAX_OUTPUT:] if text else "(sin salida)"}

    return reg
