# Trece variables nuevas para el mapa de oro: ninguna pasó

`PLAN.md` se guardó antes de medir. No se abrió ninguna carta reservada. Tablas: `resultado.csv` (por modo y variable) y `cuatro_minas.csv`.

| | Greenfield (sin alteración) | Brownfield (con alteración) |
|---|---|---|
| Punto de partida, 20 % mejor | 520 de 975 (53.3 %) | 665 de 975 (68.2 %) |
| La mejor de las 13 | 528, ruptura de pendiente (+0.8 puntos) | 675, quiebres de falla (+1.0) |
| Las 13 juntas | 518 | 673 |
| Oro contra otras minas (0.5 = no distingue) | 0.558 | 0.610 |
| 15 visitas a 500 m | 60 sistemas de 607 | 93 |
| 15 visitas a 1 km | 64, +0.06 por carta [−0.08, 0.20] | 115, +0.34 por carta [0.20, 0.51] |

La regla pedía +3 puntos. Al azar, 15 visitas alcanzan 24 o 25 sistemas.

Comprobaciones posteriores (`comprobar.py`, no deciden): ajustando con las 85 cartas en vez de 22 tampoco pasa ninguna (lo mejor, las 13 juntas:
529 → 544 y 664 → 684). Rugosidad y ruptura de pendiente solas sí tienen señal (AUC 0.60) pero repiten lo que ya dicen intrusivos, contactos y fallas.
Ninguna variable sola separa el oro de otras minas al corregir por el número de pruebas. El relieve y las cartas casan: corrimiento mediano de 0 m entre 68
cartas; en 21 el método no da una respuesta clara o queda lejos.

Repetir: `calcular.py`, `medir.py`, `comprobar.py` (instrucciones al inicio de cada uno). Python con GDAL, numpy, scipy, scikit-learn y pyproj.
`descargas/` baja el relieve y Landsat (Python con rasterio); necesita `base.py` de prospeccion/yacimientos/guiones guardado como `lbase.py`.
