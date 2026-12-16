# Marco Geoestadístico y Continuo de Elevaciones Mexicano sin Internet (core/marco.py y core/cem.py).
# Correr desde la raíz:  PYTHONPATH=. python3 pruebas/mexico_t.py
import io
import json
import os
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from owen.core import cem, inegi, marco

ok = bad = 0


def check(name, good, detail=""):
    global ok, bad
    ok += bool(good)
    bad += not good
    print("OK " if good else "XX ", name, ("| %s" % detail) if detail and not good else "")


# --- estados y niveles
check("32 estados", len(marco.STATES) == 32 and len({s[0] for s in marco.STATES}) == 32)
for text, want in [("municipios de Tamaulipas", ["28"]), ("nuevo leon y coahuila", ["19", "05"]),
                   ("baja california sur", ["03"]), ("baja california", ["02"]), ("estado de mexico", ["15"]),
                   ("edomex", ["15"]), ("cdmx", ["09"]), ("los estados de mexico", []), ("Michoacán", ["16"]),
                   ("veracruz de ignacio de la llave", ["30"]), ("yucatan", ["31"]), ("slp", ["24"]),
                   ("pinta el mapa de rojo", []), ("Querétaro y San Luis Potosí", ["22", "24"]),
                   ("los municipios del estado de Puebla", ["21"])]:
    got = marco.states_in(text)
    check("estados en «%s»" % text, got == want, str(got))
for text, want in [("estados y municipios", ["estados", "municipios"]), ("municipios del estado de Puebla",
                                                                        ["municipios"]),
                   ("localidades y AGEB", ["ageb", "localidades"]), ("localidades rurales", ["rurales"]),
                   ("municipalities", ["municipios"]), ("communes", ["municipios"]), ("los estados", ["estados"]),
                   ("municipios del Estado de México", ["municipios"])]:
    got = marco.levels_in(text)
    check("niveles en «%s»" % text, got == want, str(got))

# --- edición más reciente
rows = [{"CVE_UNICA": "794551163061", "TITULO": "Marco Geoestadístico 2025", "FECHA_PUBLICACION": "2025-12-15"},
        {"CVE_UNICA": "794551196649", "TITULO": "Marco Geoestadístico, Encuesta Intercensal 2025",
         "FECHA_PUBLICACION": "2026-09-22"},
        {"CVE_UNICA": "794551067314", "TITULO": "Marco Geoestadístico, diciembre 2023",
         "FECHA_PUBLICACION": "2023-12-15"},
        {"CVE_UNICA": "794551067284", "TITULO": "Marco Geoestadístico, Censo Agropecuario 2022",
         "FECHA_PUBLICACION": "2023-12-01"},
        {"CVE_UNICA": "889463835615", "TITULO": "Carta del Marco Geoestadístico 2020", "FECHA_PUBLICACION": "2021"},
        {"CVE_UNICA": "702825004386", "TITULO": "Marco geoestadístico 2014 versión 6.2 (DENUE)"},
        {"CVE_UNICA": "794551201800", "TITULO": "Mapa Topográfico municipal, Abasolo, Guanajuato"}]
c = marco.candidates(rows)
check("candidatos: sin agropecuario, cartas, DENUE ni mapas", [x["upc"] for x in c] ==
      ["794551196649", "794551163061", "794551067314"], str([x["title"] for x in c]))
check("edición: carpeta", marco.edition_slug("Marco Geoestadístico, Encuesta Intercensal 2025") ==
      "MG_Encuesta_Intercensal_2025")


def ficha(upc, n_states=32, related=()):
    hijos = [{"descrip": marco.state("%02d" % i)["name"], "url": "/contenidos/productos/prod_serv/x/marcogeo/%s/%02d_"
              "x.zip" % (upc, i), "peso": 50, "unidad": "MB"} for i in range(1, n_states + 1)]
    hijos.append({"descrip": "Marco Geoestadístico Integrado", "url": "/contenidos/x/%s/mg_integrado.zip" % upc,
                  "peso": 235, "unidad": "MB"})
    return {"success": True, "info": {"generales": {"titulo": "T%s" % upc, "edicion": 2026, "formatos": []},
                                      "multiarchivos": [{"descrip": "Nacional", "url": "/contenidos/x/%s_s.zip" % upc,
                                                         "peso": 2.8, "unidad": "GB", "hijos": hijos}],
                                      "relacionados": list(related)}}


FICHAS = {"794551196649": ficha("794551196649", related=[
              {"upc": "794551999999", "titulo": "Marco Geoestadístico 2026", "edicion": "2026"}]),
          "794551999999": ficha("794551999999", n_states=0),          # la nueva aún sin archivos por estado
          "794551163061": ficha("794551163061")}
calls = []


def opener(url, data):
    calls.append(url)
    if "busquedaMapas" in url:
        return rows if "Marco Geoestadístico" == (data or {}).get("busqueda") else []
    upc = url.split("upc=")[1].split("&")[0]
    return FICHAS[upc]


ed = marco.latest(opener)
check("la más reciente con archivos por estado (la 2026 sin estados se salta)", ed["upc"] == "794551196649",
      ed["upc"])
