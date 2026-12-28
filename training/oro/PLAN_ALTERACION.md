# Prueba final única: alteración y separación de 1 km

Escrito el 28 de diciembre de 2026, **antes de abrir la muestra reservada**. Chuy autorizó abrirla una sola vez. La corre el hilo que guarda la
muestra, junto con el candidato de `PLAN.md`. Después de verla no se cambia ninguna receta ni regla.

## Receta
- **Control (greenfield)**: los tres pesos publicados (intrusivo, contactos, falla), sin líneas «fractura», 15 visitas a 500 m o más.
- **Alteración (brownfield)**: calificación del control + 0.744 · (exp(−distancia a la zona / 500 m) − 0.149) / 0.314, como en el PR 195.
  Zonas: `owen/core/alteration.py` del PR 195, sin cambios (blob `HEAD:owen/co`), leídas con `alteracion_leer.py`.
- **A 1 km**: la misma elección de puntos (`visitas.current`) con `GAP = 1000.0`. Si no caben 15 puntos, los cupos vacíos cuentan como fallas.
- Sitio = símbolo de la mina (`sitios.py`); si no se halló, rótulo con radio de 750 m. Mismo corrimiento del datum que las medidas.

## Qué cartas cuentan
Las mismas que en `final.py`: 1:50,000, con 3 celdas o más con sitio de oro. Cuentan **todas**, también las que no traen zonas. Si el lector de zonas
falla en una carta, cuenta como carta sin zonas y se nombra en el informe. No se quita ninguna carta por su resultado. Sólo se puede corregir el
programa si se detiene con un error, y se dice.

## Pregunta principal
Sistemas de oro alcanzados con 15 visitas por carta, contra el control a 500 m. Cuatro comparaciones: candidato (greenfield), control a 1 km
(greenfield), alteración (brownfield) y alteración a 1 km (brownfield).

Una se confirma sólo si cumple las tres: gana 0.15 sistemas o más por carta; su intervalo del 95 %, sacando distritos enteros (cartas a menos de
20 km, semilla 20261228), queda arriba de cero; y p < 0.05 con Holm entre las cuatro (signo cambiado por distrito).

## Segunda pregunta, aparte
¿El mapa con alteración junta más sitios en el 20 % mejor de cada carta? Se confirma con +5 puntos o más, intervalo arriba de cero y p < 0.05.

Lo demás es descriptivo: 1 km contra 500 m con alteración, sólo zonas de 3 km² o más, oro contra otras minas, AUC, 5 y 10 visitas.

## Cómo se debe leer
El SGM pudo dibujar la alteración porque ya conocía la mina. Un acierto con alteración es **brownfield**: reencontrar sistemas conocidos, no prueba
de que halle depósitos nuevos. Greenfield y brownfield se informan siempre por separado.

## Ensayo en 64 cartas ya usadas (no es evidencia nueva)
600 sistemas: azar 22, control 70, control a 1 km 71, alteración 91, alteración a 1 km 103. Captura al 20 %: 52.5 % → 68.5 % de los sitios.
Por carta, alteración +0.33 [0.13, 0.54] y a 1 km +0.52 [0.27, 0.79]. El lector dio las zonas ya conocidas en E14-A24 (ITRF92; 110.3 km² contra
110.1, comunes 108.9) y G13-C66 (NAD27 con desplazamiento; 57.2 contra 56.1, comunes 53.7).

## Cómo se corre
    python training/oro/alteracion_leer.py <carta.pdf> <carta.json> <zonas>/<CARTA>.json        (una por carta)
    python training/oro/final.py <medidas> <vectores> <final.csv>
    python training/oro/alteracion_final.py <medidas> <zonas> <sitios> <final.csv> <resultado.csv>
