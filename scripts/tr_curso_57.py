"""Textos de la 2.57.0: planos de CAD (DWG, DXF, DGN) y archivos de ArcGIS Pro."""
T = [tuple(row.split("|")) for row in """Objetos: %d.|Objects: %d.|Objetos: %d.|Objets : %d.
Capas:|Layers:|Camadas:|Couches :
Contornos cerrados que pueden ser polígonos (predios, manzanas): %d.|Closed outlines that may be polygons (parcels, blocks): %d.|Contornos fechados que podem ser polígonos (lotes, quadras): %d.|Contours fermés pouvant être des polygones (parcelles, îlots) : %d.
Contornos cerrados: %d.|Closed outlines: %d.|Contornos fechados: %d.|Contours fermés : %d.
Si son predios o manzanas, dime «convierte los contornos cerrados del plano en polígonos».|If they are parcels or blocks, tell me «convert the closed outlines of the drawing to polygons».|Se forem lotes ou quadras, diga «converta os contornos fechados do desenho em polígonos».|Si ce sont des parcelles ou des îlots, dites «convertis les contours fermés du dessin en polygones».
Objetos de las presentaciones que no cargué (cajetín y márgenes): %d.|Objects in the layouts that I did not load (title block and margins): %d.|Objetos das apresentações que não carreguei (carimbo e margens): %d.|Objets des présentations que je n’ai pas chargés (cartouche et marges) : %d.
apagada en el plano|off in the drawing|desligada no desenho|masqué dans le dessin
«%s»: geodatabase con %s.|«%s»: geodatabase with %s.|«%s»: geodatabase com %s.|«%s» : géodatabase avec %s.
La leí con %s.|I read it with %s.|Li com %s.|Je l’ai lue avec %s.
En el mapa «%s» hay %s:|In the map «%s» there are %s:|No mapa «%s» há %s:|Dans la carte «%s» il y a %s :
Capas: %d.|Layers: %d.|Camadas: %d.|Couches : %d.
Abrí de la geodatabase «%s»: %s.|I opened from the geodatabase «%s»: %s.|Abri do geodatabase «%s»: %s.|J’ai ouvert de la géodatabase «%s» : %s.
Relaciones entre tablas que conecté: %d.|Table relations I connected: %d.|Relações entre tabelas que conectei: %d.|Relations entre tables que j’ai connectées : %d.
Abrí «%s» con su simbología de ArcGIS: %s.|I opened «%s» with its ArcGIS symbology: %s.|Abri «%s» com sua simbologia do ArcGIS: %s.|J’ai ouvert «%s» avec sa symbologie ArcGIS : %s.
«%s»: proyecto de ArcGIS Pro%s.|«%s»: ArcGIS Pro project%s.|«%s»: projeto do ArcGIS Pro%s.|«%s» : projet ArcGIS Pro%s.
«%s»: mapa de ArcGIS Pro%s.|«%s»: ArcGIS Pro map%s.|«%s»: mapa do ArcGIS Pro%s.|«%s» : carte ArcGIS Pro%s.
«%s»: capa de ArcGIS Pro%s.|«%s»: ArcGIS Pro layer%s.|«%s»: camada do ArcGIS Pro%s.|«%s» : couche ArcGIS Pro%s.
«%s»: diseño de ArcGIS Pro%s.|«%s»: ArcGIS Pro layout%s.|«%s»: layout do ArcGIS Pro%s.|«%s» : mise en page ArcGIS Pro%s.
plano '%s'|drawing '%s'|desenho '%s'|dessin '%s'
metros|metres|metros|mètres
pies|feet|pés|pieds
pulgadas|inches|polegadas|pouces
millas|miles|milhas|milles
1 polígono|1 polygon|1 polígono|1 polygone
1 línea|1 line|1 linha|1 ligne
1 punto|1 point|1 ponto|1 point
1 bloque|1 block|1 bloco|1 bloc
1 texto|1 text|1 texto|1 texte
1 capa|1 layer|1 camada|1 couche
1 tabla|1 table|1 tabela|1 table
1 objeto|1 object|1 objeto|1 objet
1 registro|1 record|1 registro|1 enregistrement
1 fila de tabla|1 table row|1 linha de tabela|1 ligne de table
%d polígonos|%d polygons|%d polígonos|%d polygones
%d líneas|%d lines|%d linhas|%d lignes
%d puntos|%d points|%d pontos|%d points
%d bloques|%d blocks|%d blocos|%d blocs
%d textos|%d texts|%d textos|%d textes
%d capas|%d layers|%d camadas|%d couches
%d tablas|%d tables|%d tabelas|%d tables
%d mapas|%d maps|%d mapas|%d cartes
%d rásters|%d rasters|%d rasters|%d rasters
%d objetos|%d objects|%d objetos|%d objets
%d registros|%d records|%d registros|%d enregistrements
%d filas de tabla|%d table rows|%d linhas de tabela|%d lignes de table
sin unidades|no units|sem unidades|sans unités
milímetros|millimetres|milímetros|millimètres
centímetros|centimetres|centímetros|centimètres
kilómetros|kilometres|quilômetros|kilomètres
pies US|US feet|pés US|pieds US
líneas|lines|linhas|lignes
línea|line|linha|ligne
polilínea|polyline|polilinha|polyligne
polilínea 3D|3D polyline|polilinha 3D|polyligne 3D
círculo|circle|círculo|cercle
polígono|polygon|polígono|polygone
cara 3D|3D face|face 3D|face 3D
guía|leader|linha de chamada|ligne de repère
malla 3D|3D mesh|malha 3D|maillage 3D
«%s» no es un plano DWG, DXF ni DGN (o está dañado).|«%s» is not a DWG, DXF or DGN drawing (or it is damaged).|«%s» não é um desenho DWG, DXF nem DGN (ou está danificado).|«%s» n’est pas un dessin DWG, DXF ou DGN (ou il est endommagé).
«%s» no es un plano DWG, DXF ni DGN.|«%s» is not a DWG, DXF or DGN drawing.|«%s» não é um desenho DWG, DXF nem DGN.|«%s» n’est pas un dessin DWG, DXF ou DGN.
cae sobre las capas de tu proyecto|it falls on your project’s layers|cai sobre as camadas do seu projeto|il tombe sur les couches de votre projet
las coordenadas son grados|the coordinates are degrees|as coordenadas são graus|les coordonnées sont en degrés
las coordenadas son las de la proyección de INEGI para todo México|the coordinates match INEGI’s projection for all of Mexico|as coordenadas são as da projeção do INEGI para todo o México|les coordonnées sont celles de la projection de l’INEGI pour tout le Mexique
las coordenadas parecen UTM y ese es el SRC de tu proyecto|the coordinates look like UTM and that is your project’s CRS|as coordenadas parecem UTM e esse é o SRC do seu projeto|les coordonnées ressemblent à de l’UTM et c’est le SCR de votre projet
parecen UTM, pero el plano no dice la zona|they look like UTM, but the drawing does not state the zone|parecem UTM, mas o desenho não informa o fuso|elles ressemblent à de l’UTM, mais le dessin n’indique pas la zone
coordenadas locales|local coordinates|coordenadas locais|coordonnées locales
el que me dijiste|the one you told me|o que você me disse|celui que vous m’avez indiqué
lo dice su archivo .prj|its .prj file says so|consta no arquivo .prj|c’est indiqué dans son fichier .prj
«%s» es un DGN V8 de MicroStation y QGIS sólo lee el V7. Ábrelo en MicroStation y guárdalo como DXF (o DGN V7); con ArcGIS Pro instalado lo convierto yo.|«%s» is a MicroStation V8 DGN and QGIS only reads V7. Open it in MicroStation and save it as DXF (or DGN V7); with ArcGIS Pro installed I convert it myself.|«%s» é um DGN V8 do MicroStation e o QGIS só lê o V7. Abra-o no MicroStation e salve como DXF (ou DGN V7); com o ArcGIS Pro instalado eu mesmo converto.|«%s» est un DGN V8 de MicroStation et QGIS ne lit que le V7. Ouvrez-le dans MicroStation et enregistrez-le en DXF (ou DGN V7) ; si ArcGIS Pro est installé, je le convertis moi-même.
«%s» es un DWG de AutoCAD %s y QGIS sólo lee directo los DWG 2000. Puedo leerlo con LibreDWG, un lector libre que se descarga una sola vez: dime «instala el lector de DWG». También sirve guardarlo como DXF en AutoCAD.|«%s» is an AutoCAD %s DWG and QGIS only reads DWG 2000 directly. I can read it with LibreDWG, a free reader that is downloaded once: tell me «install the DWG reader». Saving it as DXF in AutoCAD also works.|«%s» é um DWG do AutoCAD %s e o QGIS só lê diretamente os DWG 2000. Posso lê-lo com o LibreDWG, um leitor livre que se baixa uma única vez: diga «instale o leitor de DWG». Também serve salvá-lo como DXF no AutoCAD.|«%s» est un DWG d’AutoCAD %s et QGIS ne lit directement que les DWG 2000. Je peux le lire avec LibreDWG, un lecteur libre à télécharger une seule fois : dites «installe le lecteur DWG». L’enregistrer en DXF dans AutoCAD marche aussi.
Los .mxd son de ArcMap y su formato es cerrado: ábrelo en ArcGIS Pro (Insertar › Importar mapa), guarda el proyecto y dame el .aprx.|.mxd files are from ArcMap and their format is closed: open it in ArcGIS Pro (Insert › Import Map), save the project and give me the .aprx.|Os .mxd são do ArcMap e o formato é fechado: abra-o no ArcGIS Pro (Inserir › Importar mapa), salve o projeto e me dê o .aprx.|Les .mxd viennent d’ArcMap et leur format est fermé : ouvrez-le dans ArcGIS Pro (Insertion › Importer une carte), enregistrez le projet et donnez-moi le .aprx.
Los .lyr son de ArcMap y su formato es cerrado: agrégalo en ArcGIS Pro, guárdalo como archivo de capa (.lyrx) y dámelo.|.lyr files are from ArcMap and their format is closed: add it in ArcGIS Pro, save it as a layer file (.lyrx) and give it to me.|Os .lyr são do ArcMap e o formato é fechado: adicione-o no ArcGIS Pro, salve como arquivo de camada (.lyrx) e me dê.|Les .lyr viennent d’ArcMap et leur format est fermé : ajoutez-le dans ArcGIS Pro, enregistrez-le comme fichier de couche (.lyrx) et donnez-le-moi.
Un .sde es una conexión con usuario a una base corporativa. Pide a quien la administra los datos en una geodatabase de archivos (.gdb) o los datos para conectarte por PostGIS u Oracle desde QGIS.|An .sde is a user connection to an enterprise database. Ask its administrator for the data in a file geodatabase (.gdb) or for the details to connect through PostGIS or Oracle from QGIS.|Um .sde é uma conexão com usuário a um banco corporativo. Peça a quem o administra os dados em um geodatabase de arquivos (.gdb) ou os dados para conectar por PostGIS ou Oracle no QGIS.|Un .sde est une connexion utilisateur à une base d’entreprise. Demandez à son administrateur les données dans une géodatabase fichier (.gdb) ou les paramètres pour vous connecter par PostGIS ou Oracle depuis QGIS.
Los .style son de ArcMap. Ábrelo en ArcGIS Pro, aplica el símbolo a una capa y guárdala como .lyrx.|.style files are from ArcMap. Open it in ArcGIS Pro, apply the symbol to a layer and save it as .lyrx.|Os .style são do ArcMap. Abra-o no ArcGIS Pro, aplique o símbolo a uma camada e salve-a como .lyrx.|Les .style viennent d’ArcMap. Ouvrez-le dans ArcGIS Pro, appliquez le symbole à une couche et enregistrez-la en .lyrx.
Un .stylx es una biblioteca de símbolos de ArcGIS Pro. Aplica el estilo a una capa en ArcGIS Pro, guárdala como .lyrx y lo paso a QGIS.|A .stylx is an ArcGIS Pro symbol library. Apply the style to a layer in ArcGIS Pro, save it as .lyrx and I bring it to QGIS.|Um .stylx é uma biblioteca de símbolos do ArcGIS Pro. Aplique o estilo a uma camada no ArcGIS Pro, salve-a como .lyrx e eu passo para o QGIS.|Un .stylx est une bibliothèque de symboles d’ArcGIS Pro. Appliquez le style à une couche dans ArcGIS Pro, enregistrez-la en .lyrx et je la passe dans QGIS.
Un .vtpk es un paquete de teselas vectoriales para ArcGIS. Dame los datos en .gdb, .gpkg o shapefile.|A .vtpk is a vector tile package for ArcGIS. Give me the data as .gdb, .gpkg or shapefile.|Um .vtpk é um pacote de blocos vetoriais para ArcGIS. Dê-me os dados em .gdb, .gpkg ou shapefile.|Un .vtpk est un paquet de tuiles vectorielles pour ArcGIS. Donnez-moi les données en .gdb, .gpkg ou shapefile.
Un .mmpk es un mapa para la app móvil de ArcGIS. Dame el proyecto (.aprx) o un paquete .mpkx.|An .mmpk is a map for the ArcGIS mobile app. Give me the project (.aprx) or an .mpkx package.|Um .mmpk é um mapa para o aplicativo móvel do ArcGIS. Dê-me o projeto (.aprx) ou um pacote .mpkx.|Un .mmpk est une carte pour l’application mobile d’ArcGIS. Donnez-moi le projet (.aprx) ou un paquet .mpkx.
Un .mmap es un mapa para la app móvil de ArcGIS. Dame el proyecto (.aprx) o un paquete .mpkx.|An .mmap is a map for the ArcGIS mobile app. Give me the project (.aprx) or an .mpkx package.|Um .mmap é um mapa para o aplicativo móvel do ArcGIS. Dê-me o projeto (.aprx) ou um pacote .mpkx.|Un .mmap est une carte pour l’application mobile d’ArcGIS. Donnez-moi le projet (.aprx) ou un paquet .mpkx.
El archivo trae XML con definiciones externas; no lo abro.|The file contains XML with external definitions; I won’t open it.|O arquivo traz XML com definições externas; não vou abri-lo.|Le fichier contient du XML avec des définitions externes ; je ne l’ouvre pas.
No pude leer «%s»: está dañado, protegido o no es un archivo de ArcGIS Pro.|I could not read «%s»: it is damaged, protected or not an ArcGIS Pro file.|Não consegui ler «%s»: está danificado, protegido ou não é um arquivo do ArcGIS Pro.|Je n’ai pas pu lire «%s» : il est endommagé, protégé ou n’est pas un fichier ArcGIS Pro.
«%s» no tiene mapas.|«%s» has no maps.|«%s» não tem mapas.|«%s» n’a pas de cartes.
es un servicio web que QGIS no abre directo|it is a web service that QGIS does not open directly|é um serviço web que o QGIS não abre diretamente|c’est un service web que QGIS n’ouvre pas directement
está en una base de datos corporativa|it is in an enterprise database|está em um banco de dados corporativo|elle est dans une base de données d’entreprise
era una capa temporal en la memoria de ArcGIS|it was a temporary layer in ArcGIS’s memory|era uma camada temporária na memória do ArcGIS|c’était une couche temporaire en mémoire dans ArcGIS
son puntos XY de una tabla: dame la tabla y la agrego como puntos|these are XY points from a table: give me the table and I add it as points|são pontos XY de uma tabela: dê-me a tabela e eu a adiciono como pontos|ce sont des points XY d’une table : donnez-moi la table et je l’ajoute en points
es un mapa base de teselas vectoriales de Esri|it is an Esri vector tile basemap|é um mapa base de blocos vetoriais da Esri|c’est un fond de carte en tuiles vectorielles d’Esri
es una capa de anotación|it is an annotation layer|é uma camada de anotação|c’est une couche d’annotation
su origen no se puede leer (%s)|its source cannot be read (%s)|sua origem não pode ser lida (%s)|sa source ne peut pas être lue (%s)
sin datos|no data|sem dados|sans données
ArcGIS Pro no está instalado en este equipo.|ArcGIS Pro is not installed on this computer.|O ArcGIS Pro não está instalado neste computador.|ArcGIS Pro n’est pas installé sur cet ordinateur.
ArcGIS Pro no pudo convertirlo: %s|ArcGIS Pro could not convert it: %s|O ArcGIS Pro não conseguiu convertê-lo: %s|ArcGIS Pro n’a pas pu le convertir : %s
ArcGIS Pro no respondió (%s).|ArcGIS Pro did not respond (%s).|O ArcGIS Pro não respondeu (%s).|ArcGIS Pro n’a pas répondu (%s).
sin detalle|no details|sem detalhes|sans détail
No encuentro el archivo «%s». Revisa la ruta o arrástralo al chat.|I can’t find the file «%s». Check the path or drag it into the chat.|Não encontro o arquivo «%s». Verifique o caminho ou arraste-o para o chat.|Je ne trouve pas le fichier «%s». Vérifiez le chemin ou glissez-le dans le chat.
No encontré «%s» junto al proyecto, en Descargas, el Escritorio ni Documentos. Dime la ruta completa o arrástralo al chat.|I did not find «%s» next to the project, in Downloads, on the Desktop or in Documents. Tell me the full path or drag it into the chat.|Não encontrei «%s» junto ao projeto, em Downloads, na Área de Trabalho nem em Documentos. Diga o caminho completo ou arraste-o para o chat.|Je n’ai pas trouvé «%s» près du projet, dans Téléchargements, sur le Bureau ni dans Documents. Donnez-moi le chemin complet ou glissez-le dans le chat.
Hay varios archivos parecidos: %s. Dime cuál, con su ruta.|There are several similar files: %s. Tell me which one, with its path.|Há vários arquivos parecidos: %s. Diga qual, com o caminho.|Il y a plusieurs fichiers semblables : %s. Dites-moi lequel, avec son chemin.
No se pudo leer «%s»: el archivo está dañado o no es un plano completo.|«%s» could not be read: the file is damaged or is not a complete drawing.|Não foi possível ler «%s»: o arquivo está danificado ou não é um desenho completo.|Impossible de lire «%s» : le fichier est endommagé ou n’est pas un dessin complet.
No pude convertir «%s» (%s). Guárdalo como DXF en AutoCAD y ábrelo de nuevo.|I could not convert «%s» (%s). Save it as DXF in AutoCAD and open it again.|Não consegui converter «%s» (%s). Salve-o como DXF no AutoCAD e abra de novo.|Je n’ai pas pu convertir «%s» (%s). Enregistrez-le en DXF dans AutoCAD et rouvrez-le.
el lector no dio resultado|the reader gave no result|o leitor não deu resultado|le lecteur n’a rien donné
No reconozco el sistema de coordenadas «%s».|I don’t recognize the coordinate system «%s».|Não reconheço o sistema de coordenadas «%s».|Je ne reconnais pas le système de coordonnées «%s».
«%s»: %s, versión %s.|«%s»: %s, version %s.|«%s»: %s, versão %s.|«%s» : %s, version %s.
y %d capas más|and %d more layers|e mais %d camadas|et %d autres couches
Unidades: %s.|Units: %s.|Unidades: %s.|Unités : %s.
Coordenadas: %s (%s).|Coordinates: %s (%s).|Coordenadas: %s (%s).|Coordonnées : %s (%s).
El plano tiene coordenadas locales: no está georreferido y no va a caer en su lugar del mapa. Se puede ubicar con Capa › Georreferenciador usando puntos conocidos.|The drawing has local coordinates: it is not georeferenced and will not fall in its place on the map. You can place it with Layer › Georeferencer using known points.|O desenho tem coordenadas locais: não está georreferenciado e não vai cair no seu lugar do mapa. Dá para posicioná-lo com Camada › Georreferenciador usando pontos conhecidos.|Le dessin a des coordonnées locales : il n’est pas géoréférencé et ne tombera pas à sa place sur la carte. On peut le caler avec Couche › Géoréférencer avec des points connus.
No sé en qué sistema de coordenadas está (%s). Dímelo, por ejemplo «el plano está en UTM 14N».|I don’t know which coordinate system it uses (%s). Tell me, for example «the drawing is in UTM 14N».|Não sei em que sistema de coordenadas está (%s). Diga-me, por exemplo «o desenho está em UTM 14N».|Je ne sais pas dans quel système de coordonnées il est (%s). Dites-le-moi, par exemple «le dessin est en UTM 14N».
«%s» no tiene objetos en el espacio modelo%s.|«%s» has no objects in model space%s.|«%s» não tem objetos no espaço do modelo%s.|«%s» n’a pas d’objets dans l’espace objet%s.
 (sólo en sus presentaciones)| (only in its layouts)| (só nas suas apresentações)| (seulement dans ses présentations)
El plano no tiene la capa «%s». Tiene: %s.|The drawing has no layer «%s». It has: %s.|O desenho não tem a camada «%s». Tem: %s.|Le dessin n’a pas le calque «%s». Il a : %s.
Abrí el plano «%s» (%s %s): %s.|I opened the drawing «%s» (%s %s): %s.|Abri o desenho «%s» (%s %s): %s.|J’ai ouvert le dessin «%s» (%s %s) : %s.
Lo leí con %s.|I read it with %s.|Li com %s.|Je l’ai lu avec %s.
Estaba en %s; lo pasé a metros.|It was in %s; I converted it to metres.|Estava em %s; passei para metros.|Il était en %s ; je l’ai passé en mètres.
La altura de cada objeto está en el campo «elevacion».|Each object’s height is in the field «elevacion».|A altura de cada objeto está no campo «elevacion».|La hauteur de chaque objet est dans le champ «elevacion».
No encontré estas capas: %s.|I did not find these layers: %s.|Não encontrei estas camadas: %s.|Je n’ai pas trouvé ces couches : %s.
Lo guardé en %s; el plano original no cambia.|I saved it in %s; the original drawing does not change.|Salvei em %s; o desenho original não muda.|Je l’ai enregistré dans %s ; le dessin d’origine ne change pas.
QGIS no pudo abrir el resultado «%s».|QGIS could not open the result «%s».|O QGIS não conseguiu abrir o resultado «%s».|QGIS n’a pas pu ouvrir le résultat «%s».
Ya tienes un lector de DWG (%s): dime qué plano abro.|You already have a DWG reader (%s): tell me which drawing to open.|Você já tem um leitor de DWG (%s): diga qual desenho abro.|Vous avez déjà un lecteur DWG (%s) : dites-moi quel dessin ouvrir.
En este sistema instala LibreDWG desde tu gestor de paquetes (el programa se llama dwg2dxf) y vuelve a pedirme el plano.|On this system install LibreDWG from your package manager (the program is called dwg2dxf) and ask me for the drawing again.|Neste sistema instale o LibreDWG pelo gerenciador de pacotes (o programa se chama dwg2dxf) e peça o desenho de novo.|Sur ce système, installez LibreDWG avec votre gestionnaire de paquets (le programme s’appelle dwg2dxf) et redemandez-moi le dessin.
no encontré el paquete para Windows en la página de LibreDWG|I did not find the Windows package on the LibreDWG page|não encontrei o pacote para Windows na página do LibreDWG|je n’ai pas trouvé le paquet Windows sur la page de LibreDWG
No pude descargar el lector de DWG: %s.|I could not download the DWG reader: %s.|Não consegui baixar o leitor de DWG: %s.|Je n’ai pas pu télécharger le lecteur DWG : %s.
El paquete de LibreDWG trae rutas no válidas; no lo instalé.|The LibreDWG package has invalid paths; I did not install it.|O pacote do LibreDWG traz caminhos inválidos; não o instalei.|Le paquet LibreDWG contient des chemins non valides ; je ne l’ai pas installé.
El paquete de LibreDWG no trae el programa dwg2dxf.|The LibreDWG package does not include the program dwg2dxf.|O pacote do LibreDWG não traz o programa dwg2dxf.|Le paquet LibreDWG ne contient pas le programme dwg2dxf.
Listo, ya puedo abrir planos DWG de cualquier versión. Dime cuál abro.|Done, I can now open DWG drawings of any version. Tell me which one to open.|Pronto, já posso abrir desenhos DWG de qualquer versão. Diga qual abro.|C’est fait, je peux maintenant ouvrir des dessins DWG de toute version. Dites-moi lequel ouvrir.
«%s» no es un archivo de ArcGIS que conozca.|«%s» is not an ArcGIS file I know.|«%s» não é um arquivo do ArcGIS que eu conheça.|«%s» n’est pas un fichier ArcGIS que je connais.
QGIS no puede leer %s. En ArcGIS Pro exporta sus capas a una geodatabase de archivos (.gdb) o a GeoPackage.|QGIS cannot read %s. In ArcGIS Pro export its layers to a file geodatabase (.gdb) or to GeoPackage.|O QGIS não consegue ler %s. No ArcGIS Pro exporte suas camadas para um geodatabase de arquivos (.gdb) ou GeoPackage.|QGIS ne peut pas lire %s. Dans ArcGIS Pro, exportez ses couches vers une géodatabase fichier (.gdb) ou GeoPackage.
esta geodatabase personal (.mdb) sin el controlador de Access|this personal geodatabase (.mdb) without the Access driver|este geodatabase pessoal (.mdb) sem o driver do Access|cette géodatabase personnelle (.mdb) sans le pilote Access
las geodatabases móviles (.geodatabase)|mobile geodatabases (.geodatabase)|os geodatabases móveis (.geodatabase)|les géodatabases mobiles (.geodatabase)
«%s» está vacía, incompleta o en un formato comprimido que QGIS no lee. Copia la carpeta .gdb completa, con todos sus archivos.|«%s» is empty, incomplete or in a compressed format that QGIS does not read. Copy the whole .gdb folder, with all its files.|«%s» está vazio, incompleto ou em um formato comprimido que o QGIS não lê. Copie a pasta .gdb completa, com todos os arquivos.|«%s» est vide, incomplète ou dans un format compressé que QGIS ne lit pas. Copiez le dossier .gdb complet, avec tous ses fichiers.
«%s» no es un paquete de ArcGIS o está dañado.|«%s» is not an ArcGIS package or it is damaged.|«%s» não é um pacote do ArcGIS ou está danificado.|«%s» n’est pas un paquet ArcGIS ou il est endommagé.
«%s» viene comprimido en 7-Zip y este equipo no tiene con qué abrirlo. Instala 7-Zip (gratis), extrae el paquete en una carpeta y dame el .aprx, .mapx o .lyrx de adentro.|«%s» is compressed with 7-Zip and this computer has nothing to open it with. Install 7-Zip (free), extract the package into a folder and give me the .aprx, .mapx or .lyrx inside.|«%s» vem comprimido em 7-Zip e este computador não tem como abri-lo. Instale o 7-Zip (grátis), extraia o pacote em uma pasta e me dê o .aprx, .mapx ou .lyrx de dentro.|«%s» est compressé en 7-Zip et cet ordinateur n’a rien pour l’ouvrir. Installez 7-Zip (gratuit), extrayez le paquet dans un dossier et donnez-moi le .aprx, .mapx ou .lyrx qu’il contient.
El paquete trae rutas no válidas; no lo abrí.|The package has invalid paths; I did not open it.|O pacote traz caminhos inválidos; não o abri.|Le paquet contient des chemins non valides ; je ne l’ai pas ouvert.
El paquete no trae un mapa ni capas de ArcGIS Pro (los de ArcMap traen .mxd, que es cerrado). Sus datos quedaron en %s.|The package has no ArcGIS Pro map or layers (ArcMap ones contain .mxd, which is closed). Its data is in %s.|O pacote não traz mapa nem camadas do ArcGIS Pro (os do ArcMap trazem .mxd, que é fechado). Os dados ficaram em %s.|Le paquet ne contient ni carte ni couches d’ArcGIS Pro (ceux d’ArcMap contiennent un .mxd, format fermé). Ses données sont dans %s.
%s: ráster|%s: raster|%s: raster|%s : raster
sus datos están|its data is there|seus dados estão lá|ses données sont là
servicio web|web service|serviço web|service web
mapa base web|web basemap|mapa base web|fond de carte web
FALTAN sus datos (%s)|its data is MISSING (%s)|FALTAM seus dados (%s)|ses données MANQUENT (%s)
y %d más|and %d more|e mais %d|et %d de plus
Diseños de impresión: %s (los diseños no se pasan a QGIS).|Print layouts: %s (layouts are not brought into QGIS).|Layouts de impressão: %s (os layouts não passam para o QGIS).|Mises en page : %s (elles ne passent pas dans QGIS).
la simbología (%s)|the symbology (%s)|a simbologia (%s)|la symbologie (%s)
%s: no pasó igual %s|%s: did not carry over exactly: %s|%s: não passou igual: %s|%s : n’est pas passé à l’identique : %s
%s: tenía una tabla unida que no se cargó|%s: it had a joined table that was not loaded|%s: tinha uma tabela unida que não foi carregada|%s : elle avait une table jointe qui n’a pas été chargée
%s: es un plano CAD, dime «abre %s»|%s: it is a CAD drawing, tell me «open %s»|%s: é um desenho CAD, diga «abra %s»|%s : c’est un dessin CAO, dites «ouvre %s»
%s: el filtro «%s» no se pudo aplicar y se ven todos los registros|%s: the filter «%s» could not be applied and all records are shown|%s: o filtro «%s» não pôde ser aplicado e aparecem todos os registros|%s : le filtre «%s» n’a pas pu être appliqué et tous les enregistrements sont visibles
La geodatabase no tiene «%s». Tiene: %s.|The geodatabase has no «%s». It has: %s.|O geodatabase não tem «%s». Tem: %s.|La géodatabase n’a pas «%s». Elle a : %s.
La geodatabase tiene %d capas y tablas; dime cuáles abro. Las primeras: %s.|The geodatabase has %d layers and tables; tell me which ones to open. The first ones: %s.|O geodatabase tem %d camadas e tabelas; diga quais abro. As primeiras: %s.|La géodatabase a %d couches et tables ; dites-moi lesquelles ouvrir. Les premières : %s.
QGIS no pudo abrir ninguna capa de «%s».|QGIS could not open any layer of «%s».|O QGIS não conseguiu abrir nenhuma camada de «%s».|QGIS n’a pu ouvrir aucune couche de «%s».
Las copié a %s: ahí sí las puedes editar.|I copied them to %s: you can edit them there.|Copiei-as para %s: ali você pode editá-las.|Je les ai copiées dans %s : là, vous pouvez les modifier.
Están en modo de sólo lectura para no dañar la geodatabase. Para editarlas dime «pásala a GeoPackage».|They are read-only so the geodatabase is not damaged. To edit them tell me «convert it to GeoPackage».|Estão em modo somente leitura para não danificar o geodatabase. Para editá-las diga «passe para GeoPackage».|Elles sont en lecture seule pour ne pas abîmer la géodatabase. Pour les modifier, dites «passe-la en GeoPackage».
Tiene archivos adjuntos (fotos) que no cargué.|It has attachments (photos) that I did not load.|Tem anexos (fotos) que não carreguei.|Elle a des pièces jointes (photos) que je n’ai pas chargées.
No se abrieron: %s.|Not opened: %s.|Não foram abertas: %s.|Non ouvertes : %s.
No pude copiar la geodatabase a GeoPackage: %s|I could not copy the geodatabase to GeoPackage: %s|Não consegui copiar o geodatabase para GeoPackage: %s|Je n’ai pas pu copier la géodatabase en GeoPackage : %s
El proyecto no tiene un mapa «%s». Tiene: %s.|The project has no map «%s». It has: %s.|O projeto não tem um mapa «%s». Tem: %s.|Le projet n’a pas de carte «%s». Il a : %s.
«%s» no tiene mapas con capas.|«%s» has no maps with layers.|«%s» não tem mapas com camadas.|«%s» n’a pas de cartes avec des couches.
«%s» sólo guarda el estilo y la ruta de los datos, no los datos, y no los encuentro:|«%s» only stores the style and the path to the data, not the data itself, and I can’t find it:|«%s» só guarda o estilo e o caminho dos dados, não os dados, e não os encontro:|«%s» ne garde que le style et le chemin des données, pas les données, et je ne les trouve pas :
Copia esos datos en la misma carpeta. Si ya tienes la capa en el proyecto, dime «aplica el estilo %s a <capa>».|Copy that data into the same folder. If the layer is already in the project, tell me «apply the style %s to <layer>».|Copie esses dados para a mesma pasta. Se a camada já está no projeto, diga «aplique o estilo %s a <camada>».|Copiez ces données dans le même dossier. Si la couche est déjà dans le projet, dites «applique le style %s à <couche>».
No pude abrir capas de «%s»:|I could not open layers from «%s»:|Não consegui abrir camadas de «%s»:|Je n’ai pas pu ouvrir de couches de «%s» :
no trae lo que pediste|it does not contain what you asked for|não traz o que você pediu|il ne contient pas ce que vous avez demandé
No encontré los datos de:|I did not find the data of:|Não encontrei os dados de:|Je n’ai pas trouvé les données de :
Cópialos en la carpeta del archivo y vuelve a pedírmelo.|Copy it into the file’s folder and ask me again.|Copie-os para a pasta do arquivo e peça de novo.|Copiez-les dans le dossier du fichier et redemandez-le-moi.
No se pueden abrir en QGIS:|These cannot be opened in QGIS:|Não podem ser abertas no QGIS:|Impossibles à ouvrir dans QGIS :
Revisa esto:|Check this:|Verifique isto:|À vérifier :
No está en el archivo: %s.|Not in the file: %s.|Não está no arquivo: %s.|Pas dans le fichier : %s.
Los diseños de impresión (%s) no se pasan a QGIS; pídeme un mapa y lo armo aquí.|Print layouts (%s) are not brought into QGIS; ask me for a map and I build it here.|Os layouts de impressão (%s) não passam para o QGIS; peça um mapa e eu o monto aqui.|Les mises en page (%s) ne passent pas dans QGIS ; demandez-moi une carte et je la compose ici.
Una geodatabase no guarda estilos: dame el .lyrx.|A geodatabase does not store styles: give me the .lyrx.|Um geodatabase não guarda estilos: dê-me o .lyrx.|Une géodatabase n’enregistre pas les styles : donnez-moi le .lyrx.
«%s» no trae simbología para %s, que es lo que tiene '%s'.|«%s» has no symbology for %s, which is what '%s' has.|«%s» não traz simbologia para %s, que é o que '%s' tem.|«%s» n’a pas de symbologie pour %s, ce que contient '%s'.
un ráster|a raster|um raster|un raster
esta capa|this layer|esta camada|cette couche
El archivo trae varias capas: %s. ¿Cuál estilo uso para '%s'?|The file has several layers: %s. Which style do I use for '%s'?|O arquivo traz várias camadas: %s. Qual estilo uso para '%s'?|Le fichier contient plusieurs couches : %s. Quel style utiliser pour '%s' ?
Puse en '%s' la simbología de «%s».|'%s' now has the symbology of «%s».|Coloquei em '%s' a simbologia de «%s».|J’ai mis sur '%s' la symbologie de «%s».
No pasó igual: %s.|Did not carry over exactly: %s.|Não passou igual: %s.|N’est pas passé à l’identique : %s.
una imagen que no viene dentro del archivo|an image that is not inside the file|uma imagem que não vem dentro do arquivo|une image absente du fichier
una imagen EMF|an EMF image|uma imagem EMF|une image EMF
densidad de puntos|dot density|densidade de pontos|densité de points
gráficas en el mapa|charts on the map|gráficos no mapa|diagrammes sur la carte
símbolos de diccionario|dictionary symbols|símbolos de dicionário|symboles de dictionnaire
representaciones cartográficas|cartographic representations|representações cartográficas|représentations cartographiques
la clasificación sin clases|the classification without classes|a classificação sem classes|la classification sans classes
los colores del ráster|the raster’s colors|as cores do raster|les couleurs du raster
símbolo de línea %s|line symbol %s|símbolo de linha %s|symbole de ligne %s
relleno %s|fill %s|preenchimento %s|remplissage %s
marcador %s|marker %s|marcador %s|symbole ponctuel %s
la simbología de %s|the symbology of %s|a simbologia de %s|la symbologie de %s
los tamaños proporcionales|the proportional sizes|os tamanhos proporcionais|les tailles proportionnelles
líneas con degradado o imagen (quedaron de un color)|lines with a gradient or image (left in one color)|linhas com degradê ou imagem (ficaram de uma cor)|lignes en dégradé ou image (laissées d’une couleur)
relleno de puntos al azar (quedó en rejilla)|random dot fill (left as a grid)|preenchimento de pontos aleatórios (ficou em grade)|remplissage de points aléatoires (laissé en grille)
un efecto de línea (%s)|a line effect (%s)|um efeito de linha (%s)|un effet de ligne (%s)
un símbolo de la letra «%s», que no está instalada|a symbol from the font «%s», which is not installed|um símbolo da fonte «%s», que não está instalada|un symbole de la police «%s», qui n’est pas installée
texto dentro de un marcador|text inside a marker|texto dentro de um marcador|du texte dans un symbole ponctuel
las categorías usan el campo «%s», que la capa no tiene|the categories use the field «%s», which the layer does not have|as categorias usam o campo «%s», que a camada não tem|les catégories utilisent le champ «%s», absent de la couche
la clasificación usa el campo «%s», que la capa no tiene|the classification uses the field «%s», which the layer does not have|a classificação usa o campo «%s», que a camada não tem|la classification utilise le champ «%s», absent de la couche
colores sin clases (los dejé en 10 clases)|unclassed colors (left as 10 classes)|cores sem classes (deixei em 10 classes)|couleurs sans classes (laissées en 10 classes)
una etiqueta con código (dejé sólo el campo «%s»)|a label with code (I kept only the field «%s»)|um rótulo com código (deixei só o campo «%s»)|une étiquette avec du code (je n’ai gardé que le champ «%s»)
una etiqueta con código («%s»)|a label with code («%s»)|um rótulo com código («%s»)|une étiquette avec du code («%s»)
Sí. De CAD abro DXF y DWG (los DWG posteriores a AutoCAD 2000 necesitan un lector libre que descargo una vez si me lo pides) y DGN V7: separo líneas, polígonos, bloques y textos con sus colores.|Yes. From CAD I open DXF and DWG (DWG files later than AutoCAD 2000 need a free reader that I download once if you ask me) and DGN V7: I separate lines, polygons, blocks and texts with their colors.|Sim. De CAD abro DXF e DWG (os DWG posteriores ao AutoCAD 2000 precisam de um leitor livre que baixo uma vez se você pedir) e DGN V7: separo linhas, polígonos, blocos e textos com suas cores.|Oui. En CAO j’ouvre les DXF et DWG (les DWG postérieurs à AutoCAD 2000 demandent un lecteur libre que je télécharge une fois si vous me le demandez) et les DGN V7 : je sépare lignes, polygones, blocs et textes avec leurs couleurs.
De ArcGIS Pro abro geodatabases (.gdb), capas (.lyrx), mapas (.mapx), proyectos (.aprx) y paquetes (.mpkx, .lpkx) con su simbología.|From ArcGIS Pro I open geodatabases (.gdb), layers (.lyrx), maps (.mapx), projects (.aprx) and packages (.mpkx, .lpkx) with their symbology.|Do ArcGIS Pro abro geodatabases (.gdb), camadas (.lyrx), mapas (.mapx), projetos (.aprx) e pacotes (.mpkx, .lpkx) com sua simbologia.|D’ArcGIS Pro j’ouvre les géodatabases (.gdb), couches (.lyrx), cartes (.mapx), projets (.aprx) et paquets (.mpkx, .lpkx) avec leur symbologie.
No puedo leer .mxd ni .lyr de ArcMap, ni pasar los diseños de impresión.|I can’t read ArcMap’s .mxd or .lyr, or bring over print layouts.|Não consigo ler .mxd nem .lyr do ArcMap, nem passar os layouts de impressão.|Je ne peux pas lire les .mxd ni les .lyr d’ArcMap, ni reprendre les mises en page.
Arrastra el archivo al chat o dime su ruta.|Drag the file into the chat or tell me its path.|Arraste o arquivo para o chat ou diga o caminho.|Glissez le fichier dans le chat ou donnez-moi son chemin.
¿Cuál archivo? Arrástralo al chat o dime su ruta, por ejemplo «abre D:/Planos/lotes.dwg» o «abre D:/Datos/Municipio.gdb».|Which file? Drag it into the chat or tell me its path, for example «open D:/Plans/lots.dwg» or «open D:/Data/City.gdb».|Qual arquivo? Arraste-o para o chat ou diga o caminho, por exemplo «abra D:/Planos/lotes.dwg» ou «abra D:/Dados/Municipio.gdb».|Quel fichier ? Glissez-le dans le chat ou donnez-moi son chemin, par exemple «ouvre D:/Plans/lots.dwg» ou «ouvre D:/Donnees/Ville.gdb».
¿A qué capa del proyecto le pongo el estilo de «%s»?|Which project layer should get the style of «%s»?|Em qual camada do projeto coloco o estilo de «%s»?|À quelle couche du projet dois-je appliquer le style de «%s» ?
Reviso qué trae el archivo.|Checking what the file contains.|Verifico o que o arquivo traz.|Je regarde ce que contient le fichier.
Abro el plano.|Opening the drawing.|Abro o desenho.|J’ouvre le dessin.
Abro el archivo de ArcGIS.|Opening the ArcGIS file.|Abro o arquivo do ArcGIS.|J’ouvre le fichier ArcGIS.
Abro los %d archivos.|Opening the %d files.|Abro os %d arquivos.|J’ouvre les %d fichiers.
Instalo el lector de DWG.|Installing the DWG reader.|Instalo o leitor de DWG.|J’installe le lecteur DWG.
Instalo el lector de DWG y abro el plano.|Installing the DWG reader and opening the drawing.|Instalo o leitor de DWG e abro o desenho.|J’installe le lecteur DWG et j’ouvre le dessin.
Pongo en «%s» la simbología de ArcGIS.|Applying the ArcGIS symbology to «%s».|Coloco em «%s» a simbologia do ArcGIS.|J’applique à «%s» la symbologie ArcGIS.
Vuelvo a abrir el plano con sus contornos cerrados como polígonos.|Reopening the drawing with its closed outlines as polygons.|Abro de novo o desenho com os contornos fechados como polígonos.|Je rouvre le dessin avec ses contours fermés en polygones.
Separo el plano: una capa por cada capa de CAD.|Splitting the drawing: one layer per CAD layer.|Separo o desenho: uma camada para cada camada de CAD.|Je sépare le dessin : une couche par calque de CAO.
Ordeno el plano: líneas, textos y bloques aparte.|Tidying the drawing: lines, texts and blocks apart.|Organizo o desenho: linhas, textos e blocos à parte.|Je range le dessin : lignes, textes et blocs à part.
Pongo el plano en %s.|Setting the drawing to %s.|Coloco o desenho em %s.|Je mets le dessin en %s.
Revisar archivo|Inspect file|Verificar arquivo|Inspecter le fichier
Abrir plano de CAD|Open CAD drawing|Abrir desenho CAD|Ouvrir un dessin CAO
Instalar lector de DWG|Install DWG reader|Instalar leitor de DWG|Installer le lecteur DWG
Abrir archivo de ArcGIS|Open ArcGIS file|Abrir arquivo do ArcGIS|Ouvrir un fichier ArcGIS
Aplicar estilo de ArcGIS|Apply ArcGIS style|Aplicar estilo do ArcGIS|Appliquer un style ArcGIS
Recibí «%s». Es un plano de CAD: separo líneas, polígonos, bloques y textos, por ejemplo:|I got «%s». It is a CAD drawing: I separate lines, polygons, blocks and texts, for example:|Recebi «%s». É um desenho CAD: separo linhas, polígonos, blocos e textos, por exemplo:|J’ai reçu «%s». C’est un dessin CAO : je sépare lignes, polygones, blocs et textes, par exemple :
Recibí «%s». Es de ArcGIS: lo abro con sus grupos y su simbología, por ejemplo:|I got «%s». It is from ArcGIS: I open it with its groups and symbology, for example:|Recebi «%s». É do ArcGIS: abro com seus grupos e sua simbologia, por exemplo:|J’ai reçu «%s». Il vient d’ArcGIS : je l’ouvre avec ses groupes et sa symbologie, par exemple :
Ábrelo|Open it|Abra-o|Ouvre-le
Ábrelo separado por capas|Open it with one layer per CAD layer|Abra-o separado por camadas|Ouvre-le avec une couche par calque
Ábrelo con los contornos cerrados en polígonos|Open it with closed outlines as polygons|Abra-o com os contornos fechados em polígonos|Ouvre-le avec les contours fermés en polygones
¿Qué trae?|What’s in it?|O que tem nele?|Que contient-il ?
Aplica su estilo a la capa activa|Apply its style to the active layer|Aplique seu estilo à camada ativa|Applique son style à la couche active
Ábrelo y pásalo a GeoPackage|Open it and convert it to GeoPackage|Abra-o e passe para GeoPackage|Ouvre-le et passe-le en GeoPackage
Abrí el plano «{path}» y separé líneas, polígonos, bloques y textos: un plano de CAD llega con todo revuelto en una sola capa y así no se puede analizar ni pintar.|I opened the drawing «{path}» and separated lines, polygons, blocks and texts: a CAD drawing arrives all mixed in one layer and cannot be analyzed or styled that way.|Abri o desenho «{path}» e separei linhas, polígonos, blocos e textos: um desenho CAD chega todo misturado em uma só camada e assim não dá para analisar nem pintar.|J’ai ouvert le dessin «{path}» et séparé lignes, polygones, blocs et textes : un dessin CAO arrive tout mélangé dans une seule couche, impossible à analyser ou à styler.
Abrí «{path}» con sus grupos y su simbología traducida a QGIS.|I opened «{path}» with its groups and its symbology translated to QGIS.|Abri «{path}» com seus grupos e sua simbologia traduzida para o QGIS.|J’ai ouvert «{path}» avec ses groupes et sa symbologie traduite pour QGIS.
Traduje la simbología de «{path}» a QGIS y la puse en «{layer}».|I translated the symbology of «{path}» to QGIS and applied it to «{layer}».|Traduzi a simbologia de «{path}» para o QGIS e a coloquei em «{layer}».|J’ai traduit la symbologie de «{path}» pour QGIS et je l’ai mise sur «{layer}».
Instalé LibreDWG, un lector libre: QGIS y GDAL por sí solos sólo leen algunos DWG antiguos.|I installed LibreDWG, a free reader: QGIS and GDAL on their own only read some old DWG files.|Instalei o LibreDWG, um leitor livre: o QGIS e o GDAL sozinhos só leem alguns DWG antigos.|J’ai installé LibreDWG, un lecteur libre : QGIS et GDAL seuls ne lisent que quelques anciens DWG.
Menú Proyecto › Importar/Exportar › Importar capas de DWG/DXF.|Menu Project › Import/Export › Import Layers from DWG/DXF.|Menu Projeto › Importar/Exportar › Importar camadas de DWG/DXF.|Menu Projet › Importer/Exporter › Importer des couches depuis DWG/DXF.
Elige el archivo y un GeoPackage de destino; pulsa Importar.|Choose the file and a target GeoPackage; press Import.|Escolha o arquivo e um GeoPackage de destino; pressione Importar.|Choisissez le fichier et un GeoPackage de destination ; cliquez sur Importer.
Indica el SRC del plano: un DWG o DXF casi nunca lo trae escrito.|Set the drawing’s CRS: a DWG or DXF almost never states it.|Indique o SRC do desenho: um DWG ou DXF quase nunca o traz escrito.|Indiquez le SCR du dessin : un DWG ou DXF ne le précise presque jamais.
Para los contornos cerrados: Vectorial › Herramientas de geometría › Líneas a polígonos.|For closed outlines: Vector › Geometry Tools › Lines to Polygons.|Para os contornos fechados: Vetor › Geometrias › Linhas para polígonos.|Pour les contours fermés : Vecteur › Outils de géométrie › Lignes vers polygones.
Una geodatabase: menú Capa › Añadir capa › Añadir capa vectorial › Directorio › OpenFileGDB, y elige la carpeta .gdb.|A geodatabase: menu Layer › Add Layer › Add Vector Layer › Directory › OpenFileGDB, and choose the .gdb folder.|Um geodatabase: menu Camada › Adicionar camada › Vetorial › Diretório › OpenFileGDB, e escolha a pasta .gdb.|Une géodatabase : menu Couche › Ajouter une couche › Vecteur › Répertoire › OpenFileGDB, puis choisissez le dossier .gdb.
Un .lyrx, .mapx o .aprx no se abre desde los menús de QGIS: agrega sus datos y rehaz los colores a mano.|A .lyrx, .mapx or .aprx cannot be opened from QGIS’s menus: add its data and redo the colors by hand.|Um .lyrx, .mapx ou .aprx não abre pelos menus do QGIS: adicione os dados e refaça as cores à mão.|Un .lyrx, .mapx ou .aprx ne s’ouvre pas depuis les menus de QGIS : ajoutez ses données et refaites les couleurs à la main.
QGIS no lee .lyrx: abre las propiedades de «{layer}» › Simbología y rehaz las clases con los mismos campos y colores.|QGIS does not read .lyrx: open the properties of «{layer}» › Symbology and redo the classes with the same fields and colors.|O QGIS não lê .lyrx: abra as propriedades de «{layer}» › Simbologia e refaça as classes com os mesmos campos e cores.|QGIS ne lit pas les .lyrx : ouvrez les propriétés de «{layer}» › Symbologie et refaites les classes avec les mêmes champs et couleurs.
Convierte los contornos cerrados del plano en polígonos|Convert the closed outlines of the drawing to polygons|Converta os contornos fechados do desenho em polígonos|Convertis les contours fermés du dessin en polygones
Separa el plano por capas|Split the drawing by layers|Separe o desenho por camadas|Sépare le dessin par calques""".split("\n")]
