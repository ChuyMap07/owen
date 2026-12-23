---
titulo: Relieve y agua
icono: chart
grupo: Trabajar con tus datos
resumen: Modelos de elevación, pendientes, sombreado, perfiles y cuencas.
herramientas: hillshade, slope, aspect, contours, reclassify_slope, find_depressions, flow_accumulation, stream_order, main_channel, basin_morphometry, hypsometric_curve, terrain_profile, viewshed, delineate_watersheds, drainage_density, terrain_ruggedness, flood_zones, landslide_susceptibility, raster_statistics, raster_calculator, zonal_statistics, sample_raster_values, reclassify_raster, raster_to_polygons, landuse_stats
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

## Perfiles y vistas

- `Haz el perfil del terreno sobre los ríos`
- `Cuenca visual desde los miradores con radio de 5 km`

## Cuencas

1. `Delimita las cuencas del MDE`
2. `Calcula el orden de Strahler de los ríos`
3. `Calcula la morfometría de la cuenca`
4. `Haz la curva hipsométrica de la cuenca`

## Riesgo por el terreno

- `Haz un mapa de zonas inundables con el MDE y los ríos`
- `Haz un mapa de susceptibilidad a deslizamientos`

Son mapas de **exploración**: muestran dónde es más probable, con base en la forma del terreno. No sustituyen un estudio hidráulico o geotécnico.
