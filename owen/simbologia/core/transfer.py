"""Copiar simbología entre capas y deshacer cambios.

Se usa el XML de estilo de QGIS (el mismo de "Copiar estilo / Pegar estilo"), que incluye los
símbolos, el etiquetado, los diagramas y la configuración que guarda este plugin. Para pasarla a
una capa con otros nombres de campo se reemplazan los nombres entre comillas dentro del XML,
como hace ArcGIS Pro en "Importar simbología" con su tabla de correspondencia de campos.
"""

import re
from xml.sax.saxutils import escape

from qgis.PyQt.QtXml import QDomDocument
from qgis.core import QgsRenderContext

from .. import simbologia_3d
from ..compat import geometry_kind, is_raster, style_categories
from ..i18n import tr

CATEGORIES = ("Symbology", "Symbology3D", "Labeling", "Diagrams", "CustomProperties")


def export_style(layer):
    """Estilo de la capa como texto XML."""
    document = QDomDocument()
    document.appendChild(document.createElement("qgis"))
    error = layer.exportNamedStyle(document, categories=style_categories(*CATEGORIES))
    if error:
        raise ValueError(tr("No se pudo leer la simbología de la capa: {error}").format(error=error))
    return document.toString()


def import_style(layer, xml):
    """Aplica un estilo XML a la capa."""
    document = QDomDocument()
    if not document.setContent(xml):
        raise ValueError(tr("El estilo guardado no es válido."))
    result = layer.importNamedStyle(document, categories=style_categories(*CATEGORIES))
    ok, message = (result if isinstance(result, tuple) else (result, ""))
    if not ok:
        raise ValueError(tr("QGIS no pudo aplicar la simbología: {message}").format(message=message))
    layer.triggerRepaint()


# ---------------------------------------------------------------------------
# Campos usados y correspondencia
# ---------------------------------------------------------------------------

def used_fields(layer):
    """Campos de ``layer`` que su simbología, etiquetas y gráficos usan."""
    if is_raster(layer):
        return []
    names = set()
    context = QgsRenderContext()
    renderer = layer.renderer()
    if renderer is not None:
        names |= set(renderer.usedAttributes(context))
    labeling = layer.labeling()
    if labeling is not None and layer.labelsEnabled():
        names |= set(labeling.requiredFields(context)) if hasattr(labeling, "requiredFields") else set()
        settings = labeling.settings() if hasattr(labeling, "settings") else None
        if settings is not None:
            names |= set(settings.referencedFields(context))
    names |= simbologia_3d.used_fields(layer)
    diagrams = layer.diagramRenderer()
    if diagrams is not None:
        from qgis.core import QgsExpression

        for attribute in diagrams.diagramAttributes():
            expression = QgsExpression(attribute)
            names |= set(expression.referencedColumns()) if not expression.hasParserError() else {attribute}
    available = {field.name() for field in layer.fields()}
    return sorted(name for name in names if name in available)


def missing_fields(source, target):
    """Campos que usa la simbología de ``source`` y que ``target`` no tiene."""
    if is_raster(target):
        return []
    present = {field.name() for field in target.fields()}
    return [name for name in used_fields(source) if name not in present]


def remap_fields(xml, mapping):
    """Reemplaza nombres de campo en el XML de estilo (``{viejo: nuevo}``)."""
    for old, new in mapping.items():
        if not new or old == new:
            continue
        old_x, new_x = escape(old, {'"': "&quot;"}), escape(new, {'"': "&quot;"})
        xml = xml.replace(f"&quot;{old_x}&quot;", f"&quot;{new_x}&quot;")
        # Expresiones dentro de la configuración del plugin (JSON): las comillas van escapadas.
        xml = xml.replace(f"\\&quot;{old_x}\\&quot;", f"\\&quot;{new_x}\\&quot;")
        for attribute in ("attr", "fieldName", "field"):
            xml = xml.replace(f'{attribute}="{old_x}"', f'{attribute}="{new_x}"')
        xml = re.sub(
            rf'(<Option value="){re.escape(old_x)}(" type="QString" name="field"/>)', lambda m: m.group(1) + new_x + m.group(2), xml
        )
    return xml


