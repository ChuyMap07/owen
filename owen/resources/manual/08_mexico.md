---
titulo: Datos de México
icono: globe
grupo: Conseguir datos
resumen: INEGI, censo, clima, geología, minería, sismos y áreas protegidas.
herramientas: download_data, load_downloaded, show_data_index, list_downloads, data_for_area, download_inegi_charts, list_inegi_downloads, load_inegi_layers, show_inegi_index, inegi_charts_for_area, download_smn_stations, show_smn_stations, download_smn_data, smn_stations_for_area, list_smn_downloads, make_climograph, classify_climate, make_climate_maps, download_sgm_charts, show_sgm_index, sgm_charts_for_area, load_sgm_layers, mineral_targets, gold_targets, list_sgm_downloads, download_marco_geo, list_marco_downloads, download_cem, list_cem_downloads, download_census, list_census_downloads, make_population_map, download_land_use, list_land_use_downloads, landuse_change, municipal_atlas, download_mx_hazards, download_conabio, list_conabio_downloads, download_ssn_quakes, make_quake_map, quake_summary, list_ssn_downloads, prepare_offline_data
---
![La ventana Fuentes de datos](img/fuentes.png)

Hay dos caminos y dan lo mismo: el botón del **globo**, con una página por fuente, o el chat.

La primera descarga pregunta en qué carpeta guardar. Lo descargado se queda ahí y no se vuelve a bajar. Puedes ver qué tienes con `¿Qué cartas tengo descargadas?`.

## Cartas topográficas de INEGI

Escala 1:50 000: curvas de nivel, ríos, caminos, localidades y más.

1. `Muestra el índice de cartas` pone en el mapa la cuadrícula del país con la clave de cada carta. Las que ya tienes salen rellenas.
2. `Descarga la carta F14B24`
3. `Carga las curvas de nivel y los ríos de F14B24`

También: `Descarga las cartas que caen en la capa activa` y `Hazme el mapa base de la carta F14B24`.

## Estados, municipios y localidades

- `Descarga los municipios de Tamaulipas`

Es el Marco Geoestadístico de INEGI, la división que usa el censo.

## Censo de Población y Vivienda 2020

- `Población por municipio de Colima`
- `Mapa de viviendas sin agua por municipio de Jalisco`

Puede ser por municipio, localidad, AGEB o manzana. Los cuatro niveles están en **Fuentes de datos › INEGI › Censo**.

Para todo el país:

- `Mapa de población de México por estado`
- `Pirámide de población de Jalisco`
- `Mapa de hablantes de lengua indígena por municipio`

## Uso del suelo y vegetación

- `Descarga el uso del suelo de Tamaulipas`

La primera vez baja la capa nacional, de unos 600 MB. Después cada recorte tarda poco.

## Clima (SMN-CONAGUA)

- `Muestra las estaciones climatológicas de Tamaulipas`
- `Descarga la estación climatológica 28001`
- `Haz el climograma de la estación 28001`
- `Explícame el clima de la estación 28001 paso a paso`
- `Haz el mapa de climas de la capa activa`

La clasificación es la de Köppen modificada por Enriqueta García. `Haz el climograma de la estación 28001 en Excel` crea una hoja con la gráfica editable.

## Geología (SGM)

- `Muéstrame el índice de geología de México`
- `Muestra el índice de cartas geológicas 1:250 000`
- `Descarga la carta geológica G14-A61`
- `Descarga la carta de geología de México G14-C73`
- `Carga las fallas de G14-A61`
- `Carga los datos estructurales de G14-A61`

El índice de geología es el del Servicio Geológico Mexicano; el de INEGI es el topográfico. Si sale uno y querías el otro, contesta **el de geología** o **el de INEGI**.

Puedes seguir la conversación sin repetir todo. Después de abrir el índice de geología, **descarga la F14-A37** baja la carta geológica. Si ya bajaste la topográfica, basta con **la geológica**. Y **carga todo a QGIS** pone en el mapa todas las capas de lo último que descargaste.

El Servicio Geológico Mexicano publica las cartas en PDF. Owen las convierte en capas: contactos con sus unidades, fallas, fracturas y pliegues con su símbolo. Tarda unos minutos por carta.

Los pliegues salen como anticlinal o sinclinal, y aparte los **recumbentes**. Las cabalgaduras llevan los dientes del mismo lado que la carta. Si bajaste una carta con una versión anterior de Owen, descárgala otra vez para que se corrijan sus líneas.

Algunas cartas quedaban corridas unos 200 m antes de la versión 2.83.1, por ejemplo la H12-A33 y la F14-A21. Las que ya habías bajado no se mueven solas: vuelve a descargarlas.

