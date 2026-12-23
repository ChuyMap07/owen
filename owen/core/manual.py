"""Manual de usuario de Owen (sin QGIS). Los capítulos son Markdown en resources/manual/NN_nombre.md, legibles también en
GitHub. Cada uno empieza con: titulo, icono (de ui/icons.py), grupo, resumen y herramientas (las que explica).

- `entre comillas invertidas` = una petición: en Owen se pulsa y pasa al chat.
- {{atajos}}, {{modos}}, {{funciones}} y {{novedades}} se llenan solos con lo que trae el complemento.

`pruebas/manual_ml.py` falla si una herramienta no está en ningún capítulo, si una petición no se entiende o si el manual
se quedó en una versión anterior (REVISADO)."""
import html
import os
import re
import unicodedata
from urllib.parse import quote, unquote

REVISADO = "2.70"           # última versión (X.Y) para la que se revisó el manual
_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(_HERE, "resources", "manual")
_HEAD = re.compile(r"\A---\n(.*?)\n---\n", re.S)
_CACHE = {}


def plain(text):
    """Minúsculas y sin acentos, del mismo largo que el original (para recortar el fragmento encontrado)."""
    return "".join((unicodedata.normalize("NFD", c)[:1] or c).lower()[:1] for c in str(text))


def chapters(folder=FOLDER):
    if folder not in _CACHE:
        out = []
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".md"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                text = fh.read().replace("\r\n", "\n")
            m = _HEAD.match(text)
            meta = dict((k.strip(), v.strip()) for k, _, v in
                        (row.partition(":") for row in (m.group(1) if m else "").split("\n")))
            out.append({"id": name[:-3], "title": meta.get("titulo", name), "icon": meta.get("icono", "help"),
                        "group": meta.get("grupo", ""), "summary": meta.get("resumen", ""),
                        "tools": [x.strip() for x in meta.get("herramientas", "").split(",") if x.strip()],
                        "body": text[m.end():] if m else text})
        _CACHE[folder] = out
    return _CACHE[folder]


def groups():
    """[(grupo, [capítulos])] en el orden en que aparecen por primera vez."""
    out = {}
    for ch in chapters():
        out.setdefault(ch["group"], []).append(ch)
    return list(out.items())


def chapter(key):
    return next((c for c in chapters() if c["id"] == key), None)


def requests(body):
    """Las peticiones de ejemplo de un texto."""
    return re.findall(r"`([^`\n]+)`", body)


# ------------------------------------------------------------------ partes que se llenan solas
def _functions(labels, compact=False):
    rows = []
    for ch in chapters():
        names = sorted({labels.get(t, t.replace("_", " ")) for t in ch["tools"]}, key=plain)
        if names:
            rows.append("## [%s](%s.md)\n\n%s" % (ch["title"], ch["id"], " · ".join(names) if compact else
                                                 "\n".join("- " + n for n in names)))
    return "\n\n".join(rows)


def _shortcuts():
    from ..ui.shortcuts import SHORTCUTS
    rows = ["| Teclas | Qué hace |", "|---|---|"]
    for _group, items in SHORTCUTS:
        for keys, what, note in items:
            rows.append("| **%s** | %s |" % (keys.replace("+", " + "), what + (". %s" % note if note else "")))
    return "\n".join(rows)


def _modes(modes):
    return "\n".join(["| Modo | Para qué |", "|---|---|"] + ["| **%s** | %s |" % m for m in modes])


def news(limit=25, path=None):
    """Novedades en español, del registro de cambios del complemento: [(versión, texto)]."""
    with open(path or os.path.join(_HERE, "metadata.txt"), encoding="utf-8") as fh:
        m = re.search(r"^changelog=(.*?)(?=^\w+=|\Z)", fh.read(), re.S | re.M)
    out = []
    for row in re.split(r"\n\s*(?=\d+\.\d+(?:\.\d+)? - )", "\n" + (m.group(1) if m else "")):
        v = re.match(r"\s*(\d+\.\d+(?:\.\d+)?) - (.*)", row, re.S)
        if v:
            text = re.split(r"\s/\s(?=[A-Z“\"«])", re.sub(r"\s+", " ", v.group(2)).strip())[0]
            out.append((v.group(1), text))
    return out[:limit]


def _news(limit):
    """Una versión por título; si el cambio viene numerado, (1) … (2) …, cada punto en su renglón."""
    rows = []
    for version, text in news(limit):
        first, *points = re.split(r"\s*\(\d\)\s+", text.replace("`", ""))
        rows.append("## Versión %s\n\n%s\n\n%s" % (version, first, "\n".join("- " + p for p in points if p)))
    return "\n\n".join(rows)