def compatible_layers(target, project_layers):
    """Capas del proyecto de las que se puede copiar la simbología a ``target``."""
    result = []
    for layer in project_layers:
        if layer.id() == target.id():
            continue
        if is_raster(target):
            if is_raster(layer):
                result.append(layer)
        elif not is_raster(layer) and geometry_kind(layer) == geometry_kind(target) and geometry_kind(layer) is not None:
            result.append(layer)
    return result


def transfer_symbology(source, target, mapping=None):
    """Copia la simbología de ``source`` a ``target``. Devuelve los campos que faltaban y se corrigieron."""
    if is_raster(source) != is_raster(target):
        raise ValueError(tr("No se puede copiar simbología entre una capa vectorial y un ráster."))
    if is_raster(target):
        needed = source.renderer().usesBands() if source.renderer() is not None else []
        if needed and max(needed) > target.bandCount():
            raise ValueError(tr("La capa de destino tiene {bandCount} banda(s) y la simbología usa la banda {needed}.").format(bandCount=target.bandCount(), needed=max(needed)))
    elif geometry_kind(source) != geometry_kind(target):
        raise ValueError(tr("Las capas tienen distinto tipo de geometría (punto, línea o polígono)."))
    mapping = {old: new for old, new in (mapping or {}).items() if new}
    present = set() if is_raster(target) else {field.name() for field in target.fields()}
    unresolved = [name for name in missing_fields(source, target) if mapping.get(name) not in present]
    if unresolved:
        raise ValueError(tr("Falta elegir un campo equivalente para: ") + ", ".join(unresolved))
    xml = remap_fields(export_style(source), mapping)
    import_style(target, xml)
    return sorted(mapping)


def automatic_mapping(source, target):
    """Correspondencia para los campos que solo cambian en mayúsculas. Devuelve ``(mapeo, sin_pareja)``."""
    fields = {} if is_raster(target) else {field.name().casefold(): field.name() for field in target.fields()}
    missing = missing_fields(source, target)
    mapping = {name: fields[name.casefold()] for name in missing if name.casefold() in fields}
    return mapping, [name for name in missing if name not in mapping]


def transfer_to_many(source, targets, before=None):
    """Copia la simbología de ``source`` a varias capas; ``before(capa)`` se llama antes de cambiar cada una.

    Una capa que falla no detiene a las demás. Devuelve ``(capas_cambiadas, [(capa, motivo)])``.
    """
    done, failed = [], []
    for target in targets:
        try:
            mapping, _ = automatic_mapping(source, target)
            if before is not None:
                before(target)
            transfer_symbology(source, target, mapping)
        except ValueError as error:
            failed.append((target, str(error)))
        else:
            done.append(target)
    return done, failed


class StyleHistory:
    """Instantáneas de estilo por capa: para deshacer y restablecer."""

    LIMIT = 15

    def __init__(self):
        self._baseline = {}
        self._stack = {}

    def remember_baseline(self, layer):
        """Guarda cómo estaba la capa la primera vez que el panel la ve."""
        if layer.id() not in self._baseline:
            self._baseline[layer.id()] = export_style(layer)
            self._stack[layer.id()] = []

    def push(self, layer):
        """Guarda el estilo actual antes de cambiarlo (se ignora si es igual al último)."""
        self.remember_baseline(layer)
        xml = export_style(layer)
        stack = self._stack[layer.id()]
        if not stack or stack[-1] != xml:
            stack.append(xml)
            del stack[: -self.LIMIT]

    def can_undo(self, layer):
        return bool(self._stack.get(layer.id()))

    def can_reset(self, layer):
        return layer.id() in self._baseline and self._baseline[layer.id()] != export_style(layer)

    def undo(self, layer):
        stack = self._stack.get(layer.id()) or []
        if not stack:
            raise ValueError(tr("No hay cambios que deshacer."))
        import_style(layer, stack.pop())

    def reset(self, layer):
        if layer.id() not in self._baseline:
            raise ValueError(tr("No hay un estilo original guardado para esta capa."))
        self._stack[layer.id()] = []
        import_style(layer, self._baseline[layer.id()])
