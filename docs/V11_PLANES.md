# Owen v11 · Planificación y corrección previa

En Acciones, prueba «Revisa las capas y luego calcula pendientes». Si hay dos modelos de elevación que coinciden, Owen pide aclarar la capa. Se puede contestar con el nombre o «la segunda». La elección se verifica de nuevo en el proyecto.

En un proyecto con una capa de localidades y una de ríos, pide «Revisa las capas y después busca localidades cercanas a los ríos». Responde «1,5 km» a la pregunta de distancia. El plan propone 1500 m. Este cambio se aplica al planificador de listas. Otras herramientas conservan sus valores predeterminados.

## Antes de ejecutar

1. Se expanden las recetas y los pasos generales.
2. Se comprueba que cada herramienta esté habilitada y que sus argumentos coincidan con el registro. Si falla el paso final, la revisión devuelve el problema antes de que se ejecute el primero. Los parámetros internos de Processing y los datos generados durante el plan se siguen validando al ejecutar.
3. Los planes rechazados consumen el mismo límite de correcciones que las respuestas mal formadas. El usuario conserva la decisión sobre las acciones que requieren confirmación.
4. El historial registra los pasos expandidos y revisados. La tarjeta muestra los parámetros que se aplicarán.

## Caso de corrección geográfica

Si el modelo propone un buffer simple de Processing sobre una capa en EPSG:4326, el panel puede ofrecer un buffer métrico temporal en UTM. Requiere una única capa identificada de forma inequívoca, extensión dentro de la misma zona y hemisferio y una distancia explícita compatible con la petición. Se conserva la opción de disolver. Revisa el plan y confirma antes de ejecutar.

Para otras opciones de buffer geográfico, unidades dudosas o zonas múltiples, Owen pide revisar el caso. La corrección se limita a este flujo. Los cálculos de precisión requieren verificar el SRC adecuado y la distorsión aceptable. La prueba usa dos puntos en la zona 14 norte, verifica que los originales sigan en grados y compara el área de los polígonos con la de un círculo de radio 500 m, considerando la aproximación por segmentos.

Esta propuesta forma parte de v11. No cambia el catálogo ni los modelos de v9 o v10.
