DL="Cartas de INEGI descargadas (usa load_inegi_layers para cargar sus capas): F14B13, F14B24, F14B61, G14D83, H13A11, I12C83; la más reciente: F14B13"
IDX="- Índice de cartas 1:50 000 (INEGI) [id=_ndice_de_cartas_1_50_000__INEGI__d9147b02] vector/MultiPolygon, SRC EPSG:4326, visible, 2367 entidades, campos: fid:Integer64, clave:String, nombre:String, descargada:Integer, 1 seleccionadas"
C1="- Curvas de nivel F14B13 [id=Curvas_de_nivel_F14B13_05c3] vector/MultiLineString, SRC EPSG:6369, visible, 900 entidades, campos: fid:Integer64, elevacion:Real, carta:String"
C2="- Curvas de nivel G14D83 [id=Curvas_de_nivel_G14D83_2a7f] vector/MultiLineString, SRC EPSG:6369, visible, 1200 entidades, campos: fid:Integer64, elevacion:Real, carta:String"
TIN="- TIN 10 m de Curvas de nivel G14D83 [id=TIN_10_m_de_Curvas_de_nivel_G14D83_1e37] raster, SRC EPSG:6369, visible, 1 banda"
SOM="- Sombreado de TIN 10 m de Curvas de nivel G14D83 [id=Sombreado_e1a4] raster, SRC EPSG:6369, visible, 1 banda"
RAS="- MDE G14D83 [id=mde_g14] raster, SRC EPSG:6369, visible, 1 banda"
def ctx(*layers, active=None):
    s="SRC del mapa: EPSG:3857\n"
    if active: s+="Capa activa: %s\n"%active.split(" [")[0][2:]+"" 
    return s+"\n".join(layers)+"\nLayouts: ninguno\n"+DL
