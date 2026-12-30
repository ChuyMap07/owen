"""Trabajos de varios pasos en una sola petición: recortar y luego medir, contar y luego pintar, filtrar, juntar, restar…

La idea que debe aprender: partir la petición en pasos y pasar la capa que sale de uno al siguiente con `{paso-N.1}` = «la primera capa
que dio el paso de N antes» (N se cuenta hacia atrás desde el paso que la usa; ver core/procedures.py). Los pasos que trabajan sobre la
misma capa (superficie, campo nuevo, estilo) no dan otra: el siguiente cuenta hasta el paso que la creó. `Plan` hace esa cuenta, así que los
ejemplos no se pueden equivocar. `pruebas/qgis_local/cadenas_t.py` los ejecuta en QGIS.

Los nombres, los campos y las frases se reparten: lo que se examina no se vio al entrenar. Ninguna sale de `examen/`.
"""
import random

from ejemplos import cap, case, layer_id, project, step

PREFIX = "cadenas_"
TOPICS = ("recorte", "filtro", "cercania", "conteo", "resta", "cruce", "pendiente", "altura", "imagen", "union", "tasa", "entregar", "falta", "sigue")
DESCRIBE = True


class Out:
    """La capa (o el layout) que dará un paso del plan."""

    def __init__(self, at, what):
        self.at, self.what = at, what


class Plan:
    def __init__(self):
        self.steps, self.said = [], []

    def add(self, said, tool, what=".1", **args):
        here = len(self.steps)

        def text(v):
            if isinstance(v, Out):
                return "{paso-%d%s}" % (here - v.at, v.what)
            return [text(x) for x in v] if isinstance(v, list) else v
        self.steps.append(step(tool, **{k: text(v) for k, v in args.items()}))
        self.said.append(said)
        return Out(here, what)

    def reply(self):
        body = self.said[0] if len(self.said) == 1 else ", ".join(self.said[:-1]) + " y " + self.said[-1]
        return "%s." % (body[:1].upper() + body[1:])


