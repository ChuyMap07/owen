"""Archivos de CAD y de ArcGIS dichos como se dicen (2.51.0): «abre el plano lotes.dwg», «qué trae catastro.gdb», «sólo la capa
PREDIOS del dxf», «aplica el estilo uso.lyrx a parcelas», «convierte los contornos cerrados del plano en polígonos».

La señal es el nombre del archivo (o una capa que ya salió de un plano), así que casi no dependen del idioma: los verbos están
en es/en/pt/fr. `to_spanish_phrase` devuelve la forma que entienden estas mismas reglas."""

import re

from ..core.text import normalize

CAD = ("dwg", "dxf", "dgn")
GIS = ("gdb.zip", "gdb", "lyrx", "mapx", "aprx", "pagx", "mpkx", "lpkx", "ppkx", "aptx", "mpk", "lpk", "ppk", "mdb", "geodatabase",
       "mxd", "lyr", "sde", "stylx", "vtpk", "mmpk")
_EXT = "|".join(sorted((e.replace(".", r"\.") for e in CAD + GIS), key=len, reverse=True))
_QUOTED = re.compile(r"[\"«“']([^\"»”'\n]+?\.(?:%s)(?:[\\/][^\"»”'\n]*)?)[\\/]?[\"»”']" % _EXT, re.I)
_FULL = re.compile(r"((?:[A-Za-z]:[\\/]|[\\/]{2}|~?/)[^\n\"«»<>|?*]*?\.(?:%s))(?![\w.])[\\/]?" % _EXT, re.I)
_BARE = re.compile(r"(?<![\w\\/.\-])([\w\-()]+(?:\.[\w\-()]+)*\.(?:%s))(?![\w])" % _EXT, re.I)

_INSPECT = re.compile(
    r"\b(?:que (?:trae|tiene|contiene|hay|capas|mapas|version|datos)|cuales? capas|cuantas capas|revisa|inspecciona|lista(?:me)?|dime que|"
    r"describe|analiza|de que version|en que (?:version|coordenadas|sistema)|what(?:'s| is| are|s)?|which|list|inspect|check|describe|o que|"
    r"quais|liste|verifique|qu'est|que contient|quelles|inspecte)\b")
_OPEN = re.compile(r"\b(?:abre\w*|abrir|carga\w*|cargar|agrega\w*|anade\w*|importa\w*|mete\w*|pon\w*|trae(?:me)?|lee\w*|muestra\w*|open|load|add|import|"
                   r"read|show|abra|carregue|adicione|importe|leia|ouvre|ouvrir|charge\w*|ajoute\w*)\b")
_STYLE = re.compile(r"\b(?:estilo|simbologia|simbolos?|colores|style|symbology|estilos?|simbologie|symbologie|cores)\b")
_APPLY = re.compile(r"\b(?:aplica\w*|usa\w*|pon\w*|dale|ponle|copia\w*|pasa\w*|apply|use|put|copy|aplique|use|coloque|applique\w*|utilise\w*|mets)\b")
_SPLIT = re.compile(r"\b(?:separ\w+|divid\w+|una capa por cada|cada capa (?:aparte|por separado|en su)|por capas|split|separate\w*|one layer per|"
                    r"each layer|separe|por camadas?|une couche par|par calque|par couche|desglos\w+)\b")
_CLOSED = re.compile(r"\b(?:(?:contornos?|polilineas?|lineas?|figuras?) cerrad[oa]s?|closed (?:lines|polylines|outlines|shapes)|"
                     r"(?:contornos|polilinhas|linhas) fechad[oa]s|(?:contours|polylignes|lignes) fermee?s)\b")
_TO_POLY = re.compile(r"\b(?:en|a|como|to|into|as|em|para|en) (?:poligonos|polygons|polygones)\b")
_GPKG = re.compile(r"\b(?:geopackage|gpkg|editable|para editar(?:la|las|lo)?)\b")
_READER = re.compile(r"\b(?:instala\w*|descarga\w*|baja\w*|install|download|instale|baixe|installe\w*|telecharge\w*)\b.{0,30}\b(?:lector|reader|"
                     r"leitor|lecteur|libredwg)\b.{0,20}\b(?:dwg|autocad|cad|planos)\b|\b(?:instala\w*|install)\b.{0,12}\blibredwg\b|"
                     r"\b(?:install|download|get)\b.{0,12}\b(?:dwg|cad|autocad) reader\b")
