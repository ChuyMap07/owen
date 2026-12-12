# Índice de cartas topográficas 1:50,000 de INEGI en ITRF (corregido)

`indice_50k_itrf_corregido.gpkg`, capa `indice_50k_itrf`, SRC EPSG:6372 (ITRF2008 / LCC). 2,370 cartas.

Parte del índice en ITRF del complemento Índices INEGI (`indices_exactos.gpkg|layername=indice_50k_itrf`, 2,312
cartas, que hereda del índice original de INEGI `indi50kcw.shp`). Correcciones (campo `CORRECCION`):

- **52 cartas «grandes»** traían pegado un pedazo de la carta vecina (5–35 % de una carta, casi siempre en la costa
  o la frontera norte) con una sola clave. Se recortaron a su cuadro teórico de 20′ × 15′ (`recortada a su cuadro…`).
- **58 cartas nuevas**: cada pedazo sobrante quedó como carta propia con su clave (`nueva: estaba unida a …`).
  Sólo se separó lo que ya cubría el índice: no se inventó cobertura nueva (el área total es la misma).
- **1 clave mal escrita**: `D14D87` está a 16.1° de latitud, su clave correcta es `E14D87`.

Regla de las claves (verificada en 2,311 de las 2,312 cartas originales), p. ej. `I11C69`:
banda de 4° de latitud desde el ecuador (A, B, C… → I = 32°–36°), zona de 6° de longitud (11 = 120°–114° O),
cuadrante de 2° × 3° (A noroeste, B noreste, C suroeste, D sureste), fila de 15′ desde el norte (1–8) y columna de
20′ desde el oeste (1–9). Las celdas se calcularon en ITRF2008 geográficas (EPSG:6365).
