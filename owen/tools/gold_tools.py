"""`gold_targets`: la roca que más se parece a la de los sitios con oro ya conocidos, sólo con la carta geológica 1:50 000 del SGM.

Es una opción aparte de `mineral_targets`: no usa satélite, así que también sirve donde las plantas tapan la roca. El modelo y sus límites están en
`core/gold_sites.py`. Todo queda en `<descargas>/Prospeccion/<zona>_oro` con un LEEME."""

import csv
import json
import os
import shutil
from datetime import datetime

from qgis.core import QgsRasterLayer

from ..core import gold_raster as raster
from ..core import gold_sites as gold
from ..core import prospecting as pros
from ..core.i18n import tr
from . import background, rkit
from .registry import RISK_EDIT, Param, ToolError

MIN_ZONE_HA = 25.0             # el resultado está promediado en cuadros de 900 m: más detalle sería inventado
GAP = 500.0
MIN_ROCK = 0.03


def _units(layers, epsg, box):
    """[(WKB, clave, descripción)] de las rocas de las cartas."""
    from .prospecting_tools import _read, _text
    out = []
    for layer in layers:
        for wkb, f in _read(layer, epsg, box, raster.MARGIN):
            out.append((wkb, _text(f, "clave", "unidad", "code"),
                        _text(f, "descripcion", "litologia", "roca", "nombre", "description", "lithology", "name")))
    return out


