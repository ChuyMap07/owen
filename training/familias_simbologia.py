"""Ejemplos de Simbología avanzada (2.80.0): el panel, los efectos de una capa, los relieves artísticos, la galería del ArcGIS Pro instalado,
el .lyrx, y las mismas simbologías dentro de un mapa terminado.

La idea que debe aprender: «ponle a la capa X» cambia esa capa (`apply_symbol_recipe`); «haz un mapa de X en…» es `design_map` con `symbols`;
un símbolo «de ArcGIS» se busca con `use_arcgis_gallery`; un relieve bonito desde un MDE es `terrain_style`, no `hillshade`.
"""
from ejemplos import cap, case, project, step

PREFIX = "simb_"
TOPICS = ("panel", "efecto", "relieve", "galeria", "guardar", "mapa", "lugar", "quitar", "idioma")
REQUIRED = {"open_symbology", "apply_symbol_recipe", "terrain_style", "use_arcgis_gallery", "export_arcgis_style"}
O, A, T, G, X, D, E = "open_symbology", "apply_symbol_recipe", "terrain_style", "use_arcgis_gallery", "export_arcgis_style", "design_map", "edit_layout_page"
OK = ("Lo aplico.", "Va, sólo cambia cómo se ve.", "Lo hago; con «deshaz» vuelve a como estaba.")
MAP = ("Hago el mapa con esa simbología, sin tocar tus capas.", "Preparo el mapa y te lo abro.")

WORDS = (
    dict(panel=(("abre la simbología avanzada de {a}", None), ("quiero ver los efectos de {a}", "efectos"), ("abre las etiquetas de {a} en simbología avanzada", "etiquetas")),
         area=(("que {a} parezca pintada con acuarela", "acuarela"), ("ponle a {a} una franja de color por dentro del borde", "banda"), ("dale a {a} aspecto de papel recortado", "papel")),
         point=(("que {p} brillen como luciérnagas", "luciernaga"), ("pon {p} como canicas de vidrio", "orbe"), ("quiero destellos en {p}", "destello")),
         relief=(("un sombreado tipo grafito con {d}", "grafito"), ("quiero ver niebla en los valles de {d}", "bruma"), ("sombrea {d} con luces de colores", "cromatico"),
                 ("curvas con luz y sombra desde {d}", "tanaka"), ("haz como escalones de cartón con {d}", "terrazas")),
         gallery=(("ponle a {p} un símbolo de hospital de los de ArcGIS", "hospital"), ("busca el símbolo de aeropuerto de ArcGIS Pro para {p}", "aeropuerto")),
         save=("guarda el estilo de {a} para abrirlo en ArcGIS Pro", "necesito un lyrx con la simbología de {a}"),
         symbols=(("bordado en punto de cruz", "cruz"), ("como grabado antiguo en madera", "madera"), ("con oleaje alrededor", "oleaje"), ("con la costa de puntitos", "punteado")),
         peel=("donde {l} se despegue del papel", "con {l} como una calcomanía a medio despegar"), areas=("Estados", "Municipios", "Cuencas"),
         points=("Clínicas", "Escuelas", "Pozos"), places=("Jalisco", "Nuevo León", "Oaxaca"), off=("quítale lo del punto de cruz al mapa", "ya no quiero el bordado en el layout")),
    dict(panel=(("muéstrame el panel de simbología avanzada con {a}", None), ("abre la galería de símbolos para {a}", "galeria")),
         area=(("dale textura de acuarela a {a}", "acuarela"), ("quiero {a} con líneas de agua alrededor", "costa")),
         point=(("haz que {p} parezcan luciérnagas", "luciernaga"), ("{p} como esferas brillantes", "orbe")),
         relief=(("dibuja el relieve de {d} como a lápiz de grafito", "grafito"), ("ponle bruma al terreno de {d}", "bruma")),
         gallery=(("usa el ícono de escuela de ArcGIS en {p}", "escuela"),), save=("pasa la simbología de {a} a un archivo de ArcGIS",),
         symbols=(("tejido en punto de cruz", "cruz"), ("grabado sobre madera", "madera")), peel=("con la esquina de {l} despegada",), areas=("Regiones",),
         points=("Miradores",), places=("Chiapas", "Sonora"), off=("quita el punto de cruz de ese mapa",)),
    dict(panel=(("enséñame la simbología avanzada de {a}", None),), area=(("pinta {a} a la acuarela", "acuarela"),), point=(("{p} con brillo de luciérnaga", "luciernaga"),),
         relief=(("relieve a grafito con {d}", "grafito"),), gallery=(("dale a {p} el símbolo de iglesia que trae ArcGIS", "iglesia"),),
         save=("exporta cómo se ve {a} a ArcGIS Pro",), symbols=(("hecho en punto de cruz", "cruz"),), peel=("y que {l} se vea con la orilla levantada",), areas=("Distritos",),
         points=("Templos",), places=("Puebla",), off=("sin el punto de cruz, por favor",)),
)
FOREIGN = (("en", "make {p} glow like fireflies", "I'll apply it.", A, "luciernaga"), ("pt", "faça um mapa de {a} em ponto cruz", "Faço o mapa.", D, "cruz"),
           ("fr", "applique un effet aquarelle à {a}", "Je l'applique.", A, "acuarela"))


