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
