---
titulo: Owen en el celular y en campo
icono: phone
grupo: Ir más lejos
resumen: Usar Owen desde QField o Telegram y capturar datos en campo.
herramientas: prepare_field_project, import_field_data, field_report, review_field_project
---
Tu computadora hace el trabajo y el teléfono es una ventana hacia ella. **La computadora debe estar encendida y con QGIS abierto.**

## Con QField

![Owen dentro de QField](img/qfield.png)

Es la forma recomendada: ves el mismo chat, el mapa y los layouts. Es gratis y sin cuentas.

Conectarlo, una sola vez:

1. Pon el teléfono y la computadora en la **misma red Wi-Fi**. En campo, conecta la laptop a la zona Wi-Fi del teléfono.
2. En QGIS pulsa **Conexiones › Conectar QField**. La primera vez pulsa **Permitir mi teléfono** y responde **Sí** a Windows; no hay que cambiar nada más.
3. En QField abre el menú lateral, toca **⋮** y entra a los complementos. Si no están ahí, ve a **Configuración › General** y baja hasta **Interfaz de usuario**. Toca **Instalar complemento desde URL** y luego el icono de código QR.
4. Escanea el código que muestra QGIS.
5. En las dos pantallas aparece un número. Si es el mismo, pulsa **Autorizar** en QGIS.

Después basta con abrir QGIS y tocar **Ver mi QGIS** en la pantalla de inicio de QField; no hace falta abrir un proyecto. Si estás en un mapa de QField, toca el búho de arriba a la derecha.

> Cuando actualices Owen en la computadora, el teléfono sigue con la versión que instalaste. Para actualizarlo pulsa **Conectar otro teléfono** y escanea el código otra vez.

Con el botón de ubicación guardas dónde estás en la capa **Puntos del teléfono**.

## Con Telegram

Sirve cuando no estás en la misma red. Abre **Conexiones › Conectar Telegram** y sigue los pasos: se crea un bot gratuito y se escanea un código. Puedes mandar texto, notas de voz, fotos y tu ubicación.

> Telegram sí recibe lo que escribes y los archivos que mandas. No lo uses con datos reservados.

**Conectar WhatsApp** existe para organizaciones que ya tienen una cuenta de empresa y un servidor. Para uso personal elige QField o Telegram.

## Lo que no se puede desde el teléfono

Ejecutar código, borrar datos o abrir ventanas sólo se acepta frente a QGIS.

## Capturar datos sin señal

1. `Prepara un proyecto de QField para levantar afloramientos`
2. `Revisa el proyecto antes de llevarlo a QField`
3. Copia la carpeta al teléfono y captura en QField.
4. Al volver: `Importa lo que capturé en QField de «D:/Campo/afloramientos»`
5. `Haz las fichas de campo en PDF de «D:/Campo/afloramientos»`

## Si no conecta

1. Comprueba que los dos equipos estén en la misma red. Las de hoteles, escuelas y oficinas suelen impedirlo.
2. Si la ventana de QField muestra **Deja entrar a tu teléfono**, pulsa el botón y responde **Sí** a Windows. El permiso es sólo para QGIS y para equipos conectados a tu misma red.
3. Si la computadora tiene varias redes, elige la del teléfono en **Red**; cada una sale con su nombre, por ejemplo **Wi-Fi**.
4. Si la computadora cambió de red, pulsa **Conectar otro teléfono** y escanea el código nuevo.
