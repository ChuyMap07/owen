# Owen v11 · Mis automatizaciones

En el chat, selecciona **Acciones → Automatizar**. Una automatización conserva una operación y sus parámetros en el perfil de QGIS. Elige las capas de nuevo cada vez que la abras, incluso en un proyecto distinto. También puedes ejecutar un lote sin guardarlo.

## Ejemplo de cobertura de servicios

1. Abre un proyecto de prueba con dos capas de puntos en un sistema de referencia apropiado para medir en metros.
2. Elige **Crear áreas de influencia**. Escribe **350 m** y decide si quieres disolver los polígonos de cada capa.
3. Para usar los mismos parámetros otro día, escribe **Cobertura de servicios** y pulsa **Guardar**. Puedes elegir un nombre distinto para conservar otra variante.
4. Marca las capas de centros de salud y escuelas. Si hay capas con nombres iguales, comprueba el sufijo de su identificador tanto en la lista como en la propuesta.
5. Pulsa **Revisar plan**. Se muestran cuatro pasos, una comprobación y un área de influencia por cada capa. Con **Cancelar** vuelves al chat sin ejecutar nada. Con **Aplicar** se revisa de nuevo el estado del proyecto y se ejecutan los pasos en orden.
6. Comprueba las dos salidas antes de guardarlas. El área de influencia representa una distancia geométrica. Para estimar tiempos de viaje se necesita un análisis de red.

## Plantillas disponibles

| Operación | Entradas y opciones | Efecto esperado |
|---|---|---|
| Revisar la calidad | Vectores con geometría y rásteres | Una [revisión por muestreo](V11_CALIDAD.md) de cada entrada hasta la primera advertencia. |
| Crear áreas de influencia | Vectores con SRC válido. Distancia en metros, de 0,01 a 1 000 000, y disolución opcional por capa | Un resultado independiente por entrada. Elige una proyección local adecuada para la zona y la distancia. Para datos en grados, Owen usa una copia en UTM. Evita usar esta aproximación en áreas extensas o que abarquen varias zonas. |
| Calcular pendiente y sombreado | Modelos de elevación de una banda con SRC válido. Pendiente en grados o porcentaje | Dos rásteres por entrada, calculados a partir del mismo modelo. Comprueba que la banda contiene elevaciones y que las unidades son adecuadas antes de aplicar. |
| Reproyectar copias | Vectores o rásteres con SRC válido. Código EPSG de destino reconocido por QGIS | Una copia por capa que requiera transformación. Si la capa ya tiene el SRC de destino se conserva tal cual. |

## Alcance y almacenamiento

- Marca entre una y ocho capas locales por lote. Se admiten capas en memoria, GeoPackage, Shapefile, GeoJSON, FlatGeobuf y rásteres TIFF, IMG o ASC locales compatibles con el [lector de resultados](../owen/core/result_review.py). Los servicios web y las conexiones a bases de datos quedan fuera de este selector.
- Los pasos se ejecutan por capa. Un problema puede dejar salidas ya creadas. Si hay una alerta de calidad, revisa los resultados y prepara otro lote con las capas pendientes. Para una detención entre pasos compatibles se puede [revisar lo pendiente](V11.md).
- La plantilla guarda el nombre que escribas y las opciones en `owen/automations/v1` de las preferencias de QGIS. Elige un nombre sin información sensible. Las entradas del proyecto, las rutas de los archivos y los pasos ejecutables quedan fuera de la plantilla. La ejecución usa las herramientas locales de Owen y funciona en **Sólo reglas**.
- Se pide confirmación al reemplazar o eliminar una configuración. Si los datos guardados no se pueden interpretar, se bloquea el guardado para conservarlos. **Eliminar** sólo quita la configuración elegida.
- Esta primera entrega se inicia desde el panel. La programación horaria, los scripts personalizados, la exportación automática y los procesos en segundo plano sin revisión quedan fuera de su alcance.

## Prueba reproducible

El ensayo [automatizaciones_v11_t.py](../pruebas/qgis_local/automatizaciones_v11_t.py) usa un perfil temporal y sustituye la persistencia de preferencias por un diccionario en memoria. Comprueba la cancelación, descarta un plan caducado, distingue dos capas homónimas y contrasta el área de un buffer con la de un círculo de 350 m de radio. También reproyecta una copia, calcula pendiente y sombreado a partir de un ráster sintético de pendiente conocida y comprueba que la revisión de calidad deja intacto el número de capas.
