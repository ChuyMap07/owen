# Owen en Windows

Esta carpeta contiene Owen 2.81.1. La propuesta [194](https://github.com/ChuyMap07/owen/pull/194) amplía los análisis espaciales y la revisión de índices del [PR 189](https://github.com/ChuyMap07/owen/pull/189). Puedes probarla sin cambiar el complemento instalado en QGIS.

## Actualizar desde un ZIP

En QGIS abre **Complementos → Administrar e instalar complementos → Instalar a partir de ZIP**. Elige **owen-2.81.1.zip**, instala y reinicia QGIS. El ZIP de entrenamiento corresponde a los cuadernos de Colab. Para seguir entrenando la v12 conserva la carpeta de Drive que ya está usando el cuaderno.

Consulta el [informe de validación](docs/validacion/README.md) para distinguir las 1,000 variantes de los 12 problemas de varios pasos y repetir las pruebas con imágenes reales.

## Cómo probar la copia

1. En el Explorador de archivos, haz doble clic en **Probar_Owen.cmd**.
2. Espera a que terminen las seis pruebas. El programa usa el Python de QGIS y crea datos de ejemplo en carpetas temporales. Puedes dejar tu proyecto abierto.
3. Si aparece **Todo correcto**, la copia pasó las seis pruebas. Si falla alguna, conserva el nombre de la prueba y el mensaje. Presiona una tecla para cerrar la ventana.

El lanzador comprueba los planes, la definición de SRC, la elección de bandas, las consultas espaciales y los índices. No instala el complemento ni carga el modelo de lenguaje.

## Qué hacer con los tres archivos

Puedes conservar los originales en Descargas. No tienes que importarlos en QGIS.

| Archivo | Para qué sirve |
|---|---|
| Owen_Continuidad.md | Explica las dos propuestas de GitHub y las tareas que faltaban. Esta página registra el trabajo posterior. |
| Owen_Instrucciones.txt | Recoge preferencias y criterios para revisar futuros cambios. |
| Owen_Resultados.csv | Guarda las mediciones anteriores. Puedes abrirlo en Excel como CSV con codificación UTF-8 y separador de coma. |

El [CSV de la rama](docs/validacion/Owen_Resultados.csv) incluye las 34 filas anteriores y la nueva medición en Windows. En el examen anterior, las reglas pasaron de 50 a 55 aciertos de 100. Las 1,000 variantes dieron 920 aciertos. La repetición con ambas propuestas abarcó únicamente los 80 casos de errores.

## Qué se distribuye y cuándo

El complemento y el modelo se actualizan por separado. La nueva planificación se ejecuta en el complemento de QGIS. Para usarla hace falta instalar una versión que incluya esta rama. Cambiar sólo el archivo GGUF deja el código del complemento como estaba.

| Etapa | Recomendación |
|---|---|
| v12 en entrenamiento | Deja que termine la ejecución actual. Conserva su carpeta de Drive y revisa el archivo `resultado.json` antes de arrancar la v13. |
| Próxima actualización del complemento | Revisar e integrar las reglas y las pruebas. El planificador usa las mismas cinco herramientas que ya aparecen en el paquete de entrenamiento de la v12 a la v19. |
| v13 a v19 | Mantener la [secuencia de cuadernos](entrenamiento/README.md). Cada entrenamiento parte del adaptador anterior. Decidir si una familia requiere refuerzo según los resultados de la versión previa. |
| Posible v20 | Valorar ejemplos nuevos de planificación y recuperación de errores que todavía fallen con la v19. La v20 es una propuesta y aún no tiene cuaderno ni pesos. |

Se revisaron los ocho cuadernos y la configuración de `training/versiones.json` dentro del paquete. El paquete compartido corresponde al código 2.80.8. El entrenamiento de la v12 se mantiene independiente de la rama local.

## Qué cambió en el análisis

En el modo **Acciones** puedes combinar varios filtros numéricos con una distancia. En la prueba, Caseríos es una capa de puntos y Acequias es una capa de líneas. El campo POBTOT indica habitantes y altura se expresa en metros.

> Extrae Caseríos con más de 150 habitantes y altura menor a 200 a menos de 500 m de Acequias.

Antes se omitía la altura. Con la corrección queda un solo punto, el de clave 1. El situado a 500 m queda fuera de la consulta estricta. Un punto cercano a dos acequias se cuenta una sola vez. La prueba verifica la confirmación del plan y deshace las capas creadas.

También puedes combinar una zona con varias distancias. En el proyecto simulado, Humedal delimita un polígono y Veredas contiene una línea.

> Extrae Caseríos con POBTOT > 150 y altura <= 200 dentro de Humedal y a menos de 500 m de Acequias y a más de 25 m de Veredas.

En QGIS 4.0.2 quedó el punto de clave 3, incluso al invertir el orden de las condiciones espaciales. En una prueba independiente, el agente híbrido con v11 cargada propuso un plan de seis pasos y pidió confirmación. Las reglas decidieron los pasos. Este resultado no mide la capacidad del modelo por sí solo.

En el turno siguiente puedes escribir «Ahora a 510 m de Acequias». El resultado incluye las claves 3 y 5. Si omites «de Acequias», Owen pregunta qué distancia quieres ajustar. Si detienes un plan entre pasos, revisa las capas y confirma los pasos pendientes en el mismo chat.

Para tus propios proyectos cambia los nombres por los de tus capas y usa las unidades de la tabla. Revisa el [manual de peticiones](owen/resources/manual/03_pedir.md).

## Estado técnico del 26 de diciembre de 2026

- La versión instalada era 2.80.8. La copia parte de [main 2.81.0](https://github.com/ChuyMap07/owen/commit/afb3ab091bceb044b8a3ef4b22fec1466c0e5ab2) y combina los borradores [184](https://github.com/ChuyMap07/owen/pull/184) y [186](https://github.com/ChuyMap07/owen/pull/186) en [e126972](https://github.com/ChuyMap07/owen/commit/e126972). La rama de desarrollo está en GitHub. La versión instalada, los cuadernos de entrenamiento y la rama principal siguen sin cambios.
- Las verificaciones originales en GitHub Actions del [184](https://github.com/ChuyMap07/owen/actions/runs/52005919336) y [186](https://github.com/ChuyMap07/owen/actions/runs/52004493366) pasaron por separado. La combinación se verificó localmente.
- En QGIS 4.0.2 de Windows, el NDVI de Landsat L2 simulado dio 0.594595 con bandas separadas y con una pila VRT. El cálculo también dio ese valor en un archivo Float32 renombrado al indicar su escala y desplazamiento. Sin esos datos, Owen detectó la magnitud sospechosa y se detuvo. En una estructura SAFE simulada se comprobó la correspondencia de la máscara de 20 m con las bandas de 10 m. Faltan escenas reales.
- La batería general pasó 108 de 112 pruebas en la corrida inicial. Se repitieron las cuatro pendientes y pasaron individualmente. Se agregaron las capas de ejemplo al proyecto de prueba del manual (1,070 de 1,070 controles), se aceptaron finales de línea de Windows en la prueba de QField, se repitió la prueba de Perú tras un tiempo de espera y se verificó el cierre de procesos fuera del entorno restringido (9 de 9).
- El motor llama.cpp b12242 cargó el GGUF de Owen 1.7B v11 Q4_K_M desde Descargas. Se comprobó que su SHA-256 coincide con el [catálogo](https://github.com/ChuyMap07/owen-modelos/blob/main/catalog.json). El modelo solo confundió SRC con SRTM en una consulta breve. En Acciones, la regla local ahora responde «sistema de referencia de coordenadas». No se reentrenó el modelo ni se cambió su configuración en QGIS.

## Revisión de los planes con varias condiciones

Pasaron 48 controles de planificación, 33 de seguimiento, 15 de proximidad en QGIS, 299 de prioridades, 44 de operaciones habituales, 27 de inteligencia, 23 de revisión de planes, 5 de integridad del examen y las dos baterías del manual. Estos son controles de desarrollo sobre casos de prueba. La corrida general de 112 baterías descrita arriba corresponde a la etapa anterior.

## Resultados en Windows

La [evaluación de 100 casos](docs/validacion/README.md) dio **57 aciertos con reglas** antes del último cambio de seguimiento y pausa. En el grupo de varios pasos quedaron 0 de 12. En una consulta de desarrollo independiente con dos distancias, las reglas y el híbrido propusieron los cinco pasos en los tres intentos. La v11 sola falló en los tres. Consulta los [tiempos y la memoria](docs/validacion/Comparacion_v11.csv).

En la corrida posterior de desarrollo pasaron 112 de 113 baterías. El entorno aislado bloqueó la consulta de procesos de Windows. Al repetir `motor_suelto_t.py` fuera de ese entorno pasaron sus nueve controles. También pasaron por separado la nueva prueba del medidor, las dos pruebas del manual y las seis del lanzador de Windows.

## Correcciones del 27 de diciembre

Owen ya distingue una zona como Colima en una tabla de polígonos y puede encadenar filtros de población, pendiente, distancia y exclusión con un mapa para imprimir. El [manual de peticiones](owen/resources/manual/03_pedir.md) incluye las capas y los campos del ejemplo. El [informe de validación](docs/validacion/README.md) contiene la comparación de herramientas en 266 peticiones. También se mejoró el evaluador de respuestas textuales. Los pesos y las ejecuciones de entrenamiento anteriores no cambian.

## Siguiente comprobación

Ampliar la comparación de los tres modos a proyectos nuevos y verificar los resultados geográficos. Mantener separadas las preguntas reservadas y evaluar escenas reales con metadatos y máscaras antes de usar los índices en un informe.
