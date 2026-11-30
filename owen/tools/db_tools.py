"""SQL contra bases de datos (como Query Layer del asistente de ArcGIS Pro): conexiones de QGIS a PostGIS,
GeoPackage, SpatiaLite y otras; ver sus tablas y columnas, probar una consulta y crear una capa de consulta."""

import os

from .registry import Param, ToolError

RISK_READ, RISK_EDIT = "read", "edit"
PROVIDERS = [("postgres", "PostgreSQL/PostGIS"), ("ogr", "GeoPackage"), ("spatialite", "SpatiaLite"),
             ("mssql", "SQL Server"), ("oracle", "Oracle"), ("hana", "SAP HANA")]
_BAD = (" drop ", " delete ", " update ", " insert ", " alter ", " truncate ", " create ", " grant ", " revoke ",
        " vacuum ", " attach ", " pragma ", " copy ")


def check_select(sql):
    s = (sql or "").strip().rstrip(";").strip()
    low = " %s " % s.lower().replace("\n", " ")
    if not s.lower().startswith(("select", "with")):
        raise ToolError("Solo hago consultas de lectura (SELECT / WITH).")
    for bad in _BAD:
        if bad in low:
            raise ToolError("La consulta incluye %s: solo se permiten consultas de lectura." % bad.strip().upper())
    return s


