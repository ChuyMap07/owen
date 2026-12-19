"""Diseño, elementos y nombres de capas."""

import re
from ..core.paper import ALIASES, PAPER_SIZES, parse_orientation, parse_paper


_LAYOUT_WORDS = re.compile(r"\b(?:layout|layouts|diseno|composicion|composiciones|hoja|pagina|lamina|plancha|"
                           r"guias?|lineas? guias?)\b")
_PAPER = re.compile(r"\b(?P<paper>%s)\b" % "|".join(
    re.escape(k) for k in sorted(set(ALIASES) | set(PAPER_SIZES), key=len, reverse=True)))
_GUIDES = re.compile(r"\bguias?\b(?P<seg>.*(?:mm|milimetros?|cm|centimetros?))\b"
                     r"|(?P<pre>\d+(?:[.,]\d+)?\s*(?:mm|milimetros?|cm|centimetros?))\s+(?:de\s+)?guias?\b")
_NUM_UNIT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mm|milimetros?|cm|centimetros?)?\b")


def _guide_offsets(seg):
    """Medidas de «guías de 1 cm», «2 y 6 mm», «1.5 cm y 5 mm» → lista en mm.
    Un número sin unidad toma la siguiente unidad escrita («2 y 6 mm» = 2 mm y 6 mm)."""
    out, pending = [], []
    for num, unit in _NUM_UNIT.findall(seg):
        pending.append(float(num.replace(",", ".")))
        if unit:
            k = 10.0 if unit.startswith("c") else 1.0
            out += [v * k for v in pending]
            pending = []
    return out
_EDGE_WORDS = {"top": ("arriba", "superior"), "bottom": ("abajo", "inferior"),
               "left": ("izquierd",), "right": ("derech",)}


def _layout_intent(n):
    if not _LAYOUT_WORDS.search(n):
        return None
    groups = {}
    paper = _PAPER.search(n)
    if paper and parse_paper(paper.group("paper")):
        groups["size"] = paper.group("paper")
    orient = parse_orientation(n)
    if orient:
        groups["orientation"] = orient
    g = _GUIDES.search(n)
    if g:
        nums = _guide_offsets(g.group("seg") or g.group("pre"))
        if nums:
            groups["offsets"] = nums
            if not re.search(r"\b(?:todas?|todos|cada)\b", n):
                edges = [e for e, words in _EDGE_WORDS.items() if any(w in n for w in words)]
                if edges:
                    groups["edges"] = edges
    if re.search(r"\b(?:crea|creame|nuevo|nueva|haz|hazme|genera)\b.*\b(?:layout|diseno|composicion)\b", n):
        groups["create"] = True
    elif re.search(r"\b(?:abre|abreme|abrir|muestrame|ensename)\b.*\b(?:layout|diseno|composicion)\b", n):
        groups["open"] = True
    if not ({"size", "offsets", "create", "open"} & set(groups)):
        return None
    return groups


_RENAME = re.compile(r"\b(?:renombra(?:r|me)?|cambia(?:r|le)?\s+(?:el\s+)?nombre\s+(?:a|de|del|al)|"
                     r"ponle\s+(?:de|por)\s+nombre\s+(?:a|al))\s+(?:el\s+|la\s+|mi\s+|al\s+)?"
                     r"(?P<kind>layout|diseno|composicion|lienzo|capa|proyecto)\b")
_NEW_NAME = re.compile(r"(?:\s(?:a|por|como|que se llame|llamado)\s+)[\"'«“]?(?P<new>[^\"'»”]+?)[\"'»”]?\s*[.!?]*$",
                       re.IGNORECASE)
_QUOTED = re.compile(r"[\"'«“](?P<q>[^\"'»”]+)[\"'»”]")


