# Owen 🦉: contexto del proyecto (léelo primero)

Owen es un complemento de QGIS (antes «Copiloto») con un asistente de IA **local y gratuito**: un chat que
ejecuta tareas GIS con herramientas tipadas de PyQGIS. Sin claves de API ni cuentas; después de la descarga
inicial funciona sin Internet. Autor: **Jesús Mora** (jesusmoralbino7@gmail.com). Licencia GPL v2+.

## Quién trabaja aquí
Este archivo es la **única fuente de contexto** para cualquier IA: `AGENTS.md` (Codex y otros) y `GEMINI.md` (Gemini)
sólo apuntan aquí. Si cambias el estado o las reglas del proyecto, cámbialos AQUÍ, no en esos dos.

- **Si trabajas para un colaborador** (no para Chuy): sigue `CONTRIBUTING.md`. Una tarea = un Issue = una rama = un PR
  contra `main`. No subas la versión de `owen/metadata.txt` ni generes ZIP: eso lo hace Chuy al unir. No toques
  `owen-modelos` ni publiques modelos. Al terminar, agrega tu línea al final de «Estado» (abajo) en el mismo PR.
- **Si trabajas para Chuy** (el dueño), lee también «El usuario».

## El usuario (Chuy, el dueño)
- Habla español; geógrafo y cartógrafo independiente (no da clases; «Laboratorio de SIG 1» es material de curso que
  tiene). No es programador: explicaciones claras, pasos numerados y archivos listos (ZIP del complemento, cuaderno de Colab).
- Usa **QGIS 4.x (Qt6) en Windows**. Entrena en Colab (T4 casi siempre; A100/G4 rara vez disponibles).
- Reglas: versión nueva en cada entrega; decirle que reinicie QGIS al instalar; borrar solo con su permiso.

## Repositorios
- `ChuyMap07/owen` (este, público): `owen/` = el complemento (lo que va en el ZIP), `training/` = entrenamiento,
  `docs/`, `branding/`, `scripts/package.py` (genera `dist/owen-X.Y.Z.zip` y `dist/owen-entrenamiento.zip`).
- `ChuyMap07/owen-modelos` (público): `catalog.json` que Owen consulta una vez al día; releases `modelo-v1`
  (GGUF), `modelos-ia` (9 ONNX; los de PUT Vision con su autorización) y `dependencias` (ruedas de Windows).
  La acción «Publicar respaldos» recrea las dos últimas verificando SHA-256 (`respaldos/*.sha256`).
- La sesión no puede crear releases ni cambiar ajustes de repositorios: eso lo hace el usuario en la web.

## Estado (noviembre de 2026)
- Complemento **2.16.0** (dic-2026): búho animado (`ui/mascot.py`, diseño propio de `owen.svg`), configuración con
  menú lateral (`ui/setup_dialog.py`), atajos (`ui/shortcuts.py`), notas fijas del usuario (`tools/notes_tools.py`,
  van al final del contexto), @capa en la caja de texto, zoom suave (`core/glide.py`, `with gliding(canvas):`),
  precalentado del modelo con caché en disco (`providers/llamacpp.py`). 2.16.1: revisiones de cada paso
  (`core/checks.py`: pre_check detiene grados/SRC mal asignado, post_check avisa resultados vacíos o nulos),
  capas ordenadas por relevancia si hay más de 30, iconos de línea (`ui/icons.py`). Ideas tomadas de AI Agent de TerraLab
  (GPL), pero su mascota, logo y nombre son marcas suyas: nunca copiarlos. Pruebas en `pruebas/` (ver su README).
- **2.17.0 Fuentes de datos** (dic-2026): `core/inegi.py` (busca la clave en el buscador de INEGI `busquedaMapas`, revisa
  la ficha `interna_v2/ficha/datos?upc=` y baja la edición más reciente con SHP; descomprime en `<carpeta>/<CLAVE>` con
  `LEEME_Owen.txt`), herramienta `download_inegi_charts` (`tools/source_tools.py`, red en otro hilo, la primera vez
  pregunta la carpeta: ajuste `download_dir`, el usuario eligió D:/Descargas), reglas `providers/source_rules.py`
  (+ `translate_rules._download_phrase`), ventana `ui/sources_dialog.py` (botón del globo) y página «Fuentes de datos»
  en Configuración, plantilla de entrenamiento `t_inegi` (course_inegi). Pruebas: `pruebas/inegi_t.py`,
  `pruebas/descargas_ml.py`. Índice 1:50k corregido (2,367 cartas) en `datos/indices/` para usarlo después.
  2.18.0: lo descargado se queda en la carpeta (sin casilla de cargar); `load_inegi_layers` (temas por sinónimos en
  `inegi.THEMES`, capas «<Tema> <CLAVE>» con campo virtual «carta», grupo «INEGI › tema»), `list_inegi_downloads`,
  línea «Cartas de INEGI descargadas…» en el contexto (`inegi.context_line`; también en `training/scenarios.py`),
  logo original de INEGI en `owen/resources/sources/inegi.svg` (sólo para identificar la fuente).
  2.19.0: índice 1:50k dentro del complemento (`owen/resources/indices/indice_50k_inegi.gpkg`, copia de `datos/indices`),
  `show_inegi_index` (cartas descargadas rellenas), `inegi_charts_for_area` y `download_inegi_charts(area=…)`
  (`codes_in_area`: selección o todas, ignora cartas que sólo comparten el borde); ventana Fuentes de datos no modal; el índice se copia a la carpeta de datos (un GPKG abierto en la carpeta del
  complemento la bloquea en Windows). 2.19.1: `_IndexWatch` (QFileSystemWatcher) repinta el índice al cambiar la carpeta;
  `inegi.downloaded` busca hasta 2 niveles y toma la clave del LEEME.
- **2.20.0 SMN-CONAGUA**: `core/smn.py` (KMZ semanal `…/estaciones-climatologicas/data/EstacionesClimatologicas.kmz`,
  datos por estación en `…/Normales_Climatologicas/{Diarios,Mensuales,Med-Extr,Normales9120…}`; SSL verificado funciona),
  `tools/smn_tools.py` (download_smn_stations, show_smn_stations, download_smn_data, smn_stations_for_area,
  list_smn_downloads; todo en `<descargas>/SMN_Estaciones`, una carpeta por estación, diarios también en CSV),
  `providers/smn_rules.py`, página SMN en `ui/sources_dialog.py` (logo `resources/sources/smn.png`, blanco, del KMZ),
  plantilla `t_smn` (course_smn). Pruebas `pruebas/smn_t.py` y `pruebas/smn_ml.py`. El usuario también tiene una copia
  manual en `C:\Users\jesus\Documents\SMN_Estaciones` (semana 50-2026).
- **2.21.0 Clima**: `core/climate.py` (lee normales del SMN; `classify` = Köppen-García con pasos explicados y nota de caso
  de frontera; criterios García 1964/2004 + INEGI 2021; formato INEGI p. ej. «(A)Ca(w0)(x')(e)w''»), `tools/climate_tools.py`
  (make_climograph con QPainter, estilos gaussen/clasico; classify_climate → explicación o capa GPKG
  `SMN_Estaciones/climas_koppen_garcia.gpkg`), `providers/climate_rules.py`, plantilla `t_climate`. Pruebas
  `pruebas/clima_t.py` (17 estaciones de Bahía de Banderas, Velázquez-Ruiz et al. 2012, + 28001 real) y `pruebas/clima_ml.py`.
  Plan acordado con el usuario: 1) climogramas, 2) García con explicación, 3) mapas — hechos en 2.22.0.
- **2.22.0 Excel y mapas raster**: `core/climate_excel.py` (openpyxl: hoja Climograma con barras + línea nativas, hoja
  Clima), `make_climograph(excel=True)`. `core/climate_raster.py` (`formula_only` = classify sin texto, `gauss`
  Nadaraya-Watson con `bandwidth` = 1.2 × mediana del vecino más cercano, `idw`, `lapse`, `build` con residuo a nivel del
  mar + γ·MDE; γ estándar −6.5 °C/km si <8 estaciones, r²<0.6 o fuera de −3…−9.8; `classify_cells` con caché).
  Herramienta `make_climate_maps(area, dem, cell_size, period)` en `tools/climate_tools.py` (`make_maps`: EPSG:6372,
  estaciones del área + margen, MDE con gdal.Warp o `_find_dem` por nombre, máscara RasterizeLayer, SieveFilter 0.4 %,
  Polygonize, ContourGenerateEx con LEVEL_INTERVAL, `_free_folder` quita capas que bloquean los archivos, grupo
  «Clima — <área> (<periodo>)», colores INEGI en `COLORS`, metodo.txt y leyenda_climas.csv en
  `SMN_Estaciones/mapas/<área>_<periodo>`). Reglas `climate_rules.map_intent`; traducciones `scripts/tr_curso_15.py`.
  Probado en su QGIS: centro de Tamaulipas (83 estaciones, 22 s) y zona de Michoacán con su CEM de 30 m.
- **2.23.0 SGM** (cartas geológico-mineras): `core/sgm.py` (índice dentro del complemento
  `resources/indices/sgm_cartas.json`: 2,400 cartas 1:50k + 122 1:250k con su ID, sacado del servicio
  `portal.sgm.gob.mx/arcgis/rest/services/CartasPDF/CartasDisponibles/MapServer` capas 0 y 2 —las de 1:250k venían en
  EPSG:6372 y se pasaron a grados—; PDF en `mapserver.sgm.gob.mx/Cartas_Online/geologia/<ID>_<CLAVE>_GM.pdf`; página de
  productos `www.sgm.gob.mx/CartasDisPDF/Descarga50?CLV50=<ID>&C250=0&edo=T` (1:250k: `?C250=<ID>`); el SGM pide
  encabezados de navegador o da 403; `own_products` quita los productos de otro estado que mete su página).
  `tools/sgm_tools.py`: download_sgm_charts (baja a `<descargas>/SGM_Cartas/<CLAVE>` y llama a import_map_pdf con
  `folder=` esa carpeta; capas renombradas «Contactos/Estructuras/Carta <CLAVE> (fondo)» en grupo «SGM · <CLAVE>»;
  máx. 10), show_sgm_index (GPKG `SGM_Cartas/indice_cartas_sgm.gpkg`, descargadas rellenas; si el área es el índice
  se usan sus cartas seleccionadas), sgm_charts_for_area, list_sgm_downloads; categoría «geologia» del router; reglas
  `providers/sgm_rules.py` (antes que INEGI: «carta geológica»/«SGM» + clave; sin «geológica» sigue siendo INEGI; una
  ruta .pdf sigue en import_map_pdf); página SGM en Fuentes de datos (logo `resources/sources/sgm.png`, tomado de la
  propia carta en PDF); plantilla `t_sgm` (course_sgm); traducciones `scripts/tr_curso_16.py`. import_map_pdf ganó
  `folder` y `labels` (los contactos llegan con etiquetas configuradas pero APAGADAS, pedido del usuario).
  Pruebas `pruebas/sgm_t.py` (sin Internet) y `pruebas/sgm_ml.py`. Probado en su QGIS: G14-C67 (2 min 15 s, 220
  polígonos, error 0.4 m) y G14-A61.
- **2.23.1 estética de Fuentes de datos** (idea de las «logo tiles» de TerraLab, código propio): `ui/logo_tile.py`
  (`logo_card(key, w, h, ratio)`: tarjeta clara redondeada, SVG como vector o PNG recortado a su tinta, dibujada con
  devicePixelRatio — la pantalla del usuario está al 150 %, por eso antes se veía borroso). Logos: `inegi.svg`,
  `smn.svg` (símbolo + «SMN» trazados con potrace del banner, color #235B4E, sin escudo ni CONAGUA), `sgm.png` (sólo el
  logotipo SGM, renderizado a 14× de la carta en PDF). `ui/sources_dialog.py`: `_head` (tarjeta 130×52 + título 17 px),
  menú lateral con logo 64×30 y selección en tinte, `CARD_QSS`/`DIALOG_QSS` (radio 12/8, botón `owenPrimary`).
- **2.24.0 rediseño de la interfaz** (especificación UI/UX que el usuario armó con Gemini Canvas): `ui/theme.py`
  (tokens DARK = los de la especificación, LIGHT equivalente; `tokens(widget)` según la luminosidad del tema de QGIS;
  `base_qss` con botones `class=primary|secondary|row|ghost`, casillas con check SVG `resources/ui/check_*.svg`,
  barras de desplazamiento; `dialog_qss`, `nav_qss`, `set_class`). `ui/icons.py`: trazo 1.75, modo Activo (hover) en
  otro color; nuevos thumbs_up/down, speaker, copy, check, clip, arrow_up, stop, chevrons, sparkle, help, code, table,
  alert, eye, wave, folder y `mode_icon`. `chat_view.style(t)` (STYLE se conserva), barra de acciones `actBtn` 26 px,
  `chat.on_empty` muestra/oculta las sugerencias `ChatDock.QUICK_PROMPTS` (una columna), `inputBox[focus=true]`.
  `_escape_tags` escapa «<» fuera del código antes del Markdown (un «<clave>» se comía el resto de la respuesta). Configuración: `_row_button`.
  Recargar el complemento en caliente cerró QGIS una vez (al descargar la versión vieja): para instalar, reemplazar la
  carpeta y reiniciar QGIS.
- **2.24.1 peticiones encadenadas y «la más reciente»** (fallos reales del usuario con F14B24): `inegi.layer_key` acepta la
  serie III 2018 (`curva_nivel50_l`), temas nuevos y `KEY_ALIASES` (carretera/calle→vialidad, `ALIAS_WORDS` para no
  mezclar), `downloaded()` con `time` y las líneas de contexto de INEGI/SMN/SGM terminan en «; la más reciente: X».
  `source_rules`: `_LATEST` (es/en/pt/fr), `_WANT`, `latest_in`, `strip_latest`; descarga + temas → 2 pasos
  [download_inegi_charts, load_inegi_layers]. `sgm_rules` y `climate_rules` usan la más reciente; `climate_rules._with_download`
  (descarga la estación y clasifica/climograma). Traducción en `translate_rules._download_phrase` y `climate_rules.to_spanish_phrase`.
  Pruebas `pruebas/conexiones_ml.py` (33) y serie III en `inegi_t.py`. Plantilla `t_connections` (course_inegi/sgm/smn) para v7.
- **2.24.2**: `rules.retry_plan` (`_RETRY` es/en/pt/fr) — «reintenta» devuelve los pasos del último plan desde el que falló;
  lo llama `hybrid.chat` al inicio (sin modelo; prefijo traducido «Lo intento de nuevo:», `scripts/tr_curso_18.py`).
  `source_rules.load_intent` sin clave usa la carta más reciente (todas sólo con `_ALL`: «de todas las cartas», «las cartas
  descargadas»…); si el nombre es una capa del proyecto, no es INEGI. Descargas: 4 intentos con espera 2-4-8 s.
  `conexiones_ml.py` (52, incluye reintentos).
- **2.24.3**: `source_tools.load_layers` mete las capas de INEGI sueltas arriba de la lista (`root.insertLayer`), sin grupos
  (pedido del usuario); duplicado = mismo nombre y misma fuente. SGM y clima siguen con su grupo.
- **2.25.0 paletas de Sanzo Wada**: `core/wada.py` (Python puro: `palettes()` 348, `colors()` 159 con `family` por L*C*h,
  `find(texto, size)` por número/familia/carácter/nombre en es-en-pt-fr, `pick(n, texto, pid)` completa con colores que
  Wada combina (vecinos, 3 saltos, primero la familia pedida), `ramp` en L*a*b*, `darker` para bordes, `CREDIT`).
  Datos `resources/palettes/wada_colores.json` (de mattdesl/dictionary-of-colour-combinations, MIT, sobre dblodorn/
  sanzo-wada, MIT) y `CREDITOS_WADA.md`; wada-sanzo-colors.com corrige algunos valores pero no tiene licencia: no se usó.
  `tools/palette_tools.py`: find_color_palettes (imagen de muestras) y apply_color_palette (categorizado, graduado,
  un color por capa: polígonos claros, líneas/puntos oscuros; field = categorizar). Reglas `providers/palette_rules.py`
  (sólo con Wada/Sanzo, «combinación/paleta N» o «paleta armónica…»; antes que el planificador) + traducción.
  Router «estilo». Pruebas `pruebas/paletas_ml.py` (33). Plantilla `t_wada` (course_palette) para v7. `scripts/tr_curso_19.py`.
