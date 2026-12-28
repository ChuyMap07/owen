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

## Comparar zonas

Con una capa de polígonos llamada Distritos y otra de vegetación que contiene la clase Manglar, pide «¿Qué distrito tiene mayor proporción de manglar?» o «Calcula la superficie de manglar por distrito». Las dos capas deben tener el mismo SRC conocido. Owen calcula las áreas en una proyección equivalente (EPSG:6933) y cuenta una sola vez las superficies de la misma clase que se superponen. El campo virtual de la copia depende de la capa de vegetación. Conserva esa capa o exporta el resultado antes de retirarla.

Para representar una tasa, prueba «Colorea las camas por mil habitantes por distrito». La capa de puntos debe tener un campo numérico camas y los distritos un campo de población. Owen suma las camas de los puntos interiores. Los puntos sobre el límite quedan fuera. Las zonas con población nula o no positiva quedan sin tasa. Si hay varios años de población y no especificas uno, Owen propone el más reciente. Comprueba el campo en el plan.

Puedes pedir «Compara los empleados de Clínicas con personal de la tabla Nómina y dime dónde difieren». Usa una sola clave identificable por tabla, como clave o codigo. Owen compara los registros que coinciden por clave, omite valores nulos y claves repetidas en la tabla consultada y muestra hasta 50 diferencias.

Para delimitar un área, pide «Busca zonas a menos de 600 m de Caminos y a más de 1,5 km de Clínicas y sin manglar». El resultado incluye la franja cercana a los caminos después de restar las dos exclusiones. Recorta la salida si necesitas limitarla a un municipio. Las distancias son en línea recta.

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
