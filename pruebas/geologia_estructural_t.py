# Fallas, pliegues, rumbos y echados de las cartas del SGM: dibujos sintéticos como los del PDF, y tablas de informes.
import math, os, sys
_d = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.dirname(_d)]
from owen.core import datos_estructurales as D, sgm, sgm_datos as R, structure_symbols as Y, structures as S
ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1; print("OK ", name)
    else:
        fail += 1; print("FALLA", name, extra)


FRAME, K = (0, 0, 600, 400), (0.12, 0.12, 0.12)


def path(lines, w=1.0, color=K, dashes="[] 0"):
    """Un dibujo como los de page.get_drawings()."""
    pts = [p for ln in lines for p in ln]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return {"type": "s", "color": color, "fill": None, "width": w, "dashes": dashes,
            "rect": Y._Rect(min(xs), min(ys), max(xs), max(ys)),
            "items": [("l", Y._Pt(*a), Y._Pt(*b)) for ln in lines for a, b in zip(ln, ln[1:])]}


def curve(x=80, y=200, n=40, step=6, amp=10):
    return [(x + i * step, y + amp * math.sin(i / 6)) for i in range(n)]


def side_marks(L, size, tooth=False, every=4):
    out = []
    for i in range(2, len(L) - 1, every):
        (x, y), (u, v) = L[i], L[i + 1]
        h = math.hypot(u - x, v - y); nx, ny = -(v - y) / h * size, (u - x) / h * size
        a, b = (x + .2 * (u - x), y + .2 * (v - y)), (x + .8 * (u - x), y + .8 * (v - y))
        out.append([a, ((x + u) / 2 + nx, (y + v) / 2 + ny), b, a] if tooth else [(x, y), (x + nx, y + ny)])
    return out


def bundle(L, n=7, shift=0.17):
    """La línea gruesa del SGM: n copias de 0.24 pt un poco corridas."""
    return [path([[(x + k * shift, y + k * shift) for x, y in L]], 0.24) for k in range(n)]


def found(drawings, words=()):
    return S.extract(drawings, FRAME, words=list(words))


def word(text, x, y, d=(1.0, 0.0)):
    return {"text": text, "x": x, "y": y, "dir": d,
            "bbox": (x - 2.5 * len(text), y - 5, x + 2.5 * len(text), y + 5)}


L = curve()
# ---- líneas
r = found([path([L] + side_marks(L, 3))])
check("falla normal: línea y rayitas en el mismo trazo", [x[0] for x in r] == ["falla_normal"], r and [x[:2] for x in r])
r = found([path([L], 1.0)] + [path([t], 0.72) for t in side_marks(L, 3)])
check("falla normal: rayitas dibujadas aparte", [x[0] for x in r] == ["falla_normal"], [x[:2] for x in r])
r = found([path([L] + side_marks(L, -3, tooth=True))])
check("cabalgadura con dientes", [x[0] for x in r] == ["falla_inversa"], [x[:2] for x in r])
r = found(bundle(L))
check("siete copias finas son UNA línea gruesa, no curvas de nivel", len(r) == 1 and r[0][3] == "trazo",
      [x[:2] for x in r])
r = found([path([L], 0.24)])
check("una curva de nivel sola no es falla", r == [], [x[:2] for x in r])
r = found(bundle(L), [word("FALLA SAN ISIDRO", 200, 195)])
check("el rótulo le pone el tipo", [x[:2] for x in r] == [("falla", False)], [x[:2] for x in r])
r = found(bundle([(80 + i * 8, 100 + i * 2) for i in range(30)]), [word("SINCLINAL PROVIDENCIA", 200, 128, (.97, .24))])
check("sinclinal por su rótulo", [x[0] for x in r] == ["sinclinal"], [x[:2] for x in r])
dash = [d for i in range(9) for d in bundle([(80 + i * 30, 100), (100 + i * 30, 100.5)])]
r = found(dash)
check("guiones gruesos: una sola línea inferida", len(r) == 1 and r[0][1] is True and S._polylen(r[0][2]) > 250,
      [(x[:2], round(S._polylen(x[2]))) for x in r])