# (nombre, campo de texto, sus valores, campo numérico, cómo se dice el número)
WORDS = (
    dict(
        polys=(("Predios", "uso", ("comercial", "habitacional", "baldío"), "valor", "valor"), ("Parcelas", "cultivo", ("maíz", "sorgo", "alfalfa"), "rinde", "rendimiento"),
               ("Suelos", "clase", ("vertisol", "leptosol", "regosol"), "ph", "pH"), ("Rodales", "especie", ("pino", "encino", "oyamel"), "edad", "edad"),
               ("Concesiones mineras", "mineral", ("oro", "plata", "cobre"), "lote", "lote"), ("Manzanas", "nivel_soc", ("alto", "medio", "bajo"), "viviendas", "viviendas"),
               ("Humedales", "tipo", ("salino", "dulce", "costero"), "tirante", "tirante"), ("Unidades de riego", "sistema", ("goteo", "aspersión", "gravedad"), "volumen", "volumen")),
        zones=("Ejido San José", "Área de estudio", "Límite de la cuenca", "Zona núcleo", "Polígono del proyecto", "Valle bajo", "Perímetro urbano", "Fraccionamiento"),
        areas=(("Colonias", "habitantes"), ("Sectores", "pob_total"), ("Distritos", "personas"), ("Cuadrantes", "hogares"), ("Delegaciones", "poblacion")),
        points=(("Paraderos", "ruta", ("norte", "sur", "centro")), ("Pozos", "estado", ("activo", "clausurado")), ("Luminarias", "tipo", ("led", "sodio")), ("Talleres", "giro", ("mecánico", "herrería")),
                ("Viveros", "dueño", ("ejidal", "privado")), ("Estaciones de muestreo", "calidad", ("buena", "mala")), ("Tomas de agua", "servicio", ("diario", "tandeado"))),
        lines=("Canales", "Ductos", "Brechas", "Líneas eléctricas", "Arroyos", "Vías del tren"), dems=("MDE", "Terreno", "CEM 15 m", "Elevación"), images=("Sentinel marzo", "Landsat 2023", "Escena seca"),
        then=(" y luego ", ", después ", " y ", ", luego ", ", y ya con eso ", ". Luego ", ". Después "), last=(" y al final ", " y ", ", y por último ", " y luego "), start=("", "", "", "oye, ", "primero ", "necesito que me ayudes: "),
        clip=("recorta {a} con {z}", "corta {a} al límite de {z}", "deja sólo la parte de {a} que está en {z}", "saca {a} nada más dentro de {z}", "recórtame {a} a {z}"),
        area=("calcula su superficie en hectáreas", "ponle a cada polígono sus hectáreas", "mide cuántas hectáreas tiene cada polígono", "agrega el área en hectáreas"),
        color=("píntalo por {f}", "colorea el resultado según {f}", "clasifícalo por {f}", "ponle colores por {f}"), flat=("ponlo en {c}", "píntalo de {c}", "deja el resultado en {c}"),
        only=("saca {a} con {f} {v} en otra capa", "separa de {a} los de {f} {v}", "filtra {a} donde {f} sea {v} y hazlo capa", "extrae de {a} todo lo que tenga {f} {v}"),
        more=("saca de {a} los que pasan de {n} en {f}", "separa los de {a} con {f} mayor a {n}", "extrae {a} con más de {n} de {f}"),
        ring=("hazles un buffer de {m} m", "ponles una franja de {m} metros", "traza {m} m alrededor", "dales un radio de {m} metros"), center=("conviértelos en puntos", "saca sus centroides", "pon un punto en el centro de cada uno"),
        near=("busca qué {p} quedan a menos de {m} m de {l}", "encuentra los {p} a {m} metros o menos de {l}", "saca los {p} que están cerca de {l}, hasta {m} m"),
        strip=("quiero la parte de {a} que cae en una franja de {m} m a los lados de {l}", "saca lo de {a} que esté dentro de los {m} m junto a {l}", "¿qué pedazos de {a} quedan en los {m} metros pegados a {l}? hazme la capa"),
        count=("cuenta cuántos {p} hay en cada polígono de {a}", "ponle a {a} el número de {p} que tiene dentro", "suma los {p} por cada polígono de {a}"), shade=("píntalo de menos a más", "haz un mapa graduado con ese conteo", "colorea según cuántos hay", "que se vea por color dónde hay más"), tone=("píntalo por ese valor", "colorea según ese dato", "ponle colores de menos a más por ese valor"),
        minus=("quítale a {z} lo que esté a menos de {m} m de {l}", "deja de {z} sólo lo que quede a más de {m} m de {l}", "a {z} réstale una franja de {m} metros alrededor de {l}"),
        cross=("cruza {a} con {b}", "sobrepón {a} y {b}", "intersecta {a} con {b}"), total=("dime cuántas hectáreas suma cada {f}", "dame el total de hectáreas por {f}", "súmame las hectáreas por {f}"),
        slope=("saca la pendiente en porcentaje de {d}", "calcula la pendiente en % con {d}", "haz el mapa de pendientes en porcentaje de {d}"), classes=("clasifícala en {b} %", "divídela en rangos con cortes en {b}", "agrúpala con cortes en {b} por ciento"),
        vector=("pásala a polígonos", "conviértela a vector", "hazla polígonos"), height=("calcula la altura media de {d} en cada polígono de {a}", "ponle a {a} la altitud promedio sacada de {d}", "saca con {d} la elevación media de cada polígono de {a}"),
        isolines=("genera curvas de nivel cada {m} m con {d}", "saca de {d} curvas a cada {m} metros"), label=("etiquétalas con su altura", "ponles la cota como etiqueta", "que se lea la elevación en cada una"),
        green=("calcula el NDVI de {i} (rojo en la banda {r}, infrarrojo en la {n})", "saca el índice de vegetación de {i}, con la banda {n} de infrarrojo y la {r} de rojo"), mean=("saca el promedio en cada polígono de {a}", "dame la media por polígono de {a}", "promédialo por {a}"),
        join=("junta {a} con {b}", "une en una sola capa {a} y {b}", "combina las capas {a} y {b}"), melt=("disuélvela por {f}", "funde los polígonos que tengan el mismo {f}", "agrupa los polígonos por {f}"),
        rate=("¿cuántos {p} hay por cada {k} de {f} en {a}? píntalo", "quiero un mapa de {p} por cada {k} de {f} en {a}", "calcula la tasa de {p} por {k} de {f} para {a} y coloréala"),
        sheet=("arma el mapa con título «{t}»", "haz el layout titulado «{t}»", "prepara la lámina «{t}»"), out=("expórtalo a {e}", "sácamelo en {e}", "guárdalo como {e}"), save=("guárdalo en {e}", "expórtalo como {e}"),
        lost=(("recorta {a} con la capa de reservas y calcula las hectáreas", "No veo una capa de reservas en el proyecto. ¿Con cuál recorto {a}?"), ("haz un buffer a {l} y réstaselo a {z}", "¿De qué distancia hago el buffer de {l}?"),
              ("saca la pendiente y clasifícala en tres rangos", "No hay un modelo de elevación abierto. ¿Lo cargas o te bajo uno?"), ("junta {a} con la otra y disuélvela", "¿Con cuál capa junto {a}?")),
        titles=("Avance de campo", "Zona sur", "Diagnóstico", "Plano de trabajo", "Resultados")),
    dict(
        polys=(("Corrales", "ganado", ("bovino", "ovino"), "cabezas", "cabezas"), ("Lotes", "estatus", ("vendido", "libre"), "precio", "precio")), zones=("Rancho El Mezquite", "Zona federal"), areas=(("Barrios", "residentes"),),
        points=(("Antenas", "banda", ("4G", "5G")), ("Kioscos", "giro", ("comida", "revistas"))), lines=("Acequias", "Senderos"), dems=("Relieve",), images=("Escena abril",),
        then=(", acto seguido ", "; con eso "), last=(" y para acabar ",), start=("",), clip=("quédate con lo de {a} que cae en {z}",), area=("añade una columna con las hectáreas",), color=("dale un color a cada {f}",), flat=("dale color {c}",),
        only=("haz una capa con {a} de {f} {v}",), more=("aparta {a} con {f} arriba de {n}",), ring=("rodéalos con {m} m",), center=("redúcelos a su centro",), near=("dime cuáles {p} están a no más de {m} m de {l} y sepáralos",),
        strip=("recorta {a} a los {m} m que rodean a {l}",), count=("averigua cuántos {p} caen en cada uno de {a}",), shade=("represéntalo con tonos según el número",), tone=("dale tonos según lo que salga",), minus=("descuenta de {z} los {m} m vecinos a {l}",), cross=("encima {a} con {b}",),
        total=("reporta las hectáreas de cada {f}",), slope=("obtén de {d} la pendiente en porcentaje",), classes=("sepárala en clases: {b}",), vector=("vectorízala",), height=("con {d} averigua a qué altura media está cada uno de {a}",),
        isolines=("dibuja con {d} isolíneas cada {m} m",), label=("escríbeles la altura",), green=("con {i} haz el NDVI (rojo = {r}, infrarrojo = {n})",), mean=("resume su media por {a}",), join=("pega {a} y {b} en una capa",), melt=("deja un solo polígono por {f}",),
        rate=("mapa de {a} con los {p} que tocan por cada {k} de {f}",), sheet=("monta una lámina que diga «{t}»",), out=("mándalo a {e}",), save=("déjalo en un {e}",),
        lost=(("quítale a {z} la franja de {l} y mide lo que queda", "¿De cuántos metros es la franja de {l}?"),), titles=("Propuesta norte",)),
    dict(
        polys=(("Invernaderos", "producto", ("tomate", "pepino"), "charolas", "charolas"), ("Sepulturas", "tramo", ("antiguo", "nuevo"), "fosas", "fosas"), ("Dunas", "cobertura", ("fija", "móvil"), "alto_m", "alto")),
        zones=("Bahía interior", "Hacienda vieja"), areas=(("Comarcas", "vecinos"), ("Parroquias", "fieles")), points=(("Buzones", "color", ("rojo", "verde")), ("Boyas", "señal", ("fija", "intermitente"))), lines=("Teleféricos", "Murallas"),
        dems=("Altimetría",), images=("Toma satelital",), then=(", ya que esté, ", " y enseguida "), last=(" y de remate ", " y para terminar "), start=("", "a ver, "), clip=("de {a} me interesa nada más lo que pisa {z}: córtalo",),
        area=("que cada pedazo traiga sus hectáreas",), color=("que se distinga con colores cada {f}",), flat=("lo quiero en {c}",), only=("aparta en una capa nueva lo de {a} que tenga {v} en {f}",), more=("me quedo con {a} que superan {n} de {f}, en capa aparte",),
        ring=("márcales un área de {m} m a la redonda",), center=("déjalos como puntito central",), near=("¿cuáles {p} tienen {l} a {m} m o menos? ponlos en su capa",), strip=("de {a} sólo ocupo la faja de {m} m que acompaña a {l}",),
        count=("anota en {a} cuántos {p} le tocan a cada quien",), shade=("que los que tienen más salgan más oscuros",), tone=("que los valores altos resalten con color",), minus=("de {z} descarta todo lo que diste {m} m o menos de {l}",), cross=("empalma {a} y {b} para ver dónde coinciden",),
        total=("quiero saber las hectáreas que junta cada {f}",), slope=("a partir de {d} dame qué tan inclinado está el terreno, en porcentaje",), classes=("pártela en grupos, cortando en {b}",), vector=("déjala como capa de polígonos",),
        height=("¿a qué altitud promedio está cada quien en {a}? usa {d}",), isolines=("con {d} traza las curvas, una cada {m} metros",), label=("que lleven escrito a qué altura van",), green=("mide lo verde en {i} con NDVI, rojo banda {r} e infrarrojo banda {n}",),
        mean=("ponle a cada uno de {a} su valor medio",), join=("haz de {a} y {b} una capa única",), melt=("borra las divisiones entre los que comparten {f}",), rate=("compara {a} por sus {p} entre cada {k} de {f}, con colores",),
        sheet=("ponlo en una hoja con el letrero «{t}»",), out=("entrégamelo en {e}",), save=("lo necesito en {e}",),
        lost=(("aparta lo de {a} que esté cerca de {l} y dame las hectáreas", "¿A qué distancia de {l} cuenta como cerca?"), ("empalma {a} con los cenotes y pinta lo que salga", "No hay una capa de cenotes en el proyecto. ¿Con cuál la cruzo?")), titles=("Informe de obra",)),
)
COLORS = (("rojo", "azul", "verde", "naranja", "morado", "amarillo"), ("gris", "rosa"), ("café", "turquesa"))
SHORT = {"gpkg": ("GeoPackage", "gpkg"), "shp": ("shapefile", "shp"), "geojson": ("GeoJSON", "geojson")}


