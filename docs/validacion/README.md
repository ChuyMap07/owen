# Validación de Owen en Windows

Consulta la [comparación de v11, v12 y v13 y los ajustes del cuaderno v14](V14.md) para distinguir el autoexamen de Colab de los resultados en QGIS.

La [guía de v15 a v19](V15_V19.md) explica cómo continuar con el mismo modelo de 1.7B, recuperar una sesión y comparar cada resultado.

## Owen 2.81.1

Las [1,000 variantes](https://github.com/ChuyMap07/owen/actions/runs/52197265338) con reglas y QGIS 4.0 dieron 1,000 aciertos en diez grupos de cien. La ejecución corresponde a [99854b1](https://github.com/ChuyMap07/owen/commit/99854b135f488cbc7dc4bf310343aa19e5256e56), antes de cambiar el lector de XML y de ajustar el número de versión. Estas familias repiten estructuras con valores y capas distintos. Las 100 de varios pasos sólo cubren un patrón de población y distancia. Los 80 casos de errores comprueban que se rechacen bandas inexistentes.

| Familia | Aciertos | Familia | Aciertos |
|---|---:|---|---:|
| Vectorial | 150/150 | Ráster | 150/150 |
| Cartografía | 120/120 | Hidrografía | 100/100 |
| Imagen | 100/100 | Tablas | 80/80 |
| SRC | 80/80 | Errores | 80/80 |
| Varios pasos | 100/100 | Seguimiento | 40/40 |

En el grupo de **12 consultas complejas del examen original**, las reglas pasaron de 1 a 6 aciertos en QGIS 4.0.2 de Windows. Las abiertas pasaron de 1/6 a 6/6 y las reservadas se mantuvieron en 0/6. Los casos abiertos ayudaron a desarrollar las correcciones. No se ha demostrado una mejora en casos reservados y no se recalculó la nota del examen de 100. Estas pruebas se ejecutaron sin la v12.

Se compararon los diez índices del complemento con un cálculo independiente en NumPy sobre dos ventanas reales. Se leyeron los coeficientes del MTL de nivel 2 y del XML de Sentinel, y se verificaron la máscara de validez y los valores de cada píxel. La tolerancia absoluta y relativa fue de 0.000001.

| Producto y ventana | NDVI válido | Mayor diferencia absoluta en los 10 índices |
|---|---:|---:|
| Landsat 9 LC09_L2SP_026047_20260108_20260109_02_T1, columnas y filas desde 3328, lado 1024 | 1,048,394 de 1,048,576 | 0.000000386 |
| Sentinel-2A S2A_MSIL2A_20250324T172721_R012_T13QFB_20250324T213913, desde columna 2560 y fila 6144 de la malla de 10 m, lado 1024 | 624,568 de 1,048,576 | 0.000000306 |

El producto Landsat local conservaba las bandas SR, QA_PIXEL y los parámetros de [USGS](https://www.usgs.gov/faqs/how-do-i-use-a-scale-factor-landsat-level-2-science-products). Para [Sentinel-2A](https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a/items/S2A_MSIL2A_20250324T172721_R012_T13QFB_20250324T213913) se usaron datos Copernicus Sentinel modificados de 2025, con el XML MTD_MSIL2A y la máscara SCL de 20 m. Para índices que requieren SWIR se usó la malla de 20 m, B8A cuando se requiere infrarrojo cercano y el promedio de las bandas visibles en bloques de 2 por 2. La prueba verifica cálculo y calibración en esas ventanas. No evalúa la exactitud de las clases de cobertura ni de la detección de nubes.

Para repetir desde la raíz, usa el Python de QGIS con GDAL y NumPy. Descomprime Landsat en una carpeta exclusiva. Para Sentinel guarda los recortes de las bandas B02, B03, B04, B08, B8A, B11 y B12 y SCL con los nombres originales, georreferenciación y resolución nativa, junto con el XML. El recorte de 20 m empieza en columna 1280 y fila 3072 y mide 512 píxeles por lado.

```text
python scripts/validar_indices_reales.py L9 carpeta_landsat --ventana 3328 3328 1024
python scripts/validar_indices_reales.py S2 carpeta_recortes_sentinel
```

Para evaluar las 1,000 variantes se usa el flujo **Variantes de Owen en QGIS**. Cada grupo corre cien proyectos independientes con el mismo ejecutor del examen. El registro final de cada grupo distingue los fallos de ejecución de las respuestas incorrectas. Se puede repetir un grupo con `python examen/grupo.py 1` hasta `python examen/grupo.py 10` en el entorno de QGIS.

## Historial

Estos resultados corresponden a la rama [mejoras/owen-planes](https://github.com/ChuyMap07/owen/tree/mejoras/owen-planes). La guía [Empezar aquí](../../EMPEZAR_AQUI.md) explica cómo probar la copia en QGIS.

## Examen de 100 casos

Se usó una copia aislada de [abad0da](https://github.com/ChuyMap07/owen/commit/abad0da6a97ea0e81ff3a511a3d6dd4fc7e7929b) en Windows con QGIS 4.0.2 y tres procesos. Se aplicaron las correcciones de Windows de `examen/correr.py` y `examen/datos.py` para cargar Processing, aislar los perfiles y abrir la tabla CSV mediante una URI válida. Se conservaron las preguntas y los criterios de evaluación. La copia precede a los ajustes de distancia y pausa de [14c268f](https://github.com/ChuyMap07/owen/commit/14c268fcf8ca76a1a50e70e0bce12ea405f95378).

| Indicador | Resultado |
|---|---:|
| Aciertos con reglas | 57/100 |
| Parte abierta | 40/50 |
| Parte reservada | 17/50 |
| Casos de varios pasos | 0/12 |
| Casos sin turnos | 0 |
| Mediana por caso | 1,7 s |
| Percentil 95 por caso | 3,6 s |

Se sumaron los segundos de los turnos de cada caso y se tomó el valor en la posición 95 de los 100 tiempos ordenados. Se registraron 106 turnos. La medición excluye el arranque de QGIS. Hubo otras pruebas en el equipo durante parte de la ejecución.

[Owen_Resultados.csv](Owen_Resultados.csv) conserva las 34 filas de mediciones previas y añade 11 filas de esta corrida. Los 50 y 55 aciertos anteriores se midieron en otro entorno. Para atribuir una diferencia a los cambios de código hace falta repetir la comparación en el mismo equipo. Los 80 aciertos de la repetición parcial tampoco sustituyen una evaluación completa de las 1,000 variantes.

Para repetir el examen desde la raíz, usa Python de QGIS con Processing, un perfil temporal y una carpeta de salida nueva. El examen confirma y ejecuta planes en proyectos simulados. Mantén separadas las preguntas reservadas de los datos de entrenamiento y de las correcciones.

```text
python examen/correr.py reglas --salida resultados_nuevos --procesos 3
python examen/informe.py resultados_nuevos
```

## Comparación de los tres modos

La [comparación de v11](Comparacion_v11.csv) mide la propuesta de un plan para una sola petición de desarrollo. Se repitió tres veces por modo, con proyectos de ejemplo idénticos. No se ejecutaron las herramientas.

> Extrae Parajes con cota > 50 a menos de 200 m de Vías y a más de 500 m de Pozos.

| Modo | Plan exacto | Primera llamada | Segunda | Tercera |
|---|---:|---:|---:|---:|
| Reglas | 3/3 | 1,3325 s | 0,0034 s | 0,0022 s |
| Híbrido | 3/3 | 0,0016 s | 0,0021 s | 0,0023 s |
| Solo v11 | 0/3 | 83,5337 s | 22,7963 s | 23,5582 s |

Se compararon la acción, el orden de cinco herramientas y todos sus argumentos, incluidas las referencias entre pasos. Un plan alternativo puede ser válido aun si no coincide exactamente. En este ensayo la v11 sola propuso una herramienta inexistente en el primer intento y una disolución en los otros dos. El modo híbrido eligió las reglas en los tres turnos.

La columna «fría» del CSV indica la primera llamada de cada modo. Se ejecutaron en orden dentro de un mismo proceso Python, así que el híbrido reutilizó módulos que cargó la primera prueba. El tiempo empieza tras armar los mensajes e incluye el arranque del servidor cuando se necesita. Con solo tres repeticiones no se puede estimar la velocidad habitual del sistema.

Se usaron Owen 1.7B v11 Q4_K_M, llama.cpp b12242, contexto de 8192 tokens, API 2, temperatura 0 y un límite de 700 tokens de salida. El pico de memoria residente de llama-server fue de **2008,5 MiB**. La cifra corresponde al servidor y excluye QGIS y el proceso Python. Los campos de memoria quedan vacíos cuando el motor no se inicia o el sistema no facilita la medición.

## Revisión del 27 de diciembre de 2026

Se aplicó el mismo [medidor de herramientas](../../pruebas/cobertura_herramientas.py) a [0e2cb91](https://github.com/ChuyMap07/owen/commit/0e2cb91dd2f70d0a88fffd8f70341f83947bea6e) y a la revisión. Se usaron 266 peticiones de desarrollo con API 2. La lista original de 118 peticiones de la revisión externa no estaba disponible.

| Medida | Antes | Después |
|---|---:|---:|
| Herramienta prevista entre las diez primeras | 224/266 | 263/266 |
| Herramienta prevista con sus parámetros disponibles | 224/266 | 264/266 |
| Firmas del catálogo clásico perdidas al compactar, sumadas en todas las consultas | 8,245 | 0 |
| Mediana estimada de tokens de herramientas en modo compacto | 1,283.5 | 2,343 |
| Mediana estimada de tokens de herramientas en modo clásico | 5,313 | 5,309 |

El selector prioriza los pasos que reconocen las reglas y conserva las firmas del catálogo clásico. El aumento del tamaño de la lista permite ver los argumentos y el riesgo de las herramientas secundarias. La prueba mide disponibilidad de la primera herramienta, no aciertos del modelo, velocidad ni resultados de QGIS.

En una segunda medición con `--autoexamen` se conservaron las 105 peticiones que requieren herramientas, incluidas las repeticiones. La herramienta prevista quedó entre las diez primeras en 71 casos frente a 63 antes del cambio. Estuvo disponible con sus parámetros en 95 casos frente a 70 antes del cambio. El catálogo clásico la ofrecía en 81 casos. Esta serie se mide por separado de las 266 peticiones de desarrollo.

En las 1,797 entradas distintas de `pruebas/cobertura.py` se compararon la ruta, la acción y los nombres ordenados de las herramientas con el PR 186 y con la base de 2.81.0. Coincidieron en esas tablas. Los argumentos y las variantes de lenguaje adicionales se revisaron aparte en las pruebas específicas.

En QGIS 4.0.2 se usaron polígonos inventados con nombres de estados. De tres escuelas, dos quedaron dentro de Colima y una fuera. Se comprobó además la creación y el deshacer de un mapa del resultado. El evaluador compartido con entrenamiento reconoce reformulaciones acotadas. Las respuestas libres fuera de esos patrones todavía pueden requerir revisión humana.

### Práctica sintética

Se generaron en memoria 1,000 ejemplos de `training/practica_sig.py` con semilla 281. Las seis plantillas produjeron 200 consultas rutinarias, 250 cadenas, 200 correcciones, 150 explicaciones de método, 100 seguimientos y 100 aclaraciones. En [e5f1153](https://github.com/ChuyMap07/owen/commit/e5f11532516a19e973aa025b6fc0eb4fefcf4786) las 250 cadenas omitían la firma de la segunda herramienta en el contexto del modelo. Al pedir primero el radio, la regla se detenía tras proponer el área de influencia.

Con la corrección, las 250 cadenas dieron los dos pasos previstos, incluidos la distancia, las capas y la referencia al paso anterior. Todas las herramientas solicitadas en las respuestas de los 1,000 ejemplos tenían sus parámetros disponibles. La prueba en QGIS con tres puntos y dos líneas devolvió dos puntos interiores y uno exterior. El control automático en `pruebas/inteligencia_t.py` repite un bloque de 20 ejemplos. La revisión comprueba el material de práctica y el planificador. Las 1,000 variantes del examen son otro conjunto. No se entrenó ningún modelo.

## Siguiente evaluación

El grupo de varios pasos sigue siendo la principal debilidad del examen. Conviene construir consultas independientes con proyectos nuevos y verificar las entidades, los cálculos y las capas resultantes. Queda repetir el examen completo y evaluar la v12 cuando estén disponibles sus pesos.
