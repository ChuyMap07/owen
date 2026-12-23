"""Datos estructurales (rumbos y echados) de los informes que acompañan a las cartas del SGM.

La página de cada carta liga su ficha bibliográfica («Informe_b.jsp?clav=…»), con la cita y los PDF del informe:
el texto (T…PDF) y los anexos (A…PDF). Este módulo encuentra la ficha, baja esos PDF y lee las tablas que traen
coordenadas con rumbo y echado. Cada medición conserva lo que dice el informe, su página y su bibliografía.

Sin QGIS: la lectura de tablas trabaja con palabras y posiciones, y sólo `read_pdf` necesita PyMuPDF.
"""

import html
import io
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
    for url in re.findall(r"href\s*=\s*[\"']?(https://mapserver\.sgm\.gob\.mx/[^\"'>\s]+\.pdf)", raw, re.I):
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
    t = sgm.plain(text).upper().replace("º", "°")
    t = re.sub(r"(?<![A-Z])([NS]?)O(?![A-Z])", r"\1W", t)
    return re.sub(r"\s+", " ", re.sub(r"[°*'´’\"]", " ", t)).strip()


def strike(text):
    """Azimut del rumbo en grados. «N45°W» y «NW45SE» → 315; «N 30 E» → 30; «E-W» → 90; «225» → 225."""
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
            m = re.match(r"^(\d{1,3}(?:\.\d+)?)$", t)
            return float(m.group(1)) % 360 if m and float(m.group(1)) <= 360 else None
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
_HEAD = (("dip_az", r"(?:AZIMUT|DIRECCION|DIR\.?|RUMBO) (?:DE |DEL )?(?:ECHADO|BUZAMIENTO|INCLINACION)"),
         ("dip", r"ECHADOS?|BUZAMIENTOS?|INCLINACION|CLAVADO"),
         ("strike", r"RUMBOS?|AZIMUT(?:H|ES)?|DIRECCION"),
         ("x", r"X|ESTE|COORD\S* X|LONGITUD|UTM ?E|UTM X"),
         ("y", r"Y|NORTE|COORD\S* Y|LATITUD|UTM ?N|UTM Y"),
         ("unit", r"UNIDAD|FORMACION|LITOLOGIA|ROCA|CLAVE"),
         ("kind", r"ESTRUCTURAS?|TIPO|DATO|RASGO|ELEMENTO|DESCRIPCION|OBSERVACION(?:ES)?"),
         ("id", r"ESTACION|PUNTO|MUESTRA|NO\.?|NUM\S*|ID|LOCALIDAD|AFLORAMIENTO"))

_KINDS = (("estratificacion", r"ESTRATIF|CAPA|SO\b|S0\b"), ("foliacion", r"FOLIA|ESQUISTOS|S1\b|S2\b"),
          ("falla", r"FALLA|CABALGA"), ("fractura", r"FRACT|DIACLASA|JUNTA"), ("veta", r"VETA|VETILLA|DIQUE"),
          ("pliegue", r"PLIEGUE|ANTICLINAL|SINCLINAL|EJE"), ("lineacion", r"LINEACION|ESTRIA"),
          ("pseudoestratificacion", r"PSEUDO|SEUDO"))


def kind_of(text):
    t = _dirs(text)
    if re.search(r"PSEUDO|SEUDO", t):
        return "pseudoestratificacion"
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


def _header(row):
    """{campo: centro x} si el renglón parece encabezado de una tabla estructural."""
    found = {}
    for c in _cells(row):
        t = _dirs(c[4]).strip(" .:")
        for name, rx in _HEAD:
            if re.fullmatch(rx + r"(?: ?\(.*\))?", t) and name not in found:
                found[name] = (c[0], c[2])
                break
    return found


def _number(text):
    t = re.sub(r"\s*(?:m\.?|mE|mN|E|N)$", "", text.strip())
    t = re.sub(r"(?<=\d)[ ,](?=\d{3}(?:\D|$))", "", t)
    return float(t) if re.fullmatch(r"\d+(?:\.\d+)?", t) else None


def _coords(cells):
    """(i, j, E, N): las celdas con coordenadas UTM de México, en cualquier orden."""
    es, ns = [], []
    for i, c in enumerate(cells):
        v = _number(c[4])
        if v is None:
            continue
        if 160000 <= v <= 840000:
            es.append((i, v))
        elif 1500000 <= v <= 3700000:
            ns.append((i, v))
    if len(es) == 1 and len(ns) == 1:
        return es[0][0], ns[0][0], es[0][1], ns[0][1]
    return None


_PAIR = re.compile(r"^(.*?\S)\s*[,;/ ]\s*((?:\d{1,2}(?:\.\d+)?\s*°?\s*(?:NNE|ENE|ESE|SSE|SSW|WSW|WNW|NNW|NE|SE|SW|NW|"
                   r"SO|NO|N|S|E|W|O)?)|(?:NE|SE|SW|NW|SO|NO)\s*\d{1,2}\s*°?)$", re.I)


