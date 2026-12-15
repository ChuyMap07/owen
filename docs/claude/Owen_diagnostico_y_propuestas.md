# Owen 🦉 — diagnóstico, números y propuestas

Preparado el 14 de diciembre de 2026 · Complemento **2.27.0** · Modelo **v6**
Acompaña a `Owen_contexto_para_Claude.md` (contexto y reglas de trabajo). Este archivo dice **cómo está Owen, cuánto
mide y qué sigue**.

---

## 1. Owen en números

| Qué | Cuánto | Dónde |
|---|---|---|
| Herramientas que el modelo puede usar | **212** (136 editan, 52 leen, 23 sólo cambian la vista, 1 de código) | `owen/tools/*_tools.py` (31 archivos) |
| Archivos de reglas deterministas | **13** | `owen/providers/*_rules.py` + `rules.py` |
| Funciones de intención (cada «regla grande») | **64** | `def …_intent / _plan / _phrase` |
| Patrones de texto (expresiones regulares) en las reglas | **~670** | sobre todo `course_rules` (158), `workflow_rules` (97), `rules` (84), `data_rules` (70) |
| Líneas de las reglas | ~5,600 | las más grandes: `rules.py` 998, `course_rules.py` 903, `workflow_rules.py` 787, `translate_rules.py` 785 |
| Idiomas | **4** (es, en, pt, fr) | 2,778 frases traducidas por idioma en `owen/resources/i18n/` |
| Categorías del enrutador | 28 | `owen/core/router.py` |
| Código Python del complemento | ~43,400 líneas en 119 archivos | `owen/` |
| Tamaño del ZIP | 4.4 MB (15 MB descomprimido, con índices y datos) | `dist/owen-2.27.0.zip` |
| Plantillas de entrenamiento | 42 base + 21 extra + 6 de modos | `training/` |
| Preguntas del autoexamen | 107 | `owen/resources/autoexamen.jsonl` |
| Pruebas | 23 archivos en `pruebas/`; las de las fuentes nuevas suman ~350 casos | ver §6 |
| Versiones publicadas del complemento | de 2.16.0 a 2.27.0 sólo en diciembre de 2026 | `owen/metadata.txt` |
| Historial en GitHub | 77 commits | `ChuyMap07/owen` |

### Rendimiento del modelo (autoexamen)
| | v5 | v6 |
|---|---|---|
| Elige la herramienta correcta | 78.7 % | **90.7 %** |
| Pone bien los argumentos | 66.7 % | **78.7 %** |
| Lo aprendido antes (olvido) | 69.8 | 76 |
| Lo nuevo de la v6 | 61.1 | 83.3 |

---

## 2. Qué hace hoy

**Trabajo GIS por chat**
- Estilos, filtros, etiquetas, simbología temática, mapas de calor y símbolos proporcionales.
- Geoprocesos: buffer, recorte, unión, intersección, disolver; cualquier algoritmo de Processing.
- Consultas: contar, medir, estadísticas.
- Ráster: NDVI, pendiente, sombreado, curvas.
- Teledetección y GeoIA: clasificación, máscara de agua, cambios, modelos ONNX.
- Layouts completos: tamaño, guías, mapa, leyenda, escala, norte, cuadrícula, exportar.
- Mapas temáticos y atlas en un paso.
- Revisión de SRC (`crs_report`) y deshacer el último cambio (`undo_last_change`).
- Notas fijas del usuario, atajos y @capa en la caja de texto.
- Revisiones antes y después de cada paso: detiene grados mal usados y avisa de resultados vacíos.

**Fuentes de datos oficiales**

| Fuente | Qué baja | Índice en el mapa |
|---|---|---|
| INEGI | Cartas topográficas 1:50 000 por clave o por área | Sí, incluido |
| SMN-CONAGUA | Estaciones, normales, diarios | Estaciones como capa |
| Clima | Climogramas (imagen y Excel), Köppen-García explicado, mapas ráster de climas | — |
| SGM | Cartas geológico-mineras, vectorizadas del PDF | Sí, incluido |
| Colombia (IGAC) | Planchas 1:100 000 | Sí, 799 planchas, incluido |
| Brasil (IBGE) | Folhas BC250 | Sí, 563 folhas, incluido |
| Perú (IGN) | Hojas 1:100 000 | Sí, 500 hojas, incluido |
| Argentina (IGN) | Cartas 1:50 000 / 1:100 000 / 1:500 000 | Sí, 7,192 / 1,898 / 81, incluidos |

