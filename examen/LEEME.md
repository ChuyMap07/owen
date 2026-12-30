# Examen de Owen: 100 peticiones de QGIS

Mide qué tan cerca está Owen de un modelo grande (Opus) **dentro de QGIS**. No compara palabras ni nombres de
herramientas: abre un proyecto inventado, manda la petición por el chat real de Owen, deja que ejecute y revisa si la
capa, el color, la selección, el archivo o la cifra quedaron bien. Cualquier camino correcto vale.

## Reglas

1. **Estas frases nunca se usan para entrenar.** Lo comprueba `pruebas/examen_t.py`.
2. **La mitad (número par) es reservada.** Sirve sólo para medir: no se corrige Owen a partir de esos fallos. Los fallos de
   las abiertas sí se estudian. Si las abiertas suben y las reservadas no, Owen se está aprendiendo el examen.
3. Se cambia una pregunta sólo si su calificación es injusta, y entonces se vuelve a correr a los dos.

## Correrlo

Hace falta QGIS (sin pantalla) con matplotlib, `llama-server` b12242 y el GGUF del modelo:

```text
export QT_QPA_PLATFORM=offscreen
python examen/correr.py owen   --salida r_owen --modelo owen-1.7b-v11-Q4_K_M.gguf --motor llama-server
python examen/correr.py reglas --salida r_reglas --procesos 4
python examen/correr.py plan   --salida r_opus --respuestas examen/respuestas_opus.json --procesos 4
python examen/informe.py r_owen r_opus
```

`--solo 013,014` corre algunas; `--faltan` continúa una corrida cortada. Con `modelo` en lugar de `owen` contesta el modelo
sin las reglas. Con 3 hilos de CPU, Owen tarda entre 1 y 2 horas.

## Lo que el examen no dice

- El proyecto es inventado y las peticiones las escribió Claude. Faltan peticiones reales de Chuy.
- Las respuestas de Opus las dio el mismo Claude que escribió las preguntas, así que su nota es un **techo**: prueba que la
  petición se puede resolver con las herramientas de Owen, no cuánto sacaría Opus sin conocer el examen.
- Las descargas (grupo «Pedir datos») sólo revisan qué se pidió bajar; no salen a Internet.
- El plan se acepta solo: la persona que revisa la tarjeta y corrige no está representada.

## Resultados

**Todas las corridas juntas, por grupo y pregunta por pregunta, están en [RESULTADOS.md](RESULTADOS.md).** Lo escribe
`python examen/tabla.py`: correrlo cada vez que se guarde una corrida nueva en `examen/resultados/`.

El detalle por pregunta está en `examen/resultados/`. Una sola corrida de cada uno, en Linux con QGIS 4.4 y 3 hilos de CPU.
Tres o cuatro peticiones de diferencia entre dos versiones pueden ser casualidad.

| Fecha | Quién | Total | Abiertas | Reservadas |
|---|---|---|---|---|
| 26-dic-2026 | Opus 5.6 (referencia, techo) | 99 | 49 / 50 | 50 / 50 |
| 26-dic-2026 | Owen 2.80.8 con el modelo v11 | 33 | 19 / 50 | 14 / 50 |
| 26-dic-2026 | Owen 2.81.0 con el modelo v11 (mismo modelo, reglas y herramientas corregidas) | 58 | 38 / 50 | 20 / 50 |
| 30-dic-2026 | Owen 2.85.0 sólo con reglas, sin modelo | 63 | 46 / 50 | 17 / 50 |
| 30-dic-2026 | Owen 2.85.0 con el modelo v11 | 72 | 47 / 50 | 25 / 50 |
| 30-dic-2026 | Owen 2.85.0 con el modelo v12 | 68 | 47 / 50 | 21 / 50 |
| 30-dic-2026 | Owen 2.85.0 con el modelo v13 | 70 | 47 / 50 | 23 / 50 |
| 27-dic-2026 | Owen 2.81.0 con Qwen3.5-4B sin entrenar y sin pensar (candidato para María) | 68 | 40 / 50 | 28 / 50 |
| 30-dic-2026 | Owen 2.85.0 con Qwen3.5-4B sin entrenar y sin pensar | 71 | 46 / 50 | 25 / 50 |

Owen v11 por grupo: consultas 3/12, selección y tablas 2/10, geoprocesos 7/14, ráster 5/10, simbología 2/10, mapas 4/10,
varios pasos 0/12, dudas 3/8, pedir datos 7/8, seguir la conversación 0/6.

Owen 2.81.0 por grupo: consultas 5/12, selección y tablas 6/10, geoprocesos 11/14, ráster 5/10, simbología 6/10, mapas 9/10,
varios pasos 0/12, dudas 4/8, pedir datos 7/8, seguir la conversación 5/6. Sólo bajó la 041. Contestó 65 de las 100 en 5 segundos
o menos (antes, 50). **La mitad abierta ya no sirve para comparar**: las correcciones salieron de sus fallos y subió 19 puntos,
contra 6 de las reservadas. La cifra que dice cuánto mejoró Owen con peticiones nuevas es la de las reservadas: de 28 % a 40 %.

En la primera corrida se leyeron también los fallos de las reservadas, para comprobar que el revisor califica bien. No se
corrige nada a partir de ellas.

**v11 contra v12 (30-dic-2026).** Mismo Owen 2.85.0, mismo equipo, 4 hilos. La v12 falló cuatro que la v11 resolvió (008, 010, 018 y 084,
todas reservadas) y no ganó ninguna. Es una sola corrida y la diferencia cabe en la casualidad, pero no muestra que la v12 mejore el trabajo
diario. Sólo 27 preguntas llegan al modelo: la v11 resolvió 8 y la v12, 4. Con la lista larga de herramientas y sin la referencia SIG, que es
como se entrenó la v12, resolvió 6 de esas 27. Como las reglas solas ya sacan 63, **para juzgar un modelo nuevo hay que correr también el
anterior con el mismo Owen**; comparar con la nota de una versión vieja del complemento engaña.

**v13 (30-dic-2026).** Mismo Owen 2.85.0 y mismo equipo. Contra la v11 gana una (096) y pierde tres (004, 010 y 018), todas reservadas: con
una sola corrida es un empate. De las 27 peticiones que llegan al modelo, la v11 resolvió 8, la v12, 4 y la v13, 7. En «varios pasos»
no resolvió ninguna que no resuelvan ya las reglas.

**Qwen3.5-4B con Owen 2.85.0 (30-dic-2026).** Se repitieron las 27 peticiones que llegan al modelo; las demás se tomaron de «sólo reglas» (llevan
`"reglas": true`). Resolvió 9 de esas 27, contra 8 de la v11 y 7 de la v13: empate. Ganó 5 y perdió 4 contra la v11. Tardó casi el doble por
petición (mediana 206 s contra 108 s). El tope por turno se subió de 420 a 1500 segundos y el motor se abrió sin `--cache-reuse`.
