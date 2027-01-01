# Pruebas de Owen

No forman parte del complemento: `scripts/package.py` no las mete en el ZIP. Todas se corren desde la raíz del repositorio.

## Reflectancia

Con PyQGIS y GDAL ejecuta `PYTHONPATH=. QT_QPA_PLATFORM=offscreen python3 pruebas/qgis_local/reflectancia_t.py`. Genera escenas temporales para comprobar diez índices, la equivalencia entre bandas separadas y VRT, QA_PIXEL, SCL y la mezcla de niveles. Incluye archivos Float32 renombrados con y sin escala y una estructura SAFE simulada con bandas de 10 m y máscara SCL de 20 m. También verifica que el lector descarte metadatos situados fuera del producto.

## Proximidad y filtros

- `pruebas/proximidad_t.py` revisa los planes de extracción, conteo y lista con varios campos y relaciones espaciales, las referencias entre pasos, la conversión a la API 2 y las aclaraciones ante capas o filtros ambiguos.
- `pruebas/seguimiento_espacial_t.py` comprueba cambios de distancia por capa y aclaraciones. Rechaza historiales incompletos, resultados fallidos y referencias ambiguas.
- `pruebas/zonas_t.py` distingue una capa, una zona identificada mediante un atributo y el conteo por cada polígono. Revisa homónimos, unidades de pendiente y la conexión del mapa imprimible con la última salida.
- `pruebas/equivalencia_t.py` verifica reformulaciones de texto en la evaluación de entrenamiento y en el autoexamen. Incluye respuestas incorrectas con cifras, unidades y lugares distintos.
- `pruebas/qgis_local/proximidad_t.py` usa Processing en un proyecto simulado en EPSG:32614. Verifica que el mismo conjunto de puntos resulte al invertir el orden de dos distancias y una zona. También cubre límites, nulos, áreas superpuestas, consultas vacías, cambios de distancia, confirmación y deshacer. Detiene un plan en el panel tras crear dos capas y comprueba que solo se ejecuten los dos pasos pendientes.
- En Windows, abre `Probar_Owen.cmd` desde la raíz. Para elegir una instalación concreta, define `OWEN_PYTHON_QGIS` con la ruta de `python-qgis.bat`. La opción `--auto` evita la pausa al terminar. El lanzador usa perfiles temporales y no requiere pesos.

## Cobertura de las pruebas

`python pruebas/cobertura_herramientas.py` compara el catálogo clásico, las diez primeras opciones y las firmas disponibles en el modo compacto. Usa las tablas de desarrollo en español de curso, prioridades y dos lotes de usuario. Deduplica por frase, contexto y primera herramienta esperada, y excluye los ejemplos sin una herramienta concreta del registro. Los valores de tokens son medianas estimadas. Ver [resultados y límites](../docs/validacion/README.md).

Con `python pruebas/cobertura_herramientas.py --autoexamen` se miden por separado las 105 peticiones del autoexamen que esperan herramientas. Conserva las repeticiones y usa las dos últimas intervenciones del usuario y el contexto del proyecto, sin pasar la respuesta esperada al selector.

`pruebas/medir_modelo_t.py` comprueba que el medidor arma peticiones para ambas API, registra la memoria cuando está disponible y compara el plan espacial sin arrancar un modelo. La [prueba con pesos locales](../docs/RENDIMIENTO.md) se ejecuta por separado.

La métrica de #27 se obtiene con `python pruebas/cobertura.py --csv rutas.csv`. Usa el proveedor híbrido
en modo Acciones con un modelo testigo que sólo registra si fue necesario. Cuenta una vez cada
combinación de idioma, frase y contexto de las tablas de casos, incluidas las negativas.
Las frases en tablas antiguas sin idioma se clasifican por su inicio. Se excluyen las comprobaciones
unitarias internas, las frases sueltas fuera de las tablas y los turnos que necesitan historial.
Que una regla tome la petición no prueba que el plan sea correcto ni que se ejecute en QGIS.

## 1. Baterías de reglas (sin QGIS, segundos)

Para correrlas todas y ver si alguna falló: `python3 scripts/correr_pruebas.py` (lo mismo corre GitHub Actions en cada PR).

Estas baterías comprueban qué frases resuelven las reglas sin pasar por el modelo.

