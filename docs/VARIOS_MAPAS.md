# Varios mapas con pestañas

Debajo del lienzo hay una pestaña por cada mapa y por cada layout del proyecto. Cada mapa tiene sus propias capas,
su vista y su sistema de referencia. Viene encendido; se apaga en **Configuración › General › Varios mapas con pestañas**.

## Con el ratón

1. El botón **+** crea un mapa.
2. Clic en una pestaña cambia de mapa. Doble clic le cambia el nombre. Se pueden arrastrar para ordenarlas.
3. Clic derecho en una pestaña: renombrar, duplicar, abrir al lado o en otra pantalla y cerrar la vista. Cerrar no borra el mapa.
4. Los layouts se abren en su pestaña, dentro de la misma ventana.

## Con el chat

- «¿qué mapas tengo?»
- «crea un mapa nuevo llamado Geología»
- «cámbiate al mapa Pendientes»
- «pon Geología y Pendientes lado a lado, con la misma escala»
- «pasa las fallas al mapa Geología», «copia los ríos al mapa Geología»
- «junta todos los mapas en una hoja»

Las peticiones sobre capas («pinta los ríos de azul») se aplican al mapa activo. Si la capa está en otro mapa, Owen dice en cuál.

## Si ya usabas Multimap Layout

Tus proyectos se abren igual, con los mismos mapas. No deben funcionar los dos a la vez: Owen avisa y ofrece el botón
**Usar el de Owen**, que apaga el complemento suelto sin borrarlo. Si apagas la función en Owen, puedes volver a activarlo.

## Un solo Owen

El panel de la derecha es el mismo en todas las pestañas y trabaja en la que estás viendo; arriba dice en cuál («Trabaja en:
Layout «Plano»»). A media petición no cambia de lugar. Un layout que se saca a su propia ventana (clic derecho en su
pestaña › **Mover Layout a pantalla**) lleva su propio Owen; un clic en su pestaña lo regresa.

## Límites

- QGIS sólo mantiene en memoria del proyecto las capas del mapa activo; otros complementos ven sólo esas.
- Las capas temporales no se guardan en el archivo del proyecto, como siempre en QGIS. Usa «haz permanentes las capas temporales».
- Hasta 9 mapas por hoja.
