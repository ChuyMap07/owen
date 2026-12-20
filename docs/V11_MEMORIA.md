# Owen v11 · Memoria del proyecto

Rama de revisión para v11. La base congelada `codex/v11-base` contiene la revisión de v10 de #100. Estas propuestas se revisan y se integran después de v10.

## Uso

En **Modelo → Memoria**, escribe una preferencia breve y pulsa **Guardar**. Por ejemplo, para el proyecto de catastro usa «Superficies en hectáreas, mapas en A3». Se agrega al contexto del modelo. Las reglas deterministas siguen usando sus parámetros habituales. La preferencia orienta al modelo y requiere que se revisen los parámetros propuestos. Para quitarla guarda el campo vacío.

**Aprender por separado en cada proyecto** activa el aprendizaje de ejemplos en el perfil. Al desactivarlo, el chat deja de leer y añadir ejemplos. **Olvidar** borra los ejemplos del proyecto activo. Las preferencias escritas y las notas globales se gestionan por separado. Las notas creadas con «recuerda que…» siguen siendo globales.

## Límites y privacidad

* Para un archivo local .qgs o .qgz guardado se usa una huella de la ruta canónica. Moverlo o guardar una copia abre otro espacio. Reemplazar un proyecto en la misma ruta reutiliza el anterior.
* En un proyecto nuevo o en un almacenamiento por URI se usa memoria temporal. Al guardar por primera vez se inicia la memoria del archivo. Los ejemplos anteriores de `memoria.jsonl` quedan intactos y fuera del contexto de v11. No se puede deducir su proyecto de origen.
* Los ejemplos son texto local en `owen/proyectos/<huella>.jsonl` del perfil de QGIS. La preferencia queda en los ajustes del perfil. La huella oculta el nombre del archivo en el índice y los contenidos siguen siendo legibles. Evita escribir datos privados. Se descartan ejemplos con SQL, código, conexiones y patrones conocidos de credenciales, rutas o correos. El filtro tiene alcance limitado.
* El registro de fallos y el envío opcional de informes conservan sus controles independientes. Cerrar un proyecto descarta la conversación, adjuntos, resultados, deshacer de Owen y planes pendientes. No cambia los datos del proyecto.
* No se migran pesos, conjuntos de entrenamiento ni modelos. La funcionalidad se puede ensayar con el motor de reglas.
