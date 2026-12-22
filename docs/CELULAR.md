# Controlar Owen desde el celular por Telegram

La forma principal es [Owen dentro de QField](QFIELD.md), con el mismo chat, el mapa y los layouts. Telegram queda para cuando no estás en la misma red que tu computadora.

Le escribes a Owen por Telegram y él trabaja en el QGIS de tu computadora. Es gratis, no necesita servidor y sólo tu teléfono puede dar órdenes. La computadora debe estar encendida, con Internet y con QGIS abierto.

## Conectarlo la primera vez (unos cinco minutos)

1. En QGIS abre Owen y pulsa **Agente de proyecto → Otras conexiones → Conectar Telegram**.
2. Pulsa **Abrir BotFather en este equipo**. Es la cuenta oficial de Telegram para crear bots ([web.telegram.org](https://web.telegram.org) también sirve si no tienes Telegram instalado en la computadora).
3. Escríbele `/newbot`, ponle un nombre y un usuario que termine en `bot`. BotFather te contesta con un **token**, una clave larga.
4. Copia el token y pégalo en la ventana de Owen. No se lo mandes a nadie, tampoco a un chat de ayuda.
5. Owen muestra un **código QR**. Escanéalo con la cámara del teléfono y pulsa **Iniciar** en Telegram.
6. En QGIS marca **Control remoto** y luego **Control completo**. Se activan las demás casillas, desmarca las que no quieras.
7. Pulsa **Autorizar este chat privado**. Al teléfono llega la ayuda.

Si dejaste marcado **Recordar este teléfono**, no hay que repetirlo. Al abrir QGIS se conecta solo y te avisa en Telegram.

## Qué puedes pedir

| Desde el teléfono | Qué pasa |
| --- | --- |
| «Descarga la carta F14B24 y carga las curvas de nivel» | Lo mismo que en el chat de QGIS. Si algo cambia el proyecto, primero te enseña el plan con **Aceptar**, **Modificar** y **Cancelar**. También vale contestar «sí» o «no». |
| Una nota de voz | Owen la transcribe en tu computadora, te dice qué entendió y la atiende. Necesita el dictado activado en Configuración › Voz. |
| «Mándame el mapa» o `/mapa` | Una imagen de la vista actual de QGIS. |
| «Mándame el layout en PDF», «mándame el layout Pendientes en PNG» | El archivo. Al crear o cambiar un layout, la imagen llega sola. |
| «Mándame la capa Municipios en KML» | La capa como archivo. También en GeoPackage, GeoJSON, CSV o Excel. Hasta 50 MB. |
| `/proyectos` | Los proyectos recientes, para abrir uno con un toque. |
| `/deshacer` | Quita lo último que hizo Owen. |
| `/estado`, `/cancelar` | En qué va, o detenerlo. |

Si mandas otra orden mientras trabaja, queda en la fila y la hace al terminar. Si QGIS abre una ventana que espera respuesta, te avisa y te deja cerrarla.

## En campo

1. Comparte tu **ubicación** desde el menú de adjuntos (la fija, no la que se actualiza en vivo). Se guarda como punto en la capa **Puntos del teléfono**.
2. Manda una **foto** con su comentario. Se agrega a ese punto. También puedes mandar primero la foto. Las dos deben llegar con menos de 15 minutos de diferencia.
3. Para cambiar el texto del último punto escribe `/nota Pozo seco`.

Los puntos quedan en `Owen_telefono/puntos_telefono.gpkg`, dentro de tu carpeta de descargas, y las fotos en `Owen_telefono/fotos`. Son los mismos en todos tus proyectos. Una foto enviada **como archivo** conserva su GPS y se ubica sola. Sin señal, Telegram manda los mensajes cuando vuelve la conexión, pero Owen no ejecuta órdenes de hace más de dos minutos. Para levantar muchos datos sin señal usa QField.

## Seguridad

- **Sólo tu cuenta.** Owen guarda el número de tu cuenta de Telegram al autorizar y no contesta a nadie más, aunque encuentre el bot. Pon verificación en dos pasos en Telegram.
- **Nada cambia sin tu Aceptar.** Las consultas, los movimientos de la vista y las descargas de datos corren solas, igual que en el escritorio. El plan caduca en 10 minutos y cada botón sirve una vez.
- **Lo que no se puede desde lejos.** Ejecutar código o SQL, instalar programas, borrar campos o layouts, sobrescribir archivos, abrir direcciones de Internet escritas en la orden y usar ventanas de otros complementos.
- **El token** se guarda cifrado para tu usuario de Windows. En Linux y macOS queda en un archivo que sólo tu usuario puede leer. **Desconectar** o `/desconectar` lo borra. Si se expone, cámbialo en BotFather con `/revoke`.
- **Privacidad.** Telegram recibe lo que escribes, las respuestas, las imágenes, los archivos y las ubicaciones que mandas. No uses esta función con datos reservados.

Si prefieres algo más limitado, deja sin marcar **Control completo**. Hay una modalidad de una hora con pocas operaciones y otra en la que cada orden espera tu revisión en QGIS. Están en [Usar Owen desde Telegram](V13_TELEGRAM.md).

## Por qué Telegram y no WhatsApp o QField

| | Telegram | WhatsApp | QField |
| --- | --- | --- | --- |
| Costo | Gratis | Número de empresa en Meta y un servidor encendido | Gratis |
| Preparación | Un bot, cinco minutos | Cuenta de empresa, dominio y programa en un servidor | Copiar un archivo al proyecto |
| Botones, archivos y mapas | Sí | Limitado en Owen a consultas y puntos | No recibe respuestas |
| Condiciones | Permite bots | Desde el 15 de enero de 2026 Meta [prohíbe los asistentes generales de IA](https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform) en su plataforma de empresas | Sin restricción |

El puente de WhatsApp sigue disponible en **Agente de proyecto → Otras conexiones** para quien ya tenga la cuenta y el servidor ([guía](V13_WHATSAPP.md)). QField se queda para capturar datos sin señal, y su [botón Owen](V13_QFIELD.md) prepara el mensaje de Telegram con tu posición.

## Si algo falla

- **No contesta.** Comprueba que QGIS esté abierto, que la computadora no esté suspendida y que tenga Internet. Con **No dejar que el equipo se suspenda** marcado, la pantalla puede apagarse, pero cerrar la tapa de una laptop sí la suspende.
- **«Otro servicio utiliza este bot».** Tienes el mismo bot conectado en otro QGIS. Usa un bot por computadora.
- **Tarda.** Las órdenes comunes las resuelven las reglas en segundos. Si hace falta el modelo local puede tardar un par de minutos, y Telegram muestra «escribiendo…».