def _expr(field, value):
    return '"%s" = \'%s\'' % (field, value)


def _world(split, i, rng):
    """Un proyecto al azar: dos capas de polígonos, zona, áreas con habitantes, puntos, líneas y ráster."""
    w = WORDS[split]
    tag = rng.choice(("", "", " %d" % rng.randint(1, 30), " " + rng.choice(("norte", "sur", "2021", "2024", "final"))))
    first, second = rng.sample(w["polys"], 2)
    area, pop = rng.choice(w["areas"])
    point, pfield, pvalues = rng.choice(w["points"])
    names = dict(a=first[0] + tag, b=second[0], z=rng.choice(w["zones"]), c=area + rng.choice(("", tag)), p=point, l=rng.choice(w["lines"]), d=rng.choice(w["dems"]), i=rng.choice(w["images"]))
    ids = {k: layer_id(rng, n) for k, n in names.items()}
    lines = [(names["a"], ids["a"], "MultiPolygon", "id:Integer64, %s:String, %s:Real" % (first[1], first[3])), (names["b"], ids["b"], "MultiPolygon", "id:Integer64, %s:String, %s:Real" % (second[1], second[3])),
             (names["z"], ids["z"], "Polygon", "id:Integer64, nombre:String"), (names["c"], ids["c"], "MultiPolygon", "clave:String, nombre:String, %s:Integer" % pop),
             (names["p"], ids["p"], "Point", "id:Integer64, %s:String" % pfield), (names["l"], ids["l"], "MultiLineString", "id:Integer64, nombre:String"),
             (names["d"], ids["d"], "raster", "1 banda"), (names["i"], ids["i"], "raster", "%d bandas" % rng.choice((6, 7, 10)))]
    rng.shuffle(lines)
    ctx = project(rng, lines, rng.choice(("EPSG:32614", "EPSG:32613", "EPSG:6372", "EPSG:32615")))
    return w, first, second, (pop, pfield, pvalues), names, ids, ctx, lines