En el panel Capas y en la leyenda sale **sólo lo que trae la carta**: si no hay cabalgaduras, no aparece su símbolo. Si editas la capa y dibujas una línea de otro tipo, su símbolo se agrega solo. Una carta que bajaste con una versión anterior se limpia al quitarla del mapa y volver a cargarla.

Una falla dibujada en guiones queda como **inferida** y se ve en guiones; una con línea continua es cierta. El campo «fuente» de cada línea dice cómo se reconoció: por su símbolo, por su rótulo o como continuación de otra. Las que dicen «revisar» conviene verlas en el PDF.

Los **datos estructurales** (rumbo y echado) salen del PDF del informe de la carta y de sus anexos. Cada punto guarda el tipo (estratificación, foliación, fractura, falla, veta o flujo), la roca, la unidad, las observaciones, la página del informe y la cita para tu bibliografía. Las fracturas salen en azul, las fallas en rojo y las vetas en morado.

Owen compara cada medición con el símbolo que dibuja la carta en ese punto. Si no dicen lo mismo, la marca con un **círculo rojo** y el campo «en_carta» guarda lo que dibuja la carta: ahí se contradicen los dos documentos del SGM, o Owen leyó mal uno de los números. Revísalo en el PDF. Algunas cartas dibujan muchas mediciones que su informe no trae; para tenerlas todas:

- `Descarga la carta geológica F14-C13 con los símbolos de la carta`

Si el informe no trae mediciones se usan los símbolos dibujados en el mapa, y el nombre de la capa lo dice.

Los informes de los años noventa suelen estar **escaneados**. Owen los lee con un lector de texto y puede tardar varios minutos; si no lo tienes, dile a Owen **Instala el lector de texto**. Un número dudoso no se usa, y los puntos leídos así lo dicen en el campo «nota». Si faltaron páginas, pide la carta otra vez y sigue con ellas. Compara siempre con el PDF original.

### Zonas de alteración de la carta

- `Carga las zonas de alteración de G14-C67`
- `Agrega las fallas y las zonas de alteración de G14-A61`

Muchas cartas geológico-mineras traen encima un **rayado negro** con rótulos como ARGI, OXID o SILI: ahí el SGM vio roca alterada. Desde la versión 2.84 Owen lo convierte en la capa **Zonas de alteración**. Cada zona dice su tipo (argilización, oxidación, silicificación…) y su área. No usa satélite: es lo que dibujó el SGM. Para buscar roca alterada con imágenes está la prospección minera, más abajo.

- La carta sólo trae rayas, no un contorno. El **borde es aproximado**, unos 100 m, y las zonas de menos de 0.3 km² no salen.
- **Sin rótulo (revisar)** quiere decir que no había una abreviatura cerca. Puede ser alteración u otro rayado: compárala con la carta de fondo.
- No todas las cartas las traen. Si bajaste la tuya con una versión anterior, **descárgala otra vez**.

## ¿Dónde explorar? (prospección minera)

- `Busca zonas con potencial minero en la carta G14-C67`
- `Haz la prospección minera de la zona de estudio con 30 puntos`
- `¿Dónde conviene muestrear oro en Taxco, Guerrero?`

Owen compara hasta tres imágenes Sentinel-2 de temporada seca y busca roca alterada: arcillas y óxidos de hierro. Le suma la cercanía a **fallas** y a **intrusivos** de la carta geológica del SGM. Si pides una carta por su clave y no la tienes, la descarga; eso puede tardar varios minutos. Te entrega:

- **Puntos de muestreo**, con coordenadas también en un archivo CSV para el GPS.
- **Zonas prioritarias**: hasta 40, en orden. El campo **por_que** dice qué señales coinciden en cada una.
- **Favorabilidad minera**: el puntaje de 0 a 100 de toda la zona.
- **Imagen geológica**: la imagen en infrarrojo, para comparar a simple vista.

Puedes usar tus propias capas de fallas, de rocas o de minas: nómbralas en la petición. Con cinco minas o vetas conocidas o más, Owen dice cuántas caen donde el mapa marca puntaje alto. Si son pocas, desconfía del mapa en esa zona.

> **No confirma que haya mineral.** Ordena dónde mirar primero dentro de tu zona; siempre habrá un «mejor lugar», aunque no haya nada. Sentinel-2 no distingue minerales: las calizas, el pasto seco y el suelo rojo imitan estas señales. Tampoco ve lo que está enterrado. Hace falta ir al campo, analizar muestras en laboratorio y revisar concesiones y permisos.

En selva, bosque o tierras de cultivo casi no se ve la roca. Ahí Owen te lo dice en vez de inventar zonas.

## ¿Dónde se parece a los sitios con oro conocidos?

- `Busca zonas parecidas a los sitios con oro conocidos en la carta G14-C67`
- `¿Qué partes de la zona de estudio se parecen a los sitios con oro?`
- `Usa el modelo de oro en la carta F14-C43 con 20 puntos`

