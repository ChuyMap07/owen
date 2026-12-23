# Módulo core/sgm.py sin Internet: claves, índice, ligas, productos de la página, LEEME y descargas.
import os, sys, tempfile
_d = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.dirname(_d)]
from owen.core import sgm as G
ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1; print("OK ", name)
    else:
        fail += 1; print("FALLA", name, extra)


idx = G.index()
check("índice: 2,400 cartas 1:50 000 y 122 1:250 000", sum(r["escala"] == 50000 for r in idx.values()) == 2400 and
      sum(r["escala"] == 250000 for r in idx.values()) == 122)
check("todos los marcos en grados", all(-120 < r["bbox"][0] < -85 and 13 < r["bbox"][1] < 33 for r in idx.values()))
check("IDs como en los PDF del usuario", [idx[c]["id"] for c in ("G14-A61", "E13-B16", "H12-A24", "G14-C67")] ==
      [1294, 1129, 168, 1591])
check("claves en el texto", G.codes_in("descarga la g14a61, la G14-C67 y la G12-3; también E13 B16") ==
      ["G14-A61", "G14-C67", "G12-3", "E13-B16"], G.codes_in("descarga la g14a61, la G14-C67 y la G12-3; también E13 B16"))
check("no confunde estaciones ni años", G.codes_in("estación 28001 en 2020, EPSG:6372") == [])
check("hoja 1:250 000 publicada junto con otras", G.lookup("E13-2")["clave"] == "E13-2-5")
check("clave inexistente", G.lookup("Z99-A99") is None)
row = idx["G14-A61"]
check("liga del PDF", G.pdf_url(row) == "https://mapserver.sgm.gob.mx/Cartas_Online/geologia/1294_G14-A61_GM.pdf")
check("página de la carta", G.page_url(row).endswith("CLV50=1294&C250=0&edo=T") and
      G.page_url(idx["G12-3"]).endswith("C250=29"))
check("cartas en un rectángulo", "G14-C67" in [r["clave"] for r in G.in_bbox(-99.9, 24.55, -99.7, 24.7)])
page = ("<table><tr><td>Geofísica</td><td>Carta magnética de campo total</td><td><a href='https://mapserver.sgm.gob.mx/"
        "Cartas_Online/geofisica/1294_G14-A61_GF.pdf'>x</a></td></tr><tr><td>Geológica-Minera</td><td>Geológico - "
        "Minera</td><td><a href='https://mapserver.sgm.gob.mx/Cartas_Online/geologia/1294_G14-A61_GM.pdf'>x</a></td>"
        "</tr><tr><td>Temática:</td><td>Riesgo geológico</td><td><a href='https://mapserver.sgm.gob.mx/Cartas_Online/"
        "tematicas/oaxaca_riesgogeol.pdf'>x</a></td></tr></table>")
prods = G.products(row, opener=lambda u: page.encode())
check("productos de la página", len(prods) == 3 and prods[0][1] == "Carta magnética de campo total", prods)
own = G.own_products(row, prods)
check("sólo los de esta carta y sin el PDF geológico", [p[2].rsplit("/", 1)[1] for p in own] == ["1294_G14-A61_GF.pdf"], own)
tmp = tempfile.mkdtemp()
pdf = b"%PDF-1.5\n" + b"0" * 60000


def opener(u):
    return pdf if u.endswith(".pdf") else page.encode()


res = G.download_chart(row, tmp, opener=opener)
check("descarga a SGM_Cartas/<clave>", os.path.isfile(os.path.join(tmp, "SGM_Cartas", "G14-A61", "1294_G14-A61_GM.pdf")))
txt = open(os.path.join(tmp, "SGM_Cartas", "G14-A61", "LEEME_Owen.txt"), encoding="utf-8").read()
check("LEEME con ligas y productos", G.pdf_url(row) in txt and G.page_url(row) in txt and "_GF.pdf" in txt and
      "oaxaca" not in txt)
check("no vuelve a bajar lo que ya está", G.download_chart(row, tmp, opener=lambda u: (_ for _ in ()).throw(AssertionError()) if u.endswith(".pdf") else page.encode())["reused"])
try:
    G.download_chart(idx["G14-C67"], tmp, opener=lambda u: b"<html>403</html>")
    check("detecta que no llegó un PDF", False)
except G.SgmError:
    check("detecta que no llegó un PDF", True)
open(os.path.join(tmp, "SGM_Cartas", "G14-A61", "contactos_g14-a61.gpkg"), "w").close()
got = G.downloaded(tmp)
check("lista lo descargado y si está vectorizado", [(d["clave"], bool(d["vector"])) for d in got] == [("G14-A61", True)], got)
check("línea de contexto", G.context_line(tmp) == "Cartas geológicas del SGM descargadas: G14-A61")
def _refuse(_url, *_a):
    raise ConnectionRefusedError(111, "Connection refused")


G._request, G.time.sleep = _refuse, lambda _s: None
try:
    G.fetch(G.pdf_url(row))
    check("dice que el servidor del SGM no contesta", False)
except G.SgmError as exc:
    check("dice que el servidor del SGM no contesta", "mapserver.sgm.gob.mx" in str(exc) and "no es tu Internet" in str(exc), exc)
print("%d/%d" % (ok, ok + fail))
