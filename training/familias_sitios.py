"""Ejemplos del estudio de ubicación (2.59.0): «¿dónde conviene poner una clínica en Reynosa?» → site_study.

Misma forma que `familias_animacion.py`; `preparar_mapas.py` lo suma solo. La idea que debe aprender: con el servicio y el
municipio basta (la herramienta consigue la población, los servicios que ya existen y las vías); se agregan sólo las capas,
pesos o radio que la persona menciona; si falta el lugar, se pregunta; en otro país se usa la capa de población del proyecto.
"""

from ejemplos import layer_id

PREFIX = "sitios_"
TOPICS = ("municipio", "capa_propia", "alternativas", "evitar", "pesos", "radio", "sin_lugar", "asistente")
TOOL = "site_study"
OK = ("Consigo los datos que faltan y comparo las zonas.", "Reviso población, servicios existentes y vías para recomendar zonas.",
      "Hago el estudio de ubicación con datos abiertos.")
ASK = "¿En qué municipio? Por ejemplo «Reynosa, Tamaulipas». En otro país, dime qué capa de polígonos tiene la población."

# split → frases, servicios y lugares. Nada se repite entre train, val y test.
WORDS = (
    dict(ask=("¿dónde conviene poner {s}{p}?", "¿dónde hace falta {s}{p}?", "encuentra las mejores zonas para {s}{p}",
              "¿qué lugares recomiendas para abrir {s}{p}?", "busca un buen lugar para {s}{p}", "¿dónde pondrías {s}{p}?"),
         services=(("una clínica", "clinica"), ("una guardería", "guarderia"), ("una primaria", "primaria"), ("un parque", "parque"),
                   ("una farmacia", "farmacia"), ("una estación de bomberos", "bomberos"), ("una biblioteca", "biblioteca")),
         towns=(("Reynosa", "Tamaulipas"), ("Celaya", "Guanajuato"), ("Tepic", "Nayarit"), ("Saltillo", "Coahuila"),
                ("Uruapan", "Michoacán"), ("Tapachula", "Chiapas")),
         zones=(("Barrios", "POBLACION"), ("Comunas", "HAB_2024"), ("Distritos", "POB_TOTAL")),
         sites=("Terrenos disponibles", "Predios municipales"), avoid=("Zonas inundables", "Áreas de riesgo"),
         plan=("abre la ventana para priorizar sitios", "quiero comparar escenarios de mis sitios con ventana")),
    dict(ask=("ayúdame a escoger dónde construir {s}{p}", "¿cuál sería la mejor ubicación para {s}{p}?"),
         services=(("un mercado", "mercado"), ("una secundaria", "secundaria")),
         towns=(("Irapuato", "Guanajuato"), ("Tuxpan", "Veracruz")), zones=(("Parroquias", "PERSONAS"), ("Sectores", "RESIDENTES")),
         sites=("Lotes baldíos",), avoid=("Pendientes fuertes",), plan=("muéstrame el asistente de priorización de sitios",)),
    dict(ask=("haz un estudio de ubicación para {s}{p}", "propón lugares para instalar {s}{p}"),
         services=(("un hospital", "hospital"), ("una preparatoria", "preparatoria"), ("un centro deportivo", "deportivo")),
         towns=(("Lázaro Cárdenas", "Michoacán"), ("Delicias", "Chihuahua")), zones=(("Corregimientos", "HABITANTES_18"), ("Radios", "PERS")),
         sites=("Inmuebles en venta",), avoid=("Derecho de vía",), plan=("quiero el panel donde se ordenan sitios con pesos",)),
)


def step(tool, **args):
    return {"tool": tool, "args": args}


def _line(name, lid, geom, fields):
    """Como la escribe el complemento en su contexto."""
    return "- %s [id=%s] vector/%s, visible, campos: %s" % (name, lid, geom, ", ".join(fields))


