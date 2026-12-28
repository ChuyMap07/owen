# Modelo de oro: cómo repetir los experimentos

Nada de esto viaja dentro de Owen. Hacen falta los PDF de las cartas geológico-mineras 1:50 000 del SGM y un Python con GDAL, numpy, scipy,
scikit-learn y matplotlib (los PDF se leen aparte, con pymupdf). Las carpetas `cartas/`, `sitios/` y `medidas/` son de trabajo.

1. **Leer las cartas.** Con el lector de Owen (`core/pdfmap.py`, el mismo de `download_sgm_charts`), un `cartas/<CLAVE>.gpkg` con las capas
   `unidades` y `estructuras` y un `.json` con hoja, transformación, datum y zona. Los sitios: `python training/oro/sitios.py carta.pdf
   cartas/<CLAVE>.json sitios/<CLAVE>.csv`. Si se acaba la memoria, menos cartas a la vez: una sola puede pedir 4 GB.
2. **Manifiesto**: `python training/oro/manifiesto.py manifiesto.csv cartas pdf cartas_anteriores`. Fuente, edición, huella del PDF y del lector,
   datum, zona, recuento por tipo de estructura y cuánto se movió la carta frente a la guardada antes.
3. **Medidas de cada carta**: `visitas.load(clave, carta, sitios, indice)` devuelve un diccionario; se guarda como `medidas/<CLAVE>.pkl`. Usa
   `owen/core/gold_raster.py`, el mismo código que corre en QGIS.
4. **Ideas A, B y C, con tres semillas**: `python training/oro/experimentos.py medidas exp.csv 3` y `python training/oro/resumen.py exp.csv`.
5. **Tipo de roca y de falla**: `python training/oro/tipos.py medidas cartas tipos.csv`. Mapa por selección: `combinaciones.py medidas cartas`.
6. **Candidato congelado**: `python training/oro/candidato.py medidas cartas training/oro/candidato.json` (semilla 0).
7. **Comparación final, una sola vez**: `python training/oro/final.py medidas_nuevas cartas_nuevas final.csv` (semilla 20261228). Las reglas se
   escribieron antes, en `PLAN.md`.
8. **Controles**: `fracturas.py cartas sitios` (líneas que delatan minas ya conocidas), `detalle.py` (¿sólo encuentra dónde se dibujó más?), `tajos.py` (superficie excavada real), `rotulos.py` (rótulo contra símbolo).
9. **Mapas**: `python training/oro/mapas.py salida.png medidas cartas CLAVE …`.

`ajustar.py` es el ajuste histórico de la 2.83.0 y se conserva sin cambios: contaba las «fracturas» y no se debe usar para comparar.
