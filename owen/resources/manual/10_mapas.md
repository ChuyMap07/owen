---
titulo: Hacer mapas para entregar
icono: map
grupo: Presentar
resumen: Layouts con diseño, mapas con norma, cambios al layout y revisión.
herramientas: list_layouts, set_layout_page_size, add_layout_guides, create_layout, open_layout, rename_layout, duplicate_layout, delete_layout, list_layout_items, add_layout_map, set_layout_map, add_layout_label, set_layout_label_text, add_layout_legend, add_layout_scalebar, add_layout_north_arrow, add_layout_shape, add_layout_picture, add_map_grid, remove_map_grid, move_layout_item, remove_layout_item, export_layout, add_layout_item, manage_layout, add_layout_table, design_map, edit_layout_item, edit_layout_legend, edit_layout_page, set_layout_text, create_normed_layout, comparison_layout, thematic_maps, review_map, fix_map
---
Un **layout** es la hoja lista para imprimir: mapa, título, leyenda, escala, norte y fuente.

## Un mapa con diseño

- `Hazme un mapa bonito`
- `Haz un mapa en estilo oscuro titulado «Ríos de Jalisco»`
- `Haz un mapa bonito para Instagram`
- `Crea un layout carta horizontal con título, leyenda, escala y norte`
- `Hazme un mapa carta vertical titulado «Zona de estudio», con leyenda y norte`

Estilos: **claro**, **oscuro**, **atlas**, **pastel**, **brillo**, **recorte** (papel), **suizo** y **académico**. También acepta una paleta: `Quiero un mapa oscuro con la combinación 45 de Wada`.

Los colores del layout no cambian los de tus capas en el proyecto.

![Un mismo mapa en varios estilos](img/estilos.jpg)

## Mapas dibujados, como los de John Nelson

- `Haz un mapa como los de John Nelson`
- `Quiero un mapa tipo Tierra Media de esta zona`
- `Haz un mapa en acuarela de los estados`

«Como los de John Nelson» elige el dibujo que le queda a tus datos. También puedes pedir uno por su nombre:

| Estilo | Qué hace |
|---|---|
| **dramático** | Relieve con sombras largas y fondo del mar |
| **cartel** | Colores planos, como los carteles de parques nacionales |
| **iluminado** | Curvas de nivel con luz y sombra (Tanaka) |
| **marino** | El fondo del mar, con la tierra apagada |
| **plumilla** | Achurado a tinta, como en el siglo XIX |
| **fantasía** | Montañas dibujadas una por una, sobre papel viejo |
| **crestas** | Perfiles apilados |
| **acuarela**, **boceto** y **bloques** | Pintan lo que tengas en el mapa |
| **tipográfico** | Calles, ríos y municipios hechos con sus nombres |

Los siete primeros necesitan el terreno: Owen usa tu modelo de elevación si está a la vista y, si no, baja el de la zona. Eso pide Internet la primera vez.

![Los estilos dibujados](img/dibujados.jpg)

**Para que resalte un lugar**, di cómo lo quieres:

- `Haz un mapa de los estados donde Jalisco flote`
- `Haz un mapa de los estados resaltando Oaxaca y lo demás en gris`
- `Haz un mapa de los estados resaltando Sonora con el resto borroso`

También puede verse **hundido** o con una **banda por dentro** del límite.

## Mapas con símbolos especiales

- `Haz un mapa de los estados en punto de cruz`
- `Haz un mapa de los estados como grabado en madera`
- `Haz un mapa de los estados con la orilla despegada`
- `Haz un mapa de los estados con los ríos que se ensanchan`

![Un mapa con seis simbologías](img/simbolos_mapa.jpg)

| Capa | Simbologías |
|---|---|
| **Polígonos** | punto de cruz, grabado en madera, acuarela, papel recortado, banda por dentro, humo, rayado, oleaje, líneas de costa, punteado, árboles |
| **Líneas** | río que se ensancha, cometa, límite con sombra, línea con borde, luciérnaga, acuarela |
| **Puntos** | destello, esfera de vidrio, luciérnaga, montañas, cerros, árboles |

También `Haz un mapa donde Jalisco tenga la orilla despegada`: ese lugar se levanta del papel. En un layout que ya existe di `Pon los estados en punto de cruz en el mapa` o `Quita el punto de cruz del layout`. Tus capas del proyecto no cambian; para cambiar la capa misma, mira el capítulo **Simbología avanzada**.

## Papel, planeta y tiempo


- `Haz un mapa de los estados en papel doblado`
- `Haz un mapa dramático con relieve oblicuo`
- `Haz un mapa de los sismos desde el polo sur con barras por año`
- `Haz un mapa brillante de los sismos en un globo con tamaño según magnitud`

Con el layout abierto basta decir el cambio: `Ponle estilo acuarela al layout`, `Ponle textura de papel doblado al layout` o `Agrega barras por año al layout`.

El dibujo es una imagen hecha a la medida de la hoja y se guarda en la carpeta **Mapas_artisticos** de tus descargas: si la borras, el mapa se queda sin dibujo. Si cambias la escala o mueves el mapa dentro del layout, pide el mapa otra vez. En un atlas o una animación Owen usa un estilo parecido sin dibujo.

## Un mapa con norma

- `Haz un mapa con norma con mapa de ubicación`

Lleva marco, cuadrícula de coordenadas UTM y geográficas, escala numérica y gráfica, y el bloque de datos a un lado, parecido a las cartas de INEGI. Puedes agregar datos: `Haz un mapa con norma a escala 1:50 000 elaborado por Ana Pérez`.

## Cambiar un layout hablando

- `Haz el título más grande`
- `Mueve la leyenda abajo a la izquierda`
- `Quita la capa ríos de la leyenda`
- `Pon el layout en vertical`
- `Cambia el fondo del layout a gris claro`
- `Agrega la fuente: INEGI, 2020`

Estas peticiones van al layout que estás viendo: el panel de Owen lo dice arriba, en **Trabaja en**. Es el mismo panel del mapa; sólo si sacas el layout a su propia ventana, esa ventana lleva su propio Owen.

## Revisar antes de entregar

- `Revisa mi mapa`
- `Corrige mi mapa`

El revisor busca lo que falta (título, escala, norte, leyenda, fuente), textos recortados, colores que se confunden, también para personas con daltonismo, y capas encimadas. **Corrige mi mapa** arregla lo que se puede en un solo paso.

## Exportar

- `Exporta el layout a PDF a 300 dpi`
- `Exporta el layout a PNG`

## Dos mapas para comparar

En **Automatizar › Mapa comparativo** eliges dos capas y salen en una hoja A3, a la misma escala.