| Script | Qué mide | Último resultado (2.15.2) |
| --- | --- | --- |
| `python3 pruebas/cov.py` | 80 frases del curso de Chuy (`bateria.py`, lista B). Cada una se resuelve por REGLA o se manda al MODELO. Las preguntas de concepto (lista Q) se marcan como curadas o no. | reglas 79, modelo 1 |
| `PYTHONPATH=. python3 pruebas/inegi_t.py` | Descargador de INEGI sin Internet (claves, elección del SHP más reciente, carpeta con la clave, LEEME, ZIP seguro) y sus reglas. | 52/52 |
| `python3 pruebas/descargas_ml.py` | «descarga las cartas …» en es/en/pt/fr por el camino completo (traducción + reglas). | 42/42 |
| `PYTHONPATH=. python3 pruebas/smn_t.py` | Fuente SMN sin Internet: claves de estación, tipos de datos, estados, catálogo KMZ, CSV de diarios, LEEME. | 18/18 |
| `python3 pruebas/smn_ml.py` | Estaciones del SMN en es/en/pt/fr por el camino completo; no confunde «estaciones de bomberos». | 41/41 |
| `PYTHONPATH=. python3 pruebas/clima_t.py` | Köppen-García: reproduce las 17 fórmulas publicadas de Bahía de Banderas y la estación 28001 real. | 35/35 |
| `python3 pruebas/clima_ml.py` | Climogramas y clima en es/en/pt/fr; «capa activa» no es «estaciones activas». | 35/35 |
| `python3 pruebas/cov_ml.py` | Las mismas tareas en en/pt/fr (`bateria_ml.py`). Revisa que la traducción y las reglas lleguen a la herramienta esperada. | OK 237, BAD 0 |
| `PYTHONPATH=. python3 pruebas/ml_t.py` | Reglas generales en tres traducciones. Un caso sin regla en español se omite. | OK 81, BAD 0 |
| `python3 pruebas/plugin_ml.py` | «Desde el complemento X, carga Y» en es/en/pt/fr con el menú de Índices INEGI simulado: cada frase debe llegar a `run_app_action` con la opción correcta. | 11/11 (2.15.3) |
| `python3 pruebas/notas_ml.py` | Notas que Owen recuerda en es/en/pt/fr: «recuerda que…» guarda el texto original; listar y borrar notas. | 16/16 (2.16.0) |
| `python3 pruebas/prioridades_ml.py` | Tabla única de prioridades (`owen/providers/priority.py`). Consulta TODAS las reglas por separado con 69 frases de frontera (clima/SMN/SGM/países/INEGI, «cartas seleccionadas» con y sin índice de otro país activo) y con las ~550 frases de las otras baterías, en es/en/pt/fr. Falla si gana otra regla, si aparece un choque que no está en `OVERLAPS`, si la traducción la hace otra fuente o si la corrección de faltas toca una clave (24-k, 9g, G14-C67…). Con `-v` imprime la tabla. | 187/187 (2.31.1, con recetas) |

