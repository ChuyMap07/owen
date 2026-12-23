# Diagrama de pasos (2.70.0)

Un panel debajo del mapa donde cada paso que hace Owen es una caja conectada con las capas que usa y las que entrega. Es el equivalente del Modelador de QGIS, pero se arma solo mientras conversas y admite todo lo que hace Owen: descargas, estilos y mapas, además de geoprocesos.

## Uso

1. Escribe «abre el diagrama» o pulsa su botón, junto a Automatizar.
2. Pide algo a Owen. Las cajas aparecen punteadas con el plan y quedan firmes al ejecutarse.
3. Haz clic en una caja para cambiar sus datos y pulsa «Ejecutar cambios». Se repite esa caja y lo que usa su resultado.
4. «Agregar paso» busca entre las herramientas de Owen y los algoritmos de QGIS. Jala el punto de la derecha de una capa o caja hacia otra caja para conectarlas.
5. «Guardar» lo deja como procedimiento, para repetirlo con otras capas.

## Relación con el Modelador de QGIS

| | Diagrama de Owen | Modelador de QGIS |
|---|---|---|
| Cómo se arma | Solo, desde el chat, o a mano | A mano |
| Qué admite | Todas las herramientas de Owen y los algoritmos de QGIS | Algoritmos de QGIS |
| Qué se guarda | Procedimiento de Owen (`.owen.json`) | Modelo (`.model3`) |
| Repetir sólo lo que cambió | Sí | No |

«⋯ › Abrir en el Modelador de QGIS» convierte los geoprocesos ya ejecutados en un `.model3` y lo abre.

## Límites

- El diagrama se vacía al empezar una conversación nueva o al cerrar QGIS. Para conservarlo, guárdalo.
- Los pasos con código, SQL o que borran datos se ven, pero sólo se repiten desde el chat.
- Los modelos de QGIS (`.model3`) no se abren como diagrama; el paso es de Owen hacia el Modelador.
- Se ejecutan hasta 40 pasos de una vez.
