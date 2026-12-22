# WhatsApp en Owen v13

Desde tu teléfono puedes medir una distancia, convertir coordenadas o dejar listo un punto para que lo revises al volver a QGIS. Necesitas QGIS abierto y conectado. El administrador prepara una vez un número de WhatsApp Business en la plataforma de Meta y un puente HTTPS para un remitente autorizado. Puedes escribirle desde tu WhatsApp personal.

## Vincular el teléfono

1. Pide al administrador la dirección HTTPS del puente y su clave por un canal seguro. Comprueba el dominio antes de introducirla. Usa sólo un servidor de confianza. La clave da acceso al buzón. Nunca pegues las credenciales de Meta en Owen.
2. En **Owen → Agente de proyecto → Conectar WhatsApp**, introduce ambos datos y pulsa **Conectar**.
3. Comprueba los cuatro caracteres finales del remitente. Envía el texto `/vincular` con el código que aparece en pantalla al número de la empresa por chat directo. Tienes cinco minutos. Acepta en QGIS sólo si acabas de enviarlo. Los recuentos son opcionales y están desactivados por defecto.
4. Elige **Mantener conectado en segundo plano** para seguir usando el mapa. El menú indica las órdenes pendientes. Vuelve al mismo panel para revisar o descartar cada una. Cerrar la ventana, limpiar el proyecto o cambiar su nombre de archivo desconecta la sesión.

| Escribe en WhatsApp | Qué ocurre |
| --- | --- |
| `/ayuda` o `/estado` | Recibes la guía o el estado de Owen y el número de órdenes pendientes. |
| `/utm 26.08 -98.29` | Recibes zona, hemisferio, EPSG, este y norte en metros. Latitud desde −80 hasta menos de 84 grados. |
| `/distancia 19 -99 20 -99` | Obtienes la distancia geodésica en metros sobre WGS84. |
| `/capas` o `/seleccion` | Si das permiso, recibes el total de capas o la cantidad seleccionada en la capa vectorial activa. |
| `/punto 26.08 -98.29` | Tras revisar y confirmar, Owen añade una capa temporal WGS84. Deshacer la retira. Exporta la capa si quieres conservarla. |
| Compartir una ubicación fija en el chat | El puente la convierte en una propuesta de punto. Descarta el nombre, dirección y enlaces del mensaje. |
| `/sitios`, `/fuentes`, `/complementos` o `/comparar` | Tras confirmar, se abre el panel de priorización, fuentes, complementos o comparación de versiones. Elige los datos y las acciones en QGIS. |
| `/cancelar` o `/desconectar` | Vacía la bandeja o termina la sesión y descarta lo pendiente. |

Envía una orden por mensaje. Usa latitud primero y longitud después, en grados decimales WGS84 con punto. El oeste y el sur llevan signo negativo. Los comandos son los mismos en los cuatro idiomas. Cada orden pendiente caduca a los 15 minutos. La bandeja admite diez.

## Recoger varios puntos durante una visita

1. Tras vincular, abre el menú de adjuntos de WhatsApp, elige **Ubicación** y comparte un punto fijo. También puedes marcar un lugar en el mapa. Usa la función de [ubicación fija](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/location). Owen no hace seguimiento en vivo. Meta y el puente reciben la ubicación antes de la revisión. Usa sólo datos que puedas compartir.
2. Repite con otros puntos. Con dos o más pendientes aparece **Revisar puntos en una sola capa**. Puedes descartar uno por separado antes de revisar el conjunto. Las órdenes para abrir paneles siguen en la bandeja.
3. Comprueba la lista completa de coordenadas en QGIS. La aprobación cubre sólo los puntos que aparecen en la lista. Si uno caduca o se cancela mientras revisas, el lote queda sin ejecutar. Los puntos que lleguen durante la revisión esperan tu siguiente aprobación.
4. La capa temporal incluye `orden` según la recepción, `latitud` y `longitud`. Se usan hasta ocho decimales para las ubicaciones compartidas. La precisión depende de la medición del dispositivo. Deshacer quita el lote completo. Para conservarlo, exporta la capa desde QGIS.

Actualiza tanto el puente como el complemento para recibir ubicaciones compartidas. Si el servidor sólo reconoce texto, usa `/punto` mientras se actualiza.

## Preparar el puente

