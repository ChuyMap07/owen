"""Datos estructurales (rumbos y echados) de los informes que acompañan a las cartas del SGM.

La página de cada carta liga su ficha bibliográfica («Informe_b.jsp?clav=…»), con la cita y los PDF del informe:
el texto (T…PDF) y los anexos (A…PDF). Este módulo encuentra la ficha, baja esos PDF y lee las tablas que traen
coordenadas con rumbo y echado: casi siempre la «Tabla de datos estructurales» y la de yacimientos, en los anexos.
Cada medición conserva lo que dice el informe, su página y su bibliografía.

Sin QGIS: la lectura de tablas trabaja con palabras y posiciones, y sólo `read_pdf` necesita PyMuPDF. Las páginas
escaneadas (informes de los 90) se leen con el OCR de `pdfmap` y quedan marcadas para revisar.
"""

import html
import io
import json
import os
import re
import shutil
import time

from . import sgm

REPORT_URL = sgm.SITE + "/publicaciones_sgm/Informe_b.jsp?clav=%s&wparam=2"
FOLDER = "informes"
BIBLIO = "BIBLIOGRAFIA_Owen.txt"


# ------------------------------------------------------------------------------------ ficha y PDF
def _text(data):
    return data.decode("utf-8", "replace") if isinstance(data, bytes) else data


def report_ids(page_html):
    out = []
    for c in re.findall(r"Informe_b\.jsp\?clav=(\w+)", _text(page_html)):
        if c not in out:
            out.append(c)
    return out


def parse_report(clav, page_html):
    """Ficha bibliográfica -> {clav, cita, url, docs: [(nombre, url)]}."""
    raw = _text(page_html)
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    docs = []
    for url in re.findall(r"href\s*=\s*[\"']?(https://[\w-]+\.sgm\.gob\.mx/[^\"'>\s]+\.pdf)", raw, re.I):
        if url not in [u for _n, u in docs]:
            docs.append((url.rsplit("/", 1)[-1], url))
    flat = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()
    m = re.search(re.escape(clav) + r"\s*-?\s*(.+?)\s*Documentos Asociados", flat)
    cite = re.sub(r"\s+([,.:;])", r"\1", m.group(1)).strip(" -") if m else ""
    return {"clav": clav, "cita": cite, "url": REPORT_URL % clav, "docs": docs}


def reports(row, opener=None, cancelled=None):
    """Informes propios de la carta (la página a veces mezcla los de otra hoja o los estatales)."""
    out = []
    for clav in report_ids(sgm.fetch(sgm.page_url(row), opener=opener, tries=2, cancelled=cancelled)):
        rep = parse_report(clav, sgm.fetch(REPORT_URL % clav, opener=opener, tries=2, cancelled=cancelled))
        codes = sgm.codes_in(rep["cita"])
        if codes and row["clave"] not in codes:
            continue
        out.append(rep)
    return out


def _own_copy(name, places):
    """El mismo PDF bajado a mano con el navegador (también «T05…_01 (1).pdf»)."""
    stem = os.path.splitext(name)[0].lower()
    for place in places:
        try:
            files = sorted(os.listdir(place))
        except OSError:
            continue
        for f in files:
            base, ext = os.path.splitext(f.lower())
            if ext == ".pdf" and re.sub(r"\s*\(\d+\)$", "", base) == stem:
                return os.path.join(place, f)
    return None


def report_folder(row, root):
    return os.path.join(sgm.chart_folder(root, row["clave"]), FOLDER)


