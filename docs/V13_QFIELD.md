# Consultar a Owen desde el mapa de QField

Para tener el chat completo, el mapa y los layouts dentro de QField usa [Owen dentro de QField](QFIELD.md). Esta guía es de la versión anterior, que sólo prepara mensajes de Telegram.

Este complemento de proyecto prepara un mensaje en QField y abre un borrador en Telegram. Tú compruebas el destinatario y pulsas **Enviar**. La respuesta llega al mismo chat. Si sólo quieres escribir a Owen, basta con [Telegram y el control remoto](V13_TELEGRAM.md).

## Preparación

1. En el equipo donde está QGIS, vincula un chat privado de Telegram con Owen. Activa el control remoto al autorizarlo si quieres que el texto entre directamente al chat. Deja QGIS abierto en **Acciones**. Guarda el nombre público del bot, por ejemplo `@MiOwenBot`. El token queda en QGIS durante la conexión.
2. Usa QField con Qt 6 y Telegram en el teléfono. Abre una vez el chat con el bot para poder escribirle.
3. Copia [Owen.qml](../integraciones/qfield/Owen.qml) junto al proyecto y dale el mismo nombre base. Para `Visita.qgz` usa `Visita.qml`. Si ya existe un complemento de proyecto con ese nombre, conserva el original y prueba con una copia del proyecto en otra carpeta. Revisa el código antes de habilitar complementos de terceros.
4. Transfiere ambos archivos y el resto de datos del proyecto al teléfono. Si usas QFieldCloud incluye también el QML en la sincronización. Comprueba la instalación según la [guía de complementos de proyecto de QField](https://docs.qfield.org/how-to/advanced-how-tos/plugins/). Vuelve a abrir el proyecto y permite el complemento de confianza.

## Una consulta desde el terreno

- Pulsa **Owen** en la barra de complementos. Escribe el nombre público de tu bot. Nunca introduzcas tokens ni claves en QField.
- Elige **Capas** para preparar «Lista las capas» o escribe una petición en una sola línea. **Mi UTM** usa una lectura de posición para preparar `/utm`. Pulsa **Punto A**, desplázate con el cuadro abierto y pulsa **Punto B** para preparar `/distancia` en grados WGS84. Comprueba el estado y la precisión de la posición antes de utilizarla.
- **Guardar punto** prepara `/punto` con tu posición. Añade una nota al final y envíalo. Requiere el [control completo](CELULAR.md).
- **Mapa** prepara `/mapa` para solicitar la vista de QGIS por Telegram. Necesitas habilitar el permiso de imagen y tener únicamente capas locales compatibles visibles en el equipo de QGIS.
- Pulsa **Abrir borrador en Telegram**. Comprueba que es tu bot y que el texto corresponde a la petición. Si el cliente no rellena el borrador, vuelve a QField y copia el texto al chat privado. Las aprobaciones y los códigos de vinculación se escriben en Telegram.
- Al cerrar el cuadro se borra el texto y el primer punto. El nombre del bot permanece en memoria mientras se mantiene cargado el complemento.

## Alcance y privacidad

Owen trabaja en **el proyecto abierto en el equipo de QGIS**. El complemento no sincroniza los proyectos, las capas o las ediciones de QField. Si necesitas ver cambios en ambos equipos, sincroniza por el procedimiento que uses habitualmente. El control remoto de Telegram dura una hora. Sin él, el texto libre queda en la bandeja de revisión de QGIS.

Las lecturas de posición son puntuales. El borrador pasa por el sistema operativo al cliente registrado para los [enlaces de Telegram](https://core.telegram.org/api/links#public-username-links). Aunque todavía puedas cancelar el envío, evita incluir datos confidenciales. El complemento no consulta servidores, guarda credenciales ni envía mensajes por su cuenta.

La prueba de Qt 6 simula la interfaz y la posición siguiendo los [ejemplos de QField](https://github.com/opengisch/QField/blob/master/docs/snippets.md). Para validar en un dispositivo empieza con **Capas**. Comprueba la apertura del bot, el borrador, la entrega y el regreso de la respuesta antes de habilitar el GPS.
