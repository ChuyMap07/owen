"""Piezas comunes de las familias de ejemplos (`familias_*.py`): pasos, casos y las líneas del contexto de QGIS."""
from types import SimpleNamespace


def step(tool, **args):
    return {"tool": tool, "args": {k: v for k, v in args.items() if v is not None}}


def case(topic, context, request, reply, *steps, lang="es", history=()):
    """history = (contexto, petición, [pasos], {"message": resultado, "reply": lo que contestó Owen}) de la petición anterior."""
    return SimpleNamespace(topic=topic, context=context, request=request, reply=reply, steps=list(steps), lang=lang, history=history)


def project(rng, layers, crs=None, extra="", layouts="ninguno"):
    """Contexto con las capas (nombre, id, tipo, campos) como lo escribe el complemento."""
    crs = crs or rng.choice(("EPSG:32614", "EPSG:32613", "EPSG:6372", "EPSG:4326"))
    lines = ["SRC del mapa: %s" % crs, "Capas:"]
    for name, lid, kind, fields in layers:
        if kind == "raster":
            lines.append("- %s [id=%s] raster, SRC %s, visible, %s" % (name, lid, crs, fields or "1 banda"))
        else:
            lines.append("- %s [id=%s] vector/%s, SRC %s, visible, %d entidades, campos: %s" % (
                name, lid, kind, crs, rng.randint(3, 900), fields or "id:Integer64, nombre:String"))
    return "\n".join(lines + ([extra] if extra else []) + ["Layouts: " + layouts]) + "\n"


def cap(rng, text):
    """Mayúscula inicial sólo a veces: así escribe la gente en el chat."""
    first = 1 if text[:1] in "¿¡" else 0
    return text[:first] + text[first].upper() + text[first + 1:] if rng.random() < 0.6 else text


def layer_id(rng, name):
    """Un id como los de QGIS («Rios_3_7f9c…»): con ids fijos el modelo podría aprendérselos en vez de leerlos del contexto."""
    plain = "".join(c if c.isascii() and c.isalnum() else "_" for c in name)
    return "%s_%08x" % (plain, rng.getrandbits(32))
