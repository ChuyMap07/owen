"""Pasa una orden en inglés, portugués o francés a la forma en que la escriben las reglas (español), para que
las reglas instantáneas también funcionen en esos idiomas. No es una traducción general: sólo el vocabulario
GIS de las órdenes. Los nombres de capas, rutas, textos entre comillas y nombres de campos no se tocan."""

import re

from ..core import gis_knowledge as gk
from ..core.text import normalize

# --------------------------------------------------------------------------------------------- inglés
# Orden: frases largas antes que palabras sueltas; los artículos se quitan primero.
# ordenar las capas: «put the rivers on top», «coloque os rios no topo», «mets les rivières au premier plan»
_ORDER_EN = [(r"^(?:please )?(?:put|move|bring|send|place|drag) (.+?) (?:(?:all the way |right )?(?:to|on|at) (?:the )?(?:top|front)"
              r"(?: of (?:all|everything|the list))?)$", r"pon \1 hasta arriba"),
             (r"^(?:please )?(?:put|move|bring|send|place|drag) (.+?) (?:(?:all the way |right )?(?:to|on|at) (?:the )?(?:bottom|back)"
              r"(?: of (?:all|everything|the list))?)$", r"pon \1 hasta abajo")]
_ORDER_PT = [(r"^(?:por favor )?(?:coloque|ponha|mova|leve|envie|bote) (.+?) (?:no topo|para o topo|em cima de tudo|para a frente)$",
              r"pon \1 hasta arriba"),
             (r"^(?:por favor )?(?:coloque|ponha|mova|leve|envie|bote) (.+?) (?:no fundo|para o fundo|embaixo de tudo)$",
              r"pon \1 hasta abajo")]
_ORDER_FR = [(r"^(?:mets|place|deplace|envoie|mettez) (.+?) (?:tout en haut|au premier plan|au[- ]dessus de tout)$",
              r"pon \1 hasta arriba"),
             (r"^(?:mets|place|deplace|envoie|mettez) (.+?) (?:tout en bas|a l'arriere-plan|au[- ]dessous de tout)$",
              r"pon \1 hasta abajo")]
_ORDERS = {"en": _ORDER_EN, "pt": _ORDER_PT, "fr": _ORDER_FR}


def _order_phrase(text, lang, context):
    """La orden de mover una capa del proyecto, con el nombre de la capa como está en el proyecto."""
    n = normalize(text).replace("’", "'").strip(" .!")
    for rx, rep in _ORDERS[lang]:
        m = re.match(rx, n)
        if not m:
            continue
        what = re.sub(r"^(?:the|os?|as?|les?|la|l')\s*(?:(?:layer|camada|couche)\s+)?(?=\w{3})", "", m.group(1)).strip()
        layers = gk.context_layers(context or "")
        found = next((l for l in layers if normalize(l["name"]) == what), None)
        if found is None:
            words = what
            for r, w in _LEX[lang]:
                words = r.sub(w, words)
            found = next((l for l in layers if normalize(l["name"]) == words.strip()), None)
        return re.sub(r"\\1", lambda _m: "la capa «%s»" % found["name"], rep) if found else None
    return None


