# Cómo controla Owen el acceso

Revisión de Owen 2.42.6. El complemento se ejecuta dentro de QGIS con los permisos de la sesión de escritorio. El chat local funciona sin cuenta, contraseña de Owen, OAuth, JWT, token de acceso ni renovación de sesión. Cada servicio externo tiene sus propias reglas.

## De la petición a QGIS

1. [El panel](../owen/ui/chat_dock.py) reúne la petición y el contexto. [settings.py](../owen/core/settings.py) guarda las preferencias bajo `owen/` en QgsSettings. Con `OFFICIAL_ONLY = True`, una selección antigua de Ollama se convierte a modo local. Existe también el modo de sólo reglas.
2. [HybridProvider.chat](../owen/providers/hybrid.py) intenta resolver la petición con reglas y el planificador. Si necesita el modelo, [LlamaCppProvider.chat](../owen/providers/llamacpp.py) arranca o reutiliza llama-server en un puerto local de `127.0.0.1`. Consulta `/health` y envía mensajes y esquema por HTTP a `/v1/chat/completions` sin cabecera Authorization. El puerto local limita el alcance de red. El servidor no comprueba la identidad de los procesos locales. `max_tokens` limita la longitud de la respuesta.
3. [Agent.on_model_output](../owen/core/agent.py) interpreta la respuesta JSON, expande recetas y comprueba los pasos. Por defecto ejecuta automáticamente lectura y visualización. Para otros riesgos solicita confirmación. La aprobación controla la acción propuesta, no otorga permisos sobre una base de datos.
4. [El registro de herramientas](../owen/tools/registry.py) valida los argumentos antes de ejecutar. [PostGIS](../owen/tools/work_tools.py) resuelve las conexiones guardadas mediante `QgsProviderRegistry`. La herramienta recibe el nombre de la conexión. Para las importaciones y el SQL de PostGIS se acepta la omisión sólo con una conexión. Si hay varias, se solicita una elección. El panel Datos y conexiones abre pgAdmin sin enviar parámetros ni contraseñas. El proveedor de QGIS se encarga del acceso.

## Qué se comunica y qué se guarda

| Operación | Acceso y datos |
| --- | --- |
| [Instalar y actualizar](../owen/installer/manager.py) | El catálogo y las descargas públicas no requieren credenciales del usuario. Los modelos con URL directa requieren SHA-256. Para el motor se comprueba el hash si la publicación lo incluye. El hash verifica el contenido descargado. |
| [Fuentes SIG](../owen/tools/ssn_tools.py) | Las consultas pueden enviar la zona, los filtros y las fechas. El catálogo oficial del SSN puede pedir un captcha en [QtWebEngine](../owen/ui/ssn_catalog.py). El perfil del navegador es local y persistente. |
| [Historial de fallos](../owen/core/feedback.py) | `fallos.jsonl` puede contener la consulta, el contexto y los mensajes originales sin los mensajes del sistema. Se guarda antes de filtrar el informe compartido. Evita escribir secretos en el chat y revisa las exportaciones manuales. |
| [Compartir informes](../owen/core/share.py) | Está desactivado al inicio. Al activarlo, Owen filtra datos, guarda la cola en `por_enviar.jsonl` y envía JSON por HTTPS. Un identificador aleatorio persistente de 12 caracteres agrupa informes. No acredita la identidad. Al desactivar el envío la cola permanece. El botón de prueba puede enviar un ejemplo sintético por separado. |
| [Recepción en Apps Script](../training/servidor_reportes/Codigo.gs) | La plantilla de `doPost` admite envíos sin credencial individual y valida tamaño, estructura y cuota diaria. Guarda informes en Drive y un resumen en Sheets. |
| [Descarga del autor](../training/importar_fallos.py) | El importador solicita una clave de descarga en una consola con entrada oculta, valida la dirección del despliegue y la envía en el cuerpo JSON de un POST HTTPS. La plantilla lee OWEN_REPORT_KEY de las propiedades del script. GET no sirve informes. |

## Migración de la descarga privada

Estas instrucciones corresponden a la plantilla de esta rama. La configuración del despliegue actual no se ha comprobado. No se han consultado informes privados.

1. El propietario configura un secreto nuevo y único en [las propiedades del script](https://developers.google.com/apps-script/guides/properties) con nombre OWEN_REPORT_KEY. Restringe los permisos de edición del proyecto. El complemento y sus usuarios no necesitan conocer esa clave.
2. Actualiza el código del servidor y publica una versión revisada de la aplicación web. Retira las implementaciones antiguas que permitan descarga por URL y cambia la clave anterior, que puede figurar en registros o historiales. [OWASP explica el riesgo](https://owasp.org/www-community/vulnerabilities/Information_exposure_through_query_strings_in_url).
3. Usa el importador de la misma rama y verifica que la URL es la de tu propia implementación. Ejecuta python training/importar_fallos.py descargar https://script.google.com/macros/s/ID_DEL_DESPLIEGUE/exec en una terminal privada. Introduce el secreto sólo cuando se solicite. Puedes añadir --desde AAAA-MM-DD.
4. Apps Script recibe [el cuerpo POST](https://developers.google.com/apps-script/guides/web) y responde mediante [ContentService](https://developers.google.com/apps-script/guides/content). El cliente acepta una redirección HTTPS al dominio de contenido de Google y hace una petición GET sin reenviar el secreto. No imprime esa dirección temporal. La respuesta debe ser JSONL válido. Si no se reciben informes, se conserva la copia existente.

El importador sigue usando un secreto compartido. No distingue usuarios ni emite tokens de acceso o renovación. Los archivos descargados pueden contener texto del usuario. Conserva las carpetas del autor en almacenamiento privado y revisa cada caso antes de incorporarlo al entrenamiento.

## Comprobación local

`python pruebas/privacidad_t.py` usa datos ficticios para verificar el filtrado, la cola, el consentimiento y los reintentos, sin QGIS ni conexión de red. El filtrado es una precaución adicional y no puede identificar todos los secretos escritos en lenguaje libre.
