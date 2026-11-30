"""Herramientas de los modos Ayuda y Consulta SQL: buscar en la ayuda, probar una consulta SQL y crearla como
capa virtual."""

from urllib.parse import quote

from .registry import Param, ToolError

RISK_READ, RISK_EDIT = "read", "edit"


def _virtual_uri(sql):
    return "?query=" + quote(sql, safe="")


def _check_sql(sql):
    s = (sql or "").strip().rstrip(";")
    low = s.lower()
    if not low.startswith(("select", "with")):
        raise ToolError("La consulta debe empezar con SELECT (o WITH): las capas virtuales solo leen datos.")
    for bad in (" drop ", " delete ", " update ", " insert ", " alter ", " attach ", " pragma "):
        if bad in " %s " % low:
            raise ToolError("La consulta incluye %s: solo se permiten consultas de lectura." % bad.strip().upper())
    return s


def register(qtools):
    reg = qtools.registry

    @reg.tool("search_help",
              "Busca en la ayuda de QGIS incluida en Owen y en la de los algoritmos de Processing. Devuelve los "
              "temas más parecidos con sus pasos y enlace.",
              [Param("query", "string", "qué buscar, con palabras clave")],
              risk=RISK_READ, aliases={"text": "query", "pregunta": "query", "q": "query"})
    def search_help(query):
        from ..core import help_kb
        docs = help_kb.find(query, k=4)
        if not docs:
            return {"message": "No encontré nada sobre «%s» en la ayuda incluida." % query, "results": []}
        return {"message": "%d temas encontrados." % len(docs),
                "results": [{"titulo": d["title"], "texto": d["text"][:700], "enlace": d.get("url", "")}
                            for d in docs]}

    @reg.tool("preview_sql",
              "Prueba una consulta SQL de capa virtual (SQLite/SpatiaLite; las capas del proyecto se usan por su "
              "nombre entre comillas dobles) y devuelve si es válida, cuántas filas da, sus campos y las primeras "
              "filas. No cambia nada.",
              [Param("sql", "string", "consulta SELECT")],
              risk=RISK_READ, aliases={"query": "sql", "consulta": "sql"})
    def preview_sql(sql):
        from qgis.core import QgsVectorLayer
        s = _check_sql(sql)
        lyr = QgsVectorLayer(_virtual_uri(s), "prueba", "virtual")
        if not lyr.isValid():
            err = lyr.dataProvider().error().message() if lyr.dataProvider() else ""
            raise ToolError("La consulta no es válida: %s" % (err or "revisa nombres de capas y campos (entre "
                                                                     "comillas dobles) y la sintaxis."))
        fields = [f.name() for f in lyr.fields()]
        rows = []
        for i, f in enumerate(lyr.getFeatures()):
            if i >= 5:
                break
            rows.append({k: (str(v) if v is not None else None) for k, v in zip(fields, f.attributes())})
        n = lyr.featureCount()
        geom = lyr.geometryType()
        has_geom = lyr.isSpatial()
        return {"message": "Consulta válida: %d fila(s)%s." % (n, ", con geometría" if has_geom else
                                                                 ", sin geometría (tabla)"),
                "rows": n, "fields": fields, "first_rows": rows, "geometry": str(geom)}

    @reg.tool("create_virtual_layer",
              "Agrega al proyecto una capa virtual con el resultado de una consulta SQL (se actualiza sola si "
              "cambian las capas de origen).",
              [Param("sql", "string", "consulta SELECT"),
               Param("name", "string", "nombre de la capa nueva")],
              risk=RISK_EDIT, aliases={"query": "sql", "consulta": "sql", "output_name": "name", "nombre": "name"})
    def create_virtual_layer(sql, name):
        from qgis.core import QgsProject, QgsVectorLayer
        s = _check_sql(sql)
        lyr = QgsVectorLayer(_virtual_uri(s), name, "virtual")
        if not lyr.isValid():
            err = lyr.dataProvider().error().message() if lyr.dataProvider() else ""
            raise ToolError("No pude crear la capa virtual: %s" % (err or "la consulta no es válida."))
        QgsProject.instance().addMapLayer(lyr)
        qtools.mark_result(lyr)
        lid = lyr.id()
        qtools._push_undo("capa '%s'" % name, lambda: QgsProject.instance().removeMapLayer(lid))
        return {"message": "Creé la capa virtual '%s' con %d fila(s)." % (name, lyr.featureCount()),
                "layer_id": lid}

    return reg
