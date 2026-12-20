# Preparar Owen v10 después de v9

Esta rama aporta el generador y el cuaderno. Los pesos de v9 se conservan. Ningún comando local de preparación entrena el modelo, publica archivos ni abre Drive.

## Integración previa

Revisa e integra #88 para las reglas y las plantillas de repaso. Después integra #89 y #92 (datos y uniones), #90 y #91 (indicadores y atlas), #94 y #95 (hojas de Costa Rica y Guatemala). Si falta un componente, el generador se detiene. Las ramas de atlas y Costa Rica son exploratorias. Revisa sus limitaciones antes de incluirlas en el modelo.

## Piloto sin GPU

Desde la raíz del código integrado ejecuta lo siguiente.

```sh
python pruebas/v10_t.py
python training/preparar_v10.py --conversations 100 --seed 2027 --out prueba_v10
```

Elige una carpeta nueva en cada ejecución. El registro se extrae en una carpeta temporal. No se escribe en el catálogo de herramientas ni en los datos de v9. Las tres particiones tienen once familias nuevas de ejemplos sintéticos, repaso y comprobaciones de cobertura. Los casos revisados del repositorio se incluyen sólo en entrenamiento. El piloto comprueba los nombres, argumentos, rutas de la API 2 y las aclaraciones. Los ejemplos sobre el formato de una hoja de Excel describen una llamada explícita. No abren las aplicaciones.

## Ejecución en Colab

1. Termina v9 y comprueba el adaptador LoRA. En Drive se busca `owen-entrenamiento-v9/<ejecución>/owen-1.7b-v9-lora`. Para escoger entre varias ejecuciones rellena `EJECUCION_V9` en el cuaderno.
2. Descarga desde GitHub el ZIP de la revisión integrada y abre `training/owen_v10_colab.ipynb` en una sesión nueva de Colab. El cuaderno requiere el ZIP de código completo. Selecciona una GPU y revisa el consumo previsto.
3. Comprueba el resumen de las tres particiones antes de entrenar. Se usan la API 2, 5000 conversaciones base y un objetivo de dos filas de repaso por ejemplo nuevo. La prueba alterna grupos nuevos y de repaso. Los resultados se conservan bajo `owen-entrenamiento-v10/<ejecución>`.
4. Revisa los errores por herramienta e idioma y compara con v9 en los mismos casos reservados. El piloto es sintético. Para valorar la experiencia real todavía hacen falta las pruebas independientes con personas nuevas. La publicación del modelo se gestiona por separado.

## Repaso reforzado del curso

En v9 bajó un poco lo del curso («clases» 82.6 → 78.3 %). `preparar_v10.py` le da el doble de repaso a `course`, `course_ask`, `course_chain` y `course_concept` (`make_incremental.py --boost … --boost-factor 2`) y pone 6 de cada una al principio de la prueba para medirlas mejor. Con 5000 conversaciones quedan 4470 filas de entrenamiento (1300 nuevas y 3170 de repaso de 110 plantillas). Al publicar: `make_catalog_entry.py --tool-api 2 --min-plugin 2.45.0`.