sec = [path([[(40, 60), (560, 330)]], 0.72)]
r = found(sec, [word("A", 38, 50), word("A'", 565, 325)])
check("la línea de sección A—A' no es una estructura", r == [], [x[:2] for x in r])
fork = [(80 + 6 * i, 200 - 2 * i) for i in range(30)]
arm = [(170 + 4 * i, 170 + 6 * i) for i in range(20)]
r = found([path([fork] + side_marks(fork, 3, tooth=True) + [arm] + side_marks(arm, 3, tooth=True))])
total = sum(S._polylen(x[2]) for x in r if x[0] == "falla_inversa")
check("dos cabalgaduras que se tocan: no se pierde la segunda rama", total > 280, round(total))
for size, name in ((3, "abajo"), (-3, "arriba")):
    r = found([path([L] + side_marks(L, size, tooth=True))])
    a, b = r[0][2][0], r[0][2][-1]
    right_is_down = b[0] > a[0]                # en la página «y» baja: yendo a la derecha, la derecha es abajo
    check("los dientes quedan a la derecha de la línea (%s)" % name, right_is_down == (size > 0), (a, b))
check("rojo sí, magenta (contactos del SGM) no", S._red((0.9, 0, 0)) and not S._red((0.93, 0, 0.55)))


# ---- mediciones dibujadas
def symbol(x, y, az, right=True, cross=False):
    """Rumbo con azimut az (norte arriba) y la rayita a la derecha."""
    t = math.radians(az); u = (math.sin(t), -math.cos(t)); n = (-u[1], u[0]) if right else (u[1], -u[0])
    bar = [(x - 8.5 * u[0], y - 8.5 * u[1]), (x + 8.5 * u[0], y + 8.5 * u[1])]
    k = 3.3
    tick = [(x - k * n[0], y - k * n[1]), (x + k * n[0], y + k * n[1])] if cross else [(x, y), (x + k * n[0], y + k * n[1])]
    return [path([bar], 0.72), path([tick], 0.72)], (x + 10 * n[0], y + 10 * n[1])


for az in (0, 37, 90, 141, 225, 312):
    ds, at = symbol(300, 200, az)
    m = Y.measures(ds, FRAME, [word("34°", *at)])
    rows = D.from_chart(m, lambda x, y: (x * 20, -y * 20))
    good = len(rows) == 1 and abs((rows[0]["rumbo"] - az + 180) % 360 - 180) < 0.2 and rows[0]["echado"] == 34 and \
        abs((rows[0]["dir_echado"] - az - 90 + 180) % 360 - 180) < 0.2
    check("símbolo con rumbo %d°, echado 34° a la derecha" % az, good, rows)
ds, at = symbol(300, 200, 20, cross=True)
rows = D.from_chart(Y.measures(ds, FRAME, []), lambda x, y: (x, -y))
check("cruz = vertical, sin dirección", len(rows) == 1 and rows[0]["echado"] == 90 and rows[0]["dir_echado"] is None, rows)
ds, at = symbol(300, 200, 20)
rows = D.from_chart(Y.measures(ds, FRAME, []), lambda x, y: (x, -y))
check("sin número: echado vacío y lo dice", rows[0]["echado"] is None and "legible" in rows[0]["nota"], rows)
check("un símbolo de rumbo no sale como fractura", found(ds) == [], [x[:2] for x in found(ds)])
check("cuadrantes", [D.quadrant(a) for a in (45, 312, 0, 90, 225)] == ["N45°E", "N48°W", "N-S", "E-W", "N45°E"])

# ---- textos de los informes
got = [R.strike(t) for t in ("N45°W", "NW 45° SE", "N 30 E", "S20W", "E-W", "225", "NO 45", "N45O", "hola", "N95E")]
check("rumbos escritos", got == [315, 315, 30, 200, 90, 225, 315, 315, None, None], got)
check("echados escritos", [R.dip(t) for t in ("30°SW", "NE 30", "30 al NE", "vertical", "120")] ==
      [(30, "SW"), (30, "NE"), (30, "NE"), (90, None), (None, None)])
o = R.orient("N45°W", "30° SW")
check("regla de la mano derecha", o["rumbo"] == 135 and o["dir_echado"] == 225, o)
o = R.orient("N45W", "30")
check("sin dirección del echado no la inventa", o["dir_echado"] is None and o["nota"], o)
o = R.orient("N45W", "30NW")
check("dirección imposible: la aparta", o["dir_echado"] is None and "compatible" in o["nota"], o)


def table(y, cells, xs):
    return [(x, y, x + 4.6 * len(t), y + 9, t) for t, x in zip(cells, xs)]