def _rename_intent(text, n):
    m = _RENAME.search(n)
    if not m:
        return None
    quoted = _QUOTED.findall(text)
    kind = {"capa": "layer", "proyecto": "project", "lienzo": "view"}.get(m.group("kind"), "layout")
    if len(quoted) >= 2:
        return {"kind": kind, "old": quoted[0], "new": quoted[-1]}
    nm = _NEW_NAME.search(text)
    if not nm:
        return None
    new = nm.group("new").strip()
    # Nombre anterior: lo que hay entre el tipo y " a <nuevo>" (en el texto normalizado).
    rest = n[m.end():]
    old = re.sub(r"\s(?:a|por|como|que se llame|llamado)\s+.*$", "", " " + rest).strip()
    old = re.sub(r"^(?:de\s+|llamad[oa]\s+)", "", old).strip()
    return {"kind": kind, "old": old or None, "new": new}


_EXPORT = re.compile(r"\b(?:exporta(?:r|me|lo)?|guarda(?:r|me|lo)?|imprime|imprimir|saca(?:me)?)\b.*?"
                     r"\b(?P<fmt>pdf|png|jpg|jpeg|svg|imagen)\b")
_ADD_VERB = re.compile(r"\b(?:agrega(?:le)?|anade(?:le)?|pon(?:le)?|inserta(?:le)?|mete(?:le)?|incluye|coloca)\b")
_ELEMENTS = {"legend": r"\bleyenda\b", "scalebar": r"\b(?:escala|barra de escala)\b",
             "north": r"\b(?:norte|flecha de norte|rosa de los vientos)\b", "title": r"\btitulo\b",
             "map": r"\b(?:un|el)\s+mapa\b"}
_TITLE_TEXT = re.compile(r"t[ií]tulo\s+(?:que\s+diga\s+|con\s+el\s+texto\s+|de\s+)?[\"'«“]?(?P<t>[^\"'»”,]+?)"
                         r"[\"'»”]?\s*(?:,|\s+y\s+(?:una?\s+)?(?:leyenda|escala|norte|barra)|[.!?]*$)", re.IGNORECASE)


def _elements_intent(text, n, designer=False):
    if not _ADD_VERB.search(n) and not re.search(
            r"\b(?:crea|creame|haz|hazme|genera|arma|armame|prepara)\b.*\b(?:layout|composicion|lamina|plancha)\b"
            r".*\b(?:con|que tenga|incluyendo)\b", n):
        return None
    found = [k for k, rx in _ELEMENTS.items() if re.search(rx, n)]
    if not found or (found == ["map"] and not designer and not _LAYOUT_WORDS.search(n)):
        return None
    if found == ["title"] and "proyecto" in n:
        return None
    groups = {"elements": found}
    if "title" in found:
        t = _TITLE_TEXT.search(text)
        groups["title_text"] = t.group("t").strip() if t else None
    return groups



# ----------------------------------------------------------- intenciones con capa activa
_ACTIVE = re.compile(r"\b(?:mi capa|esta capa|esa capa|(?:la )?capa activa|capa actual|"
                     r"(?:la )?capa (?:que|qe|q) tengo|(?:la )?capa seleccionada|"
                     r"(?:la )?capa de(?:l)? (?:este|mi) lienzo|este lienzo)\b")
_FILLER = re.compile(r"\b(?:por favor|porfa|oye|owen|gracias|crea(?:le|me)?|haz(?:le|me)?|genera(?:le|me)?|"
                     r"saca(?:le|me)?|calcula(?:le|me)?|aplica(?:le)?|obten|obtener|quiero|necesito|puedes|podrias|"
                     r"un|una|unos|unas|el|la|los|las|lo|de|del|a|al|en|para|sobre|alrededor|que|tengo|capa|capas|"
                     r"mi|mis|esta|este|con|todo|todos|todas|cada|uno|y|me)\b")


def _rename_rule(text, n, context=None):
    rename = _rename_intent(text, n)
    return ("rename", rename) if rename else None


def _designer_rule(text, n, context=None):
    from .designer_rules import designer_intent
    designer = designer_intent(text, n, context)
    return ("designer", {"message": designer[0], "steps": designer[1]}) if designer else None
