# Preparación y regreso de campo

1. Pide «prepara QField para puntos de control GPS». Al añadir un área y capas de referencia comprueba la extensión del mapa base. También hay formularios para afloramientos, uso de suelo, riesgos, suelos y árboles.
2. Si QFieldSync está cargado y su biblioteca es compatible, Owen utiliza su conversor de exportación por cable en un proceso separado de QGIS. El conversor actúa sobre el proyecto portátil recién generado. El proyecto que tenías abierto permanece en la sesión original.
3. Copia únicamente la carpeta que Owen indica como resultado. La copia validada lleva el sufijo `_QFieldSync`. Si la biblioteca no está disponible o falla la validación, Owen indica la carpeta portátil original. Ambas comparten identificador. Conserva en tu equipo el original sin editarlo.
4. En el teléfono abre `campo.qgz` sin conexión. Comprueba el mapa, crea una captura, revisa la fecha y la categoría, adjunta una fotografía bajo DCIM y vuelve a abrir el proyecto para verificar que se guardó. Copia de vuelta la carpeta completa, incluidos `campo.json`, las bases de datos y DCIM.
5. Pide «recibe de QField "ruta de la carpeta"» y después «genera fichas de QField "ruta de la carpeta"». La recepción de Owen conserva el paquete original y detecta duplicados por identificador en la carpeta de destino. Las fichas usan la vista previa local cuando preparaste un mapa de apoyo.

## Alcance de la sincronización

Se utiliza la acción de copia de QFieldSync para archivos independientes. La recepción de Owen importa las capturas y sus fotos. Este flujo no modifica una base central ni combina ediciones simultáneas. Utiliza un paquete nuevo por salida y dispositivo.

## Comprobación de escritorio

Ejecuta `pruebas/qgis_local/paquete_campo_t.py` dentro del entorno de QGIS. Para probar el conversor real, define `OWEN_TEST_QFIELDSYNC` con la carpeta de complementos de confianza que contiene el directorio qfieldsync. La prueba usa un proyecto temporal, seis plantillas y una captura simulada con foto y mapa. Hace falta verificar por separado el uso sin conexión en el dispositivo de destino.
