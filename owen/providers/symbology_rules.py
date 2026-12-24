"""El panel Simbología avanzada desde el chat: «abre la simbología avanzada de Ríos», «ponle a Ríos el efecto acuarela», «haz un
sombreado grafito del MDE», «guarda la simbología de Predios para ArcGIS Pro». Entiende es/en/pt/fr.

Sólo atiende una CAPA. «Hazme un mapa estilo acuarela» es un mapa terminado y lo hace `layout_rules.design_intent`."""

import re

from ..core.text import COLORS, normalize
from .course_layers import _dem, _layers, _named, _plan

PANEL = re.compile(r"\b(?:simbologia avanzada|advanced symbology|simbologia avancada|symbologie avancee|(?:panel|panneau|painel) (?:de |of )?(?:simbologia|symbologie|estilos? avanzados?)|"
                   r"symbology panel)\b")
_OPEN = re.compile(r"\b(?:abr\w+|muestr\w+|ensen\w+|quiero|pon\w*|open|show|bring up|abra|mostr\w+|ouvr\w+|affich\w+|montr\w+|ve a|ir a|go to)\b")
_TABS = (("etiquetas", r"etiquetas|labels|rotulos|etiquettes"), ("efectos", r"efectos|effects|efeitos|effets"), ("terreno", r"terreno|relieve|terrain|relief|relevo"),
         ("galeria", r"galeria|gallery|galerie|recetas|recipes"), ("filtros", r"filtros|filters|filtres"), ("avanzadas", r"opciones avanzadas|advanced options|mascaras?|masks?"),
         ("dibujo", r"dibujo|orden|drawing|desenho|dessin"), ("variar", r"variar|vary|varier"),
         ("agregacion", r"agregacion|aggregation|agregacao|agregation"), ("3d", r"3 ?d"), ("primaria", r"primaria|primary|primaire"))

# efecto → cómo lo pide la gente
RECIPES = (
    ("destello", r"destellos?|luciernagas? con destello|sparkles?|shimmer\w*|scintill\w*|cintil\w*"),
    ("luciernaga", r"luciernagas?|firef(?:ly|lies)|vaga-?lumes?|lucioles?|neon|resplandor\w*|glow\w*"),
    ("orbe", r"esferas? de vidrio|canicas?|glass (?:orbs?|spheres?|marbles?)|esferas? de vidro|billes? de verre|spheres? de verre"),
    ("tanaka", r"tanaka|curvas iluminadas|illuminated contours|curvas de nivel iluminadas|courbes (?:de niveau )?eclairees"),
    ("costa", r"(?:efecto|estilo|lineas|con) (?:de )?(?:costa|agua)|lineas de agua|coast(?:al)? (?:effect|style)|water ?lines|linhas d'agua|lignes d'eau"),
    ("punteado", r"punteado(?: costero)?|coastal stippl\w*|stippl\w*|pontilhado|pointille\w*"),
    ("acuarela", r"acuarelas?|watercolou?rs?|aquarelas?|aquarelles?"),
    ("papel", r"papel (?:recortado|cortado)|recortes? de papel|paper ?cut\w*|cut ?paper|papel recortado|papier decoupe"),
    ("banda", r"bandas? interior(?:es)?|mapa politico|estilo politico|political (?:map )?style|inner bands?|faixas? interna|bandes? interieures?"),
    ("humo", r"humo|limites suaves|bordes? (?:suaves|difuminados)|smoke|soft (?:edges|boundaries)|fumaca|fumee"),
    ("oleaje", r"oleaje|olas|waves|surf|ondas do mar|vagues"),
    ("madera", r"grabado en madera|xilografia|wood ?cut|xilogravura|gravure sur bois"),
    ("cruz", r"punto de cruz|cross-? ?stitch|ponto cruz|point de croix"),
    ("rayado", r"rayado con sombra|rayas con sombra|shadowed hatch\w*|hachura com sombra|hachures? ombrees?"),
    ("achurado", r"achurado(?: de curvas)?|hachures?|hachuras?"),
    ("sombra", r"limites? con sombra|bordes? con sombra|sombra (?:en|a) (?:el|los|del) (?:limites?|bordes?)|boundary shadow|shadowed (?:boundary|border|edge)s?|borda com sombra|bord ombre"),
    ("despegado", r"borde despegado|peeled? edge|borda descolada|bord decolle"),
    ("borde", r"linea con borde|con borde de contraste|cased? lines?|casing|linha com borda|ligne bordee"),
    ("rio", r"(?:que )?se ensanch\w+(?: (?:rio|hacia).*)?|rios? que se ensanchan?|tapered (?:rivers?|lines?)|tapering|afinad\w+|fusele\w*"),
    ("cometa", r"cometas?|comets?|cometes?"),
    ("iluminar", r"ilumina\w* el (?:mapa )?(?:base|fondo)|illuminate the (?:base ?map|background)"),
    ("montanas", r"montan[ae]s? a pluma|montan[ae]s? dibujad[ao]s?|(?:hand-?)?drawn mountains|montanhas desenhadas|montagnes dessinees"),
    ("cerros", r"cerros? (?:a pluma|dibujados?)|(?:hand-?)?drawn hills|colinas desenhadas|collines dessinees"),
    ("arboles", r"arbol(?:es)? (?:a pluma|dibujados?)|(?:hand-?)?drawn trees|arvores desenhadas|arbres dessines"),
    ("cubos", r"cubos por valor|cubos segun|value cubes|cubes by value|cubos por|cubes par valeur"),
    ("generalizar", r"generaliza\w* al vuelo|generali[sz]e on the fly"),
    ("velo", r"desvanec\w+ (?:el exterior|lo de afuera|todo lo de afuera|alrededor)|velo (?:exterior|alrededor)|fade (?:the )?(?:outside|surroundings)|esmaec\w+ o exterior|estompe\w* l'exterieur"),
)
_RECIPES = [(k, re.compile(r"\b(?:%s)(?![a-z0-9])" % rx)) for k, rx in RECIPES]
_WORD = re.compile(r"\b(?:efectos?|recetas?|estilos?|simbolos?|simbologia|effects?|recipes?|styles?|symbols?|symbology|efeitos?|receitas?|effets?|recettes?)\b")
_APPLY = re.compile(r"\b(?:aplic\w+|pon\w*|ponle|dale|da|dar|usa\w*|haz\w*|dibuj\w+|pint\w+|convier\w+|muestr\w+|quiero|que (?:se vea|parezca|luzca)|cambi\w+|apply|give|make|use|draw|show|turn|put|"
                    r"aplique|coloque|use|faca|desenhe|mostre|appliqu\w+|mets|mettre|donne\w*|utilise\w*|dessine\w*|fais)\b")
