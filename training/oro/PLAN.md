# Plan fijado antes de abrir la tercera muestra

Escrito el 28 de diciembre de 2026, después del desarrollo en las dos series ya usadas (113 cartas, 47 distritos) y antes de calcular un solo
puntaje, mapa o punto en las cartas de la tercera muestra. De ellas sólo se sabía cuántos rótulos «Au» trae cada PDF.

## Qué se compara

- **Control**: el mapa de la 2.83.1 con sus tres pesos publicados y su selección de puntos (`prospecting.choose`: por turnos entre zonas, lo de más
  puntaje, a 500 m o más).
- **Candidato, uno solo**: el mismo mapa, los mismos pesos y las mismas zonas admisibles; cambia la selección (`gold_sites.visits`). Cada punto es
  el que más terreno alto añade a 700 m a la redonda, sin contar el que ya cubren los puntos elegidos; todo el terreno alto vale igual; 15 cupos y
  500 m o más entre puntos. No usa ningún sitio de oro.

Los 700 m salieron del desarrollo, de ocho variantes (500, 700, 1000 y 1500 m, con y sin ponderar por puntaje): 188 sistemas contra 166 del
control, +0.195 por carta, intervalo [-0.041, 0.445]. Es la mejor de ocho, así que se espera menos en la muestra nueva. Los cambios de mapa (ideas
A, B y C) no mejoraron en el desarrollo y no pasan a esta prueba.

## Muestra

- Cartas geológico-mineras 1:50 000 del SGM con PDF en línea, a 20 km o más, de borde a borde, de TODA carta usada antes en este estudio (131).
- Orden al azar con semilla 20261229 (`r/baja3.py`); 25 más venían de un sorteo anterior con semilla 20261228 y nunca se habían abierto.
- Entran todas las que tengan 3 o más celdas de roca evaluable con sitio Au, la misma regla del desarrollo. No se descarta ninguna por su resultado.
- Se leen con el lector de la 2.83.1, huella 39945e303f11.
- Aparte, 30 cartas sin rótulos Au (semilla 20261230): sólo cobertura y abstenciones.

## Medida principal

Sistemas auríferos distintos alcanzados por las primeras 15 propuestas de cada carta, media de la diferencia emparejada (candidato menos control).

- Sitio: rótulo con «Au» escrito entre sus sustancias. Posición: el símbolo de mina que le toca (a 700 m o menos) o, si no se reconoce, el rótulo.
- Radio de cotejo: 500 m desde el símbolo y 750 m desde un rótulo sin símbolo. El rótulo queda a 517 m de su símbolo (mediana de 1,086): √(500² + 540²).
- Sistema: sitios a 1 km o menos, o a 3 km o menos con el mismo nombre sin su número. Un punto cuenta para un solo sistema y cada sistema, una vez.
- Cupos vacíos cuentan como puntos que no alcanzan nada.

## Decisión

- Intervalo del 95 % remuestreando distritos (cartas a menos de 20 km entre bordes), 5,000 repeticiones, semilla 20261228.
- Mejora mínima útil: +0.15 sistemas por carta, cerca del 10 % de lo que alcanza el control (1.47).
- Se propone el cambio sólo si la media es +0.15 o más Y el límite inferior es mayor que 0. Si no, es **inconcluso** y se conserva el control.
- Una sola corrida. Lo demás es descriptivo: 5 y 10 puntos, radios de 300 y 1,000 m, sólo símbolos, captura al 5, 10 y 20 %, azar.