_ASK = re.compile(r"\b(?:planos?|dibujos?|archivos?|drawings?|files?|desenhos?|arquivos?|dessins?|fichiers?|proyectos?|projects?|projetos?|projets?|geodatabases?|"
                  r"capas?|layers?)\b"
                  r".{0,30}\b(?:autocad|cad|dwg|dxf|dgn|microstation|arcgis|arcgis pro|esri|gdb|lyrx|aprx)\b|\b(?:un|mi|una|a|my|um|meu|mon) "
                  r"(?:dwg|dxf|dgn|gdb|aprx|lyrx|mpkx|lpkx)\b")
_CAN = re.compile(r"\b(?:puedes|puede|sabes|se puede|sirve para|lees|soportas|can you|do you|voce (?:pode|consegue)|consegue|peux-tu|pouvez-vous|"
                  r"sais-tu)\b.{0,40}\b(?:abrir|leer|cargar|importar|open|read|load|import|ler|ouvrir|lire|abres|lees)\b")
# En plural y sin decir cuál («abrir archivos dwg», «read dwg files»), se pregunta si se puede.
_ANY = re.compile(r"^(?:(?:puedes|sabes|can you|do you)\s+)?(?:abrir|leer|cargar|importar|open|read|load|import|ler|ouvrir|lire)\s+"
                  r"(?:(?:los|the|os|les|des)\s+)?(?:archivos|planos|dibujos|files|arquivos|fichiers|dwg|dxf|dgn|gdb|geodatabases)\b(?!.*(?:carpeta|folder|pasta|dossier)).{0,30}$")
_NAMES = re.compile(r"\b(?:s[oó]lo|solamente|[uú]nicamente|only|just|somente|apenas|seulement|uniquement)\s+(?:(?:abre|carga|load|open)\s+)?"
                    r"(?:(?:la|las|los|el|the|as|os|a|o|les|le)\s+)?(?:(?:capas?|layers?|camadas?|couches?|calques?|tablas?|tables?)\s+)?(.+)$", re.I)
_NAMED = re.compile(r"\b(?:las?|the|as?|les?)?\s*(?:capas?|layers?|camadas?|couches?|calques?|tablas?)\s+(.+?)\s+(?:de(?:l|\s+la)?|from|of|in|do|da|du|en)\s*$",
                    re.I)
_MAP = re.compile(r"\b(?:el|the|o|la)\s+(?:mapa|map|carte)\s+[«\"“']?([^«»\"“”']+?)[»\"”']?\s+(?:de(?:l)?|from|of|in|do|du)\b", re.I)
_TAIL = re.compile(r"\s+(?:de(?:l|\s+la)?|from|of|in|en|do|da|du)?\s*(?:(?:the|el|la|o|a|le)\s+)?(?:plano|archivo|proyecto|geodatabase|drawing|file|"
                   r"project|desenho|arquivo|projeto|dessin|fichier|projet|dxf|dwg|dgn|gdb)?\s*$", re.I)
_STOP = {"", "todo", "todas", "todos", "la", "las", "el", "los", "capa", "capas", "layer", "layers", "de", "del", "plano", "archivo"}


def files_in(text):
    """Archivos de CAD o ArcGIS que nombra la petición, sin repetir: [(ruta, extensión, inicio, fin)]."""
    out, taken = [], []
    for rx in (_QUOTED, _FULL, _BARE):
        for m in rx.finditer(text):
            if any(a < m.end() and m.start() < b for a, b in taken):
                continue
            path = m.group(1).strip()
            ext = re.search(r"\.(%s)(?:[\\/]|$)" % _EXT, path, re.I).group(1).lower()
            taken.append((m.start(), m.end()))
            out.append((path, ext, m.start(), m.end()))
    return sorted(out, key=lambda x: x[2])