_ACTIVE = re.compile(r"\b(?:(?:est[ae]|la|mi) capa(?: activa| actual| seleccionada)?|(?:this|the (?:active|current|selected)|my) layer|(?:esta|a) camada(?: ativa| atual)?|(?:cette|la) couche(?: active)?)\b")
_FINISHED = re.compile(r"\b(?:layouts?|composici?on|hoja|lamina|poster|atlas|dashboards?|video|gif|leyenda|legend|titulo|title|que es|what is|como (?:se )?hac\w+|how (?:do|to))\b")
_MAP = re.compile(r"\b(?:un|el|mi|este|a|the|my|this|um|o|meu|une|la|ma|cette)? ?(?:mapa|map|carte)\b")

RELIEF = (("grafito", r"grafito|graphite|grafite"), ("cromatico", r"cromatic[oa]|chromatic|chromatique|tres luces|three lights"),
          ("ambiental", r"ambiental|ambient(?:e| occlusion)?|ambiant"), ("bruma", r"brumas?|niebla|neblina|mist|fog|nevoa|brume|brouillard"),
          ("guijarros", r"guijarros|pebbles?|seixos|galets"), ("achurado", r"achurado(?: por orientacion)?|hachures?|hachuras?"),
          ("terrazas", r"(?:terrazas|terraces|terracos|terrasses)\b.{0,20}\b(?:falso 3 ?d|fake 3 ?d|faux 3 ?d|2\.5 ?d|en el mapa|on the map|no mapa|sur la carte)|falso 3 ?d|fake 3 ?d|faux 3 ?d"),
          ("tanaka", r"tanaka|(?:curvas|contours|courbes)(?: de nivel| de niveau)? (?:iluminadas|eclairees)|illuminated contours"),
          ("oblicuo", r"oblicu[oa]|oblique|plan oblique"))
_RELIEF = [(k, re.compile(r"\b(?:%s)\b" % rx)) for k, rx in RELIEF]
_SHADE = re.compile(r"\b(?:sombreado\w*|sombras|relieve|hillshad\w*|shad(?:ed|ing)|relief|relevo|ombrage|estompage|sombreamento|vista|view|vue|valles?|valleys?|vales|vallees|curvas|contours|courbes|tanaka|terrazas|terraces|terracos|terrasses|falso|fake|faux)\b")
_MAKE = re.compile(r"\b(?:haz\w*|hacer|crea\w*|genera\w*|calcula\w*|quiero|necesito|pon\w*|agrega\w*|dale|aplica\w*|make|create|build|generate|add|give|apply|i want|faca|crie|gere|adicione|aplique|"
                   r"fais|cree\w*|genere\w*|ajoute\w*|applique\w*)\b")