_EN = [
    (r"^(?:what notes do you have|what do you remember(?: about me)?|show (?:me )?(?:your|my) notes|"
     r"list (?:your|my) notes)\b", "que notas tienes"),
    (r"^(?:forget|delete|remove) (?:all )?(?:my|your|the) notes\b", "olvida todas las notas"),
    (r"^(?:forget|delete|remove) (?:the|my) note(?: about| that says| on)?\b", "olvida la nota"),
    (r"^(?:please )?(?:undo|revert)(?=$| (?:it|that|this|everything|all|the last|last|your last|what you did)\b)",
     "deshaz"),
    (r"\b(?:add|insert|put|place) (?:a|the) map\b", "agrega un mapa"),
    # complementos: «the Indices INEGI plugin» → «el complemento indices inegi» (opciones de complementos)
    (r"\b(?:from|via|through) (?:the )?(?=(?:[\w-]+ ){1,2}(?:plugin|add-?on)\b)", "desde "),
    (r"\b(?:the )?((?!(?:with|using|from|via|through|load|open|add|in|of)\b)[a-z0-9_-]+(?: (?!(?:with|using|from|"
     r"via|through|load|open|add)\b)[a-z0-9_-]+)?) (?:plugin|add-?on)\b", r"el complemento \1"),
    (r"\butm zones\b|\bzones utm\b", "zonas utm"), (r"\bclimate units\b|\bclimatic units\b", "unidades climaticas"),
    (r"\bphysiographic (sub)?provinces\b", r"\1provincias fisiograficas"), (r"\bstates\b(?! of)", "estados"),
    (r"\bmap sheets? index\b|\bsheet index\b|\bindex of (?:map )?sheets\b", "indice de cartas"),
    # artículos y frases hechas
    (r"\b(?:please|can you|could you|would you|i want you to|i want to|i need to|i would like to|let's|lets)\b", ""),
    (r"\b(?:the|a|an)\b", ""),
    (r"\bconvert\b(?=.*\b(?:to|into) (?:points|polygons|lines)\b)|\bturn\b(?=.*\binto (?:points|polygons|lines)\b)",
     "convierte"),
    (r"\brivers\b", "rios"), (r"\briver\b", "rio"), (r"\blocalities\b|\btowns\b", "localidades"),
    (r"\blocality\b|\btown\b", "localidad"), (r"\broads\b|\bhighways\b", "carreteras"),
    (r"\b(?:to|for|of|from) (?:each|every) (\w+) (?:to|from) (?:the )?(?:nearest|closest) (\w+)\b",
     r"de cada \1 al \2 mas cercano"),
    (r"\bland use (?:and land cover )?changes?\b|\bland cover changes?\b|\bchanges? in land use\b",
     "cambios de uso de suelo"),
    (r"\bmake (\w+) (?:a |an )?tin\b", r"crea un tin con \1"),
    # superficies
    (r"\bcontour lines?\b|\bcontours?\b|\bisolines?\b", "curvas de nivel"),
    (r"\bstructure lines?\b", "lineas de estructura"),
    (r"\bbreak ?lines?\b", "lineas de ruptura"),
    (r"\bdigital elevation model\b|\belevation model\b|\bdems?\b|\bdtm\b", "mde"),
    (r"\binverse distance(?: weighting)?\b", "idw"),
    (r"\bmultidirectional\b", "multidireccional"),
    (r"\bhill ?shade\b|\bhill ?shading\b|\bshaded relief\b", "sombreado"),
    (r"\bslopes?\b", "pendiente"),
    (r"\baspect\b", "orientacion de laderas"),
    (r"\bresolution(?: of)?\b", "resolucion de"),
    (r"\bpixel size(?: of)?\b|\bcell size(?: of)?\b", "resolucion de"),
    (r"\b(\d+(?:\.\d+)?) ?(?:meters?|metres?|m)\b", r"\1 m"),
    (r"\bpercent(?:age)?\b|%", " porcentaje"),
    (r"\bdegrees\b", "grados"),
    (r"\bexaggerated(?: by)?\b|\bz ?factor(?: of)?\b|\bexaggeration(?: of)?\b", "exagerado"),
    (r"\b(\d+) times\b", r"\1 veces"),
    (r"\bsun at\b|\bsun from\b|\bazimuth(?: of)?\b", "sol a"),
    # hidrología
    (r"\bsub-?(?:basins|watersheds|catchments)\b", "subcuencas"),
    (r"\b(?:watersheds|basins|catchments|drainage basins)\b", "cuencas"),
    (r"\b(?:watershed|basin|catchment|drainage basin)\b", "cuenca"),
    (r"\b(?:stream|drainage|river) network\b|\bstreams\b", "red de drenaje"),
    (r"\b(?:pour point|outlet point|outlet)\b", "salida"),
    (r"\bthat drains? (?:to|into)\b|\bdraining (?:to|into)\b", "que drena a"),
    (r"\bminimum area(?: of)?\b|\bthreshold(?: of)?\b", "area minima de"),
    (r"\bkm2\b|\bkm²\b|\bsquare kilometers?\b", "km2"),
    (r"\bm2\b|\bm²\b|\bsquare meters?\b", "m2"),
    (r"\bhectares?\b|\bha\b", "ha"),
    # topología
    (r"\btopology\b", "topologia"),
    (r"\binvalid geometr(?:y|ies)\b", "geometrias invalidas"),
    (r"\boverlaps?\b|\boverlapping\b", "traslapes"),
    (r"\b(?:gaps|holes)\b", "huecos"),
    (r"\b(?:gap|hole)\b", "hueco"),
    (r"\bup to\b|\bsmaller than\b", "de hasta"),
    (r"\bsnapping tolerance(?: of)?\b|\btolerance(?: of)?\b", "tolerancia de"),
    (r"\bdata quality\b|\bquality\b", "calidad"),
    # mapas base y mundo
    (r"\bworld map\b|\bmap of (?:the )?world\b", "mapa del mundo"),
    (r"\bworld layer\b|\blayer of (?:the )?world\b", "capa del mundo"),
    (r"\b(?:that comes with|included (?:in|with)|built into|bundled with|from) qgis\b", "que trae qgis"),
    (r"\bcountries of (?:the )?world\b|\bworld countries\b", "paises del mundo"),
    (r"\bstates of (?:the )?world\b|\bworld states(?: and provinces)?\b|\bstates and provinces\b",
     "estados del mundo"),
    (r"\bcountries\b", "paises"), (r"\bprovinces\b", "provincias"),
    (r"\b((?:esri|carto|national|google|bing|stamen|open) [\w-]+|[\w-]+) (?:basemap|base map|background map)\b",
     r"mapa base \1"),
    (r"\b(?:basemap|base map|background map)\b", "mapa base"),
    (r"\bsatellite(?: imagery)?\b", "satelite"), (r"\bgr[ae]y\b", "gris"),
    (r"\bocean\b", "oceanos"), (r"\bas background\b|\bin (?:the )?background\b", "de fondo"),
    # recortes, uniones
    (r"\bcurrent view\b|\bvisible area\b|\bmap view\b|\bcanvas extent\b|\bwhat i see\b", "la vista actual"),
    (r"\bto (?:the )?extent of\b|\bwith (?:the )?extent of\b|\bby (?:the )?extent of\b", "a la extension de"),
    (r"\bwith (?:the )?selected(?: features)? (?:of|in|from)\b|\bwith (?:the )?selection (?:of|in|from)\b",
     "con la seleccion de"),
    (r"\bwith (?:the )?mask(?: layer)?(?: of)?\b|\busing (?:the )?mask(?: layer)?(?: of)?\b", "con la mascara de"),
    (r"\b(?:the )?area of\b", "el area de"),
    (r"\bwhat (?:falls|lies|is) (?:in|inside|within)\b", "lo que cae en"),
    (r"\bthat are (?:inside|within|in)\b|\bthat fall (?:inside|within|in)\b|\b(?:inside|within)\b",
     "que estan dentro de"),
    (r"\bthat are outside(?: of)?\b|\bthat fall outside(?: of)?\b|\boutside(?: of)?\b", "que estan fuera de"),
    (r"\b(?:where|in which) (?:they are|it is|they fall|it falls)(?: located)?\b|\bthey are in\b",
     "donde estan"),
    (r"\bspatial join\b|\bjoin by location\b", "union espacial"),
    (r"\binto one(?: layer)?\b|\binto a single layer\b", "en una sola"),
    (r"\bhow many\b", "cuantas"), (r"\bthere are\b|\bare there\b", "hay"), (r"\bin each\b|\bper\b", "en cada"),
    # filtros y estadísticas
    (r"\b(?:greater|higher|larger|more) than\b|\babove\b|\bover\b", "mayores a"),
    (r"\b(?:less|lower|smaller) than\b|\bbelow\b|\bunder\b", "menores a"),
    (r"\bbetween\b", "entre"), (r"\bequal to\b", "igual a"),
    (r"\bstatistics\b|\bstats\b", "estadisticas"),
    (r"\b(?:maximum|max|highest) (?:elevation|height|altitude)\b", "elevacion maxima"),
    (r"\b(?:minimum|min|lowest) (?:elevation|height|altitude)\b", "elevacion minima"),
    (r"\b(?:range of values|value range)\b", "rango de valores"),
    (r"\bpopulation\b", "poblacion"), (r"\belevation\b|\bheight\b|\baltitude\b", "elevacion"),
    # etiquetas
    (r"\bwith (?:its|their)\b", "con su"),
    (r"\bname\b|\bnames\b", "nombre"),
    (r"\bin bold\b|\bbold\b", "en negritas"),
    (r"\bfont size(?: of)?\b|\bsize(?: of)?\b", "tamano"),
    (r"\bwith (?:a )?white halo\b|\bwhite halo\b|\bwith (?:a )?halo\b|\bhalo\b", "con halo blanco"),
    (r"\bwithout (?:a )?halo\b|\bno halo\b", "sin halo"),
    (r"\bred\b", "rojo"), (r"\bblue\b", "azul"), (r"\bgreen\b", "verde"), (r"\bblack\b", "negro"),
    (r"\bwhite\b", "blanco"), (r"\byellow\b", "amarillo"), (r"\borange\b", "naranja"), (r"\bpurple\b", "morado"),
    (r"\bbrown\b", "cafe"), (r"\bpink\b", "rosa"),
    # tablas y coordenadas
    (r"\bas points\b|\bas a point layer\b", "como puntos"),
    (r"\baround\b", "alrededor de"),
    (r"\b(?:they are|it is|coordinates are|coords are)(?: in)?\b", "estan en"),
    (r"\bgeographic coordinates\b|\blat/?lon\b|\blatitude and longitude\b", "grados"),
    (r"\bspreadsheet\b|\bexcel(?: file)?\b", "excel"), (r"\btable\b", "tabla"),
    (r"\bfield\b|\bcolumn\b", "campo"),
    (r"\bshape ?file\b", "shapefile"),
    (r"\bzone\b", "zona"), (r"\bprint layout\b|\bmap layout\b|\blayout\b", "layout"),
    (r"\bnorth arrow\b|\bnorth\b", "norte"), (r"\bscale ?bar\b|\bscale\b", "escala"),
    (r"\blegend\b", "leyenda"), (r"\btitle\b", "titulo"), (r"\bguides?\b|\bguide lines\b", "guias"),
    (r"\b(?:tabloid|double letter|11 ?x ?17)\b", "doble carta"), (r"\bletter(?: size)?\b", "carta"),
    (r"\blegal(?: size)?\b", "oficio"), (r"\blandscape\b|\bhorizontal\b", "horizontal"),
    (r"\bportrait\b|\bvertical\b", "vertical"), (r"\bmargins?\b", "margen"),
    # verbos (imperativo)
    (r"\b(?:clip|crop|cut out)\b", "recorta"), (r"\bmask\b", "recorta con la mascara de"),
    (r"\b(?:split|cut|divide)\b", "corta"),
    (r"\bextract\b|\bpull out\b", "extrae"),
    (r"\b(?:erase|subtract|remove|delete)\b", "quita"),
    (r"\bintersect\b", "intersecta"),
    (r"\bmerge\b|\bcombine\b", "une las capas"),
    (r"\b(?:join|attach|link)\b", "une"),
    (r"\blabel\b", "etiqueta"), (r"\blabels\b", "etiquetas"),
    (r"\breproject\b|\btransform\b|\bconvert\b", "reproyecta"),
    (r"\b(?:load|open|import)\b", "carga"), (r"\badd\b|\bput\b|\bplace\b", "agrega"),
    (r"\bshow only\b|\bdisplay only\b|\bfilter(?: to)?\b|\bkeep only\b", "muestra solo"),
    (r"\bshow\b|\bdisplay\b", "muestra"),
    (r"\bselect\b", "selecciona"), (r"\bcount\b", "cuenta"),
    (r"\b(?:save|export)\b", "guarda"),
    (r"\b(?:create|make|build|generate|produce|draw)\b", "crea"),
    (r"\b(?:delineate|delimit|trace|outline)\b", "delimita"),
    (r"\b(?:fix|repair|correct|clean(?: up)?)\b", "corrige"),
    (r"\b(?:check|review|inspect|validate)\b", "revisa"),
    (r"\b(?:calculate|compute|get|derive|obtain)\b", "calcula"),
    (r"\binterpolate\b", "interpola"),
    (r"\bfill\b", "rellena"),
    (r"\bgive me\b|\btell me\b", "dame"),
    (r"\bwhat (?:is|are) (?=(?:the )?(?:maximum|minimum|max|min|highest|lowest|range|statistics|value))", "cual es "),
    (r"\bwhat (?:is|are)\b|\bwhat's\b", "que es"), (r"\bwhich is\b", "cual es"),
    (r"\bwhat layers\b|\bwhich layers\b", "que capas"),
    (r"\b(?:paint|color|colour)\b", "pinta"), (r"\b(?:hide|turn off)\b", "oculta"),
    (r"\b(?:turn on|unhide)\b", "muestra"), (r"\bevery\b", "cada"),
    # clases de cartografía: hidrología, percepción remota, análisis, datos, cartografía, automatización
    (r"\b(?:to|for|of) (?:each|every) (\w+) (?:to|from) nearest (\w+)\b", r"de cada \1 al \2 mas cercano"),
    (r"\bstrahler order\b", "orden de strahler"),
    (r"\b(?:slope|aspect) (?:orientation|direction)\b|\baspect\b", "orientacion de laderas"),
    (r"\bterrain ruggedness(?: index)?\b|\bruggedness\b", "rugosidad del terreno"),
    (r"\bdepressions\b|\bsinks\b", "depresiones"),
    (r"\bflow direction\b", "direccion de flujo"), (r"\bflow accumulation\b", "acumulacion de flujo"),
    (r"\bdrainage density\b", "densidad de drenaje"), (r"\bmain (?:channel|stream|river)\b", "cauce principal"),
    (r"\bhypsometric curve\b", "curva hipsometrica"), (r"\bhypsometric\b", "hipsometrica"),
    (r"\bcompactness(?: index| coefficient)?\b", "indice de compacidad"),
    (r"\barea between contours\b", "area entre curvas"), (r"\bperimeter\b", "perimetro"),
    (r"\bmap algebra\b", "algebra de mapas"), (r"\braster calculator\b", "calculadora raster"),
    (r"\b(?:satellite )?images\b", "imagenes"), (r"\bimage\b", "imagen"), (r"\bfolder\b|\bdirectory\b", "carpeta"),
    (r"\b(?:rgb|band) (?:composite|composition|combination)\b|\bcomposite\b", "composicion rgb"),
    (r"\bfalse colou?r\b", "falso color"), (r"\b(?:natural|true) colou?r\b", "color natural"),
    (r"\bunsupervised classification\b", "clasificacion no supervisada"),
    (r"\bsupervised classification\b", "clasificacion supervisada"), (r"\bclasses\b", "clases"),
    (r"\bvegetation cover\b|\bvegetation cover(?:age)?\b|\bplant cover\b", "cobertura vegetal"),
    (r"\bdeforestation\b|\bdeforested\b", "deforestacion"), (r"\bchanges\b", "cambios"),
    (r"\bchange\b", "cambio"), (r"\bvegetation\b", "vegetacion"),
    (r"\blandslides?\b|\bmass movements?\b|\bmass wasting\b", "deslizamientos"),
    (r"\bsusceptible\b|\bsusceptibility\b", "susceptibles"), (r"\bgeology\b", "geologia"),
    (r"\bflood[- ]prone (?:areas|zones)\b|\bflood (?:areas|zones|hazard)\b|\bfloodable\b", "zonas inundables"),
    (r"\bfloods?\b|\bflooding\b", "inundacion"),
    (r"\bproximity to channels\b|\bproximity to (?:streams|rivers)\b", "proximidad a cauces"),
    (r"\bproximity map\b|\bdistance map\b", "mapa de proximidad"), (r"\bproximity\b", "proximidad"),
    (r"\broads\b|\bhighways\b", "carreteras"), (r"\broad\b", "carretera"),
    (r"\blocalities\b|\btowns\b|\bsettlements\b", "localidades"), (r"\blocality\b|\btown\b", "localidad"),
    (r"\brisk (?:zones|areas)\b", "zonas de riesgo"), (r"\blocated\b", "ubicadas"),
    (r"\bmulti-?criteria(?: evaluation| analysis)?\b", "evaluacion multicriterio"),
    (r"\bpriority conservation areas\b|\bconservation priority\b", "zonas prioritarias de conservacion"),
    (r"\bland use (?:and land cover )?changes?\b|\bland cover changes?\b", "cambios de uso de suelo"),
    (r"\bland use\b", "uso de suelo"),
    (r"\boutput folder\b|\bresults folder\b", "carpeta de salida"), (r"\bresults\b", "resultados"),
    (r"\bgroups\b", "grupos"), (r"\bnearest\b|\bclosest\b", "mas cercano"),
    (r"\brivers\b", "rios"), (r"\briver\b", "rio"), (r"\bdistance\b", "distancia"),
    (r"\bconvert\b(?=.*\b(?:to|into) (?:points|polygons|lines)\b)|\bturn\b(?=.*\binto\b)", "convierte"),
    (r"\bpolygons\b", "poligonos"), (r"\bpolygon\b", "poligono"), (r"\blines\b", "lineas"),
    (r"\bvoronoi\b|\bthiessen\b", "voronoi"),
    (r"\bempty (?:fields|values|cells)\b|\bnull values\b|\bmissing values\b", "campos vacios"),
    (r"\bduplicate(?:d)? (?:records|rows|features)\b|\bduplicates\b", "registros duplicados"),
    (r"\brecords\b|\brows\b", "registros"), (r"\bdescriptive statistics\b", "estadisticas descriptivas"),
    (r"\bnew field\b", "nuevo campo"), (r"\binhabitants\b", "habitantes"),
    (r"\bsql query\b|\bquery\b", "consulta sql"), (r"\b(?:run|execute)\b", "ejecuta"),
    (r"\bmap sources?\b|\bcartographic sources?\b|\bdata sources?\b|\bsources?\b", "fuentes cartograficas"),
    (r"\bcoordinate grid\b|\bgraticule\b|\bgrid\b", "cuadricula de coordenadas"),
    (r"\bthematic map\b", "mapa tematico"), (r"\bpopulation density\b", "densidad de poblacion"),
    (r"\bdensity\b", "densidad"), (r"\bgraduated (?:symbology|style|colors)\b", "simbologia graduada"),
    (r"\bbivariate map\b", "mapa bivariado"), (r"\bmultivariate map\b", "mapa multivariado"),
    (r"\bunivariate map\b", "mapa univariado"), (r"\bseveral variables\b|\bmultiple variables\b", "varias variables"),
    (r"\b(?:map )?atlas\b", "atlas cartografico"), (r"\bcustom legend\b", "leyenda personalizada"),
    (r"\bpdf maps?\b", "mapa pdf"), (r"\beach\b", "cada"),
    (r"\bscript\b", "script"), (r"\bloads\b", "cargue"),
    (r"\bgeometry errors\b|\bgeometric errors\b|\binvalid geometries\b", "errores de geometria"),
    (r"\bprocesses\b|\bprocessing steps\b", "procesos"), (r"\bthis conversation\b", "esta conversacion"),
    (r"\bas (?:a )?model\b", "como modelo"),
    (r"\bdatabase\b", "base de datos"), (r"\bconnect\b", "conectate"), (r"\bspatial table\b", "tabla espacial"),
    (r"\bspatial index\b", "indice espacial"),
    (r"\bidentify\b|\bfind\b|\blocate\b|\bdetect\b", "identifica"), (r"\bclassify\b", "clasifica"),
    (r"\bcategories\b", "categorias"), (r"\bfor example\b|\be\.g\.\b", "por ejemplo"),
    (r"\bdo\b|\bperform\b|\bcarry out\b", "haz"), (r"\bcompare\b", "compara"),
    (r"\borganize\b|\barrange\b", "organiza"), (r"\bdissolve\b", "disuelve"),
    (r"^group\b|\bgroup (?=(?:the )?records)", "agrupa"), (r"\bnormalize\b", "normaliza"),
    (r"\bapply\b", "aplica"), (r"\bset up\b|\bconfigure\b|\bset\b", "configura"),
    (r"\bmaps?\b", "mapa"),
    # partículas
    (r"\b(?:and then|then|after that|afterwards|next)\b", "y luego"),
    (r"\band\b", "y"), (r"\bwith\b|\busing\b", "con"), (r"\bwithout\b", "sin"),
    (r"\bby\b", "por"), (r"\bto\b|\binto\b", "a"), (r"\bat\b", "a"), (r"\bof\b|\bfrom\b", "de"),
    (r"\bin\b", "en"), (r"\bonly\b|\bjust\b", "solo"), (r"\bthat\b", "que"), (r"\ball\b", "todas"),
    (r"\blayers\b", "capas"), (r"\blayer\b", "capa"), (r"\bpoints\b", "puntos"), (r"\bschools\b", "escuelas"),
    (r"\bmunicipalities\b", "municipios"), (r"\bmunicipality\b", "municipio"), (r"\bparcels\b|\bplots\b", "parcelas"),
    (r"\bresult\b", "resultado"), (r"\bfor\b", "para"),
]

