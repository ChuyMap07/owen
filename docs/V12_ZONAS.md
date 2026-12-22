# Owen v12 · Buscar por zona

En **Fuentes de datos → Buscar por zona**, usa la vista del mapa, una capa de polígonos o un rectángulo WGS84 en orden oeste, sur, este, norte. Por ejemplo, `-100, 19, -98, 20` cubre parte del centro de México. Si hay polígonos seleccionados, Owen utiliza sólo esos. Divide las áreas que crucen el antimeridiano.

Selecciona la fuente y pulsa **Consultar**. Se envían los límites del rectángulo y el filtro solicitado a ese servicio. El recorte por polígonos ocurre en el equipo. Se muestran hasta 25 filas. **Guardar y añadir al mapa** conserva todas las geometrías recuperadas dentro de la zona, sin volver a consultar. Encontrarás GeoJSON y un LEEME con fecha, fuente, límites y filtros en la carpeta de descargas de Owen. Deshacer quita la capa del proyecto y conserva los archivos.

| Fuente | Ejemplo para el chat | Interpretación |
| --- | --- | --- |
| [NASA EONET](https://eonet.gsfc.nasa.gov/docs/v3) | Busca incendios de NASA en la vista actual de los últimos 7 días | Hasta 300 eventos abiertos o cerrados antes de recortar, de 1 a 90 días UTC, 30 por defecto. Un evento puede tener varias posiciones fechadas. Consulta la fuente original para verificarlo. |
| [NOAA METAR](https://aviationweather.gov/data/api/) | Consulta METAR en la vista actual | Hasta 400 informes recientes de estaciones aeronáuticas, con fecha UTC, temperatura, viento e informe original. La cobertura depende de las estaciones. |
| [GBIF](https://www.gbif.org/occurrence/search) | Busca aves de GBIF en la vista actual | Hasta 900 registros previos al recorte. Comprueba la licencia y cita cada conjunto. Para obtener un DOI usa la descarga formal de GBIF. |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Descarga escuelas de OSM en el mapa visible | Un tema por consulta, zonas de unos 10 × 10 km como máximo. Nodos y vías, sin relaciones multipolígono. © colaboradores de OpenStreetMap, ODbL. |

El chat propone una operación de descarga y carga con `search_zone`. Para revisar la muestra primero, usa el panel. Una respuesta vacía o limitada no demuestra ausencia de eventos o especies. Estas consultas son exploratorias. Para emergencias y navegación acude a los canales operativos oficiales.