| `python3 pruebas/generales_t.py` | Herramientas generales y recetas (2.31.0) sin QGIS: cada ruta apunta a una herramienta real, ida y vuelta viejo → general → viejo en 44 llamadas (y ejecutarlas llama a la vieja con lo mismo), grafías del selector («Brasil», «norte»), errores claros, las 7 recetas válidas, el autoexamen cuenta igual ambas formas y el prompt de API 1 (v7) no muestra ninguna general. | 293/293 (2.31.0) |
| `PYTHONPATH=. python3 pruebas/mexico_t.py` | Marco Geoestadístico y CEM sin Internet: estados por nombre, niveles, edición más reciente (salta agropecuario, cartas y ediciones sin estados), descarga simulada, índice del ZIP por rangos (guardado vs. comprimido), rectángulo de una carta. | 46/46 (2.30.0) |
| `python3 pruebas/diseno_ml.py` | Mapa con diseño (`design_map`) sin QGIS: contraste de los tres estilos, bloques sin encimarse en papel y pantalla, etiquetas de clases y reglas es/en/pt/fr. | 2.48.0 |
| `python3 pruebas/arte_ml.py` | Mapas dibujados como los de John Nelson sin QGIS: estilos, lugar resaltado, papel, planeta y barras por año en es/en/pt/fr, cambios a un layout y frases que hablan de otra cosa. | 2.74.0 |
| `pruebas/qgis_local/arte_t.py` | Los mismos mapas dibujados en QGIS (3.28 y 4.4) con un terreno inventado: nada en blanco, capas intactas, deshacer, guardar y volver a abrir, y aviso claro sin Internet. | 2.74.0 |
| `python3 pruebas/cad_arcgis_ml.py` | Archivos de CAD (DWG, DXF, DGN) y de ArcGIS Pro (.gdb, .lyrx, .aprx, paquetes) por el camino completo del chat en es/en/pt/fr, y sus lectores puros. En QGIS: `qgis_local/cad_arcgis_t.py`. | 2.57.0 |
| `python3 pruebas/mundo_v14_ml.py` | Buscador mundial: frases por el camino completo del chat en es/en/pt/fr, respuestas a «¿De qué zona?», catálogo, avisos, servicios por dirección y traducciones. En QGIS: `qgis_local/mundo_v14_t.py` (servidor local). | 142/142 (2.60.0) |
| `python3 pruebas/edita_layout_ml.py` | Cambios a un layout que ya existe, colores pastel y estilos nuevos (2.49.0), por el camino completo del chat en es/en/pt/fr. En QGIS: `qgis_local/edita_layout_t.py`. | 2.49.0 |
| `python3 pruebas/aprende_mapas_ml.py` | Paletas de Wada en mapas y layouts por el camino completo del chat, contraste de las 348 combinaciones y que el modelo reciba siempre la herramienta de mapas que necesita, con capas y palabras nuevas. En QGIS: `qgis_local/wada_t.py`. | 2.53.0 |
| `python3 pruebas/entrenamiento_mapas_t.py` | Preparación del entrenamiento de mapas sin GPU: cobertura, particiones sin preguntas repetidas y examen intacto. | 2.53.0 |
| `python3 pruebas/entrenamiento_v14_t.py` | Comprueba el punto de partida, el repaso, las dos respuestas al consultar parámetros, el informe por familia y la recuperación de v14. | 2.85.0 |
| `python3 pruebas/entrenamiento_v16_t.py` | Diversidad y separación de instrucciones, referencias entre pasos y recuperación simulada de una sesión A100 en T4. | 2.85.0 |
| `python3 pruebas/entrenamiento_ruta_t.py` | Continuidad de un único LoRA 1.7B de v15 a v19, repaso, consultas parecidas, planes, correcciones, casos de campo y evaluación por número de pasos. | 2.85.0 |
| `python3 pruebas/animacion_ml.py` | GIF y video en el tiempo (2.55.0): fechas, series, pasos, clases, frases en es/en/pt/fr y los ejemplos de entrenamiento. En QGIS: `qgis_local/animacion_t.py`. | 2.55.0 |
| `python3 pruebas/atlas_ml.py` | Mapas en serie, dashboards y exportar el atlas, por el camino completo del chat en es/en/pt/fr; frases vecinas y ejemplos de entrenamiento. En QGIS: `qgis_local/atlas_t.py`. | 2.56.0 |
| `python3 pruebas/norma_ml.py` | Mapa con norma (A2) sin QGIS: escala redonda, zona UTM, bloques de la hoja sin encimarse, créditos y reglas es/en/pt/fr. | 60/60 (2.32.0) |
| `python3 pruebas/frases_manual_ml.py` | Frases que Owen entendía mal, vistas al escribir el manual |
| `python3 pruebas/manual_ml.py` | El manual está completo (cada herramienta en un capítulo), al día con la versión y bien armado, y sus peticiones de ejemplo se entienden. `--ver` las muestra. En QGIS: `qgis_local/manual_t.py`. | 834/834 (2.69.0) |
| `python3 pruebas/practica_ml.py` | Prácticas para alumnos (A4) sin QGIS: temas, claves, pasos de datos, hoja HTML y reglas es/en/pt/fr. | 49/49 (2.33.0) |
| `python3 pruebas/censo_ml.py` | Censo de INEGI (B3) sin QGIS: variables, niveles, CVEGEO, lectura del ZIP, porcentajes y reglas es/en/pt/fr. | 69/69 (2.34.0) |
| `python3 pruebas/usv_ml.py` | Uso del suelo y vegetación (2.35.0) sin QGIS: series, cartas 1:250 000, campos USV/GRUPO y reglas es/en/pt/fr. | 61/61 (2.35.0) |
| `python3 pruebas/poblacion_ml.py` | Mapas de población de México (2.39.1): temas, variables del Censo, estados, escalas, tasa de crecimiento, pirámide, cortes divergentes y reglas es/en/pt/fr. | 85/85 (2.39.1) |
| `python3 pruebas/conabio_ml.py` | CONABIO (2.36.0) sin QGIS ni red: temas, versión más nueva de las ANP, URL del WFS, carpetas y reglas es/en/pt/fr. | 51/51 (2.36.0) |
| `python3 pruebas/sismos_ml.py` | Sismos del SSN (2.41.0) sin QGIS ni red: CSV del catálogo, RSS, sismos fuertes, EMSC, USGS, fechas/magnitud/profundidad en el texto, Gutenberg-Richter, perfil, rutas generales y reglas es/en/pt/fr. | 116/116 (2.41.0) |
| `python3 pruebas/laboratorio_ml.py` | Laboratorio de SIG 1 (2.42.0) sin QGIS: condiciones compuestas, campos por nombre, marcadores, escalas, relaciones, formato condicional, alias, calculadora, diagramas, tabla dinámica, DMS, kernel, reclasificar, poligonizar, mar territorial; casos que preguntan y frases que NO son del laboratorio. | 117/117 (2.42.0) |
| `python3 pruebas/actualizar_ml.py` | Aviso «Actualiza el complemento» (2.37.0): versiones, `min_plugin` del catálogo, herramienta nueva vs. error de dedo, agente y traducciones. | 26/26 (2.37.0) |
| `python3 pruebas/usuario_real_ml.py` | Frases de la prueba como usuario real del 18-dic-2026 con el contexto real de su proyecto (`ctx_usuario_real.py`): cada una fallaba o se iba al modelo. | 35/35 (2.42.6) |
| `python3 pruebas/revisor_ml.py` | Revisor cartográfico y modo clase sin QGIS: ΔE2000 y daltonismo, nombres de leyenda, fuentes por carpeta, informe, guía a mano y reglas en es/en/pt/fr. | 92/92 (2.29.0) |

