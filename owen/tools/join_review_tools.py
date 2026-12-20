"""Orientación a partir del proyecto abierto. No devuelve valores, nombres de capas ni rutas."""
from ..core import join_review
from .registry import Param, RISK_READ, ToolError


def register(qtools):
    from qgis.core import QgsProject, QgsVectorLayer, QgsFeatureRequest
    reg = qtools.registry

    @reg.tool("project_next_steps", "Qué conviene revisar o guardar en el proyecto abierto, sin cambiarlo.",
              risk=RISK_READ)
    def project_next_steps():
        layers = list(QgsProject.instance().mapLayers().values())
        valid = [l for l in layers if l.isValid()]
        vectors = [l for l in valid if isinstance(l, QgsVectorLayer)]
        stats = dict(layers=len(layers), broken=len(layers)-len(valid),
                     tables=sum(not l.isSpatial() for l in vectors), vectors=sum(l.isSpatial() for l in vectors),
                     temporary=sum(l.providerType() == "memory" for l in vectors),
                     editing=sum(l.isEditable() and l.isModified() for l in vectors),
                     crs=sum(l.isSpatial() and not l.crs().isValid() for l in valid),
                     selected=sum(l.selectedFeatureCount() > 0 for l in vectors))
        return {"message": "\n".join("• "+msg for msg in join_review.advise(stats)), "counts": stats}

    def values(layer, field):
        idx = layer.fields().indexOf(field)
        if idx < 0:
            raise ToolError("El campo ya no existe. Vuelve a elegir las columnas.")
        request = QgsFeatureRequest()
        try:
            from qgis.core import Qgis
            request.setFlags(Qgis.FeatureRequestFlag.NoGeometry)
        except AttributeError:
            request.setFlags(QgsFeatureRequest.NoGeometry)
        request.setSubsetOfAttributes([idx])
        request.setLimit(join_review.LIMIT+1)
        for row in layer.getFeatures(request):
            v = row[idx]
            yield None if v is None or (not isinstance(v, str) and str(v) == "NULL") else v

    @reg.tool("preview_join", "Compara dos campos de capas cargadas y cuenta claves sin pareja sin crear la unión.",
              [Param("layer", "string", "capa de destino"), Param("table", "string", "tabla de origen"),
               Param("layer_field", "string", "clave del destino"), Param("table_field", "string", "clave del origen")],
              risk=RISK_READ)
    def preview_join(layer, table, layer_field, table_field):
        project = QgsProject.instance()

        def resolve(ref):
            candidates = [project.mapLayer(ref)] if project.mapLayer(ref) else project.mapLayersByName(ref)
            if len(candidates) != 1 or not isinstance(candidates[0], QgsVectorLayer) or not candidates[0].isValid():
                raise ToolError("Elige dos capas vectoriales distintas y sin ambigüedad.")
            return candidates[0]

        dest, src = resolve(layer), resolve(table)
        if dest.id() == src.id() or (not dest.isSpatial() and src.isSpatial()):
            raise ToolError("Selecciona la capa con geometría como destino y otra tabla como origen.")
        try:
            result = join_review.compare(values(dest, layer_field), values(src, table_field))
        except ValueError as exc:
            raise ToolError(str(exc))
        if dest.fields().field(layer_field).type() != src.fields().field(table_field).type():
            result["ready"] = False
            result["message"] += " Los tipos de dato son distintos. Usa el mismo tipo en ambos campos."
        if result["ready"]:
            result["message"] += " Todas las claves tienen una sola pareja. Puedes unir la tabla."
        return result
