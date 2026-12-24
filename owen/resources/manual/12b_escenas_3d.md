---
titulo: Escenas 3D
icono: map
grupo: Presentar
resumen: El relieve con tu mapa encima, edificios levantados y modelos para imprimir.
herramientas: view_3d, export_3d, relief_3d, style_3d
---
## Abre una escena

La escena es una pestaña más, como tus mapas y tus layouts. Hay tres formas de abrirla:

1. Pulsa **Escena**, en el extremo derecho de la barra de pestañas.
2. Pulsa **+** y elige **Nueva escena 3D**. También está en el **Catálogo**, con clic derecho.
3. Pídela en el chat.

- `Muéstrame este mapa en 3D`
- `Muéstrame el Cerro de la Silla en 3D`
- `Haz una vista 3D de Reynosa con edificios`
- `Modelo 3D del Pico de Orizaba con relieve x3 visto desde el norte`

![La pestaña Escena, con la cinta, el Contenido y el navegador](img/escena3d.png)

Con los botones, la escena nueva usa lo que se ve en tu mapa. Si el mapa está vacío o muestra una zona muy grande, te pregunta el lugar ahí mismo.

Owen usa el modelo de elevación que tengas en el proyecto; si no hay, baja el terreno de Copernicus, de 30 m. Los edificios salen de Overture Maps y sólo se bajan en zonas de hasta 6 km, o de hasta 15 km si los pides.

La escena se guarda con el proyecto. Puede medir hasta **600 km** de lado; las muy grandes tardan cerca de un minuto la primera vez, porque se baja el terreno.

## Las partes de la pestaña

La pestaña tiene el mismo orden que una escena de ArcGIS Pro. Mientras está abierta, la cinta ocupa el lugar de las barras de QGIS; al volver a un mapa, regresan.

| Parte | Para qué sirve |
|---|---|
| **Cinta**, arriba | Las herramientas, en cinco pestañas |
| **Contenido**, a la izquierda | Las capas de la escena: **Capas 3D**, **Capas 2D** y **Superficies de elevación** |
| **Navegador**, sobre la vista | Gira e inclina la escena, y señala el norte |
| **Barra de estado**, abajo | Distancia de la cámara, coordenadas y altitud bajo el ratón, y entidades seleccionadas |

![La cinta de la escena](img/cinta3d.png)

| Pestaña | Qué trae |
|---|---|
| **Mapa** | Explorar, marcadores, agregar datos, mapa base, identificar, medir, corte y cambio de zona |
| **Vista** | Mirar desde un lado, sombras, fondo y enlace con el mapa |
| **Superficie** | Exageración vertical, paredes, terreno, terrazas y curvas con volumen |
| **Capa 3D** | Elevación, extrusión, color y material de la capa elegida |
| **Compartir** | Página web, Blender, impresora 3D, imagen y animación |

**Identificar** contesta sobre la capa que elegiste en el Contenido y sobre lo que esté levantado en 3D. Mientras lo usas, las paredes
se quitan; regresan al pulsar **Explorar**. Los puntos levantados en 3D no se pueden identificar en la escena: hazlo en el mapa.
**Sombras** y **Profundidad** alcanzan toda la escena, aunque mida muchos kilómetros.

En el **Contenido**, la casilla enciende o apaga la capa también en tu mapa. Para levantar una capa de puntos, líneas o polígonos, arrástrala de **Capas 2D** a **Capas 3D**. Con clic derecho tienes acercar, simbología y tabla.

## Moverte

- **Botón central del ratón**, o **Mayús** y arrastrar: gira la escena.
- **Rueda:** acerca y aleja.
- **Arrastrar:** mueve la escena.
- **Navegador:** arrastra el aro para girar y el centro para inclinar. Un clic en la flecha verde pone el norte arriba.

Para volver a una vista que te gustó, guárdala en **Mapa › Marcadores**.

También puedes pedirlo en el chat. Con la escena abierta, di sólo el cambio: **«ahora desde el norte»**, **«más relieve»**, **«sin paredes»**.

## Levantar tus capas

- `Levanta municipios con el campo POBTOT en 3D`

Elige la capa en el Contenido y usa la pestaña **Capa 3D**, o pulsa **Simbología** para ver las más usadas. El botón **Todas las opciones** de ese panel abre el completo de Simbología avanzada:

1. **Elevación:** pegada al suelo, a cierta altura sobre el suelo o a una altitud fija.
2. **Extrusión:** un campo, una expresión o una altura fija, en metros, pisos, kilómetros o pies.
3. **Símbolo:** los colores del mapa o uno solo, el material, la opacidad y los bordes.

Las líneas pueden ser franjas, muros o tubos. Los puntos pueden ser esferas, cilindros, conos, cubos o un modelo tuyo. Cada cambio se ve al momento.

## Relieve con volumen

- `Haz terrazas apiladas en la escena 3D cada 100 m`
- `Haz curvas de nivel con volumen en la escena 3D cada 50 m`

![Terrazas apiladas](img/terrazas3d.png)

Las terrazas se ven como una maqueta de cartón. Quedan como una capa más del proyecto: puedes cambiarles los colores o apagarlas para volver al terreno normal.

## Llévate el modelo

- `Guarda la escena 3D como página web`
- `Guarda la escena 3D para Blender`
- `Haz una maqueta del Popocatépetl para imprimir en 3D de 20 cm`

La **página web** se abre con doble clic en cualquier computadora o teléfono, sin Internet. El archivo **GLB** abre en Blender y en el Visor 3D de Windows. El **STL** es un sólido cerrado, listo para el programa de tu impresora 3D.

Todo queda en **Vistas_3D**, dentro de tu carpeta de descargas.

> Las escenas en pestaña necesitan **QGIS 3.42 o más nuevo**. En versiones anteriores Owen abre el modelo en tu navegador.
