# Plan fijado antes de abrir la tercera muestra

Escrito el 28 de diciembre de 2026, después del desarrollo en las dos series ya usadas (115 cartas, 48 distritos). **Tercera versión.** La primera
(commit 56b8735) comparaba sólo la selección de puntos; la segunda (4260e25), el mapa y la selección, con los sitios mal ubicados. Antes de calcular un solo puntaje, mapa o punto en las cartas nuevas aparecieron dos errores y se
corrigió el plan; de esas cartas sólo se conoce cuántos rótulos «Au» trae cada PDF.

## Primer error: las «fracturas» eran parte de la respuesta

Owen llama «fractura» a todo trazo recto y corto sin símbolo. Muchos son el rumbo que el SGM dibuja encima de la veta de una mina ya conocida: de las
de 480 a 540 m, 38 % está a menos de 100 m de un símbolo de mina con oro; de las fallas normales, inversas y laterales, entre 1 y 3 %. La medida de
fallas las contaba. Con los símbolos bien ubicados se ve más claro: 13.6 % de las «fracturas» de menos de 900 m pasa a menos de 60 m
de un símbolo con oro y sólo 0.6 % si los símbolos se corren 1.5 km. Sin ellas, los pesos publicados bajan de 166 a 129 sistemas con 15 visitas.
Desde aquí ninguna línea «fractura» cuenta como falla (`gold_sites.is_fault`), ni en el control ni en el candidato.

## Segundo error: los sitios estaban en su letrero

El reconocedor de símbolos sólo encontraba la mina de 47 % de los rótulos con oro; el resto se medía en el letrero, a unos 550 m, y se le daba un
radio mayor. El hilo «Revisar sitios con oro no detectados» hizo uno mejor: ahora se ubica 86 % (`sitios.py`; 24 recortes al azar revisados a ojo).
Con eso la ventaja del candidato en desarrollo baja de +0.496 a +0.191 por carta: buena parte venía de cubrir ese error, no de encontrar más minas.
La forma del candidato no cambia; sólo se ajustaron otra vez sus pesos con las posiciones corregidas.

## Qué se compara

- **Control**: los tres pesos publicados en la 2.83.1, sin contar «fracturas», y su selección de puntos (`prospecting.choose`).
- **Candidato**: dos cambios juntos, que también se miden por separado.
  - Mapa (`candidato.json`, ajustado con las 115 cartas y congelado): las mismas tres medidas promediadas en 500 m en vez de 900, más qué parte del
    terreno es intrusivo, andesita, riolita, basalto, roca sedimentaria o metamórfica.
  - Selección (`gold_sites.visits`): en las zonas admisibles del mapa, cada punto es el que más terreno alto añade a 700 m a la redonda, sin contar
    el que ya cubren los elegidos; 15 cupos y 500 m o más entre puntos. No usa ningún sitio de oro.

En desarrollo (115 cartas, distritos no vistos): control 121 sistemas; sólo selección 123; sólo mapa 130; los dos 143, +0.191 por carta
[−0.024, 0.420]. No es concluyente ahí y además es la mejor de unas 20 combinaciones, así que en cartas nuevas se espera menos.

## Muestra

- Cartas geológico-mineras 1:50 000 del SGM con PDF en línea, a 20 km o más, de borde a borde, de TODA carta usada antes en este estudio (131).
- 25 venían de un sorteo con semilla 20261228 y nunca se abrieron; las demás son todas las del índice que cumplen la distancia y traen 3 o más
  rótulos «Au» (orden con semilla 20261229). En total 267 PDF. Es toda la muestra disponible: no habrá una cuarta.
- Entran todas las que tengan 3 o más celdas de roca evaluable con sitio Au. No se descarta ninguna por su resultado. Las que el lector no pueda leer
  se informan con su causa.
- Se leen con el lector de la 2.83.1, huella 39945e303f11. Al escribir esto, 16 de ellas no se pudieron leer: el lector rechazó su cuadrícula.
- Aparte, 30 cartas sin rótulos Au (semilla 20261230): sólo cobertura y abstenciones.

## Medida principal

Sistemas auríferos distintos alcanzados por las primeras 15 propuestas de cada carta, media de la diferencia emparejada (candidato menos control).