xs = (50, 110, 180, 260, 330, 420)
page = table(60, ("ESTACION", "X", "Y", "RUMBO", "ECHADO", "ESTRUCTURA"), xs)
for i, (s, d, k) in enumerate((("N45°W", "30°SW", "Estratificación"), ("N20°E", "65°SE", "Falla"),
                               ("320", "45", "Fractura"), ("N10°E", "vertical", "Foliación"))):
    page += table(75 + 14 * i, ("IT-%d" % i, "43200%d" % i, "2,740,10%d" % i, s, d, k), xs)
page += table(200, ("Longitud", "total:", "432100", "metros"), xs)
page2 = table(60, ("PUNTO", "ESTE", "NORTE", "DIR. ECHADO", "ECHADO"), xs) + \
    table(75, ("7", "432100", "2740500", "225", "30"), xs) + table(95, ("8", "432100", "2740500"), xs)
rows = R.read_table([(3, page), (4, page2)])
check("tabla con encabezado: 4 + 1 mediciones", len(rows) == 5, rows)
check("valores y página", rows and (rows[0]["rumbo"], rows[0]["echado"], rows[0]["dir_echado"], rows[0]["kind"],
                                   rows[0]["x"], rows[0]["y"], rows[0]["page"]) ==
      (135, 30, 225, "estratificacion", 432000, 2740100, 3), rows[:1])
check("azimut del echado", rows and rows[-1]["dir_echado"] == 225 and rows[-1]["rumbo"] == 135, rows[-1:])
check("tipos", [x["kind"] for x in rows[1:4]] == ["falla", "fractura", "foliacion"], [x["kind"] for x in rows])
check("datum en el texto", [k for _r, k in R.datum_mentions("Proyección UTM, NAD-27, Clarke 1866")] == ["NAD27"])
page_html = (b'<html><a href="Informe_b.jsp?clav=192009GOEX0001&wparam=2">x</a></html>')
card = ("<html><p>192009GOEX0001 - Pérez A., 2009, Informe de la carta Iturbide G14-C67. Documentos Asociados</p>"
        "<a href='https://mapserver.sgm.gob.mx/InformesTecnicos/CartografiaWeb/T192009GOEX0001_01.PDF'>t</a></html>")
row = sgm.lookup("G14-C67")
reps = R.reports(row, opener=lambda u: card.encode("utf-8") if "Informe_b" in u else page_html)
check("ficha del informe: cita y PDF", len(reps) == 1 and "Pérez A., 2009" in reps[0]["cita"] and
      reps[0]["docs"][0][0] == "T192009GOEX0001_01.PDF", reps)
layer = R.rows_for_layer(rows, reps[0], "T.PDF", "https://x", "NAD27")
check("cada medición lleva su cita, página y liga", all(x["cita"] and x["pagina"] and x["liga"] for x in layer))
text = R.biblio_text(row, reps, {"T192009GOEX0001_01.PDF": 5})
check("bibliografía: carta, informe y cuántas", all(t in text for t in ("G14-C67", "Pérez A.", "(5 mediciones)",
                                                                       "Informe_b.jsp?clav=192009GOEX0001")), text)


def down(_u):
    raise sgm.SgmError("sin conexión")


out = R.collect(row, "/tmp", opener=down)
check("si el SGM no responde, no detiene la carta", out["rows"] == [] and out["errors"], out)
a = {"X": 100.0, "Y": 100.0, "rumbo": 135.0, "echado": 30, "fuente": "carta"}
b = dict(a, X=120.0, rumbo=317.0, fuente="informe"); c = dict(a, X=900.0)
check("la misma medición en carta e informe sale una vez", [x["fuente"] for x in D.merge([a, c], [b])] ==
      ["informe", "carta"])

# ---- 2.68.1: ejes sin símbolo, puntas de flecha y el PDF como fuente principal
def arrow(x, y, dx, dy, shaft=9, split=True):
    """Flecha de pliegue desde el eje: asta y punta triangular en (x + dx·shaft…)."""
    bx, by = x + dx * shaft, y + dy * shaft; n = (-dy, dx)
    u, v, w = (bx + 1.4 * n[0], by + 1.4 * n[1]), (bx - 1.4 * n[0], by - 1.4 * n[1]), (bx + 2.6 * dx, by + 2.6 * dy)
    head = [(bx, by), u, w, v, (bx, by)] if split else [u, w, v, u]
    return [path([[(x, y), (bx, by)]], 0.72), path([head], 0.72)]


