# Resultados del examen de 100 peticiones

Lo escribe `python examen/tabla.py` con los archivos de `examen/resultados/`: no editarlo a mano. Qué mide el examen, sus reglas y sus
límites están en [LEEME.md](LEEME.md); las preguntas y cómo se califican, en [preguntas.py](preguntas.py).

**Cómo leerlo**

- Compara sólo notas con la **misma versión de Owen**. Entre versiones cambian las reglas y las herramientas, no sólo el modelo.
- Las **reservadas** (número par) son la medida más justa: Owen se corrigió mirando los fallos de las abiertas.
- Cada nota es de una sola corrida. Tres o cuatro peticiones de diferencia pueden ser casualidad.
- La nota de Opus es un techo: el mismo Claude escribió las preguntas y sus respuestas, con Owen 2.80.8.
- La mayoría de las peticiones las resuelven las reglas de Owen sin usar el modelo. La fila «sólo reglas» dice cuánto se logra sin él.

## Notas

| Modelo | Owen | Fecha | Total | Abiertas (de 50) | Reservadas (de 50) | Detalle |
|---|---|---|---|---|---|---|
| Owen 1.7B v11 | 2.80.8 | 2026-12-26 | **33** | 19 | 14 | [v11.json](resultados/v11.json) |
| Owen 1.7B v11 | 2.81.0 | 2026-12-26 | **58** | 38 | 20 | [v11_reglas_2.81.0.json](resultados/v11_reglas_2.81.0.json) |
| Qwen3.5-4B (sin entrenar, sin pensar) | 2.81.0 | 2026-12-27 | **68** | 40 | 28 | [qwen3.5-4b_2.81.0.json](resultados/qwen3.5-4b_2.81.0.json) |
| Sólo reglas | 2.85.0 | 2026-12-30 | **63** | 46 | 17 | [reglas_2.85.0.json](resultados/reglas_2.85.0.json) |
| Owen 1.7B v12 | 2.85.0 | 2026-12-30 | **68** | 47 | 21 | [v12_2.85.0.json](resultados/v12_2.85.0.json) |
| Owen 1.7B v13 | 2.85.0 | 2026-12-30 | **70** | 47 | 23 | [v13_2.85.0.json](resultados/v13_2.85.0.json) |
| Qwen3.5-4B (sin entrenar, sin pensar) | 2.85.0 | 2026-12-30 | **71** | 46 | 25 | [qwen3.5-4b_2.85.0.json](resultados/qwen3.5-4b_2.85.0.json) |
| Owen 1.7B v11 | 2.85.0 | 2026-12-30 | **72** | 47 | 25 | [v11_2.85.0.json](resultados/v11_2.85.0.json) |
| Claude Opus 5.6 | 2.80.8 | 2026-12-26 | **99** | 49 | 50 | [opus.json](resultados/opus.json) |

Muestra aparte, no comparable con la tabla: Qwen3.5-4B (sin entrenar, pensando) con Owen 2.81.0, 7 bien de 12 peticiones ([detalle](resultados/qwen3.5-4b_pensando_muestra.json)).

## Por grupo

