# Variables nuevas para el mapa de oro: plan fijado antes de medir

Escrito el 28 de diciembre de 2026, antes de calcular ningún resultado con estas variables. No se abre ninguna de las 297 cartas reservadas.

## Punto de partida (reproducido)

64 cartas a más de 60 km de las 22 de ajuste, 975 celdas con sitio Au puesto en el símbolo de su mina, sin líneas «fractura»:
pesos publicados 507 (52.0 %); las tres medidas reajustadas en las 22 cartas 520 (53.3 %); más alteración 665 (68.2 %).
La comparación es siempre contra las tres medidas reajustadas (**greenfield**) y contra las tres más alteración (**brownfield**), porque lo nuevo
también se ajusta en esas 22 cartas.

## Las 13 variables

Malla de 100 m. Todas se promedian en 300 m. «En su roca» = lugar que ocupa el valor entre las celdas de la misma clase de roca de la misma carta (0 a 1).

| # | Variable | Definición |
|---|---|---|
| 1 | halo de intrusivos | cuatro bandas de distancia: 0-0.5, 0.5-1, 1-3 y 3-5 km (entran juntas) |
| 2 | quiebres de falla | exp(-d/500 m) a cambios de rumbo de 15° a 60°, medidos con cuerdas de 500 m a cada lado, en una misma falla |
| 3 | cruces de falla | exp(-d/500 m) a cruces de dos fallas con más de 25° |
| 4 | junto al relleno | exp(-d/500 m) al relleno |
| 5-7 | posición topográfica | altura menos la media en un radio de 300 m, 1.5 km y 3 km, en su roca |
| 8-9 | rugosidad | desviación estándar de la altura sin su tendencia, radio de 300 m y 1.5 km, en su roca |
| 10 | curvatura | laplaciano del relieve suavizado a 90 m, con signo (convexo = alto), en su roca |
| 11 | ruptura de pendiente | mayor cambio de pendiente en 300 m, en su roca |
| 12 | óxidos en suelo desnudo | Landsat 5 de 1985-1995, banda 3/1, sólo donde NDVI < 0.30, en su roca; lo cubierto vale 0.5 |
| 13 | arcillas en suelo desnudo | igual, banda 5/7 |

Relieve: el que es anterior a los tajos (elevation-tiles-prod, 30 m). Las cartas con el datum mal leído se corrigen con el manifiesto del hilo
«Estimar oro» antes de tomar valores del relieve y del satélite.

## Regla

Una sola vez: ajuste en las 22 cartas (regresión logística, C = 0.02, semilla 0), medida en las 64. Una variable **pasa** en un modo si:

1. suma 3 puntos o más de sitios en el 20 % mejor (30 celdas o más de 975);
2. su AUC por carta mejora con p < 0.05 (Wilcoxon pareado de dos colas) corregido por Holm entre las 13;
3. la separación entre oro y otras minas no baja más de 0.01.

Después se prueba una sola combinación por modo: todas las que pasen. Si ninguna pasa, se informa la de las 13 juntas como descripción.

## Qué más se informa (no decide)

- **Oro contra otras minas**: AUC, dentro de cada carta, del puntaje en símbolos con oro contra símbolos de mina sin oro.
- **15 visitas**: sistemas alcanzados por carta con la selección actual, a 500 m y a 1 km entre puntos. Sistema y radios como en `../PLAN.md`.
- **4 minas** (Ocampo, Los Filos, Palmarejo, San Francisco): están en las 22 de ajuste; se califican sin cartas a menos de 60 km. Son diagnóstico.
- **Tapados**: sitios sobre relleno, que el mapa no califica, contados aparte.

Las 64 cartas ya sirvieron para otras ideas: lo que pase es candidato y falta confirmarlo en la muestra reservada.