- **2.25.1 load_sgm_layers**: abre capas de cartas del SGM ya vectorizadas desde `SGM_Cartas/<CLAVE>` (GPKG
  `unidades` → «Contactos <CLAVE>», `estructuras` → «Estructuras <CLAVE>», `*_carta.tif` → «Carta <CLAVE> (fondo)»),
  sueltas arriba (estructuras, contactos, fondo), sin duplicar; sin clave = la más reciente (`sgm.latest`), `all`.
  `sgm.parts_in`/`outputs`. Reglas `sgm_rules.load_layers_intent` (antes que sgm_intent; sin verbo de descarga;
  «(quiero) las fallas» sin verbo vale si hay cartas del SGM). Pruebas al final de `pruebas/sgm_ml.py` (15).
  Plantilla `t_sgm_layers`. `scripts/tr_curso_20.py`.
- **2.26.0 otros países por hoja** (pedido del usuario, 14-dic-2026): `core/countries.py` (Python puro; `COUNTRIES` con
  índice y temas por país, `find_sheet`, `fetch_layer` con paginación y, si el servidor falla, parte el rectángulo en 4
  hasta 2 niveles sin repetir; WFS sin startIndex en la 1.ª página porque capas sin PK no se dejan paginar; ArcGIS con
  `maxAllowableOffset` 0.00003 y página 500). Argentina IGN (WFS `wms.ign.gob.ar/geoserver/ows`, índices
  `ign:cartas_50000/100000/500000` campo `carac`), Brasil IBGE (WFS `geoservicos.ibge.gov.br`, BC250 2025; la folha se
  calcula de la nomenclatura con `brazil_bbox`, verificada contra el índice oficial; geoftp del IBGE NO responde desde
  México), Perú IGN (ArcGIS `idep.gob.pe/geoportal/rest/services/SERVICIOS_IGN`, `CEMPALME_PERÚ100K` campo `CODIGO`,
  temas 1:100k; servidor lento: curvas de una hoja andina ~2 min), Colombia IGAC (ArcGIS `mapas.igac.gov.co`,
  `carto100000grillaanterior` 6 capas campo `PLANCHA`; servidor muy lento, sin probar de punta a punta). Costa Rica
  (SNIT) rechazó la conexión: pendiente. `tools/country_tools.py`: download_country_sheets (GPKG por hoja en
  `<descargas>/IGN_Peru/24-k/24-k.gpkg`, capas `<tema>_<l|a|p>`, `owen_hoja.json`, LEEME), load_country_layers (sueltas,
  sin clave = la más reciente), list_country_downloads. Línea de contexto «Hojas descargadas de otros países…».
  Reglas `providers/country_rules.py` (país o institución, o folha de Brasil por su forma; cargar con «hoja/folha/
  plancha» si hay descargas; sin país «carga los ríos» sigue siendo INEGI). `understand.fix_words` ya no cambia «24-k»
  por «24-que». Página «Otros países» en Fuentes de datos (`_countries_page`, logo propio `resources/sources/paises.svg`).
  Pruebas `pruebas/paises_ml.py` (29). Plantilla `t_countries` (course_countries). `scripts/tr_curso_21.py`.
  Probado en su QGIS: Brasil SF-23-Y-C-IV (16 s), Argentina 3560-34-3, Perú 24-k (3.8 min; localidades/construcciones/
  vegetación de CULTURAL_100K y VEGETACION_100K nunca responden: tope `THEME_BUDGET` 180 s, 60 s tras un fallo),
  Colombia 245 (curvas 597; ríos del servicio 1:25k sin respuesta). Temas pedidos por nombre se vuelven a bajar
  (`_drop_theme` antes de escribir). IGAC no manda su intermedio: `resources/certs/sectigo_rsa_ov.pem` + `_ssl_context`.
- **2.27.0 índices de otros países**: `countries.fetch_index/load_index/index_cache/index_scales/scale_in/units`
  (caché GeoJSON en `<descargas>/Indices_paises/<folder>_<escala>.geojson`; Brasil = `resources/indices/
  brasil_folhas_250k.json`, 563 folhas que tocan Brasil según Natural Earth 1:10m vía world-atlas; Argentina 3 escalas;
  Colombia: las 6 capas = 6 orígenes (oesteinsular, oesteoeste, oeste, central, este, esteeste), juntas; si una falla →
  `PartialIndex`, se muestra y no se guarda; `bands` recorta cada plancha a la franja de 3° de su origen con `clip_to_band`, porque las
  del borde se enciman 0.01–0.08° con la zona vecina; caché con `owen_version` = `INDEX_VERSION` 2). `country_tools`: `show_country_index` (GPKG `indice_<folder>.gpkg`, capa
  `hojas_<n>`, propiedad `owen_country_index`=«pe|1:100 000», descargadas rellenas, `refresh_index` tras descargar),
  `download_country_sheets` sin claves usa las seleccionadas del índice. Reglas `_INDEX`, `_SEL`, `_ACTIVE_INDEX`
  (contexto «Capa activa: Índice de hojas — Perú…»). Botón «Ver el índice en el mapa». `scripts/tr_curso_22.py`.
  Pruebas en `paises_ml.py` (47). `_ssl_context` usa VERIFY_X509_PARTIAL_CHAIN (en Windows hay un «USERTrust RSA»
  cruzado que rompe la cadena del IGAC). Índice: una hoja grande cuenta como descargada si hay una más chica dentro.
  Probado: Perú 500 hojas (36-x viene repetida en el servicio), Argentina 1:100k 1898 cartas (151 s la 1.ª vez), Brasil 563,
  selección → descarga → rellena. Índices completos DENTRO del complemento: `resources/indices/paises/<folder>_<escala>.geojson`
  (`bundled_index`, primero que la caché y el servidor; Colombia 799 = GPKG 706 + zonas 5 y 0 por bbox; Argentina simplificada
  0.0007–0.003°). El IGAC tarda ~8 min por zona con where=1=1; por bbox fue más rápido.
  Escritura GPKG con `-gt 65536` (una transacción); `-skipfailures` hacía una por entidad: el índice de Argentina 1:50k
  tardaba 125 s y ahora 0.8 s (Colombia 0.3, Perú 0.2). En descargas `-skipfailures` sólo si la transacción falla. NO dejar `time.sleep` largos ni red en el hilo principal por MCP: se cae el servidor.
- **2.27.1 tabla única de prioridades (C1 del diagnóstico)**: `providers/priority.py` (`LEVELS` general › flujos › fuentes,
  `first(nivel, …)`, `matches` = todas las reglas que entienden una frase, `TRANSLATORS` en el mismo orden, `OVERLAPS` = choques
  aceptados con su porqué). `parse_intent`, `workflow_intent`, `download_intent` y `translate_rules._download_phrase` leen
  la tabla (antes eran cadenas «a or b or c»; la traducción ponía países antes que clima). Regla nueva = ponerla en su nivel y
  correr `pruebas/prioridades_ml.py` (frases de frontera + ~550 de las otras baterías; falla con choques no declarados o
  choques declarados que ya nadie prueba). Corregido: `smn_rules._OTHER` (estaciones de bomberos/servicio/metro… no son SMN),
  «argentine»/«colombie» en `countries`.
- **2.28.0 batería real (C2)**: `core/bateria_real.py` (`CASES` 20, `start(iface)` con QTimer, `summary()`, `last_report`,
  informe en `<data_dir>/bateria_real/`; marcadores `{inegi}` `{smn}` (estación con normales) `{sgm}` `{pais}` `{capa:X}`
  `{campo:X}`; no ejecuta pasos «edit» sobre capas previas; `_cleanup` quita capas/layouts nuevos). Botón en Configuración ›
  Mejorar el modelo (`run_battery`). Correrla en su QGIS después de instalar cada versión. Corregido: `_knowledge_intent`
  ignora la palabra del geoproceso si sólo está en el nombre de una capa vectorial; `country_rules` reconoce la clave de una
  hoja descargada sin país y la traducción conserva el país; su `bare` (sin verbo) exige que la frase EMPIECE con el tema.
- **2.29.0 revisor cartográfico (A1) y modo clase (A3)**: `core/map_review.py` (puro: ΔE2000, simulación de daltonismo
  Machado 2009, `palette_problems`, `ramp_problems`, `looks_like_field`/`pretty_name`, `guess_sources` por carpeta de
  descarga, `overlapping_pairs`, `report(lang)` ya traducido). `tools/review_tools.py`: `review_map` (read) y `fix_map`
  (edit, `scope` todo|layout|colores; agrega elementos con las herramientas de layout, Okabe-Ito, YlGnBu, PreventOverlap,
  nombres de leyenda con setAutoUpdateModel(False); todo en UN deshacer). No cambia el SRC (el mapa del layout se
  quedaría en blanco): sólo lo sugiere. `core/teach.py` (`TEACH` herramienta → por qué + pasos a mano con menús en
  español; `{campos}` se traducen con tr ANTES de rellenar; `LAST`/`remember`, `LANG`), `tools/teach_tools.py`
  (`set_class_mode`, `explain_last_steps`), ajuste `class_mode` (casilla en Configuración), `chat_view.add_lesson`,
  `chat_dock._class_explain/_class_guide`. Reglas `providers/review_rules.py` y `teach_rules.py` en el nivel «general»
  de `priority.py` (choque aceptado revisor > resto_flujos: «revisa el proyecto» sigue en analyze_project). Pruebas
  `pruebas/revisor_ml.py` (92) y 23 frases nuevas en `prioridades_ml.py`. Batería real: 5 casos nuevos (25).
  Plantilla `t_review` (course_review) para v7. `scripts/tr_curso_24.py`.
- **2.29.1**: `create_layout` usa `zoomToExtent` (con `setExtent` el mapa medía 257.6 mm en una hoja de 215.9);
  `review_tools._fit_page` mete en la hoja lo que se sale; `guess_sources` ignora el índice del SGM (crédito repetido).
  Batería real 25/25 en su QGIS con 2.29.0.
- **2.30.0 Marco Geoestadístico (B1) y CEM (B2)**: `core/marco.py` (Python puro; `STATES` 32 con sinónimos, `states_in`/
  `levels_in`; `latest()` busca «Marco Geoestadístico <año>» de año+1 a año−3 + «relacionados» de la ficha, ordena por año del
  título y fecha de publicación, salta agropecuario/cartas/DENUE y exige `multiarchivos` con ≥30 estados; hoy gana
  «Encuesta Intercensal 2025» (794551196649, sep-2026) sobre «MG 2025»; ZIP por estado `<upc>/<CVE>_<nombre>.zip` y
  `mg_integrado_*.zip` (00ent/00mun/00a/00l/00lpr, 248 MB); carpeta `INEGI_Marco_Geoestadistico/<MG_…>/<CVE>_<Estado>`;
  `_fetch` con reanudación por rangos). `tools/marco_tools.py`: download_marco_geo(states, levels, load) — capas «Municipios
  de Tamaulipas» sueltas arriba, sin relleno, SRC forzado a EPSG:6372 (el .prj de INEGI no lo reconoce QGIS) —,
  list_marco_downloads. `core/cem.py` + `tools/cem_tools.py`: el CEM 4.0 (794551151600, 15 m) es UN TIF de 7.6 GB
  COMPRIMIDO (deflate) dentro de un ZIP de 9.56 GB: no se puede leer por partes (`remote_source` lo detecta leyendo el
  índice del ZIP por rangos); se baja una vez a `INEGI_CEM/CEM_4/` (`.part` reanudable), se descomprime en `nacional/` y
  `download_cem(codes|area|state)` recorta con gdalwarp EN OTRO PROCESO (EPSG:6372, -tr 15 -tap, margen 300 m;
  rectángulo de la carta del GPKG del índice 1:50k leído con sqlite3; estado = extensión de su `ent` del Marco) a
  `recortes/CEM_<nombre>.tif` con LEEME, cargado con sombreado multidireccional. Reglas `providers/mexico_rules.py`
  (`cem_intent`, `marco_intent`, `to_spanish_phrase`) en el nivel «fuentes» después de «paises»; choque aceptado
  cem > inegi_descargar. NUNCA usar GDAL /vsizip//vsicurl/ sobre el ZIP del CEM desde QGIS: congeló y cerró QGIS (15-dic).
  Pruebas `pruebas/mexico_t.py` (46) y 34 frases en `prioridades_ml.py` (171). Batería real +5 (30). Plantilla `t_mexico`
  (course_mexico). v7: cuaderno listo (incremental desde v6-lora, `--new course_palette,course_review,course_countries,course_mexico,course_inegi,course_sgm,course_smn --replay 2.0 --min-per-template 12`: 1390 nuevos + 2910 de repaso de 90 plantillas). Su conexión: ~1.8 MB/s (Colima 30 MB en 15 s; CEM nacional ≈ 90 min).
- **2.30.1 conversación real del 15-dic** (fallos leídos del chat por MCP: `ChatDock.agent.messages`): `understand.fix_phrases`
  («curas de nivel», «por mascaro»), `rules.with_recent_codes` («de las 2/ambas» = claves de la petición anterior; «ahora de la
  G14D83» repite la última carga), `providers/selection_rules.py` en «general» (lo seleccionado → `extract_to_new_layer(only_selected)`,
  recortar con lo seleccionado → `clip_layer(where=seleccion)`, temporales → herramienta nueva `make_layers_permanent` en
  `layer_tools`: GPKG `capas_owen.gpkg` + GeoTIFF, `setDataSource` conserva nombre y estilo), `workflow_rules._narrow` (la capa con la
  clave de la frase) y «mapa de sombras» encadena hillshade, `hybrid._last_ask` + `understand.answered_choice` (contestar «curvas de
  nivel G14D83»/«la segunda» a «¿Con cuál capa…?» completa la petición anterior), `Agent._honest_answer` (no «Ejecuté…» tras PLAN
  RECHAZADO; sin «script» tras «Parámetros desconocidos»), interpolate ignora break_lines = la misma capa. Pruebas
  `pruebas/conversacion_ml.py` (27). `mexico_rules.marco_intent` cede con «complemento/plugin» (plugin_ml 11/11 otra vez).
