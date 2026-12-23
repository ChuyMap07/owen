"""«Muéstrame el Cerro de la Silla en 3D» → view_3d; «guárdalo para imprimir en 3D» → export_3d; «haz terrazas cada 100 m en la escena» →
relief_3d; «levanta Casas con el campo pisos en 3D» → style_3d. Con una escena abierta también «ahora desde el norte» o «más relieve»."""
import re

from ..core import scene3d as S
from ..core.gis_knowledge import concept_field, context_fields
from ..core.text import normalize
from .course_layers import _layers, _named, _plan
from .site_rules import _original

_3D = re.compile(r"\b3 ?-?d\b|\btres dimensiones\b|\btridimensional\w*|\btercera dimension\b|\bthree dimensions\b|\btres dimensoes\b|\btrois dimensions\b|\btridimensionnel\w*")
_MODEL = re.compile(r"\b(?:stl|glb|blender)\b|\b(?:maqueta|impresora 3|imprimi\w* en 3|3 ?-?d print\w*|print\w* in 3|imprimante 3|impressora 3)")
_SCENE = re.compile(r"\b(?:escenas?|scenes?|cenas?)\b")
_OTHER = re.compile(
    r"\bcivil 3 ?d\b|\b(?:dxf|dwg|dgn)\b|\.(?:dwg|dxf|dgn|shp|gpkg|las|laz)\b|\b(?:que es|que son|what is|what are|o que e|qu'est-ce|explica\w*|diferencia|difference|graficas?|grafico|barras|"
    r"charts?|pastel|pie|perfil|profile|layout|video|gif|animacion|animation|polilinea|polyline|nube de puntos|point cloud|globo|globe|borra\w*|elimina\w*|delete|remove (?:the )?layer|cierra\w*|close)\b")
_WALLS = r"(?:paredes|pared|muros? (?:de |en )?(?:los )?bordes?|walls?|paredes laterais|murs?|parois?)"
_HOUSES = r"(?:edificios|construcciones|casas|buildings|houses|predios|edificacoes|batiments|immeubles)"
_WITH = r"(?:con|with|com|avec|pon\w*|agrega\w*|muestra\w*|add|show|coloca\w*|ajoute\w*|remets|devuelve\w*)"
_WITHOUT = r"(?:sin|without|sem|sans|no|quita\w*|oculta\w*|remove|hide|tira\w*|remova|retire\w*|enleve\w*)"
_ART = r"(?: (?:las|los|la|el|the|as|os|les|des|de|mas|su|sus|its))*"
_RELIEF = r"(?:relieve|exageracion(?: vertical)?|escala vertical|relief|exaggeration|vertical (?:scale|exaggeration)|relevo|exagero|exageration)"
_FROM = re.compile(r"(?:,? ?\b(?:y |and |e |et )?(?:vist[oa]|mira\w*|ver(?:lo|la)?|viewed|seen|look\w*|vu(?:e|es)?|olhando|gira\w*|rota\w*|turn it|view|vista)(?: (?:it|lo|la|the scene|la escena))?)?,? ?"
                   r"\b(?:desde|from|depuis|a partir de|hacia|du|do|de|del|al|au|ao|to)(?: (?:el|la|the|le|o|du)\b)* (?:l')?(?:lado )?"
                   r"(?P<s>arriba|above|the top|top|cima|(?:en )?haut|nor(?:te|oeste|este|th(?:-? ?(?:east|west))?|d(?:este|oeste|-? ?(?:est|ouest))?)|"
                   r"su(?:r(?:este|oeste)?|l|d(?:este|oeste|-? ?(?:est|ouest))?)|south(?:-? ?(?:east|west))?|este|leste|oriente|east|est|oeste|poniente|west|ouest)\b(?! de\b| del\b| of\b)")