# --------------------------------------------------------------------------------------------- portugués
_PT = [
    (r"^(?:que notas (?:voce )?tem|o que (?:voce )?lembra(?: de mim)?|mostre (?:suas|minhas) notas|"
     r"liste (?:suas|minhas) notas)\b", "que notas tienes"),
    (r"^(?:esqueca|apague|remova) (?:todas )?(?:as|minhas|suas) notas\b", "olvida todas las notas"),
    (r"^(?:esqueca|apague|remova) a nota(?: sobre| que diz| de)?\b", "olvida la nota"),
    (r"^(?:por favor,? )?(?:desfaca|desfaz|desfazer|reverta|reverte)(?=$| (?:isso|isto|tudo|o ultimo|a ultima|"
     r"o que (?:voce )?fez)\b)", "deshaz"),
    # complementos: «pelo complemento de índices» → «desde el complemento de indices»
    (r"\b(?:pel[oa]|atraves d[oa]|por meio d[oa]|a partir d[oa]|d[oa]) ((?:complemento|plugin)\b|extensao\b(?! d[eoa]s?\b))",
     r"desde el \1"),
    (r"\bzonas utm\b", "zonas utm"), (r"\bunidades climaticas\b", "unidades climaticas"),
    (r"\b(sub)?provincias fisiograficas\b", r"\1provincias fisiograficas"),
    (r"\b(?:por favor|voce pode|pode|quero que voce|eu quero|preciso)\b", ""),
    (r"\borientacao (?:das|de) (?:vertentes|encostas)\b", "orientacion de laderas"),
    (r"\bdensidade de drenagem\b", "densidad de drenaje"),
    (r"\bproximidade (?:aos|ao|as|a) (?:canais|cursos d'agua|rios)\b", "proximidad a cauces"),
    (r"\bproximidade (?:aos|ao|as|a)\b", "proximidad a"),
    (r"\b(?:converta|converter|transforme|transformar)\b(?=.*\bem (?:pontos|poligonos|linhas)\b)", "convierte"),
    (r"\bcampos vazios\b|\bvalores vazios\b|\bcelulas vazias\b", "campos vacios"),
    (r"\bpara cada\b", "para cada"), (r"\b(?:para o|no|ao) postgis\b", "a postgis"),
    (r"\b(?:para o|no|ao) postgresql\b", "a postgresql"),
    (r"\bcurvas de nivel\b|\bisolinhas\b", "curvas de nivel"),
    (r"\blinhas de estrutura\b", "lineas de estructura"),
    (r"\blinhas de (?:quebra|ruptura)\b", "lineas de ruptura"),
    (r"\bmodelo digital de (?:elevacao|terreno)\b|\bmde\b|\bmdt\b|\bmds\b", "mde"),
    (r"\binverso da distancia\b", "idw"),
    (r"\bsombreamento(?: multidirecional)?\b|\brelevo sombreado\b", "sombreado"),
    (r"\bmultidirecional\b", "multidireccional"),
    (r"\bdeclividade\b|\binclinacao\b", "pendiente"), (r"\borientacao\b|\baspecto\b", "orientacion"),
    (r"\bresolucao(?: de)?\b|\btamanho do pixel(?: de)?\b|\btamanho de pixel(?: de)?\b", "resolucion de"),
    (r"\b(\d+(?:[.,]\d+)?) ?(?:metros?|m)\b", r"\1 m"),
    (r"\bporcentagem\b|\bpercentual\b|\bpor cento\b", "porcentaje"), (r"\bgraus\b", "grados"),
    (r"\bexagerado(?: em)?\b|\bfator z(?: de)?\b", "exagerado"), (r"\b(\d+) vezes\b", r"\1 veces"),
    (r"\bsol a\b|\bsol em\b|\bazimute(?: de)?\b", "sol a"),
    (r"\bsub-?bacias\b", "subcuencas"),
    (r"\bbacias(?: hidrograficas)?\b", "cuencas"), (r"\bbacia(?: hidrografica)?\b", "cuenca"),
    (r"\brede de drenagem\b|\bdrenagem\b|\bcanais\b", "red de drenaje"),
    (r"\bexutorio\b|\bponto de saida\b|\bsaida\b", "salida"),
    (r"\bque drena (?:para|a|ao)\b", "que drena a"),
    (r"\barea minima(?: de)?\b|\blimiar(?: de)?\b", "area minima de"),
    (r"\btopologia\b", "topologia"), (r"\bgeometrias invalidas\b", "geometrias invalidas"),
    (r"\bsobreposicoes\b|\bsobreposicao\b", "traslapes"),
    (r"\b(?:buracos|lacunas|vazios)\b", "huecos"), (r"\bate\b", "de hasta"),
    (r"\btolerancia(?: de)?\b", "tolerancia de"), (r"\bqualidade\b", "calidad"),
    (r"\bmapa do mundo\b|\bmapa mundi\b", "mapa del mundo"),
    (r"\bcamada do mundo\b", "capa del mundo"),
    (r"\b(?:que vem com|incluid[oa] no|que traz o) qgis\b", "que trae qgis"),
    (r"\bpaises do mundo\b", "paises del mundo"), (r"\bestados do mundo\b|\bestados e provincias\b",
                                                   "estados del mundo"),
    (r"\bmapa base\b|\bmapa de fundo\b", "mapa base"), (r"\bde fundo\b|\bcomo fundo\b", "de fondo"),
    (r"\bcinza\b", "gris"), (r"\boceanos\b", "oceanos"),
    (r"\bvista atual\b|\barea visivel\b|\bo que vejo\b", "la vista actual"),
    (r"\b(?:a|ate a) extensao d[eoa]s?\b|\bpela extensao d[eoa]s?\b|\bcom a extensao d[eoa]s?\b",
     "a la extension de"),
    (r"\bcom (?:a )?selecao d[eoa]s?\b|\bcom (?:os|as) selecionad[oa]s d[eoa]s?\b", "con la seleccion de"),
    (r"\bcom (?:a )?mascara d[eoa]s?\b|\bcom a mascara\b", "con la mascara de"),
    (r"\ba area d[eoa]s?\b", "el area de"),
    (r"\bo que (?:cai|esta|fica) (?:em|dentro d[eoa]s?|n[oa]s?)\b", "lo que cae en"),
    (r"\bque estao dentro d[eoa]s?\b|\bdentro d[eoa]s?\b", "que estan dentro de"),
    (r"\bque estao fora d[eoa]s?\b|\bfora d[eoa]s?\b", "que estan fuera de"),
    (r"\bonde (?:estao|esta|ficam|fica)\b|\bem que (?:estao|esta)\b", "donde estan"),
    (r"\bjuncao espacial\b|\buniao espacial\b", "union espacial"),
    (r"\bem uma so(?: camada)?\b|\bnuma so(?: camada)?\b", "en una sola"),
    (r"\bquant[oa]s\b", "cuantas"), (r"\bha\b(?= em)|\bexistem\b", "hay"), (r"\bem cada\b|\bpor cada\b", "en cada"),
    (r"\bmaiores (?:que|do que|a)\b|\bmaior (?:que|do que)\b|\bacima de\b", "mayores a"),
    (r"\bmenores (?:que|do que|a)\b|\bmenor (?:que|do que)\b|\babaixo de\b", "menores a"),
    (r"\bentre\b", "entre"), (r"\bestatisticas\b", "estadisticas"),
    (r"\b(?:elevacao|altitude|altura) maxima\b", "elevacion maxima"),
    (r"\b(?:elevacao|altitude|altura) minima\b", "elevacion minima"),
    (r"\bpopulacao\b", "poblacion"), (r"\belevacao\b|\baltitude\b", "elevacion"),
    (r"\bcom (?:o )?seu\b|\bcom (?:a )?sua\b", "con su"),
    (r"\bnome\b|\bnomes\b", "nombre"), (r"\bem negrito\b|\bnegrito\b", "en negritas"),
    (r"\btamanho(?: de fonte)?(?: de)?\b", "tamano"),
    (r"\bcom halo branco\b|\bhalo branco\b|\bcom halo\b", "con halo blanco"), (r"\bsem halo\b", "sin halo"),
    (r"\bvermelho\b", "rojo"), (r"\bazul\b", "azul"), (r"\bverde\b", "verde"), (r"\bpreto\b", "negro"),
    (r"\bbranco\b", "blanco"), (r"\bamarelo\b", "amarillo"), (r"\blaranja\b", "naranja"), (r"\broxo\b", "morado"),
    (r"\bcomo pontos\b", "como puntos"), (r"\bao redor d[eoa]s?\b|\bem volta d[eoa]s?\b", "alrededor de"), (r"\b(?:estao|esta) em\b", "estan en"),
    (r"\bcoordenadas geograficas\b", "grados"), (r"\bplanilha\b|\bexcel\b", "excel"), (r"\btabela\b", "tabla"),
    (r"\bcampo\b|\bcoluna\b", "campo"),
    (r"\bseta (?:do|de) norte\b|\bnorte\b", "norte"), (r"\bbarra de escala\b|\bescala\b", "escala"),
    (r"\blegenda\b", "leyenda"), (r"\btitulo\b", "titulo"), (r"\bguias\b", "guias"),
    (r"\bpaisagem\b|\bhorizontal\b", "horizontal"), (r"\bretrato\b|\bvertical\b", "vertical"),
    (r"\btamanho carta\b|\bcarta\b", "carta"), (r"\bduplo carta\b|\btabloide\b", "doble carta"),
    (r"\blayout de impressao\b|\blayout\b", "layout"),
    # verbos
    (r"\b(?:recorte|recortar|recorta|corte o|corte a|corte os|corte as)\b", "recorta"),
    (r"\b(?:divida|dividir|divide|corte|cortar|separe)\b", "corta"),
    (r"\b(?:extraia|extrair|extrai)\b", "extrae"),
    (r"\b(?:remova|remover|apague|apagar|retire|retirar|subtraia|exclua|elimine)\b", "quita"),
    (r"\b(?:interseccione|intersecte|faca a intersecao de|intersecao de)\b", "intersecta"),
    (r"\b(?:mescle|mesclar|combine|combinar|junte as camadas)\b", "une las capas"),
    (r"\b(?:una|unir|junte|juntar|vincule|associe|ligue)\b", "une"),
    (r"\b(?:rotule|rotular|etiquete|etiquetar|coloque rotulos (?:em|n[oa]s?))\b", "etiqueta"),
    (r"\b(?:rotulos|etiquetas)\b", "etiquetas"),
    (r"\b(?:reprojete|reprojetar|transforme|converta)\b", "reproyecta"),
    (r"\b(?:carregue|carregar|abra|abrir|importe|importar)\b", "carga"),
    (r"\b(?:adicione|adicionar|coloque|colocar|ponha|inclua)\b", "agrega"),
    (r"\b(?:mostre|mostrar|exiba|exibir) (?:apenas|so|somente)\b|\bfiltre\b|\bfiltrar\b|\bdeixe (?:apenas|so)\b",
     "muestra solo"),
    (r"\b(?:mostre|mostrar|exiba|exibir)\b", "muestra"),
    (r"\b(?:selecione|selecionar)\b", "selecciona"), (r"\b(?:conte|contar)\b", "cuenta"),
    (r"\b(?:salve|salvar|exporte|exportar|grave)\b", "guarda"),
    (r"\b(?:crie|criar|faca|fazer|gere|gerar|construa|desenhe)\b", "crea"),
    (r"\b(?:delimite|delimitar|trace|tracar|delineie)\b", "delimita"),
    (r"\b(?:corrija|corrigir|conserte|consertar|repare|reparar|limpe|limpar)\b", "corrige"),
    (r"\b(?:verifique|verificar|revise|revisar|cheque|checar)\b", "revisa"),
    (r"\b(?:calcule|calcular|obtenha|obter|extraia)\b", "calcula"),
    (r"\b(?:interpole|interpolar)\b", "interpola"), (r"\b(?:preencha|preencher)\b", "rellena"),
    (r"\b(?:me de|me diga|diga)\b", "dame"), (r"\bqual e\b|\bqual a\b", "cual es"),
    (r"\bo que e\b|\bo que sao\b|\bque e\b", "que es"), (r"\bquais camadas\b|\bque camadas\b", "que capas"),
    (r"\b(?:pinte|pintar|colora|colorir|colore)\b", "pinta"), (r"\b(?:esconda|esconder|oculte|ocultar|desligue)\b",
                                                               "oculta"),
    (r"\b(?:a cada|cada)\b", "cada"),
    # clases de cartografía
    (r"\b(?:de|da) cada (\w+) (?:ao|a|ate o|ate a) (\w+) mais proxim[oa]\b", r"de cada \1 al \2 mas cercano"),
    (r"\bordem de strahler\b", "orden de strahler"),
    (r"\borientacao (?:das|de) vertentes\b|\borientacao (?:das|de) encostas\b|\baspecto\b", "orientacion de laderas"),
    (r"\brugosidade do terreno\b|\brugosidade\b", "rugosidad del terreno"),
    (r"\bdepressoes\b", "depresiones"), (r"\bdirecao de fluxo\b", "direccion de flujo"),
    (r"\bacumulacao de fluxo\b|\bfluxo acumulado\b", "acumulacion de flujo"),
    (r"\brede de drenagem\b|\brede hidrografica\b", "red de drenaje"),
    (r"\bdensidade de drenagem\b", "densidad de drenaje"),
    (r"\b(?:canal|curso|rio) principal\b", "cauce principal"), (r"\bcurva hipsometrica\b", "curva hipsometrica"),
    (r"\bindice de compacidade\b|\bcoeficiente de compacidade\b", "indice de compacidad"),
    (r"\barea entre curvas\b", "area entre curvas"), (r"\bperimetro\b", "perimetro"),
    (r"\bbacias\b", "cuencas"), (r"\bbacia\b", "cuenca"),
    (r"\balgebra de mapas\b", "algebra de mapas"), (r"\bcalculadora raster\b", "calculadora raster"),
    (r"\bimagens\b", "imagenes"), (r"\bpasta\b|\bdiretorio\b", "carpeta"),
    (r"\bcomposicao(?: rgb| colorida| de bandas)?\b", "composicion rgb"), (r"\bfalsa cor\b", "falso color"),
    (r"\bcor natural\b|\bcor verdadeira\b", "color natural"),
    (r"\bclassificacao nao supervisionada\b", "clasificacion no supervisada"),
    (r"\bclassificacao supervisionada\b", "clasificacion supervisada"), (r"\bclasses\b", "clases"),
    (r"\bcobertura vegetal\b", "cobertura vegetal"), (r"\bdesmatamento\b|\bdesflorestamento\b", "deforestacion"),
    (r"\bmudancas\b|\balteracoes\b", "cambios"), (r"\bmudanca\b", "cambio"),
    (r"\bdeslizamentos?(?: de terra)?\b|\bescorregamentos?\b|\bmovimentos? de massa\b", "deslizamientos"),
    (r"\bsuscetiveis\b|\bsuscetibilidade\b", "susceptibles"), (r"\bgeologia\b", "geologia"),
    (r"\bdeclividades\b", "pendientes"), (r"\bdeclividade\b|\bdeclive\b", "pendiente"),
    (r"\bareas inundaveis\b|\bzonas inundaveis\b", "zonas inundables"), (r"\binundacoes?\b|\bcheias?\b", "inundacion"),
    (r"\belevacao\b|\baltitude\b", "elevacion"), (r"\bproximidade aos canais\b", "proximidad a cauces"),
    (r"\bmapa de proximidade\b", "mapa de proximidad"), (r"\bproximidade\b", "proximidad"),
    (r"\bestradas\b|\brodovias\b", "carreteras"), (r"\bsituadas\b|\blocalizadas\b", "ubicadas"),
    (r"\bzonas de risco\b|\bareas de risco\b", "zonas de riesgo"),
    (r"\bavaliacao multicriterio\b|\banalise multicriterio\b|\bmulticriterio\b", "evaluacion multicriterio"),
    (r"\bareas prioritarias de conservacao\b", "zonas prioritarias de conservacion"),
    (r"\b(?:mudancas|alteracoes) (?:no|de|do) uso do solo\b", "cambios de uso de suelo"),
    (r"\buso do solo\b", "uso de suelo"),
    (r"\bpasta de saida\b|\bpasta de resultados\b", "carpeta de salida"), (r"\bresultados\b", "resultados"),
    (r"\bgrupos\b", "grupos"), (r"\bmais proxim[oa]\b", "mas cercano"), (r"\bdistancia\b", "distancia"),
    (r"\bconverta\b|\bconverter\b|\btransforme\b", "convierte"),
    (r"\bpoligonos\b", "poligonos"), (r"\blinhas\b", "lineas"),
    (r"\bcampos vazios\b|\bvalores vazios\b|\bvalores nulos\b", "campos vacios"),
    (r"\bregistros duplicados\b|\bduplicados\b", "registros duplicados"),
    (r"\bestatisticas descritivas\b", "estadisticas descriptivas"), (r"\bestatisticas\b", "estadisticas"),
    (r"\bnovo campo\b", "nuevo campo"), (r"\bhectares\b", "hectareas"), (r"\bhabitantes\b", "habitantes"),
    (r"\bpopulacao\b", "poblacion"), (r"\bsuperior(?:es)? a\b|\bmaior(?:es)? que\b", "superior a"),
    (r"\bconsulta sql\b", "consulta sql"), (r"\bexecute\b|\brode\b", "ejecuta"),
    (r"\bfontes cartograficas\b|\bfontes\b", "fuentes cartograficas"),
    (r"\bgrade de coordenadas\b|\bgrade\b|\bgradil\b", "cuadricula de coordenadas"),
    (r"\bmapa tematico\b", "mapa tematico"), (r"\bdensidade populacional\b|\bdensidade de populacao\b",
                                                 "densidad de poblacion"),
    (r"\bdensidade\b", "densidad"), (r"\bsimbologia graduada\b", "simbologia graduada"),
    (r"\bmapa bivariado\b", "mapa bivariado"), (r"\bmapa multivariado\b", "mapa multivariado"),
    (r"\bmapa univariado\b", "mapa univariado"), (r"\bvarias variaveis\b", "varias variables"),
    (r"\batlas cartografico\b|\batlas\b", "atlas cartografico"), (r"\blegenda personalizada\b", "leyenda personalizada"),
    (r"\blegenda\b", "leyenda"), (r"\bmapa em pdf\b|\bmapas em pdf\b", "mapa pdf"),
    (r"\btodas as camadas\b", "todas las capas"), (r"\btodos os poligonos\b", "todos los poligonos"),
    (r"\bque carregue\b", "que cargue"),
    (r"\berros de geometria\b|\berros geometricos\b|\bgeometrias invalidas\b", "errores de geometria"),
    (r"\bprocessos\b", "procesos"), (r"\bdesta conversa\b", "de esta conversacion"), (r"\bcomo modelo\b", "como modelo"),
    (r"\bbanco de dados\b|\bbase de dados\b", "base de datos"), (r"\bconecte-se\b|\bconecte\b", "conectate"),
    (r"\btabela espacial\b", "tabla espacial"), (r"\bindice espacial\b", "indice espacial"),
    (r"\bidentifique\b|\bencontre\b|\blocalize\b|\bdetecte\b", "identifica"),
    (r"\bimagens\b", "imagenes"), (r"\bimagem\b", "imagen"),
    (r"\bclassifique\b", "clasifica"), (r"\bcategorias\b", "categorias"), (r"\bpor exemplo\b", "por ejemplo"),
    (r"\bgraus\b", "grados"), (r"\bfaca\b|\brealize\b|\bfazer\b", "haz"), (r"\bcompare\b", "compara"),
    (r"\borganize\b", "organiza"), (r"\bdissolva\b", "disuelve"), (r"\bagrupe\b", "agrupa"),
    (r"\bnormalize\b", "normaliza"), (r"\baplique\b", "aplica"), (r"\bconfigure\b|\bdefina\b", "configura"),
    (r"\bsegundo\b|\bde acordo com\b", "por"), (r"\bescala\b", "escala"),
    (r"\btitulo\b", "titulo"), (r"\bbarra de escala\b", "escala grafica"), (r"\bseta (?:do )?norte\b", "flecha norte"),
    (r"\b(?:calcule|calcular|obtenha)\b", "calcula"), (r"\b(?:gere|gerar|crie|criar|elabore)\b", "crea"),
    (r"\b(?:carregue|carregar|abra|importe)\b", "carga"), (r"\b(?:adicione|adicionar|coloque|insira)\b", "agrega"),
    (r"\b(?:exporte|exportar|salve|guarde)\b", "exporta"), (r"\b(?:elimine|remova|apague|exclua)\b", "elimina"),
    (r"\b(?:recorte|corte)\b", "recorta"), (r"\b(?:reprojete|reprojetar)\b", "reproyecta"),
    (r"\b(?:filtre|filtrar)\b", "filtra"), (r"\b(?:vetorize|vetorizar)\b", "vectoriza"),
    (r"\bcarta geologica\b", "carta geologica"), (r"\bimportar?\b", "importa"),
    (r"\bpontos\b", "puntos"), (r"\brios\b", "rios"), (r"\bmunicipio\b", "municipio"),
    # partículas
    (r"\b(?:e depois|e entao|depois|em seguida|e em seguida|entao)\b", "y luego"),
    (r"\bdo\b", "del"), (r"\bda\b", "de la"), (r"\bdos\b", "de los"), (r"\bdas\b", "de las"),
    (r"\bno\b", "en el"), (r"\bna\b", "en la"), (r"\bnos\b", "en los"), (r"\bnas\b", "en las"),
    (r"\bao\b", "al"), (r"\baos\b", "a los"), (r"\bas\b", "las"),
    (r"\bos\b", "los"), (r"\bo\b", "el"), (r"\bum\b|\buma\b", "un"),
    (r"\bcom\b|\busando\b", "con"), (r"\bsem\b", "sin"), (r"\bpelo\b|\bpela\b", "por"), (r"\bpara\b", "a"),
    (r"\bem\b", "en"), (r"\be\b", "y"), (r"\b(?:apenas|somente|so)\b", "solo"),
    (r"\bcamadas\b", "capas"), (r"\bcamada\b", "capa"), (r"\bpontos\b", "puntos"), (r"\bescolas\b", "escuelas"),
    (r"\bmunicipios\b", "municipios"), (r"\bparcelas\b|\blotes\b", "parcelas"), (r"\bresultado\b", "resultado"),
]

