"""Código PyQGIS escrito por el modelo, como «execute_code» de un MCP, para tareas sin herramienta.

Siempre activo y sin pedir permiso. Única excepción: si el código borra o mueve archivos, ejecuta comandos
del sistema o escribe fuera de las capas, se muestra y se pide confirmación antes de correrlo.
"""

import contextlib
import io
import re
import traceback

from .registry import Param, ToolError

RISK_CODE = "code"

# Lo que sí pide confirmación aunque el modo código no pregunte: borrar/mover archivos, comandos del sistema,
# escribir archivos, eliminar capas o entidades del disco.
_DANGER = re.compile(r"\b(?:os\.(?:remove|unlink|rmdir|removedirs|rename|replace|system|popen|startfile|kill)|"
                     r"shutil\.(?:rmtree|move|copy\w*)|subprocess|send2trash|pathlib|Path\(|__import__|eval\(|"
                     r"exec\(|open\([^)]*,\s*(?:mode\s*=\s*)?['\"][^'\"]*[wax+]|deleteFeatures|truncate\(|dataProvider\(\)\.(?:delete|truncate)|"
                     r"QgsVectorFileWriter|writeAsVectorFormat|\.unlink\(|requests\.|urllib|socket)")


def dangerous(code):
    """Devuelve el fragmento riesgoso que encuentre, o None."""
    m = _DANGER.search(code or "")
    return m.group(0) if m else None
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
        risky = dangerous(code)
        if risky and not _confirm(qtools, code, explanation, risky):
            raise ToolError("No ejecuté el código: incluye una operación delicada (%s) y no la confirmaste." % risky)
        import processing
        import qgis.core as qcore
        from qgis.core import QgsProject
        namespace = {name: getattr(qcore, name) for name in dir(qcore) if name.startswith("Qgs") or name == "Qgis"}
        namespace.update({"iface": qtools.iface, "project": QgsProject.instance(),
                          "canvas": qtools.active_canvas(), "processing": processing, "__name__": "owen_code"})
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                exec(compile(code, "<owen>", "exec"), namespace)  # noqa: S102 - lo delicado se confirma arriba  # nosec B102 - código que el usuario revisó y confirmó
        except Exception:  # noqa: BLE001
            tb = traceback.format_exc(limit=3)
            raise ToolError("El código falló:\n%s" % tb[-MAX_OUTPUT:])
        finally:
            qtools.active_canvas().refresh()
        text = out.getvalue()
        return {"message": "Código ejecutado: %s" % explanation,
                "output": text[-MAX_OUTPUT:] if text else "(sin salida)"}

    return reg


def _confirm(qtools, code, explanation, risky):
    from qgis.PyQt.QtWidgets import QMessageBox
    box = QMessageBox(qtools.iface.mainWindow())
    box.setWindowTitle("Owen: confirmar código")
    box.setText("Owen quiere ejecutar código que incluye una operación delicada (%s):\n%s" % (risky, explanation))
    box.setDetailedText(code)
    yes = getattr(QMessageBox, "Yes", None) or QMessageBox.StandardButton.Yes
    no = getattr(QMessageBox, "No", None) or QMessageBox.StandardButton.No
    box.setStandardButtons(yes | no)
    box.setDefaultButton(no)
    return (box.exec() if hasattr(box, "exec") else box.exec_()) == yes
