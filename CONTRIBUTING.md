# Cómo colaborar con Owen 🦉

Gracias por ayudar. Owen es un complemento de QGIS con un asistente de IA local y gratuito. Lo mantiene
Jesús Mora (Chuy, `ChuyMap07`). Puedes trabajar a mano o con la IA que prefieras (Claude, Codex, Gemini…):
todas leen el mismo contexto, que está en [`CLAUDE.md`](CLAUDE.md).

## 1. Antes de empezar

1. Lee `CLAUDE.md`, al menos «Quién trabaja aquí», «Repositorios» y las últimas entradas de «Estado».
2. Busca un Issue en la pestaña **Issues**. Si lo que quieres hacer no tiene Issue, abre uno con la plantilla
   «Tarea» y espera a que Chuy lo apruebe.
3. **Asígnate el Issue** (o comenta «lo tomo») para que nadie más lo haga a la vez. Una persona por Issue.

## 2. Trabajar

```bash
git clone https://github.com/ChuyMap07/owen.git     # o tu fork, si no eres colaborador del repositorio
cd owen
git checkout -b tarea/<numero-del-issue>-<nombre-corto>   # p. ej. tarea/12-costa-rica
```

- Una rama por Issue y un PR por rama, siempre contra `main`. PR chicos se revisan rápido.
- Antes de abrir el PR, trae lo último de `main` (`git pull origin main`) para no partir de una versión vieja.
- Todo en español: commits, comentarios, mensajes que ve el usuario. Los textos que ve el usuario también van en
  inglés, portugués y francés (ver `owen/resources/i18n/` y los `scripts/tr_curso_*.py`).

### Probar el complemento en tu QGIS

1. Cierra QGIS.
2. Copia la carpeta `owen/` del repositorio a la carpeta de complementos de tu perfil:
   - Windows: `%APPDATA%\QGIS\QGIS4\profiles\default\python\plugins\` (QGIS 3: `QGIS3` en vez de `QGIS4`)
   - Linux: `~/.local/share/QGIS/QGIS4/profiles/default/python/plugins/`
   - macOS: `~/Library/Application Support/QGIS/QGIS4/profiles/default/python/plugins/`
3. Abre QGIS y activa Owen en *Complementos › Administrar e instalar*. Después de cada cambio, **reinicia QGIS**
   (recargar el complemento en caliente lo ha cerrado).

### Pruebas (obligatorias antes del PR)

```bash
python3 scripts/correr_pruebas.py          # 30 baterías, unos segundos, sin QGIS ni Internet
python3 scripts/correr_pruebas.py censo    # sólo las que tienen «censo» en el nombre
```

Corren solas en cada PR (GitHub Actions, pestaña «Checks»). Ninguna debe empeorar. Si agregas una función nueva,
agrega su prueba en `pruebas/` (que imprima al final «aciertos / total») y su fila en `pruebas/README.md`.
Las pruebas con QGIS real están en `pruebas/qgis_local/` (ver `pruebas/README.md`).

**El manual va en el mismo PR.** Si cambias algo que el usuario ve o puede pedir, actualiza su capítulo en
`owen/resources/manual/` (Markdown normal; el texto entre `` ` `` es una petición que se pulsa) y agrega cada herramienta
nueva a `herramientas:` de ese capítulo. `python3 scripts/correr_pruebas.py manual` avisa si falta algo.

Si agregas o cambias una **regla** (`owen/providers/*_rules.py`), ponla en su nivel de
`owen/providers/priority.py` y declara en `OVERLAPS` cualquier choque aceptado con su porqué.

## 3. Entregar

1. Abre el PR contra `main` con la plantilla. Escribe `Cierra #<número>` para ligarlo a su Issue.
2. Agrega una línea al final de la sección «Estado» de `CLAUDE.md` con lo que hiciste (archivos y decisiones
   importantes), para que la siguiente persona o IA sepa dónde quedó.
3. **No** subas la versión en `owen/metadata.txt` ni generes el ZIP: Chuy lo hace al unir, así dos PR no chocan
   por el número de versión.
4. Chuy revisa y une. Si pide cambios, súbelos a la misma rama.

## 4. Reglas del proyecto

- **Nada de datos fijos dentro de Owen.** Owen baja los datos de la fuente oficial (INEGI, SMN, SGM, CONABIO…)
  cuando el usuario los pide y entiende variantes de la petición.
- **Sin claves ni cuentas.** Owen funciona sin claves de API. No subas claves, contraseñas ni archivos `.env`.
- **Marcas ajenas:** nunca copies logos, mascotas ni nombres de otros productos (por ejemplo, AI Agent de TerraLab).
- **Licencia:** GPL v2 o posterior. Al contribuir aceptas publicar tu código con esa licencia. Si usas código o
  datos de otros, cita su origen y licencia.
- **Modelos:** el entrenamiento está en `training/`. Publicar un modelo (repositorio `owen-modelos`) lo hace sólo Chuy.
- **Nada en el hilo principal de QGIS que tarde:** la red y los procesos largos van en otro hilo o proceso.
