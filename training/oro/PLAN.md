# Plan fijado antes de abrir la tercera muestra

Escrito el 28 de diciembre de 2026, después del desarrollo en las dos series ya usadas (113 cartas, 47 distritos). **Segunda versión.** La primera
(commit 56b8735) comparaba sólo la selección de puntos. Antes de calcular un solo puntaje, mapa o punto en las cartas nuevas apareció un error y se
corrigió el plan; de esas cartas sólo se conocía, y se conoce, cuántos rótulos «Au» trae cada PDF.

## El error: las «fracturas» eran parte de la respuesta

Owen llama «fractura» a todo trazo recto y corto sin símbolo. Muchos son el rumbo que el SGM dibuja encima de la veta de una mina ya conocida: de las
de 480 a 540 m, 38 % está a menos de 100 m de un símbolo de mina con oro; de las fallas normales, inversas y laterales, entre 1 y 3 %. La medida de
fallas las contaba. Sin ellas, en desarrollo, los pesos publicados bajan de AUC 0.743 a 0.710 y de 166 a 129 sistemas con 15 visitas (azar: 71).
Desde aquí ninguna línea «fractura» cuenta como falla (`gold_sites.is_fault`), ni en el control ni en el candidato.

## Qué se compara

- **Control**: los tres pesos publicados en la 2.83.1, sin contar «fracturas», y su selección de puntos (`prospecting.choose`).
- **Candidato**: dos cambios juntos, que también se miden por separado.
  - Mapa (`candidato.json`, ajustado con las 113 cartas y congelado): las mismas tres medidas promediadas en 500 m en vez de 900, más qué parte del
    terreno es intrusivo, andesita, riolita, basalto, roca sedimentaria o metamórfica.
  - Selección (`gold_sites.visits`): en las zonas admisibles del mapa, cada punto es el que más terreno alto añade a 700 m a la redonda, sin contar
    el que ya cubren los elegidos; 15 cupos y 500 m o más entre puntos. No usa ningún sitio de oro.

En desarrollo, calificando siempre en distritos no vistos: control 129 sistemas; sólo selección 154; sólo mapa 143; los dos 185, +0.496 por carta
[0.215, 0.786]. Es la mejor de unas 15 combinaciones, así que en cartas nuevas se espera menos.

## Muestra

- Cartas geológico-mineras 1:50 000 del SGM con PDF en línea, a 20 km o más, de borde a borde, de TODA carta usada antes en este estudio (131).
- 25 venían de un sorteo con semilla 20261228 y nunca se abrieron; las demás son todas las del índice que cumplen la distancia y traen 3 o más
  rótulos «Au» (orden con semilla 20261229). En total 267 PDF. Es toda la muestra disponible: no habrá una cuarta.
- Entran todas las que tengan 3 o más celdas de roca evaluable con sitio Au. No se descarta ninguna por su resultado. Las que el lector no pueda leer
  se informan con su causa.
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
- Mejora mínima útil: +0.15 sistemas por carta (el control alcanza 1.14 en desarrollo).
- Se propone el candidato completo si la diferencia principal es +0.15 o más, su límite inferior es mayor que 0 y, además, supera a «sólo selección»
  con límite inferior mayor que 0. Si gana al control pero no a «sólo selección», y «sólo selección» cumple la misma regla contra el control, se
  propone únicamente el cambio de selección, que es más sencillo. En otro caso es **inconcluso** y se conserva el control.
- Una sola corrida. Lo demás es descriptivo: 5 y 10 puntos, radios de 300 y 1,000 m, sólo símbolos, captura al 5, 10 y 20 %, azar y la 2.83.1 tal
  cual, con «fracturas».
