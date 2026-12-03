import sys, json
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish
ctx='''Capas:
- puntos_cota [id=p1] vector/Point, campos: cota:Real
- municipios [id=m1] vector/Polygon, campos: fid:Integer64, CVE_MUN:String, NOMGEO:String, POB:Integer
- Curvas 10 IDW 50 m de puntos_cota [id=c1] vector/LineString, campos: fid:Integer64, ID:Integer, ELEV:Real
- rio [id=r1] vector/LineString, campos: cota:Real
- escuelas [id=e1] vector/Point, campos: fid:Integer64, nombre:String
- parcelas [id=pa1] vector/Polygon, campos: id:Integer, uso:String
- poblacion_2020 [id=t1] vector/NoGeometry, campos: clave:String, pob_2020:Integer
- Red de drenaje de mde_prueba [id=rd1] vector/LineString
- Cuenca de 504200.0, 2100300.0 [id=cu1] vector/Polygon
- bancos_utm14 [id=b1] vector/Point
- mde_prueba [id=d1] raster
'''
P=r'C:\Users\jesus\Downloads\owen_pruebas'
cases = {
 "tin": ["Crea un TIN con las curvas de nivel a 10 m de resolución, usando la capa rio como líneas de estructura, y después haz un hillshade del resultado",
   ("en","Create a TIN from the contour lines at 10 m resolution, using the rio layer as structure lines, and then make a hillshade of the result"),
   ("pt","Crie um TIN com as curvas de nível a 10 m de resolução, usando a camada rio como linhas de estrutura, e depois faça um sombreamento do resultado"),
   ("fr","Crée un TIN à partir des courbes de niveau à une résolution de 10 m, avec la couche rio comme lignes de structure, puis fais un ombrage du résultat")],
 "idw": ["interpola los puntos_cota por IDW a 25 m",
   ("en","interpolate puntos_cota by IDW at 25 m"),("pt","interpole os puntos_cota por IDW a 25 m"),("fr","interpole puntos_cota par IDW à 25 m")],
 "clip_one": ["Recorta las escuelas con el municipio Camargo",
   ("en","Clip the schools with the municipality Camargo"),("pt","Recorte as escolas com o município Camargo"),("fr","Découpe les écoles avec la commune Camargo")],
 "clip_ext": ["recorta escuelas a la extensión de parcelas",
   ("en","clip escuelas to the extent of parcelas"),("pt","recorte escuelas pela extensão de parcelas"),("fr","découpe escuelas à l'étendue de parcelas")],
 "clip_sel": ["recorta escuelas con la selección de municipios",
   ("en","clip escuelas with the selection of municipios"),("pt","recorte escuelas com a seleção de municipios"),("fr","découpe escuelas avec la sélection de municipios")],
 "mask": ["corta el mde_prueba con la máscara de municipios",
   ("en","mask mde_prueba with municipios"),("pt","recorte o mde_prueba com a máscara de municipios"),("fr","découpe mde_prueba avec le masque de municipios")],
 "view": ["recorta el mde_prueba a la vista actual",
   ("en","clip mde_prueba to the current view"),("pt","recorte o mde_prueba à vista atual"),("fr","découpe mde_prueba à la vue actuelle")],
 "diff": ["quita a los municipios el área de las parcelas",
   ("en","remove from municipios the area of parcelas"),("pt","remova dos municipios a área das parcelas"),("fr","enlève aux municipios la surface des parcelas")],
 "split": ["corta las parcelas con la red de drenaje de mde_prueba",
   ("en","split parcelas with Red de drenaje de mde_prueba"),("pt","divida as parcelas com a Red de drenaje de mde_prueba"),("fr","divise les parcelas avec Red de drenaje de mde_prueba")],
 "extract": ["extrae las escuelas que están dentro de la cuenca de 504200.0, 2100300.0",
   ("en","extract the escuelas that are inside Cuenca de 504200.0, 2100300.0"),("pt","extraia as escuelas que estão dentro da Cuenca de 504200.0, 2100300.0"),("fr","extrais les escuelas qui sont à l'intérieur de Cuenca de 504200.0, 2100300.0")],
 "join": [r"une la tabla %s\poblacion_2020.csv a municipios por CVE_MUN y clave" % P,
   ("en",r"join the table %s\poblacion_2020.csv to municipios by CVE_MUN and clave" % P),("pt",r"una a tabela %s\poblacion_2020.csv a municipios pelo CVE_MUN e clave" % P),("fr",r"joins la table %s\poblacion_2020.csv à municipios par CVE_MUN et clave" % P)],
 "sjoin": ["une a las escuelas los datos del municipio donde están",
   ("en","join to the schools the data of the municipality where they are"),("pt","una às escolas os dados do município onde estão"),("fr","joins aux écoles les données de la commune où elles sont")],
 "labels": ["etiqueta los municipios con su nombre en negritas tamaño 11",
   ("en","label municipios with their name in bold size 11"),("pt","rotule os municipios com o seu nome em negrito tamanho 11"),("fr","étiquette les municipios avec leur nom en gras taille 11")],
 "filter": ["muestra solo las curvas mayores a 1500",
   ("en","show only the contours greater than 1500"),("pt","mostre apenas as curvas maiores que 1500"),("fr","affiche seulement les courbes supérieures à 1500")],
 "stats": ["cual es la elevación máxima del mde_prueba",
   ("en","what is the maximum elevation of mde_prueba"),("pt","qual é a elevação máxima do mde_prueba"),("fr","quelle est l'altitude maximale du mde_prueba")],
 "world": ["agrega los estados del mundo solo de México",
   ("en","add the states of the world only Mexico"),("pt","adicione os estados do mundo só do México"),("fr","ajoute les états du monde seulement du Mexique")],
 "world2": ["carga la capa del mundo que trae QGIS",
   ("en","load the world map that comes with QGIS"),("pt","carregue o mapa do mundo que vem com o QGIS"),("fr","charge la carte du monde fournie avec QGIS")],
 "basemap": ["pon el mapa base de OpenTopoMap",
   ("en","add the OpenTopoMap basemap"),("pt","adicione o mapa base OpenTopoMap"),("fr","ajoute le fond de carte OpenTopoMap")],
 "topo": ["corrige la topología de parcelas y rellena huecos de hasta 5000 m2",
   ("en","fix the topology of parcelas and fill gaps up to 5000 m2"),("pt","corrija a topologia de parcelas e preencha buracos até 5000 m2"),("fr","corrige la topologie de parcelas et remplis les trous jusqu'à 5000 m2")],
 "basins": ["delimita las cuencas del mde_prueba",
   ("en","delineate the watersheds of mde_prueba"),("pt","delimite as bacias do mde_prueba"),("fr","délimite les bassins versants du mde_prueba")],
 "outlet": ["delimita la cuenca con salida en 504200, 2100300",
   ("en","delineate the watershed with outlet at 504200, 2100300"),("pt","delimite a bacia com exutório em 504200, 2100300"),("fr","délimite le bassin versant avec exutoire en 504200, 2100300")],
 "excel": [r"carga los puntos del excel %s\pozos_geograficas.xlsx" % P,
   ("en",r"load the points from the excel %s\pozos_geograficas.xlsx" % P),("pt",r"carregue os pontos da planilha %s\pozos_geograficas.xlsx" % P),("fr",r"charge les points du tableur %s\pozos_geograficas.xlsx" % P)],
 "excel_utm": [r"agrega %s\bancos_utm14.xlsx, están en UTM 14N" % P,
   ("en",r"add %s\bancos_utm14.xlsx, they are in UTM 14N" % P),("pt",r"adicione %s\bancos_utm14.xlsx, estão em UTM 14N" % P),("fr",r"ajoute %s\bancos_utm14.xlsx, elles sont en UTM 14N" % P)],
 "reproj": ["reproyecta municipios a EPSG:32614",
   ("en","reproject municipios to EPSG:32614"),("pt","reprojete municipios para EPSG:32614"),("fr","reprojette municipios en EPSG:32614")],
 "slope": ["saca la pendiente del mde_prueba en porcentaje",
   ("en","calculate the slope of mde_prueba in percent"),("pt","calcule a declividade do mde_prueba em porcentagem"),("fr","calcule la pente du mde_prueba en pourcentage")],
 "count": ["cuántas escuelas hay en cada municipio",
   ("en","how many schools are there in each municipality"),("pt","quantas escolas há em cada município"),("fr","combien d'écoles y a-t-il dans chaque commune")],
 "buffer": ["haz un buffer de 1.5 km alrededor del rio",
   ("en","make a 1.5 km buffer around rio"),("pt","faça um buffer de 1.5 km ao redor do rio"),("fr","fais un buffer de 1.5 km autour du rio")],
 "intersect": ["intersecta municipios con parcelas",
   ("en","intersect municipios with parcelas"),("pt","interseccione municipios com parcelas"),("fr","intersecte municipios avec parcelas")],
}
def key(r):
    i,g=r
    if i is None: return None
    if i=="plan": return json.dumps(g["steps"],sort_keys=True)
    return json.dumps([i,g],sort_keys=True,default=str)
ok=bad=0
for name,(es,*others) in cases.items():
    ref=parse_intent(es,ctx); kr=key(ref)
    if kr is None: print("!! ES sin regla:",name, es); continue
    for lang,t in others:
        sp=to_spanish(t,lang,ctx); got=parse_intent(sp,ctx)
        if key(got)==kr: ok+=1
        else:
            bad+=1; print("XX",name,lang,"|",sp,"\n     got:",str(got)[:200],"\n     ref:",kr[:200])
print("OK",ok,"BAD",bad)
