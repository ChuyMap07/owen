---
titulo: Archivos y conexiones
icono: plug
grupo: Conseguir datos
resumen: Excel, AutoCAD, ArcGIS Pro, geodatabases, PDF y bases PostGIS.
herramientas: inspect_file, open_cad, install_dwg_reader, open_arcgis, apply_arcgis_style, import_map_pdf, import_to_postgis, run_postgis_sql
---
Si no sabes qué trae un archivo, pregunta: `¿Qué trae D:/Planos/lotes.dwg?`

## Excel y CSV

1. Pulsa **Conexiones › Excel y CSV** y elige el archivo.
2. Elige la hoja y revisa la vista previa.
3. Agrégala como tabla o indica las columnas X e Y para crear puntos. **X es la longitud** (o Este) y **Y es la latitud** (o Norte).

## Planos de AutoCAD y MicroStation

- `Abre D:/Planos/lotes.dwg`
- `Abre D:/Planos/lotes.dxf en UTM 14N con los contornos cerrados en polígonos`

Owen separa líneas, polígonos, bloques y textos, y trabaja sobre una copia. Un plano casi nunca dice su sistema de coordenadas. Si Owen no lo puede deducir, te lo pregunta.

Para DWG recientes hace falta un lector gratuito. En Windows escribe `Instala el lector de DWG`, una sola vez. Los DGN V8 sólo se abren si tienes ArcGIS Pro; si no, guárdalos como DXF.

## ArcGIS Pro

- `Abre D:/Datos/Municipio.gdb`
- `Abre D:/Mapas/proyecto.aprx`
- `Aplica el estilo D:/Mapas/uso.lyrx a parcelas`

Pasan las capas, los grupos, los filtros, los colores y las etiquetas. Cuando algo no existe igual en QGIS, Owen lo dice. No se pueden leer los formatos cerrados de ArcMap (.mxd y .lyr): ábrelos en ArcGIS Pro y guárdalos de nuevo.

## Mapas en PDF

- `Convierte en capas el PDF D:/Cartas/geologica.pdf`

Sirve con PDF que guardan dibujo, como las cartas del SGM. Una foto o un escaneo dentro de un PDF no trae capas.

## Bases de datos PostGIS

1. Crea la conexión en QGIS, en el **Navegador**, con clic derecho en PostgreSQL.
2. En Owen abre **Conexiones › PostGIS**, elígela y pulsa **Conectar**.
3. Elige esquema y tabla para cargarla, o copia una capa tuya a una tabla nueva.

El **Asistente SQL** de esa página hace resúmenes sin escribir código. Owen usa la contraseña que guardaste en QGIS y no la muestra en el chat. No escribas contraseñas en el chat.

## Exportar

**Conexiones › Exportar** guarda una capa, o sólo lo seleccionado, en GeoPackage, GeoJSON, Excel o CSV.
