# Owen v12 · Complementos instalados

Abre **Explorar complementos** con el icono de tres recuadros y un signo más junto al globo de fuentes. Tras instalar o activar un complemento desde QGIS, pulsa **Actualizar lista**. El catálogo usa los complementos de Python que QGIS reconoce en ese momento. Puedes buscar por nombre, descripción, ruta de menú o nombre e identificador del algoritmo.

| Petición de ejemplo | Qué hace Owen |
| --- | --- |
| ¿Qué plugins tengo instalados? | Consulta el catálogo del perfil actual e indica cuáles están inactivos. |
| ¿Qué puede hacer el complemento QuickOSM? | Lee los metadatos y las opciones que pueda identificar en tu instalación. |
| Busca complementos para curvas | Filtra el catálogo local por esa palabra. Depende del idioma y de los nombres publicados por el complemento. |
| Usa el complemento Control de campo para ensayo:metros | Con el proveedor de prueba, propone abrir el formulario de ese algoritmo. Sustituye el nombre y el identificador por los de tu catálogo. |

**Processing.** El panel muestra los parámetros, abre el formulario nativo y deja la decisión de ejecutar en tus manos. El agente también puede consultar `describe_algorithm` y proponer un plan con `run_processing` cuando conoce los parámetros. Los algoritmos de terceros ejecutan código de sus autores. Revisa sus efectos y destinos antes de aceptar.

**Menús y barras.** El panel pide confirmación porque algunas acciones actúan inmediatamente. El chat presenta un paso de edición con `open_plugin_tool`. Owen vuelve a comprobar el complemento, la ruta y su estado. Las opciones con nombres repetidos necesitan un identificador o ruta única. En los formularios compatibles, puedes pedirle que lea los campos y te ayude a llenarlos. Revisa el resultado antes de aceptar.

La detección usa las acciones Qt identificables y los [proveedores registrados en Processing](https://docs.qgis.org/latest/en/docs/pyqgis_developer_cookbook/processing.html) que pueden asociarse al paquete o instancia del complemento. Un panel privado, una acción sin propietario identificable o un complemento nativo de C++ puede quedar fuera del catálogo. Owen no instala ni activa complementos al consultar la lista. No requiere descargar ejemplos ni entrenar el modelo para reconocer una instalación nueva.

La prueba `pruebas/qgis_local/complementos_v12_t.py` registra un proveedor de ensayo y ejecuta su conversión de kilómetros a metros. También verifica la apertura con un sustituto del formulario y una acción Qt con cancelación y confirmación.