# --------------------------------------------------------------------------------------------- francés
_FR = [
    (r"^(?:quelles notes as-tu|de quoi te souviens-tu(?: sur moi)?|montre(?:-moi)? (?:tes|mes) notes|"
     r"liste (?:tes|mes) notes)\b", "que notas tienes"),
    (r"^(?:oublie|supprime|efface) (?:toutes )?(?:les|mes|tes) notes\b", "olvida todas las notas"),
    (r"^(?:oublie|supprime|efface) la note(?: sur| qui dit| de)?\b", "olvida la nota"),
    (r"^(?:s'il te plait,? |s'il vous plait,? )?(?:annule|annuler|defais|defaire|reviens en arriere)(?=$| (?:ca|cela|"
     r"tout|le dernier|la derniere|ce que tu as fait)\b)", "deshaz"),
    # complementos: «depuis l'extension indices» → «desde el complemento indices»
    (r"\b(?:depuis|a partir de|via|par|avec|en utilisant) (?:l'|le |la )?(?:extension|plugin|module)\b"
     r"(?! de\b| du\b| des\b| d')", "desde el complemento"),
    (r"\b(?:l'|le |la )?(?:extension|plugin)\b(?! de\b| du\b| des\b| d')(?= [\w-])", "el complemento"),
    (r"\bzones utm\b", "zonas utm"), (r"\bunites climatiques\b", "unidades climaticas"),
    (r"\bsous-?provinces physiographiques\b", "subprovincias fisiograficas"),
    (r"\bprovinces physiographiques\b", "provincias fisiograficas"),
    (r"\betats\b(?! du monde)", "estados"),
    (r"\b(?:s'il te plait|s'il vous plait|peux-tu|pouvez-vous|je veux que tu|je voudrais|j'ai besoin de)\b", ""),
    (r"\blocalites\b", "localidades"), (r"\blocalite\b", "localidad"), (r"\brivieres\b", "rios"),
    (r"\briviere\b", "rio"), (r"\broutes\b", "carreteras"),
    (r"\bde chaque (\w+) (?:a la|au|a|jusqu'au) (\w+) (?:la |le )?plus proche\b", r"de cada \1 al \2 mas cercano"),
    (r"\bl'?orientation des versants\b|\bexposition des versants\b", "orientacion de laderas"),
    (r"\bfusionne\b(?=.*\bpar\b)", "disuelve"), (r"\bpar (?=qq\d+qq)", "por "),
    (r"\bchamps vides\b|\bvaleurs vides\b|\bvaleurs nulles\b", "campos vacios"),
    (r"\btoutes les couches\b", "todas las capas"), (r"\btous les polygones\b", "todos los poligonos"),
    (r"\b(?:convertis|convertir|convertissez|transforme)\b(?=.*\ben (?:points|polygones|lignes)\b)", "convierte"),
    (r"\bcourbes de niveau\b|\bisolignes\b", "curvas de nivel"),
    (r"\blignes de structure\b", "lineas de estructura"),
    (r"\blignes de (?:rupture|cassure)\b", "lineas de ruptura"),
    (r"\bmodele numerique de terrain\b|\bmodele numerique d'elevation\b|\bmnt\b|\bmne\b", "mde"),
    (r"\b(?:ponderation par )?inverse de la distance\b", "idw"),
    (r"\bombrage\b|\brelief ombre\b", "sombreado"), (r"\bmultidirectionnel\b", "multidireccional"),
    (r"\bpentes?\b", "pendiente"), (r"\bexposition\b|\borientation\b", "orientacion"),
    (r"\bresolution(?: de)?\b|\btaille (?:de|du) pixel(?: de)?\b|\btaille de cellule(?: de)?\b", "resolucion de"),
    (r"\b(\d+(?:[.,]\d+)?) ?(?:metres?|m)\b", r"\1 m"),
    (r"\bpourcentage\b|\bpour cent\b", "porcentaje"), (r"\bdegres\b", "grados"),
    (r"\bexagere(?: de)?\b|\bfacteur z(?: de)?\b", "exagerado"), (r"\b(\d+) fois\b", r"\1 veces"),
    (r"\bsoleil a\b|\bazimut(?: de)?\b", "sol a"),
    (r"\bsous-bassins(?: versants)?\b", "subcuencas"),
    (r"\bbassins versants\b|\bbassins\b", "cuencas"), (r"\bbassin versant\b|\bbassin\b", "cuenca"),
    (r"\breseau (?:hydrographique|de drainage)\b|\bcours d'eau\b", "red de drenaje"),
    (r"\bexutoire\b|\bpoint de sortie\b", "salida"), (r"\bqui se draine (?:vers|a)\b|\bqui draine vers\b",
                                                       "que drena a"),
    (r"\bsurface minimale(?: de)?\b|\bseuil(?: de)?\b", "area minima de"),
    (r"\btopologie\b", "topologia"), (r"\bgeometries invalides\b", "geometrias invalidas"),
    (r"\bchevauchements?\b|\bsuperpositions?\b", "traslapes"), (r"\btrous\b|\blacunes\b|\bvides\b", "huecos"),
    (r"\bjusqu'a\b", "de hasta"), (r"\btolerance(?: de)?\b", "tolerancia de"), (r"\bqualite\b", "calidad"),
    (r"\bcarte du monde\b|\bplanisphere\b", "mapa del mundo"), (r"\bcouche du monde\b", "capa del mundo"),
    (r"\b(?:fournie avec|incluse dans|livree avec|de) qgis\b", "que trae qgis"),
    (r"\bpays du monde\b", "paises del mundo"), (r"\betats du monde\b|\betats et provinces\b", "estados del mundo"),
    (r"\bpays\b", "paises"),
    (r"\bfond de carte\b|\bcarte de fond\b", "mapa base"), (r"\ben fond\b|\bcomme fond\b", "de fondo"),
    (r"\bgris\b", "gris"), (r"\bsatellite\b", "satelite"),
    (r"\bvue actuelle\b|\bzone visible\b|\bce que je vois\b", "la vista actual"),
    (r"\ba l'etendue (?:de la|du|des|de)\b|\bavec l'etendue (?:de la|du|des|de)\b|\bselon l'etendue (?:de la|du|des|de)\b",
     "a la extension de"),
    (r"\bavec (?:la )?selection (?:de la|du|des|de)\b|\bavec les (?:entites )?selectionnees (?:de la|du|des|de)\b",
     "con la seleccion de"),
    (r"\bavec (?:le )?masque (?:de la|du|des|de)\b|\bavec le masque\b", "con la mascara de"),
    (r"\bla surface (?:de la|du|des|de)\b|\bl'aire (?:de la|du|des|de)\b", "el area de"),
    (r"\bce qui (?:tombe|est|se trouve) (?:dans|en)\b", "lo que cae en"),
    (r"\bqui sont (?:dans|a l'interieur (?:de la|du|des|de))\b|\ba l'interieur (?:de la|du|des|de)\b",
     "que estan dentro de"),
    (r"\bqui sont (?:en dehors|hors) (?:de la|du|des|de)\b|\ben dehors (?:de la|du|des|de)\b|\bhors (?:de la|du|des|de)\b",
     "que estan fuera de"),
    (r"\bou (?:elles|ils) (?:sont|se trouvent)\b|\bdans lequel (?:elles|ils) (?:sont|se trouvent)\b", "donde estan"),
    (r"\bjointure spatiale\b", "union espacial"), (r"\ben une seule(?: couche)?\b", "en una sola"),
    (r"\bcombien d'|\bcombien de\b", "cuantas "), (r"\by a-t-il\b|\bil y a\b", "hay"),
    (r"\bdans chaque\b|\bpar\b(?= \w+ ?$)", "en cada"),
    (r"\b(?:superieures?|superieurs?|plus grandes?|plus grands?) (?:a|que)\b|\bau-dessus de\b", "mayores a"),
    (r"\b(?:inferieures?|inferieurs?|plus petites?|plus petits?) (?:a|que)\b|\ben dessous de\b", "menores a"),
    (r"\bentre\b", "entre"), (r"\bstatistiques\b", "estadisticas"),
    (r"\b(?:altitude|elevation|hauteur) maximale\b", "elevacion maxima"),
    (r"\b(?:altitude|elevation|hauteur) minimale\b", "elevacion minima"),
    (r"\bpopulation\b", "poblacion"), (r"\baltitude\b|\belevation\b", "elevacion"),
    (r"\bavec (?:leur|son|sa|leurs|ses)\b", "con su"), (r"\bnom\b|\bnoms\b", "nombre"),
    (r"\ben gras\b|\bgras\b", "en negritas"), (r"\btaille(?: de police)?(?: de)?\b", "tamano"),
    (r"\bavec (?:un )?halo blanc\b|\bhalo blanc\b|\bavec (?:un )?halo\b", "con halo blanco"),
    (r"\bsans halo\b", "sin halo"),
    (r"\brouge\b", "rojo"), (r"\bbleu\b", "azul"), (r"\bvert\b", "verde"), (r"\bnoir\b", "negro"),
    (r"\bblanc\b", "blanco"), (r"\bjaune\b", "amarillo"), (r"\borange\b", "naranja"), (r"\bviolet\b", "morado"),
    (r"\bcomme points\b|\ben points\b", "como puntos"), (r"\bautour (?:du|de la|des|de)\b", "alrededor de"),
    (r"\bcourbes\b", "curvas"), (r"\bdonnees\b", "datos"), (r"\b(?:elles|ils) sont en\b|\bc'est en\b", "estan en"),
    (r"\bcoordonnees geographiques\b", "grados"), (r"\btableur\b|\bexcel\b", "excel"), (r"\btable\b|\btableau\b", "tabla"),
    (r"\bchamp\b|\bcolonne\b", "campo"),
    (r"\bfleche (?:du|de) nord\b|\bnord\b", "norte"), (r"\bbarre d'echelle\b|\bechelle\b", "escala"),
    (r"\blegende\b", "leyenda"), (r"\btitre\b", "titulo"), (r"\bguides\b|\blignes guides\b", "guias"),
    (r"\bpaysage\b|\bhorizontal\b", "horizontal"), (r"\bportrait\b|\bvertical\b", "vertical"),
    (r"\bformat lettre\b|\blettre\b", "carta"), (r"\bmise en page\b|\bmise en forme\b|\blayout\b", "layout"),
    (r"\bzone\b", "zona"),
    # verbos
    (r"\b(?:decoupe|decouper|decoupez|clippe|clipper)\b", "recorta"),
    (r"\b(?:divise|diviser|coupe|couper|scinde|scinder|separe)\b", "corta"),
    (r"\b(?:extrais|extraire|extrayez)\b", "extrae"),
    (r"\b(?:supprime|supprimer|enleve|enlever|retire|retirer|efface|effacer|soustrais)\b", "quita"),
    (r"\b(?:intersecte|intersecter|fais l'intersection (?:de la|du|des|de))\b", "intersecta"),
    (r"\b(?:fusionne|fusionner|combine|combiner|regroupe les couches)\b", "une las capas"),
    (r"\b(?:joins|joindre|jointe|lie|lier|associe|associer|rattache)\b", "une"),
    (r"\b(?:etiquette|etiqueter|etiquetez|mets des etiquettes (?:sur|a))\b", "etiqueta"),
    (r"\betiquettes\b", "etiquetas"),
    (r"\b(?:reprojette|reprojeter|transforme|convertis)\b", "reproyecta"),
    (r"\b(?:charge|charger|ouvre|ouvrir|importe|importer)\b", "carga"),
    (r"\b(?:ajoute|ajouter|mets|mettre|place|placer)\b", "agrega"),
    (r"\b(?:affiche|afficher|montre|montrer) (?:seulement|uniquement)\b|\bfiltre\b|\bfiltrer\b|\bne garde que\b",
     "muestra solo"),
    (r"\b(?:affiche|afficher|montre|montrer)\b", "muestra"),
    (r"\b(?:selectionne|selectionner)\b", "selecciona"), (r"\b(?:compte|compter)\b", "cuenta"),
    (r"\b(?:enregistre|enregistrer|sauvegarde|sauvegarder|exporte|exporter)\b", "guarda"),
    (r"\b(?:cree|creer|creez|fais|faire|genere|generer|construis|dessine)\b", "crea"),
    (r"\b(?:delimite|delimiter|trace|tracer)\b", "delimita"),
    (r"\b(?:corrige|corriger|repare|reparer|nettoie|nettoyer)\b", "corrige"),
    (r"\b(?:verifie|verifier|revise|controle|controler)\b", "revisa"),
    (r"\b(?:calcule|calculer|obtiens|obtenir)\b", "calcula"),
    (r"\b(?:interpole|interpoler)\b", "interpola"), (r"\b(?:remplis|remplir|comble|combler)\b", "rellena"),
    (r"\b(?:donne-moi|donne moi|dis-moi|dis moi)\b", "dame"),
    (r"\b(?:quelle|quel) est (?=(?:la |le |l')?(?:altitude|elevation|hauteur|valeur|statistique))", "cual es "),
    (r"\bc'est quoi\b|\bqu'est-ce qu'(?:un|une)?\b|\bqu'est-ce que\b|\bquelle est\b|\bquel est\b", "que es"),
    (r"\bquelles couches\b|\bquelle couche\b", "que capas"),
    (r"\b(?:peins|peindre|colorie|colorier|colore)\b", "pinta"),
    (r"^(?:masque|cache|cacher|masquer|eteins)\b", "oculta"), (r"\btous les\b|\btoutes les\b", "cada"),
    # clases de cartografía
    (r"\bde chaque (\w+) (?:a|au|a la|jusqu'au) (\w+) (?:la |le )?plus proche\b", r"de cada \1 al \2 mas cercano"),
    (r"\b(?:l')?ordre de strahler\b", "orden de strahler"),
    (r"\b(?:l')?orientation des versants\b|\bexposition des versants\b", "orientacion de las laderas"),
    (r"\b(?:la )?rugosite du terrain\b|\brugosite\b", "rugosidad del terreno"),
    (r"\bdepressions\b|\bcuvettes\b", "depresiones"),
    (r"\bdirection d'ecoulement\b|\bdirection des flux\b", "direccion de flujo"),
    (r"\baccumulation d'ecoulement\b|\baccumulation des flux\b|\bflux accumule\b", "acumulacion de flujo"),
    (r"\breseau de drainage\b|\breseau hydrographique\b", "red de drenaje"),
    (r"\bdensite de drainage\b", "densidad de drenaje"),
    (r"\b(?:chenal|cours d'eau|cours) principal\b", "cauce principal"), (r"\bcourbe hypsometrique\b", "curva hipsometrica"),
    (r"\bindice de compacite\b|\bcoefficient de compacite\b", "indice de compacidad"),
    (r"\bsurface entre (?:les )?courbes\b", "area entre curvas"), (r"\bperimetre\b", "perimetro"),
    (r"\bbassins versants\b|\bbassins\b", "cuencas"), (r"\bbassin versant\b|\bbassin\b", "cuenca"),
    (r"\balgebre de cartes\b|\balgebre cartographique\b", "algebra de mapas"),
    (r"\bcalculatrice raster\b", "calculadora raster"),
    (r"\bimages\b", "imagenes"), (r"\bdossier\b|\brepertoire\b", "carpeta"),
    (r"\bcomposition(?: rvb| rgb| coloree| de bandes)?\b", "composicion rgb"), (r"\bfausses couleurs\b", "falso color"),
    (r"\bcouleurs naturelles\b|\bvraies couleurs\b", "color natural"), (r"\brvb\b", "rgb"),
    (r"\bclassification non supervisee\b", "clasificacion no supervisada"),
    (r"\bclassification supervisee\b", "clasificacion supervisada"), (r"\bclasses\b", "clases"),
    (r"\bcouvert vegetal\b|\bcouverture vegetale\b", "cobertura vegetal"), (r"\bdeforestation\b", "deforestacion"),
    (r"\bchangements\b", "cambios"), (r"\bchangement\b", "cambio"),
    (r"\bglissements? de terrain\b|\bmouvements? de terrain\b|\bglissements?\b", "deslizamientos"),
    (r"\bsensibles\b|\bsusceptibles\b|\bsusceptibilite\b", "susceptibles"), (r"\bgeologie\b", "geologia"),
    (r"\bpentes\b", "pendientes"), (r"\bpente\b", "pendiente"),
    (r"\bzones inondables\b|\bzones d'inondation\b", "zonas inundables"), (r"\binondations?\b|\bcrues?\b",
                                                                            "inundacion"),
    (r"\baltitude\b|\belevation\b", "elevacion"), (r"\bproximite des chenaux\b|\bproximite des cours d'eau\b",
                                                      "proximidad a cauces"),
    (r"\bcarte de proximite\b", "mapa de proximidad"), (r"\bproximite\b", "proximidad"),
    (r"\broutes\b", "carreteras"), (r"\blocalites\b", "localidades"), (r"\blocalite\b", "localidad"),
    (r"\bsituees\b|\blocalisees\b", "ubicadas"), (r"\bzones (?:a|de) risque\b", "zonas de riesgo"),
    (r"\bevaluation multicritere\b|\banalyse multicritere\b|\bmulticritere\b", "evaluacion multicriterio"),
    (r"\bzones prioritaires de conservation\b", "zonas prioritarias de conservacion"),
    (r"\bchangements d'occupation du sol\b|\bchangements d'utilisation du sol\b", "cambios de uso de suelo"),
    (r"\boccupation du sol\b|\butilisation du sol\b", "uso de suelo"),
    (r"\bdossier de sortie\b|\bdossier de resultats\b", "carpeta de salida"), (r"\bresultats\b", "resultados"),
    (r"\bgroupes\b", "grupos"), (r"\b(?:la |le )?plus proche\b", "mas cercano"), (r"\bdistance\b", "distancia"),
    (r"\brivieres\b", "rios"), (r"\briviere\b", "rio"),
    (r"\bconvertis\b|\bconvertir\b|\bconvertissez\b|\btransforme\b", "convierte"),
    (r"\bpolygones\b", "poligonos"), (r"\blignes\b", "lineas"), (r"\bvoronoi\b", "voronoi"),
    (r"\bchamps vides\b|\bvaleurs vides\b|\bvaleurs nulles\b", "campos vacios"),
    (r"\benregistrements en double\b|\bdoublons\b|\benregistrements dupliques\b", "registros duplicados"),
    (r"\benregistrements\b", "registros"),
    (r"\bstatistiques descriptives\b", "estadisticas descriptivas"), (r"\bstatistiques\b", "estadisticas"),
    (r"\bnouveau champ\b", "nuevo campo"), (r"\bchamp\b", "campo"), (r"\bsurface\b|\bsuperficie\b", "area"),
    (r"\bhectares\b", "hectareas"), (r"\bhabitants\b", "habitantes"), (r"\bpopulation\b", "poblacion"),
    (r"\bsuperieure? a\b|\bplus de\b", "superior a"),
    (r"\brequete sql\b|\brequete\b", "consulta sql"), (r"\bexecute\b|\blance\b", "ejecuta"),
    (r"\bsources cartographiques\b|\bsources\b", "fuentes cartograficas"),
    (r"\bgrille de coordonnees\b|\bgrille\b|\bcarroyage\b", "cuadricula de coordenadas"),
    (r"\bcarte thematique\b", "mapa tematico"), (r"\bdensite de population\b", "densidad de poblacion"),
    (r"\bdensite\b", "densidad"), (r"\bsymbologie graduee\b", "simbologia graduada"),
    (r"\bcarte bivariee\b", "mapa bivariado"), (r"\bcarte multivariee\b", "mapa multivariado"),
    (r"\bcarte univariee\b", "mapa univariado"), (r"\bplusieurs variables\b", "varias variables"),
    (r"\batlas cartographique\b|\batlas\b", "atlas cartografico"),
    (r"\blegende personnalisee\b", "leyenda personalizada"), (r"\blegende\b", "leyenda"),
    (r"\bcartes? (?:en )?pdf\b", "mapa pdf"), (r"\bpour chaque\b", "para cada"), (r"\bchaque\b", "cada"),
    (r"\btoutes (?:les )?couches\b", "todas las capas"), (r"\btous (?:les )?polygones\b", "todos los poligonos"),
    (r"\bqui charge\b", "que cargue"),
    (r"\berreurs de geometrie\b|\berreurs geometriques\b|\bgeometries invalides\b", "errores de geometria"),
    (r"\btraitements\b|\bprocessus\b", "procesos"), (r"\bcette conversation\b", "esta conversacion"),
    (r"\bcomme modele\b", "como modelo"),
    (r"\bbase de donnees\b", "base de datos"), (r"\bconnecte-toi\b|\bconnectez-vous\b|\bconnecte\b", "conectate"),
    (r"\btable spatiale\b", "tabla espacial"), (r"\bindex spatial\b", "indice espacial"),
    (r"\bidentifie\b|\btrouve\b|\blocalise\b|\bdetecte\b", "identifica"),
    (r"\bimages\b", "imagenes"), (r"\bimage\b", "imagen"),
    (r"\b(?:une )?zone tampon\b|\btampon\b", "buffer"),
    (r"\bclasse\b|\bclassifie\b", "clasifica"), (r"\bcategories\b", "categorias"),
    (r"\bpar exemple\b", "por ejemplo"), (r"\bdegres\b", "grados"),
    (r"\bfais\b|\bfaites\b|\brealise\b|\beffectue\b", "haz"), (r"\bcompare\b", "compara"),
    (r"\borganise\b", "organiza"), (r"\bfusionne\b|\bregroupe les entites\b", "disuelve"),
    (r"\bregroupe\b", "agrupa"), (r"\bnormalise\b", "normaliza"), (r"\bapplique\b", "aplica"),
    (r"\bconfigure\b|\bregle\b|\bdefinis\b", "configura"), (r"\bselon\b", "por"),
    (r"\bechelle\b", "escala"), (r"\btitre\b", "titulo"), (r"\bbarre d'echelle\b", "escala grafica"),
    (r"\bfleche du nord\b|\bfleche nord\b", "flecha norte"), (r"\bmise en page\b", "layout"),
    (r"\bformat lettre\b", "tamano carta"), (r"\bcarte\b", "mapa"), (r"\bcartes\b", "mapas"),
    (r"\b(?:calcule|calculer|obtiens)\b", "calcula"), (r"\b(?:genere|generer|cree|creer|dessine)\b", "crea"),
    (r"\b(?:charge|charger|ouvre|importe)\b", "carga"), (r"\b(?:ajoute|ajouter|place|insere)\b", "agrega"),
    (r"\b(?:exporte|exporter|enregistre|sauvegarde)\b", "exporta"), (r"\b(?:supprime|elimine|enleve|retire)\b",
                                                                        "elimina"),
    (r"\b(?:decoupe|coupe)\b", "recorta"), (r"\b(?:reprojette|reprojeter)\b", "reproyecta"),
    (r"\b(?:filtre|filtrer)\b", "filtra"), (r"\b(?:vectorise|vectoriser)\b", "vectoriza"),
    (r"\bcarte geologique\b", "carta geologica"), (r"\bvers\b", "a"), (r"\ben (?=geopackage|csv|excel|pdf|shp)", "a "),
    (r"\bpoints\b", "puntos"), (r"\bmunicipio\b", "municipio"),
    # partículas
    (r"\b(?:et ensuite|puis|ensuite|apres)\b", "y luego"),
    (r"\bdu\b", "del"), (r"\bdes\b", "de los"), (r"\bau\b", "al"), (r"\baux\b", "a los"),
    (r"\bl'", "el "), (r"\bd'", "de "), (r"\bles\b", "los"), (r"\ble\b", "el"),
    (r"\bun\b|\bune\b", "un"), (r"\bavec\b|\ben utilisant\b", "con"), (r"\bsans\b", "sin"),
    (r"\bpar\b", "por"), (r"\bdans\b|\bsur\b", "en"), (r"\bet\b", "y"),
    (r"\b(?:seulement|uniquement)\b", "solo"), (r"\bqui\b", "que"),
    (r"\bcouches\b", "capas"), (r"\bcouche\b", "capa"), (r"\bpoints\b", "puntos"), (r"\becoles\b", "escuelas"),
    (r"\bcommunes\b|\bmunicipalites\b", "municipios"), (r"\bcommune\b", "municipio"),
    (r"\bparcelles\b", "parcelas"), (r"\bresultat\b", "resultado"),
]

