# Usar Owen desde Telegram

Cada persona puede vincular su propio bot a un chat privado y una sesión de QGIS. Mantén QGIS abierto y el equipo conectado a Internet. Es opcional y no cambia el funcionamiento local de Owen. Para compartir ubicaciones fijas o reunir varios puntos en una capa consulta [WhatsApp en Owen](V13_WHATSAPP.md).

## Primera conexión

1. En Telegram, abre el [BotFather oficial](https://t.me/BotFather), envía `/newbot` y sigue los pasos de [Telegram](https://core.telegram.org/bots/tutorial). Usa un bot nuevo dedicado a Owen. No compartas el token ni lo envíes como mensaje al bot.
2. En el panel de Owen abre **Agente de proyecto → Conectar Telegram**. Pega el token en el campo oculto y pulsa **Conectar**. Se borra el campo al iniciar y se comprueba el nombre del bot.
3. Abre el chat privado con ese bot en tu teléfono. Pulsa Iniciar y envía el mensaje `/vincular` con el código que muestra QGIS. Tienes cinco minutos. El código es de un solo uso.
4. En QGIS acepta la solicitud sólo si tú acabas de mandar el código. Si no reconoces la solicitud pulsa **Desconectar**. La casilla de recuentos permite compartir dos cantidades sin nombres ni atributos.
5. Prueba `/ayuda`. Usa **Mantener conectado en segundo plano** si quieres trabajar con el mapa. Vuelve al menú del agente para abrir la bandeja. Cerrar la ventana de Telegram desconecta el bot.

## Qué puedes pedir

| Mensaje | Respuesta |
| --- | --- |
| `/estado` | Disponibilidad de Owen y cantidad de órdenes pendientes. |
| `/distancia 19 -99 20 -99` | Distancia geodésica en metros calculada con QGIS. Escribe latitud y longitud de cada punto en grados decimales. |
| `/capas` o `/seleccion` | Número de capas del proyecto o elementos seleccionados de la capa vectorial activa, si habilitaste recuentos. |
| `Prioriza sitios para una clínica` | La orden queda en la bandeja para revisión. También se acepta `/owen` seguido del texto. |
| `/cancelar` | Vacía todas las órdenes pendientes. No interrumpe operaciones ya enviadas al chat. |
| `/desconectar` | Cierra la conexión local y descarta la bandeja. |

**Órdenes libres.** Selecciona una orden, revisa el texto y pulsa **Enviar a Owen para procesar**. La confirmación abre el flujo normal del chat actual, con sus permisos y contexto. Los pasos que requieren confirmación siguen pidiéndola. Owen confirma la entrega al chat, sin reenviar al teléfono el resultado completo. Una orden de una línea admite hasta 800 caracteres y caduca a los 15 minutos. Caben diez órdenes.

## Privacidad y límites

Telegram procesa los mensajes del bot. Evita datos reservados, coordenadas sensibles o credenciales. Owen no usa grupos, mensajes reenviados ni archivos. No activa automáticamente herramientas, Python, SQL, exportaciones o ediciones a partir del texto remoto. Tras la aceptación local se aplican las mismas reglas de conversación y memoria que en el chat de escritorio.

La [API de bots](https://core.telegram.org/bots/api#getupdates) se consulta por HTTPS saliente. No se abre un puerto ni se configura un webhook. Si el bot tiene un webhook, Owen rechaza la conexión sin quitarlo. No uses el mismo bot en dos equipos. Los mensajes antiguos al iniciar, duplicados o con más de dos minutos de retraso se descartan. Revisa el reloj del equipo si no llegan.

El token se usa en memoria para las llamadas a Telegram. No se escribe en el proyecto ni en los ajustes. Cerrar la conexión detiene consultas nuevas y borra las órdenes locales. Una petición HTTP ya enviada puede tardar en terminar. Cambiar o cerrar el proyecto, guardarlo con otro nombre o descargar el complemento corta la conexión. La próxima sesión requiere volver a vincular. Si expusiste el token, revócalo con BotFather.
