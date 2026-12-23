# Diagrama de pasos (2.70.2)

Un panel debajo del mapa donde cada paso que hace Owen es una caja conectada con las capas que usa y las que entrega. Es el equivalente del Modelador de QGIS, pero se arma solo mientras conversas y admite todo lo que hace Owen: descargas, estilos y mapas, además de geoprocesos.

## Uso

1. Escribe «abre el diagrama» o pulsa su botón, junto a Automatizar. Los pasos se anotan aunque el panel esté cerrado: «haz un diagrama de lo que hiciste» enseña los que ya se hicieron.
2. Pide algo a Owen. Las cajas aparecen punteadas con el plan y quedan firmes al ejecutarse.
3. Haz clic en una caja para cambiar sus datos y pulsa «Ejecutar cambios». Se repite esa caja y lo que usa su resultado. En el chat, «ejecuta el diagrama» hace lo mismo que el botón y «ejecuta todo el diagrama» repite todo.
4. «Agregar paso» busca entre las herramientas de Owen y los algoritmos de QGIS. Jala el punto de la derecha de una capa o caja hacia otra caja para conectarlas.
5. «Guardar», o «guarda el diagrama como «X»» en el chat, lo deja con nombre para abrirlo en otro proyecto o con otras capas.

## Dónde se guarda

- **En el proyecto**: al guardar el proyecto de QGIS, el diagrama va dentro del archivo, con el lugar de cada caja, y vuelve al abrirlo. No lleva claves ni código. Como el archivo puede ser de otra persona, al abrirlo nada se ejecuta solo: la primera vez que se corre una caja, el chat enseña los pasos y espera a que se acepten.
- **Con nombre**: es un procedimiento de Owen (`.owen.json`) que conserva las franjas de color. Está en «Abrir» y en Automatizar › Mis procedimientos.

## Relación con el Modelador de QGIS

| | Diagrama de Owen | Modelador de QGIS |
|---|---|---|
| Cómo se arma | Solo, desde el chat, o a mano | A mano |
| Qué admite | Todas las herramientas de Owen y los algoritmos de QGIS | Algoritmos de QGIS |
| Qué se guarda | Procedimiento de Owen (`.owen.json`) | Modelo (`.model3`) |
| Repetir sólo lo que cambió | Sí | No |

«⋯ › Abrir en el Modelador de QGIS» convierte los geoprocesos ya ejecutados en un `.model3` y lo abre.

## Límites

- Si cierras el proyecto sin guardarlo, se pierden los cambios del diagrama. Una conversación nueva no lo borra.
- Los pasos con código, SQL o que borran datos se ven, pero sólo se repiten desde el chat.
- Los modelos de QGIS (`.model3`) no se abren como diagrama; el paso es de Owen hacia el Modelador.
- Se ejecutan hasta 40 pasos de una vez.