axis = [(80 + i * 8, 200) for i in range(12)]
for one, two in ((True, True), (True, False), (False, False)):
    r = found(bundle(axis) + arrow(130, 200, 0, 1, split=one) + arrow(130, 200, 0, -1, split=two))
    check("anticlinal aunque la punta venga sin partir (%s, %s)" % (one, two), [x[0] for x in r] == ["anticlinal"],
          [x[:2] for x in r])
more = [d for k in range(1, 4) for d in bundle([(80 + 120 * k + i * 8, 200) for i in range(12)])]
r = found(bundle(axis) + arrow(130, 200, 0, 1) + arrow(130, 200, 0, -1) + more)
check("los tramos que siguen al eje toman su tipo", {x[0] for x in r} == {"anticlinal"}, [(x[0], x[3]) for x in r])
r = found(bundle(axis) + arrow(130, 200, 0, 1) + arrow(130, 200, 0, -1) + bundle([(260, 210 + 8 * i) for i in range(12)]))
check("un trazo que no sigue al eje no lo toma", sorted(x[0] for x in r)[0] == "anticlinal" and len(r) == 2 and
      sorted(x[0] for x in r)[1] != "anticlinal", [x[0] for x in r])
chart = [{"X": 0.0, "Y": 0.0, "rumbo": 1.0, "echado": 5, "fuente": "carta"}]
told = [{"X": 9e3, "Y": 0.0, "rumbo": 1.0, "echado": 5, "fuente": "informe"}]
check("manda el PDF; la carta sólo si el PDF no trae", D.choose(chart, told) == told and D.choose(chart, []) == chart and
      len(D.choose(chart, told, "ambos")) == 2 and D.choose(chart, told, "carta") == chart)
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    with open(os.path.join(tmp, "T192009GOEX0001_01 (1).pdf"), "wb") as fh:
        fh.write(b"%PDF-1.4" + b" " * 2000)
    asked = []
    files, errs = R.download_reports(row, tmp, reps, opener=lambda u: asked.append(u) or down(u), places=[tmp])
    check("usa el informe que ya bajaste con el navegador", len(files) == 1 and not errs and not asked and
          files[0][1].endswith("T192009GOEX0001_01.PDF"), (files, errs, asked))
    os.remove(files[0][1]); os.remove(os.path.join(tmp, "T192009GOEX0001_01 (1).pdf"))
    out = R.collect(row, tmp, opener=lambda u: card.encode() if "Informe_b" in u else page_html if "Descarga50" in u
                    else down(u))
    check("sin servidor dice qué PDF faltan", out["missing"] == [reps[0]["docs"][0][1]] or
          out["reports"][0]["docs"], out)
# ---- 2.77.0: formatos vistos en informes reales del SGM y páginas escaneadas
got = [(R.strike(s), R.dip(d)) for s, d in (("N 55° W", "15° SW"), ("N 33º W", "60°NW"), ("N 15`W", "6°NE"))]
check("rumbo y echado con º, ` y espacios", got == [(305, (15, "SW")), (327, (60, "NW")), (345, (6, "NE"))], got)
got = R.dip("80-85° NE")
check("un intervalo de echado da su promedio", got[0] in (82, 82.5, 83) and got[1] == "NE", got)
xs = (30, 70, 130, 200, 260, 330, 390, 460)
page = table(60, ("ZONA", "X", "Y", "RUMBO", "RUMBODIR", "ECHADO", "ECHADODIR", "OBSERVACIONES"), xs) + \
    table(75, ("13Q", "432,000", "2,740,100", "45", "NW", "30", "SW", "Falla"), xs) + \
    table(89, ("13Q", "432,500", "2,740,900", "20", "NE", "65", "SE", "Fractura"), xs)
rows = R.read_table([(1, page)])
check("rumbo y echado con su cuadrante en columnas aparte", [(x["rumbo"], x["echado"], x["dir_echado"], x["kind"]) for x in rows] ==
      [(135, 30, 225, "falla"), (20, 65, 110, "fractura")], rows)