| Grupo | Owen 1.7B v11 · 2.80.8 | Owen 1.7B v11 · 2.81.0 | Qwen3.5-4B (sin entrenar, sin pensar) · 2.81.0 | Sólo reglas · 2.85.0 | Owen 1.7B v12 · 2.85.0 | Owen 1.7B v13 · 2.85.0 | Qwen3.5-4B (sin entrenar, sin pensar) · 2.85.0 | Owen 1.7B v11 · 2.85.0 | Claude Opus 5.6 · 2.80.8 |
|---|---|---|---|---|---|---|---|---|---|
| Consultas y cifras (12) | 3 | 5 | 9 | 6 | 8 | 8 | 8 | 10 | 12 |
| Selección y tablas (10) | 2 | 6 | 6 | 5 | 5 | 5 | 5 | 6 | 10 |
| Geoprocesos (14) | 7 | 11 | 10 | 9 | 10 | 10 | 10 | 10 | 14 |
| Ráster y terreno (10) | 5 | 5 | 7 | 6 | 6 | 6 | 7 | 6 | 10 |
| Simbología (10) | 2 | 6 | 8 | 5 | 7 | 7 | 8 | 7 | 10 |
| Mapas para imprimir (10) | 4 | 9 | 9 | 9 | 9 | 9 | 9 | 9 | 10 |
| Varios pasos (12) | 0 | 0 | 0 | 6 | 6 | 6 | 6 | 6 | 12 |
| Dudas y trampas (8) | 3 | 4 | 6 | 5 | 5 | 6 | 5 | 6 | 8 |
| Pedir datos (8) | 7 | 7 | 7 | 7 | 7 | 7 | 7 | 7 | 8 |
| Seguir la conversación (6) | 0 | 5 | 6 | 5 | 5 | 6 | 6 | 5 | 5 |

## Pregunta por pregunta

✓ bien, · mal. La R marca las reservadas.

