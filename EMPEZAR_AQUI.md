# Owen en Windows

Esta carpeta contiene una copia de desarrollo de Owen. Puedes probarla sin cambiar el complemento instalado en QGIS.

## Cómo probar la copia

1. En el Explorador de archivos, haz doble clic en **Probar_Owen.cmd**.
2. Espera a que terminen las cinco pruebas. El programa usa el Python de QGIS y crea datos de ejemplo en carpetas temporales. Puedes dejar tu proyecto abierto.
3. Si aparece **Todo correcto**, la copia pasó las cinco pruebas. Si falla alguna, conserva el nombre de la prueba y el mensaje. Presiona una tecla para cerrar la ventana.

El lanzador comprueba los planes, la definición de SRC, la elección de bandas, las consultas espaciales y los índices. No instala el complemento ni carga el modelo de lenguaje.

## Qué hacer con los tres archivos

Puedes conservar los originales en Descargas. No tienes que importarlos en QGIS.

| Archivo | Para qué sirve |
|---|---|
| Owen_Continuidad.md | Explica las dos propuestas de GitHub y las tareas que faltaban. Esta página registra el trabajo posterior. |
| Owen_Instrucciones.txt | Recoge preferencias y criterios para revisar futuros cambios. |
| Owen_Resultados.csv | Guarda las mediciones anteriores. Puedes abrirlo en Excel como CSV con codificación UTF-8 y separador de coma. |

Los totales del CSV coinciden con la suma de sus familias. En el examen anterior, las reglas pasaron de 50 a 55 aciertos de 100. Las 1,000 variantes dieron 920 aciertos. La repetición con ambas propuestas abarcó únicamente los 80 casos de errores. Esos resultados no miden esta copia ni permiten asignarle una puntuación de 1,000 sobre 1,000.

## Qué cambió en el análisis

En el modo **Acciones** puedes combinar varios filtros numéricos con una distancia. En la prueba, Caseríos es una capa de puntos y Acequias es una capa de líneas. El campo POBTOT indica habitantes y altura se expresa en metros.

> Extrae Caseríos con más de 150 habitantes y altura menor a 200 a menos de 500 m de Acequias.

Antes se omitía la altura. Con la corrección queda un solo punto, el de clave 1. El situado a 500 m queda fuera de la consulta estricta. Un punto cercano a dos acequias se cuenta una sola vez. La prueba verifica la confirmación del plan y deshace las capas creadas.

Para tus propios proyectos cambia los nombres por los de tus capas y usa las unidades de la tabla. Revisa el [manual de peticiones](owen/resources/manual/03_pedir.md). Estos cambios sólo están en la copia de desarrollo.

## Estado técnico del 26 de diciembre de 2026

- La versión instalada era 2.80.8. La copia parte de [main 2.81.0](https://github.com/ChuyMap07/owen/commit/afb3ab091bceb044b8a3ef4b22fec1466c0e5ab2) y combina los borradores [184](https://github.com/ChuyMap07/owen/pull/184) y [186](https://github.com/ChuyMap07/owen/pull/186) en la rama local `local/owen-planes`. El commit de integración es `e126972`. No se cambió la versión ni se publicó nada.
- Las verificaciones originales en GitHub Actions del [184](https://github.com/ChuyMap07/owen/actions/runs/52005919336) y [186](https://github.com/ChuyMap07/owen/actions/runs/52004493366) pasaron por separado. La combinación se verificó localmente.
- En QGIS 4.0.2 de Windows, el NDVI de Landsat L2 simulado dio 0.594595 con bandas separadas y con una pila VRT. También pasaron los controles de calidad y series temporales. Faltan escenas reales.
- La batería general pasó 108 de 112 pruebas en la corrida inicial. Se repitieron las cuatro pendientes y pasaron individualmente. Se agregaron las capas de ejemplo al proyecto de prueba del manual (1,070 de 1,070 controles), se aceptaron finales de línea de Windows en la prueba de QField, se repitió la prueba de Perú tras un tiempo de espera y se verificó el cierre de procesos fuera del entorno restringido (9 de 9).
- El motor llama.cpp b12242 cargó el GGUF de Owen 1.7B v11 Q4_K_M desde Descargas. Se comprobó que su SHA-256 coincide con el [catálogo](https://github.com/ChuyMap07/owen-modelos/blob/main/catalog.json). El modelo solo confundió SRC con SRTM en una consulta breve. En Acciones, la regla local ahora responde «sistema de referencia de coordenadas». No se reentrenó el modelo ni se cambió su configuración en QGIS.

## Siguiente comprobación

Comparar las reglas, el modelo solo y el agente híbrido con los mismos proyectos nuevos, equipo y configuración. Medir aciertos geográficos, latencia y memoria. Mantener separadas las preguntas reservadas y evaluar escenas reales con metadatos y máscaras antes de usar los índices en un informe.