def download_reports(row, root, reps, opener=None, progress=None, cancelled=None, places=None):
    """Baja los PDF a «SGM_Cartas/<CLAVE>/informes»; si ya los bajaste tú (carpeta de descargas de Owen o del equipo)
    usa esos. -> ([(informe, ruta)], [errores])"""
    folder = report_folder(row, root)
    if places is None:
        home = os.path.expanduser("~")
        places = [root, os.path.join(root, sgm.FOLDER), sgm.chart_folder(root, row["clave"]),
                  os.path.join(home, "Downloads"), os.path.join(home, "Descargas")]
    os.makedirs(folder, exist_ok=True)
    out, errors = [], []
    for rep in reps:
        for name, url in rep["docs"]:
            path = os.path.join(folder, re.sub(r"[^\w.\-]", "_", name))
            if not (os.path.isfile(path) and os.path.getsize(path) > 1000):
                try:
                    mine = _own_copy(os.path.basename(path), [folder] + list(places))
                    if mine:
                        shutil.copyfile(mine, path)
                        out.append((rep, path))
                        continue
                    data = sgm.fetch(url, opener=opener, progress=progress, cancelled=cancelled,
                                     tries=1 if errors else 3)       # ya falló uno: no esperar por cada PDF
                    if not data[:1024].lstrip().startswith(b"%PDF"):
                        raise sgm.SgmError("el SGM no devolvió un PDF")
                    with open(path + ".part", "wb") as fh:
                        fh.write(data)
                    os.replace(path + ".part", path)
                except (sgm.SgmError, OSError) as exc:
                    errors.append("%s: %s" % (name, exc))
                    continue
            out.append((rep, path))
    taken = {os.path.basename(p).lower() for _r, p in out}
    for f in sorted(os.listdir(folder)):         # otros PDF que la persona haya puesto en la carpeta
        if f.lower().endswith(".pdf") and f.lower() not in taken and not (
                taken & {re.sub(r"\s*\(\d+\)(?=\.pdf$)", "", f.lower())}):
            clav = re.sub(r"^[TA]|_\d+.*$", "", f.upper())
            rep = next((r for r in reps if r["clav"] == clav), None)
            out.append((rep or {"clav": f, "cita": "PDF de la carpeta «informes»: %s" % f, "url": "", "docs": []},
                        os.path.join(folder, f)))
    return out, errors


# --------------------------------------------------------------------------- rumbos y echados
_QUAD = {"N": 0, "NNE": 22.5, "NE": 45, "ENE": 67.5, "E": 90, "ESE": 112.5, "SE": 135, "SSE": 157.5, "S": 180,
         "SSW": 202.5, "SW": 225, "WSW": 247.5, "W": 270, "WNW": 292.5, "NW": 315, "NNW": 337.5}


def _dirs(text):
    """Mayúsculas, sin acentos; «O»/«SO»/«NO» (oeste) → W; grados y separadores fuera."""
    t = sgm.plain(re.sub("[º˚∘ᵒ`]", "°", text)).upper()       # antes de plain, que vuelve «º» una letra o
    t = re.sub(r"(?<![A-Z])([NS]?)O(?![A-Z])", r"\1W", t)
    return re.sub(r"\s+", " ", re.sub(r"[°*'´’‘\"]", " ", t)).strip()


def strike(text):
    """Azimut del rumbo en grados. «N45°W», «NW45SE» y «45°NW» → 315; «N 30 E» → 30; «E-W» → 90; «225» → 225."""
    t = _dirs(text)
    m = re.match(r"^([NS]) ?(\d{1,2}(?:\.\d+)?) ?([EW])\b", t)
    if m:
        ns, a, ew = m.group(1), float(m.group(2)), m.group(3)
    else:
        m = re.match(r"^([NS])([EW]) ?(\d{1,2}(?:\.\d+)?)(?: ?[NS][EW])?\b", t)
        if m:
            ns, ew, a = m.group(1), m.group(2), float(m.group(3))
        else:
            if re.match(r"^N ?[-/]? ?S\b", t) or t == "N":
                return 0.0
            if re.match(r"^E ?[-/]? ?W\b", t) or t in ("E", "W"):
                return 90.0
            m = re.match(r"^(\d{1,2}(?:\.\d+)?) ?([NS])([EW])$", t)
            if not m:
                m = re.match(r"^(\d{1,3}(?:\.\d+)?)$", t)
                return float(m.group(1)) % 360 if m and float(m.group(1)) <= 360 else None
            a, ns, ew = float(m.group(1)), m.group(2), m.group(3)
    if a > 90:
        return None
    return {("N", "E"): a, ("N", "W"): 360 - a, ("S", "E"): 180 - a, ("S", "W"): 180 + a}[(ns, ew)] % 360


