---
titulo: Relieve y agua
icono: chart
grupo: Trabajar con tus datos
resumen: Modelos de elevación, pendientes, sombreado, perfiles y cuencas.
herramientas: hillshade, slope, aspect, contours, reclassify_slope, find_depressions, flow_accumulation, stream_order, main_channel, basin_morphometry, basin_geomorphology, hypsometric_curve, terrain_profile, viewshed, delineate_watersheds, drainage_density, terrain_ruggedness, flood_zones, landslide_susceptibility, raster_statistics, raster_calculator, zonal_statistics, sample_raster_values, reclassify_raster, raster_to_polygons, landuse_stats
---
Todo parte de un **modelo digital de elevación** (MDE), una imagen donde cada celda guarda la altura del terreno.

## Conseguir el MDE

| De dónde | Escribe | Detalle |
|---|---|---|
| INEGI (CEM) | `Descarga el MDE de la carta F14B24` | 15 m, sólo México. La primera vez baja un archivo nacional de unos 9.5 GB |
| Copernicus | `Descarga el relieve de Copernicus de la zona de estudio` | 30 m, todo el mundo. Descarga pequeña |
| Curvas de nivel | `Interpola un MDE con las curvas de nivel` | Depende de la separación de las curvas |

> Si tu conexión es lenta o sólo quieres una zona pequeña, empieza con Copernicus.

## Mapas del terreno

- `Haz un sombreado del MDE`
- `Calcula las pendientes del MDE en porcentaje`
- `Haz curvas de nivel cada 20 m con el MDE`
- `Calcula la orientación de las laderas del MDE`
- `Clasifica las pendientes en 5 clases`

Para que el modelo del terreno deje de verse gris: **ponle colores de altitud al MDE**.

## Perfiles y vistas

- `Haz el perfil del terreno sobre los ríos`
- `Cuenca visual desde los miradores con radio de 5 km`

## Cuencas

1. `Delimita las cuencas del MDE`
2. `Calcula el orden de Strahler de los ríos`
3. `Calcula la morfometría de la cuenca`
4. `Haz la curva hipsométrica de la cuenca`

## Parámetros geomorfológicos en Excel

`Calcula los parámetros geomorfológicos de la cuenca en Excel`

Owen mide la cuenca con el MDE y entrega un libro que muestra todo el proceso, con fórmulas que puedes revisar:

![Gráficas y mapa de una cuenca en el Excel](img/cuenca_excel.png)

| Hoja | Qué trae |
|---|---|
| **Resumen** | Una fila por cuenca y las gráficas que las comparan |
| **Una por cuenca** | Área, perímetro, Gravelius, elongación, factor de forma, altitudes media, mediana y frecuente, tabla por franjas, frecuencias, curva hipsométrica, rectángulo equivalente y mapa |
| **Guía** | La fórmula, el autor y cómo se lee cada parámetro |

- Con una capa de ríos agrega densidad de drenaje, orden de Strahler y perfil del cauce principal. Si no la tienes: `Identifica la red de drenaje del MDE`.
- Para comparar varias, usa una capa con un polígono por cuenca, o nombra las capas. Caben hasta 12.
- Para cambiar el ancho de las franjas: `Calcula la morfometría de la cuenca con intervalos de 50 m`.
- Para llenarla a mano: `Dame la plantilla de Excel de geomorfología de cuencas`. Escribe sólo en las **celdas amarillas**; las gráficas se dibujan solas.

> El tipo de cuenca y el patrón de drenaje no se calculan: escríbelos tú después de ver el mapa.

## Riesgo por el terreno

- `Haz un mapa de zonas inundables con el MDE y los ríos`
- `Haz un mapa de susceptibilidad a deslizamientos`

Son mapas de **exploración**: muestran dónde es más probable, con base en la forma del terreno. No sustituyen un estudio hidráulico o geotécnico.
