"""Carbono forestal dentro de QGIS: parcelas, estratos, archivos, capas, deshacer y avisos."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer
from owen.core import i18n, settings
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

ok = total = 0


def check(name, cond, extra=""):
    global ok, total
    total += 1
    ok += bool(cond)
    if not cond:
        print("MAL", name, extra)


def near(name, a, b, tol):
    check(name, a is not None and abs(a - b) <= tol, "%s ≈ %s" % (a, b))


def layer(kind, name, crs, fields, rows):
    lyr = QgsVectorLayer("%s?%s%s" % (kind, "crs=%s" % crs if crs else "", "".join("&field=" + f for f in fields)), name, "memory")
    feats = []
    for wkt, attrs in rows:
        f = QgsFeature(lyr.fields())
        if wkt:
            f.setGeometry(QgsGeometry.fromWkt(wkt))
        f.setAttributes(attrs)
        feats.append(f)
    done, _f = lyr.dataProvider().addFeatures(feats)
    assert done, name
    lyr.updateExtents()
    QgsProject.instance().addMapLayer(lyr)
    return lyr


def square(x, y, side):
    return "POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))" % (x, y, x + side, y, x + side, y + side, x, y + side, x, y)


def main(folder):
    from openpyxl import load_workbook
    from qgis.gui import QgsMapCanvas
    i18n._STATE["lang"] = "es"
    P = QgsProject.instance()
    P.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
    utm = "EPSG:32614"
    spots = {"1": (500100, 2100100), "01": (500200, 2100200), "3": (502100, 2100100), "4": (502300, 2100300), "9": (509000, 2100000)}
    trees = []
    for key, n in (("1", 4), ("01", 8), ("3", 12), ("9", 5)):                # la 4 se levantó y no tenía árboles; la 9 cae fuera
        for i in range(n):
            trees.append(("POINT(%f %f)" % (spots[key][0] + i, spots[key][1]), [key, "Pinus patula", 20.0, "muerto" if i == 0 else "vivo"]))
    layer("Point", "arboles", utm, ("parcela:string(10)", "especie:string(40)", "dap:double", "condicion:string(10)"), trees)
    layer("Point", "sitios", "EPSG:4326", ("parcela:string(10)", "hojarasca:double", "suelo:double"), [])
    from qgis.core import QgsCoordinateTransform, QgsPointXY
    to = QgsCoordinateTransform(QgsCoordinateReferenceSystem(utm), QgsCoordinateReferenceSystem("EPSG:4326"), P)
    P.removeMapLayer(P.mapLayersByName("sitios")[0].id())
    sites = []
    for key, (x, y) in spots.items():
        p = to.transform(QgsPointXY(x, y))
        sites.append(("POINT(%.9f %.9f)" % (p.x(), p.y()), [key, 2.0, None if key == "3" else 50.0]))
    layer("Point", "sitios", "EPSG:4326", ("parcela:string(10)", "hojarasca:double", "suelo:double"), sites)
    layer("Polygon", "tipos de bosque", utm, ("tipo:string(30)",), [(square(500000, 2100000, 1000), ["Pinar"]), (square(502000, 2100000, 2000), ["Encinar"]), (square(505000, 2100000, 500), ["Oyamel"])])

    class Iface:
        def __init__(self):
            self.canvas = QgsMapCanvas()

        def mapCanvas(self):
            return self.canvas

        def __getattr__(self, _n):
            return lambda *a, **k: None
    q = QgisTools(Iface())
    run = lambda **a: q.registry.execute("forest_carbon", dict({"trees": "arboles", "open": False}, **a))  # noqa: E731

    def fails(name, text, **a):
        before = len(P.mapLayers())
        try:
            run(**a)
        except ToolError as exc:
            check(name, text in str(exc), exc)
        else:
            check(name, False, "no avisó")
        check(name + ": no deja nada a medias", len(P.mapLayers()) == before)

    eq = "Pinus: 100 + 0*D"                                                 # 100 kg por árbol: cuentas a mano
    with patch.object(settings, "download_dir", lambda: folder):
        out = run(plot_area="400", equation=eq, plots="sitios", strata="tipos de bosque", root_ratio=0.25)
        text = out["message"]
        # Pinar: parcelas de 3 y 7 vivos (7.5 y 17.5 t/ha) + 1 muerto (2.5 t/ha); Encinar: 11 vivos y una vacía
        pinar, encinar = 12.5 * 1.25 * .47 + 2.5 * .47 + 2, 13.75 * 1.25 * .47 + 1.25 * .47 + 2
        check("los dos estratos", "**Pinar**: %.1f t C/ha" % pinar in text and "**Encinar**: %.1f t C/ha" % encinar in text, text)
        check("avisa de la parcela de fuera, del estrato sin parcelas y del suelo incompleto", "Dejé fuera 1 parcela" in text and "Oyamel" in text and "No incluí el suelo" in text, text)
        check("dice lo que no incluye", "NO incluye: suelo" in text, text)
        book = load_workbook(out["path"])
        check("libro", book.sheetnames == ["Resumen", "Parcelas", "Árboles", "Método"])
        near("superficie del estrato", book["Resumen"]["B6"].value, 100, .5)           # Encinar va antes que Pinar
        near("superficie del otro", book["Resumen"]["B5"].value, 400, 1)
        plots = P.mapLayersByName("Carbono por parcela (t C/ha)")[0]
        strata = P.mapLayersByName("Carbono por estrato (t C/ha)")[0]
        check("4 parcelas en el mapa", plots.featureCount() == 4, plots.featureCount())
        values = {f["parcela"]: f["c_total"] for f in plots.getFeatures()}
        near("parcela sin árboles", values["4"], 2, 1e-6)
        near("«1» no se mezcla con «01»", values["01"], 17.5 * 1.25 * .47 + 2.5 * .47 + 2, .001)
        check("estratos con dato", {f["estrato"] for f in strata.getFeatures()} == {"Pinar", "Encinar"})
        total = sum(f["c_total"] for f in strata.getFeatures())
        near("total", total, sum(f["c_ha"] * f["hectareas"] for f in strata.getFeatures()), 5)
        check("mapas con colores", plots.renderer().type() == strata.renderer().type() == "graduatedSymbol")
        order = [n.layerId() for n in P.layerTreeRoot().findLayers()]
        check("los puntos van encima", order.index(plots.id()) < order.index(strata.id()))
        for lyr in (plots, strata):
            r = lyr.renderer()
            ranges = r.ranges()
            check("todas las entidades se dibujan", all(any(x.lowerValue() - 1e-9 <= f[r.classAttribute()] <= x.upperValue() + 1e-9 for x in ranges) for f in lyr.getFeatures()))
        n = len(P.mapLayers())
        out2 = run(plot_area="radio de 11.28 m", equation=eq, area_ha=500, zone="montana_tropical")
        check("sin capa de parcelas lo advierte", "Sin una capa de parcelas" in out2["message"], out2["message"])
        check("repetirlo sustituye las capas anteriores", os.path.exists(out2["path"]) and len(P.mapLayers()) == n - 1, len(P.mapLayers()))
        q.registry.execute("undo_last_change", {})
        check("deshacer quita la capa", not P.mapLayersByName("Carbono por parcela (t C/ha)"))
        fails("sin tamaño", "¿De qué tamaño", equation=eq)
        fails("sin ecuación en bosque templado", "¿Con qué ecuación", plot_area=400, zone="templado_coniferas")
        fails("Chave sin alturas ni densidad", "altura", plot_area=400, zone="selva_seca")
        fails("especie sin ecuación", "Pinus patula", plot_area=400, equation="Quercus: D")
        fails("campo que no existe", "no tiene el campo", plot_area=400, equation=eq, dbh="perimetro")
        fails("código en la ecuación", "No conozco", plot_area=400, equation="eval(D)")
        fails("capa sin diámetro", "No encontré el diámetro", trees="tipos de bosque", plot_area=400, equation=eq)
        layer("NoGeometry", "tabla", "", ("sitio:integer", "dbh:string(10)", "area_sitio:double"), [(None, [1, "20,5", 400.0]), (None, [1, "31", 400.0]), (None, [2, "15", 1000.0])])
        n = len(P.mapLayers())
        out3 = run(trees="tabla", equation="0.1*D^2")
        check("una tabla sin geometría sólo da el Excel", len(P.mapLayers()) == n and len(out3["files"]) == 1, out3)
        near("coma decimal y tamaño por renglón", load_workbook(out3["path"])["Árboles"]["D5"].value, 20.5, 1e-9)
        for lang in ("en", "pt", "fr"):
            shown = i18n.translate_text(text, lang)
            check("mensaje en " + lang, not any(w in shown for w in ("Calculé", "Incluye", "Dejé", "parcelas que", "El margen", "Sin parcelas", "madera muerta", "raíces")), shown)


app = QgsApplication([], True)
app.initQgis()
with TemporaryDirectory() as tmp:
    try:
        main(tmp)
    finally:
        QgsProject.instance().clear()
print("RESULTADO %d / %d" % (ok, total), flush=True)
os._exit(0 if ok == total else 1)
