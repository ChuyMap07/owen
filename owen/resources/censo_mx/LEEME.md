# Datos del Censo de México para los mapas de población de Owen

Armados con `scripts/build_poblacion_mx.py` a partir de archivos oficiales de INEGI (diciembre de 2026):

- `entidades.csv`, `municipios.csv`, `localidades_urbanas.csv`: Censo de Población y Vivienda 2020, Principales
  resultados por localidad (ITER), datos abiertos nacionales (`iter_00_cpv2020_csv.zip`). Sólo las columnas que usan
  los mapas; las localidades son las de 2 500 habitantes y más (urbanas según INEGI) con sus coordenadas.
- `POB2010`: Censo de Población y Vivienda 2010, ITER por entidad (`iter_NNdbf10.zip`).
- `INMIG`, `EMIG`, `SALDO`: tabulado de INEGI «Población de 5 y más años inmigrante, emigrante y saldo neto migratorio
  por entidad federativa, años censales de 2000, 2010 y 2020» (columna 2020).
- `mexico_contornos.gpkg`: Marco Geoestadístico, Censo de Población y Vivienda 2020 (integrado, `00ent` y `00mun`),
  simplificado (estados 300 m, municipios 120 m) en EPSG:6372; la superficie se calculó antes de simplificar.

Fuente: INEGI. Información de interés nacional, de libre uso citando la fuente
(Términos de Libre Uso de la Información del INEGI).