Es otra forma de buscar, aparte de la anterior, y hay que pedirla así. No usa satélite, sólo la **carta geológica 1:50 000 del SGM**, así que también sirve donde las plantas tapan la roca. Compara tres cosas con las de los sitios donde el SGM ya marcó oro: qué tan cerca hay **intrusivos**, qué tan cerca hay **fallas** (las líneas «fractura» no cuentan: muchas son el rumbo de una veta ya conocida) y dónde se juntan más **contactos** entre rocas distintas. Te entrega zonas en orden, puntos de muestreo y el mapa **Parecido a sitios con oro**.

**Qué tanto acierta.** Se probó en 212 cartas que nadie había usado. El 20 % mejor calificado de cada carta juntó, en promedio, el 48 % de los sitios con oro; al azar sería el 20 %. En 37 de las 212 no acertó más que el azar. Las 15 visitas propuestas alcanzaron, en promedio, tres sistemas con oro por cada cuatro cartas; 15 puntos al azar, uno por cada tres.

> **No es una probabilidad ni confirma que haya oro.** Ordena dónde revisar primero dentro de tu zona. Donde el aluvión tapa la roca no califica nada, aunque haya mineral debajo. En las minas grandes, las que hoy son tajos, no se vio una mejora clara. Y el SGM dibuja con más detalle donde ya hay minas, así que parte del acierto puede venir de ahí.

**Con las zonas de alteración.** Es una opción aparte y viene apagada; pídela así:

- `Usa el modelo de oro en la carta G14-C67 con las zonas de alteración`
- `Busca oro cerca de minas conocidas en la carta G14-C67`

Sirve para **buscar cerca de minas ya conocidas**. Suma la cercanía a las zonas de alteración que dibuja la carta, que pesa más que las otras tres cosas, y separa los puntos 1 km o más. El mapa normal no cambia: los dos quedan en capas y carpetas distintas.

Se probó una sola vez en 212 cartas nuevas. Las primeras 15 visitas de cada carta alcanzaron en total 312 sistemas con oro ya registrados, contra 157 sin las zonas. El 20 % mejor calificado juntó el 62 % de los sitios, contra el 48 %.

> **Cuidado con esa mejora.** El SGM suele dibujar esas zonas alrededor de minas que ya conoce, así que parte del acierto es volver a encontrarlas: no prueba que halle un yacimiento nuevo. Contando sólo las zonas de 3 km² o más, el 62 % baja al 55 %. En 68 de las 212 cartas no alcanzó ningún sistema, y no distingue el oro de otros minerales. En las cartas que no traen zonas el mapa es el mismo y sólo cambia la separación de los puntos.

**Por roca y fallas.** Es otra opción aparte; pídela así:

- `Busca zonas parecidas a los sitios con oro conocidos en la carta G14-C67 por roca y fallas`
- `Mapa de oro por roca y fallas en la zona de estudio`

El mapa normal deja fuera muchas minas que están lejos de intrusivos y fallas dibujados, en rocas metamórficas o en riolita, o en cartas donde casi todo es granito. Éste cuenta además el **tipo y la edad de la roca**, la **clase de falla**, el **tamaño del intrusivo** y qué rocas hay al lado.

Se probó en 90 cartas de distritos apartados: en el 20 % mejor calificado cayeron 57 de cada 100 minas de oro, contra 52 con el mapa normal. La mejora es de 5 puntos y podría ser de sólo 1 o llegar a 9.

> **Lo que no se sabe.** Sumarlo a las zonas de alteración no demostró mejorar, así que Owen no los combina: si pides los dos, usa las zonas. No se probó con las 15 visitas de campo ni en las minas grandes, y tampoco distingue bien el oro de otros metales.

Las cartas 1:250 000 no se usan, aunque las tengas descargadas: son demasiado burdas para esto. Conviene hacer las dos búsquedas y empezar por donde coincidan.

## Sismos (SSN)

- `Los sismos de hoy`
- `Sismos de Guerrero de 2024 de magnitud 4 o más`
- `Haz el perfil de profundidad de los sismos`
- `Resume los sismos`

Para el catálogo oficial completo el SSN pide resolver un captcha. Owen abre la página, llena los datos y tú sólo resuelves el captcha: `Descarga el catálogo oficial de sismos de Colima de 2020`.

## Naturaleza (CONABIO)

- `Descarga las áreas naturales protegidas de Tamaulipas`
- `Descarga las ecorregiones de la carta F14B24`

## Peligros (CENAPRED)

- `Descarga los peligros de CENAPRED de Tamaulipas`
- `Haz el atlas de riesgos del municipio de Reynosa`

Son indicadores por municipio, útiles para comparar. No dicen qué pasa en una calle o un predio.

## Llevarte un estado sin Internet

- `Prepara un paquete sin conexión de Tamaulipas`
