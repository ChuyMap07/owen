# Owen v11 · Asistente SQL de PostGIS

Pulsa **PostGIS**, elige una conexión guardada en QGIS, pulsa **Conectar** y selecciona esquema y tabla. Abre **Asistente SQL**. Elige un resumen y, cuando proceda, un campo compatible.

| Operación | Resultado |
|---|---|
| Contar registros | Total de filas, incluidos los valores nulos. |
| Contar por categoría | Hasta 25 grupos más frecuentes, incluidos nulos cuando corresponda. |
| Resumen numérico | Total, nulos, mínimo, máximo y media de valores no nulos. |
| Revisar geometrías | Por SRID, total, geometrías nulas, vacías e inválidas según PostGIS. Hasta 25 grupos. |

**Copiar SQL** coloca la consulta en el portapapeles para revisarla en pgAdmin. **Ejecutar resumen** comprueba de nuevo el catálogo y ejecuta el SELECT generado con la conexión elegida. Abrir el asistente consulta los metadatos. Los resúmenes pueden leer toda la tabla y tardar en bases grandes. Las celdas se muestran hasta 160 caracteres. Usa tablas o vistas conocidas y los permisos adecuados.

Esta ventana no permite escribir sentencias libres. Las credenciales se mantienen en la conexión de QGIS. El asistente mantiene el resultado en la ventana, fuera del chat, de los ejemplos de aprendizaje y de las plantillas. Al cerrar se limpia la cuadrícula. Si copias una consulta, los nombres de los objetos siguen en el portapapeles.
