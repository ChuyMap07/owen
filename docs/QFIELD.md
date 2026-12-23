# Owen dentro de QField

En el teléfono ves el mismo chat de QGIS, el mapa y los layouts. Lo que escribes en un lado aparece en el otro. Es gratis, sin cuentas y sin servidores ajenos: el teléfono habla directo con tu computadora.

## Conectarlo (una sola vez)

1. Conecta el teléfono y la computadora a la **misma red Wi-Fi**. En campo, conecta la laptop a la zona Wi-Fi del teléfono.
2. En QGIS abre Owen y pulsa **Conexiones** (el icono de enchufe) **→ Conectar QField**. La primera vez pulsa **Permitir mi teléfono** y responde **Sí** a Windows.
3. En QField abre el menú lateral, toca **⋮** y entra a los complementos (en algunas versiones están en **Configuración → General**, más abajo, en **Interfaz de usuario**). Toca **Instalar complemento desde URL** y luego el **icono de código QR**.
4. Escanea el código que muestra QGIS y permite el complemento Owen.
5. En las dos pantallas sale el mismo número. Pulsa **Autorizar** en QGIS.

Después basta con abrir QGIS y tocar **Ver mi QGIS** en la pantalla de inicio de QField. No hace falta abrir un proyecto; si ya estás en un mapa de QField, toca el búho de la barra. El complemento del teléfono se actualiza escaneando otra vez el código con **Conectar otro teléfono**.

## Qué puedes hacer

- **Chat.** Pide lo mismo que en QGIS. Para dictar usa el micrófono del teclado del teléfono. Los planes traen **Aceptar** y **Cancelar**, y puedes contestar en cualquiera de las dos pantallas. El botón ■ detiene lo que esté haciendo.
- **Mapa.** Se ve el lienzo de QGIS y se actualiza cuando cambia. Arrástralo o amplíalo con dos dedos sin mover el de la computadora. **Mi posición** lo centra donde estás y **Seguir a QGIS** vuelve a la vista de la computadora.
- **Layouts.** Elige uno para verlo, con todas sus páginas.
- **📍** guarda tu posición en la capa **Puntos del teléfono**, con lo que hayas escrito como nota.

## Límites

- La computadora debe estar encendida y con QGIS abierto. Marca **No suspender esta computadora** si vas a salir.
- Los dos equipos deben verse por la red. Las redes de hoteles, escuelas y oficinas suelen impedirlo.
- Para usarlo desde lejos instala [Tailscale](https://tailscale.com/pricing?plan=personal) en los dos equipos, que es gratis para uso personal no comercial, y conecta QField de nuevo con Tailscale encendido. También puedes usar [Telegram](CELULAR.md).
- Owen trabaja en el proyecto abierto en QGIS, no en el que tengas abierto en QField. No sincroniza proyectos.
- El mapa y los layouts llegan como imagen. Se ven, pero no se editan con el dedo: los cambios se piden en el chat.
- Lo que ejecuta código, borra datos o abre ventanas sólo se acepta frente a QGIS.

## Seguridad

- Sólo entra un teléfono que tú autorizaste. **Quitar** lo desconecta al momento.
- Los mensajes y las imágenes van cifrados y firmados con una clave propia de cada teléfono. En Windows se guarda cifrada con tu cuenta.
- El código QR vale 15 minutos y deja de servir al autorizar un teléfono.
- QGIS sólo contesta a direcciones de red privada. Sin teléfonos autorizados y con la ventana cerrada no queda nada escuchando.

## Si no conecta

1. Comprueba que los dos equipos estén en la misma red. Si la computadora tiene varias, elige otra en **Red**.
2. Si la ventana de QField muestra **Deja entrar a tu teléfono**, pulsa el botón y responde **Sí** a Windows. Se crea una regla del Firewall llamada «Owen - QField»: sólo para QGIS, sólo sus puertos (47811 a 47820) y sólo para equipos de tu misma red o de Tailscale. Vale también en redes públicas, por ejemplo la zona Wi-Fi del teléfono. Para quitarla, bórrala en «Firewall de Windows con seguridad avanzada».
3. Si el teléfono pide permiso para usar la red local, acéptalo.
4. Si cambió la dirección de la computadora y no la encuentra, pulsa **Conectar otro teléfono** y escanea el código nuevo.
5. Si QField sigue mostrando el enlace anterior, ciérralo por completo y vuelve a abrirlo.
