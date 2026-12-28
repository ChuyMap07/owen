# Mejorar las 15 visitas del modelo de oro: qué se midió

28 de diciembre de 2026. Todo es en las 131 cartas 1:50 000 del SGM que ya se habían usado; 115 tienen tres o más celdas de roca con oro. **La muestra
reservada no se abrió**: Chuy pidió evaluar antes otras variables. Por eso no hay todavía una mejora demostrada en cartas nuevas.

## Resultado

| 115 cartas, 48 distritos, 1,322 sistemas con oro | Azar | Pesos publicados, sin «fracturas» (control) | Candidato | 2.83.1 tal cual, con «fracturas» |
|---|---|---|---|---|
| Sistemas alcanzados con 5 visitas | 19 | 62 | 72 | 87 |
| con 10 visitas | 36 | 90 | 115 | 125 |
| **con 15 visitas** | **52** | **121** | **149** | **155** |
| 15 visitas, por carta | 0.45 | 1.05 | 1.30 | 1.35 |
| Captura al 5 % de la roca: media por carta / total agrupado | | 21.9 / 19.2 % | 24.1 / 21.4 % | 26.7 / 24.4 % |
| al 10 % | | 34.1 / 31.0 % | 36.1 / 33.3 % | 39.6 / 37.2 % |
| **al 20 %** | 20 % | **50.8 / 48.9 %** | 53.7 / 52.5 % | 56.5 / 54.8 % |
| Cartas que no pasan del azar en el 20 % | | 13 | 14 | 10 |
| Cupos vacíos de 1,725 | | 27 | 69 | 27 |

El control y el candidato se ajustaron con parte de estas cartas, así que esta tabla los favorece. Calificando el candidato sólo en distritos que
no vio: 121 sistemas el control y 143 el candidato, **+0.191 por carta, intervalo del 95 % de −0.024 a +0.420; gana 38, pierde 31**.
Incluye el cero: **no concluyente**. Se conserva el control. La última columna no es una meta: sus «fracturas» señalan minas ya conocidas.

## Lo que se corrigió, y es firme

1. **Las «fracturas» eran parte de la respuesta.** Owen llama así al rumbo que el SGM dibuja encima de la veta de una mina conocida: 15.1 % de las
   cortas pasa a menos de 60 m de un símbolo con oro, contra 0.4 % si los símbolos se corren 1.5 km; en las fallas normales es 2.8 contra 1.2 %.
   La herramienta ya no las cuenta.
2. **Los sitios se medían en su letrero**, a unos 544 m de la mina. Antes se reconocía el símbolo de 1,086 de 2,326 rótulos con oro; ahora, de 1,989
   (el reconocedor es del hilo «Revisar sitios con oro no detectados»).
3. **El entrenamiento y QGIS no calculaban lo mismo**: cambiaba hasta 1.6 % del mejor quinto por la malla y los bordes. Ahora usan el mismo código
   (`core/gold_raster.py`) y en 15 cartas no hay una sola celda distinta. Un mapa sin contraste da un aviso en vez de zonas; los empates en el corte
   se reparten en proporción.

Los dos primeros errores también inflaban o deformaban el 45 % histórico. Con el código de entonces se reproduce exacto: 45 % por carta (42 %
agrupado, 549 de 1,297), AUC 0.704, 9 cartas sin superar el azar. En las 56 cartas nuevas de entonces era 56.0 % por carta y 52.1 % agrupado (372 de
714) para la base, y 56.9 % y 52.5 % (375) con geoquímica y puntas. Con las dos correcciones y los mismos pesos, las cartas que no enseñaron nada al
modelo dan **53.3 % por carta y 50.1 % agrupado, y fallan 8 de 59**. Ésa es la cifra que ahora dicen la herramienta y el manual.

## Cartas y etiquetas

- Todas las cartas del estudio se habían leído con una sola versión del lector; no hubo mezcla. Regeneradas con la 2.83.1: 120 idénticas, 11
  obsoletas por datum (unos 200 m) y una sin versión anterior. Detalle en `manifiesto_desarrollo.csv`. Falta la edición impresa de cada carta: el
  PDF no la trae en una forma que se pueda leer, y se anota su fecha de creación.