def _search(zone, units, geology, count, folder, step):
    """El cálculo, en otro hilo."""
    import numpy as np
    from osgeo import gdal
    from .change_tools import _tif
    from .prospecting_tools import _distance, _grid, _zones
    _name, bbox, epsg, geojson, _size = zone
    with open(os.path.join(folder, "zona.geojson"), "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": json.loads(geojson)}]}, fh)
    grid = _grid(bbox, epsg, gold.CELL)
    box = grid[0]
    step(tr("Mido la distancia a intrusivos, contactos y fallas…"), 0.4)
    m = raster.measure(units, geology["fallas"], grid, epsg)         # la misma cuenta con que se ajustaron los pesos
    rock, parts, to_body, to_fault = m["rock"], m["parts"], m["to_body"], m["to_fault"]
    bodies = [u[0] for u in units if gold.kind(u[1], u[2]) == gold.INTRUSIVE]
    inside = raster.inside(geojson, grid, epsg)
    mapped = (rock > gold.NOTHING) & inside
    ok = m["ok"] & inside
    if not mapped.any():
        raise pros.ProspectError("Las cartas geológicas que tienes no cubren esta zona. Pide «descarga la carta geológica» con la clave 1:50 000 y repite.")
    if ok[inside].mean() < MIN_ROCK:
        raise pros.ProspectError("En esta zona la carta casi sólo marca relleno (aluvión y conglomerados). Este cálculo se basa en la roca, así que aquí no "
                                 "puede ordenar nada.")
    raw = gold.score(parts)
    if not gold.contrast(raw, ok):
        raise pros.ProspectError("En esta zona todas las celdas de roca valen lo mismo: no hay intrusivos, fallas ni contactos que distingan un lugar de otro. "
                                 "No hay base para decir por dónde empezar.")
    step(tr("Ordeno la zona y propongo los puntos…"), 0.7)
    place = pros.rank(raw, ok)
    cls = pros.levels(place, np.ones(ok.shape, "float32"), ok, ok)
    edge = _distance(bodies, grid, epsg, border=True)
    paths = {"parecido": os.path.join(folder, "parecido_a_sitios_con_oro.tif"), "medidas": os.path.join(folder, "medidas.tif"),
             "zonas": os.path.join(folder, "zonas_y_puntos.gpkg")}
    _tif(paths["parecido"], [np.where(ok, np.maximum(place * 100, 0.1), -1).astype("float32")], grid, epsg, gdal.GDT_Float32, nodata=-1, names=["Lugar 0-100"])
    _tif(paths["medidas"], [np.where(ok, parts[k], -1).astype("float32") for k in gold.FEATURES], grid, epsg, gdal.GDT_Float32, nodata=-1, names=list(gold.FEATURES))
    known = [(int((box[3] - y) // gold.CELL), int((x - box[0]) // gold.CELL)) for x, y in geology["conocidos"]]
    zones, points, left = _zones(paths["zonas"], cls, place, {"contactos": pros.rank(parts["contactos"], ok), "falla_m": to_fault,
                                                              "intrusivo_m": edge}, grid, epsg, count, MIN_ZONE_HA, GAP)
    covered = (rock == gold.COVER) & inside
    return {"paths": paths, "zones": zones, "points": points, "left": left, "epsg": epsg, "known": pros.check_known(place, ok, known),
            "cover": float(covered.sum()) / max(1, int(mapped.sum())), "unmapped": 1 - float(mapped.sum()) / max(1, int(inside.sum())),
            "bodies": to_body is not None, "faults": to_fault is not None}


def register(qtools, sources, vector, add, style_zones, style_points):
    @qtools.registry.tool(
        "gold_targets",
        "Oro: ordena la roca de una zona según se parece a la de los sitios con oro que ya marca el SGM (cercanía a intrusivos y fallas, y dónde se juntan "
        "contactos entre rocas). Usa sólo la carta geológica 1:50 000, sin satélite; con una clave la baja si falta. Úsala cuando pidan comparar con sitios, "
        "minas o yacimientos conocidos de oro. No es una probabilidad ni confirma que haya oro.",
        [Param("area", "string", "capa de polígonos (respeta la selección), «vista» o un lugar", required=False),
         Param("codes", "array", "una clave de carta 1:50 000, p. ej. [\"G14-C67\"]", required=False),
         Param("points", "integer", "cuántos puntos de muestreo proponer", required=False, default=15),
         Param("faults", "string", "capa de líneas propia con fallas o fracturas", required=False),
         Param("geology", "string", "capa de polígonos propia con las rocas", required=False),
         Param("known", "string", "capa con minas o yacimientos conocidos, para comprobar el resultado", required=False)],
        risk=RISK_EDIT, aliases={"zona": "area", "zone": "area", "layer": "area", "puntos": "points", "fallas": "faults", "geologia": "geology",
                                 "conocidos": "known", "minas": "known", "yacimientos": "known", "clave": "codes", "carta": "codes"})
    def gold_targets(area=None, codes=None, points=15, faults=None, geology=None, known=None):
        from .change_tools import _zone
        from .prospecting_tools import _evidence, _folder, _grid
        from .source_tools import _in_thread
        points = int(points or 15)
        if not 1 <= points <= 200:
            raise ToolError("Pide entre 1 y 200 puntos de muestreo.")
        if isinstance(codes, str):
            codes = [codes]
        codes = [str(c).upper().replace("-", "").replace(" ", "") for c in codes or []] or None
        own = {}
        if faults:
            own["fallas"] = vector(faults, ("LineString",), "fallas")
        if geology:
            own["unidades"] = vector(geology, ("Polygon",), "geología")
        if known:
            own["conocidos"] = vector(known, ("Point", "Polygon"), "yacimientos conocidos")
        zone = _zone(qtools, area, codes, None)
        try:
            box = _grid(zone[1], zone[2], gold.CELL)[0]
        except pros.ProspectError as exc:
            raise ToolError(str(exc))
        charts, used, notes = sources(box, zone[2], codes, only_50k=True)
        layers = list(own.items()) + [(k, lyr) for k, lyr in charts if k not in own]
        units = _units([lyr for k, lyr in layers if k == "unidades"], zone[2], box)
        if not units:
            raise ToolError("\n".join(["Para esto hace falta la carta geológica 1:50 000 del SGM. Pide «descarga la carta geológica» con su clave y repite."] + notes))
        found = _evidence([(k, lyr) for k, lyr in layers if k != "unidades"], zone[2], box, raster.MARGIN, gold.is_fault)
        folder = _folder(zone[0] + "_oro")
        now = {"text": "", "pct": 3.0}

        def step(text, frac):                            # lo llama el otro hilo: sólo anota; el aviso sale del hilo de QGIS
            now.update(text=text, pct=100.0 * frac)

        def tick(last=[None]):
            if now["text"] != last[0]:
                last[0] = now["text"]
                background._notify(now["pct"], now["text"])
        try:
            r = _in_thread(lambda: _search(zone, units, found, points, folder, step), tick=tick)
        except (pros.ProspectError, RuntimeError, OSError, ValueError) as exc:
            shutil.rmtree(folder, ignore_errors=True)      # carpeta recién creada por esta misma llamada
            if isinstance(exc, pros.ProspectError):
                raise ToolError(str(exc))
            raise ToolError("No pude calcular el parecido con los sitios de oro. %s" % str(exc)[:160])
        lyr = QgsRasterLayer(r["paths"]["parecido"], tr("Parecido a sitios con oro %s") % zone[0])
        rkit.ramp(lyr, [(20, "#f7f7f7", "20"), (50, "#fff3c4", "50"), (80, "#f6c945", "80"), (95, "#b8780a", tr("95 o más"))])
        layers = [lyr]
        if r["zones"]:
            layers = [style_points(r["paths"]["zonas"], tr("Puntos para revisar oro %s") % zone[0]),
                      style_zones(r["paths"]["zonas"], tr("Zonas parecidas a sitios con oro %s") % zone[0])] + layers
        names = add(layers, "gold_targets")
        lines = _message(zone[0], r, used if "unidades" not in own else [], notes)
        if r["points"]:
            with open(os.path.join(folder, "puntos_muestreo.csv"), "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.DictWriter(fh, ["punto", "zona", "nivel", "puntaje", "latitud", "longitud", "x", "y", "por_que", "visitado"])
                w.writeheader()
                w.writerows(r["points"])
        with open(os.path.join(folder, "LEEME_Owen.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(_readme(r, used) + ["- " + n for n in notes]) + "\n")
        return {"message": "\n".join(lines), "layers": names, "folder": folder, "zones": len(r["zones"]), "points": len(r["points"]), "known": r["known"],
                "cover": round(r["cover"], 3)}


def _message(name, r, used, notes):
    t = gold.TESTED
    lines = []
    if r["zones"]:
        lines.append("Ordené la roca de «%s» según se parece a la de los sitios con oro que ya marca el SGM. Zonas para revisar: %d. Empieza por éstas:" % (name, len(r["zones"])))
        for z in r["zones"][:5]:
            lines.append(tr("- Zona %d (%s): %s.") % (z["prioridad"], rkit.fmt_ha(z["area_ha"]), z["por_que"] or tr("señales moderadas que coinciden")))
        lines.append("Propongo %d puntos de muestreo, con sus coordenadas en puntos_muestreo.csv." % len(r["points"]))
    else:
        lines.append("En «%s» no se forma ninguna zona de %d hectáreas o más. Dejé el mapa del parecido para que lo revises." % (name, MIN_ZONE_HA))
    lines.append("No es una probabilidad ni confirma que haya oro: sólo dice dónde revisar primero.")
    lines.append("Qué tanto acierta: en %d cartas que no conocía, el 20 %% mejor calificado juntó en promedio el %d %% de los sitios con oro. En %d de ellas no acertó "
                 "más que el azar." % (t["charts"], t["best20"], t["failed"]))
    if r["cover"] >= 0.01:
        notes.append("El %d %% de la zona está tapado por aluvión u otro relleno y no lo califiqué. Ahí puede haber oro sin que este mapa lo vea." % max(1, round(100 * r["cover"])))
    if r["unmapped"] >= 0.03:
        notes.append("El %d %% de la zona no tiene carta geológica descargada (o es agua) y quedó sin calificar." % round(100 * r["unmapped"]))
    k = r["known"]
    if k:
        notes.append("Comprobación: de %d vetas o yacimientos conocidos a la vista, %d (%d %%) caen en el 20 %% de la zona con más puntaje; al azar serían %d %%." % (
            k["total"], k["hits"], k["percent"], k["chance"]))
        notes.append("Esa comprobación cuenta vetas y cuerpos minerales de cualquier sustancia, no sólo de oro: no prueba que el mapa encuentre oro.")
        if k["percent"] < 40:
            notes.append("El mapa casi no reconoce lo que ya se conoce aquí: tómalo con mucha reserva.")
    if not r["bodies"] and not r["faults"]:
        notes.append("En la geología de la zona no hay fallas ni intrusivos cerca, así que no contaron.")
    elif not r["bodies"]:
        notes.append("En la geología de la zona no hay intrusivos cerca, así que no contaron.")
    elif not r["faults"]:
        notes.append("En la geología de la zona no hay fallas cerca, así que no contaron.")
    if used:
        notes.append("Usé la geología del SGM de %s." % ", ".join(used))
    if r["left"]:
        notes.append("Había otras %d zonas con menos puntaje. No las dibujé, pero están en el mapa." % r["left"])
    return lines + notes


def _readme(r, used):
    t = gold.TESTED
    return ["Roca parecida a la de los sitios con oro conocidos, hecho con Owen el %s" % datetime.now().strftime("%Y-%m-%d %H:%M"), "",
            "Geología: cartas geológico-mineras 1:50 000 del Servicio Geológico Mexicano%s." % (": " + ", ".join(used) if used else " o capas propias"),
            "Celdas de %d m promediadas en cuadros de %d m. EPSG:%d." % (gold.CELL, gold.CELL * gold.SMOOTH, r["epsg"]), "",
            "Qué mide (medidas.tif, de 0 a 1):",
            "- intrusivo: cercanía a un cuerpo intrusivo; baja a la tercera parte a los 2 km;",
            "- contactos: cuántos contactos entre rocas distintas hay en 3 km a la redonda;",
            "- falla: cercanía a una falla; baja a la tercera parte a 1 km. Las «fracturas» no cuentan: muchas son el rumbo de una veta ya conocida.",
            "Pesos: " + ", ".join("%s %.2f" % (k, gold.WEIGHTS[k]) for k in gold.FEATURES) + ". Los tres cuentan casi igual.",
            "Se ajustaron con %d sitios marcados «Au» en %d cartas 1:50 000 de México, comparados con el resto de la roca de su misma carta." % (gold.LEARNED["sites"], gold.LEARNED["charts"]), "",
            "Qué tanto acierta, probado siempre en cartas a más de 60 km de las que usó para aprender:",
            "- el 20 %% mejor calificado juntó en promedio el %d %% de los sitios con oro (al azar sería 20 %%);" % t["best20"],
            "- en %d de las %d cartas no acertó más que el azar;" % (t["failed"], t["charts"]),
            "- en las minas grandes, las que hoy son tajos, no se vio una mejora clara. Reconoce mejor distritos de vetas y prospectos.", "",
            "Límites:",
            "- el puntaje es el lugar de cada celda dentro de esta zona, de 0 a 100. No es una probabilidad ni sirve para comparar dos zonas; en toda zona hay un «mejor lugar»;",
            "- donde el aluvión u otro relleno tapa la roca no califica nada, aunque haya mineral debajo (así es Peñasquito);",
            "- el SGM dibuja con más detalle donde ya hay minas: parte del acierto puede venir de ahí;",
            "- depende de que la carta esté bien vectorizada;",
            "- antes de muestrear revisa las concesiones y pide permiso al dueño del terreno.", ""]
