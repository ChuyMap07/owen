# Hoja 24-k de Matucana

El 18 de diciembre de 2026 se probó el rectángulo de la hoja entre las longitudes −76,5 y −76 y las latitudes −12 y −11,5 en EPSG:4326. Se comprobó el servicio del IGN de Perú tanto por [FeatureServer](https://www.idep.gob.pe/geoportal/rest/services/SERVICIOS_IGN/CULTURAL_100K/FeatureServer) como por [MapServer](https://www.idep.gob.pe/geoportal/rest/services/SERVICIOS_IGN/CULTURAL_100K/MapServer).

Las consultas de conteo de localidades (Casco Urbano, capa 1), edificaciones (capa 0) y [vegetación natural](https://www.idep.gob.pe/geoportal/rest/services/SERVICIOS_IGN/VEGETACION_100K/MapServer/0) agotaron 16 segundos en la primera ruta y 18 en la segunda. La descripción de las dos capas culturales sí respondió. También se agotaron 32 segundos en las consultas culturales limitadas a un registro con filtro por departamento y latitud.

No se pudo verificar una descarga completa. Un tiempo de espera no demuestra que la hoja carezca de objetos. Owen reserva parte del tiempo del tema para la segunda ruta, distingue los errores de las colecciones válidas vacías y conserva lo descargado anteriormente si falla la red. Para repetir la prueba solicita «descarga las localidades, construcciones y vegetación de la hoja 24-k de Perú». No se sustituyen por capas de otra escala.