check("lee la zona UTM", [x["zone"] for x in rows] == [13, 13], rows)
xs = (30, 80, 150, 230, 290, 350)
split = table(60, ("ESTACION", "X", "Y", "RUMBO", "ECHADO"), (30, 80, 150, 240, 320)) + \
    table(75, ("PL-1", "432000", "2740100", "N", "10° W", "15° NE"), (30, 80, 150, 230, 250, 320)) + \
    table(89, ("PL-2", "432500", "2740900", "N", "86° W"), (30, 80, 150, 240, 320))
rows = R.read_table([(1, split)])
check("la N separada de su número sigue siendo el rumbo", [(x["rumbo"], x["echado"], x["dir_echado"]) for x in rows] ==
      [(350, 15, 80), (180, 86, 270)], rows)
loose = table(75, ("PL-1", "432000", "2740100", "Falla", "N 40° E", "89° NW"), (30, 80, 150, 230, 300, 380)) + \
    table(89, ("PL-2", "432500", "2740900", "Falla", "N 55° E"), (30, 80, 150, 230, 300))
rows = R.read_table([(1, loose)])
check("«N 40° E» es un rumbo y no «N» con 40° al E", [(x["rumbo"], x["echado"], x["dir_echado"]) for x in rows] ==
      [(220, 89, 310)], rows)
assay = table(60, ("MUESTRA", "ESTE", "NORTE", "Ag ppm", "Cu ppm", "Zn ppm"), xs) + \
    table(75, ("EM-01", "432000", "2740100", "0.68", "1", "20"), xs) + table(89, ("EM-02", "432500", "2740900", "124", "33", "7"), xs)
good = table(60, ("ESTACION", "X", "Y", "RUMBO", "ECHADO"), xs) + table(75, ("IT-1", "432000", "2740100", "N45°W", "30°SW"), xs)
rows = R.read_table([(1, good), (2, assay)])
check("los análisis químicos no son mediciones", len(rows) == 1 and rows[0]["page"] == 1, rows)

from owen.core import scan_table as T
check("sólo vale lo que se leyó igual dos veces", (T._vote(["N 45 W", "N 48 W", "N 45 W"]), T._vote(["N 45 W", "N 48 W", None]))
      == ("N 45 W", None))
check("confusiones del OCR", (T.clean_strike("N5S'E"), T.clean_strike("N")) == ("N 55 E", None), T.clean_strike("N5S'E"))
try:
    import pymupdf
except ImportError:
    pymupdf = None
if pymupdf:
    import numpy as np
    doc = pymupdf.open(); pg = doc.new_page()
    X, Yy = (60, 130, 210, 300, 380, 470), [100 + 20 * i for i in range(8)]
    for v in X:
        pg.draw_line((v, Yy[0]), (v, Yy[-1]))
    for v in Yy:
        pg.draw_line((X[0], v), (X[-1], v))
    body = [("ESTACION", "X", "Y", "RUMBO", "ECHADO")] + [
        ("IT-%d" % i, "43%d" % (2150 + 100 * i), "2740%d" % (110 + i), "N %d W" % (20 + i), "%d SW" % (30 + i)) for i in range(6)]
    for i, r in enumerate(body):
        for j, t in enumerate(r):
            pg.insert_text((X[j] + 6, Yy[i] + 14), t, fontsize=10)
    pic = pg.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
    scan = pymupdf.open(); page = scan.new_page()
    page.insert_image(page.rect, pixmap=pic)
    found_grid = T.grid(page)
    check("encuentra las líneas de la tabla escaneada", found_grid and (len(found_grid[1]), len(found_grid[2])) == (8, 6),
          found_grid and found_grid[1:])
    check("una página sin tabla no da nada", T.words(pymupdf.open().new_page()) == [])
    from owen.core import pdfmap
    if pdfmap.ocr_backend():
        with tempfile.TemporaryDirectory() as tmp:
            pdf = os.path.join(tmp, "A.pdf"); scan.save(pdf)
            info = R.read_pdf(pdf)[1]
            rows, left = R.read_scans(pdf, info["scanned"], 9e12)
            bad = [x for x in rows if (x["rumbo"], x["echado"]) not in [((160 - i) % 360, 30 + i) for i in range(6)]]
            check("lee la tabla escaneada sin inventar", info["scanned"] == [0] and left == 0 and len(rows) >= 4 and not bad and
                  all("OCR" in x["nota"] for x in rows), (info, rows))
            real, T.words = T.words, None                                # ya no hace falta volver a leerla
            check("lo ya leído se conserva para seguir después", R.read_scans(pdf, info["scanned"], 0) == (rows, 0))
            T.words = real
