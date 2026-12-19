# Hojas topográficas de Mesoamérica

En **Fuentes de datos → Otros países** elige país, consulta el índice y selecciona una hoja. Puedes descargar sólo los ríos o las curvas. Owen envía la extensión de la hoja a la Red Mesoamericana de Gestión Integral de Riesgos (RMGIR). El recorte por polígono se hace en el equipo y se guarda en GeoPackage con un archivo de créditos.

## Costa Rica

El acceso al servidor de la guía del SNIT puede interrumpirse según la conexión. Para usar una descarga local del [IGN en el SNIT](https://www.snitcr.go.cr/) elige la capa vectorial **Guía Hojas 1:50mil** (`guia_hojas_50k`). Si llega en un archivo comprimido, extrae todos sus componentes.

1. Selecciona Costa Rica y pulsa **Importar guía 1:50 000**.
2. Abre la capa SHP, GeoJSON o GeoPackage con un único índice. Elige el campo con las claves completas. La guía debe incluir su sistema de referencia.
3. Selecciona una hoja del índice o pide «descarga la hoja 3345-I de Costa Rica» si aparece en tu guía. Se reutiliza el índice guardado en la carpeta de descargas.

Los [servicios de Costa Rica](https://rmgir.proyectomesoamerica.org/server/rest/services/RMGIR/Costa_Rica_Datos_B%C3%A1sicos_WGS1984/MapServer) ofrecen curvas índice e intermedias (6 y 7), además de ríos y quebradas (13). Revisa el campo de elevación y la fecha de la fuente. La escala de la guía identifica el corte de la hoja y no determina la precisión de los temas.

## Verificación

Con QGIS, ejecuta `pruebas/qgis_local/hojas_t.py` para validar la importación y el recorte con datos de prueba. Define `OWEN_REAL_SHEETS=cr` para consultar los tres servicios en una ventana pequeña cerca de San José. Esta comprobación usa un polígono sintético y evita redistribuir la guía oficial.

## Guatemala

«Muestra el índice de hojas de Guatemala» consulta la [cuadrícula publicada por el IGN](https://ign.gob.gt/geo-indice). Se omiten las celdas vecinas sin clave. La consulta comprobada devolvió 261 hojas con clave. Selecciona la hoja o pide «descarga la hoja 2059-I de Guatemala con sus curvas y ríos».

El corte sigue el índice 1:50 000 del IGN. Los [datos básicos de Guatemala de la RMGIR](https://rmgir.proyectomesoamerica.org/server/rest/services/RMGIR/Guatemala_Datos_B%C3%A1sicos_WGS1984/MapServer) ofrecen curvas 1:250 000 (8) y sólo ríos grandes (28). Aumentar el zoom no añade detalle. Las geometrías de los ríos pueden ser polígonos. Una hoja puede carecer de ríos grandes.

La prueba con servicios en vivo se activa con OWEN_REAL_SHEETS=gt en el mismo archivo de pruebas de QGIS. Consulta Ciudad de Guatemala, descarga ambos temas y comprueba que el GeoPackage contiene registros.