_LEX = {"en": [(re.compile(p), r) for p, r in _EN],
        "pt": [(re.compile(p), r) for p, r in _PT],
        "fr": [(re.compile(p), r) for p, r in _FR]}

_PATH = re.compile(r"[a-zA-Z]:[\\/][^\n\"'«»]+?\.\w{2,5}\b|(?:/|~/)[^\s\"'«»]+\.\w{2,5}\b|"
                   r"[a-zA-Z]:[\\/][^\s\"'«»,;]*")
_SQL = re.compile(r"(?is)\b(?:select\s+(?:\*|[\w.]+(?:\s*,\s*[\w.()*]+)*)\s+from\s+\w|create\s+(?:table|index|view|"
                  r"extension)\b|update\s+\w+\s+set\b|insert\s+into\b|delete\s+from\b|alter\s+table\b|"
                  r"drop\s+(?:table|index|view)\b).*$")
_QUOTED = re.compile(r"«[^»]*»|\"[^\"]*\"|“[^”]*”")
_FIELD = re.compile(r"\b[A-Z][A-Z0-9_]{2,}\b")
_KEEP_UPPER = {"TIN", "IDW", "DEM", "DTM", "MDE", "MNT", "MDT", "UTM", "EPSG", "WGS", "NAD", "ITRF", "CSV",
               "XLSX", "PDF", "SHP", "KM", "LCC", "INEGI", "OSM", "QGIS"}