_STEP = re.compile(r"\b(?:cada|every|a cada|tous les) (\d+(?:[.,]\d+)?) ?(?:m|metros|meters|metres)\b")

_EXPORT = re.compile(r"\b(?:guard\w*|export\w*|salv\w*|save|pas[ae]\w*|lleva\w*|manda\w*|send|convier\w*|enregistr\w*|envoi\w*|crea\w*|haz)\b")
_STYLE = re.compile(r"\b(?:estilos?|simbologia|colores|styles?|symbology|symbologie|cores|couleurs)\b")
_ARCGIS = re.compile(r"\.lyrx\b|\blyrx\b|\barc ?gis(?: pro)?\b")
_FROM = re.compile(r"\b(?:de|desde|from|depuis) (?:el |un |the |a |my |mi )?(?:archivo |file |proyecto |project )?(?:de )?(?:arc ?gis|\S+\.lyrx)\b")
_BIG = re.compile(r"\b(?:mas grandes?|mas grues[oa]s?|mas anch[oa]s?|al doble|doble|bigger|larger|thicker|double|maior|mais grosso|plus grand|plus epais)\b")


def _layer(n, context, kinds=("point", "line", "polygon")):
    """(la capa nombrada o None, ¿habla de la activa?)"""
    named = [l for l in _named(n, _layers(context, *kinds)) if normalize(l["name"]) in n]
    return (named[0] if len(named) == 1 else None), bool(_ACTIVE.search(n)) and not named


def _without(n, layer):
    return n.replace(normalize(layer["name"]), " ") if layer else n


def _color(n):
    singular = re.sub(r"\b(\w{3,}?)(?:as|os|a)\b", r"\1o", n) + " " + re.sub(r"\b(\w{3,}?)(?:es|s)\b", r"\1", n)      # «rojas» → rojo, «azules» → azul
    found = [c for c in COLORS if re.search(r"\b%s\b" % re.escape(c), n)] or [c for c in COLORS if re.search(r"\b%s\b" % re.escape(c), singular)]
    m = re.search(r"#(?:[0-9a-f]{6}|[0-9a-f]{3})\b", n)
    return m.group(0) if m else max(found, key=len) if found else None


def _export(n, context):
    if not (_ARCGIS.search(n) and _EXPORT.search(n) and _STYLE.search(n)) or _FROM.search(n):
        return None
    layer, active = _layer(n, context, ("point", "line", "polygon", "raster"))
    if layer is None and not active:
        return "ask_info", {"message": "¿De qué capa guardo la simbología para ArcGIS Pro?"}
    return _plan("Guardo la simbología de %s para ArcGIS Pro." % ("«%s»" % layer["name"] if layer else "la capa activa"),
                 [{"tool": "export_arcgis_style", "args": {"layer": layer["id"] if layer else "activa"}}])


_GALLERY = re.compile(r"\b(?:galeria|gallery|galerie|catalogo|biblioteca|simbolos?|symbols?|symboles?|esquemas? de colou?r(?:es)?|esquemas?|rampas?|colou?r (?:ramps?|schemes?)|"
                      r"rampes?|degradados?)\b")
_RAMP = re.compile(r"\b(?:esquemas?|rampas?|ramps?|schemes?|rampes?|degradados?)\b")
_BRING = re.compile(r"\b(?:trae\w*|importa\w*|carga\w*|actualiza\w*|agrega\w*|instala\w*|usa\w*|quiero|bring|import|load|update|get|add|traga|traz\w*|importe\w*|apporte\w*|"
                    r"charge\w*)\b")