_TOP = re.compile(r"\b(?:vista (?:cenital|de planta|superior)|top view|vue de dessus|de cima)\b")
_TIMES = re.compile(r"(?:,? ?\b(?:con|with|com|avec|y|and|e|et)\b)?(?: (?:el|la|the|o|le|un|una|a))? ?(?:%s (?:(?:vertical|a|al|en|de|to|by|at|par|of) )*(?:x|×)? ?(\d+(?:[.,]\d+)?)(?: ?(?:x|veces|times|vezes|fois))?|"
                    r"(?:x|×) ?(\d+(?:[.,]\d+)?)(?: de)?(?: %s)?|(\d+(?:[.,]\d+)?) ?(?:x|veces|times|vezes|fois)(?: (?:mas |more |de |the |el )*%s)?|exagera\w* (?:el relieve )?(\d+(?:[.,]\d+)?)(?: veces)?)(?=$|[\s,.])" % (_RELIEF, _RELIEF, _RELIEF))
_MORE = re.compile(r"\b(?:mas|more|mais|plus de|sube\w*|aumenta\w*|increase|augmente\w*|exagera\w*)(?: (?:el|la|the|o|le|al|un poco|de|a bit))* (?:%s|alto|exagerado|pronounced|marcado)\b" % _RELIEF)
_LESS = re.compile(r"\b(?:menos|less|moins de|baja\w*|reduce\w*|reduz\w*|reduis\w*|disminuye\w*)(?: (?:el|la|the|o|le|al|un poco|de|a bit))* (?:%s|exagerado|marcado)\b" % _RELIEF)
_TERRACES = re.compile(r"\b(?:terrazas|terraces|terracos|terrasses|capas apiladas|stacked layers|camadas empilhadas|couches empilees|maqueta (?:de|por|en) (?:capas|cartones|niveles)|escalon\w*)\b")
_CONTOURS = re.compile(r"\b(?:curvas(?: de nivel)?|contours?(?: lines)?|courbes(?: de niveau)?)\b")
_THICK = re.compile(r"\b(?:con volumen|con grosor|gruesas|en relieve|with volume|thick|raised|com volume|grossas|avec (?:du )?volume|epaisses)\b")
_STEP = re.compile(r"\b(?:cada|every|a cada|tous les|de|con intervalo de|at|each) (\d+(?:[.,]\d+)?) ?(?:m|metros|meters|metres)\b")
_RAISE = re.compile(r"\b(?:levanta\w*|extru\w*|eleva(?:r|me|la)?\b|raise|elevate|sube\w*|leva(?:r|me)?|eleve\w*|souleve\w*|dale altura|da(?:le)? volumen|ponle altura|give\w* height)\b")
_FLAT = re.compile(r"\b(?:plan[ao]s?|aplana\w*|flat(?:ten)?|a plat|sin altura|sem altura|sans hauteur|without height)\b")
_FORMS = (("esfera", r"esferas?|bolas?|spheres?|balls?|boules?"), ("cilindro", r"cilindros?|cylinders?|cylindres?|columnas?|columns?"), ("cono", r"conos?|cones?"),
          ("cubo", r"cubos?|cubes?|cajas?|box(?:es)?"), ("toro", r"toros|donas?|torus"), ("muro", r"muros?|bardas?|walls?|murs?|paredes?"),
          ("tubo", r"tubos?|tuberias?|tubes?|pipes?|tuyaux"), ("franja", r"franjas?|cintas?|strips?|faixas?|bandes?"))
_AGAIN = re.compile(r"^(?:y |and |e |et |ahora |now |agora |maintenant |pero |but )*(?:do|du|desde|from|depuis|vist|mir|ver|look|gir|rot|olh|mas |more|mais|menos|less|plus|moins|sin|con|with|sem|com|sans|avec|"
                    r"quit|pon|remove|add|hide|ocult|x ?\d|\d|relieve|relief|relevo|sub|baj|aumen|increas|reduc|exag|augm|reduz|reduis|tir|enlev|vista|vue|top|view|turn)")
