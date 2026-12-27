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

El detalle por pregunta está en `examen/resultados/`. Una sola corrida de cada uno, en Linux con QGIS 4.4 y 3 hilos de CPU.
Tres o cuatro peticiones de diferencia entre dos versiones pueden ser casualidad.

| Fecha | Quién | Total | Abiertas | Reservadas |
|---|---|---|---|---|
| 26-dic-2026 | Opus 5.6 (referencia, techo) | 99 | 49 / 50 | 50 / 50 |
| 26-dic-2026 | Owen 2.80.8 con el modelo v11 | 33 | 19 / 50 | 14 / 50 |
| 26-dic-2026 | Owen 2.81.0 con el modelo v11 (mismo modelo, reglas y herramientas corregidas) | 58 | 38 / 50 | 20 / 50 |
| 27-dic-2026 | Owen 2.81.0 con Qwen3.5-4B sin entrenar y sin pensar (candidato para María) | 68 | 40 / 50 | 28 / 50 |

Owen v11 por grupo: consultas 3/12, selección y tablas 2/10, geoprocesos 7/14, ráster 5/10, simbología 2/10, mapas 4/10,
varios pasos 0/12, dudas 3/8, pedir datos 7/8, seguir la conversación 0/6.

Owen 2.81.0 por grupo: consultas 5/12, selección y tablas 6/10, geoprocesos 11/14, ráster 5/10, simbología 6/10, mapas 9/10,
varios pasos 0/12, dudas 4/8, pedir datos 7/8, seguir la conversación 5/6. Sólo bajó la 041. Contestó 65 de las 100 en 5 segundos
o menos (antes, 50). **La mitad abierta ya no sirve para comparar**: las correcciones salieron de sus fallos y subió 19 puntos,
contra 6 de las reservadas. La cifra que dice cuánto mejoró Owen con peticiones nuevas es la de las reservadas: de 28 % a 40 %.

En la primera corrida se leyeron también los fallos de las reservadas, para comprobar que el revisor califica bien. No se
corrige nada a partir de ellas.

### Qwen3.5-4B, candidato para María (27-dic-2026)

Por grupo: consultas y cifras 9/12, selección y tablas 6/10, geoprocesos 10/14, ráster y terreno 7/10, simbología 8/10, mapas para imprimir 9/10, varios pasos 0/12, dudas y trampas 6/8, pedir datos 7/8, seguir la conversación 6/6. Contra v11 acierta 12 que fallaba y falla 2 (018 y 027). Sólo se repitieron las 37 peticiones que llegan al
modelo; las otras 63 las contestan las reglas y se tomaron de la corrida con v11 (llevan `"reglas": true`). El tope por turno se
subió de 420 a 1500 segundos.

| 4 núcleos de CPU, sin tarjeta gráfica | Owen v11 (1.7B) | Qwen3.5-4B |
|---|---|---|
| Leer las instrucciones (tokens/s) | 90 | 48 |
| Escribir (tokens/s) | 6 | 7 |
| Mediana por petición que contesta el modelo | 56 s | 148 s |
| Memoria del motor | 2.8 GB | 4.7 GB |
| Archivo | 1.1 GB | 2.7 GB |

El archivo es `Qwen3.5-4B-Q4_K_M.gguf` (Apache 2.0) de `ai/qwen3.5:4b-q4_K_M` en Docker Hub, SHA-256
`00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4`. Abre con `llama-server` b12242, que con esta arquitectura
no admite `--cache-reuse`. Para que piense hay que cambiar en una copia `enable_thinking`, `--reasoning-budget` y `max_tokens`.

**Pensando** (tope de 1,000 tokens de pensamiento por respuesta), sólo una muestra de 12 de las 37 que llegan al modelo, una de cada tres:
7 bien, contra 4 de las mismas 12 sin pensar y 1 de v11. Gana 028, 041, 073. Mediana por petición: 209 s contra 149 s; las de varios pasos
llegan a 16 minutos. Con 12 peticiones la diferencia puede ser casualidad.