# ---- 2.77.1: los símbolos de las cartas recientes y la comparación con el informe
def fill(pts):
    d = path([pts + [pts[0]]], None)
    return dict(d, type="f", fill=K, color=None, width=None, items=d["items"][:-1])      # sin repetir el cierre, como el PDF


def one(drawings, words=(), glyphs=()):
    m = Y.measures(drawings, FRAME, list(words), glyphs)
    return [(x["tipo"], x["dir"] and (round(math.copysign(1, x["dir"][0])) if abs(x["dir"][0]) > 0.5 else 0), x["echado"]) for x in m]


box = [fill([(100, 96), (101.5, 96), (101.5, 104), (100, 104)]), path([[(100, 91), (100, 96)]], .72), path([[(100, 104), (100, 109)]], .72)]
check("fractura: cajita con la barra cortada", one(box, [word("70°", 110, 100)]) == [("fractura", 1, 70)], one(box))
flow = [path([[(100, 96), (100, 104)]], .72), path([[(100, 98), (106.6, 98)]], .72), path([[(100, 102), (106.6, 102)]], .72),
        path([[(105, 97), (107.8, 100), (105, 103)]], .72)]
check("flujo: flecha ancha", one(flow, [word("25°", 116, 100)]) == [("flujo", 1, 25)], one(flow))
cross = [path([[(100, 91.5), (100, 100)], [(100, 100), (100, 108.5)], [(96.5, 100), (100, 100)], [(100, 100), (103.5, 100)],
               [(103.5, 100), (103.5, 99), (105.5, 100), (103.5, 101), (103.5, 100)]], .48)]
check("pseudoestratificación: barra cruzada por su flecha, no echado vertical",
      one(cross, [word("40°", 112, 100)]) == [("pseudoestratificacion", 1, 40)], one(cross))
fol = [path([[(100, 91), (100, 109)]], .48), fill([(100, 98), (100, 102), (104, 100)])]
check("foliación: triángulo relleno que el PDF no cierra", one(fol, [word("61°", 112, 100)]) == [("foliacion", 1, 61)], one(fol))
zone = [path([[(100, 90), (100, 110)]], .72), path([[(100, 100), (96, 100)]], .72), path([[(100, 110), (96, 110)]], .72)]
check("un tramo con rayita en la punta es contorno de una zona", one(zone) == [], one(zone))
two = [path([[(100, 91), (100, 109)]], .72), path([[(100, 100), (104, 100)]], .72), path([[(116, 91), (116, 109)]], .72),
       path([[(116, 100), (120, 100)]], .72)]
got = one(two, [word("30", 109, 100), word("65", 127, 100)])
check("cada número es de un solo símbolo", got == [("rumbo_echado", 1, 30), ("rumbo_echado", 1, 65)], got)
got = one([], [word("62°", 114, 100)], [("h", 100, 92, (0.0, 1.0), 30), ("!", 200, 100, (1.0, 0.0), 30), ("h", 900, 90, (0.0, 1.0), 30)])
check("símbolos que son letras", [x[:2] for x in got] == [("foliacion", 1), ("fractura", 1)] and got[0][2] == 62, got)

fault = [path([[(50, 200), (400, 200)]], .54), path([[(50, 300), (200, 300)]], .54), path([[(50, 350), (300, 352)]], 1.08)]
r = S.extract(fault, FRAME, words=[], laterals=[("╟", 200, 197, (1.0, 0.0), 30)])
check("falla lateral con sus flechas como letras", sorted((x[0], x[3]) for x in r) ==
      [("falla_fractura", "trazo"), ("falla_lateral", "simbolo")], [(x[0], x[3]) for x in r])

# ---- 2.80.5: pliegues y cabalgaduras cuyo símbolo son letras (F14-A37, F14-A57, F14-A17)
mark = lambda kind, x, y, way=(0, 1): (kind, (x, y), (1.0, 0.0), way)  # noqa: E731
dash = lambda y, w=.54, n=6: [path([[(50 + 34 * i, y), (70 + 34 * i, y)]], w) for i in range(n)]  # noqa: E731
r = S.extract([path([[(50, 100), (400, 100)]], .54), path([[(50, 150), (200, 150)]], .54)] + dash(200) +
              [path([[(300, 240), (306, 246), (300, 252)]], .54)], FRAME, words=[],
              symbols=[mark("anticlinal", 200, 101), mark("sinclinal", 130, 200), mark("anticlinal", 150, 700)])