_VERB = (r"(?:como (?:se (?:ve|veria|mira)|luce)|se ve|muestra(?:me|le|n|nos)?|mostrar(?:me|nos)?|deja(?:r|me|la|lo)?|deix[ea]|leave|laisse|cambia(?:r|me)?|change|actualiza(?:r)?|what does|how does|ensena(?:me|nos)?|ver|veo|verl[oa]s?|quiero(?: ver)?|quisiera(?: ver)?|necesito|me gustaria ver|puedes|podrias|dame|abre(?:me)?|abrir|haz(?:me|le)?|hacer|crea(?:r|me)?|genera(?:r|me)?|"
         r"pon(?:me|er|lo|la)?|arma(?:me)?|construye(?:me)?|dibuja(?:me)?|visualiza(?:r|me)?|modela(?:r|me)?|levanta(?:me)?|guarda(?:r|me|lo|la)?|exporta(?:r|me|lo|la)?|imprim(?:e|ir|irl[oa]|ela|elo)|prepara(?:me)?|lleva(?:me)?|pasa(?:me|r|lo|la)?|"
         r"show(?: me)?|see|view|open|display|make(?: me)?|create|build|generate|render|save(?: it)?|export(?: it)?|print|give me|i want(?: to see)?|i need|can you|could you|put|"
         r"mostr(?:e|a|ar)(?: me)?|me mostre|quero(?: ver)?|abra|faca|faz|crie|gere|salv(?:e|ar)|visualize|montre(?:z)?(?: moi|-moi)?|affiche\w*|ouvre\w*|je veux(?: voir)?|fais|cree\w*|voir|enregistre\w*|exporte\w*)")
_NOUN = (r"(?:(?:vistas?|modelos?|modelador|modelado|maquetas?|escenas?|mapas?|terrenos?|relieve|bloque|diorama|visor|paisaje|models?|views?|scenes?|maps?|terrain|relief|block|modeler|viewer|cenas?|relevo|visao|modele|vue|carte|"
         r"representacion|version|topografia|topography|topographie)\b)")
_FILLER = r"(?:agora|maintenant|una?|el|la|los|las|the|an?|um|uma|o|os|as|le|les|l|me|mi|my|en|in|em|dans|na|no|on|de|del|of|du|da|do|des|para|for|pour|como|as|por favor|please|ahora|now|todo|toda|y|and|e|et|con|que|completo|completa)"
_VIEW = re.compile(r"^(?:(?:est[ae]|ese|esa|actual|this|current|the|la|el|mi|my|cette|ce|ma|mon|meu|minha|vista|mapa|zona|area|lugar|aqui|here|ici|pantalla|view|map|vue|carte|tela|del|de|que (?:tengo|veo)(?: abiert[oa])?|en|on|screen|"
                   r"esto|eso|it|ca|lo|isso|isto|escena|scene|cena|modelo|model|terreno|relieve|terrain|relief|proyecto|project)\b[ ,]*)*$")


def _number(text):
    return float(text.replace(",", "."))


def _take(rx, n):
    """(coincidencia, frase sin ella)"""
    m = re.search(rx, n)
    return m, (n[:m.start()] + " " + n[m.end():] if m else n)


def _options(n):
    """({relieve, vista, paredes, edificios}, frase sin eso)"""
    out = {}
    m, n = _take(_TIMES, n)
    if m:
        out["exaggeration"] = max(1.0, min(10.0, _number(next(g for g in m.groups() if g))))
    m = _TOP.search(n)
    if m:
        out["look_from"], n = "arriba", n[:m.start()] + " " + n[m.end():]
    else:
        m = _FROM.search(n)
        if m:
            out["look_from"], n = S.side_of("arriba" if "haut" in m["s"] else m["s"]), n[:m.start()] + " " + n[m.end():]
    for key, words in (("walls", _WALLS), ("buildings", _HOUSES)):
        for value, verb in ((False, _WITHOUT), (True, _WITH)):
            m, n = _take(r"(?:,? ?\b(?:y|and|e|et|pero|but)\b)? ?\b%s%s %s\b(?: (?:en|de|in|on|of|aux|des|nas|nos)(?: (?:los|the|las))? (?:bordes?|lados|edges?|sides?|bords|bordas))?" % (verb, _ART, words), n)
            if m:
                out[key] = value
                break
    return out, n


def _field(phrase, fields):
    """El campo que se nombra tal cual en la frase."""
    found = [x for x, _t in fields or () if re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(x)), phrase)]
    if found:
        return max(found, key=len)
    return concept_field(fields, "poblacion") if fields and re.search(r"\b(?:poblacion|habitantes|population|populacao|gente)\b", phrase) else None


