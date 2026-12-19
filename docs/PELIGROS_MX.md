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