def crs_in(text):
    """SRC que dice la frase: «UTM 14», «zona 13 norte», «EPSG:6372», «WGS84 grados»."""
    n = normalize(text)
    m = re.search(r"\bepsg\s*[: ]?\s*(\d{4,5})\b", n)
    if m:
        return "EPSG:%s" % m.group(1)
    m = re.search(r"\b(?:utm|zona utm|zone|zona|fuso)\s*(?:zona|zone|fuso)?\s*(\d{1,2})\s*-?\s*(s(?:ur|outh|ul|ud)?|n(?:orte|orth|ord)?|q|r|p)?\b", n)
    if m and 1 <= int(m.group(1)) <= 60 and "utm" in n:
        zone, south = int(m.group(1)), (m.group(2) or "n").startswith("s")
        if re.search(r"\bitrf ?2008\b|\brgna\b|\bmexico\b", n) and 11 <= zone <= 16:
            return "EPSG:%d" % (6366 + zone - 11)
        if re.search(r"\bitrf ?92\b", n) and 11 <= zone <= 16:
            return "EPSG:%d" % (4484 + zone - 11)
        if re.search(r"\bnad ?27\b", n) and 10 <= zone <= 16:
            return "EPSG:%d" % (26700 + zone)
        return "EPSG:%d" % ((32700 if south else 32600) + zone)
    if re.search(r"\bwgs ?84\b|\bgrados\b|\bdegrees\b|\bgraus\b|\bdegres\b", n):
        return "EPSG:4326"
    return None


def _split_names(chunk):
    chunk = _TAIL.sub("", chunk.strip(" .,;:"))
    parts = re.split(r"\s*,\s*|\s+(?:y|e|and|et)\s+", chunk)
    names = [p.strip(" «»\"'“”.,") for p in parts]
    return [p for p in names if normalize(p) not in _STOP][:20]


def _layers_in(text, start, end):
    """Capas que pide la frase; el archivo ya se quitó de `text` (estaba entre start y end)."""
    before, after = text[:start].strip(), text[end:].strip()
    for side in (after, before):
        m = _NAMES.search(re.sub(r"\n.*", "", side))
        if m:
            chunk = re.sub(r"\s+(?:con|en|como|separad|convert|que|with|as|into)\w*\s.*$", "", m.group(1), flags=re.I)
            names = _split_names(chunk)
            if names:
                return names
    m = _NAMED.search(re.sub(r"\s+(?:el\s+|la\s+|the\s+|o\s+|le\s+)?(?:plano|archivo|proyecto|geodatabase|drawing|file|project|desenho|arquivo|projeto|"
                             r"dessin|fichier|projet)?\s*$", "", before))
    if m:
        return _split_names(m.group(1))
    return []


def _plan(message, *steps):
    return "plan", {"message": message, "steps": [{"tool": t, "args": a} for t, a in steps]}


def _cad_layers(context):
    """Capas del proyecto que salieron de un plano: las que hizo Owen («lotes · líneas») o un DXF abierto por QGIS."""
    if not context:
        return []
    return re.findall(r"^- (.+?) \[id=([^\]]+)\]", "\n".join(
        l for l in context.splitlines() if re.search(r" · (?:líneas|polígonos|puntos|bloques|textos) \[id=|SubClasses:String|EntityHandle:String", l)), re.M)