def dip(text):
    """«30°SW» / «SW 30» / «30» → (30.0, 'SW' o None); «vertical» → (90, None); «horizontal» → (0, None)."""
    t = _dirs(text)
    if t.startswith("VERT"):
        return 90.0, None
    if t.startswith(("HORIZ", "SUBHORIZ")):
        return 0.0, None
    m = re.match(r"^(\d{1,2}) ?(?:-|A) ?(\d{1,2}) ?(?:AL )?([NSEW]{1,3})?$", t)       # «80-85 NE»: el promedio
    if m and int(m.group(1)) <= int(m.group(2)) <= 90 and (m.group(3) or "N") in _QUAD:
        return (int(m.group(1)) + int(m.group(2))) / 2.0, m.group(3)
    m = re.match(r"^(\d{1,2}(?:\.\d+)?) ?(?:AL |HACIA (?:EL )?|-|/)? ?([NSEW]{1,3})?$", t)
    if not m:
        m2 = re.match(r"^([NSEW]{1,3}) ?(\d{1,2}(?:\.\d+)?)$", t)
        if not m2:
            return None, None
        val, q = float(m2.group(2)), m2.group(1)
    else:
        val, q = float(m.group(1)), m.group(2)
    if val > 90 or (q and q not in _QUAD):
        return None, None
    return val, q


def orient(strike_txt, dip_txt, dip_azimuth=None):
    """-> dict(rumbo, echado, dir_echado, nota) o None. El rumbo sale con la regla de la mano derecha cuando se
    conoce hacia dónde inclina; si el informe no lo dice, dir_echado queda vacío (no se inventa)."""
    d, q = dip(dip_txt)
    if d is None:
        return None
    if dip_azimuth is not None:
        return {"rumbo": (dip_azimuth - 90) % 360, "echado": d, "dir_echado": dip_azimuth % 360, "nota": ""}
    s = strike(strike_txt)
    if s is None:
        return None
    if q:
        want = _QUAD[q]
        side = min(((s + 90) % 360, (s - 90) % 360), key=lambda a: abs((a - want + 180) % 360 - 180))
        off = abs((side - want + 180) % 360 - 180)
        if off > 80:            # «N45W, 30 NW»: el echado no puede ir a lo largo del rumbo
            return {"rumbo": s, "echado": d, "dir_echado": None,
                    "nota": "la dirección del echado no es compatible con el rumbo"}
        return {"rumbo": (side - 90) % 360, "echado": d, "dir_echado": side, "nota": ""}
    return {"rumbo": s, "echado": d, "dir_echado": None,
            "nota": "" if d in (0.0, 90.0) else "el informe no dice hacia dónde inclina"}


# --------------------------------------------------------------------------------- lectura de tablas
_HEAD = (("strike_q", r"RUMBO ?DIR\S*(?: \w+)?"), ("dip_q", r"ECHADO ?DIR\S*(?: \w+)?"),
         ("dip_az", r"(?:AZIMUT|DIRECCION|DIR\.?|RUMBO) (?:DE |DEL )?(?:ECHADO|BUZAMIENTO|INCLINACION)"),
         ("dip", r"ECHADOS?|BUZAMIENTOS?|INCLINACION|CLAVADO"),
         ("strike", r"RUMBOS?|AZIMUT(?:H|ES)?|DIRECCION"),
         ("zone", r"ZONA"),
         ("x", r"X|ESTE|COORD\S* X|LONGITUD|UTM ?E|UTM X"),
         ("y", r"Y|NORTE|COORD\S* Y|LATITUD|UTM ?N|UTM Y"),
         ("unit", r"UNIDAD(?: \w+)?|FORMACION"),
         ("rock", r"ROCA(?: ?ENCAJ\S*)?|LITOLOGIA|GEOLOGIA(?: PUNTUAL)?|PUNTUAL"),
         ("ore", r"SUB?STANCIAS?|MENA|MINERALOGIA|GANGA"),
         ("key", r"CLAVE"),
         ("kind", r"ESTRUC(?:TURAS?)?\.?|TIPO|DATO|RASGO|ELEMENTO"),
         ("obs", r"DESCRIPCION|OBSERVACION(?:ES)?|COMENTARIOS.*"),
         ("id", r"ESTACION|PUNTO|MUESTRA|NOMBRE|NO\.?(?: ?MUESTRA)?|NUM\S*|ID|LOCALIDAD|AFLORAMIENTO"))

_KINDS = (("pseudoestratificacion", r"PSEUDO|SEUDO"), ("estratificacion", r"ESTRATIF|CAPA|SO\b|S0\b"),
          ("foliacion", r"FOLIA|ESQUISTOS|S1\b|S2\b"),
          ("falla", r"FALLA|CABALGA"), ("fractura", r"FRACT|DIACLASA|JUNTA"), ("veta", r"VETA|VETILLA|DIQUE"),
          ("pliegue", r"PLIEGUE|ANTICLINAL|SINCLINAL|EJE"), ("lineacion", r"LINEACION|ESTRIA"),
          ("flujo", r"FLUJO|FLUIDAL|DERRAME"), ("contacto", r"CONTACTO"))