# «remember that …»: la nota se guarda tal cual la escribió el usuario, sin traducirla
_REMEMBER = {
    "en": re.compile(r"^\s*(?:owen,?\s+)?(?:please,?\s+)?(?:remember|keep in mind|take note|make a note)\s*(?:that\b|:)?\s*"
                     r"(?P<note>\S.{2,239})$", re.I),
    "pt": re.compile(r"^\s*(?:owen,?\s+)?(?:por favor,?\s+)?(?:lembre(?:-se)?|anote|guarde)\s+(?:de\s+)?(?:que\b|:)?\s*"
                     r"(?P<note>\S.{2,239})$", re.I),
    "fr": re.compile(r"^\s*(?:owen,?\s+)?(?:s'il te pla[iî]t,?\s+)?(?:souviens-toi|rappelle-toi|retiens|note)\s+(?:bien\s+)?"
                     r"(?:que\s+|qu'|:\s*)(?P<note>\S.{2,239})$", re.I),
}


def _download_phrase(text, context=None):
    """Fuentes de datos en en/pt/fr, a la forma de las reglas (las claves se conservan tal cual):
    «download charts H13A11, G14C15» → «descarga las cartas H13A11 G14C15»; «add the contour lines of all charts»
    → «carga las curvas de nivel de todas las cartas»; «which charts have I downloaded?» → «que cartas tengo
    descargadas»."""
    from . import source_rules as sr
    from ..core import inegi
    n = normalize(text).replace("’", "'")
    from .priority import translate
    phrase = translate(text, context)      # paletas, clima, SMN, SGM, otros países: el orden de priority.py
    if phrase:
        return phrase
    if sr._LIST.search(n):
        return "que cartas tengo descargadas"
    if sr._INDEX.search(n) and not sr._PLUGIN.search(n) and not sr._AREA.search(n):
        return "muestra el indice de cartas"
    if re.search(r"\b(?:charts?|sheets?|cartas?|cartes?|folhas?|feuilles?)\b", n) and sr._AREA.search(n) \
            and not inegi.codes_in(text) and not sr._SELECTED.search(n):
        area, name = sr.area_layer(text, context)
        where = ("«%s»" % name) if name else "este poligono"
        if sr._VERB.search(n):
            return "descarga las cartas que caen en %s" % where
        if sr._WHICH.search(n) or re.search(r"\b(?:tell me|list|show|diga|liste|dis-moi|mostre)\b", n):
            return "que cartas caen en %s" % where
    codes = inegi.codes_in(text)
    themes = inegi.themes_in(text)
    have = "Cartas de INEGI descargadas" in (context or "")
    latest = bool(sr._LATEST.search(n))
    nn = sr.strip_latest(n)
    if (sr._LOADV.search(nn) or sr._WANT.search(nn)) and not sr._VERB.search(nn) and themes and \
            not sr._FILE.search(text) and (codes or sr._SOURCE.search(n) or have):
        if not codes and not sr._SOURCE.search(n) and gk.mentioned_layers(text, gk.context_layers(context or "")):
            return None          # «add the rivers»: si «rivers» es una capa del proyecto, sigue el camino normal
        if codes:
            where = "de las cartas %s" % " ".join(codes)
        elif latest:
            where = "de la carta que acabas de descargar"
        elif sr._ALL.search(n):
            where = "de todas las cartas"
        else:
            where = ""                     # sin clave: las reglas toman la carta más reciente
        return ("carga las %s %s" % (sr._labels(themes, n), where)).strip()
    if not sr._VERB.search(n):
        return None
    if codes:
        out = "descarga las cartas %s" % " ".join(codes)
        if themes and (sr._LOADV.search(n) or sr._WANT.search(n)):     # «… and load its contour lines»
            out += " y carga sus %s" % sr._labels(themes, n)
        return out
    if sr._WHAT.search(n) and sr._SELECTED.search(n):
        return "descarga las cartas seleccionadas"
    return None


