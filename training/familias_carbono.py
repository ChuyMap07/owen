"""Ejemplos del carbono forestal de un inventario de campo: forest_carbon.

Lo que debe aprender: el tamaño de la parcela y la ecuación salen de lo que dice la persona, nunca se inventan; `zone` sólo si nombra el tipo de bosque; la ecuación se copia
tal cual; parcelas y estratos van en su propio parámetro si hay una capa; y «ahora con…» repite la petición cambiando sólo eso.
"""
from ejemplos import cap, case, layer_id, project, step

PREFIX = "carbono_"
TOPICS = ("selva", "ecuacion", "especies", "parcelas", "campo", "superficie", "cambio", "idioma")
T = "forest_carbon"
OK = ("Calculo el carbono por parcela y por hectárea y te lo doy en Excel.", "Paso los diámetros a biomasa, carbono y CO₂e.", "Hago las cuentas del inventario y las dejo en un libro de Excel.")
FIELDS = "parcela:String, especie:String, dap:Real, altura:Real, densidad:Real"
ZONES = (("selva_seca", "selva baja caducifolia"), ("selva_humeda", "selva alta perennifolia"), ("selva_subhumeda", "selva mediana"), ("selva_seca", "selva seca"), ("selva_humeda", "selva lluviosa"))
EQS = ("0.084*D^2.475", "0.1*D^2.4", "exp(-2.27)*D^2.39", "0.0357*D^2.6916", "0.05*(D^2*H)^0.93", "0.12*D^2.31")

WORDS = (
    dict(trees=("Arbolado", "Inventario forestal", "Árboles 2025", "Registro de árboles"), plots=("Sitios de muestreo", "Parcelas"), strata=("Tipos de bosque", "Rodales"),
         ask=("¿cuántas toneladas de carbono guarda {t}?", "saca el CO₂e de {t}", "pasa {t} a biomasa y carbono", "quiero saber cuánto carbono por hectárea hay en {t}"),
         size=("las parcelas miden {a} m²", "cada sitio es de {a} metros cuadrados"), eq=("usa {e}", "la ecuación es {e}"), field=("la biomasa ya viene en {f}", "no uses ecuación, toma {f}"),
         area=("el bosque tiene {h} hectáreas", "son {h} ha en total"), again=("ahora con parcelas de {a} m²", "me equivoqué, son de {a} m²")),
    dict(trees=("Levantamiento dasométrico",), plots=("Unidades de muestreo",), strata=("Estratos forestales",), ask=("dame las existencias de carbono de {t}",), size=("con sitios de {a} m2",),
         eq=("aplica {e}",), field=("los kilos por árbol están en {f}",), area=("la superficie es de {h} ha",), again=("repítelo con {a} m² por parcela",)),
    dict(trees=("Muestreo de arbolado",), plots=("Sitios levantados",), strata=("Clases de vegetación arbolada",), ask=("¿qué tanto carbono almacena {t}?",), size=("unidades de {a} m²",),
         eq=("calcula con {e}",), field=("ya tengo los kg en la columna {f}",), area=("cubre {h} hectáreas",), again=("corrige: la parcela es de {a} m²",)),
)
FOREIGN = (("en", "how many tonnes of carbon does {t} hold? the plots are {a} m², tropical dry forest", "I'll work out the carbon and give you the workbook."),
           ("pt", "quanto carbono guarda {t}? parcelas de {a} m², floresta tropical seca", "Calculo o carbono e entrego a planilha."),
           ("fr", "combien de carbone stocke {t} ? placettes de {a} m², forêt tropicale sèche", "Je calcule le carbone et je te donne le classeur."))


def _past(ctx, name, args):
    return (ctx, "calcula el carbono forestal de %s, parcelas de %s m², selva seca" % (name, args["plot_area"]), [step(T, **args)],
            {"message": "Calculé el carbono forestal con 412 árboles en 18 parcelas:\n- Promedio: 48.2 t C/ha ± 9.1 (176.7 t de CO₂e por hectárea, 18 parcelas)", "reply": OK[0]})


