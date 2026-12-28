# Mapa de oro «por roca y fallas»

Opción de `gold_targets` (`rocks=True`), apagada por omisión. El mapa normal y el de alteración no cambian. Chuy decide si se queda.

**De dónde sale.** Se cruzaron las minas de oro de las cartas 1:50 000 del SGM con el mapa normal y se revisó qué tenían en común las que no caen en el 20 %
mejor (1,761 minas, 221 cartas):

| | No caen | Sí caen |
|---|---|---|
| Sin intrusivo dibujado a menos de 2 km | 55 % | 24 % |
| Sin falla a menos de 1 km | 47 % | 12 % |

En roca metamórfica y en riolita caen 35 de cada 100; en intrusiva, 71. En cartas con 20 a 50 % de intrusivo caen 36. No influyen el tipo de yacimiento, los
otros metales ni los kilómetros de falla de la carta.

**Qué mide.** Las tres medidas del mapa normal más tipo y edad de la roca, clase de falla, tamaño del intrusivo y rocas de al lado: 33 en total
(`core/gold_rocks.py`). Regresión logística (C = 0.02) con 1,026 minas de 140 cartas.

**Comprobación.** Regla escrita antes de abrir las cartas: subir 3 puntos o más, con el intervalo del 95 % por distritos sin tocar el cero. 90 cartas de 20
distritos apartados al azar, a 60 km o más de las de ajuste, 526 minas:

| Minas en el 20 % mejor | Prueba única | Con el código de Owen (`resultado.csv`) |
|---|---|---|
| Mapa normal | 272 (51.7 %) | 274 (52.1 %) |
| Por roca y fallas | 298 (56.7 %) | 300 (57.0 %) |
| Mejora | +4.9 [0.8, 9.1] | +4.9 [0.9, 9.0] |

La segunda columna repite la misma prueba con la malla de `gold_raster`; no es otra confirmación.

**Lo que no está demostrado**

- Sumarlo a la alteración: 66.5 → 69.0 % [−0.3, +6.0] sobre el mapa con alteración. No pasó la regla, por eso `gold_targets` no los combina.
- Las 15 visitas por carta: no se midieron. En la prueba de `../INFORME.md`, otro ajuste por tipo de roca no mejoró las visitas por sí solo.
- Distinguir oro de otros metales: las minas sin oro subieron de 44.5 a 45.9 % (429 minas); AUC de oro contra las demás, de 0.561 a 0.586.
- Antes de la prueba única esas 90 cartas ya se habían calificado con el mapa normal, en resumen y por estado. Ya no sirven para confirmar otra receta.

**Repetirlo**

    python training/oro/roca_y_fallas/estudio.py medir minas.csv cartas medidas
    python training/oro/roca_y_fallas/estudio.py ajustar medidas

`minas.csv` y las cartas vectorizadas no están en el repositorio. `partes.csv` dice qué carta va en cada parte.