def expand(body, labels=None, modes=(), compact=False):
    """Texto del capítulo con sus partes automáticas ya puestas; `compact` = para el PDF."""
    if "{{funciones}}" in body:
        body = body.replace("{{funciones}}", _functions(labels or {}, compact))
    if "{{atajos}}" in body:
        body = body.replace("{{atajos}}", _shortcuts())
    if "{{modos}}" in body:
        body = body.replace("{{modos}}", _modes(modes))
    if "{{novedades}}" in body:
        body = body.replace("{{novedades}}", _news(8 if compact else 25))
    return body


# ------------------------------------------------------------------ buscar
def sections(ch, **auto):
    """[(título de la sección, texto)] de un capítulo; la primera es la entrada."""
    parts = re.split(r"^## (.+)$", expand(ch["body"], **auto), flags=re.M)
    out = [("", parts[0])] if parts[0].strip() else []
    return out + [(re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", parts[i]).strip(), parts[i + 1])
                  for i in range(1, len(parts), 2)]


def _bare(text):
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\|[-| ]+\|$", "", text, flags=re.M)
    text = re.sub(r"[`*>]|^\s*(?:-|\d+\.)\s", "", text, flags=re.M).replace("|", " ")
    return re.sub(r"\s+", " ", text).strip()


def search(query, limit=30, **auto):
    """[{chapter, title, section, snippet}] con todas las palabras; primero las que están en los títulos."""
    words = [w for w in re.split(r"[^\w]+", plain(query)) if len(w) > 1]
    words = [w for w in words if w not in ("de", "la", "el", "los", "las", "un", "una", "en", "con", "del", "como",
                                           "se", "que", "para", "por", "al", "mi")] or words
    if not words:
        return []
    found = []
    for order, ch in enumerate(chapters()):
        for section, text in sections(ch, **auto):
            text = _bare(text)
            head, body = plain(ch["title"] + " " + section), plain(text)
            if not all(w in head or w in body for w in words):
                continue
            score = sum(6 * (w in plain(section)) + 3 * (w in plain(ch["title"])) + min(body.count(w), 4) for w in words)
            if ch["group"] == "Consultar" and ch["id"] != "21_problemas":
                score -= 8                      # el índice y las novedades, al final
            at = min([body.find(w) for w in words if w in body] or [0])
            start = max(0, text.rfind(" ", 0, max(0, at - 50)) + 1) if at > 60 else 0
            snippet = ("…" if start else "") + text[start:start + 170].strip() + ("…" if len(text) > start + 170 else "")
            found.append((-score, order, {"chapter": ch["id"], "title": ch["title"], "section": section,
                                          "snippet": snippet}))
    return [f[2] for f in sorted(found, key=lambda f: f[:2])][:limit]


_OPEN = re.compile(r"(?:por favor )?(?:abre(?:me)?|muestra(?:me)?|ensena(?:me)?|(?:quiero )?ver|quiero|donde esta|open|show(?: me)?|"
                   r"where is|abr[ae]|mostr[ae]|onde esta|ouvre|montre|ou est) (?:el|la|tu|the|your|o|seu|le|ton) "
                   r"(?:manual|guia|user guide|user manual|manuel)(?: de usuario| do usuario| d.utilisation)?"
                   r"(?: (?:de|do|d.|of) ?owen)?(?: por favor)?|manual(?: de owen)?")


def wants(text):
    """¿La petición es abrir este manual? («abre el manual», «open the manual»); «el manual de QGIS» no."""
    return bool(_OPEN.fullmatch(re.sub(r"[^\w' ’]+", " ", plain(text)).replace("’", "'").strip()))


# ------------------------------------------------------------------ Markdown → HTML para QTextBrowser
def anchor(title):
    return re.sub(r"[^a-z0-9]+", "-", plain(title)).strip("-")


def request_link(text):
    return "decir:" + quote(text, safe="")


def request_of(url):
    return unquote(url[6:]) if url.startswith("decir:") else ""


def _inline(text, c, live):
    keep = []

    def hold(chunk):
        keep.append(chunk)
        return "\x00%d\x00" % (len(keep) - 1)

    def say(m):
        words = html.escape(m.group(1))
        if not live:
            return hold("<span style='color:%s'><b>%s</b></span>" % (c["accent_text"], words))
        return hold("<a href='%s' style='color:%s; background-color:%s; text-decoration:none'>&nbsp;%s&nbsp;</a>"
                    % (request_link(m.group(1)), c["accent_text"], c["accent_soft"], words))

    def link(m):
        name, url = html.escape(m.group(1)), m.group(2)
        if not live and not url.startswith("http"):
            return hold("<b>%s</b>" % name)
        return hold("<a href='%s' style='color:%s; text-decoration:none'>%s</a>" % (html.escape(url, True), c["accent_text"], name))

    text = re.sub(r"`([^`\n]+)`", say, text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text, False))
    for _ in range(2):
        text = re.sub("\x00(\\d+)\x00", lambda m: keep[int(m.group(1))], text)
    return text


