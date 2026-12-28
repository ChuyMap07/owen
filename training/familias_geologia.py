"""Ejemplos de la geología del SGM (2.65.0): rumbos y echados, estructuras y los informes de cada carta.

La idea que debe aprender: lo que ya está descargado (el contexto lo dice) se carga; lo que no, se descarga primero. Los informes en PDF se leen
sólo si la persona los pide.
"""
from ejemplos import cap, case, project, step

PREFIX = "geologia_"
TOPICS = ("datos", "reciente", "varias_capas", "informes", "bajar_y_cargar", "sin_clave", "idioma", "alteracion")
LOAD, GET = "load_sgm_layers", "download_sgm_charts"
OK = ("Cargo lo que ya está descargado.", "Abro esas capas de la carta.", "Va, las pongo arriba de la lista.")
ASK = "¿De qué carta? Dime su clave, por ejemplo G14-C67."
DATA, FAULTS, UNITS, ALTERED = "datos estructurales", "estructuras", "contactos", "alteración"
ZONES = (("las zonas de alteración", "la alteración"), ("las zonas alteradas",), ("lo que el SGM rayó como alteración",))

WORDS = (
    dict(data=("los rumbos y echados", "los datos estructurales", "las mediciones de rumbo y echado"), load=("carga {x} de {c}", "pon en el mapa {x} de la carta {c}", "quiero ver {x} de {c}"),
         last=("carga {x} de la carta geológica", "abre {x} de la carta geológica más reciente"), both=("las fallas y los rumbos y echados", "las estructuras con sus datos estructurales"),
         reports=("descarga la carta geológica {c} y lee también sus informes", "baja la {c} del SGM con los rumbos y echados de los informes")),
    dict(data=("las actitudes de las capas (rumbo y echado)",), load=("agrega {x} de {c}",), last=("muestra {x} de la última carta geológica que bajé",), both=("las fallas junto con los echados",),
         reports=("trae la geología de {c}, informes incluidos",)),
    dict(data=("los echados",), load=("abre {x} que trae {c}",), last=("enséñame {x} de mi carta del SGM",), both=("los pliegues y fallas con sus echados",),
         reports=("consigue la {c} del Servicio Geológico y aprovecha las tablas de sus informes",)),
)
FOREIGN = (("en", "load the structural data of chart {c}", "I'll open the strikes and dips of that chart."), ("pt", "carregue os dados estruturais da carta {c}", "Abro os dados estruturais dessa carta."),
           ("fr", "charge les données structurales de la carte {c}", "J'ouvre les données structurales de cette carte."))


def _context(rng, codes, i=0):
    return project(rng, [("Muestras %d" % i, "mue%d" % i, "Point", "roca:String")], extra="Cartas geológicas del SGM descargadas: %s; la más reciente: %s" % (", ".join(codes), codes[-1]))


def _code(rng):
    return "%s%d-%s%d%d" % (rng.choice("EFGHI"), rng.randint(11, 16), rng.choice("ABCD"), rng.randint(1, 8), rng.randint(1, 9))


def reserved():
    import random
    rng = random.Random(6)
    ctx = _context(rng, ["H13-A25", "F14-C39"])
    return [
        case("datos", ctx, "¿Hacia dónde se inclinan las capas en la H13-A25? Ponme los símbolos.", OK[1], step(LOAD, what=DATA, codes=["H13-A25"])),
        case("reciente", ctx, "De la geológica que bajé al último, ábreme los rumbos.", OK[0], step(LOAD, what=DATA, codes=["F14-C39"])),
        case("varias_capas", ctx, "De la H13-A25 necesito fallas y echados, sin los polígonos.", OK[2], step(LOAD, what=FAULTS + ", " + DATA, codes=["H13-A25"])),
        case("informes", ctx, "Bájame la geológica G13-B22 y saca de sus informes todas las mediciones que tengan.", "Descargo la carta y leo sus informes.",
             step(GET, codes=["G13-B22"], reports=True)),
        case("bajar_y_cargar", ctx, "No tengo la E14-B51 del SGM; bájala, me urgen sus rumbos y echados.", "Descargo la carta; al vectorizarla salen sus rumbos y echados.",
             step(GET, codes=["E14-B51"])),
        case("sin_clave", project(rng, [("Sondeos", "son", "Point", "")]), "Necesito los rumbos y echados del SGM.", ASK),
        case("idioma", ctx, "Show me the strikes and dips of H13-A25", "I'll open the structural data of that chart.", step(LOAD, what=DATA, codes=["H13-A25"]), lang="en"),
        case("alteracion", ctx, "De la H13-A25 enséñame dónde marcó el SGM roca alterada.", OK[1], step(LOAD, what=ALTERED, codes=["H13-A25"]))]


def examples(split, i, rng):
    w = WORDS[split]
    have = [_code(rng), _code(rng)]
    new = _code(rng)
    ctx = _context(rng, have, i)
    empty = project(rng, [("Muestras %d" % i, "mue%d" % i, "Point", "roca:String")])
    code = rng.choice(have)
    say = lambda text_, **k: cap(rng, text_.format(**k))  # noqa: E731
    lang, text, reply = FOREIGN[(i + split) % 3]
    return [
        case("datos", ctx, say(rng.choice(w["load"]), x=rng.choice(w["data"]), c=code), rng.choice(OK), step(LOAD, what=DATA, codes=[code])),
        case("reciente", ctx, say(rng.choice(w["last"]), x=rng.choice(w["data"])), rng.choice(OK), step(LOAD, what=DATA, codes=[have[-1]])),
        case("varias_capas", ctx, say(rng.choice(w["load"]), x=rng.choice(w["both"]), c=code), rng.choice(OK), step(LOAD, what=FAULTS + ", " + DATA, codes=[code])),
        case("informes", ctx, say(rng.choice(w["reports"]), c=new), "Descargo la carta y leo también sus informes.", step(GET, codes=[new], reports=True)),
        case("bajar_y_cargar", ctx, say(rng.choice((("descarga {x} de la carta geológica {c}", "baja del SGM {x} de {c}"), ("consigue {x} de {c}, no la he bajado",), ("me falta la {c}: quiero {x} del SGM",))[split]),
                                        x=rng.choice(w["data"]), c=new), "Descargo la carta; al vectorizarla salen sus rumbos y echados.", step(GET, codes=[new])),
        case("sin_clave", empty, say(rng.choice(w["last"]), x=rng.choice(w["data"] + w["both"])), ASK),
        case("idioma", ctx, text.format(c=code), reply, step(LOAD, what=DATA, codes=[code]), lang=lang),
        case("alteracion", ctx, say(rng.choice(w["load"]), x=rng.choice(ZONES[split]), c=code), rng.choice(OK), step(LOAD, what=ALTERED, codes=[code]))]