**Color:** paletas de Sanzo Wada (348 combinaciones y 159 colores).

---

## 3. Diagnóstico

### Lo que está muy bien
1. **El diseño híbrido.** Lo común lo resuelven reglas fijas: es exacto, rápido y no depende de que la IA adivine.
   El modelo sólo entra cuando la petición es nueva o rara.
2. **Datos oficiales reales.** Casi ningún asistente GIS descarga cartas de INEGI, SGM, SMN o de otros países por clave.
3. **Local y gratis.** Sin cuentas, sin claves y sin Internet después de instalar. Ideal para escuelas.
4. **Pensado para geógrafos:** Köppen-García explicado, cartas por clave, índices, climogramas y paletas.
5. **Mejora medible.** Cada modelo se compara con el anterior y se revisa si olvidó algo.
6. **Pruebas.** Cada función nueva trae su batería de pruebas, y hay pruebas con QGIS sin pantalla (`pruebas/qgis_local`).

### Lo que conviene cuidar
1. **Las reglas ya son muchas (~670 patrones en 13 archivos).**
   - Cada función nueva agrega patrones en 4 idiomas, y una regla nueva puede pisar a otra. Ya pasó: «24-k» se
     convertía en «24-que», y «descarga las cartas seleccionadas» podía ser de INEGI o de otro país.
   - Hoy el orden de prioridad está repartido en el código (`source_rules.download_intent` llama a clima, SMN, SGM,
     países e INEGI en ese orden).
   - Riesgo: un arreglo en un lado rompe otro sin que se note.
2. **Servidores lentos o caídos** (IGAC, IGN Perú). Ya se mitigó con los índices incluidos y los límites de espera,
   pero una descarga todavía puede tardar minutos o dejar temas sin bajar.
3. **El modelo de 1.7B** acierta la herramienta 9 de cada 10 veces, pero los argumentos sólo 8 de cada 10. Las
   peticiones largas o encadenadas son donde más falla.
4. **Pruebas de punta a punta en Windows.** Las descargas reales y la interfaz se prueban a mano en la computadora de
   Chuy. Así salieron los duplicados de Perú, el certificado del IGAC y la escritura lenta del GPKG: errores que sólo
   aparecen con servidores reales en Windows.
5. **Archivos de reglas muy grandes** (`rules.py`, `course_rules.py`: casi mil líneas cada uno). Cuesta saber dónde
   está cada cosa.

---

## 4. Propuestas

### A. Para la cartografía y la docencia (lo que más valor le da a Chuy)

| # | Propuesta | Qué haría | Ya existe | Esfuerzo |
|---|---|---|---|---|
| A1 | **Revisor cartográfico** | «Revisa mi mapa»: falta título, escala, norte, leyenda o fuente; SRC no apto para medir; colores difíciles de distinguir (incluido daltonismo); etiquetas encimadas; leyenda con nombres de campo en vez de texto. Devuelve una lista con lo que corrige solo. | Sólo `crs_report` | Medio |
| A2 | **Plantilla de mapa con norma** | Layout tipo INEGI con márgenes, cuadrícula UTM con coordenadas, escala gráfica y numérica, **mapa de ubicación** (recuadro), bloque de créditos con la fuente tomada del LEEME de la carta. | `thematic_maps` y `create_atlas` hacen lo básico | Medio |
| A3 | **Modo clase** | Owen explica cada paso que hace («hice un buffer de 500 m porque…») y al final da los pasos para hacerlo a mano en QGIS. | No | Bajo |
| A4 | **Prácticas para alumnos** | «Arma una práctica de pendientes con la carta F14B24»: baja los datos, deja el proyecto listo y escribe las instrucciones. | No | Medio |

### B. Más datos de México

| # | Fuente | Qué permitiría |
|---|---|---|
| B1 | **Marco Geoestadístico (INEGI)** | Estados, municipios, localidades y AGEB por nombre: «descarga los municipios de Tamaulipas» |
| B2 | **Continuo de Elevaciones Mexicano (CEM)** | El MDE por carta o área, listo para pendientes, curvas y los mapas de clima |
| B3 | **Censo 2020 por AGEB / localidad** | Unir población y viviendas a los polígonos para mapas temáticos |
| B4 | **Uso de suelo y vegetación (serie VII)** | Por carta 1:250 000 |
| B5 | **CONABIO** | Áreas naturales protegidas, regiones prioritarias y ecorregiones |

