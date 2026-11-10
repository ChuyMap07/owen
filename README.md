# Copiloto: asistente de IA local y gratuito para QGIS

Copiloto añade una **pestaña lateral «Copiloto»** en el borde derecho de QGIS. Al pulsarla se abre o se cierra un
chat donde puedes pedir tareas en español: «pinta México de verde», «buffer de 500 m a escuelas»,
«oculta la capa ríos», «¿cuántas entidades tiene municipios?». El asistente las ejecuta con
**herramientas controladas de PyQGIS**.

- **Todo se instala desde el complemento.** No hace falta Ollama, ni claves de API, ni cuentas, ni otros programas.
  La primera vez descarga el motor (llama.cpp, unos 30 MB) y un modelo pequeño. Después funciona **sin Internet**.
- **Ligero.** Las órdenes comunes las resuelve un motor de reglas que no ocupa espacio. Para el resto basta un
  modelo de ~1.1 GB, que es el recomendado para equipos con 8 GB de RAM.
- **Privado.** Tus datos no salen del equipo.
- **Tú decides.** Los cambios se muestran como un plan, se ejecutan solo si los confirmas y se pueden deshacer
  pidiendo «deshaz».
- **Aprende con el uso.** Recuerda localmente las peticiones que funcionaron y las usa como ejemplos.
  Además, se pueden añadir modelos más capaces sin reinstalar el complemento (ver [docs/MODELO.md](docs/MODELO.md)).

> Estado: **v0.3, experimental.** Hoja de ruta en [docs/PLAN.md](docs/PLAN.md).

## Instalación

1. Ejecuta `python scripts/package.py`. Se genera `dist/copiloto-0.3.0.zip`.
2. En QGIS: *Complementos → Administrar e instalar complementos → Instalar a partir de ZIP*.
3. Pulsa la pestaña **Copiloto** a la derecha. La primera vez se abre la configuración:
   elige el modelo (se marca el recomendado según tu RAM), pulsa **Instalar** y espera a que termine la descarga.
   La descarga se puede cancelar y reanudar.
4. Mientras tanto, o si prefieres no descargar nada, el **modo reglas** ya funciona.

### Modelos disponibles

| Modelo | Descarga | RAM recomendada | Para qué |
|---|---|---|---|
| Mínimo: Qwen3 0.6B | 0.64 GB | 4 GB | Órdenes simples |
| **Ligero: Qwen3 1.7B** | **1.1 GB** | **6–8 GB** | **Recomendado con 8 GB** |
| Equilibrado: Qwen3 4B Instruct | 2.5 GB | 12 GB | Tareas de varios pasos |

### Instalación sin Internet

Copia el motor en `copiloto/bundled/runtime/` (la carpeta descomprimida de llama.cpp) y el `.gguf` en
`copiloto/bundled/models/`. Después ejecuta `python scripts/package.py --offline`. El ZIP resultante no descarga nada.

## Qué sabe hacer

| Herramienta | Qué hace | ¿Pide confirmación? |
|---|---|---|
| `list_layers`, `inspect_layer`, `sample_distinct_values` | Capas, campos, SRC, conteos y valores | No |
| `find_features` | Busca un texto en todas las capas sin importar acentos ni mayúsculas, con tolerancia a errores | No |
| `zoom_to_features`, `select_features`, `set_layer_visibility` | Cambia la vista o la selección | No |
| `color_features`, `set_layer_color` | Pinta entidades o capas completas y conserva el resto del estilo | **Sí** |
| `set_layer_filter`, `clear_layer_filter` | Filtra la capa sin borrar datos | **Sí** |
| `run_processing` | Buffer, centroides, disolver, reproyectar, reparar, recortar, intersección y extraer. El resultado es siempre una capa temporal nueva | **Sí** |
| `extract_to_new_layer` | Crea una capa nueva con las entidades elegidas (por ejemplo, solo Tamaulipas) | **Sí** |
| `list_layouts`, `set_layout_page_size`, `add_layout_guides`, `create_layout`, `open_layout` | Layouts: tamaño de hoja (carta, oficio, A4…), guías a X mm de los bordes, crear y abrir | **Sí** (abrir: no) |
| `undo_last_change` | Deshace el último cambio del asistente | **Sí** |

El modelo **no puede ejecutar código Python arbitrario**: solo puede llamar a estas herramientas, y cada llamada se valida antes de ejecutarse.

## Cómo funciona

```
Pestaña «Copiloto» ─► ChatDock ─► Agent (protocolo JSON) ─► HybridProvider [hilo aparte]
                                                    ├─ RulesProvider (0 MB, primero)
                                                    └─ LlamaCppProvider ─► llama-server local (127.0.0.1)
       resultados ◄─ ToolRegistry (valida) ─► QgisTools (PyQGIS, hilo principal)
```

| Carpeta | Contenido |
|---|---|
| `copiloto/core/` | Agente, protocolo, prompts, texto y memoria (código puro, se prueba sin QGIS) |
| `copiloto/providers/` | `rules.py`, `hybrid.py`, `llamacpp.py` (motor integrado) y `ollama.py` (opción avanzada) |
| `copiloto/installer/` | Descargas reanudables con verificación SHA-256, catálogo y datos del equipo |
| `copiloto/tools/` | Registro de herramientas y sus implementaciones en PyQGIS |
| `copiloto/ui/` | Pestaña lateral, chat, configuración e hilos de trabajo |

Los datos se guardan en la carpeta del perfil de QGIS, en `copiloto/`: `runtime/`, `models/`, `memoria.jsonl` y `logs/`.

## Desarrollo

```bash
python -m unittest discover -s tests -v   # 40 pruebas; no requieren QGIS
python scripts/package.py
```

Los registros aparecen en *Ver → Paneles → Registro de mensajes*, pestaña **Copiloto**. El registro del motor
está en `<perfil>/copiloto/logs/llama-server.log`.

## Licencia

Pendiente de decidir; se sugiere GPL-2.0-or-later. Licencias de terceros: llama.cpp (MIT) y modelos Qwen3 (Apache-2.0).
