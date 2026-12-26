---
titulo: Tablas, consultas y gráficas
icono: table
grupo: Trabajar con tus datos
resumen: Preguntar por tus datos, seleccionar, calcular campos y hacer gráficas.
herramientas: sample_distinct_values, select_features, set_layer_filter, clear_layer_filter, extract_to_new_layer, field_statistics, select_by_location, count_features, query_features, summarize_by_field, measure_features, add_calculated_field, join_table, preview_join, add_csv_layer, open_attribute_table, clear_selection, invert_selection, zoom_to_selection, make_chart, edit_fields, add_points_from_table, find_empty_values, remove_duplicates, preview_sql, create_virtual_layer, list_db_connections, db_tables, preview_db_sql, create_query_layer, field_calculator, set_field_aliases, set_conditional_format, add_table_relation, pivot_table, create_empty_layer, dms_to_decimal
---
## Preguntar

- `¿Cuántas escuelas hay por tipo?`
- `¿Cuáles son los 5 municipios con más población?`
- `Estadísticas del campo POBTOT de los municipios`
- `Abre la tabla de los municipios`

## Seleccionar y filtrar

- `Selecciona los municipios con POBTOT mayor a 50000`
- `Filtra las escuelas donde tipo sea Primaria`
- `Quita el filtro de las escuelas`
- `Guarda lo seleccionado en una capa nueva`

También puedes usar las palabras que están en tus datos, sin decir el campo: si una capa de escuelas tiene «primaria» en su tabla, basta con **¿cuántas primarias hay?**, **selecciona las primarias con más de 200 alumnos** o **muestra solo las calles pavimentadas**. Owen lee esas palabras en tu computadora y no importan las mayúsculas ni los acentos. En capas muy grandes (más de 20,000 elementos) o conectadas a un servidor, di también el campo.

**Seleccionar** resalta. **Filtrar** esconde lo demás sin borrarlo. Si una capa parece incompleta, puede que tenga un filtro.

## Campos nuevos

- `Calcula la densidad de los municipios dividiendo POBTOT entre AREA_KM2`
- `Calcula el área de los municipios en hectáreas`

Owen distingue el campo **virtual**, que no toca tu archivo, del que se guarda en la capa. El plan dice cuál va a usar.

## Unir una tabla a un mapa

1. Abre la tabla desde **Conexiones › Excel y CSV**.
2. Abre **Conexiones › Revisar unión**, elige los dos campos con la clave y pulsa **Comparar claves**. Verás cuántos registros coinciden, repetidos y vacíos.
3. Si se ve bien, pulsa **Unir en el proyecto**.

> El error más común son las claves que empiezan con cero, como 01 o 009. Si Excel las convirtió en números, ya no coinciden. Guárdalas como texto.

## Tabla con coordenadas

- `Convierte D:/Datos/pozos.csv en puntos`

Si las coordenadas vienen en grados, minutos y segundos: `Convierte a grados decimales las coordenadas de la tabla pozos`.

## Limpiar

- `Busca valores vacíos en los municipios`
- `Quita los duplicados de las escuelas`

## Gráficas y resúmenes

- `Haz una gráfica de barras de las escuelas por tipo`
- `Haz una tabla dinámica de las escuelas con municipio en filas y tipo en columnas`
- `Resalta en amarillo las filas de los municipios cuya POBTOT sea mayor a 100000`

## SQL

En el modo **Consulta SQL** escribes la pregunta y Owen redacta la consulta. Puedes revisarla antes de usarla. Para bases PostGIS mira [Archivos y conexiones](17_archivos.md).