def kind_of(text):
    t = _dirs(text)
    return next((k for k, rx in _KINDS if re.search(rx, t)), "")


def _lines(words, tol=3.0):
    """[(x0, y0, x1, y1, texto)] -> renglones ordenados."""
    rows = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        yc = (w[1] + w[3]) / 2
        if rows and abs(rows[-1][0] - yc) <= tol:
            rows[-1][1].append(w)
        else:
            rows.append([yc, [w]])
    return [sorted(r[1], key=lambda w: w[0]) for r in rows]


def _cells(row, gap=None):
    """Une palabras vecinas del mismo renglón en celdas."""
    out = []
    for w in row:
        h = max(4.0, w[3] - w[1])
        if out and w[0] - out[-1][2] < (gap or 0.45 * h):
            o = out[-1]
            out[-1] = (o[0], min(o[1], w[1]), w[2], max(o[3], w[3]), o[4] + " " + w[4])
        else:
            out.append(tuple(w[:5]))
    return out


def _columns(cells):
    """[(campo o "", x0, x1)] de un renglón de encabezado; "" es una columna que no nos interesa."""
    out = []
    for c in cells:
        t = _dirs(c[4]).strip(" .:")
        name = next((n for n, rx in _HEAD if re.fullmatch(rx + r"(?: ?\(.*\))?", t)), "")
        out.append(("" if name in [o[0] for o in out] and name != "id" else name, c[0], c[2]))
    return out


def _is_head(cols):
    names = {c[0] for c in cols}
    return "dip" in names and bool(names & {"strike", "dip_az"})


def _header(row):
    """{campo: (x0, x1)} de las columnas conocidas del renglón."""
    out = {}
    for name, a, b in _columns(_cells(row)):
        if name:
            out.setdefault(name, (a, b))
    return out


def _number(text):
    t = re.sub(r"\s*(?:m\.?|mE|mN|E|N)$", "", text.strip())
    t = re.sub(r"(?<=\d)[ ,](?=\d{3}(?:\D|$))", "", t)
    return float(t) if re.fullmatch(r"\d+(?:\.\d+)?", t) else None


def _off(c, a, b):
    """Qué tan lejos está una celda de una columna: 0 si se enciman, y un poco por el centro para desempatar."""
    return max(a - c[2], c[0] - b, 0) + 0.01 * abs((c[0] + c[2]) / 2 - (a + b) / 2)


def _coords(cells, cols=()):
    """(i, j, E, N): las celdas con coordenadas UTM de México, en cualquier orden. Si hay más números de ese tamaño
    (reservas de una mina), manda el que está bajo su columna."""
    es, ns = [], []
    for i, c in enumerate(cells):
        v = _number(c[4])
        if v is None:
            continue
        if 160000 <= v <= 840000:
            es.append((i, v))
        elif 1500000 <= v <= 3700000:
            ns.append((i, v))
    for found, name in ((es, "x"), (ns, "y")):
        col = next((c for c in cols if c[0] == name), None)
        if len(found) > 1 and col:
            found[:] = [min(found, key=lambda f: _off(cells[f[0]], col[1], col[2]))]
    if len(es) == 1 and len(ns) == 1:
        return es[0][0], ns[0][0], es[0][1], ns[0][1]
    return None


_Q2 = r"(?:NNE|ENE|ESE|SSE|SSW|WSW|WNW|NNW|NE|SE|SW|NW|SO|NO|N|S|E|W|O)"
_PAIR = re.compile(r"^(.*?[NSEWO])\s*[-,;/ ]\s*(\d{1,2}\s*°?\s*(?:al\s+)?" + _Q2 + r"|" + _Q2 + r"\s*\d{1,2}\s*°?|"
                   r"vertical|90\s*°?)$", re.I)
_ZONE = re.compile(r"^(1[1-6]) ?[Q-S]?$")


_OTHER_TABLE = re.compile(r"\b(?:PPM|PPB|GEOQUIMIC|ANALISIS QUIMIC|ESQUIRLAS|SEDIMENTOS|PETROGRAFI|MINERAGRAFI)")


