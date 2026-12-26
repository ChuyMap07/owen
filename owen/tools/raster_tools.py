"""Ráster: estadísticas de banda, calculadora ráster, NDVI, estadísticas zonales y muestreo en puntos."""

import os
import re

from qgis.core import QgsProject, QgsRasterLayer

from ..core.text import normalize
from .registry import RISK_EDIT, RISK_READ, Param, ToolError

_REF = re.compile(r'"([^"@]+)@(\d+)"')
ZONAL = {"conteo": 0, "count": 0, "suma": 1, "sum": 1, "media": 2, "promedio": 2, "mean": 2, "mediana": 3,
         "median": 3, "desviacion": 4, "stdev": 4, "std": 4, "minimo": 5, "min": 5, "maximo": 6, "max": 6,
         "rango": 7, "range": 7}


def _fmt(value):
    return "{:,.2f}".format(value)


def register(qtools):
    reg = qtools.registry

    def _raster(ref):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsRasterLayer):
            raise ToolError("'%s' no es una capa ráster." % lyr.name())
        return lyr

    def _band(lyr, band):
        band = int(band or 1)
        if band < 1 or band > lyr.bandCount():
            raise ToolError("'%s' tiene %d banda(s); no existe la banda %d." % (lyr.name(), lyr.bandCount(), band))
        return band

    def _calculate(expression, entries, reference, output_name):
        """Ejecuta QgsRasterCalculator sobre la malla de `reference` y carga el resultado como capa temporal."""
        from qgis.analysis import QgsRasterCalculator
        from qgis.core import QgsProcessingUtils
        out = QgsProcessingUtils.generateTempFilename("owen_calc.tif")
        calc = QgsRasterCalculator(expression, out, "GTiff", reference.extent(), reference.crs(),
                                   reference.width(), reference.height(), entries,
                                   QgsProject.instance().transformContext())
        result = calc.processCalculation()
        code = getattr(result, "value", result)
        layer = QgsRasterLayer(out, output_name) if os.path.exists(out) else None
        if layer is None or not layer.isValid():
            detail = calc.lastError() if hasattr(calc, "lastError") else ""
            raise ToolError("La calculadora ráster falló (código %s). %s Revisa la expresión: %s"
                            % (code, detail, expression))
        QgsProject.instance().addMapLayer(layer)
        qtools.mark_result(layer)
        lid = layer.id()
        qtools._push_undo("capa '%s'" % layer.name(), lambda: QgsProject.instance().removeMapLayer(lid))
        return layer

    def _entry(ref, lyr, band):
        from qgis.analysis import QgsRasterCalculatorEntry
        e = QgsRasterCalculatorEntry()
        e.ref, e.raster, e.bandNumber = ref, lyr, band
        return e

    @reg.tool("raster_statistics",
              "Estadísticas de una banda ráster: mínimo, máximo, media y desviación estándar. Úsala para «¿cuál es "
              "la altitud máxima/mínima/media del DEM?» o el rango de valores de un ráster.",
              [Param("layer", "string", "capa ráster"),
               Param("band", "integer", "banda", required=False, default=1)])
    def raster_statistics(layer, band=1):
        lyr = _raster(layer)
        band = _band(lyr, band)
        stats = lyr.dataProvider().bandStatistics(band)
        res = lyr.rasterUnitsPerPixelX()
        try:
            unit = "grados" if lyr.crs().isGeographic() else "m" if lyr.crs().isValid() else "unidades"
        except Exception:  # noqa: BLE001
            unit = "unidades"
        return {"message": "'%s' (banda %d): mínimo %s, máximo %s, media %s, desv. estándar %s. %d x %d píxeles de "
                           "%g %s." % (lyr.name(), band, _fmt(stats.minimumValue), _fmt(stats.maximumValue),
                                       _fmt(stats.mean), _fmt(stats.stdDev), lyr.width(), lyr.height(), res, unit),
                "min": stats.minimumValue, "max": stats.maximumValue, "mean": round(stats.mean, 4),
                "stdev": round(stats.stdDev, 4), "bands": lyr.bandCount(), "pixel_size": res}

    @reg.tool("raster_calculator",
              "Calculadora ráster: crea un ráster nuevo con una fórmula. Las bandas se escriben \"NombreCapa@banda\" "
              "(con comillas dobles), p. ej. \"DEM@1\" > 2000, \"DEM@1\" * 3.28 o (\"B5@1\" - \"B4@1\") / "
              "(\"B5@1\" + \"B4@1\"). El resultado es una capa temporal.",
              [Param("expression", "string", "fórmula con referencias \"capa@banda\""),
               Param("output_name", "string", "nombre del ráster resultante", required=False)],
              risk=RISK_EDIT, aliases={"formula": "expression", "name": "output_name"})
    def raster_calculator(expression, output_name=None):
        refs = _REF.findall(expression)
        if not refs:
            # El modelo escribió sólo el nombre de la capa (DEM > 2000): se asume la banda 1.
            rasters = sorted((l for l in QgsProject.instance().mapLayers().values() if isinstance(l, QgsRasterLayer)),
                             key=lambda l: -len(l.name()))
            for lyr in rasters:
                pattern = re.compile(r'(?<![\w@"])"?%s"?(?![\w@"])' % re.escape(lyr.name()), re.IGNORECASE)
                expression = pattern.sub(lambda _m, n=lyr.name(): '"%s@1"' % n, expression)
            refs = _REF.findall(expression)
        if not refs:
            raise ToolError("La fórmula debe referirse a las bandas como \"NombreCapa@banda\" (con comillas "
                            "dobles), p. ej. \"DEM@1\" > 2000.")
        entries, seen, expr, reference = [], {}, expression, None
        for name, band in refs:
            key = (name, band)
            if key in seen:
                continue
            lyr = _raster(name.strip())
            b = _band(lyr, int(band))
            ref = "r%d@%d" % (len(seen), b)
            seen[key] = ref
            entries.append(_entry(ref, lyr, b))
            expr = expr.replace('"%s@%s"' % (name, band), '"%s"' % ref)
            reference = reference or lyr
        layer = _calculate(expr, entries, reference, output_name or "Cálculo ráster")
        stats = layer.dataProvider().bandStatistics(1)
        return {"message": "Creé el ráster '%s' con %s (valores de %s a %s)." % (
            layer.name(), expression, _fmt(stats.minimumValue), _fmt(stats.maximumValue)), "layer_id": layer.id()}

    @reg.tool("ndvi",
              "Calcula el NDVI = (NIR - Rojo) / (NIR + Rojo) como ráster nuevo con colores de vegetación. Con una "
              "imagen multibanda indica las bandas (Sentinel-2: nir_band 8, red_band 4; Landsat 8/9: 5 y 4); con "
              "bandas en archivos separados indica las dos capas.",
              [Param("nir", "string", "capa con la banda infrarroja cercana (NIR)"),
               Param("red", "string", "capa con la banda roja (por defecto la misma que nir)", required=False),
               Param("nir_band", "integer", "número de banda NIR", required=False, default=1),
               Param("red_band", "integer", "número de banda roja", required=False, default=1),
               Param("output_name", "string", "nombre del resultado", required=False, default="NDVI")],
              risk=RISK_EDIT, aliases={"layer": "nir", "nir_layer": "nir", "red_layer": "red"})
    def ndvi(nir, red=None, nir_band=1, red_band=1, output_name="NDVI"):
        # Tolerar la notación de la calculadora ráster: «Imagen@5» = capa Imagen, banda 5.
        import re as _re
        at = _re.match(r"^(?P<name>.+)@(?P<band>\d{1,2})$", nir.strip())
        if at:
            nir, nir_band = at.group("name"), int(at.group("band"))
        at = _re.match(r"^(?P<name>.+)@(?P<band>\d{1,2})$", red.strip()) if red else None
        if at:
            red, red_band = at.group("name"), int(at.group("band"))
        nir_lyr = _raster(nir)
        red_lyr = _raster(red) if red else nir_lyr
        nb, rb = _band(nir_lyr, nir_band), _band(red_lyr, red_band)
        if nir_lyr.id() == red_lyr.id() and nb == rb:
            raise ToolError("El NIR y el rojo son la misma banda (%s, banda %d). '%s' tiene %d banda(s): indica "
                            "nir_band y red_band (Sentinel-2: 8 y 4; Landsat 8/9: 5 y 4) o las dos capas."
                            % (nir_lyr.name(), nb, nir_lyr.name(), nir_lyr.bandCount()))
        from . import reflectance, rkit
        ds = rkit.open_ds(nir_lyr)
        other = ds if nir_lyr.id() == red_lyr.id() else rkit.open_ds(red_lyr)
        values, notes = reflectance.calculate("ndvi", {"nir": (ds, nb), "red": (other, rb)})
        from qgis.core import QgsProcessingUtils
        path = QgsProcessingUtils.generateTempFilename("owen_ndvi.tif")
        rkit.write_like(ds, values, path)
        reflectance.record(path, "ndvi", notes)
        layer = QgsRasterLayer(path, output_name or "NDVI")
        if not layer.isValid():
            raise ToolError("No pude abrir el NDVI calculado.")
        QgsProject.instance().addMapLayer(layer)
        qtools.mark_result(layer)
        lid = layer.id()
        qtools._push_undo("capa '%s'" % layer.name(), lambda: QgsProject.instance().removeMapLayer(lid))
        try:
            reg.execute("set_raster_style", {"layer": layer.id(), "ramp": "RdYlGn"})
            qtools._undo.pop()  # el estilo forma parte de la misma operación
        except Exception:  # noqa: BLE001 - el NDVI ya existe; el color es opcional
            pass
        stats = layer.dataProvider().bandStatistics(1)
        return {"message": "Creé '%s' (NIR: %s banda %d, rojo: %s banda %d). Valores de %.2f a %.2f, media %.2f."
                           % (layer.name(), nir_lyr.name(), nb, red_lyr.name(), rb, stats.minimumValue,
                              stats.maximumValue, stats.mean) + " " + " ".join(notes), "layer_id": lid}

    @reg.tool("zonal_statistics",
              "Estadísticas zonales: resume los valores de un ráster dentro de cada polígono (p. ej. altitud media "
              "por municipio, pendiente máxima por cuenca). Crea una capa nueva de polígonos con los campos.",
              [Param("raster", "string", "capa ráster"),
               Param("polygons", "string", "capa de polígonos (zonas)"),
               Param("stats", "array", "media, minimo, maximo, suma, conteo, mediana, desviacion, rango",
                     required=False),
               Param("prefix", "string", "prefijo de los campos nuevos", required=False, default="z_"),
               Param("band", "integer", "banda", required=False, default=1)],
              risk=RISK_EDIT, aliases={"layer": "polygons", "zones": "polygons", "statistics": "stats"})
    def zonal_statistics(raster, polygons, stats=None, prefix="z_", band=1):
        ras = _raster(raster)
        zones = qtools.resolve_layer(polygons, vector=True)
        codes = []
        for s in (stats or ["media", "minimo", "maximo"]):
            code = ZONAL.get(normalize(s).split()[0] if normalize(s) else "")
            if code is None:
                raise ToolError("Estadística desconocida '%s'. Usa: media, minimo, maximo, suma, conteo, mediana, "
                                "desviacion o rango." % s)
            if code not in codes:
                codes.append(code)
        result = reg.execute("run_processing", {
            "algorithm": "native:zonalstatisticsfb",
            "parameters": {"INPUT": zones.id(), "INPUT_RASTER": ras.id(), "RASTER_BAND": _band(ras, band),
                           "COLUMN_PREFIX": prefix or "z_", "STATISTICS": codes},
            "output_name": "%s por %s" % (ras.name(), zones.name())})
        result["message"] = "Calculé estadísticas zonales de '%s' en cada polígono de '%s'. Capa nueva: %s " \
                            "(campos con prefijo %s)." % (ras.name(), zones.name(),
                                                          ", ".join(result.get("layers") or []), prefix or "z_")
        return result

    @reg.tool("sample_raster_values",
              "Extrae el valor del ráster en cada punto (p. ej. la altitud de cada localidad o estación). Crea una "
              "capa nueva de puntos con el campo del valor.",
              [Param("raster", "string", "capa ráster"), Param("points", "string", "capa de puntos"),
               Param("prefix", "string", "prefijo del campo nuevo", required=False, default="valor_")],
              risk=RISK_EDIT, aliases={"layer": "points"})
    def sample_raster_values(raster, points, prefix="valor_"):
        ras = _raster(raster)
        pts = qtools.resolve_layer(points, vector=True)
        result = reg.execute("run_processing", {
            "algorithm": "native:rastersampling",
            "parameters": {"INPUT": pts.id(), "RASTERCOPY": ras.id(), "COLUMN_PREFIX": prefix or "valor_"},
            "output_name": "%s con valor de %s" % (pts.name(), ras.name())})
        result["message"] = "Tomé el valor de '%s' en cada punto de '%s'. Capa nueva: %s (campo %s1)." % (
            ras.name(), pts.name(), ", ".join(result.get("layers") or []), prefix or "valor_")
        return result

    return reg
