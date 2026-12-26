---
titulo: Análisis espacial
icono: buffer
grupo: Trabajar con tus datos
resumen: Buffers, recortes, uniones, distancias y limpieza de geometrías.
herramientas: search_algorithms, describe_algorithm, run_processing, open_algorithm, buffer_layer, clip_layer, dissolve_layer, intersect_layers, split_by_lines, extract_by_location, difference_layers, merge_layers, centroids, count_points_in_polygons, spatial_join, near_features, stats_by_polygon, voronoi_polygons, polygon_areas, convert_geometry, triangulate, interpolate, kernel_density, proximity_map, weighted_overlay, travel_time_area, geocode, reverse_geocode, find_nearby, check_data_quality, verify_result, fix_topology, batch_process, compare_versions, map_version_changes, measure_point_shifts, map_point_shifts, make_output_folder, save_products
---
## Lo de todos los días

- `Haz un buffer de 500 m a las escuelas`
- `Recorta los ríos con los municipios`
- `Disuelve los municipios`
- `Disuelve los municipios por región`: une los que comparten el mismo valor en ese campo
- `Cuenta las escuelas que caen en cada municipio`
- `Extrae las escuelas que están dentro de la zona de estudio`
- `Diferencia de parcelas con la zona de estudio`
- `Quita de los municipios lo que cae en las zonas inundables`

Para recortar con un solo elemento, di su nombre: **recorta los ríos con el municipio San Marcos**.

El resultado siempre es una capa nueva. La original no cambia.

## Distancias y cercanía

- `Escuelas a menos de 2 km de los ríos`
- `Haz un mapa de distancia a los ríos`
- `Haz polígonos de Voronoi de las escuelas`
- `Isócrona a 10 minutos a pie desde las escuelas`

> Un buffer mide en **línea recta**. Para tiempos de traslado por calles pide una isócrona, que necesita una capa de calles.

## Densidad e interpolación

- `Haz una densidad kernel de las escuelas con radio de 2 km`
- `Interpola el campo lluvia de las estaciones`

## Buscar direcciones

- `Busca la dirección Avenida Hidalgo 100, Reynosa, Tamaulipas`

La dirección se envía a OpenStreetMap. No escribas ahí datos privados.

## Revisar y arreglar

- `Revisa la calidad de los datos de parcelas`
- `Corrige la topología de parcelas`
- `Verifica el último resultado`

## Comparar dos versiones de una capa

Si tienes el inventario de enero y el de junio, Owen dice qué se agregó, qué se quitó y qué cambió. Ábrelo en **Conexiones › Comparar versiones**. Las dos capas necesitan un campo con la misma clave.

## Cualquier otra herramienta

QGIS trae cientos de geoprocesos y Owen puede usarlos por su nombre:

- `Simplifica los ríos con tolerancia de 100 m`
