# Usar Owen desde Telegram

Esta guía describe las dos modalidades limitadas. Para pedir desde el teléfono lo mismo que en el chat, recordar la conexión y recibir archivos, usa [Controlar Owen desde el celular](CELULAR.md).

Cada persona puede vincular su propio bot a un chat privado y una sesión de QGIS. Mantén QGIS abierto y el equipo conectado a Internet. Es opcional y no cambia el funcionamiento local de Owen. Para compartir ubicaciones fijas o reunir varios puntos en una capa consulta [WhatsApp en Owen](V13_WHATSAPP.md).

## Primera conexión

1. En Telegram, abre el [BotFather oficial](https://t.me/BotFather), envía `/newbot` y sigue los pasos de [Telegram](https://core.telegram.org/bots/tutorial). Usa un bot nuevo dedicado a Owen. No compartas el token ni lo envíes como mensaje al bot.
2. En el panel de Owen abre **Agente de proyecto → Otras conexiones → Conectar Telegram**. Pega el token en el campo oculto y pulsa **Conectar**. Se borra el campo al iniciar y se comprueba el nombre del bot.
3. Abre el chat privado con ese bot en tu teléfono. Puedes escanear el código QR o pulsar Iniciar y enviar el mensaje `/vincular` con el código que muestra QGIS. Tienes cinco minutos. El código es de un solo uso.
4. En QGIS acepta la solicitud sólo si tú acabas de mandar el código. Si no reconoces la solicitud pulsa **Desconectar**. Antes de aceptar elige entre la bandeja predeterminada y el control remoto de una hora.
5. Prueba `/ayuda`. Usa **Mantener conectado en segundo plano** si quieres trabajar con el mapa. Vuelve al menú del agente para abrir la bandeja. Cerrar la ventana de Telegram desconecta el bot.

## Escribir en Owen desde el móvil

En QGIS abre un proyecto de prueba, usa **Acciones**, termina los pasos pendientes y deja vacío el cuadro de texto. En el paso 4 marca **Control remoto durante una hora**. Este permiso permite compartir nombres de capas, recuentos y estadísticas. Las respuestas libres del modelo y las exportaciones se autorizan por separado. Elige una carpeta local de confianza si necesitas exportar. Pulsa **Autorizar este chat privado** y luego **Mantener conectado en segundo plano**.

Los mensajes de texto entran en la conversación actual de Owen, con su contexto y el proveedor configurado. El agente revisa el plan completo y aplica las reglas de control remoto incluso si el modelo propone ejecutar algo automáticamente. Los comandos de sesión como `/estado` se resuelven directamente.

| Escribe desde el teléfono | Resultado |
| --- | --- |
| Lista las capas | Recibes el total y hasta quince nombres. |
| Estadísticas del campo poblacion de Escuelas | Recibes cantidad, media, mínimo, máximo y suma si existe ese campo numérico. |
| Oculta la capa Escuelas | Recibes una propuesta. Pulsa **Aceptar**, **Modificar** o **Cancelar**. Sólo vale una vez durante dos minutos. |
| Crea un buffer de 500 metros alrededor de Escuelas | Owen pide confirmación antes de crear la capa de resultado. |
| Exporta la capa Escuelas a GeoPackage | Con carpeta autorizada y tras confirmar, guarda un archivo nuevo en el equipo de QGIS. Al teléfono llega sólo el nombre. |
| `/mapa` | Si activaste el permiso de imagen, recibes una vista del mapa con las capas locales visibles. |
| `/cancelar` | Vacía la bandeja, invalida la propuesta o solicita detener el trabajo remoto. Conserva los pasos ya completados. |

Usa los nombres de tu proyecto. Con el ejemplo de sitios puedes pedir «Estadísticas del campo poblacion de Alternativas». Si el chat está ocupado o tiene un borrador, la orden espera en la bandeja para revisión local. No se ejecuta al quedar libre. Revisa el estado con `/estado`. Mantén QGIS abierto. Si necesitas terminar antes, envía `/desconectar`.

### Elegir desde el teléfono

Lee la capa y los parámetros antes de pulsar **Aceptar**. **Modificar** descarta el plan anterior y pide una instrucción completa nueva. Por ejemplo, cambia «Crea un buffer de 500 metros alrededor de Escuelas» por «Crea un buffer de 200 metros alrededor de Escuelas». **Cancelar** descarta esa propuesta. Los botones viejos pueden seguir visibles, pero ya no se pueden usar. Si tu cliente no muestra los [botones de Telegram](https://core.telegram.org/bots/api#inlinekeyboardbutton), envía `/aprobar` con el código del mensaje o usa `/cancelar`.

### Qué autoriza la sesión

- **Consultas automáticas.** Inventario del proyecto, inspección, conteo sin filtro, búsqueda de texto en una capa concreta y estadísticas de un campo numérico. El teléfono recibe un resumen con datos previstos. Las filas y los detalles completos quedan en QGIS.
- **Confirmación en el teléfono.** Visibilidad, color, buffer de hasta 100 km y exportación completa nueva en GeoPackage o GeoJSON. La carpeta se elige en el escritorio. La propuesta se invalida si se detectan cambios en la capa o caduca el código. Los planes generados por el modelo admiten hasta cuatro pasos con un solo cambio al final.
- **Revisión en el escritorio.** Los demás planes se rechazan completos. Esto incluye eliminación, sobrescritura, descargas, SQL, Python, ejecución arbitraria de algoritmos, expresiones y control de otros complementos. Para esas tareas inicia una solicitud en el escritorio o vuelve a vincular con la bandeja predeterminada.

Salvo el inventario, usa capas vectoriales locales de hasta 250 000 entidades, sin filtros, edición, uniones ni campos calculados. Elige nombres únicos. Las respuestas libres son opcionales porque pueden incluir datos de la conversación o del proyecto. El filtrado de patrones sensibles no garantiza anonimato. Usa un proyecto y una conversación sin datos confidenciales. El control remoto dura una hora desde la autorización y requiere una nueva vinculación para continuar.

### Pedir varios pasos en un mensaje

Escribe hasta seis instrucciones en español separadas por punto y coma. Owen reconoce las secuencias en QGIS y comprueba todos los pasos antes de iniciar el primero. Prueba estas órdenes en un proyecto de ejemplo.

- «Inspecciona la capa Escuelas; calcula estadísticas del campo POBLACIÓN de Escuelas». Si el nombre de campo sólo difiere en tildes, espacios repetidos o mayúsculas, Owen usa la coincidencia única.
- «Crea un buffer de 0,5 km alrededor de Escuelas; pinta el resultado de rojo; cuenta el resultado; exporta el resultado a GeoPackage». Elige la carpeta al vincular. Revisa el plan completo y pulsa **Aceptar**.

Sólo se admite un buffer y una exportación, que debe ir al final. «El resultado» identifica exclusivamente la capa nueva de ese buffer. Puedes consultarla, pintarla o exportarla. Si algún paso es desconocido, reformula el mensaje completo. Si la ejecución se interrumpe, los pasos terminados se conservan. Consulta `/estado` durante la ejecución y revisa el recuento final antes de volver a pedir cambios.

### Recibir el mapa en el teléfono

Al vincular Telegram, activa **Control remoto** y luego **Permitir /mapa**. Este permiso es independiente del de texto y está desactivado por defecto. Envía `/mapa` después de que Owen termine una operación. La orden genera una imagen nueva en QGIS y la envía al mismo chat. Revisa previamente las capas y etiquetas. La imagen puede revelar ubicaciones y atributos visibles. No lo habilites si el proyecto tiene información sensible.

La vista se dibuja en segundo plano con la extensión del mapa principal y las capas visibles. La imagen JPEG se genera en memoria, con un máximo de 1200 píxeles por lado y 2 MB. Quedan fuera las ventanas del escritorio, los cuadros de diálogo y los paneles. Los elementos de interfaz superpuestos al lienzo pueden no aparecer. Telegram recibe la imagen mediante [sendPhoto](https://core.telegram.org/bots/api#sendphoto).

Se admiten de una a cuarenta capas locales compatibles. Si hay un mapa base web, ocúltalo antes de solicitar la vista. El permiso cubre peticiones de ese chat durante la sesión. Se permite una solicitud cada diez segundos. El dibujo caduca a los veinte segundos. `/cancelar` descarta un dibujo pendiente y `/desconectar` cierra la sesión. Una imagen ya enviada al servicio no se puede retirar mediante esas órdenes.

## Bandeja predeterminada

| Mensaje | Respuesta |
| --- | --- |
| `/estado` | Disponibilidad de Owen y cantidad de órdenes pendientes. |
| `/distancia 19 -99 20 -99` | Distancia geodésica en metros calculada con QGIS. Escribe latitud y longitud de cada punto en grados decimales. |
| `/utm 26.08 -98.29` | Zona y coordenadas UTM para un punto WGS84. |
| `/capas` o `/seleccion` | Número de capas del proyecto o elementos seleccionados de la capa vectorial activa, si habilitaste recuentos. |
| `Prioriza sitios para una clínica` | La orden queda en la bandeja para revisión. También se acepta `/owen` seguido del texto. |
| `/cancelar` | Vacía todas las órdenes pendientes. No interrumpe operaciones ya enviadas al chat. |
| `/desconectar` | Cierra la conexión local y descarta la bandeja. |

**Órdenes libres.** Selecciona una orden, revisa el texto y pulsa **Enviar a Owen para procesar**. La confirmación abre el flujo normal del chat actual, con sus permisos y contexto. Los pasos que requieren confirmación siguen pidiéndola. Owen confirma la entrega al chat, sin reenviar al teléfono el resultado completo. Una orden de una línea admite hasta 800 caracteres y caduca a los 15 minutos. Caben diez órdenes.

## Privacidad y límites

Telegram procesa los mensajes del bot. Evita datos reservados, coordenadas sensibles o credenciales. Owen no usa grupos, mensajes reenviados ni archivos entrantes. La bandeja predeterminada requiere aceptación local. En control remoto sólo se ejecutan las operaciones indicadas arriba. El texto entra en el historial de conversación de Owen. Los planes del turno remoto no se guardan como ejemplos de aprendizaje.

La [API de bots](https://core.telegram.org/bots/api#getupdates) se consulta por HTTPS saliente. No se abre un puerto ni se configura un webhook. Si el bot tiene un webhook, Owen rechaza la conexión sin quitarlo. No uses el mismo bot en dos equipos. Los mensajes antiguos al iniciar, duplicados o con más de dos minutos de retraso se descartan. Revisa el reloj del equipo si no llegan.

El token se usa en memoria para las llamadas a Telegram. No se escribe en el proyecto ni en los ajustes. Sólo se guarda, cifrado en Windows, si activas control completo y **Recordar este teléfono**. Cerrar la conexión detiene consultas nuevas y borra las órdenes locales. Una petición HTTP ya enviada puede tardar en terminar. Cambiar o cerrar el proyecto, guardarlo con otro nombre o descargar el complemento corta la conexión. La próxima sesión requiere volver a vincular. Si expusiste el token, revócalo con BotFather.
