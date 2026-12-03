# Batería de la lista de Chuy (2 dic 2026): (id, frase, herramienta esperada o None si es pregunta)
CTX = '''SRC del mapa: EPSG:32614
Capas:
- mde [id=dem] raster, SRC EPSG:32614, 1 banda
- rios [id=rios] vector/LineString, campos: fid:Integer64, nombre:String
- cuenca [id=cuenca] vector/Polygon, campos: fid:Integer64, nombre:String
- localidades [id=loc] vector/Point, campos: fid:Integer64, NOM_LOC:String, POB:Integer, CVE_MUN:String
- municipios [id=mun] vector/Polygon, campos: fid:Integer64, CVE_MUN:String, NOMGEO:String, POB:Integer
- carreteras [id=car] vector/LineString, campos: fid:Integer64, tipo:String
- geologia [id=geo] vector/Polygon, campos: fid:Integer64, CLAVE:String, LITOLOGIA:String
- uso_suelo_2015 [id=us15] raster, 1 banda
- uso_suelo_2023 [id=us23] raster, 1 banda
- landsat_2015 [id=l15] raster, 7 bandas
- landsat_2023 [id=l23] raster, 7 bandas
- parcelas [id=par] vector/Polygon, campos: fid:Integer64, uso:String
'''
B = [
 # geología
 ("geo1","vectoriza la carta geológica C:/cartas/E14A11.pdf", "import_map_pdf"),
 # hidrología / terreno
 ("h1","clasifica los ríos por el orden de Strahler", "stream_order"),
 ("h2","haz el mapa de pendientes del mde", "slope"),
 ("h3","calcula la orientación de laderas del mde", "aspect"),
 ("h4","clasifica las pendientes en categorías, por ejemplo superiores a 25 grados", "reclassify_slope"),
 ("h5","calcula la rugosidad del terreno del mde", "terrain_ruggedness"),
 ("h6","identifica las depresiones del mde", "find_depressions"),
 ("h7","calcula la dirección de flujo y la acumulación de flujo del mde", "flow_accumulation"),
 ("h8","identifica la red de drenaje del mde", "delineate_watersheds"),
 ("h9","calcula la densidad de drenaje de la cuenca", "drainage_density"),
 ("h10","calcula el perímetro y el área de la cuenca", "basin_morphometry"),
 ("h11","identifica el cauce principal de la cuenca", "main_channel"),
 ("h12","genera la curva hipsométrica de la cuenca", "hypsometric_curve"),
 ("h13","calcula el índice de compacidad de Gravelius de la cuenca", "basin_morphometry"),
 ("h14","calcula el área entre curvas cada 50 m para la curva hipsométrica", "hypsometric_curve"),
 ("h15","normaliza la curva hipsométrica", "hypsometric_curve"),
 ("h16","haz el álgebra de mapas mde * 2", "raster_calculator"),
 # percepción remota
 ("r1","carga las imágenes Landsat de la carpeta C:/landsat/LC08_2023", "load_landsat"),
 ("r2","haz una composición RGB 4 3 2 de landsat_2023", "band_composite"),
 ("r3","calcula el NDVI de landsat_2023", "spectral_index"),
 ("r4","calcula el NDWI de landsat_2023", "spectral_index"),
 ("r5","calcula el NDBI de landsat_2023", "spectral_index"),
 ("r6","haz una clasificación supervisada de landsat_2023", "classify_image"),
 ("r7","haz una clasificación no supervisada de landsat_2023 en 6 clases", "unsupervised_classification"),
 ("r8","corta landsat_2023 con el polígono de la cuenca", "clip_layer"),
 ("r9","compara landsat_2015 y landsat_2023 para identificar cambios en la cobertura vegetal", "vegetation_change"),
 # análisis
 ("a1","identifica zonas susceptibles a deslizamientos con pendiente, geología y cobertura vegetal", "landslide_susceptibility"),
 ("a2","identifica zonas inundables considerando elevación y proximidad a cauces", "flood_zones"),
 ("a3","calcula la cobertura vegetal dentro de la cuenca", "vegetation_cover"),
 ("a4","identifica áreas de deforestación entre 2015 y 2023", "vegetation_change"),
 ("a5","genera un mapa de proximidad a carreteras", "proximity_map"),
 ("a6","identifica las localidades ubicadas dentro de zonas de riesgo", "extract_by_location"),
 ("a7","realiza una evaluación multicriterio para identificar zonas prioritarias de conservación", "weighted_overlay"),
 ("a8","identifica cambios en el uso de suelo entre uso_suelo_2015 y uso_suelo_2023", "landuse_change"),
 # vectorial y datos
 ("l_cm","agrega lineas guias de 1cm por lado", "add_layout_guides"),
 ("v1","carga el shapefile C:/datos/escuelas.shp", "add_layer_from_file"),
 ("v2","organiza las capas en grupos", "organize_layers"),
 ("v3","exporta municipios a geopackage", "export_layer"),
 ("v4","crea una carpeta de salida para los resultados", "make_output_folder"),
 ("v5","disuelve municipios por CVE_MUN", "dissolve_layer"),
 ("v6","calcula la distancia de cada localidad al río más cercano", "near_features"),
 ("v7","convierte la capa de ríos a puntos", "convert_geometry"),
 ("v8","convierte las localidades en polígonos", "convert_geometry"),
 ("v9","genera polígonos de Voronoi de las localidades", "voronoi_polygons"),
 ("v10","calcula el área de los polígonos de municipios y sus estadísticas", "polygon_areas"),
 ("d1","identifica los campos vacíos de localidades", "find_empty_values"),
 ("d2","elimina los registros duplicados de localidades", "remove_duplicates"),
 ("d3","crea un nuevo campo con el área en hectáreas en municipios", "add_calculated_field"),
 ("d4","calcula estadísticas descriptivas del campo POB de localidades", "field_statistics"),
 ("d5","agrupa los registros de localidades por CVE_MUN", "summarize_by_field"),
 ("d6","une la tabla poblacion a municipios por CVE_MUN", "join_table"),
 ("d7","ejecuta la consulta SQL select * from localidades where POB > 1000", "create_query_layer"),
 ("d8","filtra las localidades con población superior a 5,000 habitantes", "set_layer_filter"),
 ("d9","calcula estadísticas de localidades por municipio", "zonal_or_summary"),
 ("d10","exporta localidades a Excel", "export_layer"),
 ("d11","exporta localidades a CSV", "export_layer"),
 # layouts / cartografía
 ("l1","crea un diseño de impresión tamaño carta", "create_layout"),
 ("l2","agrega un mapa, título, escala gráfica y flecha norte", "add_layout_*"),
 ("l3","genera una leyenda personalizada con solo municipios y localidades", "add_layout_legend"),
 ("l4","configura una cuadrícula de coordenadas", "add_map_grid"),
 ("l5","agrega las fuentes cartográficas: INEGI 2020", "add_layout_label"),
 ("l6","configura la escala 1:50,000", "set_layout_map_scale"),
 ("l7","exporta el mapa a PDF en 300 DPI", "export_layout"),
 ("l8","genera un atlas cartográfico por municipio", "create_atlas"),
 ("l9","crea un mapa temático de densidad de población de municipios", "density_map"),
 ("l10","aplica simbología graduada a municipios según POB", "set_graduated_style"),
 ("c1","haz un mapa bivariado de municipios con POB y la densidad", "bivariate_map"),
 ("c2","haz un mapa multivariado de municipios con varias variables", "multivariate_map"),
 ("c3","haz un mapa univariado de municipios por POB", "set_graduated_style"),
 # automatización
 ("s1","crea un script PyQGIS que cargue todas las capas de una carpeta", "script"),
 ("s2","carga todas las capas de la carpeta C:/datos", "load_folder"),
 ("s3","genera buffers de 500 m para rios y carreteras", "batch_buffer"),
 ("s4","calcula el área de todos los polígonos", "polygon_areas"),
 ("s5","reproyecta todas las capas a EPSG:32614", "batch_reproject"),
 ("s6","exporta todas las capas a GeoPackage", "batch_export"),
 ("s7","identifica errores geométricos en todas las capas", "check_data_quality"),
 ("s8","guarda los procesos de esta conversación como modelo", "save_as_model"),
 ("s9","genera un mapa PDF por cada municipio", "create_atlas"),
 # PostGIS
 ("p1","conéctate a la base de datos PostgreSQL", "list_db_connections"),
 ("p2","importa municipios a PostGIS", "import_to_postgis"),
 ("p3","ejecuta en PostGIS una consulta ST_Intersects entre localidades y municipios", "preview_db_sql"),
]
Q = [
 "¿Qué significa que una cuenca tenga una densidad de drenaje elevada?",
 "¿Qué relación existe entre la pendiente y la susceptibilidad a procesos de remoción en masa?",
 "¿Qué diferencias existen entre NDVI y NDWI?",
 "¿Por qué es importante utilizar un sistema de coordenadas proyectado para calcular superficies?",
 "¿Qué consecuencias tiene utilizar un MDE de 30 metros para delimitar una cuenca pequeña?",
 "¿Qué limitaciones tiene una clasificación supervisada?",
 "¿Qué información necesito para realizar un análisis de inundaciones?",
 "¿Qué errores metodológicos podría cometer al realizar un análisis multicriterio?",
]