def _place(text, n):
    """Lo que queda de la frase es el lugar; «» = lo que se ve en el mapa; None = no se entiende."""
    n = _3D.sub(" ", n)
    n = re.sub(r"\b(?:en|in|em|a|para|as|como|on|dans)(?= *(?:$|[,.]))", " ", re.sub(r"\s+", " ", n)).strip(" ,.;:!?")
    before = None
    while before != n:
        before = n
        n = re.sub(r"^(?:%s|%s|%s)(?=$|[\s,])[ ,]*" % (_VERB, _NOUN, _FILLER), "", n) if not _VIEW.match(n) else ""
        n = re.sub(r"[ ,]+(?:en|in|em|de|del|con|y|and|para|for|por favor|please|el|la|a|una?|the|s'il (?:te|vous) plait)$", "", n)
    n = re.sub(r"\s+", " ", n).strip(" ,.;:!?")
    n = re.sub(r"^(?:carta|hoja|sheet|folha|feuille) (?=[a-z]\d\d)", "", n)
    if not n:
        return ""
    if len(n.split()) > 9:
        return None
    return re.sub(r"\s*[|«»\"]\s*", " ", _original(text, n)).strip()


def _model_kind(n):
    if re.search(r"\bstl\b|\bmaqueta\b|impres\w+ 3|imprim\w+|\bprint\w*|imprimante", n):
        return "stl"
    if re.search(r"\b(?:glb|blender|gltf|visor 3 ?d de windows)\b", n):
        return "glb"
    if re.search(r"\b(?:pagina|web|html|page|site|compartir|share|partager|navegador|browser|telefono|phone|celular)\b", n):
        return "pagina"
    return None


_SAVE = re.compile(r"\b(?:guard\w*|export\w*|descarga\w*|manda\w*|comparti\w*|save|share|salv\w*|enregistr\w*|partag\w*|imprim\w*|print\w*|haz\w*|hacer|make|crea\w*|genera\w*|create|quiero|i want|prepara\w*|faca|faz|crie|fais|cree\w*|pas[ae]\w*|convier\w*|convert\w*)\b")


def _relief(text, n, context):
    """Terrazas o curvas con volumen."""
    kind = "terrazas" if _TERRACES.search(n) else "curvas" if _CONTOURS.search(n) and (_THICK.search(n) or _SCENE.search(n) or _3D.search(n)) else None
    if not kind or not (_3D.search(n) or _SCENE.search(n) or S.LAST or kind == "curvas"):
        return None
    if re.search(r"\b(?:cultivo|agricol\w*|marin\w*|fluvial\w*|aluvial\w*|restaurante\w*)\b", n) or _OTHER.search(n):
        return None
    m, rest = _take(_STEP, n)
    args = {"kind": kind}
    if m:
        args["interval"] = _number(m[1])
    rest = (_TERRACES if kind == "terrazas" else _CONTOURS).sub(" ", _THICK.sub(" ", re.sub(r"\bapilad\w*|\bstacked\b|\bempil\w*|\bmaqueta\b", " ", rest)))
    options, rest = _options(rest)
    place = _place(text, rest)
    if place is None:
        return None
    steps = [{"tool": "relief_3d", "args": args}]
    if place or not S.LAST or options:
        first = {**({} if S.LAST and not place else _zone(place, n, context)), **options}
        steps.insert(0, {"tool": "view_3d", "args": first})
    what = "terrazas apiladas" if kind == "terrazas" else "curvas de nivel con volumen"
    return _plan(("Abro la escena 3D y le pongo %s." if len(steps) > 1 else "Pongo %s en la escena 3D.") % what, steps)


def _zone(place, n, context):
    """{area} o {layer}: una capa del proyecto si la frase la nombra."""
    if not place:
        return {"area": "vista del mapa"}
    p = normalize(place)
    bare = re.sub(r"^(?:(?:la |mi |the |my |a |minha |ma )?(?:capa|layer|camada|couche|mde|dem)(?: de| of)? |(?:mi|my|mis) )", "", p).strip("«» ")
    layer = next((l for l in _layers(context) if normalize(l["name"]) in (p, bare)), None)
    if layer is None and bare != p:
        layer = next(iter(_named(p, _layers(context))), None)
    if layer is None:
        return {"area": place}
    return {"layer": layer["id"]} if layer["kind"] == "polygon" and re.search(_HOUSES + r"|manzanas|lotes|blocks", normalize(layer["name"])) else {"area": layer["id"]}