`bateria.py` trae el contexto de proyecto simulado (`CTX`), que incluye mde, ríos, cuenca, localidades, municipios, Landsat 2015/2023, uso de suelo y otras capas. Si añades ejercicios nuevos del curso, agrégalos a `B` con la herramienta esperada y vuelve a correr las baterías. Ninguna debe empeorar.

## 2. Herramientas en QGIS real, en el contenedor

En cada PR se ejecuta `scripts/qgis_ci.py` con las imágenes de QGIS 3.28.15 y 4.0 en Docker.
Las pruebas usan el directorio temporal del contenedor, un perfil distinto por archivo y una red interna sin puertos publicados para la base de PostGIS desechable.
Los resultados se agrupan por archivo en Actions. El controlador detecta también errores impresos con código cero.

Para el procedimiento manual anterior se necesita QGIS 4.4 instalado en `/tmp/q44` (conda/micromamba), con el complemento copiado a `$OWEN_PLUGINS/owen`.

```bash
source pruebas/qgis_local/q44env.sh
export OWEN_PLUGINS=/tmp/qt44/plugins      # carpeta que contiene owen/
rm -f /tmp/allmsgs.txt
/tmp/q44/bin/python pruebas/qgis_local/ter2_t.py   # terreno e hidrología
/tmp/q44/bin/python pruebas/qgis_local/rs_t.py     # percepción remota y análisis (crea Landsat sintético)
/tmp/q44/bin/python pruebas/qgis_local/wk_t.py     # vectorial, datos, cartografía, atlas, lotes
/tmp/q44/bin/python pruebas/qgis_local/fuentes_t.py # Fuentes de datos: pestañas de INEGI y CONABIO (2.38.0)
/tmp/q44/bin/python pruebas/qgis_local/lab_t.py    # Laboratorio de SIG 1: 16 herramientas y recetas zonas_densidad/mar_territorial (2.42.0)
/tmp/q44/bin/python pruebas/qgis_local/poblacion_t.py # mapas de población: INEGI falso (ITER, DBF 2010, Marco, PxWeb), descargas una sola vez, variantes (2.39.1)
/tmp/q44/bin/python pruebas/qgis_local/red_t.py     # 12 descargas sin red: mensajes claros y rápidos (2.38.0)
```

