"""Reglas para órdenes dentro del diseñador de un layout (puro, sin QGIS).

En el diseñador «el mapa», «la leyenda» o «el título» son elementos del layout aunque la frase no diga «layout».
Devuelve (mensaje, pasos) o None si ninguna regla aplica.
"""

import re

from ..core.designer import MARKER, in_designer
from ..core.paper import parse_anchor

_ELEMENT = [  # (tipo para move/remove, palabra en el contexto, expresión en la petición)
    ("leyenda", "leyenda", r"\b(?:leyenda|simbologia)\b"),
    ("escala", "barra de escala", r"\b(?:barra de escala|escala grafica|escala)\b"),
    ("norte", "norte", r"\b(?:norte|flecha(?: del?)? norte|flecha|rosa de los vientos)\b"),
    ("titulo", "texto", r"\b(?:titulo|subtitulo)\b"),
    ("logo", "imagen", r"\b(?:logo|logotipo|imagen)\b"),
    ("mapa", "mapa", r"\bmapa\b"),
]
_MOVE = re.compile(r"\b(?:mueve(?:la|lo|le)?|mover|coloca(?:la|lo)?|pasa(?:la|lo)?|lleva(?:la|lo)?|acomoda(?:la|lo)?|"
                   r"pon(?:la|lo|le)?|ubica(?:la|lo)?|manda(?:la|lo)?|reubica(?:la|lo)?)\b")
_POSITION = re.compile(r"\b(?:arriba|abajo|izquierda|derecha|esquina|superior|inferior|centro|centrad[oa]|medio)\b")
_BIGGER = re.compile(r"\b(?:agranda(?:la|lo)?|amplia(?:la|lo)?|aumenta(?:la|lo)?|mas grande|mayor tamano|"
                     r"crece|crecer|engrandece|al doble|el doble)\b")
_SMALLER = re.compile(r"\b(?:achica(?:la|lo)?|reduce(?:la|lo)?|encoge(?:la|lo)?|mas (?:chic[oa]|pequen[oa])|"
                      r"menor tamano|disminuye|a la mitad)\b")
_FILL = re.compile(r"\b(?:toda|completa|entera)\s+la\s+(?:hoja|pagina|lamina)\b|\bocupe? toda\b|\ba toda la hoja\b")
_REMOVE = re.compile(r"\b(?:quita(?:la|lo|le)?|elimina(?:la|lo)?|borra(?:la|lo)?|remueve|saca(?:la|lo)?)\b")
_LIST = re.compile(r"\b(?:que|cuales)\s+elementos\b|\belementos\s+(?:tiene|hay)\b|\bque\s+(?:tiene|hay\s+en)\s+"
                   r"(?:el|este)\s+(?:layout|diseno)\b")
_SCALE = re.compile(r"(?:\bescala\b[^0-9]*|\bmapa\b[^0-9]*|^|\s)1\s*:\s*(?P<num>[\d.,\s]+?)(?:\s*$|\s+[a-z])")
_SCALE_K = re.compile(r"\bescala\b[^0-9]*1\s*:\s*(?P<num>\d+(?:[.,]\d+)?)\s*(?P<mult>mil|k|millones?|m)\b")
_EXTENT = re.compile(r"\b(?:ajusta|encuadra|centra|enfoca)\s+(?:el\s+)?mapa\s+(?:a|en|con)\s+(?:toda\s+)?"
                     r"(?P<what>.+?)\s*[.!?]*$|"
                     r"\bque\s+(?:el\s+)?mapa\s+(?:muestre|abarque|enseñe|ensene)\s+(?:toda\s+|todo\s+)?"
                     r"(?P<what2>.+?)\s*[.!?]*$")