def examples(split, i, rng):
    def world(*_):
        return _world(split, i, rng)

    def one(key, **k):
        return rng.choice(w[key]).format(**k)

    def glue(*parts, start=None):
        """Une las partes de la petición como se escribe en el chat."""
        text = (rng.choice(w["start"]) if start is None else start) + parts[0]
        for n, p in enumerate(parts[1:]):
            g = rng.choice(w["last"] if n == len(parts) - 2 and n else w["then"])
            if text[-1] in "?.":
                g = " " + g.lstrip(" .,;").removeprefix("y ").strip() + " "
            text += g + (p[:1].upper() + p[1:] if g.endswith(". ") else p)
        return cap(rng, text)

    def made(topic, plan, text, history=()):
        return case(topic, ctx, text, plan.reply(), *plan.steps, history=history)

    def finish(plan, out, parts, field):
        """Cómo acaba el trabajo: superficie, color, archivo, o dos de ellos."""
        kind = rng.choice(("area", "color", "flat", "area+color", "area+save", "area+total"))
        if "area" in kind:
            parts.append(one("area"))
            plan.add("calculo las hectáreas", "polygon_areas", layer=out, units="ha")
        if "color" in kind:
            parts.append(one("color", f=field))
            plan.add("la pinto por %s" % field, "set_style", layer=out, kind="categorized", field=field)
        if "total" in kind:
            parts[-1] = one("total", f=field)
            plan.add("sumo por %s" % field, "summarize_by_field", layer=out, group_field=field, value_field="area_ha", stat="suma")
        if kind == "flat":
            c = rng.choice(COLORS[split])
            parts.append(one("flat", c=c))
            plan.add("la pinto de %s" % c, "set_style", layer=out, kind="simple", color=c)
        if "save" in kind:
            f = rng.choice(list(SHORT))
            parts.append(one("save", e=rng.choice(SHORT[f])))
            plan.add("la guardo", "export_layer", layer=out, format=f)

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p = Plan()                                                                                  # recortar y seguir con lo recortado
    parts = [one("clip", a=N["a"], z=N["z"])]
    finish(p, p.add("recorto %s con %s" % (N["a"], N["z"]), "clip_layer", layer=I["a"], mask=I["z"]), parts, A[1])
    yield made("recorte", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p = Plan()                                                                                  # sacar unos y trabajar con ellos
    if rng.random() < 0.6:
        v = rng.choice(A[2])
        parts, expr = [one("only", a=N["a"], f=A[1], v=v)], _expr(A[1], v)
    else:
        n = rng.choice((5, 10, 20, 50, 100, 250))
        parts, expr = [one("more", a=N["a"], f=A[4], n=n)], '"%s" > %d' % (A[3], n)
    out = p.add("separo lo que pides de %s" % N["a"], "extract_to_new_layer", layer=I["a"], expression=expr)
    r = rng.random()
    if r < 0.4:
        m = rng.choice((50, 100, 150, 250, 400, 800))
        parts.append(one("ring", m=m))
        out = p.add("hago el buffer de %d m" % m, "buffer_layer", layer=out, distance=m, unit="m")
    elif r < 0.7:
        parts.append(one("clip", a="eso", z=N["z"]))
        out = p.add("recorto con %s" % N["z"], "clip_layer", layer=out, mask=I["z"])
    else:
        parts.append(one("center"))
        out = p.add("saco los centroides", "centroids", layer=out)
    if rng.random() < 0.5:
        c = rng.choice(COLORS[split])
        parts.append(one("flat", c=c))
        p.add("lo pinto de %s" % c, "set_style", layer=out, kind="simple", color=c)
    yield made("filtro", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p, m = Plan(), rng.choice((100, 200, 300, 350, 500, 750, 1000, 1500))                        # cerca de una línea
    if rng.random() < 0.5:
        parts = [one("near", p=N["p"], l=N["l"], m=m)]
        out = p.add("busco los %s a %d m o menos de %s" % (N["p"], m, N["l"]), "near_features", layer=I["p"], near_layer=I["l"], distance_m=m)
        c = rng.choice(COLORS[split])
        if rng.random() < 0.5:
            parts.append(one("flat", c=c))
            p.add("los pinto de %s" % c, "set_style", layer=out, kind="simple", color=c)
        else:
            parts.append(one("color", f=pf))
            p.add("los pinto por %s" % pf, "set_style", layer=out, kind="categorized", field=pf)
    else:
        parts = [one("strip", a=N["a"], l=N["l"], m=m)]
        band = p.add("hago la franja de %d m de %s" % (m, N["l"]), "buffer_layer", layer=I["l"], distance=m, unit="m", dissolve=True)
        out = p.add("recorto %s con ella" % N["a"], "clip_layer", layer=I["a"], mask=band)
        if rng.random() < 0.6:
            finish(p, out, parts, A[1])
    yield made("cercania", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p, points, parts = Plan(), I["p"], []                                                        # contar por polígono y pintarlo
    what = N["p"]
    if rng.random() < 0.3:
        v = rng.choice(pv)
        parts.append(one("only", a=N["p"], f=pf, v=v))
        points, what = p.add("separo los de %s %s" % (pf, v), "extract_to_new_layer", layer=I["p"], expression=_expr(pf, v)), "que salgan"
    parts += [one("count", p=what, a=N["c"]), one("shade")]
    out = p.add("cuento los %s por polígono" % N["p"], "count_points_in_polygons", points=points, polygons=I["c"])
    p.add("lo pinto por el conteo", "set_style", layer=out, kind="graduated", field="conteo")
    yield made("conteo", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p, m = Plan(), rng.choice((50, 100, 200, 300, 500, 1000))                                    # lo que queda lejos
    band = p.add("hago la franja de %d m de %s" % (m, N["l"]), "buffer_layer", layer=I["l"], distance=m, unit="m", dissolve=True)
    out = p.add("se la quito a %s" % N["z"], "difference_layers", layer=I["z"], overlay=band)
    parts = [one("minus", z=N["z"], l=N["l"], m=m)]
    if rng.random() < 0.6:
        parts.append(one("area"))
        p.add("mido lo que queda", "polygon_areas", layer=out, units="ha")
    yield made("resta", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p, f = Plan(), rng.choice((A[1], B[1]))                                                     # cruzar y sumar
    out = p.add("cruzo %s con %s" % (N["a"], N["b"]), "intersect_layers", layer=I["a"], overlay=I["b"])
    p.add("calculo las hectáreas", "polygon_areas", layer=out, units="ha")
    p.add("las sumo por %s" % f, "summarize_by_field", layer=out, group_field=f, value_field="area_ha", stat="suma")
    yield made("cruce", p, glue(one("cross", a=N["a"], b=N["b"]), one("total", f=f)))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p, dem, parts = Plan(), I["d"], []                                                          # pendiente por clases
    said = N["d"]
    if rng.random() < 0.35:
        parts.append(one("clip", a=N["d"], z=N["z"]))
        dem, said = p.add("recorto %s con %s" % (N["d"], N["z"]), "clip_layer", layer=I["d"], mask=I["z"]), "eso"
    cuts = rng.choice(([5, 15, 30], [10, 25], [3, 8, 15, 30], [15, 45], [2, 6, 12, 25], [8, 20, 40]))
    out = p.add("calculo la pendiente", "slope", dem=dem, unit="porcentaje")
    out = p.add("la clasifico", "reclassify_raster", layer=out, breaks=cuts)
    parts += [one("slope", d=said), one("classes", b=", ".join(map(str, cuts[:-1])) + " y %d" % cuts[-1])]
    if rng.random() < 0.6:
        parts.append(one("vector"))
        out = p.add("la paso a polígonos", "raster_to_polygons", layer=out)
        if rng.random() < 0.4:
            parts.append(one("area"))
            p.add("calculo las hectáreas", "polygon_areas", layer=out, units="ha")
    yield made("pendiente", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p = Plan()                                                                                  # altura por polígono o curvas
    if rng.random() < 0.6:
        out = p.add("saco la altura media de %s" % N["a"], "zonal_statistics", raster=I["d"], polygons=I["a"], stats=["media"])
        p.add("la pinto por esa altura", "set_style", layer=out, kind="graduated", field="z_mean")
        parts = [one("height", a=N["a"], d=N["d"]), one("tone")]
    else:
        m = rng.choice((5, 10, 20, 25, 50, 100))
        out = p.add("genero las curvas cada %d m" % m, "contours", dem=I["d"], interval=m)
        parts = [one("isolines", d=N["d"], m=m)]
        if rng.random() < 0.4:
            parts.append(one("clip", a="las curvas", z=N["z"]))
            out = p.add("las recorto con %s" % N["z"], "clip_layer", layer=out, mask=I["z"])
        parts.append(one("label"))
        p.add("las etiqueto con su altura", "set_labels", layer=out, field="ELEV")
    yield made("altura", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p, (red, nir) = Plan(), rng.choice(((3, 4), (4, 5), (3, 5), (4, 6)))                          # vegetación
    out = p.add("calculo el NDVI", "ndvi", nir=I["i"], nir_band=nir, red_band=red)
    parts = [one("green", i=N["i"], r=red, n=nir)]
    if rng.random() < 0.5:
        parts.append(one("mean", a=N["a"]))
        out = p.add("saco su media por polígono", "zonal_statistics", raster=out, polygons=I["a"], stats=["media"])
        if rng.random() < 0.6:
            parts.append(one("tone"))
            p.add("la pinto por esa media", "set_style", layer=out, kind="graduated", field="z_mean")
    else:
        parts.append(one("clip", a="el resultado", z=N["z"]))
        p.add("lo recorto con %s" % N["z"], "clip_layer", layer=out, mask=I["z"])
    yield made("imagen", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p = Plan()                                                                                  # juntar y disolver
    out = p.add("junto %s y %s" % (N["a"], N["b"]), "merge_layers", layers=[I["a"], I["b"]])
    out = p.add("la disuelvo por %s" % A[1], "dissolve_layer", layer=out, field=A[1])
    parts = [one("join", a=N["a"], b=N["b"]), one("melt", f=A[1])]
    if rng.random() < 0.6:
        finish(p, out, parts, A[1])
    yield made("union", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p, k = Plan(), rng.choice((100, 1000, 10000))                                                 # tasa
    out = p.add("cuento los %s por polígono" % N["p"], "count_points_in_polygons", points=I["p"], polygons=I["c"])
    p.add("calculo la tasa por cada %d" % k, "add_calculated_field", layer=out, name="tasa", expression='"conteo" * %d.0 / nullif("%s", 0)' % (k, pop))
    p.add("la pinto por la tasa", "set_style", layer=out, kind="graduated", field="tasa")
    said = "{:,}".format(k) if rng.random() < 0.3 else "%d" % k
    yield made("tasa", p, cap(rng, one("rate", p=N["p"], a=N["c"], f=pop, k=said)))

    w, A, B, (pop, pf, pv), N, I, ctx, _l = world()
    p, title = Plan(), "%s, %s" % (rng.choice(w["titles"]), rng.choice(("enero", "abril", "julio", "octubre", "2024", "2025", "etapa 1", "etapa 2")))     # del dato a la hoja
    lay, parts = I["a"], []
    if rng.random() < 0.5:
        parts.append(one("clip", a=N["a"], z=N["z"]))
        lay = p.add("recorto %s" % N["a"], "clip_layer", layer=lay, mask=I["z"])
    parts.append(one("color", f=A[1]) if parts else one("color", f=A[1]).replace("píntalo", "pinta " + N["a"]).replace("el resultado", N["a"]).replace("clasifícalo", "clasifica " + N["a"])
                 .replace("ponle colores", "ponle a %s colores" % N["a"]).replace("dale un color a cada", "dale en %s un color a cada" % N["a"]).replace("que se distinga", "que en %s se distinga" % N["a"]))
    p.add("pinto por %s" % A[1], "set_style", layer=lay, kind="categorized", field=A[1])
    e = rng.choice(("pdf", "png"))
    parts += [one("sheet", t=title), one("out", e=rng.choice((e, e.upper())))]
    page = p.add("armo el mapa", "design_map", ":layout", title=title, layer=lay)
    p.add("lo exporto a %s" % e.upper(), "export_layout", layout=page, format=e)
    yield made("entregar", p, glue(*parts))

    w, A, B, (pop, pf, pv), N, I, ctx, lines = world()
    text, question = rng.choice(w["lost"])                                                       # falta algo: se pregunta antes de empezar
    if "elevación" in question:
        ctx = project(rng, [x for x in lines if x[2] != "raster"], "EPSG:32614")
    yield case("falta", ctx, cap(rng, text.format(**N)), question.format(**N))

    w, A, B, (pop, pf, pv), N, I, ctx, lines = world()
    old = "%s recortado" % N["a"]                                                                # la capa salió de la petición anterior: va por su id
    oid = layer_id(rng, old)
    seen = project(rng, [(old, oid, "MultiPolygon", "id:Integer64, %s:String, %s:Real" % (A[1], A[3]))] + lines, "EPSG:32614")
    past = (ctx, one("clip", a=N["a"], z=N["z"]), [step("clip_layer", layer=I["a"], mask=I["z"])], {"message": "Creé la capa '%s' con %d polígonos." % (old, rng.randint(8, 400)), "reply": "Recorto la capa."})
    p, v = Plan(), rng.choice(A[2])
    parts = [one("only", a="esa capa", f=A[1], v=v)]
    ctx = seen
    finish(p, p.add("separo los de %s %s" % (A[1], v), "extract_to_new_layer", layer=oid, expression=_expr(A[1], v)), parts, A[1])
    yield made("sigue", p, glue(*parts, start=rng.choice(("ahora ", "bien, ", "y ", "de eso, "))), past)


def reserved():
    """Examen escrito a mano: otros temas, otras palabras y sin decir los pasos uno por uno."""
    rng = random.Random(59)
    names = [("Potreros", "pot_1", "MultiPolygon", "id:Integer64, pasto:String, reses:Real"), ("Servidumbre", "ser_2", "Polygon", "id:Integer64"), ("Agaves", "aga_3", "MultiPolygon", "id:Integer64, variedad:String, plantas:Real"),
             ("Alcaldías", "alc_4", "MultiPolygon", "clave:String, alcaldia:String, censados:Integer"), ("Bibliotecas", "bib_5", "Point", "id:Integer64, tipo:String"), ("Oleoductos", "ole_6", "MultiLineString", "id:Integer64, diametro:Real"),
             ("Alturas LiDAR", "lid_7", "raster", "1 banda"), ("Ortofoto NIR", "ort_8", "raster", "6 bandas")]
    ctx = project(rng, names, "EPSG:32614")
    flat = project(rng, [n for n in names if n[2] != "raster"], "EPSG:32614")

    def do(topic, text, *steps, context=ctx, history=(), reply="Lo hago en ese orden."):
        return case(topic, context, text, reply, *steps, history=history)
    cut = [("Agaves recortado", "arc_9", "MultiPolygon", "id:Integer64, variedad:String, plantas:Real")]
    past = (ctx, "Recorta Agaves con Servidumbre", [step("clip_layer", layer="aga_3", mask="ser_2")], {"message": "Creé la capa 'Agaves recortado' con 34 polígonos.", "reply": "Recorto la capa."})
    return [
        do("recorte", "¿Cuántas hectáreas de cada polígono de Agaves caen adentro de la Servidumbre? Déjame la capa con ese dato.", step("clip_layer", layer="aga_3", mask="ser_2"), step("polygon_areas", layer="{paso-1.1}", units="ha")),
        do("filtro", "Con los Agaves de variedad espadín hazme una zona de 75 m alrededor, en morado.", step("extract_to_new_layer", layer="aga_3", expression="\"variedad\" = 'espadín'"),
           step("buffer_layer", layer="{paso-1.1}", distance=75, unit="m"), step("set_style", layer="{paso-1.1}", kind="simple", color="morado")),
        do("cercania", "Me preocupan los Potreros junto a los Oleoductos: córtame lo que esté a 60 m o menos y ponle sus hectáreas.", step("buffer_layer", layer="ole_6", distance=60, unit="m", dissolve=True),
           step("clip_layer", layer="pot_1", mask="{paso-1.1}"), step("polygon_areas", layer="{paso-1.1}", units="ha")),
        do("conteo", "Quiero ver con colores cuáles Alcaldías concentran más Bibliotecas.", step("count_points_in_polygons", points="bib_5", polygons="alc_4"), step("set_style", layer="{paso-1.1}", kind="graduated", field="conteo")),
        do("resta", "¿Qué tanto de la Servidumbre queda libre si respetamos 40 metros a cada Oleoducto? En hectáreas.", step("buffer_layer", layer="ole_6", distance=40, unit="m", dissolve=True),
           step("difference_layers", layer="ser_2", overlay="{paso-1.1}"), step("polygon_areas", layer="{paso-1.1}", units="ha")),
        do("cruce", "Donde se enciman Agaves y Potreros, ¿cuántas hectáreas hay de cada pasto?", step("intersect_layers", layer="aga_3", overlay="pot_1"), step("polygon_areas", layer="{paso-1.1}", units="ha"),
           step("summarize_by_field", layer="{paso-2.1}", group_field="pasto", value_field="area_ha", stat="suma")),
        do("pendiente", "Con Alturas LiDAR quiero polígonos de inclinación en porcentaje: hasta 4, de 4 a 18 y de 18 para arriba.", step("slope", dem="lid_7", unit="porcentaje"),
           step("reclassify_raster", layer="{paso-1.1}", breaks=[4, 18]), step("raster_to_polygons", layer="{paso-1.1}")),
        do("altura", "Hazme un mapa de colores de los Potreros por su altitud promedio, sácala de Alturas LiDAR.", step("zonal_statistics", raster="lid_7", polygons="pot_1", stats=["media"]),
           step("set_style", layer="{paso-1.1}", kind="graduated", field="z_mean")),
        do("imagen", "¿Qué tan verde está en promedio cada Potrero? Usa la Ortofoto NIR: rojo 1, infrarrojo 4.", step("ndvi", nir="ort_8", nir_band=4, red_band=1), step("zonal_statistics", raster="{paso-1.1}", polygons="pot_1", stats=["media"])),
        do("union", "Quiero Agaves y Potreros en la misma capa, sin divisiones entre los de igual variedad.", step("merge_layers", layers=["aga_3", "pot_1"]), step("dissolve_layer", layer="{paso-1.1}", field="variedad")),
        do("tasa", "¿Qué Alcaldías están mejor servidas de Bibliotecas por cada 1000 censados? Con colores.", step("count_points_in_polygons", points="bib_5", polygons="alc_4"),
           step("add_calculated_field", layer="{paso-1.1}", name="tasa", expression='"conteo" * 1000.0 / nullif("censados", 0)'), step("set_style", layer="{paso-2.1}", kind="graduated", field="tasa")),
        do("entregar", "Los Potreros por tipo de pasto, en una lámina que diga «Agostadero 2024», y me la pasas en PDF.", step("set_style", layer="pot_1", kind="categorized", field="pasto"),
           step("design_map", title="Agostadero 2024", layer="pot_1"), step("export_layout", layout="{paso-1:layout}", format="pdf")),
        do("falta", "Dime la inclinación de los Potreros y sepárala en clases.", context=flat, reply="No hay un modelo de elevación abierto. ¿Lo cargas o te bajo uno?"),
        do("sigue", "De lo que quedó, hazme aparte los de variedad cupreata y súmale a la tabla las hectáreas.", step("extract_to_new_layer", layer="arc_9", expression="\"variedad\" = 'cupreata'"),
           step("polygon_areas", layer="{paso-1.1}", units="ha"), context=project(rng, cut + names, "EPSG:32614"), history=past)]