def to_spanish(text, lang, context=None):
    """La orden en la forma de las reglas, o None si el idioma no tiene vocabulario."""
    if lang not in _LEX or not text:
        return None
    m = _REMEMBER.get(lang) and _REMEMBER[lang].match(text.strip())
    if m:
        return "recuerda que " + m.group("note").strip()
    down = _order_phrase(text, lang, context) or _download_phrase(text, context)
    if down:
        return down
    keep = []

    def hold(s):
        keep.append(s)
        return " qq%dqq " % (len(keep) - 1)

    work = text
    # «Archivo adjunto: «ruta»» (lo agrega el chat) se queda tal cual
    tail = ""
    m = re.search(r"\n?Archivo adjunto:.*$", work, re.S)
    if m:
        tail, work = work[m.start():], work[:m.start()]
    work = _SQL.sub(lambda mm: hold(mm.group(0)), work)
    work = _PATH.sub(lambda mm: hold(mm.group(0)), work)
    work = _QUOTED.sub(lambda mm: hold(mm.group(0)), work)
    names = sorted({l["name"] for l in gk.context_layers(context or "") if len(l["name"]) >= 2},
                   key=len, reverse=True)
    for name in names:     # nombres de capas, sin importar mayúsculas
        work = re.sub(r"(?<![\w])%s(?![\w])" % re.escape(name), lambda mm: hold(mm.group(0)), work, flags=re.I)
    work = _FIELD.sub(lambda mm: mm.group(0) if mm.group(0) in _KEEP_UPPER else hold(mm.group(0)), work)
    n = normalize(work).replace("’", "'")
    for rx, rep in _LEX[lang]:
        # lo ya traducido queda en MAYÚSCULAS para que las reglas siguientes no lo vuelvan a tocar
        n = rx.sub(lambda mm, rep=rep: mm.expand(rep).upper(), n)
        n = re.sub(r" {2,}", " ", n)
    n = re.sub(r"\s+", " ", n).strip(" ,").lower()
    n = re.sub(r"\b(?:a|en|con|por) (?:la )?la vista actual\b", "a la vista actual", n)
    n = re.sub(r"\b(la|las|el|los) \1\b", r"\1", n)
    # valores con sus mayúsculas originales («Camargo», «Ixtlán»)
    original = {normalize(w): w for w in re.findall(r"[^\W\d_][\w'-]*", text) if w != w.lower()}
    n = re.sub(r"[^\W\d_][\w'-]*", lambda mm: original.get(mm.group(0), mm.group(0)), n)
    n = re.sub(r"\bqq(\d+)qq\b", lambda mm: keep[int(mm.group(1))], n, flags=re.I)
    return n + tail