- **2.31.0 herramientas generales y recetas** (recomendación «menos herramientas, más generales», 16-dic): `core/toolset.py`
  (puro; `GENERAL` = 8 generales con rutas selector → herramienta vieja + fijos + renombres: download_data, load_downloaded,
  show_data_index, list_downloads, data_for_area (`source`), set_style (`kind`), add_layout_item (`kind`), manage_layout
  (`action`); `expand` cambia general/receta por los pasos viejos ANTES de revisar/confirmar (Agent.expand, también en la
  batería real), `to_general`/`steps_to_general` lo inverso, `visible`/`map_category` para el enrutador, `rewrite_text`
  cambia nombres viejos en guías/contexto/resultados, `canonical` para el autoexamen). Las viejas siguen registradas y
  las reglas las usan. **API**: `settings.tool_api()` lee `"tool_api"` de la entrada del modelo en el catálogo (sin dato = 1):
  1 = v7, prompt IDÉNTICO a antes (verificado con las 80 frases del curso); 2 = generales (187 nombres en vez de 221).
  `tools/general_tools.py` (GeneralTool normaliza «Brasil», «norte»…; list_downloads sin fuente junta todas). Recetas:
  `core/recipes.py` + `resources/recetas/recetas.json` (7: pendientes_carta, sombreado_carta, mapa_base_carta,
  geologia_carta, clima_estacion, practica_alumnos, curvas_de_mde; marcadores {clave} {claves} {capa} {titulo}
  {intervalo}); herramientas run_recipe/list_recipes (ocultas en API 1); reglas `providers/recipe_rules.py` en «general»
  (sólo con la palabra receta; choque aceptado recetas > especiales), así funcionan ya con v7. Router: categoría
  «recetas» sólo en API 2. Entrenamiento v8: `generate_dataset.py --tool-api 2` (convierte pasos, historial, resultados;
  `extra_templates.act` pide describe_tools de la general), plantilla `t_recipes` (course_recipes, sólo API 2),
  `make_catalog_entry.py --tool-api 2`; ver training/README.md «v8». Pruebas `pruebas/generales_t.py` (293).
  `scripts/tr_curso_25.py`. Batería real +2 (recetas).
  2.31.1 (Chuy: «nadie dice usa la receta»): `recipe_rules.natural_plan` al FINAL de «flujos» (`recetas_naturales`; choque
  aceptado > especiales): pendientes/sombreado/mapa base + clave de INEGI, práctica para alumnos, curvas+sombreado de un MDE;
  cede con TIN/IDW/resolución/CEM y la geología se queda en sgm_rules. Traducción en `natural_to_spanish`. Prioridades 187.
- **2.32.0 mapa con norma (A2)**: `core/norma.py` (puro: `blocks` medidas de marco/mapa/bloque marginal horizontal a la
  derecha o vertical abajo, `nice_scale` 1-1.25-1.5-2-2.5-3-4-5-7.5, `utm_zone`, `geo_interval`, `bar_segment`, `inset_extent`,
  `credits_lines` es/en/pt/fr). `tools/normed_layout_tools.py`: `create_normed_layout(title, layer, size, orientation, scale,
  author, source, subtitle, inset)` — mapa en UTM si el proyecto está en grados/3857, cuadrícula UTM (líneas, coordenadas dentro)
  + EPSG:4326 (cebra, grados-minutos fuera), ubicación con `world_map.gpkg` de QGIS (capas ocultas del panel con propiedad
  `owen_ubicacion`, país que contiene el centro), escala numérica por expresión `item_variables('Mapa')`, fuente con
  `map_review.guess_sources`; un deshacer quita layout y capas. Reglas `providers/layout_rules.py` (nivel general «norma»
  después de «clase»; extrae título, capa, escala, hoja, orientación, autor). Pruebas `pruebas/norma_ml.py` (60) y
  `pruebas/qgis_local/norma_t.py` (QGIS en el contenedor: el revisor lo aprueba). Plantilla `t_normed` (course_norm).
  Batería real +1. `scripts/tr_curso_26.py`.
- **2.33.0 prácticas para alumnos (A4)**: `core/practice.py` (puro: `TOPICS` pendientes/relieve/cuenca/lectura (INEGI),
  geologia (SGM), clima (SMN) con objetivo, conceptos, actividades con menús, preguntas; `topic_of`, `codes_for`, `data_steps`
  = sólo bajar/cargar, `sheet`, `to_html`, rúbrica 100). `tools/practice_tools.py`: `write_practice_sheet(topic, codes, title,
  author, course)` → `<descargas>/Practicas/<slug>/practica.html` + `.pdf` (QTextDocument + QPdfWriter, carta). Reglas
  `providers/practice_rules.py` (nivel general «practica» después de «norma»; choques aceptados > recetas_naturales y
  especiales; sin clave → ask_info; sin tema → la receta practica_alumnos, que ahora usa create_normed_layout + review_map).
  Router categoría «practicas» (especial). Pruebas `pruebas/practica_ml.py` (49), `pruebas/qgis_local/practica_t.py`.
  Plantilla `t_practice` (course_practice). Batería real +1 (escribe en Descargas/Practicas). `scripts/tr_curso_27.py`.
  La hoja va en español (sus clases); los mensajes del chat sí se traducen.
- **2.34.0 Censo de INEGI (B3)**: `core/censo.py` (puro: `CENSUSES` del más nuevo al más viejo —hoy sólo cpv2020: ITER
  `…/ccpv/2020/datosabiertos/iter/iter_{cve}_cpv2020_csv.zip` para municipios/localidades y `…/ageb_manzana/
  ageb_mza_urbana_{cve}_cpv2020_csv.zip` para AGEB/manzanas; la Encuesta Intercensal 2025 no publica datos abiertos por
  área—, `VARIABLES` ~28 con alias es/en/pt/fr, `variables_in`, `resolve_variables` (siempre POBTOT), `level_of`, `cvegeo` por
  nivel, `read_table` (utf-8-sig, «*»/«N/D» → vacío), `denominator`/`percent`/`helpers` (PCT_ = % sobre POBTOT, P_3YMAS,
  P_15YMAS, P_12YMAS, PEA, TVIVPARHAB o VIVTOT), `style_field`, `downloaded`, `context_line`). `tools/censo_tools.py`:
  `download_census(states ≤4, level, variables, load)` baja el ZIP a `INEGI_Censo/cpv2020/<CVE>_<Estado>/` (con LEEME), si falta
  el Marco del estado llama a download_marco_geo(load=False), `join_to_gpkg` (sólo OGR, en otro hilo; CVEGEO recortado a
  5/9/13/16; localidades = polígonos `l` + puntos `lpr`; AREA_KM2 y DENS en EPSG:6372) → `censo_<nivel>_<hash>.gpkg`, quita
  antes las capas abiertas de ese archivo (Windows lo bloquea), alias legibles y graduado Jenks YlOrRd por % de la variable
  pedida o densidad; `list_census_downloads`. Ruta `download_data source=censo` (codes=estados, themes=variables,
  options.level) y `list_downloads censo`. Reglas `providers/censo_rules.py` en «fuentes» antes de «cem» (sin «censo» exige
  variable + estado y nada de seleccionar/filtrar/capa del proyecto; choque aceptado censo > marco). Pruebas
  `pruebas/censo_ml.py` (69), `pruebas/qgis_local/censo_t.py` (ZIP y Marco falsos). Plantilla `t_census` (course_census).
  Batería real +2. `scripts/tr_curso_28.py`. Corregido `t_recipes` (kind «mde» no existía: rompía `--tool-api 2`).
- **2.35.0 uso del suelo y vegetación (USV)**: INEGI publicó la **Serie VIII** el 8-dic-2026 (UPC 794551207529, «Capa unión»,
  ZIP 590 MB con `conjunto_de_datos/usv250s8_union.shp` 1.1 GB + .dbf 1.9 GB, 385 376 polígonos, Albers ITRF92, campos cve_union,
  TIP_INFO, Tip_Ecov, Tip_veg, Desveg, Fase_vs, Tipages, Comp, TIP_CUL1-3…; Serie VII 889463842781 trae sólo CLAVE/DESCRIPCIO). No
  hay descargas por carta. `core/usv.py` (puro: `candidates`/`latest` = serie nacional más alta con SHP, `sheet250`/`sheets250_in`/
  `sheet250_bbox` (3 col × 4 filas por hoja 1:1M; letras D-I = 12-36° N, verificado con el índice del SGM), `label_of` (USV como la
  leyenda) y `group_of` (GRUPO, 24 clases con `COLOR`), `downloaded`, `context_line`). `tools/usv_tools.py`: `download_land_use(codes
  1:50k o 1:250k | state | area, load)` — baja la nacional una vez a `INEGI_Uso_Suelo/Serie_VIII/nacional` (reanudable) y hace .qix
  con ogrinfo; recorta con ogr2ogr EN OTRO PROCESO (`-spat` + `-clipdst` rectángulo o GPKG con el contorno del estado del Marco /
  la unión del área), `add_fields` (OGR, otro hilo), `recortes/USV_<nombre>.gpkg` + LEEME, categorizado por GRUPO;
  `list_land_use_downloads`. Ruta `download_data source=uso_suelo` (sinónimos en `normalize_selector`). Reglas
  `providers/usv_rules.py` en «fuentes» antes de «cem» (choque aceptado uso_suelo > inegi_descargar; cede con cambios/clasificar/
  calcula/capa del proyecto/otros países). Pruebas `pruebas/usv_ml.py` (61), `pruebas/qgis_local/usv_t.py` (nacional falsa en Albers).
  Plantilla `t_landuse` (course_landuse). Batería real +1 (sólo la lista: la nacional pesa 600 MB). `scripts/tr_curso_29.py`.
- **2.36.0 CONABIO**: geoportal WFS `http://geoportal.conabio.gob.mx/geoservices/wfs` (https NO responde; WFS 1.0.0 con bbox
  lon,lat y `srsName=EPSG:4326`, `outputFormat=application/json`; 1.1.0 con bbox en grados devolvió 0). `core/conabio.py` (puro:
  `THEMES` anp (ANP federales: capa por fecha «anpsep2026gw»; `latest_anp` prueba DescribeFeatureType de meses más nuevos que
  `ANP_KNOWN`, caché 7 días `CONABIO/anp_version.json`), anp_estatal `anpest25gw`, rtp `rtp1mgw`, rhp `rhpri4mgw`, rmp `rmpm4mgw`,
  ecorregiones `ecort08gw` (desecon1-4), aicas `aicas15gw`, ramsar `ramsar16gw`; `themes_in`, `feature_url`, `out_path`
  `CONABIO/<tema>/<tema>_<zona>.gpkg`). `tools/conabio_tools.py`: `download_conabio(themes, codes|state|area, load)` (carta 1:50k
  por `cem.chart_bbox`, 1:250k por `usv.sheet250_bbox`, estado = contorno del Marco (lo baja si falta) y se quedan ENTERAS las que lo
  tocan, «México» = todo el país; GPKG EPSG:6372 con gdal.VectorTranslate en otro hilo; ANP por cat_manejo, ecorregiones
  categorizadas), `list_conabio_downloads`. Ruta `download_data source=conabio` (sinónimos anp, areas_protegidas…). Reglas
  `providers/conabio_rules.py` en «fuentes» después de uso_suelo (choque aceptado conabio > inegi_descargar; una capa del proyecto
  con ese nombre gana salvo «descarga/baja»). Pruebas `pruebas/conabio_ml.py` (51), `pruebas/qgis_local/conabio_t.py` (geoportal
  simulado). Plantilla `t_conabio` (course_conabio). Batería real +1. `scripts/tr_curso_30.py`.
- **2.37.0 aviso «Actualiza el complemento» (C3)**: `core/plugin_update.py` (puro: `version()` de metadata.txt, `older`,
  `required(catalog, model_id)` = mayor `min_plugin` del catálogo o de la entrada del modelo, `catalog_notice`, `looks_new` =
  nombre con forma de herramienta y sin parecido ≥0.84 a una conocida, `unknown_tool_notice`). `schema.UnknownToolError`
  (subclase de ParseError con `.name`); `Agent.plugin_version`/`min_plugin` (los pone chat_dock con `settings.min_plugin()`):
  herramienta nueva + complemento más viejo que `min_plugin` → ERROR con el aviso al primer intento; sin `min_plugin` → reintenta
  y al final avisa. `plugin._check_plugin_version` (barra de mensajes, una vez por sesión, al revisar el catálogo).
  `make_catalog_entry.py --min-plugin` (por omisión la versión de metadata.txt): PONERLO al publicar v8. RouteError sugiere
  actualizar. Pruebas `pruebas/actualizar_ml.py` (26). `scripts/tr_curso_31.py`.
- **2.42.0 Laboratorio de SIG 1** (pedido de Chuy, 17-dic; su material de clase en `D:/disco duro externo/Laboratorio de SIGS 1`,
  meta: peticiones PARECIDAS con otros datos, no memorizar ejercicios). `core/lab.py` (puro; `round_nice`, `auto_breaks` cuantiles) +
  `tools/lab_tools.py` (16 herramientas: spatial_bookmark, set_scale_visibility, set_project_scales, zoom_native_resolution,
  add_table_relation, set_conditional_format, set_field_aliases, field_calculator, set_diagrams, create_empty_layer, dms_to_decimal,
  kernel_density, reclassify_raster (cortes, tabla, «auto»/«N clases»), raster_to_polygons, pivot_table, add_layout_table).
  Reglas `providers/lab_rules.py` (`lab_intent`; parser de condiciones `condition()` con entre/más de/por cada 100/contiene/y-o,
  `field_in` por puntaje de tokens, `_pop_field`, `_state_condition`; ~30 intenciones en `_ORDER`) en «general» después de
  «seleccion» (choques aceptados con curso, censo, poblacion_mx, especiales, interpolacion). Recetas `zonas_densidad` (kernel →
  5 clases → polígonos) y `mar_territorial` (buffer 22.224 km − islas). TEACH de las 16 en `core/teach.py`, router, vocabulario.
  Pruebas `pruebas/laboratorio_ml.py` (117), `prioridades_ml.py` (238), `pruebas/qgis_local/lab_t.py` (40). Batería real +9
  «Laboratorio». Plantilla `t_lab` (course_lab) para v8; `training/tool_specs.json` 260. `scripts/tr_curso_37.py`.
- **2.42.1 entrenamiento v8 listo** (17-dic): plantilla nueva `t_population` (course_population, mapas de población de todo
  México con `make_population_map`), frases del catálogo oficial del SSN en `t_ssn`, router «fuentes» reconoce pirámide/migración/
  población urbana/indígena/afro, `tool_specs.json` re-exportado con `export_specs_mock.py`. Cuaderno `training/train_colab.ipynb`
  = v8 (`--tool-api 2 --conversations 5000`, `--new course_population,course_ssn,course_census,course_landuse,course_conabio,
  course_norm,course_practice,course_recipes,course_lab,course_inegi,course_sgm,course_smn,course_countries,course_mexico
  --replay 2.0 --min-per-template 12` → 5959 filas = 1954 nuevas + 4005 de repaso de 92 plantillas; desde
  `owen-entrenamiento-v7/owen-1.7b-v7-lora`). Entrega en la carpeta del proyecto `entregas/v8/`. Al publicarla:
  `make_catalog_entry.py --tool-api 2 --min-plugin 2.42.1`.