def reserved():
    import random
    rng = random.Random(31)
    t, p = layer_id(rng, "Conteo"), layer_id(rng, "Puntos")
    one = ("Conteo de arbolado", t, "Point", FIELDS)
    ctx = project(rng, [one, ("Caminos", layer_id(rng, "Caminos"), "LineString", "")])
    both = project(rng, [one, ("Puntos de control", p, "Point", "parcela:String, hojarasca:Real")])
    kilos = project(rng, [("Conteo de arbolado", t, "Point", "parcela:String, kg_seco:Real")])
    args = dict(trees=t, plot_area="250", zone="selva_seca")
    return [
        case("selva", ctx, "Necesito el carbono de Conteo de arbolado; es selva baja caducifolia y los sitios son de 250 m².", OK[0], step(T, **args)),
        case("ecuacion", ctx, "Biomasa y carbono de Conteo de arbolado con sitios de 500 m² y la fórmula «0.07*D^2.5».", OK[1], step(T, trees=t, plot_area="500", equation="0.07*D^2.5")),
        case("especies", ctx, "Carbono de Conteo de arbolado, sitios de 500 m², con «Abies: 0.07*D^2.5; otras: 0.09*D^2.4».", OK[1],
             step(T, trees=t, plot_area="500", equation="Abies: 0.07*D^2.5; otras: 0.09*D^2.4")),
        case("superficie", ctx, "Carbono total de Conteo de arbolado: selva seca, sitios de 250 m² y 760 hectáreas de bosque.", OK[2], step(T, area_ha=760, **args)),
        case("parcelas", both, "Carbono de Conteo de arbolado, selva mediana, sitios de 1000 m²; algunos no tenían árboles, están en Puntos de control.", OK[2],
             step(T, trees=t, plots=p, plot_area="1000", zone="selva_subhumeda")),
        case("campo", kilos, "Con los kg_seco de Conteo de arbolado dime cuánto carbono hay; parcelas de 400 m².", OK[1], step(T, trees=t, plot_area="400", biomass="kg_seco")),
        case("cambio", ctx, "Hazlo otra vez pero con sitios de 300 m².", "Lo repito con parcelas de 300 m².", step(T, **dict(args, plot_area="300")), history=_past(ctx, "Conteo de arbolado", args)),
        case("idioma", ctx, "What is the carbon stock of Conteo de arbolado? 250 m² plots, tropical dry forest.", "I'll work out the carbon and give you the workbook.", step(T, **args), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    name, plots, strata = ("%s %d" % (rng.choice(w[k]), i + 1) for k in ("trees", "plots", "strata"))
    t, p, s = layer_id(rng, name), layer_id(rng, plots), layer_id(rng, strata)
    kg = rng.choice(("biomasa_kg", "kg_arbol", "peso_seco", "bio_total"))
    trees = (name, t, rng.choice(("Point", "NoGeometry")), FIELDS)
    other = ("Caminos", layer_id(rng, "Caminos"), "LineString", "")
    ctx = project(rng, [trees, other])
    full = project(rng, [trees, (plots, p, "Point", "parcela:String, hojarasca:Real, suelo:Real"), (strata, s, "Polygon", "tipo:String"), other])
    kilos = project(rng, [(name, t, "Point", "parcela:String, %s:Real" % kg), other])
    area, more = rng.sample((100, 250, 400, 500, 625, 800, 1000, 2500), 2)
    zone, said = rng.choice(ZONES)
    eq = rng.choice(EQS)
    two = "Pinus: %s; Quercus: %s; otras: %s" % tuple(rng.sample(EQS, 3))
    ask = lambda: cap(rng, rng.choice(w["ask"]).format(t=name))  # noqa: E731
    size = rng.choice(w["size"]).format(a=area)
    base = dict(trees=t, plot_area=str(area))
    ha = rng.choice((85, 320, 1200, 4500)) + i
    lang, foreign, reply = FOREIGN[(i + split) % 3]
    return [
        case("selva", ctx, "%s %s, %s" % (ask(), size, said), rng.choice(OK), step(T, zone=zone, **base)),
        case("ecuacion", ctx, "%s %s y %s" % (ask(), size, rng.choice(w["eq"]).format(e="«%s»" % eq)), rng.choice(OK), step(T, equation=eq, **base)),
        case("especies", ctx, "%s %s; %s" % (ask(), size, rng.choice(w["eq"]).format(e="«%s»" % two)), rng.choice(OK), step(T, equation=two, **base)),
        case("parcelas", full, "%s %s, %s, con %s y separado por %s" % (ask(), size, said, plots, strata), rng.choice(OK), step(T, plots=p, strata=s, zone=zone, **base)),
        case("campo", kilos, "%s %s; %s" % (ask(), size, rng.choice(w["field"]).format(f=kg)), rng.choice(OK), step(T, biomass=kg, **base)),
        case("superficie", ctx, "%s %s, %s, %s" % (ask(), size, said, rng.choice(w["area"]).format(h=ha)), rng.choice(OK), step(T, zone=zone, area_ha=ha, **base)),
        case("cambio", ctx, cap(rng, rng.choice(w["again"]).format(a=more)), "Lo repito con parcelas de %d m²." % more, step(T, trees=t, plot_area=str(more), zone="selva_seca"),
             history=_past(ctx, name, dict(base, zone="selva_seca"))),
        case("idioma", ctx, foreign.format(t=name, a=area), reply, step(T, zone="selva_seca", **base), lang=lang)]