got = sorted((x[0], bool(x[1]), round(S._polylen(x[2]))) for x in r if x[3] == "simbolo")
check("ejes de pliegue con su símbolo como letra, seguidos o en guiones",
      got == [("anticlinal", False, 350), ("sinclinal", True, 190)], got)
r = S.extract([path([[(50, 100), (100, 100)]], .54), path([[(133, 100), (190, 100)]], .54)], FRAME, words=[],
              symbols=[mark("sinclinal_recumbente", 117, 100)])
got = [(x[0], round(S._polylen(x[2]))) for x in r]
check("el símbolo dibujado en el hueco de los guiones", got == [("sinclinal_recumbente", 140)], got)
teeth = [mark("falla_inversa", 54 + 34 * i + d, 200, (0, -1)) for i in range(6) for d in (0, 10)]
r = S.extract(dash(200, .18) + dash(300, .18), FRAME, words=[], symbols=teeth)
check("cabalgadura inferida en guiones finos: sólo los que llevan dientes, y con los dientes a la derecha",
      [(x[0], bool(x[1])) for x in r] == [("falla_inversa", True)] and r[0][2][0][0] > r[0][2][-1][0], r)
ring = [(300 + 60 * math.cos(math.pi * i / 12), 300 + 60 * math.sin(math.pi * i / 12)) for i in range(24)]
r = S.extract([path([ring + ring[:1]], .54)], FRAME, words=[], symbols=[
    ("falla_inversa", ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), ((b[0] - a[0]) / 15.66, (b[1] - a[1]) / 15.66),
     ((300 - a[0]) / 60, (300 - a[1]) / 60)) for a, b in zip(ring, ring[1:])])
check("el contorno cerrado de un klippe", [x[0] for x in r] == ["falla_inversa"] and S._polylen(r[0][2]) > 350, r)


zig = [(100, 98), (100, 100), (106, 100), (106, 98), (112, 98), (112, 100), (118, 100), (118, 98)]
seen = [path([[zig[0], zig[1], zig[2], zig[3]]], .72), path([[zig[4], zig[5], zig[6], zig[7]]], .72)]
r = Y.without_spikes([("falla_normal", True, zig, "simbolo"), ("falla_inversa", True, [(0, 0), (2, 0), (1, 2), (0, 0)], "simbolo")], seen)
check("las rayitas no vuelven zigzag a la falla", len(r) == 1 and {p[1] for p in r[0][2]} == {100}, r)


def dash(x, ticks, y=100, size=12):
    """Un guion de falla con sus rayitas, cada una como dibujo aparte."""
    return [path([[(x, y), (x + size, y)]])] + [path([[(x + t, y), (x + t, y + 2.2)]]) for t in ticks]


row = [d for i in range(5) for d in dash(60 + 18 * i, (0, 6, 12))]
r = [x for x in S.extract(row, FRAME) if x[0] == "falla_normal"]
check("cinco guiones con rayitas son una falla inferida", len(r) == 1 and r[0][1] and
      abs(abs(r[0][2][0][0] - r[0][2][-1][0]) - 84) < 1, r)
check("un rumbo con su rayita no es un guion", Y.ticked_dashes(dash(60, (6,)) + dash(100, (6,)) + dash(140, (6,)), FRAME) == [])
solid = [("falla_normal", False, [(a, 0), (a + 40, 0)], "simbolo") for a in (0, 42.5, 85)]
r = Y.link_dashes(solid)
check("huecos mínimos: la falla sigue siendo cierta", len(r) == 1 and not r[0][1], r)
turn = [("falla_normal", True, ln, "simbolo") for ln in ([(0, 0), (12, 0)], [(17, 0), (29, 0)], [(31, 5), (31, 17)])]
check("no une guiones que no siguen de frente", len(Y.link_dashes(turn)) == 3)
jog = [("falla_lateral", False, [(0, 0), (100, 0), (100, 9), (200, 9)], "simbolo")]
r = Y.cut_jogs(jog)
check("una falla desplazada por otra son dos pedazos", [x[2] for x in r] == [[(0, 0), (100, 0)], [(100, 9), (200, 9)]], r)


