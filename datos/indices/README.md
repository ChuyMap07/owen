# Índice de cartas topográficas 1:50,000 de INEGI en ITRF

`indice_50k_itrf_inegi.gpkg`, capa `indice_50k_itrf`, SRC EPSG:6372 (ITRF2008 / LCC). **2,367 cartas.**

Parte del índice en ITRF del complemento Índices INEGI (`indices_exactos.gpkg|layername=indice_50k_itrf`,
2,312 cartas, heredado de `indi50kcw.shp`, que es el índice de las cartas *impresas*). En las cartas impresas,
INEGI juntó a veces dos cuadros en una carta ampliada (p. ej. «H13A21-11 Guadalupe Victoria»), pero en sus
productos digitales (conjuntos de datos vectoriales 2020–2023 y modelos de elevación) cada cuadro tiene su clave.
Por eso (campo `CORRECCION`):

- **55 cartas nuevas** (`nueva: estaba unida a …`): cuadros que venían pegados a una carta ampliada. Cada clave
  se comprobó en el buscador de INEGI (12-dic-2026), p. ej. H13A11, E14C21, D14B14, I12C83.
- **49 cartas recortadas** a su cuadro teórico de 20′ × 15′ al separarles esos pedazos.
- **3 cartas ampliadas se dejan tal cual** (G12D26, F13C78, E14C22): las claves de sus pedazos (G12D35, F13C67,
  E14C31) no aparecen en INEGI.
- **1 clave corregida**: `D14D87` no existe; la carta es `E14D87` (San Baltazar Loxicha), a 16.1° de latitud.

No se inventó cobertura: el área total es la misma que la del índice original.

Regla de las claves (verificada en 2,311 de las 2,312 cartas originales), p. ej. `I11C69`:
banda de 4° de latitud desde el ecuador (A, B, C… → I = 32°–36°), zona de 6° de longitud (11 = 120°–114° O),
cuadrante de 2° × 3° (A noroeste, B noreste, C suroeste, D sureste), fila de 15′ desde el norte (1–8) y columna de
20′ desde el oeste (1–9).
