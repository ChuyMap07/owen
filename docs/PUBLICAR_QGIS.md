# Publicar Owen en el repositorio oficial de complementos de QGIS

Repositorio: https://plugins.qgis.org (lo que ve todo el mundo en *Complementos › Administrar e instalar complementos*).

## Antes de cada subida (lo hace Claude o quien programe)
1. `python3 scripts/package.py` → `dist/owen-X.Y.Z.zip`.
2. `pip install bandit detect-secrets flake8` (una vez) y `python3 scripts/revisar_publicacion.py`.
   Debe terminar en **LISTO PARA SUBIR**. Revisa lo mismo que el escaneo automático del sitio: una sola carpeta `owen/`,
   metadata completa con ligas a GitHub, changelog con la versión, sin binarios ni `__pycache__`, bandit sin hallazgos medios
   o altos (los bloqueantes) y detect-secrets sin secretos nuevos.
3. Si detect-secrets marca algo que NO es secreto (p. ej. el SHA-256 de un modelo nuevo en `resources/catalog.json`):
   `python3 scripts/revisar_publicacion.py --baseline`, revisar `owen/.secrets.baseline` y empaquetar otra vez.
   Si marca algo que SÍ es secreto (una clave, la del Apps Script): quitarlo del código; nunca va en el ZIP.

## La primera vez (lo hace Chuy, con su cuenta)
1. Crear la cuenta OSGeo (OSGeo ID) en https://id.osgeo.org/ui/user/create si aún no la tiene.
2. Entrar a https://plugins.qgis.org con esa cuenta.
3. *Upload a plugin* → elegir `owen-X.Y.Z.zip` → *Upload*.
4. Esperar la aprobación (revisan de lunes a viernes; lo que se sube en fin de semana se ve el lunes). El sitio muestra
   el resultado del escaneo de seguridad en la página de la versión.
5. Las versiones siguientes: en la página del complemento, *Add version* con el ZIP nuevo.

## Riesgos conocidos para la aprobación
- **Binarios**: la política dice «Plugins that utilize binaries will not be approved». El ZIP no trae ninguno, pero Owen
  descarga la primera vez, con permiso del usuario, el motor llama.cpp (ejecutable oficial de sus releases de GitHub,
  verificado con SHA-256) y, si se activan funciones opcionales, paquetes de PyPI. El texto *about* de metadata.txt ya lo
  explica. Si el revisor lo rechaza por eso, el camino que da la página es escribir a la lista QGIS-Developer o al PSC
  explicando por qué hace falta (un modelo de lenguaje local sin servicios de pago); alternativa: usar sólo Ollama
  instalado por el usuario.
- **experimental=True**: los complementos experimentales sólo los ve quien marca «Mostrar también los experimentales».
  Cuando ya esté aprobado y probado, cambiar a `experimental=False` en una versión nueva.
- **Nombre**: el paquete se llama `owen`; si el sitio dice que ya existe, hay que elegir otro nombre de carpeta.
- Hallazgos bajos de bandit (126: `try/except: pass`, `subprocess` con ogr2ogr/gdalwarp de QGIS, `random`) no bloquean.