def exchange_intent(text, n, context=None):
    """("plan", …), ("concept", …) o ("ask_info", …); None si la frase no habla de estos archivos."""
    files = files_in(text)
    if _READER.search(n):
        steps = [("install_dwg_reader", {})] + [("open_cad", {"path": f[0]}) for f in files if f[1] in CAD]
        return _plan("Instalo el lector de DWG%s." % (" y abro el plano" if len(steps) > 1 else ""), *steps)
    if not files:
        return _without_file(text, n, context)
    if re.search(r"\b(?:exporta\w*|guarda\w*|convierte\w* (?:la capa|mi capa)|export|save|exporte|salve|enregistre\w*)\b", n) and \
            not _GPKG.search(n) and not _OPEN.search(n):
        return None                      # «exporta la capa a predios.dxf»: es escribir, no leer
    rest = "".join(text[a:b] for a, b in zip([0] + [f[3] for f in files], [f[2] for f in files] + [len(text)]))
    rn = normalize(rest)
    styles = [f for f in files if f[1] in ("lyrx", "mapx", "aprx", "lpkx")]
    if styles and (_STYLE.search(rn) or files[0][1] == "lyrx") and (_APPLY.search(rn) or _STYLE.search(rn)):
        target = _target_layer(rest, rn, context)
        if target:
            return _plan("Pongo en «%s» la simbología de ArcGIS." % target[0], ("apply_arcgis_style", {"layer": target[1], "path": styles[0][0]}))
        if _STYLE.search(rn) and _APPLY.search(rn) and not re.search(r"\b(?:con|with|com|avec) (?:su|sus|its|their|seu|sua|son|sa|ses)\b", rn):
            return "ask_info", {"message": "¿A qué capa del proyecto le pongo el estilo de «%s»?" % _short(styles[0][0])}
    if _INSPECT.search(rn) and not _OPEN.search(re.sub(r"\btrae\b", "", rn)):
        return _plan("Reviso qué trae el archivo.", *[("inspect_file", {"path": f[0]}) for f in files[:4]])
    if not _OPEN.search(rn) and not _SPLIT.search(rn) and not _CLOSED.search(rn) and not _GPKG.search(rn) and not _TO_POLY.search(rn) and \
            normalize(re.sub(r"archivo adjunto:?", "", rn)).strip(" .:;,«»\"'") and not re.search(r"\b(?:solo|only|quiero|necesito|want|need|quero|veux)\b", rn) \
            and "archivo adjunto" not in rn:
        return None                      # se nombra el archivo pero se pide otra cosa: lo decide el modelo
    steps = []
    for path, ext, start, end in files[:10]:
        args = {"path": path}
        names = _layers_in(text, start, end) if len(files) == 1 else []
        if names:
            args["layers"] = names
        if ext in CAD:
            if _SPLIT.search(rn):
                args["split"] = "capas"
            if _CLOSED.search(rn) or _TO_POLY.search(rn):
                args["closed_to_polygons"] = True
            crs = crs_in(rest)
            if crs:
                args["crs"] = crs
            steps.append(("open_cad", args))
        else:
            if _GPKG.search(rn):
                args["as_gpkg"] = True
            m = _MAP.search(text[:start] + " de") if ext in ("aprx", "mpkx", "ppkx") else None
            if m and normalize(m.group(1)) not in _STOP:
                args["map"] = m.group(1).strip()
                args.pop("layers", None)
            steps.append(("open_arcgis", args))
    cad_only = all(s[0] == "open_cad" for s in steps)
    return _plan("Abro %s." % (("el plano" if cad_only else "el archivo de ArcGIS") if len(steps) == 1 else "los %d archivos" % len(steps)), *steps)


def _short(path):
    return re.split(r"[\\/]", path)[-1]


def _target_layer(rest, rn, context):
    from ..core import gis_knowledge as gk
    layers = gk.context_layers(context) if context else []
    named = gk.mentioned_layers(rn, layers) if layers else []
    if named:
        return named[0]["name"], named[0]["id"]
    if re.search(r"\b(?:capa activa|esta capa|la activa|this layer|active layer|esta camada|cette couche)\b", rn):
        return "la capa activa", "capa activa"
    m = re.search(r"\b(?:a|en|to|on|na|sur|à)\s+(?:la\s+capa\s+|the\s+layer\s+|a\s+camada\s+|la\s+couche\s+|la\s+|the\s+)?[«\"“']([^»\"”']+)[»\"”']", rest, re.I)
    return (m.group(1), m.group(1)) if m else None