_LAYER_LINE = re.compile(r"^- (?P<name>.+?) \[id=(?P<id>[^\]]+)\]", re.M)
_TITLE_SET = re.compile(r"(?:cambia(?:le)?\s+(?:el\s+)?(?:texto\s+del\s+)?t[ií]tulo\s+(?:a|por)|"
                        r"(?:el\s+)?t[ií]tulo\s+que\s+diga|que\s+el\s+t[ií]tulo\s+diga|"
                        r"ponle\s+(?:de|como)\s+t[ií]tulo|(?:pon|cambia)\s+(?:el|como)\s+t[ií]tulo\s*:)\s+",
                        re.IGNORECASE)
_TEXT_ADD = re.compile(r"\b(?:agrega(?:le)?|anade(?:le)?|pon(?:le)?|inserta)\s+(?:un|una|el|la)?\s*"
                       r"(?:texto|nota|leyenda de texto|rotulo|fuente)\b")
_SHAPE = re.compile(r"\b(?P<shape>rectangulos?|cuadrados?|cuadros?|recuadros?|marcos?|circulos?|elipses?|ovalos?|"
                    r"triangulos?|lineas?|flechas?|formas?|figuras?)\b")
_AROUND = re.compile(r"\b(?:alrededor|rodeando|enmarcando|que enmarque|que rodee|enmarca(?:le)?|encierra)\b"
                     r"(?:\s+(?:de|a))?\s+"
                     r"(?:la|el|los|las)?\s*(?P<item>leyenda|simbologia|mapa|titulo|escala|norte|logo|imagen)")
_PATH = re.compile(r"([a-zA-Z]:[\\/][^\s\"'»”]+|/[^\s\"'»”]+)\.(png|jpe?g|svg)", re.IGNORECASE)


def existing_kinds(context):
    """Tipos de elemento del layout según el contexto del diseñador («mapa», «leyenda»…)."""
    if not in_designer(context):
        return set()
    line = context.split(MARKER, 1)[1].split("\n", 1)[0]
    if "Elementos:" not in line:
        return set()
    segs = line.split("Elementos:", 1)[1].split(";")
    kinds = set()
    for seg in segs:
        seg = seg.strip().lower()
        for _k, ctx_word, _rx in _ELEMENT:
            if seg.startswith(ctx_word):
                kinds.add(ctx_word)
    return kinds


def _layer_named(phrase, context):
    """Capa del contexto que coincide con la frase (o None si parece una entidad, p. ej. «Jalisco»)."""
    from ..core.text import normalize, similarity
    phrase = re.sub(r"^(?:la\s+)?capa\s+(?:de\s+)?|^(?:el|la|los|las)\s+", "", normalize(phrase)).strip()
    best, score = None, 0.0
    for m in _LAYER_LINE.finditer(context or ""):
        sc = max(similarity(phrase, m.group("name")), similarity(phrase, m.group("id")))
        if normalize(m.group("name")) in phrase or phrase in normalize(m.group("name")):
            sc = max(sc, 0.9)
        if sc > score:
            best, score = m.group("id"), sc
    return best if score >= 0.6 else None


def _element(n):
    for kind, ctx_word, rx in _ELEMENT:
        if re.search(rx, n):
            return kind, ctx_word
    return None, None


def _quoted_or_tail(text, rx):
    m = rx.search(text)
    if not m:
        return None
    tail = text[m.end():].strip()
    q = re.match(r"[\"'«“](?P<q>[^\"'»”]+)[\"'»”]", tail)
    value = q.group("q") if q else tail
    return value.strip().rstrip(".!?").strip() or None


def _scale(n):
    m = _SCALE_K.search(n)
    if m:
        base = float(m.group("num").replace(",", "."))
        mult = 1e6 if m.group("mult").startswith(("millon", "m")) and m.group("mult") != "mil" else 1e3
        return int(round(base * mult))
    m = _SCALE.search(n + " ")
    if m:
        digits = re.sub(r"[^\d]", "", m.group("num"))
        return int(digits) if digits else None
    return None


