---
titulo: Escenas 3D
icono: map
grupo: Presentar
resumen: El relieve con tu mapa encima, edificios levantados y modelos para imprimir.
herramientas: view_3d, export_3d, relief_3d, style_3d
---
## Abre una escena

- `Muéstrame este mapa en 3D`
- `Muéstrame el Cerro de la Silla en 3D`
- `Haz una vista 3D de Reynosa con edificios`
- `Modelo 3D del Pico de Orizaba con relieve x3 visto desde el norte`

![Una escena 3D con paredes en los bordes](img/escena3d.png)

Owen usa el modelo de elevación que tengas en el proyecto; si no hay, baja el terreno de Copernicus, de 30 m. Los edificios salen de Overture Maps y sólo se bajan en zonas de hasta 6 km, o de hasta 15 km si los pides.

La escena se abre en **su propia pestaña**, junto a tus mapas, y se guarda con el proyecto. Muestra las capas que tengas encendidas en ese mapa: si apagas una, también desaparece de la escena. Una escena puede medir hasta **600 km** de lado. Las muy grandes tardan cerca de un minuto la primera vez, porque se baja el terreno.

## Moverte

- **Botón central del ratón**, o **Mayús** y arrastrar: gira la escena.
- **Rueda:** acerca y aleja.
- **Arrastrar:** mueve la escena.

## La barra de la escena

| Botón | Qué hace |
|---|---|
| **Relieve ×2** | Estira las alturas. Owen propone un valor; en una zona plana conviene subirlo |
| **Vista** | Mira desde el norte, el sur, el este, el oeste o desde arriba |
| **Paredes** | Cierra los bordes para que el terreno parezca un bloque macizo |
| **Volumen** | Terrazas apiladas o curvas de nivel gruesas |
| **Capas 3D** | Abre el panel para levantar cada capa |
| **Guardar modelo** | Página web, archivo para Blender o maqueta para impresora 3D |

También puedes pedirlo en el chat. Con la escena abierta, di sólo el cambio: **«ahora desde el norte»**, **«más relieve»**, **«sin paredes»**.

## Levantar tus capas

- `Levanta municipios con el campo POBTOT en 3D`

En **Capas 3D** eliges la capa y decides:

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
