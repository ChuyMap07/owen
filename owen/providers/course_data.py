"""Archivos, tablas y PostGIS."""

import re
from ..core.text import normalize
from .course_layers import _plan, _ask, _layers, _named, _num, _QUESTION, _fields, _field_in, _POB
from .course_layers import _num_es


# ============================================================================== datos
def data2_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    lays = _layers(context, "point", "line", "polygon", "table")
    tgt = next(iter(_named(n, lays)), None)
    # valores vacíos
    if re.search(r"\b(?:campos?|valores?|registros?|celdas?|datos?) (?:vacios|nulos|faltantes|en blanco|sin "
                 r"(?:dato|valor))\b|\bnulls?\b", n):
        if not tgt:
            return _ask("¿En qué capa busco los campos vacíos?")
        return _plan("Busco los campos vacíos de «%s»." % tgt["name"],
                     [{"tool": "find_empty_values", "args": {"layer": tgt["id"]}}])
    # duplicados
    if re.search(r"\bduplicad\w*|\brepetid\w*", n) and re.search(r"\b(?:elimina|quita|borra|depura|limpia|remueve|"
                                                                  r"busca|encuentra|identifica)\w*", n):
        if not tgt:
            return _ask("¿De qué capa quito los duplicados?")
        args = {"layer": tgt["id"]}
        if re.search(r"\bgeometri", n):
            args["by_geometry"] = True
        fld = _field_in(n, _fields(context, tgt["id"]))
        if fld:
            args["fields"] = [fld]
        return _plan("Quito los registros duplicados de «%s»%s." % (tgt["name"], " por %s" % fld if fld else ""),
                     [{"tool": "remove_duplicates", "args": args}])
    # campo de área en hectáreas
    if re.search(r"\b(?:crea|agrega|anade|nuevo|calcula)\w*\b.*\bcampo\b.*\barea\b|\bcampo (?:de|con) (?:el )?area\b",
                 n) and tgt:
        units = "km2" if re.search(r"km", n) else "m2" if re.search(r"\bm2\b|metros cuadrados", n) else "ha"
        return _plan("Agrego a «%s» el campo area_%s con el área de cada polígono." % (tgt["name"], units),
                     [{"tool": "polygon_areas", "args": {"layer": tgt["id"], "units": units}}])
    # estadísticas por polígono («de localidades por municipio»)
    m = re.search(r"\bestadisticas? (?:de|para) (?:las |los )?(\w+) (?:por|en cada|dentro de cada) (\w+)", n) or \
        re.search(r"\b(?:resume|resumen|suma|total(?:es)?) (?:de )?(?:la )?(?:poblacion de )?(?:las |los )?(\w+) "
                  r"(?:por|en cada) (\w+)", n)
    if m:
        a = next((l for l in lays if normalize(l["name"])[:5] == m.group(1)[:5]), None)
        b = next((l for l in _layers(context, "polygon") if normalize(l["name"])[:5] == m.group(2)[:5]), None)
        if a and b and a is not b:
            fld = _field_in(n, _fields(context, a["id"]), _POB)
            args = {"layer": a["id"], "polygons": b["id"]}
            if fld:
                args["fields"] = [fld]
            return _plan("Resumo «%s» por cada polígono de «%s»%s." % (a["name"], b["name"],
                                                                       " (%s)" % fld if fld else ""),
                         [{"tool": "stats_by_polygon", "args": args}])
    # estadísticas descriptivas de un campo
    if re.search(r"\bestadisticas?(?: descriptivas| basicas)?\b|\bmedia\b.*\bdesviacion\b|\bresumen estadistico\b", n) \
            and tgt and not re.search(r"\bareas?\b|\bsuperficies?\b", n):
        fld = _field_in(n, _fields(context, tgt["id"]), _POB)
        if fld:
            return _plan("Calculo las estadísticas descriptivas de %s en «%s»." % (fld, tgt["name"]),
                         [{"tool": "field_statistics", "args": {"layer": tgt["id"], "field": fld}}])
    # agrupar por categoría
    m = re.search(r"\b(?:agrupa|agrupar|resume|resumir|clasifica|cuenta|totaliza)\w*\b.*\bpor (?:el campo |la "
                  r"categoria |categoria )?(\w+)", n)
    if m and tgt and not re.search(r"\bcapas\b", n):
        fields = _fields(context, tgt["id"])
        gf = next((f for f in fields if normalize(f) == m.group(1)), None) or _field_in(m.group(1), fields)
        if gf:
            args = {"layer": tgt["id"], "group_field": gf}
            vf = _field_in(n.replace(m.group(1), " "), [f for f in fields if f != gf], _POB)
            if vf and re.search(r"\bsuma|\btotal|\bpoblacion|\bpromedio|\bmedia", n):
                args["value_field"] = vf
                args["stat"] = "media" if re.search(r"promedio|media", n) else "suma"
            return _plan("Agrupo los registros de «%s» por %s." % (tgt["name"], gf),
                         [{"tool": "summarize_by_field", "args": args}])
    # SQL
    m = re.search(r"(?is)\b(select\b.+|with\b.+select\b.+)$", text)
    if m and re.search(r"\b(?:sql|consulta|ejecuta|query)\b", n):
        sql = m.group(1).strip().rstrip(".")
        if re.search(r"\bpostgis\b|\bpostgres\w*\b|\bbase de datos\b", n):
            return _plan("Ejecuto la consulta en PostGIS.", [{"tool": "run_postgis_sql", "args": {"sql": sql}}])
        return _plan("Ejecuto la consulta SQL sobre las capas del proyecto (capa virtual).",
                     [{"tool": "create_virtual_layer", "args": {"sql": sql, "name": "Consulta SQL"}}])
    # filtro por población / valor
    m = re.search(r"\b(?:filtra|muestra solo|deja solo|solo muestra|selecciona)\w*\b(.*?)\b(?:con|cuya|que tengan|de)"
                  r"\s+(?:una |la |un |el )?(\w+)\s+(superior|mayor|mas|arriba|por encima|inferior|menor|menos|igual|al menos)(?:es)?"
                  r"\s*(?:a|de|que|o igual a)?\s+(\d[\d,. ]*)", n)
    if m and re.search(r"\bfiltra|\bmuestra solo|\bdeja solo|\bsolo muestra", n):
        layer = next(iter(_named(m.group(1), lays)), None) or tgt
        if layer:
            fields = _fields(context, layer["id"])
            word = m.group(2)
            fld = next((f for f in fields if normalize(f) == word), None) or \
                (next((f for f in fields if re.search(_POB, normalize(f))), None)
                 if re.search(r"poblacion|habitantes|pob", word) else _field_in(word, fields))
            if fld:
                op = {"superior": ">", "mayor": ">", "mas": ">", "arriba": ">", "por encima": ">", "inferior": "<",
                      "menor": "<", "menos": "<", "igual": "=", "al menos": ">="}[m.group(3)]
                val = _num_es(m.group(4).strip().rstrip(".,"))
                expr = '"%s" %s %s' % (fld, op, val)
                return _plan("Filtro «%s»: %s." % (layer["name"], expr),
                             [{"tool": "set_layer_filter", "args": {"layer": layer["id"], "expression": expr}}])
    return None


