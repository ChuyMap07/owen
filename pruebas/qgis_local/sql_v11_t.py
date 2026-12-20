"""Interfaz SQL con datos simulados y, en el contenedor de CI, PostgreSQL con PostGIS."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from qgis.core import QgsApplication, QgsProviderRegistry
from qgis.PyQt.QtCore import Qt

from owen.ui.sql_assistant import SqlAssistant
from owen.core import i18n, sql_assistant


class Connection:
    def __init__(self):
        self.queries = []
        self.changed = False

    def tables(self, schema):
        return [SimpleNamespace(tableName=lambda: "parcelas", geometryColumn=lambda: "geom")]

    def fields(self, schema, table):
        return [SimpleNamespace(name=lambda: "municipio", typeName=lambda: "text"),
                SimpleNamespace(name=lambda: "ha", typeName=lambda: "integer" if not self.changed else "real")]

    def execSql(self, statement):
        self.queries.append(statement)
        rows = [["Centro", 124], ["Norte", 95], ["Sur", 73]]
        return SimpleNamespace(columns=lambda: ["categoria", "total"],
                               hasNextRow=lambda: bool(rows), nextRow=lambda: rows.pop(0))


def test():
    i18n._STATE["lang"] = "es"
    conn = Connection()
    dlg = SqlAssistant(conn, "inventario", "parcelas")
    dlg.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dlg.show()
    dlg.op.setCurrentIndex(dlg.op.findData("group"))
    assert not conn.queries and dlg.statement.isReadOnly()
    dlg.run.click()
    assert len(conn.queries) == 1 and dlg.grid.rowCount() == 3
    QgsApplication.processEvents()
    if os.environ.get("OWEN_CAP"):
        dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/"sql.png"))
    dlg.op.setCurrentIndex(dlg.op.findData("stats"))
    assert not dlg.grid.rowCount() and dlg.field.count() == 1
    dlg.statement.setPlainText("contenido modificado")
    dlg.run.click()
    assert len(conn.queries) == 1
    dlg.refresh()
    conn.changed = True
    dlg.run.click()
    assert len(conn.queries) == 1
    conn.changed = False

    def fail(query):
        raise RuntimeError("dato confidencial")

    conn.execSql = fail
    dlg.run.click()
    assert "confidencial" not in dlg.status.text() and dlg.grid.rowCount() == 0
    dlg.reject()
    assert dlg.conn is None and not dlg.statement.toPlainText()
    if os.environ.get("OWEN_POSTGIS_TEST"):
        md = QgsProviderRegistry.instance().providerMetadata("postgres")
        pg = md.createConnection(os.environ["OWEN_POSTGIS_TEST"], {})
        for op, field, typ in [("count", None, "integer"), ("stats", "srid", "integer"),
                               ("group", "auth_name", "text")]:
            q = sql_assistant.build("public", "spatial_ref_sys", {field: typ}, [], op, field)
            result = pg.executeSql(q)
            assert 1 <= len(result) <= 25
        query = sql_assistant.build("public", "parcelas", {}, ["geom"], "geometry", "geom")
        source = "(SELECT ST_SetSRID(ST_MakePoint(1, 2), 4326) AS geom) AS ejemplo"
        result = pg.executeSql(query.replace('"public"."parcelas"', source))
        assert [int(v) for v in result[0]] == [4326, 1, 0, 0, 0]
        print("OK cuatro consultas de resumen en PostGIS")
    print("OK SQL visible, aprobación, cambio de campos y error sin datos de conexión")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        test()
    finally:
        app.exitQgis()