# lo que se busca: entre comillas o después de «símbolo de», «rampa»; antes de «de (la galería de) ArcGIS»
_WANTED = (re.compile(r"[«\"“]([^»\"”]{2,60})[»\"”]"),
           re.compile(r"\b(?:simbolo|esquema de colou?r(?:es)?|esquema|rampa(?: de colou?r(?:es)?)?|degradado|simbolo) (?:de(?:l)? (?:un |una |la )?|llamad[oa] )?"
                      r"(?P<w>(?!arc ?gis|la galeria)[a-z0-9][a-z0-9 \-()]*?)(?= (?:de|del|con|en|a) (?:la |el |mi )?(?:galeria|arc ?gis|capa)|$| a \w| de arc)"),
           re.compile(r"\b(?:the )?(?P<w>[a-z0-9][a-z0-9 \-]*?) (?:symbol|ramp|colou?r (?:ramp|scheme))\b"),
           re.compile(r"\b(?:simbolo|rampa|symbole|rampe) (?:de |da |do |du )?(?P<w>[a-z0-9][a-z0-9 \-]*?)(?= (?:do|da|de) (?:galeria|galerie|arc ?gis))"))


def _gallery(text, n, context):
    """«trae la galería de ArcGIS Pro», «ponle a Escuelas el símbolo de hospital de ArcGIS», «usa la rampa Elevation de ArcGIS en el MDE»."""
    if not (_ARCGIS.search(n) and _GALLERY.search(n)) or re.search(r"\.lyrx\b|\.stylx\b|\.aprx\b|\bcomo en\b|\blike in\b", text.lower()):
        return None
    layer, active = _layer(n, context, ("point", "line", "polygon", "raster"))
    rest = re.sub(r"\s+", " ", _without(n, layer)).strip()
    ramp = bool(_RAMP.search(rest))
    if layer is None and ramp:
        layer = _dem(n, context) if re.search(r"\b(?:mde|dem|cem|mdt|mnt)\b", n) else None
    quoted = [q for q in _WANTED[0].findall(text) if not layer or normalize(q) != normalize(layer["name"])]
    wanted = quoted[0] if quoted else None
    if wanted is None and (layer or active):
        for rx in _WANTED[1:]:
            m = rx.search(rest)
            if m and m.group("w").split()[-1] not in ("a", "the", "de", "la"):
                wanted = re.sub(r"^(?:(?:give|use|put|apply|set|the|a|an|usa|pon|ponle|aplica|to|with|my) )+", "", m.group("w").strip())
                break
    if wanted and (layer or active):
        args = {"layer": layer["id"] if layer else "activa", "name": wanted.strip()}
        if ramp or layer and layer["kind"] == "raster":
            args["kind"] = "ramp"
        return _plan("Busco «%s» en la galería de ArcGIS Pro." % args["name"], [{"tool": "use_arcgis_gallery", "args": args}])
    if _BRING.search(rest) and re.search(r"\b(?:galeria|gallery|galerie|simbolos|symbols|symboles|catalogo|biblioteca)\b", rest):
        return _plan("Traigo la galería de símbolos de tu ArcGIS Pro.", [{"tool": "use_arcgis_gallery", "args": {}}])
    return None


def _relief(n, context):
    dem = _dem(n, context)
    rest = _without(n, dem)
    style = next((k for k, rx in _RELIEF if rx.search(rest)), None)
    if style is None or not _MAKE.search(rest) or not _SHADE.search(rest):
        return None
    vector, _active = _layer(n, context)
    if vector is not None and not (style == "tanaka" and vector["kind"] == "line"):
        return None                          # «achurado a la capa Curvas» es una receta de símbolo
    if dem is None:
        return "ask_info", {"message": "¿Con qué modelo de elevación? Carga un MDE o pídeme «descarga el MDE de…»."}
    args = {"dem": dem["id"], "style": style}
    m = _STEP.search(rest)
    if m and style in ("terrazas", "tanaka"):
        args["interval"] = float(m.group(1).replace(",", "."))
    name = {"grafito": "un sombreado grafito", "cromatico": "un sombreado cromático", "ambiental": "un sombreado ambiental", "bruma": "bruma en los valles",
            "guijarros": "un relieve de guijarros", "achurado": "un achurado por orientación", "terrazas": "terrazas con falso 3D", "tanaka": "curvas de nivel iluminadas", "oblicuo": "un relieve oblicuo"}[style]
    return _plan("Hago %s con «%s»." % (name, dem["name"]), [{"tool": "terrain_style", "args": args}])


def _recipe(n, context):
    layer, active = _layer(n, context)
    if layer is None and not active:
        return None
    rest = _without(n, layer)
    recipe = next((k for k, rx in _RECIPES if rx.search(rest)), None)
    if recipe is None or not (_APPLY.search(rest) or _WORD.search(rest)):
        return None
    if recipe != "banda" and _MAP.search(rest) and recipe != "iluminar":
        return None                          # un mapa terminado
    args = {"layer": layer["id"] if layer else "activa", "recipe": recipe}
    color = _color(rest)
    if color:
        args["color"] = color
    if _BIG.search(rest):
        args["size"] = 2
    if recipe in ("tanaka", "cubos") and layer:
        from ..core.gis_knowledge import context_fields
        fields = [f for f, _t in context_fields(context).get(layer["id"]) or () if re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(f)), rest)]
        if fields:
            args["field"] = max(fields, key=len)
    return _plan("Aplico el efecto a %s." % ("«%s»" % layer["name"] if layer else "la capa activa"), [{"tool": "apply_symbol_recipe", "args": args}])