def _style(n, context):
    """Una capa del proyecto que se levanta, se aplana o cambia de forma en la escena."""
    named = _named(n, _layers(context, "point", "line", "polygon"))
    named = [l for l in named if normalize(l["name"]) in n]
    if len(named) != 1 or not (_3D.search(n) or _SCENE.search(n) or S.LAST or re.search(r"\bextru", n)):
        return None
    layer = named[0]
    rest = n.replace(normalize(layer["name"]), " ")
    args = {"layer": layer["id"]}
    form = next((k for k, rx in _FORMS if re.search(r"\b(?:como|as|like|en forma de|con|comme|en|with|com|into|forma)(?: (?:un|una|a|an|um|uma|des))? (?:%s)\b" % rx, rest)), None)
    up = _RAISE.search(rest)
    metres = re.search(r"(\d+(?:[.,]\d+)?) ?(?:m|metros|meters|metres)\b", rest)
    if layer["kind"] == "polygon":
        if _FLAT.search(rest) and not up:
            return _plan("Dejo «%s» plana sobre el terreno." % layer["name"], [{"tool": "style_3d", "args": {**args, "enabled": False}}])
        if not up:
            return None
        field = _field(rest, context_fields(context).get(layer["id"]))
        if field:
            args["height"] = field
        elif metres:
            args["height"] = metres[1].replace(",", ".")
        elif re.search(r"\b(?:por|segun|by|con|campo|using|with|com|par|selon) (?:el |la |the |su |its )?(?:campo |field |champ )?\w+", _3D.sub(" ", rest)) and not re.search(_WALLS, rest):
            return None                      # nombra un campo que no se reconoce: que lo decida el modelo
    else:
        fits = ("franja", "muro", "tubo") if layer["kind"] == "line" else ("esfera", "cilindro", "cono", "cubo", "toro")
        if form not in fits:
            if not _FLAT.search(rest):
                return None
            return _plan("Dejo «%s» plana sobre el terreno." % layer["name"], [{"tool": "style_3d", "args": {**args, "enabled": False}}])
        args["form"] = form
        if metres:
            args["size"] = _number(metres[1])
    if not S.LAST and layer["kind"] == "polygon":     # todavía no hay escena: se abre alrededor de esa capa
        options, _r = _options(rest)
        options.pop("buildings", None)
        return _plan("Abro «%s» en 3D con su altura." % layer["name"], [{"tool": "view_3d", "args": {**args, **options}}])
    steps = [{"tool": "style_3d", "args": args}]
    if not S.LAST:
        steps.append({"tool": "view_3d", "args": {"area": layer["id"]}})
    return _plan("Cambio cómo se ve «%s» en 3D." % layer["name"], steps)


