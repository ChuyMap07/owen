---
titulo: Simbología avanzada
icono: palette
grupo: Presentar
resumen: Panel de estilos, efectos cartográficos y relieves artísticos.
herramientas: open_symbology, apply_symbol_recipe, terrain_style, export_arcgis_style, use_arcgis_gallery
---
## Abre el panel

Su botón está **arriba de la lista de capas**, al final de esa barra. También sale con clic derecho sobre una capa, o si lo pides:

- `Abre la simbología avanzada`
- `Abre la simbología avanzada de Municipios en etiquetas`

![El panel Simbología avanzada junto al mapa](img/simbologia.jpg)

El panel se abre a la derecha y, mientras esté abierto, tiene su propia pestaña en la orilla, debajo de **Owen** y **Catálogo**. Los tres comparten el mismo lugar: al elegir uno se esconde el otro, y un segundo clic en la misma pestaña lo guarda. Con la **X** se cierra del todo: la pestaña se va y sólo vuelve con el botón de arriba de las capas. En un layout o en una escena se guarda solo, y al volver al mapa lo encuentras como estaba. Cada cambio se ve al momento en el mapa.

Arriba hay cinco pestañas con icono; pasa el ratón por encima para ver su nombre:

| Pestaña | Para qué sirve |
|---|---|
| **Simbología principal** | El tipo: símbolo único, categorías, colores graduados, dos variables, gráficas, mapa de calor, puntos… |
| **Variar por atributo** | Cambia tamaño, color, giro o transparencia según un campo |
| **Dibujo de capas de símbolos** | Qué se dibuja primero y qué queda encima |
| **Filtros de visualización** | Qué elementos se ven |
| **Opciones avanzadas** | Máscaras, tamaño según la escala y otros ajustes |

Las demás herramientas están en el menú **≡** de la derecha: **etiquetas**, **efectos**, **agregación**, **terreno**, **galería** y **3D**. La flecha de arriba te regresa a las pestañas. El panel sale en el mismo idioma que Owen: español, inglés, portugués o francés.

Dos cosas que conviene conocer:

- **Halo de los puntos.** En las propiedades del símbolo puedes poner un borde de color detrás del punto para que resalte sobre el fondo. Necesita QGIS 3.40 o posterior.
- **Gráficas por capa.** Las de barras se pueden dividir entre otro campo (por ejemplo, entre la población total) y las que cambian de tamaño muestran ese tamaño en la leyenda.

## Simbología 3D y Escena 3D

La herramienta **3D** del menú **≡** y la **Escena 3D** trabajan sobre el mismo 3D de cada capa: lo que cambias en un lado se ve al momento en el otro. Con **Abrir vista 3D** pasas a la Escena, en su propia pestaña. Dentro de la Escena, el panel **Simbología** enseña lo esencial y el botón **Todas las opciones** muestra este panel completo: texturas, giro, caras, modelos de tu galería y más. La escena necesita QGIS 3.42 o posterior.

## Efectos desde el chat

- `Ponle a Escuelas el efecto luciérnaga`
- `Aplica acuarela a Municipios`
- `Dale a los Ríos el efecto cometa de color naranja`
- `Pon Municipios como mapa político`

![Los efectos cartográficos](img/recetas.jpg)

| Para | Efectos |
|---|---|
| **Puntos** | luciérnaga, destello, esfera de vidrio, montañas, cerros y árboles a pluma, cubos por valor |
| **Líneas** | luciérnaga, límite con sombra, línea con borde, río que se ensancha, cometa, iluminar el mapa base, achurado, acuarela |
| **Polígonos** | acuarela, papel recortado, banda interior, humo, líneas de agua, oleaje, punteado costero, grabado en madera, punto de cruz, rayado con sombra, borde despegado, desvanecer el exterior y otros |

Si la capa ya tenía clases, el efecto conserva sus colores, a menos que digas uno. Para volver atrás escribe **«deshaz»**.

> Un efecto cambia **una capa** de tu proyecto. Si quieres el mapa terminado, con título y leyenda, y tus capas como están, pide **«haz un mapa de los estados en punto de cruz»**: lo explica el capítulo **Hacer mapas para entregar**.

## Relieve artístico

Necesitas un modelo de elevación en el proyecto. Si no tienes, pide **«descarga el MDE de F14B24»**.

- `Haz un sombreado grafito del MDE`
- `Haz curvas iluminadas del MDE cada 100 m`
- `Haz terrazas con falso 3D cada 200 m`
- `Pon bruma en los valles del MDE`

![Relieves del Volcán de Colima](img/relieves.jpg)

Hay nueve: **grafito**, **cromático**, **ambiental**, **bruma**, **guijarros**, **achurado**, **terrazas con falso 3D**, **curvas iluminadas** y **oblicuo**. Quedan en la carpeta **Relieve**, dentro de tus descargas. El oblicuo levanta las montañas, así que ya no coincide exactamente con las otras capas.

## ArcGIS Pro

**Usar sus símbolos.** Si tienes ArcGIS Pro instalado en esta computadora, Owen puede leer su galería:

- `Trae la galería de ArcGIS Pro`
- `Ponle a Escuelas el símbolo «School» de la galería de ArcGIS Pro`
- `Usa la rampa Elevation de ArcGIS en el MDE`

La galería se trae una sola vez y tarda unos minutos; el avance se ve en el panel. Puedes buscar en español: Owen prueba también el nombre en inglés. También vienen las **flechas de norte con declinación magnética**, los **modelos 3D** y los edificios. Si ya la habías traído con una versión anterior, pulsa **Actualizar** en la galería para tenerlos. Owen no incluye símbolos de Esri: sin ArcGIS Pro esta parte no funciona.

**Llevar tu simbología.**

- `Guarda la simbología de Municipios para ArcGIS Pro`

Crea un archivo **.lyrx** con los símbolos, las etiquetas y los filtros. Owen te dice qué no pasó igual. El archivo no lleva los datos: comparte también la capa. Para abrir un .lyrx que te mandaron, mira el capítulo **Archivos y conexiones**.

## Si tenías el complemento suelto

Owen te pregunta si quieres usar el suyo y desactiva el otro. Nada se borra: la simbología guardada en tus proyectos se conserva. Para apagar el de Owen, ve a **Configuración › General › Simbología avanzada**.