Cada script crea datos sintéticos en `/tmp` y ejecuta las herramientas. Imprime `OK nombre mensaje` o el error, y guarda los mensajes en `/tmp/allmsgs.txt`.

Después se revisa que esos mensajes se traduzcan completos:

```bash
PYTHONPATH=. python3 pruebas/chk_tr.py en   # luego pt y fr
```

El script señala las frases que quedaron en español. Para corregirlas, agrega su plantilla en `scripts/tr_curso_N.py` y ejecuta `scripts/merge_tr.py`.

## 3. Batería real en el QGIS de Chuy (C2, desde 2.28.0)

`owen/core/bateria_real.py`: 20 peticiones típicas (INEGI, SMN/clima, SGM, Perú, Wada, etiquetas, zoom, layout y 2 de control)
por el camino del chat SIN modelo, ejecutando las herramientas con lo que ya está descargado en su carpeta. Nunca cambia capas
que ya estaban (se niega si un paso de riesgo «edit» las tocaría) y al final quita lo que agregó y regresa la vista.
Botón «Batería real» en Configuración › Mejorar el modelo, o por MCP (corre con QTimer; no bloquea la llamada):

```python
import owen.core.bateria_real as B; B.start(iface)        # luego: B.summary() y B.last_report
```

El informe se guarda en `<carpeta de datos de Owen>/bateria_real/`. Primeras corridas (2.28.0): encontró tres fallas reales
(capa «Curvas de nivel…» confundida con generar curvas; «feuille 24-k du Pérou» cargaba la hoja de Argentina; «pinta la capa
Curvas de nivel 24-k (Perú)» la volvía a cargar), ya corregidas.

## 4. Prueba final en el QGIS de Chuy (MCP `qgis4`)

Antes de cada entrega importante se prueba en su QGIS 4.0.2 (Windows) con las herramientas `qgis4__*`.

1. `qgis4__ping`. Si no responde, se le pide que instale el ZIP a mano y reinicie QGIS.
2. Instalar el ZIP nuevo con `qgis4__execute_code`:
   1. descargar el complemento;
   2. renombrar la carpeta a `owen_respaldo_anterior`;
   3. extraer el ZIP;
   4. purgar `owen.*` de `sys.modules`;
   5. cargar e iniciar;
   6. borrar el respaldo, o restaurarlo si algo falló.
3. Cargar sus datos de prueba: su `municipios.gpkg` y un MDE.
4. Mandar frases al chat de Owen desde el código, igual que si él las escribiera, y comprobar la capa o el mensaje que resulta. `qgis4__render_map` sirve para ver el mapa.
5. Al terminar, **borrar las capas y campos de prueba**. Antes de borrar nada de sus archivos, pedirle permiso.

Con 2.15.0 se verificó en su QGIS lo siguiente:

- Herramientas GRASS: depresiones, flujo y Strahler desde el MDE (orden máximo 4, bifurcación 2.73).
- Cuencas.
- Chat en los 4 idiomas: Gravelius (es), curva hipsométrica (en), cauce principal (pt) y zonas inundables (fr).
- Áreas, proximidad, pregunta de concepto en inglés y campos vacíos.

Al final se limpiaron 17 capas de prueba y el campo `area_ha`.

Las versiones 2.15.1 y 2.15.2 **no** se probaron en su QGIS, porque el MCP no respondía.

### Conversaciones encadenadas

`python pruebas/conversaciones_largas_ml.py` simula tres sesiones de diez turnos con resultados de herramientas
controlados. También repite una continuación con el historial de herramientas generales de la API 2.

### Sismos por país

`pruebas/sismos_ml.py` comprueba México y el USGS. En `qgis_local/sismos_mundo_t.py` el CSV es simulado y el contorno
se lee de QGIS. Por país se incluyen los epicentros en tierra y hasta 200 km mar adentro, sin la tierra de los países vecinos. Las zonas internacionales se expresan en UTC.

## 4. PostGIS (opcional)