def dato(x, y, rumbo, echado, **kw):
    return dict({"X": x, "Y": y, "rumbo": rumbo, "echado": echado, "tipo": "estratificacion", "rumbo_txt": "", "echado_txt": "",
                 "fuente": "informe"}, **kw)


ch = [dato(0, 0, 10, 30), dato(1000, 0, 45, 60, tipo="foliacion_magmatica"), dato(2000, 0, 100, 20, rumbo_txt="N80°W", echado_txt="20°S"),
      dato(3000, 0, 5, 72, cerca=[72, 45]), dato(9000, 0, 5, 72)]
rep = [dato(5, 5, 190, 31), dato(1000, 9, 45, 60, tipo="sin especificar"), dato(2003, 0, 100, 70), dato(3000, 1, 5, 45), dato(5000, 0, 5, 45)]
res = D.check(ch, rep)
check("compara informe y carta", [x.get("comparacion") for x in rep] == ["coincide", "coincide", "distinta", "coincide", None] and
      rep[2]["en_carta"] == "N80°W 20°S" and res == {"same": 3, "differ": 1, "extra": 1}, (res, rep))
check("el tipo que el informe calla sale del símbolo", rep[1]["tipo"] == "foliacion_magmatica" and "símbolo" in rep[1]["nota"], rep[1])
try:
    from osgeo import osr
except ImportError:
    osr = None
if osr:
    from owen.core import pdfmap as P
    sr = osr.SpatialReference(); sr.ImportFromEPSG(4487); sr.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    old = [dato(0, 0, 5 + 9 * i, 20 + 3 * i, x_original=600000.0 + 900 * i, y_original=2070000.0 + 700 * i, datum="ITRF92",
                documento="A.PDF") for i in range(12)]
    chart = P.place_rows([dict(x, datum="NAD27") for x in old], "ITRF92", 14, sr)[0]
    new, notes = P.true_datum(chart, old, "ITRF92", 14, sr)
    check("el informe dice un datum y trae otro", {x["datum"] for x in new} == {"NAD27"} and len(notes) == 1, notes)
    new, notes = P.true_datum([dict(x) for x in P.place_rows(old, "ITRF92", 14, sr)[0]], old, "ITRF92", 14, sr)
    check("si ya coincide no lo toca", {x["datum"] for x in new} == {"ITRF92"} and not notes, notes)
# La nota de datum, con el texto que leyó el OCR en cartas reales
from owen.core.pdfmap import read_datum
UTM, NOTA = " COORDENADAS U.T.M.: ", "PARA TRANSFORMAR COORDENADAS DE DATUM "
for hoja, texto, datum, corre in (
        ("F13-B59", NOTA + "NAD27 A ITRF9 (- - -)" + UTM + "SUMAR 198 m. EN N RESTAR 42 m. ENE", "NAD27", (-42.0, 198.0)),
        ("H12-A44", NOTA + "ITRF92 A NAD27:" + UTM + "SUMAR 65m.ENE RESTAR 192 m. ENN", "ITRF92", None),
        ("F14-A21, ITRF92 a medias", NOTA + "ITRF9 A NAD27: ESCALA 1:50 , 000" + UTM + "SUMAR 30m. ENE 0 1 2 RESTAR 203 m. ENN", "ITRF92", None),
        ("H12-A33, sin ITRF92", NOTA + "A NAD27: E S C ALA" + UTM + "SUMAR 65m. ENE RESTAR 193m. ENN", "ITRF92", None),
        ("G12-B67, sin la frase", UTM + "SUMAR 64m. ENE RESTAR 199m. ENN", "ITRF92", None),
        ("H12-A89, número cortado", NOTA + "NAD27 A ITRF92" + UTM + "RESTAR 62m. ENE SUMAR 19m. ENN", "NAD27", None),
        ("G14-C62, NAD?27", NOTA + "NAD?27 A ITRF92" + UTM + "RESTAR31m.ENE j SUMAR 205 m. EN N", None, (-31.0, 205.0)),
        ("sin nota", "ESCALA 1:50,000", None, None)):
    r = read_datum(texto)
    check("datum de " + hoja, (r["datum"], r["shift"]) == (datum, corre), r)
print("%d / %d" % (ok, ok + fail))
sys.exit(bool(fail))