- **Modelo v8 PUBLICADO** (18-dic-2026; `owen-1.7b-v8-Q4_K_M.gguf`, release `modelo-v8`, SHA-256 `b24fdd28…40f131`, verificado
  desde GitHub; catálogo 8 con `tool_api` 2 y `min_plugin` 2.42.1, PR #9 de owen-modelos). v7→v8: herramientas 85.9→93.3 %,
  argumentos 72.5→82.7 %; olvido: lo anterior 83.8→87.5, lo nuevo 59.4→77.1, no bajó nada. Drive `owen-entrenamiento-v8`
  (`owen-1.7b-v8-lora` = punto de partida de v9). `train.py` salta ejemplos de prueba que no caben en 7680 tokens (Unsloth fallaba).
  2.42.4: `Installer.install_model` borra los modelos anteriores al instalar el oficial y `cleanup_old_models` al abrir QGIS;
  batería real: {marco} = estado más reciente (no el nacional), `{capa:X}` prefiere el nombre que EMPIEZA con X.
  2.42.5: «hola owen» tronaba (`lab_rules.select_location_intent` con frase vacía: `m.group` sobre None). `priority.first`
  ahora salta una regla que lanza una excepción (stderr) salvo con `OWEN_STRICT_RULES=1` (lo ponen prioridades_ml y
  laboratorio_ml). Batería real +1 «hola owen».
- **2.42.3 aviso de modelo nuevo en el chat** (pedido de Chuy, 18-dic): `StartCard(update=…)` en `ui/chat_view.py` (si
  `installer.update_pending()`: «Hay un modelo nuevo de Owen: v8», descripción del catálogo, botón «Descargar el modelo nuevo»,
  progreso en la tarjeta; al terminar borra el anterior y recarga el proveedor), `ChatView.add_model_update()` (una tarjeta a la
  vez; `StartCard.downloading` evita dos descargas; «conversación nueva» no borra una tarjeta que está bajando),
  `model_version(id)`. `plugin._offer_model_update` pone la tarjeta en el chat; si el panel está cerrado, barra con «Abrir el chat».
  `scripts/tr_curso_38.py`.
- **2.42.6 prueba como usuario real** (18-dic, 42 peticiones por MCP en su QGIS con v8; el modelo tarda ~2 min por respuesta en su PC, así que cada frase común que resuelva una regla ahorra mucho): `pruebas/usuario_real_ml.py` (35) con su contexto real `pruebas/ctx_usuario_real.py`. **OJO QGIS 4: `QgsLayerTreeNode` tiene `__len__` = hijos, un nodo de capa es «falso»**: usar `is not None` (el contexto decía «oculta» en todas). Reglas nuevas: `data_rules._thematic` (pinta X por campo / rampa / N clases), `_make_and_place` (sombreado y ponlo debajo), `_layer_ops` (transparencia, zoom a capa, ocultar todas menos, área total), `_dem_layer`; `rules._knowledge_intent` no toma «curvas» si ya hay capa de curvas y no se pide crearlas, elige el MDE entre varios ráster (`_DERIVED`), pendiente en N clases = slope + reclassify; `marco_intent` acepta «carga los estados de México» y «marco geoestadístico» solo; `smn_stations_for_area(area=clave de carta, margin_km)`; `sgm.by_name` («carta geológica de Pachuca»); `concepts` +5 básicos (Lambert, datum, ráster/vector, UTM, escala, sólo con «qué es/explica/diferencia»); `smn.latest_station(normals=True)`; `registry._coerce` «1:N».
- Base: QGIS 3.28–4.x, Windows/macOS/Linux, multilingüe (es/en/pt/fr con `core/i18n.py`,
  catálogos en `owen/resources/i18n/`), sólo el modelo entrenado (`settings.OFFICIAL_ONLY`) con actualización
  que borra el anterior, informes de fallos opcionales a su Google Drive (Apps Script; la CLAVE es secreta).
- Modelo publicado: **v7** (16-dic-2026; `owen-1.7b-v7-Q4_K_M.gguf`, release `modelo-v7`, SHA-256 `6e917633…070526`,
  verificado al bajarlo de GitHub; catálogo 7, PR #8 de owen-modelos unido). Incremental desde el LoRA de v6 (replay 2.0,
  mín. 12 por plantilla): herramientas 86→89.3 %, argumentos 77.3→82 %; olvido: lo anterior 78→79.7, lo nuevo 76.9→83.5,
  no bajó ninguna categoría (sólo two_layer, n=1). Drive `owen-entrenamiento-v7` (su `owen-1.7b-v7-lora` = punto de partida de v8).
- Modelo anterior: **v6** (13-dic-2026; `owen-1.7b-v6-Q4_K_M.gguf`, release `modelo-v6`, SHA-256 `d76ea6d3…d9c443`,
  verificado al descargarlo de GitHub; catálogo v6). Autoexamen v5→v6: herramientas 78.7→90.7 %, argumentos 66.7→78.7 %;
  olvido: lo anterior 69.8→76, lo nuevo 61.1→83.3; sólo bajó course_plugin_option (n=3, 2→1). Carpeta de Drive
  `owen-entrenamiento-v6` (ahí está `owen-1.7b-v6-lora`, el punto de partida de la v7). v5 anterior: `d0d6ef85…aa116`.
  Entrenamiento: `training/train_colab.ipynb`, celdas 1→2→3→4→4b→5.
- Para publicar un modelo nuevo: release `modelo-vN` con un **nombre de archivo nuevo**, entrada nueva en
  `catalog.json`, subir `catalog_version` y poner su id en `default_model`.
- Entrenamiento **v6 INCREMENTAL** (acordado con el usuario): parte del LoRA de v5 (`owen-entrenamiento-v5/owen-1.7b-v5-lora`
  en su Drive) con `train.py --init-adapter … --lr 1e-4`; datos = todo lo nuevo (plantillas `course*`) + repaso 1.5× de
  todas las plantillas anteriores y los casos reales (`make_incremental.py`); al final compara v5 vs v6 e imprime
  «¿OLVIDÓ ALGO?» (sección `olvido` de resultado.json). En entrenamientos futuros: mismo esquema, cambiando `--new`.
- **Orden acordado con el usuario (13-dic-2026)**, el entrenamiento v6 ya terminó y se publicó:
  1) paletas de Sanzo Wada — HECHO en 2.25.0; 2) `load_sgm_layers` — HECHO en 2.25.1 (sueltas, como INEGI).
- 2.37.1: listo para plugins.qgis.org (`scripts/revisar_publicacion.py`, `owen/.secrets.baseline`, guía `docs/PUBLICAR_QGIS.md`).
- **2.38.0 Fuentes de datos y robustez**: `ui/sources_mexico.py` (`PAGES` marco/censo/cem/usv/conabio, `MexicoPages`: campos, `_args` con errores claros, descarga con `registry.execute` + progreso, Detener = `background.cancel_current`); `ui/sources_dialog.py`: INEGI = QTabWidget (Cartas, Marco, Censo, Relieve (CEM), Uso de suelo; pedido de Chuy: lo de INEGI se queda en INEGI), página CONABIO aparte con icono propio `resources/sources/conabio.svg` (no es su logo). `core/friendly.py` (`message(exc)` red/timeout/HTTP/archivo bloqueado/disco/memoria/ZIP dañado → texto claro; `polish` limpia «<urlopen error…>» de los ToolError y agrega «Lo que ya se bajó se queda guardado…»); `ToolRegistry.execute` lo usa. Batería real +14 «Variantes» (52). Pruebas `pruebas/qgis_local/fuentes_t.py`, `red_t.py` (12 herramientas sin red). `scripts/tr_curso_32.py`.
- **2.39.0/2.39.1 mapas de población de México** (pedido de Chuy, 16-dic): `core/poblacion.py` (puro: `TOPICS` poblacion/crecimiento/
  piramide/urbana/indigena/afro/migracion/pea + `info("variable", col)` = cualquier columna de `censo.VARIABLES` (en % si tiene
  denominador), `topic_of`, `level_in`, `level_for`, `state_keys`, `place_name`, `growth_rate` exponencial entre 12-jun-2010 y
  15-mar-2020 (nacional 1.18 %), `derive`, `pyramid`/`pyramid_summary`). **REGLA DE CHUY (17-dic): NADA de datos dentro de Owen ni
  mapas fijos**; 2.39.0 los traía en `resources/censo_mx` y él lo rechazó. 2.39.1: `core/poblacion_data.py` dice qué bajar y cómo leerlo:
  ITER 2020 nacional (`…/2020/datosabiertos/iter/iter_00_cpv2020_csv.zip`, 36 MB → entidades.csv/municipios.csv con todas las
  variables + quinquenales, localidades_urbanas.csv ≥2 500 hab; LONGITUD en DMS), ITER 2010 por estado (`…/iter/zip/iter2010/
  iter_NNdbf10.zip`, DBF, sólo para crecimiento → poblacion_2010.csv), migración por la API PxWeb (GET `app/tabulados/pxwebapi/api/
  tabquery?pxq=Migracion_Migracion_02_…`, POST `…/datatable`; últimas 3 columnas = 2020 → migracion_2020.csv), Marco 2020 integrado
  (UPC 889463807469, `mg_2020_integrado.zip` 246 MB → `build_contours` lee 00ent/00mun con /vsizip (ZIP chico, no el CEM) →
  contornos_2020.gpkg). Todo en `<descargas>/INEGI_Censo/nacional/`, se baja UNA vez (`ensure_data(root, needs, fetch…)` en otro hilo).
  `tools/poblacion_tools.py`: `make_population_map(topic, variable, level, states, state)` → GPKG en `INEGI_Censo/mapas_mexico/`,
  con estados elegidos la escala pasa a municipios; Jenks o divergente, círculos proporcionales, pirámide PNG con QPainter.
  Reglas `providers/poblacion_rules.py` en «fuentes» antes de «censo»: temas de todo el país; variable del Censo + México/por
  estado/por municipio sin estado nombrado (`_variable_intent`); crecimiento/migración/urbana/pirámide con estados; las demás
  variables de UN estado siguen en censo_rules. Pruebas `pruebas/poblacion_ml.py` (85), `pruebas/qgis_local/poblacion_t.py`
  (INEGI falso: ITER, DBF, Marco, PxWeb; cada archivo se baja una vez). Batería real +7. `scripts/tr_curso_33.py`, `tr_curso_34.py`.
- **2.41.0 sismos del SSN** (pedido de Chuy, 17-dic; otro hilo usa 2.39.x/2.40 para el Censo): `core/ssn.py` (puro: el catálogo
  del SSN `www2.ssn.unam.mx:8080/catalogo/` pide **reCAPTCHA** → Owen NO lo baja solo; si el usuario deja `SSNMX_catalogo_*.csv`
  (4 líneas de encabezado, Fecha,Hora,Magnitud,Latitud,Longitud,Profundidad,Referencia,Fecha UTC,Hora UTC,Estatus; 7 de aviso) en
  `<descargas>/SSN_Sismos/catalogo_ssn`, la carpeta de descargas o ~/Downloads, `find_local_csvs`/`covering_csv` lo usan. Sin CSV:
  FDSN de EMSC `seismicportal.eu/fdsnws/event/1/query` (formato text; autor «UNM» = SSN, M≥3 aprox., poco antes de 2017; tramos
  `chunk_days`), USGS con provider=usgs; antes de 1998 se agregan los sismos fuertes. RSS `www.ssn.unam.mx/rss/ultimos-sismos.xml`
  (~15) y sismos fuertes `www2.ssn.unam.mx:8080/sismos-fuertes/` (659 desde 1900, M≥5.5, datos en inputs ocultos) sin captcha.
  `ABBR` (abreviaturas del SSN → CVE), `STATE_BBOX`, `region_es`/`state_from_region` (Flinn-Engdahl), `mexico_local` (UTC−6, verano
  antes de nov-2022), `period_in`/`magnitudes_in`/`depths_in` (es/en/pt/fr), `filter_records`, `dedupe`, `summarize`/`describe`
  (b de Aki-Utsu con Mc por máxima curvatura +0.2; avisa b raro y años con hueco `thin_years`), `recommendations`,
  `profile_points`/`auto_profile_line` (celda de 0.5° más llena, perpendicular a la nube)). `tools/ssn_tools.py`:
  `download_ssn_quakes(kind recientes|fuertes|catalogo, start, end, days, min_mag, max_mag, min_depth, max_depth, states, area,
  provider, file, load)` → `SSN_Sismos/sismos_<…>.gpkg` (EPSG:4326) + CSV + .json + LEEME; estado por referencia del SSN o, si
  falta, `assign_states` con `contornos_2020.gpkg` del Censo o el Marco nacional (contiene o más cercano ≤250 km); categorizado por
  `clase_prof` con tamaño `scale_exp(magnitud…)`. `make_quake_map(kind magnitud|profundidad|densidad|estado|tiempo|grafica|perfil,
  filtros, line, width_km)` (estado: baja el Marco nacional si no hay contornos; tiempo: controlador temporal con fecha_utc;
  grafica/perfil: matplotlib), `quake_summary`, `list_ssn_downloads`. Rutas `download_data source=ssn` (codes→states, themes→kind,
  options) y `list_downloads ssn`. Reglas `providers/ssn_rules.py` PRIMERAS en «fuentes» (cadenas descarga + mapas + resumen en una
  frase; sin datos nuevos y con sismos en el contexto → sólo mapas/resumen; sin periodo = último año M≥4, o fuertes si M≥5.5).
  Router categoría «sismos». Página SSN en Fuentes de datos (`sources_mexico.PAGES` + `_fields_ssn`, icono propio
  `resources/sources/ssn.svg`). Pruebas `pruebas/sismos_ml.py` (116). Batería real +6. Plantilla `t_ssn` (course_ssn) para v8;
  `scenarios.Project.extra_context`. `scripts/tr_curso_35.py`. Probado en su QGIS: recientes 96 en 2 s; Guerrero+Oaxaca 2015-2025
  M≥4 = 8,658 sismos en 15 s, perfil (la placa de Cocos se ve clara), por estado, gráficas y resumen.