`import_to_postgis` y `run_postgis_sql` se probaron contra PostgreSQL 16 + PostGIS 3.4 instalado en el contenedor: base `clase`, conexión de QGIS con usuario y contraseña guardados. Hay que recrearlo si se necesita.
| `python3 pruebas/sgm_t.py` | Fuente SGM sin Internet: claves, índice, ligas, productos, LEEME y descargas. | 18/18 |
| `python3 pruebas/sgm_ml.py` | Cartas geológicas del SGM en es/en/pt/fr; sin «geológica» sigue siendo INEGI. | 30/30 |

## Owen v11 · Memoria

| Prueba | Cobertura |
|---|---|
| `memoria_proyecto_t.py` | Aislamiento por archivo, reapertura, olvido y lectura de archivos dañados. |
| `python3 pruebas/motor_suelto_t.py` | El motor local se cierra aunque QGIS termine de golpe y no toca los de otro QGIS abierto. Lo de los procesos sólo corre en Windows (`OWEN_PYTHON` = el python3.exe de QGIS). | 6/6; en Windows 9/9 |
| `qgis_local/memoria_proyecto_t.py` | Proyectos reales, preferencias, datos sensibles y cambio de proyecto con chat abierto. |

### Planificación y correcciones de v11

- `planes_v11_t.py` comprueba aclaraciones, lista completa, validación previa y límite de reintentos.
- `qgis_local/planes_v11_t.py` comprueba en Processing la proyección y las áreas de dos buffers de 500 m.

### Reanudación de v11

- `reanudar_v11_t.py` cubre los límites de reanudación, la copia de pasos y los controles de riesgo.
- `qgis_local/reanudar_v11_t.py` simula una interrupción de lectura en el panel de QGIS y comprueba confirmación, cancelación, descarte y cambio de proyecto.

### Calidad de resultados de v11

- `calidad_v11_t.py` verifica los límites de la muestra, criterios según la unidad y petición explícita en cuatro idiomas.
- `qgis_local/calidad_v11_t.py` prueba geometrías vacías e inválidas, recuento, capas homónimas, NoData y la pausa de un lote en el panel.

### Mis automatizaciones de v11

- `automatizaciones_v11_t.py` valida el formato, los límites y los pasos de las cuatro plantillas.
- `qgis_local/automatizaciones_v11_t.py` comprueba la persistencia sin capas, cancelación, cambios de proyecto, nombres repetidos y ejecución en un proyecto temporal.

### Serie temporal de NDVI de v11

- `series_v11_t.py` prueba cronología, fechas inválidas, huecos y pendientes conocidas.
- `qgis_local/series_v11_t.py` compara GeoTIFF escalados, NoData y una rejilla desplazada en dos bloques.

### Mapa comparativo de v11

- `cartografia_v11_t.py` comprueba proporción, cobertura y validación de títulos.
- `qgis_local/cartografia_v11_t.py` renderiza un A3, compara escalas y extensiones y deshace un duplicado sin eliminar el original.

### Asistente SQL de PostGIS de v11

- `sql_v11_t.py` verifica tipos, identificadores y límites de las cuatro consultas.
- `qgis_local/sql_v11_t.py` verifica la interfaz, el cambio de catálogo y los errores sin mostrar la URI. En el contenedor PostGIS de GitHub también ejecuta los cuatro tipos de consulta.

### Pausas entre sesiones de v11

- `sesiones_v11_t.py` comprueba la lista de pasos y parámetros permitidos.
- `qgis_local/sesiones_v11_t.py` guarda y vuelve a abrir un .qgz, comprueba la numeración, cancela, ejecuta sólo lo pendiente y detecta un cambio en el archivo antes de confirmar.

### Práctica personalizada de v11

- `aprendizaje_v11_t.py` cubre los cinco temas, cuatro niveles, estado dañado y prioridades.
- `qgis_local/aprendizaje_v11_t.py` prueba números inválidos, puntuación, reapertura y borrado.

### Preparación del entrenamiento de v11

- `entrenamiento_v11_t.py` compila las celdas del cuaderno y genera un piloto sin GPU. Comprueba separación, aclaraciones, cobertura, colisiones de entrada y rechazo de un directorio ocupado.

### Comparación de versiones de v12

