# Owen v11 · Preparación del entrenamiento

## Orden de uso

Primero termina v10 y revisa el adaptador LoRA que quieras conservar. Integra las ramas de v11 en una copia actual de Owen con los cambios de v10 hasta #106. Repite las pruebas antes de usar el [cuaderno de Colab](../training/owen_v11_colab.ipynb). El cuaderno busca `owen-entrenamiento-v10/<ejecución>/owen-1.7b-v10-lora` en Drive. Si hay varias carpetas, fija `EJECUCION_V10`. Se necesita el adaptador completo. El GGUF de inferencia por sí solo es insuficiente.

Sube a Colab el ZIP descargado de GitHub de la **revisión integrada**. El cuaderno comprueba la presencia del código de las herramientas y del repaso de campo de v10. La rama acumulada de esta propuesta conserva la base congelada de #100 para facilitar la revisión. La ejecución final requiere las plantillas integradas después de #100. No uses directamente el ZIP de esta rama para entrenar.

## Comprobación local

Desde la raíz del proyecto, con Python y las dependencias de las pruebas, ejecuta lo siguiente en un directorio de salida nuevo.

```sh
python pruebas/entrenamiento_v11_t.py
python training/preparar_v11.py --conversations 100 --seed 2028 --out piloto_v11
```

`--conversations` controla las conversaciones base de entrenamiento. Los ejemplos de repaso multivuelta producen varias filas. El generador reserva ocho casos independientes antes de crear las particiones. Genera ejemplos de control de calidad, buffer, aclaración de distancia, revisión por lotes, tendencia de NDVI, fechas ausentes, comparación cartográfica y fuentes faltantes. Valida las llamadas contra el registro actual y usa la API 2. Se incluye repaso sintético de v9 y v10 con un objetivo de dos filas por ejemplo nuevo, mínimos por familia y refuerzo de curso si está disponible. Los ejercicios personales y las pausas guardadas quedan fuera.

Los archivos son `train.jsonl`, `val.jsonl`, `test.jsonl`, `reserva.jsonl` y `resumen_v11.json`, además del marcador `.incremental`. El generador rechaza un destino existente. El modo `--verify` está pensado para la carpeta de datos de v11. Verifica que los mensajes de entrada completos no se repitan entre particiones y ordena de nuevo el examen al principio de `test.jsonl` después de traducir. Un contexto distinto puede contener una frase parecida. Las preguntas reservadas quedan fuera de entrenamiento y validación.

## Evaluación y límites

El cuaderno genera 5000 conversaciones base y conserva resultados en una carpeta nueva bajo `owen-entrenamiento-v11`. Revisa el resumen antes de ejecutar las celdas de GPU. Se evalúan hasta 150 filas con los mismos mensajes antes y después de ajustar el LoRA. El informe separa las etiquetas `examen11_*`, `v11_*` y el curso. Comprueba también las filas omitidas por longitud, los argumentos geográficos y las respuestas de aclaración. La métrica por acción no evalúa la calidad lingüística de la pregunta. Ocho casos son una comprobación inicial. Hace falta validar con tareas reales y más personas antes de publicar.

Este flujo prepara y evalúa una ejecución que inicia el propietario en Colab. No instala pesos en QGIS ni publica un modelo. Las versiones de las dependencias quedan registradas. El rendimiento y el uso de memoria dependen de la GPU y de los paquetes disponibles.
