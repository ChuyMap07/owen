"""Contexto real del proyecto de Chuy durante la prueba del 18-dic-2026 (ids acortados)."""
CTX2 = """SRC del mapa: EPSG:6369
Capa activa: Sombreado de MDE CEM F14B24 [id=Sombreado_de_MDE_CEM_F14B24_0e85]
- Corrientes de agua F14B24 [id=Corrientes_de_agua_F14B24_040f] vector/MultiLineString, SRC EPSG:6369, visible, 606 entidades, campos: geografico:String, nombre:String, condicion:String, codigo:String, cali_repr:String, carta:String, identifica:String, objectid:Integer64, st_length_:Real
- Curvas 20 MDE CEM F14B24 [id=Curvas_20_MDE_CEM_F14B24_d93e] vector/LineString, SRC EPSG:6372, visible, 1758 entidades, campos: fid:Integer64, ID:Integer, ELEV:Real
- Curvas de nivel F14B24 [id=Curvas_de_nivel_F14B24_2a1d] vector/MultiLineString, SRC EPSG:6369, visible, 686 entidades, campos: geografico:String, elevacion:Integer64, tipo:String, codigo:String, cali_repr:String, carta:String, identifica:String, objectid:Integer64, st_length_:Real
- Buffer 200 m Corrientes de agua F14B24 [id=Hecho_buffer_a0f0] vector/MultiPolygon, SRC EPSG:6369, visible, 606 entidades, campos: geografico:string, nombre:string
- MDE CEM F14B24 [id=MDE_CEM_F14B24_23db] raster, SRC EPSG:6372, visible, 1 banda
- Pendiente de MDE CEM F14B24 [id=Pendiente_de_MDE_CEM_F14B24_7f9c] raster, SRC EPSG:6372, visible, 1 banda
- Sombreado de MDE CEM F14B24 [id=Sombreado_de_MDE_CEM_F14B24_0e85] raster, SRC EPSG:6372, visible, 1 banda
Layouts: ninguno
Cartas de INEGI descargadas (usa load_inegi_layers para cargar sus capas): F14B13, F14B24, F14B61, G14D83, H13A11, I12C83; la más reciente: F14B13
Estaciones del SMN: catálogo descargado; con datos: 12017, 12021, 12025 (+132); la más reciente: 12218
Cartas geológicas del SGM descargadas: G14-A61, G14-C67; la más reciente: G14-C67
Marco Geoestadístico descargado (usa download_marco_geo para cargar estados/municipios): Nacional, Colima, Tamaulipas; el más reciente: Nacional
Recortes del CEM (MDE de INEGI) descargados: f14b24, f14b13; el más reciente: f14b24
"""
CTX4 = CTX2.replace("Layouts: ninguno", "- Sismos 2026-11-17 a 2026-12-17 (México) [id=Sismos_2026_11_17_b770] vector/Point, SRC EPSG:4326, visible, 3515 entidades, campos: fecha:String, magnitud:Real, profundidad:Real\nLayouts: ninguno") + "Sismos del SSN descargados (capas de puntos; usa make_quake_map/quake_summary): Sismos 2026-11-17 a 2026-12-17 (México); la más reciente: Sismos 2026-11-17 a 2026-12-17 (México)\n"
CTX5 = CTX4.replace("Layouts: ninguno", "- Áreas naturales protegidas federales de Colima [id=anp_Colima_1] vector/MultiPolygon, SRC EPSG:6372, visible, 6 entidades, campos: nombre:String, cat_manejo:String, sup_ha:Real\n- Contactos G14-C67 [id=Contactos_G14_C67_c993] vector/MultiPolygon, SRC EPSG:6372, visible, 220 entidades, campos: clave:String, unidad:String\nLayouts: ninguno")
CTX3 = "\n".join(l for l in CTX2.split("\n") if "Sombreado" not in l)
CTX6 = CTX5.replace("Layouts: ninguno", "- Población hablante de lengua indígena, 2020 [id=Poblaci_n_hablante_8f83] vector/MultiPolygon, SRC EPSG:6372, visible, 32 entidades, campos: CVEGEO:String, NOMGEO:String, POBTOT:Integer64, valor:Real\nLayouts: ninguno")