1. Configura una aplicación de Meta con [WhatsApp Cloud API](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages), una cuenta de empresa de WhatsApp (WABA) y un número registrado. Empieza con un número de prueba y un destinatario de prueba autorizado. Comprueba permisos, uso permitido y costes para tu organización antes de activarlo. Revisa las [condiciones de WhatsApp Business](https://www.whatsapp.com/legal/business-solution-terms/), en particular las restricciones para proveedores de IA y el uso de datos. Esta integración se limita a funciones GIS concretas y no supone autorización de Meta.
2. En el servidor, configura las variables de la tabla con un gestor de secretos o un archivo de entorno **fuera del repositorio**, legible sólo por el operador. Para los dos secretos propios, ejecuta dos veces `python -c "import secrets; print(secrets.token_urlsafe(32))"` y usa un valor diferente para cada uno.

| Variable | Valor |
| --- | --- |
| `WA_ACCOUNT_ID` | ID de la WABA. |
| `WA_PHONE_ID` | ID del número de la empresa registrado en Meta. |
| `WA_SENDER` | Un único operador. Copia el identificador exacto [BSUID](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids) de `from_user_id` o, cuando esté disponible, el número internacional en dígitos de `from`. Verifica la identidad por otro medio. |
| `META_APP_SECRET` | Secreto de la aplicación que firma las notificaciones de Meta. |
| `WA_ACCESS_TOKEN` | Token de acceso para el número con permiso `whatsapp_business_messaging`. Renueva los tokens temporales antes de que caduquen. |
| `WA_VERIFY_TOKEN` | Primer secreto aleatorio. Regístralo en la verificación del webhook de Meta. |
| `OWEN_BRIDGE_KEY` | Segundo secreto aleatorio. Es la única clave que se introduce en QGIS. |
| `WA_GRAPH_VERSION` | Opcional. El valor inicial es `v27.0`. Elige una versión compatible con tu aplicación. |

3. Desde la raíz de la rama, construye y ejecuta **una sola réplica**. El estado de sesión se mantiene en la memoria de un proceso.

```sh
docker build -t owen-whatsapp integraciones/whatsapp
docker run --rm --env-file /ruta/privada/owen.env -p 127.0.0.1:8080:8080 owen-whatsapp
```

4. En el mismo servidor, coloca un proxy inverso HTTPS con certificado válido delante de `127.0.0.1:8080`. Permite GET y POST en `/webhook` y POST en `/v1/open`, `/v1/poll`, `/v1/reply` y `/v1/close`. Restringe estas cuatro rutas a la red del operador cuando sea posible. Conserva el cuerpo original, `X-Hub-Signature-256` y `Authorization`. Limita el tráfico. Desactiva el registro de parámetros de URL, cabeceras y cuerpos, incluso en errores. La verificación de Meta lleva un secreto en la consulta. QGIS sólo hace conexiones salientes.
5. Registra `https://tu-dominio/webhook` y `WA_VERIFY_TOKEN` en [la configuración del webhook](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint). Suscribe la aplicación a la WABA y al campo [messages](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview). En Owen usa únicamente el origen `https://tu-dominio`. Verifica primero con `/estado` y una coordenada ficticia.

## Privacidad y diagnóstico

Meta y el servidor reciben los mensajes, incluidas las coordenadas. Evita ubicaciones sensibles. El puente comprueba la firma HMAC-SHA256 sobre los bytes originales y filtra cuenta, número y remitente. Descarta grupos, reenvíos, mensajes antiguos y duplicados. Conserva temporalmente identificadores de entrega y hasta 32 mensajes en memoria. Las respuestas van al remitente configurado y requieren una entrada reciente. El reinicio del servidor borra el buzón.

Owen conserva la clave en memoria durante la conexión. Las órdenes de WhatsApp quedan fuera del chat, del modelo y de los datos de entrenamiento. Se envían respuestas breves, sin nombres de capas, archivos, historial ni atributos. La vigencia en Owen es independiente de la conservación de mensajes por WhatsApp, los teléfonos y el proveedor de alojamiento.

- Si no aparece la solicitud, comprueba el remitente exacto, la hora de ambos equipos, el campo `messages` y la suscripción de la WABA. Vuelve a enviar un código nuevo desde un chat directo.
- Si otra instancia está conectada, ciérrala y espera hasta 45 segundos. Si falla la respuesta, revisa la vigencia del token, la versión de Graph y el número registrado. No se reintentan automáticamente los envíos dudosos.
- Si se pierde la clave, desconecta la sesión, cambia `OWEN_BRIDGE_KEY` en el servidor, reinicia el puente y vuelve a vincular. Rota también cualquier otro secreto expuesto. Nunca compartas archivos de entorno ni capturas del código de vinculación.
