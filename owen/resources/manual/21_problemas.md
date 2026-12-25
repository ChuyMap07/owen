---
titulo: Si algo no funciona
icono: alert
grupo: Consultar
resumen: Los problemas más comunes y cómo resolverlos.
---
## Instalé una versión nueva y todo sigue igual

Cierra QGIS por completo y ábrelo de nuevo. La versión instalada aparece arriba a la izquierda en Configuración.

## El punto no está verde

Abre **Configuración › Modelo** y revisa si dice **Instalado**. Si no, pulsa **Instalar**. Mientras tanto Owen atiende las peticiones comunes con sus reglas.

## Tarda mucho en contestar

- Activa **General › Precargar modelo al iniciar QGIS**.
- Cierra programas que usen mucha memoria.
- Desde la 2.80.5, Owen cierra solo los motores que hayan quedado abiertos de sesiones anteriores (en Windows, el programa se llama **llama-server**).
- Usa frases parecidas a las de este manual: la mayoría se resuelve sin el modelo.

## QGIS marca un error al cerrarse

Hasta la 2.80.7 pasaba en Windows con las pestañas de mapas encendidas. Se corrigió en la 2.80.8: actualiza Owen y reinicia QGIS.

## No entendió lo que pedí

1. Escribe el nombre de la capa como aparece en el panel, o usa **@**.
2. Divide la petición en partes.
3. Revisa que el modo sea **Acciones**.
4. Empieza una **Nueva conversación** si venías hablando de otra cosa.

## Pedí una capa y no aparece

- `Haz zoom a la capa ríos` por si está fuera de la vista.
- Revisa si está oculta o debajo de otra.
- Revisa si está en otra pestaña de mapa.
- `Revisa el SRC del proyecto`

## Una descarga falla o se corta

Escribe `Reintenta`. Owen conserva lo que ya bajó. Si sigue igual, puede que el servidor de la institución esté caído: prueba más tarde.

## «No hay espacio en disco»

Algunas fuentes son grandes: el relieve nacional de INEGI pesa unos 9.5 GB. Cambia la carpeta a otro disco en **Configuración › Fuentes de datos › Cambiar carpeta**.

## No puede guardar o borrar un archivo

Casi siempre está abierto en otro programa, como Excel, o en otra ventana de QGIS. Ciérralo y escribe `Reintenta`.

## Salió mal

Escribe `Deshaz`. Si cerraste el proyecto sin guardar, al abrirlo otra vez estará como la última vez que lo guardaste.

## Dice que necesito actualizar el complemento

El modelo nuevo conoce una función que tu versión de Owen todavía no tiene. Instala la versión más reciente y reinicia QGIS.

## Avisar de un fallo

Pulsa el pulgar abajo en la respuesta y cuenta qué esperabas. Si activaste compartir fallos llega al autor. También puedes escribir en [la página del proyecto](https://github.com/ChuyMap07/owen/issues).
