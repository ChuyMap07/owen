"""Textos de las páginas nuevas de Fuentes de datos (ui/sources_world.py)."""
T = [tuple(row.split("|")) for row in """También desde el chat:|Also from the chat:|Também pelo chat:|Aussi depuis le chat :
Peligros de México|Hazards in Mexico|Perigos no México|Aléas au Mexique
CENAPRED · ciclones, frío, granizo, sequía|CENAPRED · cyclones, cold, hail, drought|CENAPRED · ciclones, frio, granizo, seca|CENAPRED · cyclones, froid, grêle, sécheresse
CENAPRED · indicadores municipales de la RMGIR|CENAPRED · RMGIR municipal indicators|CENAPRED · indicadores municipais da RMGIR|CENAPRED · indicateurs municipaux de la RMGIR
Censos de otros países|Censuses of other countries|Censos de outros países|Recensements d’autres pays
Brasil, Chile y Colombia|Brazil, Chile and Colombia|Brasil, Chile e Colômbia|Brésil, Chili et Colombie
Relieve e imágenes del mundo|World terrain and imagery|Relevo e imagens do mundo|Relief et images du monde
Copernicus DEM, WorldCover, Sentinel-2|Copernicus DEM, WorldCover, Sentinel-2|Copernicus DEM, WorldCover, Sentinel-2|Copernicus DEM, WorldCover, Sentinel-2
Copernicus (ESA) · sin cuenta ni clave|Copernicus (ESA) · no account or key|Copernicus (ESA) · sem conta nem chave|Copernicus (ESA) · sans compte ni clé
Mapas abiertos y biodiversidad|Open maps and biodiversity|Mapas abertos e biodiversidade|Cartes ouvertes et biodiversité
OpenStreetMap, GBIF, áreas protegidas|OpenStreetMap, GBIF, protected areas|OpenStreetMap, GBIF, áreas protegidas|OpenStreetMap, GBIF, aires protégées
Indicadores históricos por municipio de la Red Mesoamericana de Gestión Integral de Riesgos (CENAPRED). Llegan como capas por tema. No describen el peligro actual ni identifican predios.|Historical municipal indicators from the Mesoamerican Integrated Risk Management Network (CENAPRED). They arrive as one layer per topic. They do not describe current hazard or identify properties.|Indicadores históricos por município da Rede Mesoamericana de Gestão Integral de Riscos (CENAPRED). Chegam como camadas por tema. Não descrevem o perigo atual nem identificam imóveis.|Indicateurs historiques par municipalité du Réseau mésoaméricain de gestion intégrale des risques (CENAPRED). Une couche par thème. Ils ne décrivent pas l’aléa actuel et n’identifient pas de parcelles.
Población censada por unidad territorial, ya unida a sus polígonos y coloreada. Sin código se baja todo el país en el nivel más alto; para niveles más chicos pon el código de la unidad superior (p. ej. 35 = São Paulo, 13 = región Metropolitana de Chile, 05 = Antioquia).|Census population by territorial unit, joined to its polygons and colored. Without a code the whole country is downloaded at the top level; for smaller levels enter the code of the parent unit (e.g. 35 = São Paulo, 13 = Santiago Metropolitan Region, 05 = Antioquia).|População recenseada por unidade territorial, já unida aos polígonos e colorida. Sem código baixa o país inteiro no nível mais alto; para níveis menores informe o código da unidade superior (ex.: 35 = São Paulo, 13 = Região Metropolitana do Chile, 05 = Antioquia).|Population recensée par unité territoriale, jointe à ses polygones et colorée. Sans code, tout le pays est téléchargé au niveau supérieur ; pour des niveaux plus fins, indiquez le code de l’unité parente (p. ex. 35 = São Paulo, 13 = région métropolitaine du Chili, 05 = Antioquia).
Recortes en UTM de cualquier parte del mundo. Relieve de 30 m (con sombreado), cobertura del suelo de 10 m en 11 clases o una imagen Sentinel-2 de 10 m con la menor nubosidad del periodo. Hasta unos 36 000 km² de relieve o 4 000 km² de imagen y cobertura.|UTM clips from anywhere in the world. 30 m terrain (with hillshade), 10 m land cover in 11 classes or a 10 m Sentinel-2 image with the least cloud in the period. Up to about 36,000 km² of terrain or 4,000 km² of imagery and land cover.|Recortes em UTM de qualquer parte do mundo. Relevo de 30 m (com sombreamento), cobertura do solo de 10 m em 11 classes ou uma imagem Sentinel-2 de 10 m com a menor nebulosidade do período. Até cerca de 36 000 km² de relevo ou 4 000 km² de imagem e cobertura.|Extraits en UTM de n’importe où dans le monde. Relief à 30 m (avec ombrage), occupation du sol à 10 m en 11 classes ou image Sentinel-2 à 10 m la moins nuageuse de la période. Jusqu’à environ 36 000 km² de relief ou 4 000 km² d’image et d’occupation du sol.
Calles, edificios, escuelas, hospitales y ríos de OpenStreetMap (zonas de hasta unos 10 × 10 km); registros de especies de GBIF por taxón o área; áreas protegidas de cualquier país desde una capa WDPA que ya tengas cargada (se baja con cuenta en protectedplanet.net).|Streets, buildings, schools, hospitals and rivers from OpenStreetMap (areas up to about 10 × 10 km); GBIF species records by taxon or area; protected areas of any country from a WDPA layer you already loaded (downloaded with an account at protectedplanet.net).|Ruas, edifícios, escolas, hospitais e rios do OpenStreetMap (áreas de até cerca de 10 × 10 km); registros de espécies do GBIF por táxon ou área; áreas protegidas de qualquer país a partir de uma camada WDPA já carregada (baixada com conta em protectedplanet.net).|Rues, bâtiments, écoles, hôpitaux et rivières d’OpenStreetMap (zones jusqu’à environ 10 × 10 km) ; observations d’espèces GBIF par taxon ou zone ; aires protégées de tout pays à partir d’une couche WDPA déjà chargée (téléchargée avec un compte sur protectedplanet.net).
Relieve · Copernicus DEM, 30 m|Terrain · Copernicus DEM, 30 m|Relevo · Copernicus DEM, 30 m|Relief · Copernicus DEM, 30 m
Cobertura del suelo · WorldCover, 10 m|Land cover · WorldCover, 10 m|Cobertura do solo · WorldCover, 10 m|Occupation du sol · WorldCover, 10 m
Imagen · Sentinel-2, 10 m|Image · Sentinel-2, 10 m|Imagem · Sentinel-2, 10 m|Image · Sentinel-2, 10 m
Especies · GBIF|Species · GBIF|Espécies · GBIF|Espèces · GBIF
Áreas protegidas · WDPA local|Protected areas · local WDPA|Áreas protegidas · WDPA local|Aires protégées · WDPA locale
Calles|Streets|Ruas|Rues
Edificios|Buildings|Edifícios|Bâtiments
Escuelas|Schools|Escolas|Écoles
Hospitales|Hospitals|Hospitais|Hôpitaux
Ríos|Rivers|Rios|Rivières
Ciclones|Cyclones|Ciclones|Cyclones
Frío|Cold|Frio|Froid
Nevadas|Snowfall|Nevadas|Chutes de neige
Granizo|Hail|Granizo|Grêle
Sequía|Drought|Seca|Sécheresse
Brasil|Brazil|Brasil|Brésil
Chile|Chile|Chile|Chili
Colombia|Colombia|Colômbia|Colombie
Regiones|Regions|Regiões|Régions
Departamentos|Departments|Departamentos|Départements
Municipios (código del estado)|Municipalities (state code)|Municípios (código do estado)|Municipalités (code de l’État)
Sectores censales (código del municipio, 7 dígitos)|Census tracts (7-digit municipality code)|Setores censitários (código do município, 7 dígitos)|Secteurs de recensement (code municipal à 7 chiffres)
Comunas (código de la región)|Communes (region code)|Comunas (código da região)|Communes (code de la région)
Zonas (código de la comuna)|Zones (commune code)|Zonas (código da comuna)|Zones (code de la commune)
Manzanas (código de la comuna)|Blocks (commune code)|Quadras (código da comuna)|Îlots (code de la commune)
Municipios (código del departamento)|Municipalities (department code)|Municípios (código do departamento)|Municipalités (code du département)
Manzanas (código del municipio)|Blocks (municipality code)|Quadras (código do município)|Îlots (code de la municipalité)
Población|Population|População|Population
Densidad|Density|Densidade|Densité
Superficie|Area|Área|Superficie
Viviendas|Dwellings|Domicílios|Logements
Viviendas (sólo sectores)|Dwellings (tracts only)|Domicílios (só setores)|Logements (secteurs uniquement)
Hombres|Men|Homens|Hommes
Mujeres|Women|Mulheres|Femmes
Municipio|Municipality|Município|Municipalité
Código|Code|Código|Code
Variable|Variable|Variável|Variable
Taxón|Taxon|Táxon|Taxon
Máximo|Maximum|Máximo|Maximum
Nubes máx. %|Max. cloud %|Nuvens máx. %|Nuages max. %
p. ej. Reynosa o 28032|e.g. Reynosa or 28032|ex.: Reynosa ou 28032|p. ex. Reynosa ou 28032
p. ej. Tamaulipas (solo = todo el estado)|e.g. Tamaulipas (alone = the whole state)|ex.: Tamaulipas (sozinho = o estado inteiro)|p. ex. Tamaulipas (seul = tout l’État)
código de la unidad superior (vacío = todo el país)|parent unit code (empty = whole country)|código da unidade superior (vazio = país inteiro)|code de l’unité parente (vide = tout le pays)
Una carta (F14B24), un estado de México o un país (p. ej. Costa Rica, CRI)|A sheet (F14B24), a Mexican state or a country (e.g. Costa Rica, CRI)|Uma carta (F14B24), um estado do México ou um país (ex.: Costa Rica, CRI)|Une feuille (F14B24), un État du Mexique ou un pays (p. ex. Costa Rica, CRI)
desde, p. ej. 2025-01-01|from, e.g. 2025-01-01|de, ex.: 2025-01-01|du, p. ex. 2025-01-01
hasta (vacío = un mes)|to (empty = one month)|até (vazio = um mês)|au (vide = un mois)
p. ej. aves, Quercus, Panthera onca (vacío = todo en el área)|e.g. birds, Quercus, Panthera onca (empty = everything in the area)|ex.: aves, Quercus, Panthera onca (vazio = tudo na área)|p. ex. oiseaux, Quercus, Panthera onca (vide = tout dans la zone)
capa WDPA cargada (vacío = la que diga WDPA en su nombre)|loaded WDPA layer (empty = the one with WDPA in its name)|camada WDPA carregada (vazio = a que tiver WDPA no nome)|couche WDPA chargée (vide = celle dont le nom contient WDPA)
país ISO3, p. ej. CRI|country ISO3, e.g. CRI|país ISO3, ex.: CRI|pays ISO3, p. ex. CRI
Escribe una sola carta, p. ej. «F14B24».|Enter a single sheet, e.g. “F14B24”.|Escreva uma só carta, ex.: «F14B24».|Indiquez une seule feuille, p. ex. « F14B24 ».
Marca al menos un tema.|Check at least one topic.|Marque pelo menos um tema.|Cochez au moins un thème.
Escribe el municipio o el estado, o marca «Usar la capa activa».|Enter the municipality or state, or check “Use the active layer”.|Escreva o município ou o estado, ou marque «Usar a camada ativa».|Indiquez la municipalité ou l’État, ou cochez « Utiliser la couche active ».
Escribe la zona (una carta, un estado o un país) o marca «Usar la capa activa».|Enter the area (a sheet, a state or a country) or check “Use the active layer”.|Escreva a área (uma carta, um estado ou um país) ou marque «Usar a camada ativa».|Indiquez la zone (une feuille, un État ou un pays) ou cochez « Utiliser la couche active ».
Escribe la fecha de inicio, p. ej. 2025-01-01.|Enter the start date, e.g. 2025-01-01.|Escreva a data inicial, ex.: 2025-01-01.|Indiquez la date de début, p. ex. 2025-01-01.
Las nubes máximas deben ser un número, p. ej. 20.|Maximum cloud must be a number, e.g. 20.|As nuvens máximas devem ser um número, ex.: 20.|Les nuages max. doivent être un nombre, p. ex. 20.
Marca al menos un tema de OpenStreetMap.|Check at least one OpenStreetMap topic.|Marque pelo menos um tema do OpenStreetMap.|Cochez au moins un thème OpenStreetMap.
OpenStreetMap necesita un área: marca «Usar la capa activa».|OpenStreetMap needs an area: check “Use the active layer”.|O OpenStreetMap precisa de uma área: marque «Usar a camada ativa».|OpenStreetMap a besoin d’une zone : cochez « Utiliser la couche active ».
Escribe un taxón o marca «Usar la capa activa».|Enter a taxon or check “Use the active layer”.|Escreva um táxon ou marque «Usar a camada ativa».|Indiquez un taxon ou cochez « Utiliser la couche active ».
El máximo debe ser un número entero, p. ej. 900.|The maximum must be a whole number, e.g. 900.|O máximo deve ser um número inteiro, ex.: 900.|Le maximum doit être un entier, p. ex. 900.
Carga primero la capa WDPA (protectedplanet.net) o escribe su nombre.|Load the WDPA layer first (protectedplanet.net) or enter its name.|Carregue primeiro a camada WDPA (protectedplanet.net) ou escreva o nome.|Chargez d’abord la couche WDPA (protectedplanet.net) ou indiquez son nom.
Escribe el país (ISO3, p. ej. CRI) o marca «Usar la capa activa».|Enter the country (ISO3, e.g. CRI) or check “Use the active layer”.|Escreva o país (ISO3, ex.: CRI) ou marque «Usar a camada ativa».|Indiquez le pays (ISO3, p. ex. CRI) ou cochez « Utiliser la couche active ».
peligro por ciclones en Reynosa|cyclone hazard in Reynosa|perigo de ciclones em Reynosa|aléa cyclonique à Reynosa
atlas de riesgos del municipio de Colima|risk atlas for the municipality of Colima|atlas de riscos do município de Colima|atlas des risques de la municipalité de Colima
población por municipio del estado 35 de Brasil|population by municipality of Brazil’s state 35|população por município do estado 35 do Brasil|population par municipalité de l’État 35 du Brésil
densidad de población por comuna de Chile|population density by commune in Chile|densidade populacional por comuna do Chile|densité de population par commune au Chili
descarga el MDE de Copernicus de Colima|download the Copernicus DEM for Colima|baixe o MDE Copernicus de Colima|télécharge le MNT Copernicus de Colima
imagen Sentinel-2 de la F14B24 de enero de 2025|Sentinel-2 image of F14B24 for January 2025|imagem Sentinel-2 da F14B24 de janeiro de 2025|image Sentinel-2 de la F14B24 de janvier 2025
clima de WorldClim en la capa activa|WorldClim climate for the active layer|clima do WorldClim na camada ativa|climat WorldClim sur la couche active
calles y escuelas de OpenStreetMap en la capa activa|OpenStreetMap streets and schools in the active layer|ruas e escolas do OpenStreetMap na camada ativa|rues et écoles OpenStreetMap dans la couche active
registros de aves de GBIF en mi área|GBIF bird records in my area|registros de aves do GBIF na minha área|observations d’oiseaux GBIF dans ma zone
cuántas especies hay por celda de 1 km|how many species per 1 km cell|quantas espécies há por célula de 1 km|combien d’espèces par maille de 1 km""".splitlines()]
