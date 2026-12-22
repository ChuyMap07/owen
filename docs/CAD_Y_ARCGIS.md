# Archivos de CAD y de ArcGIS Pro

Arrastra el archivo al chat o di su ruta: «abre D:/Planos/lotes.dwg», «¿qué trae D:/Datos/Municipio.gdb?».

## Planos de CAD

| Archivo | Cómo se abre |
|---|---|
| DXF (cualquier versión) | Directo. |
| DWG de AutoCAD 2000 | Directo. |
| DWG de AutoCAD 2004 a 2018 y posteriores | Con LibreDWG, un lector libre. En Windows, di «instala el lector de DWG» una sola vez. También se usa ODA File Converter si ya está instalado. |
| DGN V7 | Directo. |
| DGN V8 (MicroStation) | Sólo si ArcGIS Pro está instalado en el equipo. Si no, guárdalo como DXF en MicroStation. |

Owen separa líneas, polígonos, puntos, bloques y textos, y guarda una copia en `Descargas/CAD`. El plano original no cambia.

- «Ábrelo separado por capas»: una capa de QGIS por cada capa del dibujo.
- «Sólo la capa PREDIOS de lotes.dxf».
- «Convierte los contornos cerrados del plano en polígonos»: para predios y manzanas dibujados como línea.
- «El plano está en UTM 14N»: un DWG o DXF casi nunca dice su sistema de coordenadas. Owen lo deduce sólo si hay pruebas (cae sobre tus
  capas, o coincide con el del proyecto) y dice por qué. Si no, pregunta.

No pasan: cotas asociativas, tipos de línea complejos, objetos de Civil 3D, sólidos 3D ni las presentaciones (cajetín).

## ArcGIS Pro

| Archivo | Qué pasa |
|---|---|
| `.gdb` | Capas y tablas con sus grupos, dominios (el valor se lee con su nombre) y relaciones. En modo de sólo lectura; «pásala a GeoPackage» para editar. |
| `.lyrx` | La capa con su simbología y etiquetas. Guarda el estilo, no los datos: si no los encuentra, dice cuáles faltan. |
| `.mapx`, `.aprx` | Los mapas con sus grupos, orden, filtros, escalas y simbología. |
| `.mpkx`, `.lpkx`, `.ppkx` | Se extraen en `Descargas/ArcGIS` y se abren. |
| `.mdb` | Geodatabase personal: con el controlador de Access o con ArcGIS Pro instalado. |

«Aplica el estilo uso.lyrx a parcelas» pone la simbología de ArcGIS en una capa que ya tienes. Cuando algo no existe igual en QGIS, Owen lo
dice en la respuesta.

No se pueden leer: `.mxd` y `.lyr` de ArcMap (formato cerrado: ábrelos en ArcGIS Pro y guárdalos de nuevo), conexiones `.sde`, bibliotecas
`.style` y `.stylx`, `.vtpk` y `.mmpk`. Los diseños de impresión de un `.aprx` tampoco pasan: pide el mapa y Owen lo arma en QGIS.
