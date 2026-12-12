# Índice de cartas topográficas 1:50,000 de INEGI en ITRF

`indice_50k_itrf_inegi.gpkg`, capa `indice_50k_itrf`, SRC EPSG:6372 (ITRF2008 / LCC). **2,312 cartas**, las que
INEGI publicó. Copia sin cambios del índice en ITRF del complemento Índices INEGI
(`indices_exactos.gpkg|layername=indice_50k_itrf`), que parte del índice de cartas impresas de INEGI
(`indi50kcw.shp`, CONABIO 1999 a partir de INEGI 1992).

## Cosas que parecen errores pero no lo son
- **52 cartas «grandes»** miden entre 1.1 y 1.4 veces una carta normal: INEGI amplió su formato para incluir un
  pedazo de territorio de la carta vecina (casi siempre en la costa o la frontera norte) en lugar de imprimir una
  carta casi vacía. Las claves teóricas de esos pedazos (p. ej. H13A11, E14C21) **no existen** como cartas de INEGI:
  esa área sale impresa en la carta ampliada (H13A21, E14C22…). No separarlas.
- **D14D87** está a 16.1° de latitud; por la regla le tocaría E14D87, pero se deja como la publica el índice de INEGI.

## Regla de las claves (coincide en 2,311 de 2,312), p. ej. `I11C69`
Banda de 4° de latitud desde el ecuador (A, B, C… → I = 32°–36°), zona de 6° de longitud (11 = 120°–114° O),
cuadrante de 2° × 3° (A noroeste, B noreste, C suroeste, D sureste), fila de 15′ desde el norte (1–8) y columna de
20′ desde el oeste (1–9). Útil para saber en qué cuadro cae un punto; para saber qué carta descargar, usar el
polígono de esta capa (que respeta las cartas ampliadas).
