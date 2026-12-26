"""Cambios a un layout que ya existe, dichos como se dicen (2.49.0): «haz el título más grande y en rojo», «la leyenda en
dos columnas», «pon la barra en millas», «gira el mapa del layout 30 grados», «pon la hoja en vertical».

Sólo actúa si el proyecto tiene un layout o si el chat está dentro del diseñador. Una frase puede traer varios cambios
(«quita el norte y pon la leyenda abajo a la derecha»); si una parte no se entiende, no se adivina: la frase sigue su
camino hacia las demás reglas y el modelo. `to_spanish_phrase` pasa en/pt/fr a la forma de estas reglas."""

import re
import unicodedata

from ..core.designer import in_designer
from ..core.paper import parse_anchor, parse_orientation, parse_paper
from ..core.text import COLORS, normalize, parse_color

_ITEMS = [      # (elemento, expresión); lo más específico primero
    ("subtitulo", r"subtitulo"),
    ("titulo", r"titulo"),
    ("leyenda", r"leyenda|simbologia"),
    ("norte", r"(?:la )?(?:flecha|rosa|simbolo)(?: de(?:l)?)? norte|rosa de los vientos|(?:el|al|del) norte"),
    ("escala numerica", r"escala numerica"),
    ("escala", r"barra(?: de)?(?: la)? escala|escala grafica|barra grafica|(?:la|a la|de la) escala(?! (?:de|del) (?:mapa|color))|"
               r"la barra"),
    ("ubicacion", r"(?:mapa|mapita|recuadro|croquis) de (?:ubicacion|localizacion)|mapita"),
    ("creditos", r"(?:los |mis )?creditos|(?:el )?autor|(?:mi|el) nombre|la fecha"),
    ("logo", r"(?:mi |el |un |al )?(?:logo(?:tipo)?|imagen|foto)"),
    ("cuadricula", r"cuadricula|reticula|coordenadas"),
    ("textos", r"tod[oa]s? (?:las |los |la |el )?(?:letras?|textos?|tipografias?|fuentes)|(?:la |las )?letras? (?:de(?:l)? |en )"
               r"(?:tod[oa] )?(?:el )?(?:layout|mapa|diseno)|los textos|(?:la )?tipografia (?:de(?:l)? )?(?:layout|mapa|diseno)"),
    ("fuente", r"(?:la )?fuente(?! (?:de(?:l)? )?(?:titulo|subtitulo|leyenda|texto|letra|layout|mapa))"),
    ("mapa", r"(?:el |del |al |este )?mapa(?: (?:principal|del layout|del diseno))?"),
    ("hoja", r"(?:la |el |del |de la )?(?:hoja|pagina|layout|diseno|lamina|composicion)"),
]
_ITEM_RX = [(k, re.compile(r"\b(?:%s)\b" % rx)) for k, rx in _ITEMS]
_NOT = re.compile(
    r"\b(?:descarg\w*|baj(?:a|ame) (?:la|el|los|las) (?:carta|dato|hoja|capa)\w*|revis\w*|corrig\w*|corrij\w*|que es|por que|"
    r"como (?:hago|puedo|se)|climograma|grafic[oa]s? de|histograma|perfil|proyecto|tabla de atributos|etiquetas?|"
    r"redisen\w*|embellec\w*|bonit\w*|norma|bivariad\w*|interfaz|complemento|chat|qfield|atlas de|practica|carta (?:topografica|geologica)|escala de color\w*|zona norte|"
    r"norte de|al norte)\b|\?$")
_CREATE = re.compile(r"\b(?:crea(?:me)?|haz(?:me)?|genera(?:me)?|arma(?:me)?|prepara(?:me)?|quiero|necesito|disena(?:me)?)\s+"
                     r"(?:un|una|otro|otra|el|nuevo)?\s*(?:nuev[oa]\s+)?(?:layout|lamina|composicion|mapa|carta|plano)\b(?! (?:mas|del layout))")
_VERB = (r"(?:pon(?:le|lo|la|los|las|me|er)?|cambia(?:le|lo|la|r)?|haz(?:lo|la|le|me)?|deja(?:lo|la|le)?|quita(?:le|lo|la|r)?|"
         r"elimina(?:lo|la)?|borra(?:lo|la)?|mueve(?:lo|la)?|agrega(?:le|r)?|anade(?:le)?|añade(?:le)?|sube(?:lo|la)?|baja(?:lo|la)?|"
         r"centra(?:lo|la)?|alinea(?:lo|la)?|gira(?:lo|la)?|rota(?:lo|la)?|agranda(?:lo|la)?|achica(?:lo|la)?|aumenta(?:le|lo)?|"
         r"reduce(?:lo|la)?|oculta(?:lo|la)?|esconde(?:lo|la)?|muestra(?:lo|la)?|bloquea(?:lo|la)?|desbloquea(?:lo|la)?|"
         r"coloca(?:lo|la)?|acerca(?:lo|la)?|aleja(?:lo|la)?|resalta|destaca|renombra|enmarca|exporta(?:lo|la)?|guarda(?:lo|la)?|"
         r"escribe(?:le)?|inserta(?:le)?|usa|quiero|que)")
_SPLIT = re.compile(r"\s*(?:[,;.]\s*(?:y\s+|luego\s+|despues\s+|después\s+|tambien\s+|también\s+)?|\s+(?:y|e|luego|después|despues)\s+"
                    r"(?:tambi[eé]n\s+|luego\s+|despu[eé]s\s+)?)(?=%s\s|(?:el|la|los|las)\s+(?:t[ií]tulo|subt[ií]tulo|leyenda|"
                    r"simbolog[ií]a|norte|flecha|escala|barra|mapa|hoja|fondo|letra|fuente|cuadr[ií]cula)\b)" % _VERB, re.I)

_BIGGER = re.compile(r"\b(?:agranda\w*|amplia\w*|aumenta\w*|mas grandes?|mayor(?: tamano)?|crece|engrandece|al doble|el doble)\b")
_SMALLER = re.compile(r"\b(?:achica\w*|reduce\w*|encoge\w*|mas (?:chic[oa]s?|chiquit[oa]s?|pequen[oa]s?)|menor(?: tamano)?|"
                      r"disminuye\w*|a la mitad)\b")