def _shape_intent(text, n, have):
    """«agrega un rectángulo amarillo arriba a la derecha», «pon un recuadro alrededor de la leyenda»."""
    from ..core.text import parse_color
    m = _SHAPE.search(n)
    if not m or not re.search(r"\b(?:agrega(?:le)?|anade(?:le)?|pon(?:le)?|dibuja(?:le)?|inserta|traza|crea|haz(?:me)?|"
                              r"enmarca(?:le)?|encierra)\b", n):
        return None
    if re.search(r"\bflecha\s+(?:del?\s+)?norte\b", n):
        return None  # es la flecha de norte
    word = m.group("shape")
    shape = ("circulo" if word.startswith("circ") else "elipse" if word.startswith(("elip", "oval")) else
             "triangulo" if word.startswith("triang") else "flecha" if word.startswith("flecha") else
             "linea" if word.startswith("linea") else "rectangulo")
    args = {"shape": shape}
    around = _AROUND.search(n)
    if around:
        item = {"simbologia": "leyenda", "logo": "imagen"}.get(around.group("item"), around.group("item"))
        args = {"shape": "rectangulo", "around_item": item}
    colors = re.findall(r"\b(?:de\s+)?(?:color\s+)?([a-z]+(?:\s+(?:claro|oscuro|marino))?)\b", n)
    named = [c for c in colors if parse_color(c)]
    if named:
        if shape in ("linea", "flecha") or re.search(r"\b(?:borde|contorno|linea)\s+(?:de\s+)?(?:color\s+)?"
                                                      + re.escape(named[0]), n):
            args["stroke_color"] = named[0]
        else:
            args["fill_color"] = named[0]
    if re.search(r"\b(?:transparente|semitransparente)\b", n) and "fill_color" in args:
        args["opacity"] = 0.5
    anchor = parse_anchor(n) if _POSITION.search(n) and not around else None
    if anchor:
        args["position"] = anchor
    size = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:x|por)\s*(\d+(?:[.,]\d+)?)\s*(?:mm|milimetros)?", n)
    if size:
        args["width_mm"] = float(size.group(1).replace(",", "."))
        args["height_mm"] = float(size.group(2).replace(",", "."))
    names = {"rectangulo": "un rectángulo", "circulo": "un círculo", "elipse": "una elipse",
             "triangulo": "un triángulo", "linea": "una línea", "flecha": "una flecha"}
    msg = ("Dibujo un recuadro alrededor de %s." % _ART.get(args["around_item"], args["around_item"])
           if "around_item" in args else "Dibujo %s en el layout." % names[shape])
    return msg, [{"tool": "add_layout_shape", "args": args}]


