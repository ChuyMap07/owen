---
titulo: Varios mapas con pestañas
icono: page
grupo: Presentar
resumen: Varios mapas en un proyecto, cada uno con sus capas, y verlos lado a lado.
herramientas: list_maps, show_maps, manage_map, send_layers_to_map, create_maps_layout, list_map_views, rename_map_view, set_map_view_scale
---
Debajo del mapa hay una pestaña por cada mapa y cada layout del proyecto. Cada mapa tiene **sus propias capas**, su vista y su sistema de coordenadas.

## Con el ratón

1. El botón **+** pregunta si quieres un mapa, una escena 3D o un layout.
2. Un clic cambia de mapa y doble clic le cambia el nombre.
3. Con clic derecho puedes duplicarlo, abrirlo al lado o en otra pantalla.
4. Para pasar capas de un mapa a otro, haz clic derecho en la capa y busca **Owen** en el menú.

## El Catálogo

El **Catálogo** es la lista de todos los mapas, layouts y escenas del proyecto. Se abre con su pestaña, en la orilla derecha, debajo de la de **Owen**. Comparten el mismo lugar, también con **Simbología** cuando la tienes abierta: al abrir una se esconde la otra, y un segundo clic en la misma la guarda.

- Doble clic en un elemento lo abre.
- Con clic derecho puedes crear, duplicar o cambiar el nombre.

## La tabla de atributos

Se abre como siempre en QGIS: con **F6** o con clic derecho en la capa, **Abrir tabla de atributos**. Aparece abajo del mapa. Si la prefieres en una pestaña o en una ventana aparte, cámbialo en **Complementos › Owen › Al abrir una tabla**.

## Un solo Owen para todas las pestañas

Al abrir un layout en su pestaña sigues con el mismo panel de Owen, el de la derecha, y con la misma conversación. Trabaja en la pestaña que estás viendo y lo dice arriba, por ejemplo **Trabaja en: Layout «Plano»** o **Trabaja en: Mapa «Base»**.

![El panel de Owen junto a un layout abierto en su pestaña](img/un_owen.jpg)

- Para pedir algo en otro mapa o layout, cambia de pestaña y escribe.
- Si cambias de pestaña mientras Owen trabaja, termina donde empezó.
- Se abre y se cierra con la pestaña **Owen**, a la derecha, o con Ctrl + Alt + O.

Con clic derecho en la pestaña de un layout, **Mover Layout a pantalla** lo saca a su propia ventana. Ahí sí tiene su propio Owen, que trabaja sólo en ese layout. Un clic en su pestaña lo regresa.

## Con el chat

- `¿Qué mapas tengo?`
- `Crea un mapa nuevo llamado Geología`
- `Muestra los mapas Geología y Base lado a lado`
- `Pasa la capa ríos al mapa Geología`
- `Junta todos los mapas en una hoja`

Las peticiones sobre capas se aplican al mapa activo. Si la capa está en otro, Owen dice en cuál.

> ¿Abriste el proyecto y «faltan» capas? Mira las otras pestañas antes de volver a cargarlas.

Se apaga en **Configuración › General › Varios mapas con pestañas**. Si tienes el complemento Multimap Layout por separado, usa sólo uno de los dos. Tus proyectos se abren igual.
