---
titulo: Capas, colores y etiquetas
icono: palette
grupo: Trabajar con tus datos
resumen: Abrir capas, darles color, etiquetarlas y ordenar el proyecto.
herramientas: zoom_to_features, color_features, set_layer_color, set_layer_visibility, set_layer_style, set_style, set_categorized_style, set_graduated_style, set_labels, set_layer_opacity, set_raster_style, auto_style, list_color_ramps, rename_layer, remove_layer, zoom_to_layer, add_layer_from_file, add_world_map, list_basemaps, add_basemap, set_project_crs, set_layer_crs, crs_report, set_project_title, organize_layers, move_layer, duplicate_layer, zoom_full, zoom_to_coordinates, export_map_image, show_feature_count, save_project, set_heatmap_style, set_proportional_symbols, load_folder, analyze_project, find_color_palettes, apply_pastel_colors, apply_color_palette, bivariate_map, multivariate_map, density_map, spatial_bookmark, set_scale_visibility, set_project_scales, zoom_native_resolution, set_diagrams, reproject_layer, make_layers_permanent, export_layer, package_project
---
## Abrir

- `Carga todas las capas de la carpeta D:/Datos`
- `Agrega un mapa base de OpenStreetMap`
- `Carga el mapa del mundo`

También puedes arrastrar el archivo al chat. Para planos de AutoCAD y archivos de ArcGIS mira [Archivos y conexiones](17_archivos.md).

## Colores

- `Pinta los municipios de azul claro`
- `Pinta Jalisco de rojo`
- `Pinta los municipios por el campo POBTOT en 5 clases`
- `Categoriza las escuelas por el campo tipo`
- `Haz un mapa de calor de las escuelas`
- `Pon la capa ríos con 50 % de transparencia`

**Colores pastel:** `Pinta los municipios con colores pastel`.

**Paletas de Sanzo Wada:** Owen trae 348 combinaciones armónicas de este artista japonés.

- `Muéstrame paletas de Wada con azules`
- `Aplica la combinación 120 de Wada a los municipios`

## Etiquetas

- `Etiqueta los municipios con su nombre`
- `Quita las etiquetas de los municipios`

## Moverte por el mapa

- `Acerca el mapa a Chiapas`
- `Haz zoom a la capa ríos`
- `Oculta todas las capas menos los municipios`
- `Crea un marcador de esta vista llamado Centro`

## Ordenar el proyecto

- `Mueve la capa ríos hasta arriba`
- `Organiza las capas en grupos`
- `Cambia el nombre de la capa ríos a Hidrografía`
- `Haz permanentes las capas temporales`

> QGIS borra las **capas temporales** al cerrar. Hazlas permanentes si las quieres conservar.

## Sistema de coordenadas

Si algo cae en el lugar equivocado o las distancias salen raras, casi siempre es el sistema de coordenadas (SRC).

- `Revisa el SRC del proyecto`
- `Cambia el SRC del proyecto a EPSG:6372`
- `Reproyecta la capa ríos a UTM 14N`

**Asignar** un SRC sólo corrige una etiqueta mal puesta. **Reproyectar** crea una copia con las coordenadas convertidas. Si dudas, pide reproyectar.

## Guardar y compartir

- `Guarda el proyecto`
- `Exporta la capa municipios a shapefile`
- `Empaqueta el proyecto para compartirlo`