def read_table(pages, ocr=False):
    """pages: [(número de página, [(x0, y0, x1, y1, texto)])] -> mediciones (dict). Sólo renglones con coordenadas
    UTM y un rumbo y echado legibles; con encabezado, cada celda va a su columna. ``ocr``: cada palabra
    ya es una celda de una página escaneada (`scan_table.words`)."""
    out, cols, head_page = [], [], None
    for num, words in pages:
        rows, prev, found, notes = _lines(words), [], [], []
        for k, row in enumerate(rows):
            cells = _cells(row) if not ocr else [tuple(c[:5]) for c in row]
            here = _columns(cells)
            joined = here + [p for p in prev if p[0] not in [h[0] for h in here if h[0]]]    # en dos renglones
            if {h[0] for h in here} & {"strike", "dip", "dip_az"} and _is_head(joined) and not _coords(cells):
                cols, head_page, notes = joined, num, []
            elif cols and not _coords(cells) and ({"x", "y"} <= {h[0] for h in here} or _OTHER_TABLE.search(
                    sgm.plain(" ".join(c[4] for c in cells)).upper())):
                cols = []                                # empieza otra tabla: análisis químicos, muestras…
            prev = here
            if head_page is not None and num - head_page > 40:
                cols = []
            xy = _coords(cells, cols)
            obs = next((c for c in cols if c[0] == "obs"), None)
            if obs:
                notes += [c for c in cells if _column(c, cols) is obs and not _is_head(here)]
            if not xy:
                continue
            left = min(cells[xy[0]][0], cells[xy[1]][0])
            rest = [c for j, c in enumerate(cells) if j not in xy[:2]]
            here = head_page == num
            rec = _measure(rest, cols, left, not ocr, here)
            if rec is None and not ocr:
                rec = _measure(rest + _beside(rows, k), cols, left, True, here)
            mid = sum((c[1] + c[3]) / 2 for c in (cells[xy[0]], cells[xy[1]])) / 2
            found.append((mid, rec))
            if rec:
                rec.update(x=xy[2], y=xy[3], page=num)
                out.append(rec)
        _share_notes(found, notes)
    return out


def _beside(rows, k, reach=7.0):
    """Celdas de los renglones pegados al k que no traen coordenadas: la misma fila de la tabla, un poco desalineada."""
    y, out = (rows[k][0][1] + rows[k][0][3]) / 2, []
    for row in rows[max(0, k - 2):k] + rows[k + 1:k + 3]:
        cells = _cells(row)
        if abs((row[0][1] + row[0][3]) / 2 - y) <= reach and not _coords(cells):
            out += cells
    return sorted(out, key=lambda c: c[0])


def _share_notes(found, notes):
    """La observación ocupa varios renglones alrededor de su medición: se agrupa por los huecos entre párrafos y cada
    grupo va a la medición que abarca (o a la más cercana)."""
    if not found:
        return
    groups = []
    for c in sorted(notes, key=lambda c: (round(c[1]), c[0])):
        if groups and c[1] - groups[-1][-1][3] < 0.45 * (c[3] - c[1]):
            groups[-1].append(c)
        else:
            groups.append([c])
    texts = {}
    for g in groups:
        inside = [m for m, _r in found if g[0][1] - 2 <= m <= g[-1][3] + 2]
        for c in g:
            mid = (c[1] + c[3]) / 2
            texts.setdefault(min(inside or [m for m, _r in found], key=lambda m: abs(m - mid)), []).append(c[4])
    for m, rec in found:
        if rec and texts.get(m):
            rec["obs"] = re.sub(r"(?<=[a-záéíóúñ])- (?=[a-záéíóúñ])", "", " ".join(texts[m]))[:600]


def _column(cell, cols):
    best = min(cols, key=lambda c: _off(cell, c[1], c[2]), default=None)
    return best if best and _off(cell, best[1], best[2]) < 25 else None


