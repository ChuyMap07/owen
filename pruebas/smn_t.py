"""Pruebas sin Internet de la fuente SMN-CONAGUA (PYTHONPATH=. python3 pruebas/smn_t.py)."""
import io, os, sys, tempfile, types, zipfile
sys.modules.setdefault("qgis", types.ModuleType("qgis"))
from owen.core import smn  # noqa: E402

ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    print(("OK  " if cond else "FALLA ") + name)


check("claves", smn.stations_in("estación 28001 y 1001, normales 1991-2020, 500 m") == ["28001", "1001"])
check("claves pegadas", smn.stations_in("28001,28002") == ["28001", "28002"])
check("no años ni medidas", smn.stations_in("buffer de 1500 m en 2020, 1500,5 mm") == [])
check("01001 → 1001", smn.valid_station("01001") == "1001")
check("tipos", smn.kinds_in("datos diarios y normales 1991-2020") == ["diarios", "normales_9120"])
check("todas las normales", smn.kinds_in("las normales") == ["normales_9120", "normales_8110", "normales_7100",
                                                            "normales_6190"])
check("estados", smn.state_in("de Veracruz") == "VERACRUZ DE IGNACIO DE LA LLAVE" and
      smn.state_in("de Baja California Sur") == "BAJA CALIFORNIA SUR" and
      smn.state_in("de la ciudad de México") == "CIUDAD DE MÉXICO")

KML = """<kml><Document><name>Estaciones climatológicas semana: 50 de 2026</name>
<Placemark><ExtendedData><SchemaData>
<SimpleData name="CLAVE">28001</SimpleData><SimpleData name="NOMBRE">ABASOLO (DGE)</SimpleData>
<SimpleData name="ESTADO">TAMAULIPAS</SimpleData><SimpleData name="SITUACION">OPERANDO</SimpleData>
<SimpleData name="LONGITUD">-98.39</SimpleData><SimpleData name="LATITUD">24.0655</SimpleData>
<SimpleData name="DIARIOS">https://smn.conagua.gob.mx/x/Diarios/tamps/dia28001.txt</SimpleData>
<SimpleData name="NORMALES_1991_2020">https://smn.conagua.gob.mx/x/Normales9120/tamps/nor9120_28001.txt</SimpleData>
</SchemaData></ExtendedData></Placemark>
<Placemark><ExtendedData><SchemaData><SimpleData name="CLAVE">28002</SimpleData>
<SimpleData name="SITUACION">SUSPENDIDA</SimpleData><SimpleData name="LONGITUD">-98</SimpleData>
<SimpleData name="LATITUD">24</SimpleData><SimpleData name="NOMBRE">AGUA &amp; SAL</SimpleData>
</SchemaData></ExtendedData></Placemark></Document></kml>"""
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("doc.kml", KML)
title, rows = smn.parse_catalog(buf.getvalue())
check("catálogo", title.endswith("50 de 2026") and len(rows) == 2 and rows[0]["ACTIVA"] == 1 and rows[1]["ACTIVA"] == 0)
check("html desescapado", rows[1]["NOMBRE"] == "AGUA & SAL")
check("semana", smn.week_of(title) == (50, 2026))
try:
    smn.parse_catalog(b"no es zip")
    check("KMZ malo avisa", False)
except smn.SmnError:
    check("KMZ malo avisa", True)

DIA = ("ESTACIÓN : 28001\n\nFECHA\t\tPRECIP\tEVAP\tTMAX\tTMIN\n\t\t(mm)\t(mm)\t(°C )\t(°C)\n"
       "1978-12-01\t0\t1.2\t28\t15\n1979-02-07\t0\tNULO\tNULO\tNULO\n")
text, n = smn.daily_csv(DIA)
check("CSV de diarios", n == 2 and text.splitlines() == ["fecha,precip_mm,evap_mm,tmax_c,tmin_c", "1978-12-01,0,1.2,28,15",
                                                        "1979-02-07,0,,,"])


def opener(url):
    if url.endswith("dia28001.txt"):
        return DIA.encode("utf-8")
    if url.endswith("nor9120_28001.txt"):
        return "NORMAL".encode("utf-8")
    raise smn.SmnError("El SMN no tiene ese archivo (404): %s" % url)


root = tempfile.mkdtemp()
st = dict(rows[0])
out = smn.download_station(st, root, ["diarios"], opener=opener)
check("carpeta de la estación", out["folder"].endswith(os.path.join("SMN_Estaciones", "28001")))
check("archivos", sorted(os.listdir(out["folder"])) == ["LEEME_Owen.txt", "dia28001.txt", "diarios_28001.csv"])
out2 = smn.download_station(st, root, ["normales_9120", "mensuales"], opener=opener)
txt = open(os.path.join(out2["folder"], smn.README), encoding="utf-8").read()
check("el LEEME conserva lo anterior", "dia28001.txt" in txt and "nor9120_28001.txt" in txt and "Estadística mensual" in txt)
check("descargadas", smn.downloaded_stations(root) == ["28001"])
check("línea de contexto", smn.context_line(root) == "Estaciones del SMN: catálogo sin descargar; con datos: 28001")
s = smn.summary([dict(out, station=st)], [("28099", "El SMN no tiene ese archivo")], root)
check("resumen", "**28001**" in s and "Carpeta:" in s and "Liga:" in s and "✗ **28099**" in s)
print("%d/%d" % (ok, ok + fail))