def reserved():
    context = "\n".join((
        "SRC del mapa: EPSG:4326", "Capas:",
        _line("Manzaneros de Rosario", "manz", "MultiPolygon", ("radio:String", "censados:Integer")),
        _line("Galpones en alquiler", "galp", "Point", ("direccion:String",)),
        _line("Humedales", "hum", "MultiPolygon", ("tipo:String",)), _line("Ríos", "rio", "LineString", ("nombre:String",))))
    return context, [
        ("municipio", "En Fresnillo hay gente que viaja lejos al doctor: ¿dónde haría falta un centro de salud?", OK[1],
         [step(TOOL, service="clinica", place="Fresnillo")]),
        ("capa_propia", "Con los Manzaneros de Rosario y sus censados, ¿dónde conviene un jardín de niños?", OK[0],
         [step(TOOL, service="preescolar", population="manz", field="censados")]),
        ("alternativas", "Tengo los Galpones en alquiler: ¿cuál conviene más para una farmacia, según los censados de los Manzaneros?", OK[1],
         [step(TOOL, service="farmacia", population="manz", field="censados", sites="galp")]),
        ("evitar", "¿Dónde conviene un mercado en Guaymas, Sonora, sin tocar los Humedales?", OK[2],
         [step(TOOL, service="mercado", place="Guaymas", state="Sonora", exclude="hum")]),
        ("pesos", "¿Dónde pondrían una casa para adultos mayores en Tehuacán? Que la población pese 70, la lejanía 20 y las vías 10.", OK[0],
         [step(TOOL, service="adultos_mayores", place="Tehuacán", weights=[70, 20, 10])]),
        ("radio", "Dame los 8 mejores lugares para un parque en Colima, Colima, pensando en gente que camina 400 m.", OK[1],
         [step(TOOL, service="parque", place="Colima", state="Colima", radius_m=400, count=8)]),
        ("sin_lugar", "Me encargaron decidir dónde poner una gasolinera, ¿me ayudas?", ASK, []),
        ("asistente", "Ábreme el asistente para priorizar mis sitios a mano.", "Abro la evaluación de sitios.", [step("open_site_planner")])]


def examples(split, i, rng):
    w = WORDS[split]
    zone, field = rng.choice(w["zones"])
    zone, site, avoid = "%s %d" % (zone, i), "%s %d" % (rng.choice(w["sites"]), i), "%s %d" % (rng.choice(w["avoid"]), i)
    z, s, a, r = (layer_id(rng, name) for name in (zone, site, avoid, "Caminos %d" % i))
    lines = [_line(zone, z, "MultiPolygon", ("NOMBRE:String", field + ":Integer", "AREA:Real")),
             _line(site, s, "Point", ("clave:String", "precio:Real")), _line(avoid, a, "MultiPolygon", ("tipo:String",)),
             _line("Caminos %d" % i, r, "LineString", ("tipo:String",))]
    rng.shuffle(lines)
    context = "SRC del mapa: EPSG:%d\nCapas:\n%s" % (rng.choice((32614, 6372, 4326)), "\n".join(lines))

    def say(tail="", with_state=None):
        """(petición, args): el lugar va con su estado la mitad de las veces."""
        words, key = rng.choice(w["services"])
        town, state = rng.choice(w["towns"])
        full = rng.random() < 0.5
        text = rng.choice(w["ask"]).format(s=words, p=" en %s%s" % (town, ", " + state if full else ""))
        return _case(text, tail, rng), dict(service=key, place=town, **({"state": state} if full else {}))

    def own(tail=""):
        words, key = rng.choice(w["services"])
        return _case(rng.choice(w["ask"]).format(s=words, p=""), tail, rng), dict(service=key, population=z, field=field)

    pop = rng.choice((50, 60, 70))
    far = rng.choice((20, 30))
    radius, count = rng.choice((400, 500, 800, 1500, 2000)), rng.choice((3, 4, 8, 10))
    out = []
    q, args = say()
    out.append(("municipio", q, rng.choice(OK), [step(TOOL, **args)]))
    variar = split == 0 and i % 2 == 1
    q, args = own(" Usa el campo %s de %s como población" % (field, zone) if variar else " Usa la población de %s" % zone)
    out.append(("capa_propia", q, rng.choice(OK), [step(TOOL, **args)]))
    q, args = own(" Elige entre %s según %s en %s" % (site, field, zone) if variar
                  else " Compara los puntos de %s con la población de %s" % (site, zone))
    out.append(("alternativas", q, rng.choice(OK), [step(TOOL, **args, sites=s)]))
    q, args = say(" Evita %s" % avoid)
    out.append(("evitar", q, rng.choice(OK), [step(TOOL, **args, exclude=a)]))
    weights = (pop, far, 100 - pop - far)
    q, args = say(" Asigna %d a población, %d a distancia y %d al acceso por vías" % weights if variar
                  else " Población %d %%, lejanía %d %% y vías %d %%" % weights)
    out.append(("pesos", q, rng.choice(OK), [step(TOOL, **args, weights=[pop, far, 100 - pop - far])]))
    q, args = say(" Quiero %d opciones en un radio de %d metros" % (count, radius) if variar
                  else " Radio de %d m y dame %d zonas" % (radius, count))
    out.append(("radio", q, rng.choice(OK), [step(TOOL, **args, radius_m=radius, count=count)]))
    words, _key = rng.choice(w["services"])
    out.append(("sin_lugar", _case(rng.choice(w["ask"]).format(s=words, p=""), "", rng), ASK, []))
    out.append(("asistente", rng.choice(w["plan"]), "Abro la evaluación de sitios.", [step("open_site_planner")]))
    return context, out


def _case(text, tail, rng):
    text = text[0].upper() + text[1:] if rng.random() < 0.5 else text
    return text + ("." if tail and text[-1] != "?" else "") + tail
