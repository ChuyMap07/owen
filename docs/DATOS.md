# Datos y conexiones

En el panel de Owen pulsa el icono del origen. Las acciones se ejecutan localmente y la vista previa se borra al cerrar el panel. Los iconos se obtienen de QGIS y de los programas instalados. Si no hay icono instalado se usa el del proveedor de QGIS.

## PostGIS y pgAdmin

Guarda la conexión en el [administrador de fuentes de QGIS](https://docs.qgis.org/latest/es/docs/user_manual/managing_data_source/opening_data.html). Pulsa Actualizar, elige la conexión y pulsa Conectar. Elige el esquema y una tabla o vista para añadirla al proyecto. Para copiar una capa completa elige la capa, indica un nombre de tabla nuevo y revisa el destino. La opción predeterminada del aviso es cancelar. Quitar la capa del proyecto no elimina la tabla de la base.

El botón Abrir pgAdmin inicia la aplicación de escritorio si está instalada en una ruta reconocida. La [conexión de pgAdmin](https://www.pgadmin.org/docs/pgadmin4/latest/connecting.html) se administra allí. El botón no pasa credenciales ni abre una sesión de SQL. Excel puede abrirse directamente en Windows y macOS. En Linux se puede trabajar con el archivo mediante QGIS sin tener Excel.

## Excel, CSV y GeoPackage

Elige el archivo y la hoja o capa. La vista previa muestra las seis primeras filas y hasta treinta columnas. Revisa los encabezados y los ceros iniciales. Añade la tabla o elige X, Y y el sistema de coordenadas para crear puntos. X corresponde a la longitud o al Este. Y corresponde a la latitud o al Norte. Si los valores son UTM indica el sistema y la zona. Los puntos y las tablas con encabezados reconstruidos están en memoria. Usa Exportar para conservarlos.

GeoPackage conserva la geometría. También puedes guardar una capa vectorial o su selección en GeoJSON, Excel o CSV con nombre nuevo. Antes de abrir datos de terceros en una hoja de cálculo, revisa las celdas que puedan interpretarse como fórmulas. La vista previa de Owen no ejecuta macros.

La lectura de hojas depende de los [controladores de GDAL](https://gdal.org/en/stable/drivers/vector/xlsx.html) disponibles en QGIS. Si una hoja aparece sin encabezados, pon nombres únicos en la primera fila.