check("revisó primero la de 2026 que sólo estaba en «relacionados»",
      any("794551999999" in u for u in calls))
check("archivos: 32 estados + integrado", len(ed["files"]) == 33 and "00" in ed["files"] and
      ed["files"]["28"]["url"].startswith("https://www.inegi.org.mx/contenidos/"), str(list(ed["files"])[:3]))
check("tamaño en MB", ed["files"]["00"]["mb"] == 235)

# --- descarga simulada y lo ya descargado
tmp = tempfile.mkdtemp()
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    for suf in ("ent", "mun", "l", "a"):
        for ext in ("shp", "dbf", "shx", "prj"):
            z.writestr("conjunto_de_datos/28%s.%s" % (suf, ext), b"x")
data = buf.getvalue()
res = marco.download(ed, "28", tmp, opener=lambda u, d: data)
check("descarga a INEGI_Marco_Geoestadistico/<edición>/28_Tamaulipas",
      res["folder"].endswith(os.path.join(marco.FOLDER, ed["slug"], "28_Tamaulipas")),
      res["folder"])
check("capa de municipios", (marco.layer_file(res["folder"], "28", "municipios") or "").endswith("28mun.shp"))
again = marco.download(ed, "28", tmp, opener=lambda u, d: 1 / 0)
check("misma edición: no se vuelve a bajar", again["already"])
got = marco.downloaded(tmp)
check("descargados", [d["cve"] for d in got] == ["28"] and got[0]["name"] == "Tamaulipas", str(got))
check("línea de contexto", "Tamaulipas" in marco.context_line(got) and "más reciente" in marco.context_line(got))

# --- CEM
rows_cem = [{"CVE_UNICA": "794551151600", "TITULO": "Continuo de Elevaciones Mexicano 4.0", "EDICION": "2025",
             "FECHA_PUBLICACION": "2025-11-27"},
            {"CVE_UNICA": "702825007022", "TITULO": "Uso del suelo y vegetación. Serie III. Continuo Nacional"},
            {"CVE_UNICA": "111", "TITULO": "Continuo de Elevaciones Mexicano 3.0 (CEM 3.0)", "EDICION": "2013"}]
cc = cem.candidates(rows_cem)
check("CEM: versiones ordenadas", [x["upc"] for x in cc] == ["794551151600", "111"], str(cc))
gen = {"titulo": "Continuo de Elevaciones Mexicano 4.0", "edicion": 2025,
       "descripcion": "modelo de 12.5 metros ... continuo de 15 metros de resolución",
       "formatos": [{"extension": "TIF", "peso": 8.9, "siglas": "GB",
                     "url": {"valor": "/contenidos/productos/x/relieve/794551151600_t.zip"}}]}
ced = cem.latest(lambda u, d: rows_cem if "busqueda" in u else {"success": True, "info": {"generales": gen}})
check("CEM: la 4.0 con su TIF", ced["upc"] == "794551151600" and ced["slug"] == "CEM_4" and
      ced["url"].endswith("_t.zip") and ced["resolution"] == "15 m", str(ced))

# índice del ZIP por rangos: uno pequeño con un TIF «guardado» y otro comprimido
for method, want in ((zipfile.ZIP_STORED, True), (zipfile.ZIP_DEFLATED, False)):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=method) as z:
        z.writestr("conjunto_de_datos/continuo.tfw", b"0\n" * 10)
        z.writestr("conjunto_de_datos/continuo.tif", b"II*\x00" + b"\x00" * 5000)
    blob = buf.getvalue()

    def rng(url, span, blob=blob):
        s, l = span
        return blob[s:s + l], len(blob)
    mem, total = cem.zip_members("https://www.inegi.org.mx/x.zip", rng)
    tif = [m for m in mem if m["name"].endswith(".tif")][0]
    check("ZIP por rangos: %d miembros, método %d" % (len(mem), method), total == len(blob) and len(mem) == 2)
    path = cem.remote_source({"url": "https://www.inegi.org.mx/x.zip", "slug": "CEM_t"}, None, rng)
    check("lectura remota %s" % ("posible (guardado)" if want else "imposible (comprimido)"), bool(path) == want,
          str(path))
    if want:
        start = int(path.split("/vsisubfile/")[1].split("_")[0])
        check("el desplazamiento apunta al TIF", blob[start:start + 4] == b"II*\x00")

bb = cem.chart_bbox("F14B24")
check("rectángulo de la carta F14B24 (EPSG:6372)", bb and 2.0e6 < bb[0] < 3.2e6 and 0.8e6 < bb[1] < 1.6e6 and
      20000 < bb[2] - bb[0] < 40000, str(bb))
check("carta inexistente", cem.chart_bbox("Z99Z99") is None)
args = cem.warp_args("in.tif", "out.tif", (1, 2, 3, 4))
check("gdalwarp: rectángulo y SRC", args[:7] == ["-te", "1.000", "2.000", "3.000", "4.000", "-te_srs", "EPSG:6372"]
      and args[-2:] == ["in.tif", "out.tif"])
check("nombre de recorte seguro", os.path.basename(cem.out_path(tmp, ced, "Área de estudio / 2")) ==
      "CEM_area_de_estudio_2.tif")

print("\n%d/%d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