def designer_intent(text, n, context):
    """(mensaje, pasos) para órdenes de diseñador; None si no aplica o no estamos en el diseñador."""
    if not in_designer(context):
        return None
    have = existing_kinds(context)
    kind, ctx_word = _element(n)

    if _LIST.search(n):
        return "Reviso los elementos del layout.", [{"tool": "list_layout_items", "args": {}}]

    numeric_scale = _scale(n) and not re.search(r"\b(?:barra|grafica)\b", n)
    map_op = numeric_scale or (kind in (None, "mapa") and (_EXTENT.search(n) or _FILL.search(n)
                                                           or _BIGGER.search(n) or _SMALLER.search(n))) or \
        (kind == "mapa" and _POSITION.search(n) and _MOVE.search(n))
    if map_op and "mapa" not in have and "Elementos: desconocidos" not in context:
        return ("El layout todavía no tiene mapa: lo agrego primero.", [{"tool": "add_layout_map", "args": {}}])

    scale = _scale(n)
    if scale and not re.search(r"\b(?:barra|grafica)\b", n):
        return ("Pongo el mapa del layout a escala 1:%s." % "{:,}".format(scale),
                [{"tool": "set_layout_map", "args": {"scale": scale}}])

    m = _EXTENT.search(n)
    if m:
        what = (m.group("what") or m.group("what2") or "").strip()
        layer = _layer_named(what, context)
        if layer:
            return ("Ajusto el mapa del layout a la capa «%s»." % layer,
                    [{"tool": "set_layout_map", "args": {"extent_layer": layer}}])
        if what:  # una entidad («Jalisco»): primero localizarla
            what = re.sub(r"^(?:el|la|los|las)\s+", "", what)
            return ("Busco «%s» en las capas." % what, [{"tool": "find_features", "args": {"text": what}}])

    title = _quoted_or_tail(text, _TITLE_SET)
    if title:
        if "texto" in have:
            return ("Cambio el título a «%s»." % title,
                    [{"tool": "set_layout_label_text", "args": {"item": "titulo", "text": title}}])
        return ("Agrego el título «%s»." % title,
                [{"tool": "add_layout_label", "args": {"text": title, "item_id": "Título"}}])

    if _TEXT_ADD.search(n) and not re.search(r"\btitulo\b", n):
        body = re.search(r"\b(?:que diga|diciendo|con el texto|:)\s*[\"'«“]?(?P<t>.+?)[\"'»”]?\s*[.!?]*$", text,
                         re.IGNORECASE)
        if body:
            return ("Agrego el texto «%s»." % body.group("t").strip(),
                    [{"tool": "add_layout_label", "args": {"text": body.group("t").strip(), "font_size": 9,
                                                           "bold": False, "position": "abajo-izquierda"}}])

    shape = _shape_intent(text, n, have)
    if shape:
        return shape

    if kind == "logo":
        p = _PATH.search(text)
        if p and not _REMOVE.search(n):
            return ("Agrego la imagen al layout.",
                    [{"tool": "add_layout_picture", "args": {"path": p.group(0)}}])

    if kind and _REMOVE.search(n):
        return ("Quito %s del layout." % _ART.get(kind, kind), [{"tool": "remove_layout_item", "args": {"item": kind}}])

    if _FILL.search(n) and kind in (None, "mapa"):
        return ("Hago que el mapa ocupe toda la hoja.",
                [{"tool": "move_layout_item", "args": {"item": "mapa", "fill_page": True}}])

    bigger, smaller = _BIGGER.search(n), _SMALLER.search(n)
    if bigger or smaller:
        if re.search(r"\b(?:al doble|el doble|dos veces)\b", n):
            pct = 200
        elif re.search(r"\b(?:a la mitad|la mitad)\b", n):
            pct = 50
        else:
            num = re.search(r"(\d+)\s*(?:%|por ciento)", n)
            if num:
                pct = 100 + int(num.group(1)) if bigger else max(10, 100 - int(num.group(1)))
            else:
                pct = 130 if bigger else 75
        item = kind or "mapa"
        return ("%s %s (%d%%)." % ("Agrando" if pct > 100 else "Achico", _ART.get(item, item), pct),
                [{"tool": "move_layout_item", "args": {"item": item, "scale_percent": pct}}])

    anchor = parse_anchor(n) if _POSITION.search(n) else None
    if kind and anchor and (_MOVE.search(n) or ctx_word in have):
        if ctx_word in have or kind == "mapa":
            return ("Muevo %s a %s." % (_ART.get(kind, kind), anchor.replace("-", " ")),
                    [{"tool": "move_layout_item", "args": {"item": kind, "position": anchor}}])
        add = {"leyenda": "add_layout_legend", "escala": "add_layout_scalebar", "norte": "add_layout_north_arrow"}
        if kind in add:
            return ("Agrego %s en %s." % (_ART.get(kind, kind), anchor.replace("-", " ")),
                    [{"tool": add[kind], "args": {"position": anchor}}])
    return None


_ART = {"leyenda": "la leyenda", "escala": "la barra de escala", "norte": "el norte", "titulo": "el título",
        "logo": "la imagen", "mapa": "el mapa"}