def scene3d_intent(text, n, context=None):
    n = re.sub(r"\s+", " ", n.replace("¿", "").replace("¡", "").replace("’", "'").replace("montre-moi", "montre moi")).strip(" ?!.")
    said = _3D.search(n)
    if _OTHER.search(n) and not re.search(r"\bgraph|\bprofile viewer", n):
        return None
    if not (said or _SCENE.search(n) or S.LAST or _MODEL.search(n) or _TERRACES.search(n) or _THICK.search(n) or re.search(r"\bextru", n)):
        return None
    found = _style(n, context) or _relief(text, n, context)
    if found:
        return found
    # ---- guardar el modelo
    kind = _model_kind(n)
    if kind and _SAVE.search(n) and (said or _MODEL.search(n) or _SCENE.search(n)):
        options, rest = _options(n)
        args = {"format": kind}
        size, rest = _take(r"\b(?:de|of|at|a) (\d+(?:[.,]\d+)?) ?(cm|mm|centimetros|milimetros|centimeters)\b(?: (?:de lado|de largo|wide|por lado))?", rest)
        if size:
            args["size_mm"] = _number(size[1]) * (10 if size[2].startswith("c") else 1)
        rest = re.sub(r"\b(?:stl|glb|gltf|blender|html|pagina(?: web)?|p[aá]gina|page web|web ?page|web(?:site)?|archivo|file|formato?|format|"
                      r"(?:impresora|impressora|imprimante|printer|printing|impresion|print|imprimir(?:l[oa])?)|para (?:compartir\w*|imprimir\w*)|to (?:share|print)|a (?:mi |my )?(?:telefono|celular)|maquetas?)\b", " ", _3D.sub(" ", rest))
        place = _place(text, rest)
        if place is None:
            return None
        if place or not S.LAST:
            args.update(_zone(place, n, context))
        args.update(options)
        name = {"stl": "para impresora 3D (STL)", "glb": "para Blender (GLB)", "pagina": "como página web"}[kind]
        return _plan("Guardo el modelo 3D %s." % name, [{"tool": "export_3d", "args": args}])
    options, rest = _options(n)
    # ---- cambios a la escena que ya está abierta
    if S.LAST and (not said or _SCENE.search(n) or _AGAIN.search(n)):
        if "exaggeration" not in options and (_MORE.search(n) or _LESS.search(n)):
            now = float(S.LAST.get("exaggeration") or 1)
            options["exaggeration"] = min(10.0, now + (2 if now >= 3 else 1)) if _MORE.search(n) else max(1.0, now - (2 if now > 3 else 1))
            rest = _LESS.sub(" ", _MORE.sub(" ", rest))
        left = _place(text, re.sub(r"\b(?:un poco|tantito|a bit|a little|um pouco|un peu|ahi|otra vez|again|mejor)\b", " ", rest))
        if options and left == "" and (_AGAIN.search(n) or _SCENE.search(n)):
            return _plan("Cambio la escena 3D.", [{"tool": "view_3d", "args": options}])
    if not said:
        return None
    place = _place(text, rest)
    if place is None:
        return None
    zone = _zone(place, n, context)
    said = "lo que se ve en el mapa" if not place else "«%s»" % place
    return _plan("Abro %s en 3D. Consigo el terreno si hace falta." % said, [{"tool": "view_3d", "args": {**zone, **options}}])


def to_spanish_phrase(text, context=None):
    """en/pt/fr → la misma petición como la escriben las reglas."""
    found = scene3d_intent(text, normalize(text), context)
    if not found:
        return None
    names = {l["id"]: l["name"] for l in _layers(context)}
    steps = found[1]["steps"]
    step = steps[-1]
    a = step["args"]
    first = steps[0]["args"] if len(steps) > 1 else a
    where = first.get("area") or first.get("layer")
    place = "" if not where else " " + ("este mapa" if where == "vista del mapa" else "la capa «%s»" % names[where] if where in names else where)
    tail = ""
    if first.get("exaggeration"):
        tail += " con relieve x%g" % first["exaggeration"]
    if first.get("look_from"):
        tail += " desde " + ("arriba" if first["look_from"] == "arriba" else "el " + first["look_from"])
    for key, word in (("walls", "paredes"), ("buildings", "edificios")):
        if key in first:
            tail += (" con " if first[key] else " sin ") + word
    if step["tool"] == "relief_3d":
        return "haz %s en la escena 3d%s%s%s" % ("terrazas apiladas" if a["kind"] == "terrazas" else "curvas de nivel con volumen",
                                                 " cada %g m" % a["interval"] if a.get("interval") else "", " de" + place if place else "", tail)
    if step["tool"] == "export_3d":
        return "guarda el modelo 3d%s %s%s%s" % (" de" + place if place else "", {"stl": "para impresora 3d", "glb": "para blender", "pagina": "como pagina web"}[a["format"]],
                                                " de %g mm" % a["size_mm"] if a.get("size_mm") else "", tail)
    if steps[0]["tool"] == "style_3d" or a.get("height"):
        s = steps[0]["args"]
        name = names.get(s["layer"], s["layer"])
        if s.get("enabled") is False:
            return "deja plana la capa «%s» en la escena 3d" % name
        if s.get("form"):
            return "pon la capa «%s» como %s%s en 3d" % (name, s["form"], " de %g m" % s["size"] if s.get("size") else "")
        h = str(s.get("height", ""))
        return "levanta la capa «%s»%s en 3d%s" % (name, "" if not h else " %s m" % h if re.fullmatch(r"[\d.]+", h) else " con el campo %s" % h, tail)
    if not where:
        return "ahora la escena" + tail
    return "muestrame%s en 3d%s" % (place, tail)