def register(qtools):
    reg = qtools.registry

    def _connections():
        from qgis.core import QgsProviderRegistry
        out = []
        for key, label in PROVIDERS:
            md = QgsProviderRegistry.instance().providerMetadata(key)
            if md is None:
                continue
            try:
                conns = md.connections()
            except Exception:  # noqa: BLE001 - proveedor sin conexiones
                continue
            for name, conn in conns.items():
                out.append((name, label, key, conn))
        return out

    def _gpkg_files():
        """GeoPackages de las capas cargadas (aunque no estén registrados como conexión)."""
        from qgis.core import QgsProject
        files = []
        for lyr in QgsProject.instance().mapLayers().values():
            src = lyr.source().split("|")[0]
            if src.lower().endswith(".gpkg") and os.path.exists(src) and src not in files:
                files.append(src)
        return files

    def _conn(ref):
        from qgis.core import QgsProviderRegistry
        r = (ref or "").strip()
        for name, _label, _key, conn in _connections():
            if name == r or name.lower() == r.lower():
                return conn, name
        for f in _gpkg_files():   # primero los GeoPackage de capas cargadas (por nombre o ruta)
            if os.path.normcase(os.path.abspath(f)) == os.path.normcase(os.path.abspath(r)) or \
                    os.path.basename(f).lower() in (r.lower(), r.lower() + ".gpkg"):
                md = QgsProviderRegistry.instance().providerMetadata("ogr")
                return md.createConnection(f, {}), os.path.basename(f)
        if os.path.isfile(r):
            md = QgsProviderRegistry.instance().providerMetadata("ogr" if not r.lower().endswith(".sqlite")
                                                                 else "spatialite")
            return md.createConnection(r, {}), os.path.basename(r)
        names = [n for n, *_r in _connections()] + [os.path.basename(f) for f in _gpkg_files()]
        raise ToolError("No encontré la conexión «%s». Disponibles: %s" % (ref, ", ".join(names) or "ninguna "
                        "(agrega una en el panel Navegador › PostgreSQL o GeoPackage)"))

    @reg.tool("list_db_connections",
              "Lista las conexiones a bases de datos guardadas en QGIS (PostGIS, GeoPackage, SpatiaLite, SQL "
              "Server…) y los GeoPackage de las capas cargadas.", [], risk=RISK_READ)
    def list_db_connections():
        rows = [{"nombre": n, "tipo": label} for n, label, _k, _c in _connections()]
        rows += [{"nombre": f, "tipo": "GeoPackage (de una capa cargada)"} for f in _gpkg_files()]
        if not rows:
            return {"message": "No hay conexiones a bases de datos. Agrégalas en el panel Navegador (clic derecho en "
                               "PostgreSQL o GeoPackage › Nueva conexión).", "connections": []}
        return {"message": "%d conexión(es): %s." % (len(rows), "; ".join("%s (%s)" % (r["nombre"], r["tipo"])
                                                                          for r in rows[:15])),
                "connections": rows}

    @reg.tool("db_tables",
              "Tablas de una conexión de base de datos con sus columnas, tipo de geometría y SRC (para escribir el "
              "SQL). En PostGIS se puede indicar el esquema.",
              [Param("connection", "string", "nombre de la conexión o ruta del GeoPackage"),
               Param("schema", "string", "esquema (PostGIS); por defecto todos", required=False),
               Param("table", "string", "solo esta tabla (para ver sus columnas)", required=False)],
              risk=RISK_READ, aliases={"conexion": "connection", "db": "connection", "esquema": "schema",
                                       "tabla": "table"})
    def db_tables(connection, schema=None, table=None):
        conn, cname = _conn(connection)
        try:
            schemas = [schema] if schema else (conn.schemas() or [""])
        except Exception:  # noqa: BLE001 - GeoPackage no tiene esquemas
            schemas = [""]
        out = []
        for sch in schemas:
            try:
                tables = conn.tables(sch)
            except Exception as exc:  # noqa: BLE001
                raise ToolError("No pude leer las tablas de «%s»: %s" % (cname, exc))
            for t in tables:
                name = t.tableName()
                if table and name.lower() != table.lower():
                    continue
                if name.startswith(("gpkg_", "rtree_", "sqlite_", "spatial_ref_sys", "geometry_columns",
                                    "layer_styles", "raster_columns")) and not table:
                    continue
                info = {"esquema": sch, "tabla": name}
                try:
                    gcs = t.geometryColumnTypes()
                    if gcs:
                        info["geometria"] = "%s (%s)" % (t.geometryColumn(), gcs[0].crs.authid())
                except Exception:  # noqa: BLE001
                    pass
                if table or len(out) < 60:
                    try:
                        info["columnas"] = ["%s:%s" % (f.name(), f.typeName()) for f in conn.fields(sch, name)][:40]
                    except Exception:  # noqa: BLE001
                        pass
                out.append(info)
        if not out:
            raise ToolError("No encontré %s en «%s»." % ("la tabla «%s»" % table if table else "tablas", cname))
        return {"message": "«%s»: %d tabla(s)." % (cname, len(out)), "tables": out[:80]}

    @reg.tool("preview_db_sql",
              "Prueba una consulta SELECT en una base de datos (en su propio dialecto: PostgreSQL/PostGIS o "
              "SQLite/GeoPackage) y devuelve las columnas y las primeras filas. No cambia nada.",
              [Param("connection", "string", "nombre de la conexión o ruta del GeoPackage"),
               Param("sql", "string", "consulta SELECT")],
              risk=RISK_READ, aliases={"conexion": "connection", "query": "sql", "consulta": "sql"})
    def preview_db_sql(connection, sql):
        conn, cname = _conn(connection)
        s = check_select(sql)
        try:
            res = conn.execSql("SELECT * FROM (%s) AS owen_q LIMIT 5" % s)  # nosec B608 - solo consultas SELECT revisadas por check_select
            cols = res.columns()
            rows = []
            while res.hasNextRow() and len(rows) < 5:
                rows.append({c: (str(v)[:80] if v is not None else None) for c, v in zip(cols, res.nextRow())})
        except Exception as exc:  # noqa: BLE001
            raise ToolError("La consulta falló en «%s»: %s" % (cname, exc))
        try:
            cnt = conn.executeSql("SELECT COUNT(*) FROM (%s) AS owen_c" % s)[0][0]  # nosec B608 - solo consultas SELECT revisadas por check_select
        except Exception:  # noqa: BLE001
            cnt = None
        return {"message": "Consulta válida en «%s»%s. Columnas: %s." % (
            cname, ": %s fila(s)" % cnt if cnt is not None else "", ", ".join(cols)),
            "columns": cols, "first_rows": rows, "rows": cnt}

    @reg.tool("create_query_layer",
              "Agrega al mapa una capa de consulta con el resultado de un SELECT en una base de datos (PostGIS, "
              "GeoPackage, SpatiaLite…). Se lee de la base cada vez, no copia datos.",
              [Param("connection", "string", "nombre de la conexión o ruta del GeoPackage"),
               Param("sql", "string", "consulta SELECT"),
               Param("name", "string", "nombre de la capa"),
               Param("geometry_column", "string", "columna de geometría (si hay)", required=False),
               Param("key_column", "string", "columna con valores únicos (id)", required=False)],
              risk=RISK_EDIT, aliases={"conexion": "connection", "query": "sql", "consulta": "sql", "nombre": "name",
                                       "geom": "geometry_column", "geometry": "geometry_column", "key": "key_column",
                                       "id": "key_column"})
    def create_query_layer(connection, sql, name, geometry_column=None, key_column=None):
        from qgis.core import QgsAbstractDatabaseProviderConnection, QgsProject
        conn, cname = _conn(connection)
        s = check_select(sql)
        try:
            opts = QgsAbstractDatabaseProviderConnection.SqlVectorLayerOptions()
            opts.sql = s
            opts.layerName = name
            if geometry_column:
                opts.geometryColumn = geometry_column
            if key_column:
                opts.primaryKeyColumns = [key_column]
            lyr = conn.createSqlVectorLayer(opts)
        except Exception as exc:  # noqa: BLE001
            raise ToolError("No pude crear la capa de consulta en «%s»: %s" % (cname, exc))
        if lyr is None or not lyr.isValid():
            raise ToolError("La capa de consulta no es válida: revisa la columna de geometría y que haya una columna "
                            "de valores únicos (key_column).")
        lyr.setName(name)
        QgsProject.instance().addMapLayer(lyr)
        qtools.mark_result(lyr)
        lid = lyr.id()
        qtools._push_undo("capa '%s'" % name, lambda: QgsProject.instance().removeMapLayer(lid))
        return {"message": "Creé la capa de consulta '%s' desde «%s» (%d entidades)." % (name, cname,
                                                                                         lyr.featureCount()),
                "layer_id": lid}

    return reg