def read_table(pages):
    """pages: [(número de página, [(x0, y0, x1, y1, texto)])] -> mediciones (dict). Sólo renglones con coordenadas
    UTM y un rumbo y echado legibles; con encabezado, cada celda va a su columna."""
    out, head, head_page = [], {}, None
    for num, words in pages:
        rows = _lines(words)
        prev = {}
        for row in rows:
            h = _header(row)
            joined = dict(prev, **h)                  # encabezados en dos renglones
            if ("strike" in joined or "dip_az" in joined) and "dip" in joined:
                head, head_page = joined, num
            prev = h
            cells = _cells(row)
            xy = _coords(cells)
            if not xy:
                continue
            if head_page is not None and num - head_page > 40:
                head = {}
            i, j, e, n = xy
            rest = [c for k, c in enumerate(cells) if k not in (i, j)]
            rec = _measure(rest, head)
            if rec:
                rec.update(x=e, y=n, page=num)
                out.append(rec)
    return out


def _measure(cells, head):
    by, loose = {}, []
    for c in cells:
        mid = (c[0] + c[2]) / 2
        best = min(((max(a - c[2], c[0] - b, 0) + 0.01 * abs(mid - (a + b) / 2), f)
                    for f, (a, b) in head.items() if f not in ("x", "y")), default=(1e9, None))
        if best[0] < 25:
            by[best[1]] = (by[best[1]] + " " + c[4]) if best[1] in by else c[4]
        else:
            loose.append(c[4])
    res, s_txt, d_txt = None, by.get("strike", ""), by.get("dip", "")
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
    if res is None:
        # Sin columnas claras: «N45°W/30°SW» en una celda o en dos celdas seguidas. Aquí el rumbo debe llevar letras
        # (un número suelto puede ser cualquier otra cosa).
        texts = [c[4] for c in cells]
        tries = [(m.group(1), m.group(2)) for m in (_PAIR.match(t.strip()) for t in texts) if m]
        tries += list(zip(texts, texts[1:]))
        for a, b in tries:
            if re.search(r"[NSEW]", _dirs(a)) and strike(a) is not None:
                res = orient(a, b)
                if res:
                    s_txt, d_txt = a, b
                    loose = [t for t in texts if t not in (a, b)]
                    break
    if res is None:
        return None
    whole = " ".join([by.get("kind", ""), by.get("unit", "")] + loose)
    return dict(res, id=by.get("id", "") or (loose[0] if loose else ""), unit=by.get("unit", ""),
                kind=kind_of(whole), strike_txt=s_txt.strip(), dip_txt=d_txt.strip())


def read_pdf(path, cancelled=None):
    """-> (mediciones, info). info = {pages, scanned (páginas sin texto), datum (o None)}"""
    import pymupdf as fitz
    doc = fitz.open(path)
    pages, scanned, datums = [], 0, {}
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
            scanned += 1
            continue
        for name, key in datum_mentions(" ".join(w[4] for w in words)):
            datums[key] = datums.get(key, 0) + 1
        pages.append((k + 1, words))
    out = read_table(pages)
    return out, {"pages": len(doc), "scanned": scanned,
                 "datum": max(datums, key=datums.get) if datums else None}


def datum_mentions(text):
    t = re.sub(r"[\s\-_]", "", sgm.plain(text).upper())
    for rx, key in ((r"NAD(?:19)?27|CLARKE1866", "NAD27"), (r"ITRF(?:19)?92", "ITRF92"), (r"ITRF2008", "ITRF2008"),
                    (r"WGS(?:19)?84", "WGS84")):
        if re.search(rx, t):
            yield rx, key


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
             "nota": r["nota"], "x_original": r["x"], "y_original": r["y"], "datum": datum, "documento": doc_name,
             "pagina": r["page"], "cita": rep["cita"], "liga": url} for r in dedupe(rows)]


def collect(row, root, opener=None, progress=None, cancelled=None):
    """Baja los informes de la carta y lee sus tablas. -> {rows, reports, counts, errors, scanned}. Nunca detiene la
    carta: si el SGM no responde, lo dice en «errors»."""
    out = {"rows": [], "reports": [], "counts": {}, "errors": [], "scanned": [], "missing": []}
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
    for rep, path in files:
        name = os.path.basename(path)
        try:
            found, info = read_pdf(path, cancelled=cancelled)
        except sgm.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - un PDF dañado no debe detener la carta
            out["errors"].append("%s: %s" % (name, exc))
            continue
        url = next((u for n, u in rep["docs"] if re.sub(r"[^\w.\-]", "_", n) == name), rep["url"])
        rows = rows_for_layer(found, rep, name, url, info["datum"])
        out["rows"] += rows
        out["counts"][name] = len(rows)
        if info["scanned"] > 0.5 * max(info["pages"], 1):
            out["scanned"].append(name)
    return out
