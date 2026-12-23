---
titulo: Series, tableros y animaciones
icono: layers
grupo: Presentar
resumen: Un mapa por municipio, dashboards con cifras, y GIF o video en el tiempo.
herramientas: create_atlas, export_atlas, create_dashboard, make_time_animation, list_time_layers
---
## Un mapa por cada lugar

- `Haz un mapa por cada municipio de Colima`
- `Mapas de los 3 municipios más poblados de Colima en estilo oscuro`

Es una **serie**: un solo layout con una página por municipio. Cada página acomoda su título, escala y encuadre. Sirve con cualquier capa: `Haz un mapa por cada colonia`.

- `Exporta el atlas a PDF`

Para ver las páginas en QGIS abre el layout y usa **Atlas › Vista previa del atlas**.

## Tableros (dashboards)

- `Hazme un dashboard de población de Colima por municipio`

![Un dashboard de ejemplo](img/dashboard.jpg)

El tablero junta cifras, mapa, gráficas y tabla en una hoja, y también puede llevar una página por municipio. Si los datos cambian, se actualiza.

## GIF y video

- `¿Qué capas puedo animar?`
- `Haz un gif de los sismos por mes`
- `Haz un video de los incendios por año en estilo oscuro`
- `Ahora más lento`

Hace falta una capa con un campo de fecha o año, columnas por año (POB_2000, POB_2010) o varias capas de distintos años. Todos los cuadros usan las mismas clases de color, así que se pueden comparar.

La primera vez que pidas un **video** Owen descarga ffmpeg, un programa gratuito de unos 40 MB. El GIF no lo necesita. Los archivos quedan en la carpeta **Animaciones**.
