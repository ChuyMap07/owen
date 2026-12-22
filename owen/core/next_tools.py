"""«¿Qué sigue?»: herramientas que suelen usarse después de otra (como la sugerencia de la siguiente herramienta
del asistente de ArcGIS Pro). Puro: sin QGIS.

Cada sugerencia es una frase que Owen entiende en el modo Acciones; {out} es la capa recién creada.
"""

# herramienta de Owen o id de algoritmo -> [frases]
NEXT = {
    "buffer_layer": ["Disuelve «{out}» en un solo polígono", "Cuenta cuántos puntos caen dentro de «{out}»",
                     "Recorta otra capa con «{out}»", "Mide el área de «{out}» en hectáreas"],
    "native:buffer": ["Disuelve «{out}» en un solo polígono", "Cuenta cuántos puntos caen dentro de «{out}»"],
    "clip_layer": ["Calcula el área de cada polígono de «{out}» en hectáreas", "Resume «{out}» por categoría",
                   "Exporta «{out}» a GeoPackage"],
    "native:clip": ["Calcula el área de cada polígono de «{out}» en hectáreas", "Exporta «{out}» a GeoPackage"],
    "dissolve_layer": ["Mide el área de «{out}»", "Recorta otra capa con «{out}»"],
    "intersect_layers": ["Calcula el área de cada polígono de «{out}» en hectáreas",
                         "Resume el área de «{out}» por categoría"],
    "difference_layers": ["Mide el área de «{out}»", "Exporta «{out}» a GeoPackage"],
    "merge_layers": ["Revisa la calidad de los datos de «{out}»", "Disuelve «{out}»"],
    "reproject_layer": ["Calcula el área de «{out}» en hectáreas", "Exporta «{out}» a GeoPackage"],
    "centroids": ["Haz un buffer de 500 m a «{out}»", "Haz un mapa de calor de «{out}»"],
    "count_points_in_polygons": ["Haz un mapa de coropletas de «{out}» con el conteo",
                                 "¿Cuáles son los 5 polígonos de «{out}» con más puntos?"],
    "spatial_join": ["Resume «{out}» por el campo unido", "Exporta «{out}» a GeoPackage"],
    "slope": ["Clasifica la pendiente de «{out}» en rangos", "Saca el promedio de «{out}» por polígono "
                                                            "(estadísticas zonales)"],
    "hillshade": ["Pon «{out}» con transparencia debajo del MDE"],
    "contours": ["Etiqueta «{out}» con la elevación", "Pon «{out}» cada 100 m más gruesas"],
    "ndvi": ["Clasifica «{out}» en rangos de vegetación", "Saca el NDVI promedio por polígono"],
    "raster_calculator": ["Pon una rampa de colores a «{out}»", "Saca estadísticas de «{out}»"],
    "zonal_statistics": ["Haz un mapa de coropletas con el promedio de «{out}»"],
    "import_map_pdf": ["Revisa la calidad de los datos de «{out}»", "Resume el área de «{out}» por unidad"],
    "open_cad": ["Convierte los contornos cerrados del plano en polígonos", "Separa el plano por capas"],
    "open_arcgis": ["Revisa la calidad de los datos de «{out}»"],
    "vectorize_image": ["Revisa la calidad de los datos de «{out}»", "Simplifica «{out}»"],
    "classify_image": ["Vectoriza «{out}»", "Calcula la superficie de cada clase de «{out}»"],
    "native:fixgeometries": ["Vuelve a revisar la calidad de los datos de «{out}»"],
    "native:dissolve": ["Mide el área de «{out}»"],
    "native:intersection": ["Calcula el área de cada polígono de «{out}» en hectáreas"],
    "native:reprojectlayer": ["Calcula el área de «{out}» en hectáreas"],
}

def suggest(steps, k=3):
    """steps: [(herramienta, args, capas_creadas)] del último turno -> hasta `k` frases."""
    out = []
    last_out = None
    processing_steps = 0
    for tool, args, created in steps:
        key = tool
        if tool == "run_processing":
            key = (args or {}).get("algorithm", "")
            processing_steps += 1
        elif tool in NEXT:
            processing_steps += 1
        if created:
            last_out = created[-1]
        phrases = NEXT.get(key)
        if phrases and last_out:
            out = [p.format(out=last_out) for p in phrases]
    if not last_out:
        return []
    if processing_steps >= 2:
        out = ["Guarda este flujo como modelo de Processing"] + out
    seen, res = set(), []
    for p in out:
        if p not in seen:
            seen.add(p)
            res.append(p)
    return res[:k]
