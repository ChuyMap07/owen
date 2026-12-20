# Owen v11 · Revisión de resultados

**«Verifica el último resultado»** revisa la última capa creada por Owen que aún existe en el proyecto. **«Comprueba la capa activa»** revisa la seleccionada en QGIS. La herramienta `verify_result` es de lectura. También funciona con «Check the active layer», «Verifique o último resultado» y «Vérifie la couche active».

La tarjeta explica qué revisó Owen y qué requiere atención. La revisión sirve para detectar errores frecuentes. Una muestra sin incidencias todavía puede omitir defectos en otras entidades, bandas o zonas. Para un examen más amplio usa «revisa la calidad de los datos de parcelas» con el nombre de tu capa.

## Durante un plan

Los controles se activan al recibir los identificadores de salidas nuevas de buffer, centroides, reproyección, recorte, disolución, proximidad, corrección topológica, pendiente, orientación, sombreado y curvas de nivel. Se examinan como máximo cuatro salidas por paso. Una advertencia pausa el lote y conserva los resultados para revisarlos. Owen no corrige los datos ni vuelve a ejecutar el paso por su cuenta.

| Control | Qué se comprueba |
|---|---|
| Referencia espacial | Validez, SRC identificado, extensión finita y límites plausibles en coordenadas geográficas. En una reproyección se contrasta el destino solicitado cuando está disponible. |
| Geometría | Primeras 128 entidades del proveedor, sin solicitar atributos. Se cuentan vacías e inválidas. Las geometrías con más de 5000 coordenadas se señalan y se omite su validación topológica. |
| Recuento | En centroides, reproyección vectorial y buffer sin disolver se compara el recuento del origen con el de salida cuando ambos se conocen. Una diferencia requiere revisión. Recortar, agrupar o disolver puede cambiar el recuento. |
| Ráster | Muestra de la banda 1 sobre una cuadrícula de hasta 64 por 64 celdas. Se excluyen NoData y valores no finitos. El rango observado representa esa muestra. |
| Pendiente | En el paso de cálculo de pendiente se distingue la salida en grados, de 0 a 90, de la porcentual, que admite valores por encima de 100. La revisión manual de un ráster arbitrario no presupone sus unidades. |

En capas en memoria y archivos locales compatibles se puede muestrear el contenido. Se omite el muestreo de servicios, bases de datos externas, archivos virtuales y formatos no incluidos. Se informa del alcance parcial. La comparación con parámetros de entrada se hace durante la ejecución, cuando se conoce la operación original.

## Verificación sin modificar el proyecto de trabajo

En QGIS, la prueba `pruebas/qgis_local/calidad_v11_t.py` crea una capa con un polígono válido, uno cruzado y una entidad sin geometría, otra capa del mismo nombre con 140 puntos, una tabla y dos rásteres de prueba. Comprueba que una alerta impide ejecutar el paso siguiente y que el informe omite las rutas y los atributos. La prueba `planes_v11_t.py` también comprueba la salida de un buffer calculado en Processing.
