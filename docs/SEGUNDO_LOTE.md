# Pruebas de Owen 2.44.0

Vista previa sobre los cambios de 2.43.0. Prueba en una copia del proyecto y reinicia QGIS al cambiar de versión. Las frases con «cuenca» suponen una capa poligonal pequeña con ese nombre. Las consultas a fuentes externas envían los parámetros geográficos necesarios al servicio. Revisa las condiciones de uso y evita enviar ubicaciones sensibles.

## Relieve, imágenes y vegetación

- «Descarga WorldCover de la carta F14B24». Comprueba las clases y las superficies del recorte con [WorldCover](https://registry.opendata.aws/esa-worldcover-vito/index.html).
- «Baja Sentinel-2 para cuenca de 2025-01-01 a 2025-01-30 con 10% de nubes». Se selecciona una escena de los primeros 100 resultados de [Earth Search](https://earth-search.aws.element84.com/v1/). El porcentaje corresponde a la escena completa. Revisa las nubes y la cobertura dentro del área.
- «Descarga el DEM Copernicus de cuenca». Revisa el relieve y la proyección UTM. Se usa el [modelo de superficie de Copernicus](https://registry.opendata.aws/copernicus-dem/). El límite de 40 millones de celdas puede exigir dividir el área.

## Calles, especies y áreas protegidas

- «Descarga calles y escuelas de OSM de cuenca». Trabaja con un polígono dentro de 10 × 10 km. Se consultan nodos y vías mediante [Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html). Quedan fuera las relaciones. Conserva la atribución a OpenStreetMap y sus colaboradores.
- «Descarga GBIF de "Panthera onca"». La [búsqueda de registros](https://techdocs.gbif.org/en/openapi/v1/occurrence) pide hasta 900 por defecto, con un máximo de 3000. La riqueza observada depende del esfuerzo de muestreo. Para obtener un DOI usa el procedimiento de descarga de GBIF.
- Descarga la capa de polígonos de [Protected Planet](https://www.protectedplanet.net/en/data/wdpca?tab=WDPCA) de acuerdo con sus términos. Cárgala como «WDPA» con los campos ISO3 e IUCN_CAT. Prueba «filtra WDPA de Perú» o «áreas protegidas WDPA en cuenca». Owen lee tu capa local sin pedir una clave.

## Clima y población

- «Climograma WorldClim en -70.66, -33.45» usa longitud y latitud. «Climograma CHIRPS 2020 de cuenca» añade una columna de lluvia mensual del año elegido al CSV. Las normales de [WorldClim](https://worldclim.org/data/worldclim21.html) y la serie de [CHIRPS](https://chc.ucsb.edu/data/chirps3) representan periodos diferentes. Para un polígono se toma un punto interior. La clasificación climática es aproximada.
- «Censo de Brasil densidade por municípios do estado 33» usa el [IBGE](https://servicodados.ibge.gov.br/api/v3/agregados/4714/metadados) de 2022 por estado o municipio. Para sectores prueba «censo IBGE por setores censitários do município 3127909». Se unen los polígonos definitivos y los [agregados del IBGE](https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/Agregados_por_Setor_csv/) por CD_SETOR. La consulta descarga unos 15 MB de tabla nacional y la geometría municipal. Los resultados incluyen la variable solicitada entre población, viviendas, superficie y densidad. «Descarga censo de Chile 2024 por comunas de la región 13» consulta el [INE](https://services5.arcgis.com/hUyD8u3TeZLKPe4T/arcgis/rest/services/Censo2024_v2/FeatureServer). «Censo de Colombia por departamentos viviendas» usa el [DANE](https://geoportal.dane.gov.co/mparcgis/rest/services/MGN2018) de 2018. Comprueba los códigos y la cobertura antes de comparar territorios.

## Campo y entrenamiento

«Prepara QField para afloramientos» crea un paquete local. También admite uso de suelo, daños, suelos, árboles y GPS. Revisa el proyecto, copia la carpeta al dispositivo y valida el formulario y las fotografías sin conexión. Conserva un respaldo antes de importar. Prueba «recibe de QField "/ruta/carpeta"» y «genera fichas de QField "/ruta/carpeta"» con tu ruta de regreso. La transferencia es manual. Consulta los [formatos de QField](https://docs.qfield.org/reference/data-format/).

Para llevar un mapa sin conexión usa «prepara QField para árboles en cuenca con mapa base ortofoto» con la capa local ortofoto. Para pedir descargas en México usa «prepara QField para GPS en cuenca con apoyos INEGI, CEM, SGM y USV». Enumera sólo las fuentes que quieres. INEGI aporta ríos y caminos, CEM aporta sombreado, SGM aporta geología y USV aporta uso de suelo. Las primeras descargas pueden ocupar varios GB y se cargan en el proyecto. Comprueba el espacio disponible antes de confirmar.

El paquete crea un GeoTIFF de referencia de 2010 × 900 píxeles con la extensión de trabajo y una imagen para las fichas. Es una vista fija a la escala de la campaña. Revisa la cobertura y las superposiciones antes de salir. Cuando una captura cae fuera del mapa base, la ficha lo indica y muestra el croquis de la campaña. Conserva las atribuciones de los proveedores. El empaquetado es portátil y no sustituye una sincronización con cambios concurrentes.

Para preparar v9 sigue la [guía de entrenamiento](../training/README.md#preparar-v9). El adaptador privado v8 se proporciona por separado en Drive. La vista previa sigue funcionando con el modelo actual.
