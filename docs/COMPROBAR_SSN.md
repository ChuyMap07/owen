# Comprobar la descarga del catálogo del SSN

La prueba en vivo requiere una persona en QGIS con QtWebEngine y acceso al catálogo del Servicio Sismológico Nacional. Si el navegador del complemento no está disponible, se puede comprobar la lectura de archivos locales por separado.

1. En una carpeta de descargas de prueba, solicita el catálogo oficial del SSN para un periodo corto con registros conocidos, por ejemplo del 18 al 21 de septiembre de 2017. Selecciona el proveedor SSN. Mantén los filtros que Owen muestra.
2. Resuelve personalmente la verificación del sitio. Comprueba que Owen indica que guardó el CSV y continúa con la capa de sismos.
3. Abre la carpeta `SSN_Sismos/catalogo_ssn`. Debe aparecer un archivo `SSNMX_catalogo_…csv` y a su lado el archivo `.csv.owen.json` con el periodo y los filtros. Las descargas incompletas y las páginas de error no se incorporan al catálogo.
4. Repite la petición con los mismos filtros y comprueba que Owen reutiliza el CSV. Comprueba también que la consulta de un intervalo mayor no trata el CSV como si cubriera todo el periodo.
5. Registra sólo la versión de QGIS, el sistema operativo, el periodo, el recuento y el resultado. No compartas cookies, capturas del captcha ni el perfil del navegador.

La prueba de escritorio `pruebas/qgis_local/ssn_descarga_t.py` simula las dos interfaces de descarga de Qt. Comprueba la ruta, la lectura, los filtros y la conservación de copias anteriores. La prueba de red con el captcha se documenta por separado.
