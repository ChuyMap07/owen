---
titulo: Automatizar
icono: flow
grupo: Ir más lejos
resumen: El diagrama de pasos, procedimientos, lotes, recetas y otros complementos.
herramientas: save_procedure, list_procedures, describe_procedure, run_procedure, export_procedure, preview_procedure_file, import_procedure, delete_procedure, list_recipes, run_recipe, save_as_model, write_pyqgis_script, run_pyqgis, list_plugins, open_plugin_tool, list_app_actions, run_app_action, read_open_window, fill_open_window, describe_plugin
---
## Ver y cambiar tus pasos en un diagrama

`Abre el diagrama`, o pulsa su botón junto a **Automatizar**. Aparece debajo del mapa y se dibuja solo: cada paso que hace Owen es una caja, y las capas que entran y salen quedan conectadas. Cada petición tiene su color.

Si Owen ya terminó y no lo tenías abierto, no importa: los pasos quedan anotados. Pide `Haz un diagrama de lo que hiciste` o `Muéstrame los pasos como diagrama`

![Dos pasos conectados y el formulario del primero](img/diagrama.png)

**Cambiar un dato y repetir**

1. Haz clic en una caja, por ejemplo **Crear buffer**.
2. Cambia el dato en el formulario de la derecha, como la distancia.
3. Pulsa **Ejecutar cambios**. Owen repite esa caja y las que usan su resultado, no todo.

Si no quieres capas repetidas, abre la flecha junto a **Ejecutar** y marca **Sustituir los resultados anteriores**.

También puedes pedirlo en el chat: `Ejecuta el diagrama` corre lo que falta, igual que el botón, y `Ejecuta todo el diagrama` repite todas las cajas.

**Armar un flujo tú mismo**

1. Pulsa **Agregar paso** y busca: buffer, recortar, pendiente… Están las herramientas de Owen y los algoritmos de QGIS.
2. Jala el punto que sale a la derecha de una capa o de una caja y suéltalo sobre otra caja para conectarlas. Si lo sueltas en un lugar vacío, eliges ahí mismo el paso que sigue.
3. Una línea punteada con **Elige una capa** indica lo que falta.
4. Pulsa **Ejecutar** o dile a Owen que lo ejecute.

- **Supr** quita la caja o la conexión elegida; tus capas se quedan. **Ctrl+Z** deshace.
- La rueda del ratón acerca y aleja; arrastra el fondo para moverte.
- El menú **⋯** lo guarda como imagen o lo pasa al Modelador de QGIS. Al Modelador sólo pasan los geoprocesos ya ejecutados; las descargas, los estilos y los mapas sólo los hace Owen.

**Guardar tus diagramas**

- El diagrama se guarda solo dentro del proyecto. Guarda el proyecto como siempre y, al abrirlo otra vez, las cajas vuelven a su lugar. La primera vez que las ejecutes, Owen te enseña antes los pasos.
- Para usarlo en otro proyecto o con otras capas, ponle nombre con el botón **Guardar** o en el chat: `Guarda el diagrama como «Zona de servicio»`
- Los guardados están en **Abrir** y también en **Automatizar › Mis procedimientos**. En el chat: `Abre el procedimiento «Zona de servicio» como diagrama`
- Una conversación nueva no borra el diagrama. Para empezar de cero usa **⋯ › Vaciar el diagrama**.

> Los pasos con código, SQL o que borran datos se ven en el diagrama, pero sólo se repiten pidiéndolos en el chat.

## Guardar algo que ya funcionó

1. Pide algo a Owen y revisa que quedó bien.
2. `Guarda los pasos como procedimiento «Zona de servicio»`
3. Repítelo con otros datos: `Usa el procedimiento Zona de servicio con Hospitales, distancia 500`

También: `Mis procedimientos` y `¿Qué hace el procedimiento «Zona de servicio»?`. Los encuentras en **Automatizar › Mis procedimientos**.

**Compartirlo:** `Exporta el procedimiento «Zona de servicio»` crea un archivo. Cuando importes uno ajeno, Owen te dice primero qué hace y no lo guarda hasta que lo apruebes.

## Muchas capas a la vez

Pulsa **Automatizar**, junto al modo. Ahí puedes aplicar a varias capas una revisión de calidad, áreas de influencia, pendiente y sombreado, o una reproyección. Guarda la configuración con un nombre para usarla otro día.

## Recetas

Son flujos que ya vienen hechos. No tienes que aprenderte sus nombres:

- `Hazme el mapa de pendientes de la carta F14B24`
- `¿Qué recetas hay?`

## Usar otros complementos

- `¿Qué complementos tengo instalados?`
- `¿Qué puede hacer el complemento QuickOSM?`

El botón **Explorar complementos** los muestra todos con su icono y sus herramientas. Owen abre la ventana del complemento y puede ayudarte a llenarla. Tú revisas y pulsas Aceptar.

## Programar un poco

En el modo **Código PyQGIS** Owen escribe un script que puedes leer, guardar o ejecutar. También convierte lo que hiciste en un modelo de QGIS: `Guarda los pasos como modelo de Processing`.

> Ejecuta sólo código que entiendas o de alguien en quien confíes.