### C. Robustez y mantenimiento

| # | Propuesta | Por qué |
|---|---|---|
| C1 | **Tabla única de prioridades de reglas** | Un solo lugar que diga qué regla gana (clima > SMN > SGM > países > INEGI…), con una prueba que detecte choques entre reglas en los 4 idiomas |
| C2 | **Batería de 20 peticiones reales en su QGIS** | Un botón o comando que corra las peticiones típicas (descargar, cargar, índice, estilo, layout) y reporte qué falló, antes de cada entrega |
| C3 | **Aviso «Actualiza el complemento»** | Si el modelo pide una herramienta que esa versión no tiene |
| C4 | **Partir `rules.py` y `course_rules.py`** | Archivos más chicos por tema, más fáciles de revisar |
| C5 | **Paquetes de datos sin conexión** | Bajar de una vez «todo Tamaulipas» (cartas, estaciones, MDE) para clases sin Internet |

### D. Completar lo pendiente
1. **Entrenar la v7** con lo agregado desde la v6: paletas, `load_sgm_layers`, otros países, índices, descargar
   seleccionadas y peticiones encadenadas.
2. **Costa Rica (SNIT)**: buscar otra entrada a su servidor.
3. **Temas que no responden:** Perú (localidades, construcciones, vegetación) y Colombia (ríos del servicio 1:25 000).
4. **Otros países de la lista:** Bolivia, Chile, Ecuador, El Salvador, Guatemala, Nicaragua, Panamá, Paraguay,
   Uruguay y Venezuela.
5. **Publicar en el repositorio oficial de complementos de QGIS** (lo hace Chuy con su OSGeo ID).
6. **Geología MX**, el complemento hermano.
7. **Limpieza, con permiso:** `C:\Users\jesus\Downloads\owen_indices`, ZIP viejos en Descargas, y las carpetas de prueba
   `D:\Descargas\IGN_Peru`, `IGN_Argentina` e `IGAC_Colombia`.

---

## 5. Orden sugerido
1. **v7 del modelo.** Ya hay mucho material nuevo sin entrenar.
2. **C1 + C2** (prioridades de reglas y batería en su QGIS), antes de agregar más reglas.
3. **A1 Revisor cartográfico** y **A3 Modo clase**: mucho valor para sus clases, esfuerzo bajo o medio.
4. **B1 Marco Geoestadístico** y **B2 CEM**: los datos de México que más se piden.
5. **A2 Plantilla con norma.**
6. **Publicar en el repositorio de QGIS.**
7. Lo demás según lo que pidan sus alumnos y usuarios.

---

## 6. Pruebas actuales (correr antes de cada entrega)

Con `python3 pruebas/<nombre>.py`:

| Prueba | Casos |
|---|---|
| `paises_ml` | 52 |
| `conexiones_ml` | 52 |
| `descargas_ml` | 42 |
| `smn_ml` | 41 |
| `clima_ml` | 35 |
| `paletas_ml` | 34 |
| `sgm_ml` | 15 + |
| `notas_ml` | 16 |
| `plugin_ml` | 11 |
| `cov_ml` | 237 OK |
| `ml_t` | 83/84 (una falla vieja, conocida) |

Con `PYTHONPATH=.`:

| Prueba | Casos |
|---|---|
| `inegi_t` | 60 |
| `sgm_t` | 18 |
| `smn_t` | 18 |
| `clima_t` | 35 |

Con QGIS sin pantalla: `pruebas/qgis_local/` (`rs_t`, `ter2_t`, `wk_t`).

---

## 7. Una corrección a lo que dije en el chat
En el chat propuse «composiciones de impresión» y «deshacer» como cosas nuevas. Al revisar el código para este
archivo vi que **ya existen**:
- 22 herramientas de layout, más `thematic_maps` y `create_atlas`.
- `undo_last_change`, con atajo de teclado.

Por eso aquí aparecen como mejoras (A2) y no como cosas por hacer. Lo demás se mantiene.