def _measure(cells, cols, left, loosely=True, own_head=True):
    """Un renglón -> medición. ``left``: x de las coordenadas; lo que está antes identifica al punto.
    ``own_head``: el encabezado está en esta página. Sin él, dos números sin letras (124 y 33) no bastan: pueden ser
    leyes de una tabla de análisis."""
    by, loose, who, spare, zone = {}, [], [], [], None
    for k in range(len(cells) - 2):                      # «N   10° W | 15° NE»: la N quedó en su propia celda
        a, b, c = cells[k:k + 3]
        if (re.fullmatch(r"\W*[NS]\W*", _dirs(a[4])) and re.fullmatch(r"\W*\d{1,2}\W*[EW]\W*", _dirs(b[4])) and
                re.fullmatch(r"\W*\d{1,2}\W*[NS]?[EW]\W*|\W*[NS]?[EW]\W*\d{1,2}\W*", _dirs(c[4]))):
            cells = cells[:k] + [(a[0], b[1], b[2], b[3], a[4] + " " + b[4])] + cells[k + 2:]
            break
    for c in cells:
        z = _ZONE.match(c[4].strip().upper())
        col = _column(c, cols)
        if z and (col[0] == "zone" if col else c[2] < left + 200):
            zone = int(z.group(1))
        elif c[2] <= left:
            who.append(c[4])
        elif col and col[0]:
            by[col[0]] = (by[col[0]] + " " + c[4]) if col[0] in by else c[4]
        else:
            (spare if col else loose).append(c[4])
    res, s_txt, d_txt = None, by.get("strike", ""), by.get("dip", "")
    if by.get("strike_q"):                               # «RUMBO | DIR | ECHADO | DIR»: 30, NW, 32, SW
        s_txt = "%s %s" % (s_txt, by["strike_q"])
    if by.get("dip_q"):
        d_txt = "%s %s" % (d_txt, by["dip_q"])
    if s_txt and not re.search(r"[NSEW]", _dirs(s_txt)) and (
            "." in s_txt + d_txt or not (own_head or re.search(r"[NSEW]", _dirs(d_txt)))):
        s_txt = d_txt = ""
    if d_txt and by.get("dip_az"):
        az = strike(by["dip_az"])
        s_txt = s_txt or by["dip_az"]
        if az is None and _dirs(by["dip_az"]) in _QUAD and by.get("strike"):
            d_txt = "%s %s" % (d_txt, by["dip_az"])
            res = orient(by["strike"], d_txt)
        elif az is not None and re.fullmatch(r"\d{1,3}(?:\.\d+)?", _dirs(by["dip_az"])):
            res = orient("", d_txt, az)
    elif s_txt and d_txt:
        res = orient(s_txt, d_txt)
    if res is None and loosely:
        # Sin columnas claras: «N45°W/30°SW» en una celda o en dos seguidas. Aquí los dos deben llevar letras: un
        # número suelto puede ser un espesor o una ley.
        texts = [s_txt] * bool(s_txt) + [c[4] for c in cells]
        tries = [(m.group(1), m.group(2)) for t in texts if strike(t.strip()) is None      # «N 40° E» es un rumbo,
                 for m in (_PAIR.match(t.strip()),) if m]                                  # no «N» con 40° al E
        tries += [(a, b) for a, b in zip(texts, texts[1:]) if re.search(r"[NSEW]", _dirs(b)) or dip(b)[0] == 90]
        for a, b in tries:
            if re.search(r"[NSEW]", _dirs(a)) and strike(a) is not None:
                res = orient(a, b)
                if res:
                    s_txt, d_txt = a, b
                    loose = [t for t in loose if t not in (a, b)]
                    break
    ore = any(c[0] == "ore" for c in cols)                # tabla de yacimientos: la estructura es la del mineral
    if res is None or (ore and not res["echado"]):       # ahí «0° / 0°» es un cuerpo irregular, sin orientación
        return None
    if not cols and len(who) > 2:                        # renglón de un párrafo: lo de la izquierda no es un nombre
        who = []
    if re.search(r"\d ?- ?\d", _dirs(d_txt)) and not res["nota"]:
        res["nota"] = "el informe da un intervalo de echado; se usó el promedio"
    data = by.get("kind", "")
    if ore:
        kind = "veta" if kind_of(data) == "veta" or re.match(r"\W*VT", by.get("key", "").upper()) else "mineral"
    else:
        kind = kind_of(data) or kind_of(" ".join(loose + spare))
        if not kind and len(by.get("obs", "").split()) <= 2:       # «Falla»; una frase larga habla de otras cosas
            kind = kind_of(by.get("obs", ""))
    return dict(res, id=" / ".join(who) or by.get("id", "") or (loose[0] if loose else ""), unit=by.get("unit", ""),
                rock=by.get("rock", ""), obs="", data=data, zone=zone, kind=kind, strike_txt=s_txt.strip(" /-,"),
                dip_txt=d_txt.strip())


# --------------------------------------------------------------------------------- PDF y páginas escaneadas
OCR_NOTE = "página escaneada, leída con OCR: revisar"
OCR_VERSION = 1                               # subirlo si cambia scan_table: lo guardado se vuelve a leer
OCR_SECONDS = 420                             # tope por carta: las páginas que falten se avisan
ENOUGH = 20                                   # con estas mediciones en texto ya no se leen las páginas escaneadas


