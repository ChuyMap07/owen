# Validación de Owen en Windows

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

## Siguiente evaluación

El grupo de varios pasos sigue siendo la principal debilidad del examen. Conviene construir consultas independientes con proyectos nuevos y verificar las entidades, los cálculos y las capas resultantes. Las pruebas de cambio de distancia y reanudación cubren casos concretos. Queda medir la versión final de la rama y las 1,000 variantes completas, probar escenas reales Landsat y Sentinel-2 con sus metadatos y evaluar la v12 cuando estén disponibles sus pesos.
