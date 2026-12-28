---
titulo: Imágenes de satélite y reconocer objetos
icono: eye
grupo: Estudios completos
resumen: NDVI, cambios entre dos años, clasificación y detección de edificios o árboles.
herramientas: ndvi, ndvi_trend, load_landsat, band_composite, spectral_index, unsupervised_classification, vegetation_change, vegetation_cover, compare_periods, satellite_change, class_change, change_check_points, change_accuracy, classify_image, create_training_layer, water_mask, detect_change, geoai_status, install_ai_package, download_ai_model, run_ai_model, evaluate_objects, review_objects, finish_object_review, vectorize_image, georeference_image
---
## Conseguir una imagen

- `Descarga Sentinel-2 de la zona de estudio entre 2025-01-01 y 2025-01-31`

Si la zona cae entre dos imágenes, Owen junta las del mismo día. Si todas tienen muchas nubes, te dice cuál es la más despejada para que amplíes las fechas.

Son gratis y sin cuenta. Cada celda mide 10 m. Si ya tienes imágenes Landsat: `Carga las imágenes Landsat de la carpeta D:/landsat`.

## Vegetación y agua

- `Calcula el NDVI de la imagen`
- `Haz una composición en falso color de la imagen`
- `Extrae el agua de la imagen`
- `Clasificación no supervisada de la imagen en 5 clases`

## Cómo comprobar los índices

- `Calcula el NDSI de la imagen`

Conserva los nombres originales y los archivos auxiliares. Para Landsat Collection 2 L2 usa las bandas SR. Owen aplica el factor 0.0000275 y resta 0.2. En L1 necesita el MTL de la misma escena (TXT o XML) para obtener reflectancia en el techo de la atmósfera. Eso no incluye corrección atmosférica. En Sentinel-2 conserva la estructura SAFE con el XML de producto. El cálculo usa los desplazamientos de cada banda y la cuantificación del XML.

La escala y el desplazamiento explícitos de GDAL tienen prioridad. Si una banda flotante carece de calibración, Owen supone que ya contiene reflectancia y marca el resultado como provisional. Si detecta valores válidos de magnitud mayor que 2 en esa banda, detiene el cálculo y pide revisar la escala. Es una comprobación preventiva. Los valores pequeños por sí solos tampoco demuestran que la imagen esté calibrada.

Si renombraste una imagen o la convertiste a Float32, comprueba la escala y el desplazamiento del producto original. Evita combinar números digitales sin calibrar con una banda corregida. Para índices con constantes, como EVI y SAVI, utiliza reflectancia. Si la calibración está documentada, Owen avisa cuántos valores de banda están fuera del intervalo de −2 a 2 y continúa. Revisa esos píxeles antes de interpretar el resultado. Owen conserva valores del índice fuera del intervalo de −1 a 1 con una advertencia. El denominador cero produce NoData.

Las bandas separadas necesitan el mismo SRC, origen, resolución y tamaño. El NDVI usa B5 y B4 en Landsat 8/9, B4 y B3 en Landsat 4/5/7 y B8 y B4 en Sentinel-2. Para pilas personalizadas comprueba el orden de las bandas. NDSI y MNDWI comparten la fórmula verde y SWIR1, pero requieren interpretaciones distintas. El NDSI por sí solo no demuestra que haya nieve.

Con QA_PIXEL se excluyen relleno, nubes dilatadas, cirros, nubes y sombras. Con SCL se excluyen las clases 0, 1, 3, 8, 9 y 10. Se conserva la nieve. Si faltan estas máscaras, Owen lo indica. Consulta OWEN_INDEX y OWEN_METHOD en los metadatos del GeoTIFF para revisar el índice, las bandas y el método. Para comparar fechas evita mezclar niveles de procesamiento. Si tienes NDVI anteriores de Landsat L2 calculados directamente con valores digitales, vuelve a crearlos a partir de las bandas originales.

## ¿Qué cambió entre dos años?

- `¿Qué cambió en esta vista entre 2019 y 2024?`
- `Compara con satélite los cambios de la carta F14B24 entre 2019 y 2024`

Owen elige imágenes de la misma época del año y sin nubes, y entrega las manchas de cambio, las **zonas dudosas** y las dos imágenes para comparar a simple vista.

Para saber qué tan confiable es el resultado:

1. `Crea 30 puntos para revisar los cambios`
2. En cada punto, elige en el campo **real** lo que ves en la imagen.
3. `Calcula la exactitud del mapa de cambios`

> Un cultivo cosechado también se ve como pérdida de vegetación. Y Sentinel-2 no distingue una construcción de un terreno limpio.

## Reconocer edificios, árboles o autos

Hace falta una foto aérea o de dron detallada, de unos 50 cm por celda o mejor. Descarga antes el modelo en **Configuración › IA geoespacial**.

1. `Detecta los edificios en la ortofoto`
2. `Revisa los objetos` te lleva uno por uno, empezando por los más dudosos. Contesta «correcto», «incorrecto» o «siguiente».
3. `Termina la revisión` crea una capa limpia y dice qué tan preciso fue.

Funciona bien con casas separadas y mal en zonas muy densas. En nuestras pruebas acertó entre 84 y 91 % en Las Vegas, y menos de 35 % en Shanghái. **Mide siempre en tu zona** antes de usar los números.

## Mapas escaneados

- `Vectoriza la imagen`
- `Instala el lector de texto`: se hace una sola vez y sirve para leer leyendas, cartas e informes escaneados.
- `Georreferencia la imagen escaneada`: Owen te pide el archivo, el sistema de coordenadas y al menos tres cruces de la cuadrícula. También puedes usar **Capa › Georreferenciador** de QGIS, donde los puntos se marcan con el ratón.