_REMOVE = re.compile(r"\b(?:quita\w*|elimina\w*|borra\w*|remueve|saca\w*|sin|ya no quiero)\b")
_ADD = re.compile(r"\b(?:agrega\w*|anade\w*|pon\w*|inserta\w*|incluye|coloca\w*|escribe\w*|quiero|falta|mete\w*)\b")
_PLACE = re.compile(r"\b(?:arriba|abajo|izquierda|derecha|esquina|superior|inferior|centro|medio)\b")
_MM = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mm|milimetros?|cm|centimetros?)\b")
_NUMBERS = {"una": 1, "un": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "ocho": 8, "diez": 10}
_FONTS = ("arial narrow", "arial", "georgia", "calibri", "cambria", "times new roman", "times", "verdana", "tahoma", "barlow", "spectral",
          "montserrat", "roboto", "open sans", "lato", "garamond", "helvetica", "trebuchet ms", "century gothic", "courier new",
          "segoe ui", "comic sans", "book antiqua", "palatino linotype", "candara", "franklin gothic", "impact", "poppins",
          "source sans pro", "noto sans", "ubuntu", "dejavu sans", "bahnschrift", "constantia", "aptos")
_COLOR_NAMES = sorted((c for c in COLORS if len(c) > 2), key=len, reverse=True)
_HEX = re.compile(r"#[0-9a-f]{6}\b|#[0-9a-f]{3}\b")


def _flat(text):
    """Sin acentos y del mismo largo que el original: «expórtalo» se parte igual que «exportalo»."""
    return "".join((unicodedata.normalize("NFD", c)[0] if c not in "ñÑ" else c) for c in text)


def has_layout(context):
    return bool(context) and (in_designer(context) or bool(re.search(r"^\s*- layout '", context, re.M)))


def _layout_named(text, n, context):
    """Nombre del layout si la frase lo dice («… en el layout Relieve») y el texto sin esa parte."""
    names = re.findall(r"^\s*- layout '(.+?)'", context or "", re.M)
    for name in sorted(names, key=len, reverse=True):
        m = re.search(r"\s*\b(?:en|del|de|al|a)\s+(?:el\s+|mi\s+)?(?:layout|mapa|dise[nñ]o)\s+[«\"']?%s[»\"']?(?=$|[\s,.;])" %
                      re.escape(name), text, re.I)
        if m:
            return name, (text[:m.start()] + text[m.end():]).strip()
    return None, text


def _color(n):
    m = _HEX.search(n)
    if m:
        return m.group(0)
    for c in _COLOR_NAMES:
        if re.search(r"\b(?:en|de|color|colores|tono)\s+(?:color\s+)?%s\b" % re.escape(c), n):
            return c
    for c in _COLOR_NAMES:
        if re.search(r"\b%s\b" % re.escape(c), n):
            return c
    for word in ("roja", "negra", "blanca", "amarilla", "morada"):
        if re.search(r"\b%s\b" % word, n) and parse_color(word[:-1] + "o"):
            return word[:-1] + "o"
    return None


def _value(text, rx):
    """Lo que sigue a `rx` en el texto original, sin comillas."""
    m = re.search(rx, text, re.I)
    if not m:
        return None
    tail = text[m.end():].strip()
    q = re.match(r"[\"'«“](.+?)[\"'»”]", tail)
    v = (q.group(1) if q else tail).strip().rstrip(".!").strip()
    return v or None


def _item(n):
    best = None
    for key, rx in _ITEM_RX:
        m = rx.search(n)
        if m and (best is None or m.start() < best[1]):
            best = (key, m.start())
    return best[0] if best else None


