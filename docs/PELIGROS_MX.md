# Peligros municipales en México

Prueba en el chat de Owen con alguna de estas frases.

- «Descarga CENAPRED de Reynosa, Tamaulipas» consulta los cinco temas.
- «RMGIR granizo del estado de Tamaulipas» descarga los municipios de ese estado.
- «CENAPRED ciclones del municipio 28032» usa la clave cuando hay nombres repetidos.
- «CENAPRED frío y sequía en cuenca» recorta por la capa de polígonos cuenca. Si hay una selección, se usa sólo esa selección.

## Cómo interpretar el mapa

Se consultan los [servicios de la Red Mesoamericana de Gestión Integral de Riesgos](https://rmgir.proyectomesoamerica.org/portal/home/item.html?id=490e03043c614b05b2cc5d63b72d46da). La capa 8 identifica a CENAPRED para ciclones hasta 2015. Las capas 12, 16, 20 y 24 proceden del mismo servicio y describen bajas temperaturas, nevadas, granizadas y sequía, respectivamente. Cada tema conserva su atribución. La red ofrece una selección histórica y el catálogo puede diferir del Atlas Nacional de Riesgos actual.

El valor del municipio se mantiene al recortar. Un polígono pequeño dentro del municipio recibe el grado de todo el municipio. Evita usar este dato como pronóstico, dictamen de seguridad o delimitación de predios. La falta de registros deja la consulta sin resultado.

## Descarga y privacidad

`download_mx_hazards` se ejecuta bajo petición. Envía claves administrativas o la caja de la capa en WGS84. Owen resuelve los nombres en memoria y recorta localmente. El servicio no necesita claves de acceso. La carpeta RMGIR_Owen contiene una subcarpeta por consulta con GeoJSON y LEEME con fecha y fuentes. El parámetro `load=false` permite guardar sin abrir las capas.

## Atlas municipal exploratorio

«Atlas de riesgos de Reynosa» ejecuta la receta `atlas_riesgos`. Abre `atlas.html` desde la carpeta del resultado. Para imprimir usa el navegador y conserva el PNG al lado del informe. Las dos vistas comparten marco y norte. La consulta sólo de imagen responde a «descarga las zonas de inundación de Reynosa».

- La [imagen ANRI](https://rmgir.proyectomesoamerica.org/server/rest/services/RMGIR/M%C3%A9xico_ANRI/MapServer/2) muestra el índice para un periodo de retorno de 100 años. Se conserva el marco completo en GeoTIFF. Es una imagen renderizada, sin valores físicos por píxel.
- Owen lee localidades y metadatos del [catálogo de INEGI](https://www.inegi.org.mx/servicios/catalogounico/). Las cifras no publicadas quedan nulas. El [USGS](https://earthquake.usgs.gov/fdsnws/event/1/) recibe el rectángulo del municipio y el intervalo de los últimos cinco años completos. Owen filtra epicentros de magnitud al menos 4 por el contorno histórico. Una consulta fallida se registra aparte.
- «Atlas de riesgos de Reynosa con zona» utiliza una capa poligonal llamada zona. Si seleccionas polígonos se usa la selección. Owen intersecta sus límites con el contorno municipal, marca cada punto censal dentro y suma la población publicada de esas localidades. Verifica antes la fuente, fecha, clase y cobertura de la zona. Este método no conoce la distribución de las viviendas.
- «Atlas de riesgos de Reynosa con MDE» añade la exploración de deslizamientos por pendiente si el MDE local tiene unidades en metros y su extensión cruza el municipio. El resultado conserva la extensión del modelo en QGIS. Para un análisis detallado incorpora geología, vegetación e inventarios en `landslide_susceptibility`.

La consulta comparte claves o extensiones con los servicios indicados. El cruce con la capa de peligro y la lectura del MDE se hacen localmente. Los archivos se guardan en Atlas_MX_Owen. No se certifica una norma cartográfica. Antes de usar los resultados para tomar decisiones solicita revisión especializada.

Para reproducir la comprobación con servicios reales, ejecuta `pruebas/qgis_local/riesgos_t.py` en el entorno de QGIS con `OWEN_REAL_ATLAS=1`. Sin esa variable se usa la prueba local.