def read_pdf(path, cancelled=None):
    """Tablas con texto. -> (mediciones, info). info = {pages, scanned: [páginas sin texto], datum (o None)}"""
    import pymupdf as fitz
    doc = fitz.open(path)
    pages, scanned, datums = [], [], {}
    for k in range(len(doc)):
        if cancelled and cancelled():
            raise sgm.Cancelled()
        page = doc[k]
        rot = page.rotation_matrix
        words = []
        for w in page.get_text("words"):
            r = fitz.Rect(w[:4]) * rot
            words.append((r.x0, r.y0, r.x1, r.y1, w[4]))
        if len(words) < 5:
            scanned.append(k)
        else:
            pages.append((k + 1, words))
    out = read_table(pages)
    used = {r["page"] for r in out}
    for num, words in pages:                             # el datum de la tabla pesa más que uno citado de paso
        for _rx, key in datum_mentions(" ".join(w[4] for w in words)):
            datums[key] = datums.get(key, 0) + (1000 if num in used else 1)
    return out, {"pages": len(doc), "scanned": scanned, "datum": max(datums, key=datums.get) if datums else None}


def read_scans(path, numbers, until, cancelled=None, notify=None):
    """Páginas escaneadas que tienen una tabla con líneas. -> (mediciones, páginas que faltaron al llegar a la hora
    ``until``)"""
    import pymupdf as fitz
    from . import scan_table
    kept, known = path + ".ocr.json", {}             # lo ya leído: si faltaron páginas, la próxima vez sigue ahí
    try:
        with open(kept, encoding="utf-8") as fh:
            data = json.load(fh)
        if data.get("version") == OCR_VERSION and data.get("size") == os.path.getsize(path):
            known = {int(k): [tuple(w) for w in ws] for k, ws in data["pages"].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    before, doc = len(known), fitz.open(path)
    try:
        for n, k in enumerate(numbers):
            if cancelled and cancelled():
                raise sgm.Cancelled()
            if time.time() > until:
                break
            if k not in known:
                if notify:
                    notify(n + 1, len(numbers))
                known[k] = scan_table.words(doc[k])
    finally:
        doc.close()
        if len(known) > before:
            try:
                with open(kept, "w", encoding="utf-8") as fh:
                    json.dump({"version": OCR_VERSION, "size": os.path.getsize(path), "pages": known}, fh)
            except OSError:
                pass
    pages = [(k + 1, known[k]) for k in numbers if known.get(k)]
    left = sum(k not in known for k in numbers)
    out = read_table(pages, ocr=True)
    for r in out:
        r["nota"] = "; ".join(t for t in (r["nota"], OCR_NOTE) if t)
    return out, left


def datum_mentions(text):
    t = re.sub(r"[\s\-_]", "", sgm.plain(text).upper())
    for rx, key in ((r"NAD(?:19)?27|CLARKE1866", "NAD27"), (r"ITRF(?:19)?92", "ITRF92"), (r"ITRF2008", "ITRF2008"),
                    (r"WGS(?:19)?84", "WGS84")):
        if re.search(rx, t):
            yield rx, key


def _place(r):
    return round(r["x_original"]), round(r["y_original"]), round(r["rumbo"]), round(r["echado"])


def dedupe(rows):
    seen, out = set(), []
    for r in rows:
        key = (round(r["x"]), round(r["y"]), round(r["rumbo"]), round(r["echado"]), r["dir_echado"], r["kind"])
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


# ------------------------------------------------------------------------------------- bibliografía
def chart_cite(row):
    return "Servicio Geológico Mexicano. Carta geológico-minera %s %s, escala %s. %s" % (
        row["clave"], row["nombre"], sgm.scale_label(row), sgm.pdf_url(row))


def biblio_text(row, reps, counts=None, when=None, chart=True):
    lines = ["Bibliografía de los datos estructurales — carta %s, %s" % (row["clave"], row["nombre"]), "",
             "Carta%s:" % (" (mediciones con fuente «carta», leídas de los símbolos dibujados)" if chart else ""),
             "  " + chart_cite(row), "",
             "Mediciones con fuente «informe»:" if reps else "El SGM no liga informes a esta carta.", ""]
    for rep in reps:
        lines += [rep["cita"] or rep["clav"], "  Clave del informe en el SGM: %s" % rep["clav"],
                  "  Ficha: %s" % rep["url"]]
        for name, url in rep["docs"]:
            n = (counts or {}).get(name)
            lines.append("  - %s%s: %s" % (name, " (%d mediciones)" % n if n else "", url))
        lines.append("")
    lines.append("Consultado con Owen (QGIS): %s" % (when or time.strftime("%Y-%m-%d")))
    return "\n".join(lines) + "\n"


def write_biblio(folder, row, reps, counts=None, chart=True):
    path = os.path.join(folder, BIBLIO)
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write(biblio_text(row, reps, counts, chart=chart))
    return path


def rows_for_layer(rows, rep, doc_name, url, datum=None):
    """Renglones de read_table/read_pdf con los campos de la capa (ver datos_estructurales.FIELDS)."""
    return [{"fuente": "informe", "tipo": r["kind"] or "sin especificar", "rumbo": round(r["rumbo"], 1),
             "echado": r["echado"], "dir_echado": None if r["dir_echado"] is None else round(r["dir_echado"], 1),
             "rumbo_txt": r["strike_txt"], "echado_txt": r["dip_txt"], "estacion": r["id"], "unidad": r["unit"],
             "dato": r["data"], "roca": r["rock"], "observacion": r["obs"], "zona": r["zone"],
             "nota": r["nota"], "x_original": r["x"], "y_original": r["y"], "datum": datum, "documento": doc_name,
             "pagina": r["page"], "cita": rep["cita"], "liga": url} for r in dedupe(rows)]


def collect(row, root, opener=None, progress=None, cancelled=None, ocr=False, notify=None):
    """Baja los informes de la carta y lee sus tablas (``ocr``: también las páginas escaneadas, si el texto no trae
    mediciones; ``notify(pdf, página, total)``). -> {rows, reports, counts, errors, ocr: mediciones leídas con OCR,
    scanned: [(PDF, páginas escaneadas sin leer)], missing}. Nunca detiene la carta: si el SGM no responde, lo dice en
    «errors»."""
    out = {"rows": [], "reports": [], "counts": {}, "errors": [], "scanned": [], "missing": [], "ocr": 0}
    try:
        try:
            out["reports"] = reports(row, opener=opener, cancelled=cancelled)
        except sgm.SgmError as exc:              # sin la ficha aún sirven los PDF que ya están en la carpeta
            out["errors"].append(str(exc))
        files, errs = download_reports(row, root, out["reports"], opener=opener, progress=progress,
                                       cancelled=cancelled)
    except (sgm.SgmError, OSError) as exc:
        out["errors"].append(str(exc))
        return out
    out["errors"] += errs
    have = {os.path.basename(p) for _r, p in files}
    out["missing"] = [url for rep in out["reports"] for name, url in rep["docs"]
                      if re.sub(r"[^\w.\-]", "_", name) not in have]
    files.sort(key=lambda f: not os.path.basename(f[1]).upper().startswith("A"))        # las tablas, en los anexos

    def add(found, rep, name, datum):
        url = next((u for n, u in rep["docs"] if re.sub(r"[^\w.\-]", "_", n) == name), rep["url"])
        have = {_place(r) for r in out["rows"]}          # el texto suele repetir las vetas de los anexos
        rows = [r for r in rows_for_layer(found, rep, name, url, datum) if _place(r) not in have]
        out["rows"] += rows
        out["counts"][name] = out["counts"].get(name, 0) + len(rows)
        return len(rows)

    scans = []
    for rep, path in files:
        name = os.path.basename(path)
        try:
            found, info = read_pdf(path, cancelled=cancelled)
        except sgm.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - un PDF dañado no debe detener la carta
            out["errors"].append("%s: %s" % (name, exc))
            continue
        add(found, rep, name, info["datum"])
        if info["scanned"]:
            scans.append((rep, path, name, info))
    if len(out["rows"]) >= ENOUGH:                       # lo escaneado suele ser la copia firmada de la misma tabla
        return out
    until = time.time() + OCR_SECONDS
    for rep, path, name, info in scans:
        left = len(info["scanned"])
        if ocr:
            try:
                found, left = read_scans(path, info["scanned"], until, cancelled, notify and (
                    lambda n, total, name=name: notify(name, n, total)))
                out["ocr"] += add(found, rep, name, info["datum"])
            except sgm.Cancelled:
                raise
            except Exception as exc:  # noqa: BLE001
                out["errors"].append("%s: %s" % (name, exc))
        if left:
            out["scanned"].append((name, left))
    return out