def _items_all(n):
    """Todos los elementos nombrados, en orden (para «quita el norte y la escala»)."""
    found, rest = [], n
    for key, rx in _ITEM_RX:
        m = rx.search(rest)
        if m:
            found.append((m.start(), key))
            rest = rest[:m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
    return [k for _p, k in sorted(found)]


def _step(tool, **args):
    return {"tool": tool, "args": args}


def _percent(n, bigger):
    if re.search(r"\b(?:al doble|el doble|dos veces)\b", n):
        return 200
    if re.search(r"\ba la mitad\b", n):
        return 50
    m = re.search(r"(\d+)\s*(?:%|por ciento)", n)
    if m:
        return 100 + int(m.group(1)) if bigger else max(10, 100 - int(m.group(1)))
    little = re.search(r"\b(?:un poco|poquito|tantito|ligeramente)\b", n)
    much = re.search(r"\b(?:mucho|muy|bastante)\b", n)
    return (112 if little else 160 if much else 130) if bigger else (90 if little else 60 if much else 77)


def _delta(n):
    """«10 mm a la derecha», «sube un poco» → (dx, dy) o None."""
    m = _MM.search(n)
    dist = None
    if m:
        dist = float(m.group(1).replace(",", ".")) * (10.0 if m.group(2).startswith("c") else 1.0)
    little = re.search(r"\b(?:un poco|poquito|tantito)\b", n)
    if re.search(r"\b(?:sube\w*|mas arriba|hacia arriba)\b", n) or dist and re.search(r"\barriba\b", n):
        return 0, -(dist or (4.0 if little else 8.0))
    if re.search(r"\b(?:baja(?:lo|la)?|mas abajo|hacia abajo)\b", n) or dist and re.search(r"\babajo\b", n):
        return 0, dist or (4.0 if little else 8.0)
    if (dist or little or re.search(r"\b(?:mas|hacia) (?:a )?la (?:derecha|izquierda)\b", n)) and \
            re.search(r"\b(?:derecha|izquierda)\b", n) and not re.search(r"\b(?:arriba|abajo|superior|inferior)\b", n):
        return (dist or (4.0 if little else 8.0)) * (1 if "derecha" in n else -1), 0
    return None


def _font(text, n):
    for f in _FONTS:
        if re.search(r"\b(?:en|a|con|por|letra|tipografia|fuente|tipo)\s+(?:letra\s+|tipografia\s+)?%s\b" % re.escape(f), n):
            return " ".join(w if w == "MS" else w.capitalize() for w in f.replace(" ms", " MS").split()).replace("Ui", "UI")
    m = re.search(r"\b(?:letra|tipograf[ií]a|fuente|tipo de letra)\b.*?\s(?:a|por|en)\s+(?:letra\s+|la\s+)?"
                  r"[\"'«“]?([A-Z][\w ]{2,30}?)[\"'»”]?\s*[.!]?$", text)
    if m and re.search(r"\b(?:letra|tipografia|tipo de letra)\b|\bfuente (?:de(?:l)? )", n) and not parse_color(m.group(1)):
        return m.group(1).strip()
    return None


def _legend_clause(text, n):
    """Contenido de la leyenda: título, quitar capas, nombres."""
    if "leyenda" not in n and "simbologia" not in n:
        return None
    if re.search(r"\btitulo (?:de|a) la (?:leyenda|simbologia)\b", n):
        if _REMOVE.search(n):
            return [_step("edit_layout_legend", title="")]
        v = _value(text, r"t[ií]tulo (?:de|a) la (?:leyenda|simbolog[ií]a)\s*(?:a|por|:|como|que diga)\s+")
        return [_step("edit_layout_legend", title=v)] if v else None
    v = _value(text, r"\b(?:ponle|pon)\s+(?:de|como)\s+t[ií]tulo\s+(?=.+\ba la (?:leyenda|simbolog))")
    if v:
        return [_step("edit_layout_legend", title=re.sub(r"\s+a la (?:leyenda|simbolog[ií]a)$", "", v, flags=re.I))]
    if re.search(r"\b(?:solo|unicamente|nada mas)\b.*\b(?:se ve|se vea|visible|aparece)\w*", n):
        return [_step("edit_layout_legend", only_visible=True)]
    m = re.search(r"\b(?:cambia|renombra|reemplaza|sustituye)\s+(?:el nombre de\s+)?(?:la capa\s+)?[«\"']?(?P<a>.+?)[»\"']?\s+(?:por|a|como)\s+"
                  r"[«\"']?(?P<b>.+?)[»\"']?(?:\s+en la (?:leyenda|simbolog[ií]a))?\s*[.!]?$", text, re.I)
    if m and re.search(r"\ben la (?:leyenda|simbologia)\b", n):
        a = re.sub(r"\s*en la (?:leyenda|simbolog[ií]a)\s*$", "", m.group("a"), flags=re.I).strip(" «»\"'")
        b = m.group("b").strip(" «»\"'")
        if a and b and not re.search(r"\b(?:letra|color|tamano|fuente)\b", normalize(a)):
            return [_step("edit_layout_legend", rename={a: b})]
    m = re.search(r"\b(?:quita|elimina|borra|saca)\s+(?:la capa\s+|la clase\s+|a\s+|el\s+|la\s+|los\s+|las\s+)?[«\"']?(?P<a>.+?)[»\"']?\s+de la "
                  r"(?:leyenda|simbolog[ií]a)\s*[.!]?$", text, re.I)
    if m and not re.search(r"\b(?:fondo|marco|borde|recuadro|titulo|negritas?|columnas?|cursivas?)\b", normalize(m.group("a"))):
        names = [x.strip(" «»\"'") for x in re.split(r"\s*,\s*|\s+y\s+(?:la capa\s+|la\s+|los\s+|las\s+|el\s+)?", m.group("a"))]
        return [_step("edit_layout_legend", remove=[x for x in names if x])]
    m = re.search(r"\b(?:deja|que tenga|muestra)\s+(?:s[oó]lo|solamente|[uú]nicamente)\s+(?:la capa\s+|las capas\s+|la\s+|los\s+|las\s+|el\s+)?"
                  r"(?P<a>.+?)\s+en la (?:leyenda|simbolog[ií]a)", text, re.I)
    if m:
        return [_step("edit_layout_legend", keep=[x.strip(" «»\"'") for x in re.split(r"\s*,\s*|\s+y\s+", m.group("a"))])]
    return None


def _text_clause(text, n):
    """Título, subtítulo, fuente, autor, fecha y notas."""
    v = _value(text, r"\b(?:pon(?:le)?|cambia(?:le)?|agrega(?:le)?|que)\b.*?\bnombre\s+(?:del?|al)\s+(?:mapa|layout)\s*(?::|a|por|que\s+diga)\s*")
    if v and not re.match(r"(?i)(?:la|el)\s+(?:centro|izquierda|derecha)", v):
        return [_step("set_layout_text", role="titulo", text=v)]
    for role, word in (("subtitulo", r"subt[ií]tulo"), ("titulo", r"t[ií]tulo")):
        if not re.search(r"\b%s\b" % role, n):
            continue
        rx = (r"\b(?:cambia(?:le|r)?|pon(?:le)?|agrega(?:le)?|a[nñ]ade(?:le)?|escribe(?:le)?|que|usa|quiero)\b.*?\b%s\b(?:\s+(?:del?|al|en el)\s+(?:layout|mapa))?\s*"
              r"(?:\s+(?:a|por|que diga|diga|con el texto|sea)\s*:?|:)\s+" % word)
        v = _value(text, rx) or _value(text, r"\b(?:ponle|pon|agr[eé]gale|usa)\s+(?:de|como)\s+%s\s*:?\s+" % word)
        if not v:
            m = re.search(r"\b(?:pon(?:le)?|agrega(?:le)?|cambia)\b[^«\"“]*\b%s\b[^«\"“]*[«\"“](.+?)[»\"”]" % word, text, re.I)
            v = m.group(1) if m else None
        if v and not parse_color(v) and not re.match(
                r"(?i)(?:la|el)\s+(?:centro|izquierda|derecha)|color\b|tama[nñ]o\b|negritas?\b|may[uú]sculas?\b|\d+\s*(?:pt|puntos)|"
                r"letra\b|un tama|(?:%s)$" % "|".join(_FONTS), v):
            return [_step("set_layout_text", role=role, text=v)]
        return None
    if _ADD.search(n) or re.search(r"\bcambia\b", n):
        if re.search(r"\b(?:la )?fecha(?: de hoy| actual)?\b", n) and not re.search(r"\bcampo\b", n):
            v = _value(text, r"\bfecha\s*(?::|que diga)\s+")
            return [_step("set_layout_text", role="fecha", **({"text": v} if v else {}))]
        v = _value(text, r"\bfuente(?:\s+de\s+(?:los\s+)?datos)?\s*(?::|a|que diga|por)?\s+(?!del?\b|en\b)") if re.search(
            r"\b(?:la )?fuente\b", n) and not re.search(r"\bletra\b", n) else None
        if v and normalize(v) not in _FONTS and not _color(normalize(v)) and not re.match(r"\d+$|m[aá]s ", v):
            return [_step("set_layout_text", role="fuente", text=v)]
        v = _value(text, r"\b(?:mi\s+nombre|autor(?:a)?|(?:que\s+)?(?:lo\s+)?elabor(?:[oó]|ado\s+por)|hecho\s+por|elabor[oó])"
                         r"(?:\s+(?:en|al|del)\s+(?:el\s+)?(?:mapa|layout))?\s*:?\s+")
        if v and re.search(r"\b(?:mi nombre|autora?|elabor\w*|hecho por)\b", n):
            return [_step("set_layout_text", role="autor", text=v)]
        if re.search(r"\b(?:texto|nota|rotulo|leyenda de texto|letrero)\b", n):
            v = _value(text, r"\b(?:que\s+diga|diciendo|con\s+el\s+texto|texto\s*:|nota\s*:|nota\s+que\s+diga)\s*")
            if v:
                m = re.search(r"\s+(?:en\s+la\s+(?:esquina|parte)\s+.*|arriba.*|abajo.*|(?:a|al)\s+(?:la\s+)?(?:derecha|izquierda|centro)"
                              r".*)$", v, re.I)
                args = {"role": "nota", "text": v[:m.start()].strip(" «»\"'") if m else v}
                if m and parse_anchor(m.group(0)):
                    args["position"] = parse_anchor(m.group(0))
                return [_step("set_layout_text", **args)]
    return None


_ART_OFF = ((r"textura|papel|dobleces|arrugas|pliegues|vineta", "texture", "no"), (r"barras (?:por ano|de tiempo)|linea de tiempo", "timeline", "no"),
            (r"globo|vista del polo", "view", "no"), (r"punto de cruz|grabado(?: en madera)?|simbologia especial|oleaje|punteado", "symbols", "no"), (r"relieve oblicuo|oblicuo|vista oblicua", "oblique", False),
            (r"desenfoque|sombra del lugar|efecto(?: del lugar)?", "focus_effect", "no"))


def _art_change(text, n, context, designer, rules):
    """Opciones de dibujo para el mapa que ya existe: «pásalo a acuarela», «que Jalisco flote y lo demás en gris», «quítale el papel»."""
    if _MAKE_NEW.search(n):
        return None
    if re.search(r"\b(?:quita\w*|sin|elimina)\b", n):
        for rx, key, value in _ART_OFF:
            if re.search(r"\b(?:quita\w*|sin|elimina) (?:la |el |las |los )?(?:%s)\b" % rx, n):
                return {key: value}
        return None
    found = rules.options(text, n, context)
    if not designer and not re.search(r"\b(?:layouts?|mapas?|disenos?|laminas?|hojas?|maps?|cartes?)\b", n):
        from .symbology_rules import symbology_intent
        if "symbols" in found or symbology_intent(text, n, context):
            return None                     # «ponle a Municipios el efecto acuarela» cambia la capa, no el layout
    if set(found) == {"focus"}:         # «resalta Jalisco» ya lo entendía la regla de siempre
        return None
    if not found:
        return None
    about = designer or re.search(r"\b(?:layout|mapa|diseno|lamina|hoja|\w+l[oae])\b", n) or "focus_effect" in found
    return found if about else None


_MAKE_NEW = re.compile(r"\b(?:haz(?:me)?|hacer|crea\w*|genera\w*|quiero|necesito|dame|arma\w*|prepara\w*) (?:un|una|otro|otra)\b")


def _page_clause(text, n, context):
    from ..core.map_style import parse_style
    from . import art_rules
    designer = in_designer(context)
    art = _art_change(text, n, context, designer, art_rules)
    if art:
        return [_step("edit_layout_page", **art)]
    m = re.search(r"\b(?:resalta|destaca|enfoca|ilumina)\s+(?:s[oó]lo\s+|a\s+)?(?:el\s+estado\s+de\s+|el\s+municipio\s+de\s+)?[«\"']?"
                  r"(?P<p>[A-ZÁÉÍÓÚÑ][\wáéíóúñü .'-]*?)[»\"']?(?:\s+(?:en|del|y)\s+(?:el\s+)?(?:mapa|layout|apaga|oscurece|atenua|aten[uú]a|"
                  r"todo|lo).*)?\s*[.!]?$", text)
    if m:
        return [_step("edit_layout_page", focus=m.group("p").strip())]
    if re.search(r"\b(?:quita|sin)\b.*\b(?:resaltad[oa]|resalte|enfoque)\b", n):
        return [_step("edit_layout_page", focus="no")]
    if re.search(r"\b(?:lista|ranking)\b.*\b(?:mas alt[oa]s|mayores|primeros|mas grandes)\b|\branking\b|\blos (?:\d+|cinco) mas alt[oa]s\b", n) and \
            (_ADD.search(n) or _REMOVE.search(n)):
        return [_step("edit_layout_page", ranking=not _REMOVE.search(n))]
    if re.search(r"\b(?:mapa|mapita|recuadro|croquis) de (?:ubicacion|localizacion)\b", n):
        if _REMOVE.search(n):
            return [_step("remove_layout_item", item="ubicacion")]
        if _ADD.search(n) and not _PLACE.search(n):
            return [_step("edit_layout_page", inset=True)]
        return None
    style = re.search(r"\b(?:estilo|modo|tema|version)\s+(?:de\s+|a\s+|del?\s+(?:layout|mapa)\s+(?:a|por)\s+)?(?P<s>\w+(?: de papel| antiguo)?)", n) or \
        re.search(r"\b(?:layout|mapa|diseno|lamina)\b.*\b(?:en|a)\s+(?P<s>oscuro|pastel|brillante|neon|academico)\b", n) or \
        re.search(r"\bcolores\s+(?P<s>pastel(?:es)?)\b.*\b(?:layout|diseno)\b|\b(?:layout|diseno)\b.*\bcolores\s+(?P<s2>pastel(?:es)?)\b", n)
    if style and (designer or re.search(r"\b(?:layout|mapa|diseno|lamina)\b", n)) and not re.search(r"\bmapa base\b|\bqgis\b", n):
        word = next((g for g in style.groups() if g), "")
        key = parse_style(word, default="")
        if key:
            return [_step("edit_layout_page", style=key)]
    page = re.search(r"\b(?:hoja|pagina|layout|diseno|lamina|composicion|papel)\b", n)
    if re.search(r"\b(?:otra|segunda|nueva|una) (?:pagina|hoja)\b", n) and _ADD.search(n) and not re.search(r"\btamano\b", n):
        return [_step("edit_layout_page", add_page=True)]
    if re.search(r"\bfondo\b", n) and _item(n) in (None, "hoja", "mapa") and (page or designer and not _item(re.sub(r"\bfondo\b", " ", n)) or
                                       re.search(r"\bfondo (?:de(?:l)? )?(?:color )?\w+$", n)) and not re.search(
            r"\bfondo (?:de|a) (?:la |el )?(?:leyenda|simbologia|titulo|mapa|escala|logo)\b|\bfondo del (?:mapa|titulo)\b", n):
        c = _color(n)
        if c:
            return [_step("edit_layout_page", background=c)]
    orient = parse_orientation(n)
    paper = re.search(r"\b(?:tamano|hoja|papel|a)\s+(doble carta|tabloide|carta|oficio|a[0-5])\b", n)
    if orient and (page or designer or re.search(r"\bmapa\b", n)) and not re.search(r"\bguias?\b|\btexto\b|\betiqueta", n):
        args = {"orientation": orient}
        if paper and parse_paper(paper.group(1)):
            args["size"] = paper.group(1)
        return [_step("edit_layout_page", **args)]
    if paper and page and not re.search(r"\bguias?\b", n) and parse_paper(paper.group(1)):
        return [_step("edit_layout_page", size=paper.group(1))]
    return None


def _relation(n, item):
    """(clave, elemento, lado) de «dentro del mapa», «debajo de la leyenda», «alinea X con Y»."""
    names = {"mapa": r"mapa", "leyenda": r"leyenda|simbologia", "titulo": r"titulo", "escala": r"(?:barra de )?escala",
             "norte": r"(?:flecha (?:del? )?)?norte", "ubicacion": r"mapa de (?:ubicacion|localizacion)", "subtitulo": r"subtitulo",
             "logo": r"logo"}
    for key, rx in names.items():
        if key == item:
            continue
        if re.search(r"\bdentro (?:de(?:l)?|en) (?:la |el )?(?:%s)\b" % rx, n) or \
                key == "mapa" and re.search(r"\b(?:encima|sobre) (?:de(?:l)? )?(?:el )?mapa\b", n):
            return "inside", key, None
    for key, rx in names.items():
        if key == item:
            continue
        m = re.search(r"\b(debajo|abajo|arriba|encima|a la derecha|a la izquierda|al lado|junto) (?:de(?:l)?|a(?:l)?) (?:la |el )?(?:%s)\b" % rx, n)
        if m:
            side = {"debajo": "abajo", "abajo": "abajo", "arriba": "arriba", "encima": "arriba", "a la izquierda": "izquierda"}.get(
                m.group(1), "derecha")
            return "next_to", key, side
        if re.search(r"\balinea\w*\b.*\bcon (?:la |el )?(?:%s)\b" % rx, n):
            return "align_with", key, None
    return None


def _map_clause(text, n, context):
    from .designer_rules import _layer_named, _scale
    in_map = in_designer(context) or re.search(r"\bmapa (?:un poco )?mas (?:grande|chic[oa]|pequeno)\b", n) or re.search(r"\bmapa (?:de(?:l)?|en el) (?:layout|diseno)\b|\ben el (?:layout|diseno)\b", n)
    scale = _scale(n)
    if scale and scale >= 100 and re.search(r"\bescala\b", n) and re.search(r"\bmapa\b|\blayout\b", n) or scale and in_designer(context):
        return [_step("set_layout_map", scale=scale)]
    if not in_map:
        return None
    if re.search(r"\b(?:acerca\w*|mas cerca)\b", n):
        return [_step("edit_layout_item", item="mapa", zoom_percent=_percent(n, True))]
    if re.search(r"\b(?:aleja\w*|mas lejos)\b", n):
        return [_step("edit_layout_item", item="mapa", zoom_percent=_percent(n, False))]
    m = re.search(r"\b(?:ajusta|encuadra|centra|enfoca)\s+(?:el\s+)?mapa(?:\s+del\s+(?:layout|diseno))?\s+(?:a|en|con)\s+(?:toda\s+)?(?:la\s+capa\s+)?"
                  r"(?P<w>.+?)(?:\s+en el (?:layout|diseno))?\s*$", n)
    if m:
        layer = _layer_named(m.group("w"), context)
        return [_step("set_layout_map", extent_layer=layer)] if layer else None
    if re.search(r"\b(?:toda|completa|entera)\s+la\s+(?:hoja|pagina)\b|\btoda la hoja\b", n):
        return [_step("move_layout_item", item="mapa", fill_page=True)]
    return None


def _look_clause(text, n, item, context):
    """Aspecto y lugar de un elemento: junta en un solo paso todo lo que diga la frase."""
    args, target = {}, item
    if item == "fuente" and re.search(r"\bfuente\b", n) and _font(text, n):
        target = None
    font = _font(text, n)
    if font:
        args["font"] = font
        if target in (None, "mapa", "hoja"):
            target = "textos"
    letters = re.search(r"\b(?:letras?|textos?|numeros)\b", n)
    if letters and target in (None, "mapa", "hoja"):
        target = "textos"
    if target in (None, "hoja", "cuadricula"):
        return None
    if target == "mapa" and not (in_designer(context) or re.search(
            r"\b(?:marco|borde|recuadro)\b|\blayout\b|\bdiseno\b|\bmapa (?:un poco )?mas (?:grande|chic[oa]|pequeno)\b|"
            r"\b(?:des)?bloquea\w* el mapa\b|\bgira\w* el mapa\b|\b(?:agranda|achica)\w* el mapa\b", n)):
        return None
    m = re.search(r"\b(?:a|en|de|tamano)\s+(\d{1,3}(?:[.,]\d)?)\s*(?:puntos|pts?|pt)\b|\btamano (?:de (?:la )?letra )?(?:a |en |de )?(\d{1,3})\b", n)
    if m:
        args["size_pt"] = float((m.group(1) or m.group(2)).replace(",", "."))
    elif _BIGGER.search(n) or _SMALLER.search(n):
        args["size_percent"] = _percent(n, bool(_BIGGER.search(n)))
    edge = re.search(r"\b(?:marco|borde|contorno|recuadro|enmarca\w*)\b", n)
    ground = re.search(r"\bfondo\b", n)
    if ground:
        args["background"] = "no" if _REMOVE.search(n) or "transparente" in n else _color(n) or "blanco"
    elif re.search(r"\btransparente\b", n):
        if target in ("mapa", "logo"):
            args["opacity"] = 0.5
        else:
            args["background"] = "no"
    elif re.search(r"\bsemitransparente\b", n):
        args["opacity"] = 0.6
    if edge:
        args["frame"] = "no" if _REMOVE.search(n) else _color(n) or "si"
        w = _MM.search(n)
        if w:
            args["frame_width_mm"] = float(w.group(1).replace(",", "."))
        elif re.search(r"\bgrues[oa]\b", n):
            args["frame_width_mm"] = 0.8
    if not ground and not edge:
        c = _color(n)
        if c and not (target == "mapa"):
            args["color"] = c
    if re.search(r"\bnegritas?\b|\bnegrilla\b", n):
        args["bold"] = not _REMOVE.search(n)
        args.pop("color", None) if args.get("color") == "negrita" else None
    if re.search(r"\b(?:cursivas?|italicas?)\b", n):
        args["italic"] = not _REMOVE.search(n)
    m = re.search(r"\b(?:gira\w*|rota\w*|inclina\w*)\b.*?(-?\d+(?:[.,]\d+)?)\s*(?:°|grados?)?", n)
    if m:
        deg = float(m.group(1).replace(",", "."))
        args["rotation"] = -deg if re.search(r"\b(?:izquierda|antihorario|contra)\b", n) else deg
    m = re.search(r"\b(?:en|a|con)\s+(\d|una|dos|tres|cuatro|cinco)\s+columnas?\b", n)
    if m and target == "leyenda":
        args["columns"] = _NUMBERS.get(m.group(1)) or int(m.group(1))
    if target == "escala":
        u = re.search(r"\b(?:en|a)\s+(millas nauticas|millas|kilometros|km|metros|pies)\b", n)
        if u:
            args["units"] = {"millas nauticas": "nmi", "millas": "mi", "kilometros": "km", "km": "km", "metros": "m", "pies": "ft"}[u.group(1)]
        s = re.search(r"\b(\d|dos|tres|cuatro|cinco|seis)\s+(?:segmentos?|divisiones|partes|tramos)\b", n)
        if s:
            args["segments"] = _NUMBERS.get(s.group(1)) or int(s.group(1))
    if re.search(r"\b(?:oculta\w*|esconde\w*)\b", n):
        args["visible"] = False
    elif re.search(r"\b(?:muestra\w*|vuelve a mostrar)\b", n):
        args["visible"] = True
    if re.search(r"\bdesbloquea\w*\b", n):
        args["locked"] = False
    elif re.search(r"\bbloquea\w*\b", n):
        args["locked"] = True
    # ---- lugar
    relation = _relation(n, target)
    delta = _delta(n)
    if relation:
        args[relation[0]] = relation[1]
        if relation[2]:
            args["side"] = relation[2]
        if relation[0] == "inside" and _PLACE.search(n) and parse_anchor(n):
            args["position"] = parse_anchor(n)
        if relation[0] == "align_with":
            e = re.search(r"\b(?:borde |lado |por )?(?:a |de )?(?:la |el )?(izquierda|izquierdo|derecha|derecho|arriba|superior|abajo|inferior|centro)\b", n)
            if e:
                args["edge"] = {"izquierdo": "izquierda", "derecho": "derecha", "superior": "arriba", "inferior": "abajo"}.get(
                    e.group(1), e.group(1))
    elif target in ("titulo", "subtitulo", "fuente", "creditos") and re.search(
            r"\b(?:centra\w*|centrad[oa]|al centro|alinea\w*|alinead[oa]|justifica\w*)\b", n) and not re.search(r"\b(?:arriba|abajo)\b", n):
        args["align"] = "derecha" if "derecha" in n else "izquierda" if "izquierda" in n else "centro"
    elif delta and not edge:
        args["move_x_mm"], args["move_y_mm"] = delta
        args = {k: v for k, v in args.items() if v != 0 or k not in ("move_x_mm", "move_y_mm")}
    elif _PLACE.search(n) and parse_anchor(n) and "rotation" not in args:
        args["position"] = parse_anchor(n)
    return [_step("edit_layout_item", item=target, **args)] if args else None


_ADDERS = {"leyenda": "add_layout_legend", "escala": "add_layout_scalebar", "norte": "add_layout_north_arrow",
           "cuadricula": "add_map_grid"}


def _clause(text, context, last=None):
    n = normalize(text)
    out = _legend_clause(text, n) or _text_clause(text, n) or _page_clause(text, n, context) or _map_clause(text, n, context)
    if out:
        return out
    item = _item(n)
    if item in ("hoja",) and re.search(r"\ben el (?:layout|diseno)\b|\bdel (?:layout|diseno)\b", n):
        item = _item(re.sub(r"\b(?:en el|del) (?:layout|diseno)\b", " ", n))
    if item == "mapa":                      # «la leyenda del mapa», «el marco del mapa»
        others = [k for k in _items_all(n) if k not in ("mapa", "hoja")]
        item = others[0] if others and not re.search(r"\b(?:marco|borde) (?:de(?:l)?|al) mapa\b", n) else item
    if item is None and last and re.search(r"^(?:%s)\b|\b(?:lo|la|le)\b" % _VERB, n):
        item = last
    if item is None and re.search(r"\b(?:todo el|toda la) (?:texto|letra)\b|\bletra\b", n):
        item = "textos"
    if _REMOVE.search(n) and not re.search(r"\b(?:fondo|marco|borde|recuadro|contorno|negritas?|cursivas?|columnas?)\b", n):
        gone = [k for k in _items_all(n) if k not in ("hoja", "textos")]
        if len(gone) > 1 and "mapa" in gone:    # «quita el norte del mapa»
            gone.remove("mapa")
        if not gone and item:
            gone = [item]
        if not gone or gone == ["mapa"] and not in_designer(context) or "textos" in gone:
            return None
        rest = n
        for _k, rx in _ITEM_RX:
            rest = rx.sub(" ", rest)
        rest = re.sub(r"\b(?:%s|%s|y|e|el|la|los|las|del?|en|layout|mapa|diseno|por favor|porfa|tambien|flecha|barra|ya|no|sin|a|al)\b" % (
            _REMOVE.pattern[2:-2], "ese|esa|este|esta"), " ", rest)
        if re.search(r"[a-z]{3,}", rest):       # nombra algo más (una capa, un campo): no es esto
            return None
        return [_step("remove_map_grid") if k == "cuadricula" else _step("remove_layout_item", item=k) for k in gone]
    if item == "norte" and re.search(r"\b(?:por otr[oa]|otr[oa] (?:norte|flecha|rosa|simbolo|estilo|diseno)|(?:norte|flecha) (?:diferente|distint[oa]))\b", n):
        return [_step("edit_layout_item", item="norte", symbol="otro")]
    look = _look_clause(text, n, item, context)
    if look:
        return look
    if item == "logo" and _ADD.search(n):
        from .designer_rules import _PATH
        p = _PATH.search(text)
        return [_step("add_layout_picture", path=p.group(0))] if p else "logo"
    if item in _ADDERS and _ADD.search(n):
        return [_step(_ADDERS[item])]
    return None


def _palette_change(text, n, context):
    """«ponle al layout la combinación 120 de Wada (y el título en azul)» → edit_layout_page(palette) y lo demás."""
    from .palette_rules import split
    if not (in_designer(context) or re.search(r"\b(?:layouts?|diseno|lamina|composicion)\b", n)) or \
            re.search(r"\?|\b(?:muestra\w*|ensena\w*|busca\w*|sugiere\w*|recomienda\w*|que paletas?|cuales)\b", n):
        return None
    spec, rest = split(text, context)
    if spec is None:
        return None
    if re.search(r"\b(?:quita\w*|sin|elimina\w*)\b", n):
        return "plan", {"message": "Hago los cambios en el layout.", "steps": [_step("edit_layout_page", palette="no")]}
    name, rest = _layout_named(rest, normalize(rest), context)
    step = _step("edit_layout_page", palette=spec)
    # lo que queda de la primera parte es sólo el verbo y a qué se le pone
    first = re.match(r"(?i)\s*(?:(?:por favor|ahora|y)\s+)*(?:(?:c[aá]mbia|pon|usa|aplica|dale|p[ií]nta|colorea|haz|deja|quiero)\w*)?\s*"
                     r"(?:(?:los\s+)?colores\s*)?(?:(?:al?|del?|en|el|la|mi|este|los|las|mapa|layout|dise[nñ]o|l[aá]mina|composici[oó]n|"
                     r"colores|por|con)\b\s*)*(?:[,;.]\s*|\by\s+|$)", rest)
    if not first:
        return None
    left = rest[first.end():].strip(" ,.")
    steps = [step]
    if left:
        more = edit_intent(left, normalize(left), context)
        if not more or more[0] != "plan":
            return None
        steps += more[1]["steps"]
    if name:
        for s in steps:
            s["args"]["layout"] = name
    return "plan", {"message": "Hago los cambios en el layout.", "steps": steps}


def edit_intent(text, n, context=None):
    """("plan", …) con los cambios al layout, ("ask_info", …) si falta un dato, o None."""
    if not has_layout(context) or _CREATE.search(n):
        return None
    if re.search(r"\bwada\b|\bsanzo\b|\b(?:combinacion|paleta) (?:n\w* )?\d", n):
        found = _palette_change(text, n, context)
        if found:
            return found
    if _NOT.search(n):
        return None
    clean = re.sub(r"^\s*(?:por favor|porfa(?:vor)?|oye|owen|ahora|mejor|y|tambi[eé]n)[\s,]+", "", text.strip(), flags=re.I)
    m = re.match(r"(?i)en (?:el|mi|este) (?:layout|dise[nñ]o)[\s,:]+(?![«\"'A-Z])", clean)
    if m:
        clean = clean[m.end():] + " en el layout"
    name, clean = _layout_named(clean, n, context)
    parts, held = [], []

    def hold(mm):
        held.append(mm.group(0))
        return "\x00%d\x00" % (len(held) - 1)
    safe = re.sub(r"[«\"“].+?[»\"”]", hold, clean)          # lo que va entre comillas no se parte
    pieces, start, flat = [], 0, _flat(safe)
    for m in _SPLIT.finditer(flat):
        pieces.append(safe[start:m.start()])
        start = m.end()
    for p in pieces + [safe[start:]]:
        p = re.sub(r"\x00(\d+)\x00", lambda mm: held[int(mm.group(1))], p).strip()
        if p:
            parts.append(p)
    steps, last, done = [], None, []
    for part in parts:
        m = re.search(r"\b(?:exporta|guarda|imprime|saca)\w*\b.*\b(pdf|png|jpe?g|svg|imagen)\b", normalize(part))
        if m and steps:                     # «… y expórtalo en png a 300 dpi»
            dpi = re.search(r"\b(\d{2,4})\s*(?:dpi|ppp)\b", normalize(part))
            steps.append(_step("export_layout", format="png" if m.group(1) == "imagen" else m.group(1),
                               **({"dpi": int(dpi.group(1))} if dpi else {})))
            continue
        got = _clause(part, context, last)
        if not got and done:                # «quita el norte y la escala»: el verbo vale para los dos
            joined = _clause(done[-1][0] + " y " + part, context, last)
            if joined and joined != "logo":
                steps = steps[:done[-1][1]]
                got, part = joined, done[-1][0] + " y " + part
        if got == "logo":
            return "ask_info", {"message": "¿Dónde está la imagen de tu logo? Pásame la ruta del archivo (png, jpg o svg) o "
                                           "arrástralo al chat."}
        if not got:
            return None
        done.append((part, len(steps)))
        for s in got:
            if s["args"].get("item"):
                last = s["args"]["item"]
            elif s["tool"] == "set_layout_text" and s["args"]["role"] in ("titulo", "subtitulo"):
                last = s["args"]["role"]
            elif s["tool"] in ("edit_layout_legend", "add_layout_legend"):
                last = "leyenda"
            same = steps and steps[-1]["tool"] == s["tool"] == "edit_layout_item" and steps[-1]["args"]["item"] == s["args"]["item"] and \
                not set(steps[-1]["args"]) & set(s["args"]) - {"item"}
            if steps and steps[-1]["tool"] == s["tool"] == "edit_layout_page" and "focus_effect" in s["args"]:
                same = True                 # «resalta Jalisco y pon lo demás en gris» es un solo cambio
            if same:
                steps[-1]["args"].update(s["args"])
            else:
                steps.append(s)
    if not steps:
        return None
    if name:
        for s in steps:
            s["args"]["layout"] = name
    message = "Resalto ese lugar y apago lo demás." if steps[0]["args"].get("focus") not in (None, "no") else \
        "Hago los cambios en el layout."
    return "plan", {"message": message, "steps": steps}


# ------------------------------------------------------------------------------------------------- otros idiomas
_WORDS = [      # (en|pt|fr → español); lo largo primero
    (r"scale ?bar|barra de escala|echelle graphique|barre d'echelle", "barra de escala"),
    (r"north arrow|seta (?:do )?norte|rosa dos ventos|fleche (?:du )?nord", "flecha de norte"),
    (r"(?:location|inset|locator) map|mapa de localizacao|carte de (?:situation|localisation)", "mapa de ubicacion"),
    (r"subtitle|sous-titre", "subtitulo"), (r"title|titre", "titulo"), (r"legend|legenda|legende", "leyenda"),
    (r"frame|border|moldura|borda|cadre|bordure", "marco"), (r"background|fundo|fond", "fondo"),
    (r"font|typeface|letter|police|caractere", "letra"), (r"bold|negrito|gras", "negritas"), (r"italic|italique", "cursiva"),
    (r"page|sheet|folha|feuille", "hoja"), (r"grid|grade|grille|quadrillage", "cuadricula"),
    (r"bottom left(?: corner)?|(?:canto )?inferior esquerdo|en bas a gauche|embaixo a esquerda", "abajo a la izquierda"),
    (r"bottom right(?: corner)?|(?:canto )?inferior direito|en bas a droite|embaixo a direita", "abajo a la derecha"),
    (r"top left(?: corner)?|(?:canto )?superior esquerdo|en haut a gauche|em cima a esquerda", "arriba a la izquierda"),
    (r"top right(?: corner)?|(?:canto )?superior direito|en haut a droite|em cima a direita", "arriba a la derecha"),
    (r"bigger|larger|maior|plus grande?s?", "mas grande"), (r"smaller|menor|plus petite?s?", "mas chico"),
    (r"inside|dentro d[oa]|a l'interieur de|dans", "dentro de"), (r"below|under|abaixo d[oa]|sous|en dessous de", "debajo de"),
    (r"above|acima d[oa]|au-dessus de", "arriba de"),
    (r"two columns|duas colunas|deux colonnes", "dos columnas"), (r"three columns|tres colunas|trois colonnes", "tres columnas"),
    (r"one column|uma coluna|une colonne", "una columna"),
    (r"miles|milhas|milles", "millas"), (r"kilometers|kilometres|quilometros", "kilometros"), (r"meters|metres", "metros"),
    (r"degrees|graus|degres", "grados"), (r"portrait|retrato", "vertical"), (r"landscape|paisagem|paysage", "horizontal"),
    (r"dark|escuro|sombre", "oscuro"), (r"center(?:ed)?|centre|centralizad[oa]|centraliza|centralize", "centrado"),
    (r"transparent", "transparente"), (r"source|fonte", "fuente"), (r"date|data", "fecha"), (r"author|auteur", "autor"),
    (r"red|vermelh[oa]|rouge", "rojo"), (r"blue|bleue?", "azul"), (r"green|verte?", "verde"), (r"black|pret[oa]|noire?", "negro"),
    (r"white|branc[oa]|blanc(?:he)?", "blanco"), (r"gr[ae]y|cinza|gris", "gris"), (r"yellow|amarel[oa]|jaune", "amarillo"),
    (r"orange|laranja", "naranja"), (r"cream|creme", "crema"), (r"purple|rox[oa]|violet(?:te)?", "morado"),
    (r"remove|delete|hide|remova|tire|retire|apague|oculte|enleve|supprime|retirez|cache", "quita"),
    (r"move|mova|deplace", "mueve"), (r"rotate|gire|rode|tourne|pivote", "gira"), (r"add|adicione|adiciona|acrescente|ajoute", "agrega"),
    (r"highlight|destaque|mets en evidence", "resalta"),
    (r"increase|enlarge|aumente|aumenta|augmente|agrandis", "agranda"), (r"decrease|shrink|reduce|diminua|reduza|diminue|reduis", "achica"),
    (r"make|put|set|change|use|place|turn|coloque|coloca|ponha|deixe|mude|faca|mets|met|place|fais|rends|change|passe", "pon"),
    (r"without|sem|sans", "sin"), (r"style|estilo", "estilo"), (r"map|carte", "mapa"), (r"scale|echelle", "escala"),
    (r"with|com|avec", "con"), (r"and|et|e", "y"), (r"in|em|en|to|para|on|no|na", "en"), (r"by|por|par", "por"),
    (r"the|le|les|les|os|as|o|a|la|l'", "el"), (r"of|du|do|da", "de"),
]
_WORDS_RX = [(re.compile(r"\b(?:%s)\b" % rx), es) for rx, es in _WORDS]
_SET_TEXT = re.compile(
    r"^\s*(?:please\s+)?(?:change|set|make|mude|troque|altere|coloque|change|changez|mets|remplace)\s+(?:the\s+|o\s+|le\s+)?"
    r"(?P<w>sub-?title|title|subt[ií]tulo|t[ií]tulo|sous-titre|titre)\s+(?:to|as|para|por|en|par|[aà])\s*:?\s+(?P<v>[«\"“].+[»\"”]|[A-ZÁÉÍÓÚÀÂÇÊ].+)$",
    re.I)


def to_spanish_phrase(text, context=None):
    if not has_layout(context):
        return None
    m = _SET_TEXT.match(text)
    if m and (m.group("v")[:1] in "«\"“" or m.group("v")[:1].isupper()):
        w = "subtítulo" if re.match(r"(?i)s", m.group("w")) else "título"
        return "cambia el %s a «%s»" % (w, m.group("v").strip(" «»\"“”."))
    held = []

    def hold(mm):
        held.append(mm.group(0))
        return " qz%dzq " % (len(held) - 1)
    work = re.sub(r"[«\"“].+?[»\"”]", hold, text)
    work = re.sub(r"(?i)\b(?:%s)\b" % "|".join(_FONTS), hold, work)
    m = re.match(r"(?i)\s*(?:highlight|destaque|mets en [ée]vidence)\s+([A-ZÁÉÍÓÚ][\w áéíóúñ]+?)(?:\s+(?:on|in|no|dans|sur)\s+.*)?$", work)
    if m:
        return "resalta %s en el mapa" % m.group(1).strip()
    n = normalize(work).replace("’", "'")
    if not any(rx.search(n) for rx, es in _WORDS_RX[:18]) and not re.search(r"\btitulo\b|\bmapa\b|\blayout\b|\bescala\b", n):
        return None
    done = []
    for rx, es in _WORDS_RX:
        def swap(mm, es=es):
            done.append(es)
            return " \x01%d\x01 " % (len(done) - 1)
        n = rx.sub(swap, n)
    n = re.sub(r"\x01(\d+)\x01", lambda mm: done[int(mm.group(1))], n)
    n = re.sub(r"\s+", " ", n).strip()
    n = re.sub(r"\b(?:el|en el|en) (?=(?:abajo|arriba) a la\b)", "", n)
    n = re.sub(r"\bel (leyenda|barra|flecha|hoja|cuadricula|letra|escala)\b", r"la \1", n)
    n = re.sub(r"\bde el\b", "del", n)
    n = re.sub(r"\bqz(\d+)zq\b", lambda mm: held[int(mm.group(1))], n)
    found = edit_intent(n, normalize(n), context)
    return n if found and found[0] == "plan" else None
