# Owen 🦉 — contexto para Claude (léelo antes de trabajar)

Actualizado: 14 de diciembre de 2026 · Complemento **2.27.0** · Modelo publicado **v6**

## 1. Qué es Owen
Complemento de QGIS con un asistente de IA **local y gratuito** (sin claves de API, sin cuentas; después de la
primera descarga funciona sin Internet). Es un chat que ejecuta tareas GIS con herramientas tipadas de PyQGIS
(~212 herramientas). Funciona en español, inglés, portugués y francés. Licencia GPL v2+.

- **Autor:** Jesús Mora (Chuy), geógrafo y cartógrafo en Reynosa, Tamaulipas; da clases de cartografía.
- **Repositorio del complemento:** `ChuyMap07/owen` (público). `owen/` = el complemento, `training/` = entrenamiento,
  `pruebas/` = pruebas, `scripts/package.py` genera `dist/owen-X.Y.Z.zip` y `dist/owen-entrenamiento.zip`.
- **Repositorio de modelos:** `ChuyMap07/owen-modelos` (`catalog.json` + releases con el GGUF, los ONNX y ruedas de Windows).
- **El archivo `CLAUDE.md` del repositorio tiene el historial técnico completo, versión por versión.** Si el proyecto
  tiene el repositorio conectado, léelo primero; este documento es el resumen.

## 2. Cómo trabajar con Chuy (reglas)
1. Siempre en **español**. No es programador: explicaciones claras, **pasos numerados** y **archivos listos**
   (ZIP del complemento, cuaderno de Colab).
2. **Versión nueva en cada entrega** (subir versión y changelog en `owen/metadata.txt`) y recordarle **reiniciar QGIS**.
3. **Borrar sólo con su permiso** (archivos de su computadora, carpetas de prueba, ZIP viejos).
4. Nunca pedir ni guardar la CLAVE del Apps Script (informes de fallos) ni manejar sus contraseñas o su cuenta OSGeo.
5. Las releases de GitHub las crea él en la web; la sesión no puede.
6. AI Agent de TerraLab (GPL) inspiró ideas, pero su mascota, logo y nombre son marcas suyas: **nunca copiarlos**.
7. Instalar = reemplazar la carpeta del complemento y **reiniciar QGIS** (recargar en caliente cerró QGIS una vez).

## 3. Su equipo
- **QGIS 4.0.2 (Qt6) en Windows**, pantalla al 150 %. Carpeta de descargas de Owen: `D:/Descargas`.
- Complementos: `C:\Users\jesus\AppData\Roaming\QGIS\QGIS4\profiles\default\python\plugins\owen`.
- Entrena en **Google Colab** (casi siempre T4).
- Tiene un servidor **MCP IA** dentro de QGIS para que Claude ejecute PyQGIS (Complementos › MCP IA › Iniciar).

### Lecciones al probar por MCP
- **Nunca** dejar red ni `time.sleep` largos en el hilo principal: el servidor MCP se cae. Las pruebas largas van en
  `threading.Thread`, guardando el resultado en `builtins`, y se consultan después.
- La primera llamada a `plugins['owen'].toggle(True)` a veces no crea el panel; repetirla.
- Para instalar: copiar el ZIP a `Descargas`, extraerlo, reemplazar la carpeta `owen`, salir de QGIS con
  `iface.actionExit()` y volver a abrirlo.

## 4. Arquitectura (resumen)
- **Híbrido:** primero reglas deterministas (`owen/providers/*_rules.py`, con traducción de en/pt/fr a español en
  `translate_rules.py`). Si ninguna regla aplica, decide el modelo local (Qwen 1.7B afinado, GGUF con llama.cpp).
- **Herramientas** en `owen/tools/*_tools.py`, registradas en `qgis_tools.py`; un enrutador (`core/router.py`) elige qué
  categoría de herramientas ve el modelo.
