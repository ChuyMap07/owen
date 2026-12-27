# Evaluación local del asistente de Owen

Los resultados de este documento corresponden al PR 186 sobre 2.81.0. La copia local de revisión incluye también la corrección de reflectancia del PR 184. Sus pruebas en Windows se describen en [Empezar aquí](../EMPEZAR_AQUI.md).

## Qué se midió

En Linux con QGIS 3.40.6 se ejecutaron las 100 peticiones originales en proyectos nuevos, con el motor de reglas y sin GGUF. La referencia se tomó de afb3ab09. Se mantuvo el mismo calificador. Los cinco cambios de resultado se observaron en la mitad abierta, que ya se utilizó para el desarrollo. La precisión en peticiones nuevas sigue pendiente de mejora.

| Ejecución | Abiertas | Reservadas | Total |
|---|---:|---:|---:|
| Reglas de 2.81.0 | 34/50 | 16/50 | 50/100 |
| Reglas con planes enlazados | 39/50 | 16/50 | 55/100 |

El examen publicado en examen/LEEME.md informa 58/100 con v11 y reglas en 2.81.0. La referencia de Opus 5.6 reutiliza respuestas del autor de la prueba. Para atribuir cambios al modelo hacen falta los mismos pesos, motor y versión de QGIS en todas las corridas. No se usaron las preguntas como material de entrenamiento.

## Repetición

En un entorno de PyQGIS con Processing disponible, ejecuta desde la raíz y usa una carpeta de salida diferente por configuración. El examen acepta automáticamente los planes en un entorno de prueba. Utiliza un perfil aislado y datos sintéticos.

```bash
export QT_QPA_PLATFORM=offscreen
python examen/correr.py reglas --salida resultados/reglas --procesos 3
python examen/correr.py owen --salida resultados/hibrido --modelo "$GGUF" --motor "$MOTOR"
python examen/correr.py modelo --salida resultados/modelo --modelo "$GGUF" --motor "$MOTOR"
python examen/correr.py plan --salida resultados/opus --respuestas examen/respuestas_opus.json
python examen/informe.py resultados/hibrido resultados/opus
python examen/correr.py reglas --variantes --salida resultados/variantes --procesos 3
```

La opción --variantes construye 1,000 casos parametrizados en diez familias. Ejemplo de muestra pequeña con --solo V0001,V0151,V0301,V0421,V0521,V0621,V0701,V0781,V0861,V0961. Usa --faltan con el mismo proveedor para continuar. Cada caso abre QGIS de nuevo. Se comprueban geometrías de áreas de influencia, matrices y mallas, opacidad, proximidad a ríos, umbrales espectrales, consultas de tabla, reproyección, manejo de bandas inexistentes, cadenas con filtros y conversaciones. Son variaciones de plantillas, no 1,000 problemas independientes. La familia hidrográfica mide proximidad a ríos y no delimitación de cuencas. No existen respuestas publicadas de Opus para esta ampliación. No se deben comparar sus porcentajes con el examen original.

## Contexto y validación

La búsqueda local usa BM25 y similitud coseno de vectores de doce conceptos definidos en código. No requiere servidor, descarga ni modelo neuronal de embeddings. En cuatro consultas de pruebas/inteligencia_t.py el estimador del complemento pasó de 5938, 6516, 5315 y 4203 tokens de herramientas a 1389, 1325, 1124 y 1083. El texto total incluye además proyecto, referencias y conversación. Falta medir el tiempo de inferencia y la pérdida de cobertura con el modelo instalado.

Los planes validan sus referencias relativas antes de confirmar. Las salidas reales se resuelven después de ejecutar cada paso. Un error conocido incluye orientación para el siguiente intento. Tras una acción parcial se conserva la revisión manual de los pasos pendientes. Nunca se repite automáticamente una escritura que podría haber dejado cambios. La memoria de procedencia guarda un subconjunto de parámetros y no sustituye el procedimiento completo.

## Práctica de entrenamiento

```bash
python training/practica_sig.py practica.jsonl --cantidad 1000 --semilla 281
python pruebas/examen_t.py
python pruebas/inteligencia_t.py
```

El generador crea un archivo nuevo en formato de mensajes para entrenamiento supervisado. Usa 20 % de rutina, 25 % de cadenas, 20 % de corrección, 15 % de método, 10 % de seguimiento y 10 % de aclaración. Revisa una muestra y mezcla con ejemplos variados de repaso antes de entrenar. Son seis plantillas especializadas en español. No reemplaces el conjunto completo con estas filas. No se modifican adaptadores, pesos ni catálogos. El evaluador de JSON ahora penaliza capas ambiguas, parámetros añadidos y mensajes distintos. Recalcula las líneas de base con la misma versión del evaluador.
