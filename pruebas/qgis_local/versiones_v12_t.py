"""Altas, bajas y cambios en dos inventarios locales sin tocar las entradas."""
from tempfile import TemporaryDirectory
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError


def layer(name, rows, geometry="Point?crs=EPSG:32614", key="string"):
    uri = geometry + ("&" if "?" in geometry else "?") + "field=folio:" + key + "&field=estado:string"
    source = QgsVectorLayer(uri, name, "memory")
    assert source.isValid()
    batch = []
    for code, value, x in rows:
        row = QgsFeature(source.fields())
        row.setAttributes([code, value])
        if x is not None:
            row.setGeometry(QgsGeometry.fromWkt("POINT(%s 50)" % x))
        batch.append(row)
    assert source.dataProvider().addFeatures(batch)[0]
    QgsProject.instance().addMapLayer(source)
    return source


def test():
    tools = QgisTools(None)
    a = layer("Enero", [("01", "privado", 1), ("02", "x", 2), ("03", "y", 3), ("04", None, 4), ("05", "", 5)])
    b = layer("Junio", [("1", "privado", 1), ("02", "z", 2), ("03", "y", 6), ("04", "NULL", 8), ("05", "", 5)])
    a.selectAll()
    args = dict(before=a.id(), after="Junio", key="folio", field="estado")
    run = tools.registry.execute
    assert tools.registry.risk_of("compare_versions") == "read"
    report = run("compare_versions", args)
    assert list(report["counts"].values()) == [1]*6 and "privado" not in str(report), report
    assert len(tools.project.mapLayers()) == 2 and a.selectedFeatureCount() == 5 and not tools._undo
    rows = [("01", None, None)]
    c, d = layer("A", rows, "None"), layer("B", [("01", "", None)], "None")
    assert run("compare_versions", dict(args, before=c.id(), after=d.id()))["counts"]["atributo"] == 1
    for wrong in (a, c, layer("Nulo", [(None, "x", 3)]), layer("Doble", rows*2),
                  layer("Tipo", [(1, "", 1)], key="integer"), layer("Otro", rows, "Point?crs=EPSG:4326")):
        try:
            run("compare_versions", dict(args, after=wrong.id()))
            raise AssertionError(wrong.name())
        except ToolError:
            pass
    assert b.setSubsetString("folio = '02'")
    try:
        run("compare_versions", args)
        raise AssertionError
    except ToolError:
        pass
    print("OK comparación por clave en tablas y puntos, nulos, filtros y SRC")


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