- `versiones_v12_t.py` verifica las seis categorías, límites, preguntas y recuentos en cuatro idiomas.
- `qgis_local/versiones_v12_t.py` compara puntos y tablas en memoria, con filtros, nulos y SRC distintos.
- `qgis_local/cambios_v12_t.py` prueba el panel, el filtrado, la confirmación, la revalidación, el mapa y deshacer.
- `entrenamiento_v12_t.py` comprueba el cuaderno, quince familias, el orden de las entradas y 23 preguntas reservadas.
- `desplazamientos_v12_t.py` y `qgis_local/desplazamientos_v12_t.py` comprueban umbrales, azimut, orden, cambios tras revisar, SRC, dibujo y deshacer.
- `geodatabase_v12_t.py` comprueba rutas. `qgis_local/geodatabase_v12_t.py` verifica lectura, comparación y copia si el GDAL de prueba puede crear geodatabases.
- `zonas_v12_t.py` valida contratos, coordenadas, fechas y chat. `qgis_local/zonas_v12_t.py` prueba selección, reproyección y guardado sin repetir la consulta.
- `complementos_v12_t.py` y `qgis_local/complementos_v12_t.py` cubren chat, ambigüedad, cambios de estado, menús, confirmación y un algoritmo registrado durante la sesión.