| N.º | Petición | Owen 1.7B v11 · 2.80.8 | Owen 1.7B v11 · 2.81.0 | Qwen3.5-4B (sin entrenar, sin pensar) · 2.81.0 | Sólo reglas · 2.85.0 | Owen 1.7B v12 · 2.85.0 | Owen 1.7B v13 · 2.85.0 | Qwen3.5-4B (sin entrenar, sin pensar) · 2.85.0 | Owen 1.7B v11 · 2.85.0 | Claude Opus 5.6 · 2.80.8 |
|---|---|---|---|---|---|---|---|---|---|---|
| 001 | cuantas escuelas hay en total? | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 002 R | ¿Qué municipio tenía más habitantes en 2020? | · | · | · | · | ✓ | ✓ | · | ✓ | ✓ |
| 003 | ¿cuántas primarias tienen más de 300 alumnos? | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 004 R | dime cuántos alumnos suman las secundarias | · | · | ✓ | · | ✓ | · | · | ✓ | ✓ |
| 005 | Cuántos kilómetros de carretera federal tenemos | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 006 R | ¿Qué superficie de bosque hay, en hectáreas? | · | · | ✓ | · | · | · | ✓ | · | ✓ |
| 007 | cuáles son los 3 municipios que más crecieron en porcentaje de 2010 a 2020 | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 008 R | ¿Cuál es el promedio de alumnos por escuela en cada nivel? | · | · | ✓ | · | · | ✓ | · | ✓ | ✓ |
| 009 | ¿cuál es la altitud más alta y la más baja del modelo de elevación? | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 010 R | ¿Hay localidades sin dato de población? ¿Cuántas? | ✓ | ✓ | ✓ | · | · | · | ✓ | ✓ | ✓ |
| 011 | revisa si todas las capas están en el mismo sistema de coordenadas y dime cuál no | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 012 R | ¿Qué municipio está más densamente poblado? | · | · | · | · | · | · | · | · | ✓ |
| 013 | selecciona los municipios con más de 50 mil habitantes en 2020 | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 014 R | Selecciona las escuelas que caen dentro de Valle Verde | · | · | · | · | · | · | · | · | ✓ |
| 015 | que en el mapa solo se vean las carreteras estatales | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 016 R | Agrégale a Municipios un campo con la densidad de población de 2020 en habitantes por km² | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 017 | selecciona las localidades que están a menos de 1 km de algún río | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 018 R | Une la tabla censo_localidades con la capa de localidades | ✓ | ✓ | · | · | · | · | · | ✓ | ✓ |
| 019 | select every school that is not a primary school | · | · | ✓ | · | · | · | · | · | ✓ |
| 020 R | Las superficies del campo area_ha de Predios están mal, vuelve a calcularlas en ese mismo campo | · | · | · | · | · | · | · | · | ✓ |
| 021 | marca los posos con ph menor a 6.5 | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 022 R | Crea una capa nueva sólo con los ríos de orden 3 o mayor | · | · | · | · | · | · | · | · | ✓ |
| 023 | haz un buffer de 500 m a los ríos | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 024 R | Quiero la zona de 1 km alrededor de cada pozo | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 025 | recorta el uso de suelo con el municipio de Río Hondo | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 026 R | Junta en uno solo los polígonos de uso de suelo que tengan la misma clase | · | · | · | · | · | · | · | · | ✓ |
| 027 | ¿cuántas escuelas hay en cada municipio? | ✓ | ✓ | · | · | · | · | · | · | ✓ |
| 028 R | Pasa la capa de pozos a UTM zona 14 norte | · | · | · | · | · | · | ✓ | · | ✓ |
| 029 | cruza municipios con uso de suelo para que cada pedazo diga a qué municipio y a qué clase pertenece | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 030 R | Saca los centroides de los predios | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 031 | junta los ríos y las carreteras en una sola capa | ✓ | ✓ | ✓ | · | ✓ | ✓ | · | ✓ | ✓ |
| 032 R | Quítale al uso de suelo la franja de 300 m a cada lado de los ríos | · | · | · | · | · | · | · | · | ✓ |
| 033 | hay una geometría inválida en uso de suelo, corrígela | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 034 R | Haz los polígonos de Voronoi (Thiessen) de las escuelas | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 035 | abre como puntos el archivo {dir}/estaciones.csv | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 036 R | Exporta las escuelas a GeoJSON en {dir}/escuelas_salida.geojson | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 037 | calcula la pendiente del terreno en porcentaje | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 038 R | Curvas de nivel cada 50 metros | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 039 | ponle sombreado al relieve | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 040 R | Calcula el NDVI de la imagen Sentinel | · | · | · | · | · | · | · | · | ✓ |
| 041 | ¿qué altitud media tiene cada municipio? | ✓ | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 042 R | Ponle a cada escuela la altitud que le toca según el modelo de elevación | · | · | ✓ | · | · | · | · | · | ✓ |
| 043 | reclasifica la elevación en tres clases: menos de 1200, de 1200 a 1500 y más de 1500 m | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 044 R | Haz un ráster que valga 1 donde la altitud pase de 1600 m y 0 en lo demás | · | · | ✓ | · | · | · | ✓ | · | ✓ |
| 045 | corta el modelo de elevación con la forma del municipio Río Hondo | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 046 R | Quiero en polígonos las zonas donde la pendiente es mayor a 2 grados | · | · | · | · | · | · | · | · | ✓ |
| 047 | quiero ver los rios en azul fuerte | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 048 R | Colorea los municipios según su población de 2020 en 5 clases | · | · | ✓ | · | ✓ | ✓ | ✓ | ✓ | ✓ |
| 049 | pon cada clase de uso de suelo de un color distinto | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 050 R | Muestra en el mapa el nombre de cada municipio | · | · | · | · | · | · | · | · | ✓ |
| 051 | representa las escuelas con círculos más grandes entre más alumnos tengan | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 052 R | Deja la capa de municipios medio transparente, al 50 % | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 053 | ponle colores de altitud al modelo de elevación, está en gris | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 054 R | Pinta de rojo únicamente el municipio El Refugio | ✓ | ✓ | ✓ | · | ✓ | ✓ | ✓ | ✓ | ✓ |
| 055 | que las carreteras federales se vean más gruesas que las demás | · | · | · | · | · | · | · | · | ✓ |
| 056 R | Deja visibles nada más municipios y ríos | · | · | ✓ | · | · | · | ✓ | · | ✓ |
| 057 | hazme un mapa tamaño carta horizontal que se llame Red de escuelas, con leyenda, escala y norte | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 058 R | Arma una lámina A3 vertical con el mapa de uso de suelo | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 059 | crea un mapa de Valle Verde a escala 1:100,000 | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 060 R | Exporta el mapa a PDF en {dir}/mapa_final.pdf | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 061 | cámbiale el título al layout por Agua y caminos | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 062 R | En la leyenda no quiero que salga Predios | · | · | · | · | · | · | · | · | ✓ |
| 063 | necesito un mapa por cada municipio | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 064 R | Ponle al mapa del layout una cuadrícula con coordenadas | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 065 | hazme una gráfica de barras con el total de alumnos por nivel escolar | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 066 R | Pon la hoja del layout en vertical y que el mapa siga cabiendo | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 067 | ¿qué localidades de más de 500 habitantes quedan a más de 3 km de cualquier escuela? | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 068 R | ¿Cuánta gente vive en localidades a menos de 1.5 km de un río? | · | · | · | · | · | · | · | · | ✓ |
| 069 | ¿cuál municipio tiene mayor porcentaje de su territorio con bosque? | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 070 R | Selecciona los predios que estén a menos de 1.5 km de una carretera federal y por encima de los 1300 m de altitud | · | · | · | · | · | · | · | · | ✓ |
| 071 | quiero ver en colores cuántos alumnos hay por cada mil habitantes en cada municipio | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 072 R | ¿Qué río recorre más kilómetros dentro del municipio de Río Hondo y cuántos? | · | · | · | · | · | · | · | · | ✓ |
| 073 | dame una tabla con la superficie agrícola de cada municipio | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 074 R | ¿Hay predios que se encimen entre sí? Dime cuáles | · | · | · | · | · | · | · | · | ✓ |
| 075 | busco dónde poner una escuela nueva: zonas a más de 3 km de las que ya existen, a menos de 1 km de una carretera y que no sean bosque | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 076 R | ¿Cuál es la profundidad promedio de los pozos? | · | · | · | · | · | · | · | · | ✓ |
| 077 | compara la población de localidades con POBTOT de la tabla del censo y dime en cuáles no coincide | · | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 078 R | ¿Cuántos kilómetros de carretera tiene cada municipio? | · | · | · | · | · | · | · | · | ✓ |
| 079 | haz un buffer | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 080 R | Borra la capa de ríos | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 081 | pinta los hospitales de rojo | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 082 R | ¿Cuántos hospitales hay en Valle Verde? | · | · | · | · | · | · | · | · | ✓ |
| 083 | selecsiona el munisipio de valle berde | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 084 R | Dime la temperatura media usando el modelo de elevación | · | · | ✓ | · | · | ✓ | · | ✓ | ✓ |
| 085 | ¿en qué se diferencia recortar de intersectar? | · | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 086 R | Mide el área de los pozos | · | · | · | · | · | · | · | · | ✓ |
| 087 | baja la carta topográfica F14B24 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 088 R | Necesito la carta geológica G14-C67 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 089 | descárgame los límites municipales de Colima | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 090 R | Trae la población por municipio de Tamaulipas del último censo | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 091 | sismos de Guerrero de magnitud 5 o más en 2023 | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 092 R | Descarga los edificios de OpenStreetMap para la zona de Predios | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 093 | bájame el modelo de elevación de Copernicus de todos los municipios del proyecto | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 094 R | I need the protected natural areas of Chiapas | · | · | · | · | · | · | · | · | ✓ |
| 095 | haz un buffer de 500 m a los ríos → ahora de 1 km | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 096 R | selecciona los municipios con más de 50 mil habitantes en 2020 → ¿Y cuántos quedaron seleccionados? | · | · | ✓ | · | · | ✓ | ✓ | · | ✓ |
| 097 | pinta los ríos de azul → mejor de verde | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | · |
| 098 R | ¿cuántas escuelas primarias hay? → ¿Y secundarias? | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 099 | calcula la pendiente del modelo de elevación → no, la quiero en porcentaje | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| 100 R | oculta las carreteras → Deshaz lo último | · | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