- G14-C67: el lector del 14 de diciembre daba 26 líneas de falla y el actual da 63. Cambia 33.4 % del mejor quinto y 10 de 15 puntos quedan a más de 1
  km, igual que en la prueba local. Encimadas en el PDF, las líneas nuevas sí están impresas en la carta. No es el datum. Mapa:
  `G14-C67_dos_lectores.png`.
- De 3,426 sitios minerales, 2,326 traen «Au» escrito y 1,100 son de otras sustancias. De los de oro, 12 caen fuera de la hoja, 111 sobre relleno, 59
  en la orilla de la roca y 2 comparten celda. Quedan 2,142 útiles, en 1,367 sistemas.
- No se pudo comparar con las coordenadas de los informes del SGM: www.sgm.gob.mx no está permitido en la red de esta sesión.

## Las ideas, una por una (contra el control, 15 visitas)

| Idea | Diferencia por carta | Intervalo del 95 % |
|---|---|---|
| A. Ajustar otra vez las tres medidas con datos corregidos | +0.012 | −0.074 a +0.099 |
| B. Un peso por sistema y sin expandir el sitio | +0.020 | −0.079 a +0.126 |
| B. Promediar en 500 m en vez de 900 | +0.099 | −0.032 a +0.223 |
| C. Distancia al borde del intrusivo | +0.107 | −0.048 a +0.241 |
| C. Borde y falla juntos | +0.049 | −0.114 a +0.206 |
| D. Sólo cambiar cómo se eligen los puntos (700 m) | +0.017 | −0.172 a +0.191 |
| Candidato: 500 m, tipo de roca y selección nueva | +0.191 | −0.024 a +0.420 |

Todo en las mismas 115 cartas. A, B y C son la media de tres semillas; D y el candidato, la semilla 0. **Ninguna es concluyente.** El candidato es la
mejor de unas 20 combinaciones, así que en cartas nuevas se espera menos. Antes de ubicar bien los sitios, D parecía ganar +0.221 y el candidato
+0.496: buena parte venía de cubrir el error del letrero, no de encontrar más minas.

## Dónde falla

- **Tajos** (superficie excavada real, 16 filas de carta y mina): en el 20 % mejor queda 36 % de cada tajo con el control y 41 % con el candidato. Con
  una visita a 500 m o menos: 1 y 4 de 16. En La Herradura, Los Filos, Ocampo, Palmarejo, Peñasquito, San Francisco, Soledad-Dipolos y El Sauzal,
  el control deja todo el tajo fuera del 20 %. Falta Dolores: sus cartas no están vectorizadas.
- 37 % de la superficie de las cartas queda sin evaluar, por relleno, agua o falta de datos.
- Donde el SGM dibujó más detalle hay más minas conocidas. Entre rocas con la misma cantidad de líneas el AUC baja de 0.721 a 0.662 [0.638,
  0.692]: algo distingue, pero parte del acierto es el detalle.
- 16 cartas de desarrollo tienen menos de tres sitios: en 2 no hay una sola propuesta y en 1 no hay contraste. No se interpretan como falta de oro.

## Qué sigue sin demostrarse

- Que el candidato mejore en distritos nuevos. Las reglas de la prueba están en `PLAN.md`; se leyeron 239 de 267 cartas reservadas (28 las rechaza el
  lector por su cuadrícula) y no se calculó ningún puntaje, punto ni captura con ellas. No hay otra muestra: conviene una sola comparación final.
- Que un puntaje alto signifique oro. Mide parecido con sitios conocidos; no es probabilidad de oro ni de éxito de perforación.
- El funcionamiento en QGIS 4 de Windows. Aquí se probó en QGIS 3.44 de Linux.

`por_carta_desarrollo.csv` trae los números de cada carta. Las semillas y los comandos están en `README.md`.