- **2.41.1 catálogo oficial del SSN con captcha** (pedido de Chuy): `ui/ssn_catalog.py` (`SSNCatalogDialog` con QWebEngineView y perfil
  persistente `owen_ssn` en `<data_dir>/navegador_ssn`; llena el formulario con `ssn.form_script` (fechas, magnitud/profundidad custom,
  estados con `ABBR_OF`, salida CSV sin disparar su aviso), cambia `window.checkCaptcha` para pulsar Buscar solo; la respuesta trae
  `var csvPath`, se baja `catalogo/csv/<csvPath>` con `page.download` y `downloadRequested` (también atrapa el botón del SSN) →
  `SSN_Sismos/catalogo_ssn/SSNMX_catalogo_<ini>_<fin>_owen_<EDOS>_m<M>.csv` + `.owen.json` con los filtros (`meta_covers`:
  `covering_csv(..., query)` reutiliza sólo si cubre periodo, magnitud, profundidad y estados). `ssn.needs_official`: provider ssn,
  o auto con M<3/sin magnitud/antes de 2017; si la ventana se cierra → EMSC con nota. `available()` falso sin QtWebEngine u
  offscreen. Regla `_OFFICIAL` («catálogo oficial/completo», «con captcha») → provider ssn; combo «Fuente» en Fuentes de datos.
  Probado en su QGIS: la página se llena sola (captcha sin resolver; la descarga final falta probarla con él). `scripts/tr_curso_36.py`.
- **#21 Colombia, verificación del 18 de diciembre de 2026.** Descarga real con `country_tools.download_sheet`
  en el Python de QGIS 4.0.2 para Windows, en una carpeta nueva. La plancha 245 tardó 47,1 s. Tras el recorte
  quedaron 597 curvas y 485 entidades de ríos (360 líneas y 125 polígonos). Sin temas fallidos. Los dos
  servicios 1:25 000 del IGAC (capas 22 y 32) volvieron a responder. Para repetir, ejecuta
  `scripts/probar_igac.py` con el Python de QGIS. El contenido y los tiempos pueden variar.
- **2.43.0 primer lote de colaboradores** (18/19-dic, Chuy con Codex en su PC; PR #59–#77 + owen-modelos #10, revisados y unidos por un hilo en una rama de integración): ver cada PR. Arreglos del revisor: `offline_rules` no pregunta estado sin palabra de paquete («descarga todo lo de F14B24» sigue en INEGI); `ssn_rules` pregunta con estado de México + otro país; `tools/quake_regions.with_sea` (país + 200 km de mar sin tierra vecina); `ssn_tools` guardaba la geometría del punto sólo como temporal en `eng.intersects(...constGet())` → segfault (también pasaba en main al recortar por área). Revisión: 1178 frases de las baterías dan lo mismo que main salvo 8 cambios buscados; QGIS 4.4 local 18/18 (`scripts/qgis_ci.py 4.4` con PATH a gdalwarp y matplotlib).
- Pendiente: que Chuy lo suba al repositorio de complementos de QGIS (OSGeo ID del usuario), complemento hermano
  Geología MX (repositorio `geologia-mx`).

- Autenticación e informes. Ver `docs/AUTENTICACION.md` y `pruebas/privacidad_t.py`. El filtro de informes reconoce campos anidados y vuelve a aplicarse al reintentar.

- **2.44.0, vista previa del segundo lote**. Parte de #78 e integra #79 a #86. Revisa los [ejemplos y límites](docs/SEGUNDO_LOTE.md) y la preparación de v9 en `training/README.md`. Siguen pendientes las pruebas en un dispositivo de campo y el entrenamiento en Colab con el adaptador privado.
  Revisión del hilo de Chuy (19-dic): 1217 frases dan lo mismo que 2.43.0 salvo 8 cambios buscados; QGIS 4.4 local 24/24; Copernicus DEM y WorldCover reales (Reynosa) en 1.4 s. Arreglos: `global_raster_tools._out` guarda en `<descargas>/Mundo_Raster/<fuente>` (antes en temporal si no había carpeta de resultados); «áreas protegidas de <otro país>» va a WDPA (`open_feature_rules`, choque aceptado datos_abiertos > conabio) y sin capa WDPA explica cómo bajarla.
- **2.44.1**: `training/preparar_v9.py` agrega ejemplos de import_field_data, field_report, species_richness, georeference_image y WorldClim/CHIRPS (classify_climate/make_climograph con `source` worldclim), que no tenían ninguno; 5000 conversaciones → train 3439 (1062 nuevas + 2377 de repaso de 106 plantillas). Entrega en `entregas/v9/`. Al publicar: `make_catalog_entry.py --tool-api 2 --min-plugin 2.44.0`.
- **2.44.2 prueba de usuario del lote 2** (`pruebas/lote2_usuario_ml.py`, 37 frases por HybridProvider con su contexto real: las demás baterías llaman a parse_intent y NO pasan por el corrector). `understand.fix_words` cambiaba Copernicus→copernico, QField→field, GBIF→gif, EMSC→esc, «D:/…»→«de:/…»: `_VERBATIM` (comillas, «», rutas con unidad, URLs) se copia tal cual y esas palabras van en `vocabulario_sig.txt`. Reglas: `open_feature_rules` (calles/edificios/escuelas/hospitales + capa sin decir OSM, pregunta sin capa; GBIF sin verbo si empieza con registros/observaciones; «cuántas especies»; GBIF con estado/país sin capa pregunta), `census_world_rules` (población/habitantes/viviendas + país; cede con folha/hoja/carta), `global_raster_rules` (estado de México → `state`, «imagen/escena…» o «qué cobertura» sin verbo, «enero de 2025» = el mes). `global_raster_tools._state_layer` = contorno del Marco (lo baja si falta); límite 40 M celdas ≈ 36 000 km² Copernicus, 4 000 km² Sentinel/WorldCover.
- **2.45.0 Owen v10** (19/20-dic, lote de Codex PR #89–#99 juntos en #100, más #88): panel `ui/data_hub.py` (PostGIS/Excel/CSV/GeoPackage, `docs/DATOS.md`), `preview_join`/`project_next_steps` (`providers/join_review_rules.py`), CENAPRED/RMGIR `download_mx_hazards` (`core/riesgos_mx.py`, `providers/riesgos_rules.py`, `docs/PELIGROS_MX.md`), `municipal_atlas` + receta `atlas_riesgos`, hojas de Costa Rica (guía local del SNIT) y Guatemala (`countries` cr/gt, `docs/HOJAS_MESOAMERICA.md`), `tools/field_sync.py` (QFieldSync en otro proceso), SSN verifica el CSV, informes con `OWEN_REPORT_KEY` (el importador nuevo exige redesplegar el Apps Script), cuaderno `training/owen_v10_colab.ipynb`. Arreglos del revisor: cenapred/rmgir/anri/postgis/pgadmin/qfieldsync/snit en `vocabulario_sig.txt` (el corrector los rompía); `riesgos_rules` quita los temas antes de leer el lugar, «en <estado>» = estado (`_state_only`), «el índice de inundabilidad», «peligro/riesgo por <tema> en <lugar>» sin decir CENAPRED. Revisión: 1190 frases iguales, 55/55 pruebas.
- **2.45.1 Fuentes de datos completa** (pedido de Chuy, 20-dic: «para saber qué hay»): `ui/sources_world.py` (`PAGES` cenapred/censos/mundo/abiertos, `WorldPages(MexicoPages)` con `_args` → download_mx_hazards, download_census_country, download_copernicus_dem/worldcover/sentinel2, download_osm, download_biodiversity; `world_zone` carta|estado|país). `MexicoPages` admite `examples` (frases del chat), página sin `list` y `folder` lista. Menú: CENAPRED después de SSN; censos, mundo y abiertos después de «Otros países». Iconos propios `resources/sources/{cenapred,censos,mundo,abiertos}.svg` (no son logos de las instituciones). Excel/PostGIS siguen en la fila de botones del chat («Datos y conexiones»). Pruebas `pruebas/qgis_local/fuentes_mundo_t.py` (27). `scripts/tr_curso_44.py`.
- **2.45.2 entrenamiento v10** (20-dic): `preparar_v10.py` pasa `--boost course,course_ask,course_chain,course_concept --boost-factor 2` a `make_incremental.py` (en v9 bajó «clases» 82.6→78.3); en la prueba van primero 6 de cada una. Train 4470 filas (1300 nuevas + 3170 de repaso de 110 plantillas). Cuaderno `training/owen_v10_colab.ipynb` con `EJECUCION_V9 = "20261219-200257"`. Entrega en `entregas/v10/`. Al publicar: `make_catalog_entry.py --tool-api 2 --min-plugin 2.45.0`.
- **2.46.0 Owen v11** (20-dic, lote de Codex PR #101–#114, encadenados sobre `codex/v11-base` = foto de #100, unidos de una vez sobre 2.45.2): memoria por proyecto (`core/memory.py`, Modelo › Memoria), `core/plan_review.py` (revisa todos los pasos; buffer en grados → métrico), `core/resume.py` + `core/session_pause.py` (reanudar, también entre sesiones), `core/result_review.py` + herramienta `verify_result` (regla `workflow_rules.verify_intent`), Acciones › Automatizar (`core/automations.py`, `ui/automations.py`; herramientas `ndvi_trend` y `comparison_layout`), asistente SQL de PostGIS (`ui/sql_assistant.py`), práctica personalizada (`core/practice_progress.py`). Guías en `docs/V11*.md`. Entrenamiento: `training/preparar_v11.py` + `training/owen_v11_colab.ipynb` (desde `owen-entrenamiento-v10/20261220-031418/owen-1.7b-v10-lora`, 8 familias `v11_*` y 8 casos reservados `examen11_*`; `BOOST` = curso + lo que bajó en v10: course_concept, v10_peligros, cobertura_inspect, geo_new). 5000 conversaciones → train 3238 (800 nuevas). `tool_specs.json` 284. Al publicar: `make_catalog_entry.py --tool-api 2 --min-plugin 2.46.0`.
- **Modelo v10 PUBLICADO** (20-dic; `owen-1.7b-v10-Q4_K_M.gguf`, SHA-256 `d5454131…e16ef07cdda9`, verificado desde GitHub; catálogo 10, PR #12 de owen-modelos). Olvido: lo anterior 74.6→91.3; bajaron course_concept 50→0 y v10_peligros 25→0 (n=4 cada una).
- **2.47.0 rediseño visual** (22-dic, rama `ui/redesign-polish`, pedido de Chuy; sólo interfaz: ni modelo, ni prompts, ni descargas): `ui/theme.py` con la paleta nueva (base #181A19, tarjeta #222524, borde #303533, acento #10B981; `dress(dialogo, t, nombre)` viste cualquier diálogo, `links`/`link_color` = enlaces en verde, `outline` = botón con icono), `ui/widgets.py` (`NavDelegate`/`style_nav` menú lateral con barra verde, `Switch`, `OptionCard`, `PromptCard`), `ui/step_names.py` (nombres legibles de 116 herramientas: AGREGAR ahí cada herramienta nueva). Chat: `QUICK_LABELS` (etiqueta corta → petición completa), `data_hub.connect_button` (un menú con todas las `PAGES`; sustituye a `data_strip`), una sola barra bajo la caja y `_fit_toolbar` (a 300 px deja iconos). Los SVG `resources/ui/{chevron,check}_*.svg` los genera el tema. `scripts/tr_curso_45.py`.
- **2.48.0 mapas con diseño** (22-dic, pedido de Chuy): `core/map_style.py` (puro: `STYLES` claro/oscuro/atlas, `SCREENS` cuadrado/historia/presentacion, `frames` medidas, `role_of` papel de la capa por su nombre, `range_label`) + `tools/map_design_tools.py` (`design_map`; lo registra normed_layout_tools). Los colores van como estilos propios del mapa (`setLayerStyleOverrides` + `setKeepLayerStyles`), NUNCA en la capa; sólo a capas con el símbolo al azar de QGIS (`_is_default`; `set_layer_color` marca `owen_color` para respetarlo). OJO: al reabrir un proyecto la leyenda sólo relee esos estilos si tiene el filtro por mapa activado. Contexto (países) desde 1:1 500 000 y relieve = copia privada del MDE con sombreado en Multiplicar; capas privadas con `INSET_TAG`. Letras Barlow y Spectral (OFL) en `resources/fonts`, se cargan en `initGui`. Norte propio incrustado en base64. `globe_view` = mapa de ubicación en proyección centrada (también el mapa con norma). Reglas `layout_rules.design_intent` (nivel general «diseno»); «layout con leyenda, escala y norte» → design_map. El modelo aún no se entrena con design_map: agregar plantilla en v12. Pruebas `pruebas/diseno_ml.py` y `pruebas/qgis_local/diseno_t.py`. `scripts/tr_curso_46.py`.
- **2.49.0 editar layouts, pastel y estilos nuevos** (22-dic, pedido de Chuy: «sobre todo las peticiones en el Layout», mapas como los de John Nelson, pasteles para estadística): `tools/layout_edit_tools.py` (`edit_layout_item`, `edit_layout_legend`, `edit_layout_page`, `set_layout_text`; deshacer = XML del elemento con `snapshot`/`remove_items`), `remove_map_grid`; `providers/edit_layout_rules.py` (nivel general «editar_layout», antes de «norma»; sólo si hay layout en el contexto; parte la frase en cambios y, si una parte no se entiende, no adivina). `design_map` guarda sus opciones en la propiedad `owen_design` y `edit_layout_page` lo rehace con `replace=True`. `core/pastel.py`: `RAMPS["pastel"]` = el orden de Chuy en su mapa de esperanza de vida (lila → crema → amarillo → celeste → verde), suavizado; `vivo` = sus tonos fuertes; `make_population_map` usa pastel por omisión (`colors=clasico` para lo de antes); `apply_pastel_colors`, `bivariate_map(palette=pastel)`, `providers/pastel_rules.py`. Estilos `pastel|brillo|recorte|suizo|academico`, `focus` y `ranking` en `tools/map_effects.py`. OJO: `renderer().ranges()[i].symbol()` sin guardar la lista truena QGIS. Pruebas `pruebas/edita_layout_ml.py` y `pruebas/qgis_local/edita_layout_t.py` (en 3.28 y 4.4). `scripts/tr_curso_47.py`. Falta plantilla de entrenamiento (v12) de estas herramientas.
- **2.53.0 aprender a hacer mapas y Wada en el diseño** (22-dic, pedido de Chuy: «que aprenda a hacerlo», no mapas fijos): `map_style.with_palette(estilo, spec)` (número o «azules suaves») → parámetro `palette` de `design_map` y `edit_layout_page` ('no' lo quita) y `colors="wada 120"` en `make_population_map`; `wada.spread`/`diverging` dan contraste a cualquier combinación. `palette_rules.split` separa la paleta de la frase. **Enrutador**: `router.map_tools(petición, contexto)` = herramientas de mapas que se describen al modelo (sólo API 2); antes ~3 de cada 10 peticiones de mapas llegaban al modelo sin la descripción de su herramienta. Herramienta nueva de mapas → agregarla ahí. `qgis_tools.own_layers()` = capas del proyecto SIN las privadas de Owen (`owen_ubicacion`): usarla en vez de `mapLayers()` para lo que ve el usuario o el modelo. Entrenamiento v12: `training/familias_mapas.py` (15 familias `mapas_*`, examen `examen_mapas_*`), `preparar_mapas.py` (suma todo `familias_*.py`), `owen_v12_mapas_colab.ipynb` (desde el LoRA de v11; 4,925 filas, 1,694 de mapas). Al publicar: `--min-plugin 2.53.0`. Pruebas `aprende_mapas_ml.py`, `entrenamiento_mapas_t.py`, `qgis_local/wada_t.py`. `scripts/tr_curso_53.py`.
- **2.54.1 disco del sistema lleno** (22-dic: C: de Chuy con 0.1 GB; la batería falló en perfil/gráfica/kernel): `settings.heavy_dir()` = `<descargas>/Owen_datos` (ajuste `heavy_dir`, «off» = perfil), `models_dir()`, `temp_dir()`, `apply_temp_dir()` (tempfile.tempdir, TMP/TEMP/TMPDIR y `Processing/Configuration/TEMP_PATH2` si estaba vacío) llamado en `plugin.initGui`; `Installer(models_dir=…)` lee la carpeta nueva y la vieja (`legacy_models_dir`), instala en la nueva, `move_models` copia a «.moving» y borra la vieja si no está abierta (si no, al siguiente arranque); `plugin._move_models` en un hilo. Pruebas `pruebas/modelos_carpeta_ml.py` (19).
- **2.57.0 archivos de CAD y ArcGIS Pro** (22-dic, pedido de Chuy; límites en `docs/CAD_Y_ARCGIS.md`): `core/cad.py` (puro: versión por firma, SRC con pruebas, colores, órdenes de los lectores), `tools/cad_tools.py` (`inspect_file`, `open_cad` → `<descargas>/CAD/<plano>.gpkg`, `install_dwg_reader` = LibreDWG con SHA-256 en `<data_dir>/lector_dwg`), `core/arcgis.py` (puro: CIM en JSON y XML, rutas, Arcade simple), `tools/arcgis_tools.py` (`open_arcgis`, `apply_arcgis_style`), `tools/cim_style.py` (`Converter`; devuelve la lista de lo que no pasó igual), `core/arcgis_bridge.py` (Python de ArcGIS Pro si está instalado: DGN V8, .mdb). Reglas `providers/exchange_rules.py` (general «cad_arcgis»: el nombre del archivo manda sobre fuentes e INEGI). `add_layer_from_file` y `load_folder` delegan en ellas. OJO: DXF de AutoCAD 2007+ es UTF-8 aunque diga otra cosa; en QGIS 4 `setSubsetString` en un GPKG deja sin leer la capa siguiente (poner `|subset=` en la ruta); sin SRC conocido hay que vaciarlo a mano (GDAL <3.8 inventa «Undefined Cartesian SRS»). El enrutador da prioridad al archivo sobre las palabras de su ruta. `i18n`: un `%d` sólo atrapa números y los conteos seguidos se traducen uno por uno. Entrenamiento: `training/familias_cad.py` (lo suma `preparar_mapas.py`). Pruebas `pruebas/cad_arcgis_ml.py` y `pruebas/qgis_local/cad_arcgis_t.py` (3.28 y 4.4). Sin probar con archivos reales de AutoCAD ni con ArcGIS Pro. `scripts/tr_curso_57.py`.

- **v12, revisión aislada sobre #114**. `core/version_diff.py`, `tools/version_tools.py` y `providers/version_rules.py` comparan dos cortes locales por clave, atributo y geometría. Sólo se devuelven recuentos al chat. Ver `docs/V12.md`.

- **v12, revisión de cambios**. `ui/version_panel.py` permite revisar las diferencias en Datos y conexiones. `map_version_changes` genera una capa temporal reversible, con una categoría por tipo de cambio.

- **v12, preparación incremental**. `training/preparar_v12.py` y `training/owen_v12_colab.ipynb` añaden seis familias, reutilizan el repaso integrado de v11 y reservan 14 casos. El ajuste real queda pendiente del LoRA de v11.

- **v12, geodatabases de archivos**. `core/local_gdb.py` y `ui/data_hub.py` enumeran capas locales con OpenFileGDB y las abren en modo de lectura para comparar versiones o crear copias en GeoPackage.

- **v12, desplazamientos de puntos**. `core/point_shifts.py`, `tools/shift_tools.py` y `ui/shift_dialog.py` miden diferencias XY y crean líneas temporales sólo tras confirmar. La preparación de v12 incluye ahora nueve familias y un examen de 17 casos.

- **v12, búsqueda por zona**. `ui/zone_dialog.py` y `tools/zone_tools.py` consultan EONET, METAR, GBIF y OSM. Envían el rectángulo y el filtro, recortan en QGIS y reutilizan la vista previa. Ver `docs/V12_ZONAS.md`.

- **v12, complementos de QGIS**. `tools/plugin_catalog.py` inventaría complementos de Python y asocia acciones y proveedores activos. `ui/plugins_dialog.py` permite filtrar y abrir herramientas. Ver `docs/V12_COMPLEMENTOS.md`.

- **v12, entrenamiento por zona y complementos**. El generador y el cuaderno de Colab incluyen quince familias y 23 casos reservados, con aclaraciones ante zonas ausentes y acciones ambiguas. La generación usa casos sintéticos, sin leer el perfil de QGIS.

- **2.54.0 Owen v12 integrado** (22-dic, lote de Codex PR #116–#123 encadenados sobre `codex/v12-base`, unidos de una vez sobre 2.49.1; 2.50–2.53 quedaron apartadas para otros hilos). Choques con el rediseño resueltos en `ui/data_hub.py` (`style_nav` + ancho para «Comparar versiones») y `ui/sources_dialog.py` (botón «Buscar por zona» + «Más países muy pronto»). Arreglos del revisor: categoría propia «versiones» en el router (compare_versions, map_version_changes, measure/map_point_shifts; metidas en «datos» empujaban esa categoría fuera del detalle en API 1 y `generales_t` fallaba); `zone_rules` acepta «vista del mapa/esta vista/en pantalla» y el nombre EONET/METAR sin verbo; eonet/metar/noaa/geodatabase/openfilegdb/quickosm en `vocabulario_sig.txt` (el corrector cambiaba EONET→«bonet», METAR→«mentar»). «compara Enero con Junio por folio» sin la palabra «versiones» sigue yendo al modelo. El paquete de entrenamiento v12 espera a los hilos 2.50–2.53.
- **2.55.0 GIF y video de mapas en el tiempo** (22-dic, pedido de Chuy: «que aprenda a hacerlo», no mapas fijos): `core/timeline.py` (puro: `parse_when` lee fechas de texto/número, `group_series` = columnas o capas por año, `field_score`/`end_partner` eligen el campo, `auto_step`/`frames`, `pooled_breaks` = las MISMAS clases en todos los cuadros, `over_time` = frases de cambio en el tiempo; `LAST` = última animación para «ahora más lento») + `core/anim_export.py` (GIF con Pillow; MP4 con el ffmpeg del sistema o el de la rueda imageio-ffmpeg de PyPI, una vez, SHA-256, en `<data_dir>/ffmpeg`; quita LD_LIBRARY_PATH al llamarlo) + `tools/animation_tools.py` (`make_time_animation`, `list_time_layers`; trabaja con copias, las capas no cambian; guarda en la carpeta de resultados o `<descargas>/Animaciones`). Reglas `providers/anim_rules.py` (nivel general «animacion» antes de «peligros»; sismos sin capa = bajar y animar). El enrutador detalla las dos herramientas con `timeline.over_time` aunque la frase no traiga palabras de ninguna categoría. Entrenamiento: `training/familias_animacion.py` (PREFIX, TOPICS, examples, reserved). Pruebas `pruebas/animacion_ml.py` y `pruebas/qgis_local/animacion_t.py` (3.28 y 4.4). `scripts/tr_curso_50.py`. Números: 2.54.0 Codex, 2.56.0 atlas, 2.57.0 CAD/ArcGIS (otros hilos).
- **2.56.0 mapas en serie y dashboards con el atlas** (22-dic, pedido de Chuy: que Owen lo APRENDA, con cualquier dato): `core/atlas_series.py` (puro: escalas y SRC por página como expresiones, nombres, hojas, cifras, gráficas SVG escritas como expresiones de QGIS), `tools/atlas_series_tools.py` (`create_atlas`, `export_atlas`, `create_dashboard`; la vieja create_atlas de work_tools se quitó). Todo cambia con la página sin guardar imágenes: `'base64:' || to_base64('<svg…>')` como origen de la imagen; QGIS la convierte al tamaño declarado en el SVG, por eso width/height = mm × 12 (300 ppp). Las cuentas entre capas van en variables JSON del layout. `by` acepta `-campo` (menos) y `$area`; `charts`/`related` con `+` suman a lo que hay; `palette` = Sanzo Wada (también en gráficas). Las opciones quedan en `owen_design`: `edit_layout_page` rehace con la misma herramienta. Reglas `providers/atlas_rules.py` (nivel general «atlas», antes de «paletas»; sin capa baja Marco, Censo o población y pregunta el estado; `understand.answered_state` completa la petición). Router: categoría «series». Pruebas `pruebas/atlas_ml.py` y `pruebas/qgis_local/atlas_t.py` (3.28 y 4.4). Entrenamiento: `training/familias_atlas.py` (`examples`, `reserved`) lo suma `preparar_mapas.py`. `scripts/tr_curso_48.py`.
- **2.58.0 integración** (22-dic): une #135 (2.54.1 disco D:), #136 (2.55.0 animación), #139 (2.57.0 CAD/ArcGIS, ya en main) y #140 (2.56.0 atlas y dashboards) en una sola rama. Orden en «general»: cad_arcgis › … › atlas › paletas … zona › animacion › peligros. Router: `_SPECIAL` con «archivos» y «series».
- **2.58.1** (22-dic): CI de QGIS tras #141. `cim_style` usa `QgsRendererRange(min, max, símbolo, etiqueta)` (con `QgsClassificationRange` truena 3.28); `work_tools._targets` usa `own_layers`; `atlas_t` fija `i18n._STATE["lang"]` (CI está en inglés).
- **2.58.3** (22-dic, prueba con datos reales en el equipo de Chuy, `Municipios`/Censo de Colima): `atlas_series.main_extent`/`_near_parts` (islas lejanas fuera del mapa de ubicación y del encuadre; Socorro es 17 % de Tecomán a 700 km: `frame_geometry` lleva la misma regla), `bar_expression` (barra redonda por página, `ScalebarSegmentWidth`), propiedad `owen_auto_field` = colores que puso Owen al bajar el Censo (el dashboard los cambia por su tema; población → `DENS`). `set_graduated_style` no debe leer el renderer después de `setRenderer` (QGIS puede borrarlo). Probar en su PC sin tocar su sesión: proceso aparte con `python-qgis.bat`, perfil propio (`QGIS_CUSTOM_CONFIG_PATH`) y sin `initGui`.
- **2.58.4** (21-dic, hora de Chuy): GIF y video probados en su QGIS 4.0.2 de Windows desde el chat con 8,658 sismos reales: GIF 2.8 s; MP4 10 s con la descarga de ffmpeg (39 MB). `map_review._quake_source`: la fuente de `SSN_Sismos/*.gpkg` sale del .json de la descarga.
- **2.58.5** (22-dic, visto en el chat de Chuy): `guards.check_steps` rechazaba los planes encadenados si había capas abiertas (exigía que ya existiera la capa que baja el paso anterior). `_BRINGS` = herramientas que traen capas: AGREGAR ahí toda herramienta nueva de descarga que no empiece con `download_`/`load_`. Las baterías de reglas no pasan por `check_steps`: probar también con él (ver `atlas_ml.py`).
- **2.66.0 varios mapas con pestañas** (22-dic, pedido de Chuy: unir su Multimap Layout; «que venga ya activado»): `owen/multimap/` = su complemento (1.5.3) adaptado; el repositorio original no se toca y se conservan sus claves del proyecto (`multimap*`), así los proyectos viejos abren igual. Las capas de los mapas inactivos NO están en `QgsProject.mapLayers()`: viven en `manager()._hidden`. **Puerta única: `core/maps.py`** (`manager()` puede ser None = apagado; `items`, `find`, `layers_of`, `any_layer`, `focus`, `finish_save`); el resto de Owen no importa `owen.multimap`. Quien copie un proyecto escrito con `write()` debe llamar antes `maps.finish_save()` (la conversión a archivo portátil va diferida 250 ms). Si Multimap Layout suelto está activo, Owen no enciende el suyo y ofrece cambiarlo (`retire_standalone`). Ajuste `multimap`; no arranca sin ventana real. Herramientas `tools/map_tabs_tools.py` (list_maps, show_maps, manage_map, send_layers_to_map, create_maps_layout), reglas `providers/map_tabs_rules.py` (general «mapas»), router «mapas», `training/familias_varios_mapas.py`. Pruebas `pruebas/varios_mapas_ml.py` y `pruebas/qgis_ventana/correr.sh <entorno>` (QGIS con ventana de verdad en Xvfb; 3.28 y 4.4; no corren en GitHub Actions). OJO: 3.28 no tiene la señal `aboutToBeCleared`; al cambiar el widget central hay que usar `_put_central` o QGIS reparte ese espacio entre los paneles. Guía `docs/VARIOS_MAPAS.md`. `scripts/tr_curso_66.py`.
- **v13, primer análisis guiado**. `tools/site_tools.py` clasifica sitios con demanda, servicios, vías y exclusiones. `ui/site_dialog.py` recuerda los pesos por proyecto si se solicita y vuelve a verificar las fuentes. Ver `docs/V13.md`.

- **v13, Telegram opcional**. `core/mobile.py`, `core/telegram_bot.py` y `ui/mobile_dialog.py` vinculan un chat privado por sesión. El token no se guarda. Órdenes libres con revisión local y recuentos sólo si el usuario los habilita. Ver `docs/V13_TELEGRAM.md`.

- **v13, WhatsApp opcional**. `integraciones/whatsapp` es el puente externo para un operador. `core/whatsapp.py` sólo consulta por HTTPS. La bandeja comparte el protocolo de sesión y restringe las acciones a `tools/mobile_map.py` y consultas locales. Mantén el texto fuera del modelo, el historial y el entrenamiento.

- **v13, escenarios de ubicación**. `core/site_rank.compare` transfiere puntos entre criterios activos sobre las mismas mediciones. `tools/site_tools.py` publica intervalos de puesto, escenarios y simbología. Conserva ceros, empates y exclusiones. La frecuencia de primeros puestos no es una probabilidad.

- **v13, ubicaciones de campo**. El puente convierte una ubicación fija en `/punto` y descarta otros campos. La aprobación por lote sólo incluye las órdenes que se mostraron y siguen vigentes. `tools/mobile_map.add_points` crea una sola capa reversible.

- **v13, control remoto de Telegram**. `core/remote.py` valida listas cerradas y prepara propuestas ligadas a capas. `ui/remote_turn.py` interviene entre la decisión del agente y la ejecución. La bandeja sigue por defecto. Nunca deduzcas permisos remotos del riesgo local o del texto del modelo.

- **v13, enlace desde QField**. `integraciones/qfield/Owen.qml` abre un borrador local en Telegram. Se usa sólo el nombre público del bot, sin tokens ni envío automático. Las posiciones se leen al pulsar. Prueba opcional con Qt 6 en `pruebas/qfield_v13.py`.

- **v13, imagen por Telegram**. `ui/mobile_preview.py` dibuja únicamente un mapa de capas locales tras activar el permiso independiente de imagen. La orden `/mapa` no captura pantallas ni lee archivos para enviarlos. El JPEG viaja en memoria por `core/telegram_bot.py`.

- **v13, botones de Telegram**. El transporte acusa recibo, la sesión comprueba el chat y la propuesta valida su identificador de un solo uso. Aceptar, modificar o cancelar invalidan los demás botones y el código de esa propuesta.

- **v13, secuencias por Telegram**. El analizador local de órdenes compuestas valida cada cláusula antes de empezar. Sólo admite enlazar la salida nueva de un buffer por identificador. Sigue usando las herramientas habilitadas y el ejecutor del chat. El modelo no puede habilitar esta modalidad por su cuenta.
- **2.59.0 Owen v13 integrado y terminado** (22-dic; Codex dejó la v13 y la cerró un hilo de Chuy: PR #124–#129, #132, #133, #147, #148 unidos sobre 2.58.5). Nuevo `site_study` («¿dónde conviene poner una clínica en Reynosa?»): `core/site_study.py` (puro: `SERVICES` 19 servicios con etiquetas de OSM y columna de edad del Censo, `find_municipality` con `CITIES` = ciudades que INEGI llama distinto, consultas de Overpass, `spread`, `siting` = frases para que el enrutador lo detalle, `LAST` para «ahora con más peso a…») + `tools/site_study_tools.py` (población por AGEB con `download_census(load=False)` o capa propia con `population`+`field`; cálculo en UTM en otro hilo; `verify` recalcula por otro camino antes de entregar; caché de OSM en `Estudios_de_sitios/fuentes` = punto de recuperación) + `providers/site_rules.py` (reescrito; sin lugar pregunta y `understand.answered_place` completa con «Reynosa»). Una capa del proyecto sólo se usa si la frase dice «la capa X», «mis X» o «X» entre comillas: «escuela» no toma la capa Escuelas. `site_tools.metric_crs`: capas en grados → UTM en copias; límites 60 000 elementos y 1.5 M vértices. El diálogo devuelve `request` y la contesta el chat. Pruebas `pruebas/estudio_sitios_ml.py` y `pruebas/qgis_local/estudio_v13_t.py`. Entrenamiento `training/familias_sitios.py`. `scripts/tr_curso_59.py`. Guía `docs/V13.md`.

- **2.67.0 Owen desde el celular** (22-dic, pedido de Chuy; guía `docs/CELULAR.md`): amplía el Telegram de la v13 con «Control completo». `core/remote_full.py` (`DESK_ONLY` = lo que nunca se hace desde lejos: AGREGAR ahí toda herramienta nueva que ejecute código, borre datos o abra ventanas; `clean` quita carpetas y claves de lo que va al teléfono; `files_of`; `send_intent` «mándame…»), `core/phone_link.py` (teléfono recordado en `<data_dir>/telefono.json`, token con DPAPI en Windows; `Awake`), `core/qr.py` (QR versión 4-L propio), `tools/phone_tools.py` (`<descargas>/Owen_telefono`: puntos, fotos, enviados), `mobile.Session` con `full/keep/field/share_files` y `restore`, `telegram_bot.Poller(persistent=True)` (envía en otro hilo, reintenta sin límite), `MobileDialog.handle_full/next_order/watch`, `RemoteTurn.decide_full/complete_full` (después de ejecutar vuelve a `_ask_model`, igual que el escritorio), `plugin._resume_phone`. WhatsApp pasó a «Otras conexiones»: Meta prohíbe asistentes generales de IA desde el 15-ene-2026. `voice.decode` usa PyAV directo (el `decode_audio` de faster-whisper falla con PyAV 19). Pruebas `pruebas/celular_t.py` y `pruebas/qgis_local/celular_t.py`. Falta probarlo con un bot real (el token lo pone Chuy).
- **2.67.1 Owen dentro de QField** (22-dic, Chuy lo prefirió a Telegram, que pasó a «Otras conexiones»; guía `docs/QFIELD.md`): `core/qfield_link.py` (servidor HTTP propio en la red local, puertos 47811–47820, sólo direcciones privadas; cifrado SHA-256 en modo contador + HMAC y X25519, el MISMO formato en `resources/qfield/cripto.js`: cambiar los dos a la vez), `core/chat_log.py` (copia en datos del chat; todo `add_*` nuevo de `ChatView` debe llamar a `_tell` o no se verá en el teléfono), `ui/qfield_dialog.py` (`Bridge.do_<orden>`, siempre en el hilo de QGIS), `resources/qfield/main.qml` (complemento de QField; `({}) /* ENLACE */` lo sustituye el servidor al entregar el ZIP). El QR es la dirección del ZIP: lo lee «Instalar complemento desde URL» de QField. `ChatDock._phone_turn` + `_desk_only`: lo que está en `remote_full.DESK_ONLY` sólo se acepta frente a QGIS. `_plan_card…isHidden()` y no `isVisible()`: el panel puede estar oculto. Pruebas `pruebas/qfield_t.py` y `pruebas/qgis_local/qfield_t.py` (con `OWEN_QML_PYTHON` abre el QML real en Qt 6). Falta probarlo en un teléfono.
- **2.65.0 geología del SGM** (22-dic, pedido de Chuy): las cartas engrosan cada falla repitiendo 3–14 copias de 0.24 pt; `core/structure_symbols.py` las junta (`merge_bundles`), encadena guiones y tramos (`thick_lines`), pone tipo por símbolo o rótulo, quita líneas de sección (`clean`) y voltea la línea para que sus marcas queden a la derecha (`orient`; QGIS dibuja ahí los dientes). `structures._chain` ya no pierde ramas; `_red` excluye el magenta (contactos). `measures` lee los símbolos de rumbo y echado; `core/datos_estructurales.py` arma la capa `datos_estructurales` dentro del mismo GPKG (regla de la mano derecha, azimut de cuadrícula), `core/sgm_datos.py` baja los informes (`Informe_b.jsp` → `mapserver…/InformesTecnicos/CartografiaWeb/T…PDF`), lee sus tablas y escribe BIBLIOGRAFIA_Owen.txt. `geo_style.style_measures` (SVG base64 por reglas; NO llamar `setIsElse(False)`: borra el filtro). `load_sgm_layers what="datos estructurales"`. G14-C67: 46 → 129 estructuras y 461 mediciones; G14-A61: 68 y 279. **Falta probar con informes reales**: mapserver.sgm.gob.mx no respondía ese día; el lector de tablas sólo se probó con PDF sintéticos. El pymupdf de conda pinta letras gigantes en estas cartas; el de pip (el de QGIS) no. Pruebas `pruebas/geologia_estructural_t.py` (38), `sgm_ml.py` (24 de capas), `pruebas/qgis_local/geologia_t.py`. `scripts/tr_curso_65.py`.
- **2.58.6 paquete único de entrenamiento v12** (22-dic): `preparar_mapas.py` (base `preparar_v12` de Codex + `familias_{mapas,atlas,animacion,cad}.py`) → 5,853 filas, examen de 75 casos; cuaderno definitivo `entrenamiento/owen_v12_colab.ipynb` (NO usar `training/owen_v12_colab.ipynb`). `ROUNDS` 32 para que quepa en T4 (como v8). Al publicar: `--min-plugin 2.58.6`. En Kaggle (Chuy no pudo entrenar ahí): `training/owen_v12_kaggle.ipynb` (busca solo el LoRA en `/kaggle/input`, baja el código fijo en `CODIGO` —cambiarlo si cambia el entrenamiento—, `train.py --max-hours 11` pausa antes del corte y continúa si se agrega la salida anterior como Input).
- **2.60.0 buscador mundial (v14)** (22-dic, pedido de Chuy; construida aparte de la v13 de Codex, guía en `docs/V14.md`): catálogo de 50 fichas `resources/catalogo_mundial.json` (metadatos, NO datos) + `core/world_catalog.py` (buscar, comparar, avisos antes de cruzar), `core/world_data.py` + `tools/world_fetch.py` (Overture PMTiles, cobertura anual, Hansen, JRC, VIIRS, HRSL; GDAL en otro hilo, se puede detener), `tools/world_zone.py` (lugar, capa, vista, coordenadas), `tools/world_tools.py` (`find_data_sources`, `compare_data_sources`, `download_world_data`), `core/services.py` + `tools/service_tools.py` (`connect_data_service`, `search_open_portal`), `ui/finder_dialog.py`. Reglas `providers/world_rules.py` («servicios» y «mundo» en `priority.py`); `understand.answered_zone` completa la petición con la respuesta a «¿De qué zona?». Overture: el acercamiento máximo cambia por tema (byte 101 del encabezado) y necesita GDAL 3.8 (QGIS ≥3.34). El contenedor sí alcanza estas fuentes; Nominatim y los servicios reales no. Falta plantilla de entrenamiento. Pruebas `pruebas/mundo_v14_ml.py` y `pruebas/qgis_local/mundo_v14_t.py`.
- **2.61.0 informes rastreables (v15)** (22-dic, pedido de Chuy: v15 a v18 cada una en su rama; guía `docs/V15.md`): `core/worklog.py` (bitácora por proyecto en `<data_dir>/bitacora/*.jsonl`; la llena `ToolRegistry.on_done`, sólo la llamada de afuera; herramientas que no aportan al método = `_SKIP`), `core/report.py` (puro: cifras [R#], límites, pendientes; NUNCA inventar lo que falta), `core/docx.py` (Word sin dependencias + HTML para el PDF), `tools/report_tools.py` (`write_report`, `check_report`, `work_log`, `clear_work_log`; `informe.json` guarda cada cifra con su clave para volver a medirla), reglas `providers/report_rules.py` (nivel general «informes»; «reporte por cada municipio» sigue siendo atlas). `review_tools`: `_check_clipped` y `_check_empty_pages`. Falta plantilla de entrenamiento. Pruebas `pruebas/informes_ml.py` y `pruebas/qgis_local/informes_v15_t.py`.
- **2.62.0 cambios entre fechas (v16)** (22-dic, rama aparte; guía `docs/V16.md`): `core/change.py` (puro + numpy: fechas, escenas STAC con respaldo leyendo las carpetas de `sentinel-cogs` (el catálogo no se alcanza desde el contenedor, las carpetas sí), `passes` junta cuadros del mismo día, `pairs` misma época, `classify`, `thin`, `shift`, `accuracy` = Olofsson 2014). `tools/change_tools.py` (`satellite_change`, `class_change`, `change_check_points`, `change_accuracy`; las registra rs_tools). OJO: desde el proceso 04.00 ESA suma 1000 a los valores (`earthsearch:boa_offset_applied` dice si ya se quitó); los techos blancos y la caliche dan MNDWI > 0: el agua además debe ser oscura en el infrarrojo medio; en matorral seco la obra nueva casi no baja el NDVI, se ve por el brillo. Reglas `providers/change_rules.py` («cambios_satelite», antes que «periodos»; si las imágenes ya están abiertas sigue siendo compare_periods). Probado con imágenes reales de Reynosa 2019-2024 y Cuitzeo. Falta plantilla de entrenamiento. Pruebas `pruebas/cambios_ml.py` y `pruebas/qgis_local/cambios_v16_t.py`.
- **2.63.0 procedimientos (v17)** (22-dic, rama aparte; guía `docs/V17.md`): `core/procedures.py` (puro: `RECORD` = pasos de la conversación con las capas que entraron y salieron; `build` los vuelve entradas + pasos; `{paso-2.1}` = primera capa del paso de dos antes, relativa; `check` revisa archivos ajenos; `fill`, `resolve`), `tools/procedure_tools.py` (8 herramientas, las registra general_tools; `snapshot`/`finish`/`advance` rodean cada paso en `chat_dock._next_step`), `ui/procedures.py` (Automatizar › Mis procedimientos; sólo escribe la petición en el chat). `toolset.expand` desarma `run_procedure` antes de la tarjeta y lanza `Clarification` si falta algo (el agente pregunta). `guards.check_steps` no compara las palabras de la petición cuando dice «procedimiento» (son su nombre). Herramienta nueva que ejecute código, SQL o borre: agregarla a `procedures.FORBIDDEN`; parámetro nuevo que nombre una capa: a `_LAYER_KEYS`. Reglas `providers/procedure_rules.py` (primera de «general»). Falta plantilla de entrenamiento. Pruebas `pruebas/procedimientos_ml.py` y `pruebas/qgis_local/procedimientos_v17_t.py`.
- **2.64.0 reconocer objetos (v18)** (22-dic, rama aparte; guía y medición real en `docs/V18.md`): `core/objects.py` (puro: `trace` = polígonos rectos desde la máscara, `match`/`scores`/`sweep` = aciertos por IoU o por punto, `wilson` = margen, `order` = primero los menos seguros, `REVIEW` = objeto en revisión), `tools/object_tools.py` (`evaluate_objects`, `review_objects`, `finish_object_review`; las registra geoai_tools; capas en `<descargas>/Objetos` con `clase`, `confianza`, `area_m2`, `revision` y la zona analizada como propiedad de la capa), `run_ai_model` ganó `output` y `min_area` y para edificios y caminos entrega polígonos. Reglas `providers/object_rules.py` («objetos», antes de «resultado»); durante la revisión «correcto/incorrecto/siguiente» son respuestas. SpaceNet 2: F1 84–91 % en Las Vegas, 35–60 % en Jartum, 0–34 % en Shanghái: no prometer que sirve en cualquier ciudad. Falta plantilla de entrenamiento. Pruebas `pruebas/objetos_ml.py` y `pruebas/qgis_local/objetos_v18_t.py` (modelo falso en `sys.modules["onnxruntime"]`).
- **2.68.0 todo junto** (22-dic): une #142, #149–#157 (v13 a v18, QField y Telegram, varios mapas, geología). Cruces arreglados: en `router.select_tools` las herramientas de mapas terminados usan la categoría interna `_terminados` («mapas» es la de las pestañas: antes se tapaban y el modelo no recibía su descripción); `router.tab_tools` las describe si el proyecto tiene varios mapas; `procedures.FORBIDDEN`, `worklog._SKIP` y `remote_full.DESK_ONLY` conocen las herramientas de las otras ramas. Comparadas 2,827 frases contra las dos uniones previas: ninguna cambió de forma inesperada.
- **2.68.1 geología del SGM** (22-dic, marcas de Chuy sobre la imagen «Antes»: todas ya salían en 2.65.0): `structure_symbols._heads` distingue punta de flecha y diente por el asta (`shaft`); `continue_axes` da tipo a los tramos de eje sin símbolo por el vecino que siguen (fuente «continuacion») o por su rótulo horizontal; `_section_end`/`_end_bars` quitan remates de sección y barras |——|. Datos estructurales: `datos_estructurales.choose` = manda el PDF del informe, los símbolos de la carta sólo si no trae (`data_from`= informe|carta|ambos; capa «… (símbolos de la carta)»). `sgm_datos.download_reports` usa los PDF que la persona bajó (Descargas, Downloads o `SGM_Cartas/<CLAVE>/informes`). mapserver.sgm.gob.mx seguía rechazando conexiones, también desde su PC: el lector de tablas sigue sin probarse con un informe real.
- **2.68.3 Conexiones e iconos** (22-dic, pedido de Chuy; sólo interfaz): el menú «Conexiones» (`data_hub.connect_button(…, sections)`) reúne datos, teléfono (QField, Telegram, WhatsApp) y Priorizar sitios; ya no existe `agent_btn`. Conexión nueva = agregarla en `chat_dock` a esas secciones y su icono en `data_icons.BADGES` (dibujo propio, no el logotipo). `data_hub.mark(boton, clave, estado)` pone verde el enchufe. `plugins_dialog.plugin_icon` usa el icono del propio complemento (sólo de dentro de su carpeta) y `menu_icons` el de cada acción. Ventana nueva: encabezado con `widgets.DialogHead` y, al final, `widgets.finish(self, t, ((boton, icono), …))`. Traducciones en `<idioma>.v2683_conexiones.json`.
- **2.68.2 entrenamientos v12 a v18** (22-dic, pedido de Chuy: todos en Colab y en un solo lugar): carpeta `entrenamiento/` = un cuaderno por versión, `owen-entrenamiento.zip` (los cuadernos lo bajan solos) y LEEME con el orden. La escribe `training/hacer_cuadernos.py`: NO editar los cuadernos a mano; volver a correrlo si cambian `training/` o las herramientas (antes, `export_specs_mock.py`). `training/versiones.json` = familias que estrena cada versión y `refuerzo` (repasa el doble lo que bajó en la anterior); `preparar_mapas.py --version vN`; familias nuevas `mundo, informes, cambios, procedimientos, objetos, geologia` con piezas de `ejemplos.py`. Celular/QField/Telegram no registran herramientas: nada que entrenar. Se entrenan una por una y se ajusta con cada `resultado.json`; al publicar, `--min-plugin` = el que imprime el cuaderno. `translate_dataset.py` tiraba los ejemplos escritos a mano en en/pt/fr (en todas las versiones hasta v11): corregido con la marca `traducida`. Las plantillas de `extra_templates.py` salen de las reglas: una regla nueva que atrape sus frases rompe la preparación (pasó con geología y con el buscador mundial). `router.task_tools` describe al modelo (API 2) las herramientas que se piden sin nombrar su tema («¿cuánta gente vive en Quito?», «ése no es»): herramienta nueva → agregarla ahí; lo exige `pruebas/aprende_mapas_ml.py`. Nunca corridos en Colab.
- **2.68.4 el congelamiento de QGIS en Windows** (22-dic, visto con la batería real): dos descargas mundiales seguidas lo trababan. Causa: un hilo que usó `/vsicurl` y termina con sus conexiones abiertas; GDAL las cierra con el cargador de DLL de Windows tomado y ya no se puede crear otro hilo ni importar un módulo (en Linux no pasa). **Todo hilo propio que use la red de GDAL termina con `background.close_connections()`** (ya lo hacen `run_function`, `source_tools._in_thread` y `world_fetch.wait`: usar uno de ésos, no `threading.Thread` suelto). Probado 3 de 3 en su PC; sin el arreglo, 2 de 2 se congelan. Para reproducir algo así sin cerrar su QGIS: proceso aparte con `python3.exe`, `faulthandler.dump_traceback_later` y la salida en un archivo. Es la causa probable del cierre con el CEM del 15-dic. Prueba `pruebas/hilos_red_t.py`.

- **2.69.0 manual de Owen** (23-dic, pedido de Chuy: «que sea un buen manual» y que se actualice con cada entrega): capítulos en `owen/resources/manual/NN_*.md` (encabezado con `titulo, icono, grupo, resumen, herramientas`; texto entre `` ` `` = petición que se pulsa y pasa al chat: rutas y teclas van en **negritas**; `{{atajos}}`, `{{modos}}`, `{{funciones}}` y `{{novedades}}` se llenan solos, las novedades con el changelog de `metadata.txt`), `core/manual.py` (puro: buscar, Markdown → HTML, `wants` = «abre el manual»), `ui/manual_view.py` (`ManualView` en Configuración › Manual, `ManualDialog` aparte, `write_pdf`). `pruebas/manual_ml.py` falla si una herramienta de `tool_specs.json` no está en ningún capítulo, si una petición de ejemplo deja de entenderse o si `manual.REVISADO` no es la versión X.Y actual. Capturas: `scripts/capturas_manual.py`. Sólo en español por ahora. `scripts/tr_curso_69.py`.
- **2.69.1 fallas de la batería en Windows** (23-dic): `QgisTools.loaded_order` = capas que agregó una herramienta (señal `layersAdded` durante `execute`); con nombres repetidos `resolve_layer` toma la última y sólo pregunta si las puso la persona. `global_rasters.scene` devuelve una LISTA de juegos de bandas (varias escenas del mismo día si la zona cae entre dos cuadros). Batería: 121 casos, 109 bien la primera vez; se corre con `owen.core.bateria_real.start`. `registry.quiet` calla «Seleccionar transformación» de QGIS mientras trabaja una herramienta (dejaba a Owen detenido) y devuelve el ajuste al terminar. Prueba `pruebas/qgis_local/repetidas_t.py`.
- **2.69.2 frases vistas al escribir el manual** (23-dic): `world_rules._STACK` («hasta arriba» no es un lugar), `translate_rules._order_phrase` (ordenar capas en en/pt/fr), `lab_rules.dissolve_by_intent`, «ageb» en `vocabulario_sig.txt` (el corrector lo cambiaba), `course_analysis._uses_flood_layer` («zonas inundables» como capa del proyecto) e inundación por municipio en `riesgos_rules`. Comparadas 6,486 frases contra la 2.69.0: cambiaron 5, todas buscadas. Pruebas `pruebas/frases_manual_ml.py`. `scripts/tr_curso_70.py`.
- **2.70.0 diagrama de pasos** (23-dic, pedido de Chuy: «el equivalente de model builder», como mapa mental; guía `docs/DIAGRAMA.md`): `core/diagram.py` (puro; `LIVE` = diagrama de la conversación; una caja = un paso, `{sale-3.1}` = primera capa que dio la caja 3; `compile` lo pasa a `{paso-N}` y `records` a procedimiento; `wants` = «abre el diagrama», se atiende en `chat_dock` antes del modelo), `tools/diagram_fields.py` (datos de cada caja: herramienta u algoritmo; `_MAKES` = herramientas que dan una capa: AGREGAR ahí las nuevas para que se dibuje su resultado antes de ejecutar), `ui/diagram.py` + `ui/diagram_items.py` (panel inferior, formulario, buscador, conectar con el ratón). Ejecutar SIEMPRE pasa por `ChatDock.run_diagram` → la tarjeta y `_run_steps` del chat; `_next_step` avisa a `LIVE` (start/done/fail). Lo de `procedures.FORBIDDEN` se ve pero no se ejecuta ni se edita. No registra herramientas: nada que entrenar. «Abrir en el Modelador» usa `registry.build_model` (en QGIS 4.4 `iface.openModelDesigner`). Un `QWidget` propio necesita `WA_StyledBackground` para pintar su fondo. Pruebas `pruebas/diagrama_ml.py` y `pruebas/qgis_local/diagrama_t.py` (3.28 y 4.4, con ratón simulado). `scripts/tr_curso_71.py`. 2.70.1 (pregunta de Chuy): `diagram.wants_run` = «ejecuta el diagrama» desde el chat; «hazlo/ejecútalo» sólo si el panel está a la vista con cajas pendientes y Owen no acaba de preguntar algo (`ChatDock._diagram_waits`). El diagrama se guarda en el proyecto (`Diagram.dump/restore`, entrada `owen/diagrama`; `_saved_box` valida porque el archivo puede ser ajeno y la marca `foreign` obliga a enseñar la tarjeta la primera vez) y con nombre como procedimiento (`grupos` = franjas; `wants_save`). Una conversación nueva ya no lo vacía. 2.70.2: `_FROM_DONE` = «haz un diagrama de lo que hiciste».
- **2.71.0 trazar carreteras y vías férreas** (23-dic, pedido de Chuy: «con todo lo que las normas piden»; guía en el manual, `14b_trazos.md`): `core/route_norms.py` (puro: valores con su fuente en `SOURCES`; clases «norma», «referencia» y «criterio»; `road`, `rail`, `cant`, `spiral`, `widening`, `sheet`; `LAST` para «ahora a 60 km/h»), `core/route_design.py` (numpy: ruta por costo → curvas con espiral → rasante → secciones; `review` mide el eje YA terminado, no la tabla), `tools/route_tools.py` (`design_route`, `route_standards`; `<descargas>/Trazos/<nombre>` con GPKG, DXF 3D, perfil, CSV y memoria), reglas `providers/route_rules.py` (general «trazo», después de «sitios»; sin extremos pregunta y `understand.answered_route` completa). `understand._ROUTE` conserva los nombres de lugares y `_VERBATIM` «tipo D» (el corrector los cambiaba). Cotejado con el PDF del Manual 2018 (la SICT lo quitó de su sitio; copia en rosarito.gob.mx): la tabla III.13 (p. 185) resume todo; «le ≥ 6 VP» de la p. 36 es errata de 0.6 VP. En México no hay pendiente máxima oficial de vía férrea: se usan AREMA, Amtrak y Ferromex y se dice. No incluye el tipo E, alta velocidad (>177 km/h), entronques ni estaciones. Entrenamiento: `training/familias_trazos.py` (v18). Pruebas `pruebas/trazo_ml.py` y `pruebas/qgis_local/trazo_t.py` (3.28 y 4.4). Probado con terreno real de Copernicus (60 y 92 km, ~30 s); Nominatim y Overpass sólo simulados. `scripts/tr_curso_72.py`.
- **2.71.1 archivos abiertos en Windows** (23-dic, batería real con la 2.70.2: 114 de 121; las otras, 2 corregidas aquí, 1 que dependía de una de ellas, 1 del servidor del DANE y 3 sin la capa que piden): QGIS conserva abierto 60 s el archivo de una capa que ya se dibujó, aunque se quite del proyecto; `background.release(capas)` lo suelta al momento (`dataProvider().reloadData()` antes de quitarla) y `background.free_file(ruta)` devuelve dónde escribir («_2» si otra ventana lo tiene). **Toda herramienta que vuelva a escribir un archivo que pudo quedar abierto usa `free_file`**, no `removeMapLayer` + `os.remove`. `report_rules` quita los nombres de capas antes de revisar `_NOT`.
- **2.71.2 «carta de geología»** (23-dic, petición real de Chuy: «descarga la carta de geologia de mexico G14-C73» → ninguna regla la entendía y el modelo eligió CONABIO): `sgm_rules.spoken` pasa «carta de geología», «la geología de <clave>» y «carta minera» a «carta geologica»; la regla de INEGI acepta la clave con guion cuando no se dice geología.
- **2.71.3 lugares del trazo** (23-dic, probado en Windows con OpenStreetMap real: carretera Victoria–Jaumave 116 s, vía férrea Reynosa–Matamoros 85 s, las dos cumplen): `route_tools._best_place` = primero México, la población antes que el municipio (Nominatim pone primero el centro del municipio) y, si no está, «Ciudad <nombre>»; si sólo hay municipio, lo avisa. Además, el OpenBLAS 0.3.20 de QGIS 3.28 en Ubuntu calcula mal `A.T @ B`, `inv`, `solve` y `cholesky` en procesadores con AVX512-BF16 (salió como falla intermitente en GitHub): en `route_design` usar `_product` e `_inverse`, que comprueban el resultado. Para reproducirlo: numpy 1.21.5 + libopenblas 0.3.20 de conda-forge y `OPENBLAS_CORETYPE=Cooperlake`.
- **2.71.5 QField: sólo escanear** (23-dic, primera prueba de Chuy con su teléfono): su Wi-Fi estaba como red PÚBLICA y Windows guarda «permitir en privadas, bloquear en públicas»; bloquear gana a cualquier permiso. `core/win_network.py`: lee las reglas del registro (al momento) y el tipo de red con PowerShell por ruta completa (no está en el PATH de QGIS; tarda segundos, siempre en otro hilo); `allow_phone` pide permiso de administrador (ventana de Windows) y crea la regla `OwenQField` (QGIS, puertos 47811-47820, misma red o Tailscale) y DESACTIVA, no borra, las que lo bloquean. `QFieldDialog.waits` = falta el permiso: no abre el servidor ni enseña el código hasta tenerlo. En QField los complementos están en menú lateral › ⋮ o, en otras versiones, en Configuración › General › Interfaz de usuario. `scripts/tr_curso_73.py`.
- **2.71.6 un solo Owen con layouts en pestaña** (23-dic, pedido de Chuy): salían dos porque cada diseñador crea su `_Surface`. Ahora `plugin._one_owen` esconde (sin borrar su conversación) la del layout incrustado y lo atiende el panel principal; un layout en su propia ventana conserva la suya. En `ChatDock`, `own_layout` = el panel vive en un diseñador; `layout_target` = sobre qué trabaja (el principal sigue la pestaña con `_follow_view`, nunca a media petición; `_work_layout` prefiere el layout recién creado): para esconder algo por ser panel de diseñador usar `own_layout`. Avisos de cambio de pestaña: `maps.watch`, `active_layout`, `is_embedded`. Lo que deba seguir visible en un layout lleva la propiedad `owen_chat`. `_move_layout_to_screen` ya saca de verdad la ventana. Prueba `pruebas/qgis_ventana/un_owen.py`. `scripts/tr_curso_74.py`.
- **2.71.7 inicio de QField** (23-dic, Chuy: «así tengo que entrar a un proyecto y no me gusta»): `main.qml` pone el botón `owenHome` en `mainWindow().contentItem` cuando otra pantalla tapa la barra de complementos (`covered()`: `welcomeScreen` si QField lo expone con ese nombre —sin confirmar en el teléfono— o `childAt` sobre el botón de la barra). El teléfono sólo se actualiza escaneando de nuevo. Prueba con PySide6: `OWEN_QML_PYTHON`. Reúne #166, #167 y #168.
- **2.71.8 chat de QField con teclado** (23-dic, captura real de Chuy): Android recorre TODA la ventana si el teclado va a tapar el cuadro (se lleva el encabezado) y además se sumaba nuestro hueco. Ahora `panel.type()` sube el cuadro primero (`reserved`, `keysUsual`) y luego pide el teclado. QField usa el estilo Material: no usar `TextArea`, `Button` ni la raya de `TabBar` tal cual; `pruebas/qfield_app.py` corre con Material y con teclado simulado (`touch`, `keysShown`, `keysHeight`).
- **2.72.0 escenas 3D** (23-dic, pedido de Chuy: un modelador como el de ArcGIS Pro, con paredes en los bordes y escenas muy grandes, acoplado a las pestañas): parte de la pestaña 3D de su complemento Simbología Avanzada 0.9.2 (sólo está en su PC, nunca se subió); las herramientas de su Multimap Layout 1.6 (paredes, terrazas, curvas) no aparecieron en ningún disco y se rehicieron. `core/scene3d.py` (puro: STL, GLB, página web `resources/visor3d.html`), `core/symbol3d.py` (simbología 3D de una capa, propiedad `owen/simbolo3d`), `tools/scene_view.py` (`Book` = escenas del proyecto, entrada `owen/escenas_3d`; usa la vista 3D de QGIS ≥3.42), `tools/scene_relief.py`, `tools/scene3d_tools.py` (view_3d, export_3d, relief_3d, style_3d), `multimap/scene_page.py` (pestañas `scene:<id>`), `ui/panel_3d.py`, reglas `providers/scene3d_rules.py` (general «escena3d»; `S.LAST` = escena abierta para «ahora desde el norte»). OJO con el 3D de QGIS: la escala vertical multiplica la Z de los POLÍGONOS pero no la de las líneas (por eso las curvas son cintas) ni la extrusión (config `scaled`); crear la vista con el proyecto vacío lo traba (`_framed`); soltar una capa que la vista usa lo cierra (`_later`); al volver a la pestaña hay que mover la cámara (`_repaint`). Entrenamiento `training/familias_escenas3d.py` (v18). Pruebas `pruebas/escena3d_ml.py`, `pruebas/qgis_local/escena3d_t.py` y `pruebas/qgis_ventana/escena.py`. Probado en Linux con terreno real de 560 km; falta en Windows. `scripts/tr_curso_75.py`.
- **2.75.0 geomorfología de cuencas en Excel** (24-dic, pedido de Chuy: un Excel como el suyo de La Virgen, El Azufre y Los Chanos, «mejorado, conservando todas las gráficas»): `core/basin_excel.py` (puro + openpyxl: `compute` y `write`/`blank`; TODO en fórmulas; hojas Resumen, una por cuenca y Guía; celdas amarillas = datos), `core/basin_net.py` (puro: Strahler, cauce principal, perfil), `tools/basin_tools.py` (`basin_geomorphology`; `perimeter` quita los escalones de un contorno sacado de ráster: medía hasta 27 % de más y también lo usa `basin_morphometry`), reglas `providers/basin_rules.py` (general «geomorfologia», antes de «terreno_local»; un dato suelto como «el índice de Gravelius» sigue en course_hydro). La Hmp por suma simple de su libro queda como fila aparte: sobreestima 40–80 m; la buena usa trapecios. El tipo de cuenca y el patrón de drenaje los escribe la persona. El libro va en español. OJO: un texto de los datos que empieza con «=» se guarda como texto (`_safe`). Comprobado con sus 3 cuencas y con una real de Copernicus; las gráficas se vieron en LibreOffice, falta Excel. Entrenamiento `training/familias_cuencas.py` (v18). Pruebas `pruebas/cuencas_excel_ml.py` y `pruebas/qgis_local/cuencas_excel_t.py` (3.28 y 4.4). `scripts/tr_curso_78.py`. Las versiones 2.73.0 (Simbología) y 2.74.0 (John Nelson) son de otros hilos y no se han unido.
- **2.76.0 la escena 3D con el orden de ArcGIS Pro** (24-dic, pedido de Chuy: «que se ponga como pestaña, junto a Catálogo… y la interfaz igualita a ArcGIS Pro»): botón «Escena» en la barra de pestañas y menú en «+» (`manager._new_menu`, `new_scene`, `open_scene`); con una escena a la vista se esconden las barras y paneles de QGIS (`_hide_main_chrome(menu=True)`). `multimap/scene_page.py` = página; `scene_ribbon.py` = cinta (compacta grupos si no cabe); `scene_contents.py` = Contenido; `scene_navigator.py` = navegador; `scene_icons.py` = dibujos propios (no los de Esri). `Book` (scene_view.py): `create` escena vacía que pregunta su zona (`ask_zone`), `make` ejecuta `view_3d` sobre ella (`target`); una escena sin `dem` no se guarda ni cuenta en `current()`. La cinta usa las acciones de la vista de QGIS por nombre (`m3DAction…`, `book.action`). OJO: la vista 3D es una ventana nativa encima de TODA la ventana: nada normal se ve sobre ella; por eso el navegador es una ventanita `Tool` sin marco que la sigue. `QLayout.activate()` después de cambiar botones o el ancho sale viejo. Los ejes de colores de QGIS no se pueden quitar desde Python. Pruebas `pruebas/qgis_ventana/escena.py`. `scripts/tr_curso_79.py`. No hay herramientas nuevas.
- **2.76.1 barra lateral Owen | Catálogo** (24-dic, pedido de Chuy: «ir limpiando la interfaz»): sin iconos de tabla ni de Catálogo en la barra de pestañas. La tabla se abre abajo con F6 o el menú de la capa (dónde abre: Complementos › Owen › Al abrir una tabla). `side_tab.add_tab` = otra pestaña vertical; `plugin.alternate(surface)` esconde el otro panel y lo pone en el mismo hueco. OJO: con dos paneles en el mismo hueco `visibilityChanged` no avisa al mostrarlos: usar `_WhenShown`. Pruebas `pruebas/qgis_ventana/ui.py`.
- **2.76.2** (24-dic, vista en su Windows): en QGIS 4.0.2 las acciones y barras de la vista 3D no tienen `objectName` (en 4.4 sí). `Book.action` las busca por su texto (`scene_view.ACTION_TEXT`, traducido con el contexto `Qgs3DMapCanvasWidget`); acción nueva de la cinta → agregarla ahí. Probado ahí: escena del Volcán de Colima, sombras, navegador, medir, e ir al mapa y volver.

## Al terminar un cambio
0. Corre `python3 scripts/correr_pruebas.py` (las mismas pruebas corren solas en cada PR en GitHub Actions).
0. **Actualiza el manual en la misma entrega** (regla de Chuy): lo nuevo o lo que cambió, en su capítulo de
   `owen/resources/manual/`, con ejemplos que Owen entienda; cada herramienta nueva, en `herramientas:` de ese capítulo;
   si cambió la interfaz, vuelve a tomar las capturas con `scripts/capturas_manual.py`. Al subir la versión X.Y, repasa
   el manual y pon esa versión en `REVISADO` (`owen/core/manual.py`). No cambies `REVISADO` sólo para que pase la prueba.
1. Sube versión y changelog en `owen/metadata.txt` (sólo Chuy o su sesión; los colaboradores no).
2. `python3 scripts/package.py`.
3. Commit y push; envía los ZIP al usuario y recuérdale reiniciar QGIS.