def _panel(n, context):
    if not PANEL.search(n) or not (_OPEN.search(n) or len(n.split()) <= 4):
        return None
    layer, _active = _layer(n, context, ("point", "line", "polygon", "raster"))
    rest = PANEL.sub(" ", _without(n, layer))
    args = {"layer": layer["id"]} if layer else {}
    tab = next((k for k, rx in _TABS if re.search(r"\b(?:%s)\b" % rx, rest)), None)
    if tab:
        args["tab"] = tab
    return _plan("Abro Simbología avanzada%s." % (" con «%s»" % layer["name"] if layer else ""), [{"tool": "open_symbology", "args": args}])


def symbology_intent(text, n, context=None):
    n = re.sub(r"\s+", " ", re.sub(r"[¿¡?!«»\"“”]", " ", n)).strip(" .")
    if _FINISHED.search(n):
        return None
    from .art_rules import drawn_map
    if drawn_map(text, n):                   # «haz un mapa con curvas iluminadas»: un mapa terminado, lo hace design_map
        return _panel(n, context) or _export(n, context) or _gallery(text, n, context)
    return _panel(n, context) or _export(n, context) or _gallery(text, n, context) or _relief(n, context) or _recipe(n, context)


_SAY = {"luciernaga": "luciernaga", "destello": "destello", "orbe": "esfera de vidrio", "sombra": "limite con sombra", "borde": "linea con borde",
        "rio": "rio que se ensancha", "cometa": "cometa", "iluminar": "iluminar el mapa base", "achurado": "achurado", "tanaka": "tanaka",
        "costa": "lineas de agua", "punteado": "punteado costero", "acuarela": "acuarela", "papel": "papel recortado", "banda": "banda interior",
        "humo": "humo", "oleaje": "oleaje", "madera": "grabado en madera", "cruz": "punto de cruz", "rayado": "rayado con sombra",
        "generalizar": "generalizar al vuelo", "montanas": "montanas a pluma", "cerros": "cerros a pluma", "arboles": "arboles a pluma",
        "cubos": "cubos por valor", "despegado": "borde despegado", "velo": "desvanecer el exterior"}


def to_spanish_phrase(text, context=None):
    """en/pt/fr → la misma petición como la escriben las reglas."""
    found = symbology_intent(text, normalize(text), context)
    if not found or found[0] != "plan":
        return "guarda la simbologia para arcgis pro" if found and "ArcGIS" in found[1]["message"] else None
    step = found[1]["steps"][0]
    a, names = step["args"], {l["id"]: l["name"] for l in _layers(context)}
    which = lambda key: "la capa activa" if a.get(key) == "activa" else "la capa «%s»" % names.get(a.get(key), a.get(key))  # noqa: E731
    if step["tool"] == "open_symbology":
        return "abre la simbologia avanzada%s%s" % (" de " + which("layer") if a.get("layer") else "", " en %s" % a["tab"] if a.get("tab") else "")
    if step["tool"] == "export_arcgis_style":
        return "guarda la simbologia de %s para arcgis pro" % which("layer")
    if step["tool"] == "use_arcgis_gallery":
        if not a.get("name"):
            return "trae la galeria de simbolos de arcgis pro"
        return "pon a %s %s «%s» de la galeria de arcgis pro" % (which("layer"), "la rampa" if a.get("kind") == "ramp" else "el simbolo", a["name"])
    if step["tool"] == "terrain_style":
        what = {"bruma": "relieve con bruma", "terrazas": "terrazas con falso 3d", "tanaka": "curvas iluminadas"}.get(a["style"], "sombreado " + a["style"])
        return "haz un %s con la capa «%s»%s" % (what, names.get(a["dem"], a["dem"]), " cada %g m" % a["interval"] if a.get("interval") else "")
    return "aplica el efecto %s a %s%s%s%s" % (_SAY[a["recipe"]], which("layer"), " de color %s" % a["color"] if a.get("color") else "",
                                              " mas grande" if a.get("size") else "", " con el campo %s" % a["field"] if a.get("field") else "")