def _without_file(text, n, context):
    plans = _cad_layers(context)
    if plans:
        drawing = bool(re.search(r"\b(?:planos?|dibujo|cad|dxf|dwg|dgn|autocad|drawing|desenho|dessin)\b", n))
        first = plans[0]
        if _CLOSED.search(n) and (_TO_POLY.search(n) or drawing):
            return _plan("Vuelvo a abrir el plano con sus contornos cerrados como polígonos.",
                         ("open_cad", {"path": first[1], "closed_to_polygons": True}))
        if drawing and _SPLIT.search(n):
            return _plan("Separo el plano: una capa por cada capa de CAD.", ("open_cad", {"path": first[1], "split": "capas"}))
        crs = crs_in(text)
        if drawing and crs and re.search(r"\b(?:esta|estan|es|is|are|son|usa|en|in)\b", n) and not re.search(r"\?|\breproyect\w*|\bconvier\w*", n):
            return _plan("Pongo el plano en %s." % crs, ("open_cad", {"path": first[1], "crs": crs}))
        if drawing and re.search(r"\b(?:ordena\w*|organiza\w*|acomoda\w*|limpia\w*|mejora\w*|arregla\w*|clean|organize|tidy|organize|arrume|range)\b", n):
            return _plan("Ordeno el plano: líneas, textos y bloques aparte.", ("open_cad", {"path": first[1]}))
    asked = _ASK.search(n) or re.search(r"\b(?:dwg|dxf|dgn|gdb|lyrx|aprx|autocad|arcgis(?: pro)?) (?:files?|drawings?|projects?)\b", n)
    if not asked:
        return None
    if _CAN.search(n) or _ANY.search(n.strip(" .?!¿¡")):
        return "concept", {"message": CAPABILITIES}
    if _OPEN.search(n) and not re.search(r"\b(?:exporta\w*|guarda\w*|como|how|qgis\.org|dentro de)\b", n):
        return "ask_info", {"message": "¿Cuál archivo? Arrástralo al chat o dime su ruta, por ejemplo «abre D:/Planos/lotes.dwg» o «abre "
                                       "D:/Datos/Municipio.gdb»."}
    return None


CAPABILITIES = ("Sí. De CAD abro DXF y DWG (los DWG posteriores a AutoCAD 2000 necesitan un lector libre que descargo una vez si me lo pides) y DGN "
                "V7: separo líneas, polígonos, bloques y textos con sus colores. De ArcGIS Pro abro geodatabases (.gdb), capas (.lyrx), mapas "
                "(.mapx), proyectos (.aprx) y paquetes (.mpkx, .lpkx) con su simbología. No puedo leer .mxd ni .lyr de ArcMap, ni pasar los "
                "diseños de impresión. Arrastra el archivo al chat o dime su ruta.")


def to_spanish_phrase(text, context=None):
    """en/pt/fr → la misma petición en español."""
    n = normalize(text).replace("’", "'")
    found = exchange_intent(text, n, context)
    if not found:
        return None
    if found[0] == "concept":
        return "puedes abrir archivos dwg y gdb de arcgis"
    if found[0] == "ask_info":
        styles = [f for f in files_in(text) if f[1] in GIS]
        return ("aplica el estilo «%s»" % styles[0][0]) if styles else "abre un plano dwg"
    out = []
    for s in found[1]["steps"]:
        a = s["args"]
        if s["tool"] == "install_dwg_reader":
            out.append("instala el lector de dwg")
        elif s["tool"] == "inspect_file":
            out.append("que trae «%s»" % a["path"])
        elif s["tool"] == "apply_arcgis_style":
            out.append("aplica el estilo «%s» a la capa «%s»" % (a["path"], a["layer"]))
        elif not re.search(r"\.(?:%s)$" % _EXT, a["path"], re.I):          # un plano que ya está en el proyecto
            out.append("separa el plano por capas" if a.get("split") else "convierte los contornos cerrados del plano en poligonos"
                       if a.get("closed_to_polygons") else "el plano esta en %s" % a["crs"] if a.get("crs") else "ordena el plano")
        else:
            words = "abre %s«%s»" % (("el mapa «%s» de " % a["map"]) if a.get("map") else "", a["path"])
            words += " en %s" % a["crs"] if a.get("crs") else ""
            words += " separado por capas" if a.get("split") else ""
            words += " con los contornos cerrados en poligonos" if a.get("closed_to_polygons") else ""
            words += " a geopackage" if a.get("as_gpkg") else ""
            words += " solo las capas %s" % ", ".join("«%s»" % x for x in a["layers"]) if a.get("layers") else ""
            out.append(words)
    return " y ".join(out)