- Sitio: rótulo con «Au» escrito entre sus sustancias. Posición: el símbolo de mina que le toca (por su línea guía o a 560 m o menos del letrero) o, si no se reconoce, el rótulo.
- Radio de cotejo: 500 m desde el símbolo y 750 m desde un rótulo sin símbolo. El rótulo queda a 547 m de su símbolo (mediana de 1,690 en 115 cartas).
- Sistema: sitios a 1 km o menos, o a 3 km o menos con el mismo nombre sin su número. Un punto cuenta para un solo sistema y cada sistema, una vez.
- Cupos vacíos cuentan como puntos que no alcanzan nada.

## Decisión

- Intervalo del 95 % remuestreando distritos (cartas a menos de 20 km entre bordes), 5,000 repeticiones, semilla 20261228.
- Mejora mínima útil: +0.15 sistemas por carta (el control alcanza 1.07 en desarrollo).
- Se propone el candidato completo si la diferencia principal es +0.15 o más, su límite inferior es mayor que 0 y, además, supera a «sólo selección»
  con límite inferior mayor que 0. Si gana al control pero no a «sólo selección», y «sólo selección» cumple la misma regla contra el control, se
  propone únicamente el cambio de selección, que es más sencillo. En otro caso es **inconcluso** y se conserva el control.
- Una sola corrida. Lo demás es descriptivo: 5 y 10 puntos, radios de 300 y 1,000 m, sólo símbolos, captura al 5, 10 y 20 %, azar y la 2.83.1 tal
  cual, con «fracturas».

## Pausa (28 de diciembre de 2026, 03:22 UTC)

Chuy pidió evaluar otras variables antes de usar esta muestra. Se habían leído 239 de las 267 cartas (28 las rechaza el lector por su cuadrícula) y 19
de las 30 sin rótulos Au. Sólo se vio cuántas unidades, líneas, rótulos y símbolos trae cada una: ningún puntaje, mapa, punto ni captura. La prueba
queda pendiente; si se agrega otro candidato, debe quedar escrito aquí antes de abrirla.

## Plan común de la corrida única (28 de diciembre de 2026, antes de abrir)

Chuy autorizó abrir la muestra una sola vez, con alteración y visitas a 1 km (03:48 UTC). La corre este hilo. Esto manda sobre lo de arriba donde
difieran.

- **Código congelado**: commit `5c1af444bb8bf30f73937e4b133795a77c409f56` (rama `claude/project-thread-vik31r`), que contiene `final.py`, `visitas.py` y
  `candidato.json` de aquí sin cambios, y `PLAN_ALTERACION.md`, con la receta de alteración.
- **Cartas**: las 239 que se pudieron leer de 267; cuentan las que tengan 3 celdas o más con sitio Au. Aparte, 20 de 30 sin rótulos Au.
- **Cuatro comparaciones** contra el control (pesos publicados sin «fracturas», puntos a 500 m), en sistemas alcanzados con 15 visitas: candidato,
  control a 1 km, control con alteración, y alteración a 1 km. Cada una se confirma sólo si gana 0.15 o más por carta, su intervalo del 95 % por
  distritos queda arriba de cero y p < 0.05 con Holm entre las cuatro.
- El candidato, para proponerse completo, debe además superar a «sólo selección», como ya decía este plan. «Sólo selección» y «sólo mapa» quedan como
  descripción y ya no pueden proponerse por su cuenta, porque no entran en la corrección de Holm.
- **Segunda pregunta**, aparte: captura al 20 % con alteración, +5 puntos o más.
- Greenfield (control, 1 km y candidato) y brownfield (con alteración) se informan por separado. Con alteración se mide reencontrar sistemas
  conocidos: el SGM pudo dibujar la zona porque ya conocía la mina.
- **Agregado descriptivo, antes de abrir** (sugerencia del hilo «Reunir datos nuevos para oro»): con los mapas ya congelados se podrá ver después si
  califican distinto los lugares ricos (1 g/t o más) y los pobres (todas sus muestras bajo 0.1 g/t) según los ensayes de los informes. No entra en
  ninguna regla de decisión y no cambia ningún mapa.