`python3 pruebas/varios_mapas_ml.py` revisa las órdenes de los mapas con pestañas. `pruebas/qgis_ventana/correr.sh <entorno>`
abre QGIS con ventana (Xvfb) y prueba las pestañas, los layouts incrustados, guardar y abrir proyectos y las herramientas.
- `sitios_v13_t.py` y `qgis_local/sitios_v13_t.py` verifican clasificación, empates, exclusiones, reproyección, preferencias, cambios de peso, intervalos de puesto, simbología, revisión y deshacer.
- `estudio_sitios_ml.py` (frases del estudio de ubicación en cuatro idiomas, preguntas, seguimientos, municipios, pesos y ejemplos de entrenamiento) y `qgis_local/estudio_v13_t.py` (INEGI y OpenStreetMap simulados: datos, cuentas, revisión, recuperación, zonas que se evitan, otro país y deshacer).
- `mensajes_v13_t.py` y `qgis_local/mensajes_v13_t.py` usan Telegram simulado para comprobar vinculación, rechazo de otros chats, caducidad, duplicados, cancelación, privacidad, revisión y desconexión.
- `whatsapp_v13_t.py` simula Meta y conecta el cliente con el puente WSGI en memoria. `qgis_local/whatsapp_v13_t.py` comprueba la bandeja, UTM, aprobación local, cancelación, paneles y creación reversible de un punto, sin enviar mensajes reales.
- También se comprueban ubicaciones fijas, descarte de dirección y nombre, coordenadas inválidas, duplicados y aprobación de varios puntos mientras llegan o se cancelan órdenes.
- `remoto_v13_t.py` y `qgis_local/remoto_v13_t.py` verifican el chat de Owen con Telegram simulado, permisos por sesión, resúmenes, aprobación de un solo uso, invalidación de propuestas, exportación local y rechazo de planes restringidos.
- `celular_t.py` y `qgis_local/celular_t.py` prueban el control completo con Telegram simulado: QR, teléfono recordado, reintentos, planes con Aceptar, cola, archivos, puntos y fotos, voz, ventanas que bloquean y reapertura de QGIS.
- `qfield_t.py` prueba el enlace con QField sin QGIS (cifrado, permiso, repeticiones, puerto). `qgis_local/qfield_t.py` lo prueba contra el chat de verdad y, si `OWEN_QML_PYTHON` apunta a un Python con PySide6, abre el complemento real de QField (`qfield_app.py`): permiso, chat, plan, mapa, layout y punto.
- Con PySide6, ejecuta `python pruebas/qfield_v13.py` para cargar el QML de QField en Qt 6 con una interfaz simulada. Comprueba los controles, el enlace, la posición y dos tamaños de pantalla. La prueba no abre Telegram ni sustituye una comprobación en un teléfono real.
- `qgis_local/mapa_v13_t.py` dibuja una capa real en memoria con QGIS y verifica permiso, tamaño, contenido de la imagen, caducidad de sesión y cancelación. `mensajes_v13_t.py` comprueba el envío multipart simulado.
- `botones_v13_t.py` cubre los botones de Telegram, remitentes, chats, bot de origen, duplicados y acuse de recibo. `qgis_local/remoto_v13_t.py` comprueba que las propuestas reemplazadas y canceladas no se ejecuten.
- `secuencias_v13_t.py` cubre las órdenes compuestas. `qgis_local/remoto_v13_t.py` comprueba la corrección de tildes, el rechazo previo del lote y una secuencia real de buffer, color, conteo y exportación.
- `informes_ml.py` y `qgis_local/informes_v15_t.py`: informes de la v15 (cifras contra medidas conocidas, Word y PDF, revisión de cifras tras un cambio, bitácora, textos recortados).
- `cambios_ml.py` y `qgis_local/cambios_v16_t.py`: cambios entre fechas de la v16 (escenas falsas con superficies conocidas, zonas dudosas, puntos de revisión y exactitud contra el ejemplo publicado de Olofsson).
- `qgis_ventana/un_owen.py`: un solo panel de Owen con layouts en pestaña, sobre qué trabaja y qué pasa al sacarlos a su ventana.
- `procedimientos_ml.py` y `qgis_local/procedimientos_v17_t.py`: procedimientos de la v17 (grabar, repetir con otras capas, archivos ajenos con código o rutas escondidas, frases, ventana).
- `objetos_ml.py` y `qgis_local/objetos_v18_t.py`: objetos reconocidos de la v18 (polígonos y confianza con un modelo falso, aciertos contra una referencia, revisión uno por uno, frases).
- `dia_a_dia_ml.py` y `qgis_local/dia_a_dia_t.py`: lo de todos los días sobre las capas del proyecto, de la 2.81.0 (valores de los datos, operaciones, cambiar un detalle de lo último, lo que cabe en el modelo; expresiones corregidas, rampa de altitud, deshacer). Con un proyecto y frases propias: NO usar las del examen.
- `diagrama_ml.py` y `qgis_local/diagrama_t.py`: diagrama de pasos de la 2.70.0 (se dibuja con el chat, cambiar y repetir, sustituir resultados, conectar con el ratón, guardar y abrir procedimientos, imagen y Modelador de QGIS).
- `cuencas_excel_ml.py` y `qgis_local/cuencas_excel_t.py`: geomorfología de cuencas en Excel de la 2.75.0 (fórmulas del libro, plantilla vacía, red de drenaje, frases en cuatro idiomas; cuencas simuladas de medidas conocidas y contorno en escalones).
- `qgis_ventana/botones.py`: todos los botones de la escena 3D, uno por uno, mirando su efecto (`OWEN_SOLO` = sólo algunas partes).
- `qgis_ventana/cierre.py`: abre y cierra un QGIS aparte con Owen (sin usarlo, con mapa + layout + escena, y apagándolo) y mira su código de salida. La falla de la 2.80.8 sólo se veía en Windows.
- `escena3d_ml.py`, `qgis_local/escena3d_t.py` y `qgis_ventana/escena.py`: escenas 3D de la 2.72.0 (frases en cuatro idiomas; GLB y STL completos, página web y versiones sin vista 3D; pestaña, paredes, terrazas, panel, guardar y reabrir con ventana real).
- `simbologia_ml.py`, `simbologia/` (más de 900 con pytest; las corre `qgis_local/simbologia_panel_t.py`), `qgis_local/simbologia_t.py`, `qgis_local/simbolos_mapa_t.py` (los mismos símbolos dentro de los mapas y la galería de ArcGIS Pro con un estilo inventado) y `qgis_ventana/simbologia.py`: Simbología avanzada de la 2.80.0 (frases en cuatro idiomas; efectos, relieves y .lyrx con deshacer; el 3D compartido; el botón, el panel junto al chat, encender y apagar).
- `trazo_ml.py` y `qgis_local/trazo_t.py`: carreteras y vías férreas de la 2.71.0 (valores contra las tablas del manual, trazos sobre terreno conocido medidos de nuevo, frases en cuatro idiomas; capas, DXF, memoria, sin red y deshacer).
- `examen_t.py`: el examen contra Opus (`examen/`) sigue completo y ninguna de sus frases está en el entrenamiento. El examen mismo se corre aparte y tarda de 1 a 2 horas.