# ============================================================================== PostGIS
def _sqlname(name):
    return re.sub(r"[^a-z0-9_]+", "_", normalize(name)).strip("_")


def postgis_intent(text, n, context):
    if _QUESTION.match(n) or not re.search(r"\bpostgis\b|\bpostgre\w*|\bpostgres\b|\bbase de datos\b|\bst_\w+", n):
        return None
    lays = _layers(context, "point", "line", "polygon")
    named = _named(n, lays)
    if re.search(r"\bconect\w*|\bconexion\w*", n) and not re.search(r"\bimporta|\bconsulta|\bst_", n):
        return _plan("Reviso las conexiones a bases de datos de QGIS.", [{"tool": "list_db_connections", "args": {}}])
    if re.search(r"\b(?:importa|sube|carga|exporta|pasa|migra)\w*\b", n) and named and \
            re.search(r"\ba (?:la base|postgis|postgre)|\ben (?:la base|postgis|postgre)", n):
        return _plan("Importo %s a PostGIS con índice espacial." % ", ".join("«%s»" % l["name"] for l in named),
                     [{"tool": "import_to_postgis", "args": {"layer": l["id"]}} for l in named])
    raw = re.search(r"(?is)\b((?:select|create|update|insert|delete|alter|drop|with)\b.+)$", text)
    if raw and re.search(r"\b(?:sql|ejecuta|corre|consulta)\b", n):
        return _plan("Ejecuto el SQL en PostGIS.", [{"tool": "run_postgis_sql", "args": {"sql": raw.group(1).strip()}}])
    t = [_sqlname(l["name"]) for l in named]
    if re.search(r"\bst_intersects\b|\bintersec\w*\b", n) and len(t) >= 2:
        a, b = t[0], t[1]
        # SQL de planes que el usuario ve y confirma antes de ejecutar (run_postgis_sql)
        sql = "SELECT a.*, b.id AS %s_id FROM %s a JOIN %s b ON ST_Intersects(a.geom, b.geom)" % (b, a, b)  # nosec B608
        return _plan("Consulta espacial en PostGIS: las entidades de %s que intersectan %s." % (a, b),
                     [{"tool": "run_postgis_sql", "args": {"sql": sql, "name": "%s en %s" % (a, b)}}])
    if re.search(r"\bst_area\b|\barea\b", n) and t:
        sql = "SELECT *, ST_Area(geom::geography) / 10000 AS area_ha FROM %s" % t[0]  # nosec B608
        return _plan("Calculo el área (ST_Area, en ha) de %s en PostGIS." % t[0],
                     [{"tool": "run_postgis_sql", "args": {"sql": sql, "name": "%s con área" % t[0]}}])
    if re.search(r"\bst_buffer\b|\bbuffer\b", n) and t:
        d = _num(r"\b(\d+(?:[.,]\d+)?)\s*(?:m|metros)\b", n) or 500
        sql = "SELECT id, ST_Buffer(geom::geography, %g)::geometry AS geom FROM %s" % (d, t[0])  # nosec B608
        return _plan("Buffer de %g m (ST_Buffer) de %s en PostGIS." % (d, t[0]),
                     [{"tool": "run_postgis_sql", "args": {"sql": sql, "name": "buffer %g m %s" % (d, t[0])}}])
    if re.search(r"\binvalid\w*|\bst_isvalid|\berror\w* (?:de )?geometri", n) and t:
        sql = "SELECT id, ST_IsValidReason(geom) AS motivo, geom FROM %s WHERE NOT ST_IsValid(geom)" % t[0]  # nosec B608
        return _plan("Busco geometrías inválidas de %s en PostGIS." % t[0],
                     [{"tool": "run_postgis_sql", "args": {"sql": sql, "name": "inválidas %s" % t[0]}}])
    if re.search(r"\bindice espacial\b|\bgist\b", n) and t:
        sql = "CREATE INDEX IF NOT EXISTS %s_geom_gix ON %s USING GIST (geom)" % (t[0], t[0])
        return _plan("Creo el índice espacial GIST de %s en PostGIS." % t[0],
                     [{"tool": "run_postgis_sql", "args": {"sql": sql}}])
    m = re.search(r"\btabla espacial\b(?: (?:llamada|de nombre|con nombre))? ?(\w+)?", n)
    if m and re.search(r"\bcrea\w*", n):
        name = m.group(1) if m.group(1) and m.group(1) not in ("de", "en", "con", "para") else "nueva_tabla"
        g = "Polygon" if re.search(r"poligon", n) else "LineString" if re.search(r"\blinea", n) else "Point"
        srid = _num(r"\b(?:epsg|srid)\s*:?\s*(\d{4,6})", n, int) or 4326
        sql = "CREATE TABLE IF NOT EXISTS %s (id serial PRIMARY KEY, nombre text, geom geometry(%s, %d))" % (
            name, g, srid)
        return _plan("Creo la tabla espacial %s (%s, EPSG:%d) en PostGIS." % (name, g, srid),
                     [{"tool": "run_postgis_sql", "args": {"sql": sql}}])
    return None