def _made(ctx, title, layer, key):
    seen = ctx.replace("Layouts: ninguno", "Layouts:\n- layout '%s': 1 página(s), 279.4 x 215.9 mm, 0 guías" % title)
    return seen, (ctx, "haz un mapa en %s titulado «%s»" % ("punto de cruz", title), [step(D, title=title, layer=layer, symbols="%s:%s" % (key, layer))],
                  {"message": "Hice el mapa '%s' con estilo claro (carta horizontal, escala 1:2 000 000)." % title, "reply": MAP[1]})


def _context(rng, area, points, dem):
    return project(rng, [(area, "ar", "Polygon", "NOMGEO:String, total:Real"), (points, "pt", "Point", "nombre:String"), (dem, "dem", "raster", "1 banda")])


def reserved():
    import random
    rng = random.Random(28)
    ctx = _context(rng, "Departamentos", "Faros", "Relieve_30m")
    seen, past = _made(ctx, "Tejido", "Departamentos", "cruz")
    return [
        case("panel", ctx, "Ábreme la simbología avanzada con Departamentos.", OK[0], step(O, layer="ar")),
        case("efecto", ctx, "Los Faros que parezcan luciérnagas.", OK[1], step(A, layer="pt", recipe="luciernaga")),
        case("relieve", ctx, "Con Relieve_30m hazme un sombreado como de grafito.", OK[0], step(T, dem="dem", style="grafito")),
        case("galeria", ctx, "En ArcGIS había un símbolo de faro, ponlo en Faros.", OK[0], step(G, layer="pt", name="faro")),
        case("guardar", ctx, "Quiero llevarme el estilo de Departamentos a ArcGIS Pro.", OK[1], step(X, layer="ar")),
        case("mapa", ctx, "Un mapa de Departamentos bordado en punto de cruz.", MAP[0], step(D, layer="ar", symbols="cruz:Departamentos")),
        case("lugar", ctx, "Mapa de Departamentos donde Boyacá se esté despegando.", MAP[0], step(D, layer="ar", focus="Boyacá", focus_effect="despegado")),
        case("quitar", seen, "Mejor sin el bordado.", "Se lo quito al mapa.", step(E, symbols="no"), history=past),
        case("idioma", ctx, "Give Departamentos a watercolor look.", "I'll apply it.", step(A, layer="ar", recipe="acuarela"), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    area, points, dem = "%s %d" % (rng.choice(w["areas"]), i), "%s %d" % (rng.choice(w["points"]), i), "%s_%d" % (rng.choice(("MDE", "CEM", "Terreno")), i)
    place = rng.choice(w["places"])
    ctx = _context(rng, area, points, dem)
    names = dict(a=area, p=points, d=dem, l=place)

    def say(options):
        return cap(rng, rng.choice(options).format(**names))
    (panel, tab), (relief, style), (icon, said), (sym, key) = (rng.choice(w[k]) for k in ("panel", "relief", "gallery", "symbols"))
    effect, recipe = rng.choice(w["area"] + w["point"])
    seen, past = _made(ctx, "Mapa bordado %d" % i, area, "cruz")
    lang, foreign, reply, tool, own = FOREIGN[(i + split) % 3]
    target = "pt" if "{p}" in foreign else "ar"
    return [
        case("panel", ctx, say((panel,)), rng.choice(OK[:1]), step(O, layer="ar", tab=tab)),
        case("efecto", ctx, say((effect,)), rng.choice(OK), step(A, layer="pt" if "{p}" in effect else "ar", recipe=recipe)),
        case("relieve", ctx, say((relief,)), rng.choice(OK[:1]), step(T, dem="dem", style=style)),
        case("galeria", ctx, say((icon,)), rng.choice(OK), step(G, layer="pt", name=said)),
        case("guardar", ctx, say(w["save"]), "Guardo la simbología para ArcGIS Pro.", step(X, layer="ar")),
        case("mapa", ctx, cap(rng, "haz un mapa de %s %s" % (area, sym)), rng.choice(MAP), step(D, layer="ar", symbols="%s:%s" % (key, area))),
        case("lugar", ctx, cap(rng, "haz un mapa de %s %s" % (area, rng.choice(w["peel"]).format(**names))), rng.choice(MAP),
             step(D, layer="ar", focus=place, focus_effect="despegado")),
        case("quitar", seen, say(w["off"]), "Se lo quito al mapa.", step(E, symbols="no"), history=past),
        case("idioma", ctx, foreign.format(**names), reply, step(tool, layer=target, **({"recipe": own} if tool == A else {"symbols": "%s:%s" % (own, area)})), lang=lang)]