def to_html(body, colors, image=None, live=True):
    """HTML con los colores del tema. `image(ruta)` → (origen, ancho) o None; `live` = con peticiones que se pulsan."""
    c = colors
    out, lines, i = [], body.strip().split("\n"), 0

    def inline(t):
        return _inline(t, c, live)
    cell = "padding:6px 10px; border-bottom:1px solid %s;" % c["border_subtle"]
    while i < len(lines):
        row = lines[i].rstrip()
        if not row:
            i += 1
        elif row.startswith("## "):
            title = row[3:].strip()
            name = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", title)
            out.append("<h2 style='font-size:16px; margin-top:16px; margin-bottom:6px'><a name='%s'></a>%s</h2>"
                       % (anchor(name), inline(title)))
            i += 1
        elif re.match(r"!\[", row):
            m = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", row)
            pic = image(m.group(2)) if image and m else None
            if pic:
                out.append("<p style='margin-top:10px; margin-bottom:2px'><img src='%s' width='%d'></p>"
                           "<p style='margin-top:0; font-size:11px; color:%s'>%s</p>"
                           % (html.escape(pic[0], True), pic[1], c["text_secondary"], html.escape(m.group(1))))
            i += 1
        elif row.startswith("|"):
            table = []
            while i < len(lines) and lines[i].startswith("|"):
                table.append([x.strip() for x in lines[i].strip().strip("|").split("|")])
                i += 1
            head = table[0] if len(table) > 1 and re.fullmatch(r"[-: ]*", "".join(table[1])) else None
            rows = table[2:] if head else table
            out.append("<table cellspacing='0' cellpadding='0' width='100%' style='margin-top:6px; margin-bottom:8px'>")
            if head and any(head):
                out.append("<tr>%s</tr>" % "".join("<td style='%s color:%s; font-size:11px'><b>%s</b></td>" % (
                    cell, c["text_secondary"], inline(x)) for x in head))
            out += ["<tr>%s</tr>" % "".join("<td valign='top' style='%s'>%s</td>" % (cell, inline(x)) for x in r)
                    for r in rows]
            out.append("</table>")
        elif row.startswith(">"):
            text = []
            while i < len(lines) and lines[i].startswith(">"):
                text.append(lines[i].lstrip("> ").strip())
                i += 1
            out.append("<table cellspacing='0' cellpadding='0' width='100%%' style='margin-top:10px; margin-bottom:10px'>"
                       "<tr><td width='3' style='background-color:%s'></td><td style='background-color:%s; padding:9px 12px'>"
                       "%s</td></tr></table>" % (c["warning"], c["bg_elevated"], inline(" ".join(text))))
        elif re.match(r"(?:-|\d+\.) ", row):
            kind = "ul" if row.startswith("-") else "ol"
            rx = r"- " if kind == "ul" else r"\d+\. "
            out.append("<%s style='margin-top:4px; margin-bottom:8px; margin-left:0; -qt-list-indent:1'>" % kind)
            while i < len(lines) and re.match(rx, lines[i]):
                out.append("<li style='margin-top:5px'>%s</li>" % inline(re.sub(rx, "", lines[i], count=1)))
                i += 1
            out.append("</%s>" % kind)
        else:
            text = []
            while i < len(lines) and lines[i].strip() and not re.match(r"(?:## |!\[|\||>|- |\d+\. )", lines[i]):
                text.append(lines[i].strip())
                i += 1
            if not text:                 # nunca quedarse en el mismo renglón
                text, i = [row], i + 1
            out.append("<p style='margin-top:6px; margin-bottom:6px; line-height:135%%'>%s</p>" % inline(" ".join(text)))
    return "\n".join(out)


def book(colors, version, image=None, **auto):
    """Todo el manual en un solo HTML, con índice, para guardarlo en PDF."""
    out = ["<h1 style='font-size:30px'>Manual de Owen</h1><p style='color:%s'>Asistente de IA para QGIS, gratuito y "
           "local · versión %s</p><h2 style='font-size:16px; margin-top:26px'>Contenido</h2>"
           % (colors["text_secondary"], html.escape(version))]
    for group, items in groups():
        out.append("<p style='margin-top:10px; margin-bottom:2px; color:%s'><b>%s</b></p>" % (
            colors["accent_text"], html.escape(group)))
        out += ["<p style='margin:1px 0 1px 12px'>%s</p>" % html.escape(ch["title"]) for ch in items]
    for _group, items in groups():
        for ch in items:
            out.append("<h1 style='font-size:23px; page-break-before:always'>%s</h1><p style='color:%s'>%s</p>%s" % (
                html.escape(ch["title"]), colors["text_secondary"], html.escape(ch["summary"]),
                to_html(expand(ch["body"], compact=True, **auto), colors, image, live=False)))
    return "<html><body style='font-size:11pt; color:%s'>%s</body></html>" % (colors["text_primary"], "\n".join(out))