- **Interfaz:** `ui/chat_dock.py`, `ui/theme.py` (diseño del usuario), `ui/sources_dialog.py` (Fuentes de datos).
- **Traducciones:** `scripts/tr_curso_N.py` + `python3 scripts/merge_tr.py`.
- **Entrenamiento incremental:** plantillas `course_*` en `training/extra_templates.py`; `train.py --init-adapter`
  desde el LoRA anterior; al final compara versiones e imprime «¿OLVIDÓ ALGO?».

## 5. Qué hace hoy (2.27.0)
- Tareas GIS generales por chat (buffers, simbología, reproyección, consultas, etc.) con revisiones antes y después.
- **Fuentes de datos oficiales:**
  - INEGI: cartas topográficas, índice 1:50 000 y descarga por área.
  - SMN-CONAGUA: estaciones y normales climatológicas.
  - Clima: climogramas (también en Excel), clasificación Köppen-García explicada y mapas raster de climas.
  - SGM: cartas geológico-mineras vectorizadas desde el PDF.
  - Otros países, por hoja: Colombia (IGAC), Brasil (IBGE), Perú (IGN) y Argentina (IGN).
    - Índices completos dentro del complemento; abren en menos de 1 s.
    - Se pueden seleccionar hojas en el índice y descargarlas.
- Paletas de color de Sanzo Wada (348 combinaciones).
- Modelo v6: herramientas 90.7 %, argumentos 78.7 % (autoexamen).

## 6. Pendientes
1. **Entrenar la v7.** Desde v6 se añadieron estas plantillas:
   - paletas de Wada;
   - `load_sgm_layers`;
   - otros países;
   - índices y descarga de hojas seleccionadas;
   - peticiones encadenadas.

   Mismo esquema incremental, partiendo de `owen-entrenamiento-v6/owen-1.7b-v6-lora` en su Drive.
2. **Costa Rica (SNIT):** su servidor rechazó la conexión; falta buscar otra entrada.
3. **Temas de servidores que no responden:**
   - Perú: localidades, construcciones y vegetación.
   - Colombia: ríos del servicio 1:25 000.

   Hoy Owen los marca «No se pudo» y sigue con los demás.
4. **Avisar «Actualiza el complemento»** cuando el modelo pida una herramienta que esa versión no tiene (Chuy dijo
   «quizá más adelante»).
5. **Publicar en el repositorio oficial de complementos de QGIS** (con su OSGeo ID; lo hace él).
6. **Complemento hermano Geología MX** (repositorio `geologia-mx`).
7. **Otros países de su lista sin revisar:** Bolivia, Chile, Ecuador, El Salvador, Guatemala, Nicaragua, Panamá,
   Paraguay, Uruguay y Venezuela.
8. **Limpieza, con su permiso:** `C:\Users\jesus\Downloads\owen_indices`, ZIP viejos en Descargas, y las carpetas de
   prueba `D:\Descargas\IGN_Peru`, `IGN_Argentina` e `IGAC_Colombia`.

## 7. Pruebas (correr antes de entregar)
- **Con `python3 pruebas/<nombre>.py`:**

  | Prueba | Resultado esperado |
  |---|---|
  | `paises_ml` | 52 |
  | `conexiones_ml` | 52 |
  | `descargas_ml` | 42 |
  | `sgm_ml` | — |
  | `smn_ml` | 41 |
  | `clima_ml` | 35 |
  | `paletas_ml` | 34 |
  | `cov_ml` | 237 OK |

- **Con `PYTHONPATH=.`:** `inegi_t`, `sgm_t`, `smn_t`, `clima_t`.

## 8. Al terminar un cambio
1. Subir versión y changelog en `owen/metadata.txt`.
2. Ejecutar `python3 scripts/package.py`.
3. Correr las pruebas.
4. Hacer commit y push.
5. Enviarle el ZIP y recordarle reiniciar QGIS.
6. Anotar el cambio en `CLAUDE.md`.
