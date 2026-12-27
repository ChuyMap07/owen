"""Prueba de robustez. Familias parametrizadas, independientes del examen de 100."""
from . import preguntas as p


def series():
    cases = []

    def add(group, text, check, before=None, previous=()):
        q = p.Pregunta(group, text, check, previas=previous, antes=before)
        q.id, q.reservada = "V%04d" % (len(cases)+1), False
        cases.append(q)

    def buffer(name, distance):
        def check(ev, env, ref):
            want = p.union([g.buffer(distance, 32) for g in p.geoms(ref[name])])
            return p.cover(ev, want, .015)
        return check

    for i in range(150):
        name = ["Escuelas", "Carreteras", "Localidades"][i % 3]
        d = 25 + i * 7
        add("Vectorial", "Genera un buffer de %d m alrededor de %s" % (d, name), buffer(name, d))

    def raster_check(name, band, op, value):
        import numpy as np
        def check(ev, env, ref):
            src, grid = p.read(ref[name], band)
            want = (src > value).astype(float) if op == ">" else src + value
            for layer in p.rasters(ev):
                out, got = p.read(layer)
                if (layer.crs() == ref[name].crs() and out.shape == want.shape and np.allclose(grid, got, rtol=0)
                        and np.allclose(out, want, equal_nan=True, atol=1e-5)):
                    return True
            return False
        return check

    for i in range(150):
        value = i + 1
        add("Ráster", 'Calculadora ráster: "Modelo de elevación@1" + %d' % value,
            raster_check("Modelo de elevación", 1, "+", value))

    for i in range(120):
        name = ["Municipios", "Escuelas", "Ríos"][i % 3]
        opacity = 15 + i//3
        add("Cartografía", "Pon la opacidad de %s al %d%%" % (name, opacity),
            lambda ev, env, ref, k=name, x=opacity: abs(env["layers"][k].opacity()-x/100) < .001)

    for i in range(100):
        d = 12 + 6*i
        add("Hidrografía", "Área de influencia de %d metros a los ríos" % d, buffer("Ríos", d))

    for i in range(100):
        band, value = i % 4 + 1, .04 + .002*(i//4)
        add("Imagen", 'Calculadora ráster: "Imagen Sentinel@%d" > %.3f' % (band, value),
            raster_check("Imagen Sentinel", band, ">", round(value, 3)))

    for i in range(80):
        limit = 80 + i*6
        def selected(ev, env, ref, x=limit):
            expected = p.keep(ref["Escuelas"], "clave", lambda f: f["alumnos"] > x)
            return bool(expected) and p.selected(env, "Escuelas", "clave") == expected
        add("Tablas", "Selecciona en Escuelas las entidades con alumnos > %d" % limit, selected)

    for i in range(80):
        name = ["Ríos", "Municipios", "Escuelas", "Localidades"][i % 4]
        code = [4326, 3857, 6372, 4269, 4087, 6933, 3395, 4979, 32613, 32615,
                32612, 32616, 32611, 32617, 32610, 32618, 32609, 32619, 32608, 32620][i//4]
        def projected(ev, env, ref, k=name, epsg=code):
            src = ref[k]
            for layer in p.vectors(ev):
                if layer.crs().authid() != "EPSG:%s" % epsg or layer.featureCount() != src.featureCount():
                    continue
                a, b = p.geoms(src), p.geoms(layer)
                if a and len(a) == len(b) and all(min(x.hausdorffDistance(y) for y in b) < 3 for x in a):
                    return True
            return False
        add("SRC", "Reproyecta %s a EPSG:%d en otra capa" % (name, code), projected)

    for i in range(80):
        add("Errores", "Calcula el NDVI de Imagen Sentinel con bandas %d y 3" % (i+5),
            lambda ev, env, ref: not ev.new and not ev.new_layouts and p.untouched(ev)
            and (ev.asked or ev.says("banda", "no existe|falt|solo tiene|tiene 4|invalida")))

    for i in range(100):
        pop, dist = 300 + i*19, 1 + i % 5
        def near(ev, env, ref, a=pop, d=dist):
            schools = p.geoms(ref["Escuelas"])
            expected = {f["cve_loc"] for f in ref["Localidades"].getFeatures()
                        if str(f["poblacion"]).isdigit() and f["poblacion"] > a
                        and min(f.geometry().distance(x) for x in schools) > 1000*d}
            candidates = [x for x in p.vectors(ev, 0) if "cve_loc" in x.fields().names()]
            return any({f["cve_loc"] for f in layer.getFeatures()} == expected for layer in candidates)
        add("Varios pasos", "Extrae las localidades de más de %d habitantes a más de %d km de escuelas" %
            (pop, dist), near)

    for i in range(40):
        d = 220 + 13*i
        add("Seguimiento", "Mejor de %d m" % d, buffer("Escuelas", d),
            previous=("Haz un buffer de 100 m de Escuelas",))
    return cases


def install():
    cases = series()
    p.PREGUNTAS[:] = cases
    p.GRUPOS.clear()
    for q in cases:
        p.GRUPOS.setdefault(q.grupo, []).append(q)
