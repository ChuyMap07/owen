"""Traducciones de la 2.72.0: escenas 3D en pestañas. Escribe owen/resources/i18n/{en,pt,fr}.v272_3d.json."""
import json
import os

T = [tuple(p.strip() for p in row.split("|")) for row in """\
Desde el sur|From the south|Do sul|Depuis le sud
Desde el oeste|From the west|Do oeste|Depuis l'ouest
Desde el norte|From the north|Do norte|Depuis le nord
Desde el este|From the east|Do leste|Depuis l'est
Desde arriba|From above|De cima|D'en haut
Ver en 3D|See in 3D|Ver em 3D|Voir en 3D
Guardar modelo 3D|Save 3D model|Salvar modelo 3D|Enregistrer le modèle 3D
Relieve con volumen en 3D|Relief with volume in 3D|Relevo com volume em 3D|Relief en volume en 3D
Levantar una capa en 3D|Raise a layer in 3D|Levantar uma camada em 3D|Élever une couche en 3D
Escenas 3D|3D scenes|Cenas 3D|Scènes 3D
Preparo la escena 3D…|Preparing the 3D scene…|Preparando a cena 3D…|Je prépare la scène 3D…
Cuántas veces se estira el relieve|How many times the relief is stretched|Quantas vezes o relevo é esticado|Combien de fois le relief est étiré
Vista|View|Vista|Vue
Desde dónde se mira la escena|Where the scene is seen from|De onde se vê a cena|D'où l'on regarde la scène
Paredes|Walls|Paredes|Parois
Cierra los bordes del terreno para que se vea como un bloque macizo|Closes the edges of the terrain so it looks like a solid block|Fecha as bordas do terreno para que pareça um bloco maciço|Ferme les bords du terrain pour qu'il ressemble à un bloc plein
Volumen|Volume|Volume|Volume
Convierte el relieve en una maqueta de capas o en curvas gruesas|Turns the relief into a layered model or thick contours|Transforma o relevo em uma maquete de camadas ou em curvas grossas|Transforme le relief en maquette de couches ou en courbes épaisses
Terrazas apiladas…|Stacked terraces…|Terraços empilhados…|Terrasses empilées…
Curvas de nivel con volumen…|Contour lines with volume…|Curvas de nível com volume…|Courbes de niveau avec volume…
Capas 3D|3D layers|Camadas 3D|Couches 3D
Levanta edificios, muros o puntos: altura, forma y color de cada capa|Raise buildings, walls or points: height, shape and color of each layer|Levanta edifícios, muros ou pontos: altura, forma e cor de cada camada|Élève bâtiments, murs ou points : hauteur, forme et couleur de chaque couche
Guardar modelo|Save model|Salvar modelo|Enregistrer le modèle
Página web para compartir|Web page to share|Página web para compartilhar|Page web à partager
GLB para Blender|GLB for Blender|GLB para o Blender|GLB pour Blender
STL para impresora 3D|STL for 3D printing|STL para impressora 3D|STL pour imprimante 3D
Relieve ×%g|Relief ×%g|Relevo ×%g|Relief ×%g
Esta versión de QGIS no deja preparar la vista 3D desde un complemento.|This version of QGIS does not let a plugin set up the 3D view.|Esta versão do QGIS não deixa um complemento preparar a vista 3D.|Cette version de QGIS ne permet pas à une extension de préparer la vue 3D.
La vista 3D se puede manejar por completo desde QGIS 3.42; en las anteriores Owen usa su página 3D.|The 3D view can be fully controlled from QGIS 3.42 on; in earlier versions Owen uses its own 3D page.|A vista 3D pode ser controlada por completo a partir do QGIS 3.42; nas anteriores o Owen usa a sua página 3D.|La vue 3D est entièrement pilotable depuis QGIS 3.42 ; avant, Owen utilise sa propre page 3D.
Esta versión de QGIS no puede mostrar la escena aquí. Pídeme «guárdala como página web».|This version of QGIS cannot show the scene here. Ask me “save it as a web page”.|Esta versão do QGIS não consegue mostrar a cena aqui. Peça-me «salve a cena 3D como página web».|Cette version de QGIS ne peut pas afficher la scène ici. Demandez-moi « enregistre la scène 3D en page web ».
guarda la escena 3D como página web|save the 3D scene as a web page|salve a cena 3D como página web|enregistre la scène 3D en page web
guarda la escena 3D para Blender|save the 3D scene for Blender|salve a cena 3D para o Blender|enregistre la scène 3D pour Blender
guarda la escena 3D para impresora 3D|save the 3D scene for a 3D printer|salve a cena 3D para impressora 3D|enregistre la scène 3D pour imprimante 3D
haz terrazas apiladas en la escena 3D cada %g m|make stacked terraces in the 3D scene every %g m|faça terraços empilhados na cena 3D a cada %g m|fais des terrasses empilées dans la scène 3D tous les %g m
haz curvas de nivel con volumen en la escena 3D cada %g m|make contour lines with volume in the 3D scene every %g m|faça curvas de nível com volume na cena 3D a cada %g m|fais des courbes de niveau avec volume dans la scène 3D tous les %g m
Relieve con volumen|Relief with volume|Relevo com volume|Relief en volume
relieve con volumen|relief with volume|relevo com volume|relief en volume
Metros entre un escalón y otro:|Metres between one step and the next:|Metros entre um degrau e outro:|Mètres entre deux marches :
No encuentro el terreno de esta escena (%s). Pídemela otra vez.|I can't find the terrain of this scene (%s). Ask me for it again.|Não encontro o terreno desta cena (%s). Peça-a de novo.|Je ne trouve pas le terrain de cette scène (%s). Redemandez-la-moi.
QGIS no abrió la vista 3D. Revisa que tu tarjeta de video admita OpenGL.|QGIS did not open the 3D view. Check that your graphics card supports OpenGL.|O QGIS não abriu a vista 3D. Verifique se a sua placa de vídeo aceita OpenGL.|QGIS n'a pas ouvert la vue 3D. Vérifiez que votre carte graphique prend en charge OpenGL.
Relieve|Relief|Relevo|Relief
La vista 3D se cerró. Vuelve a entrar a esta pestaña para abrirla.|The 3D view was closed. Come back to this tab to open it.|A vista 3D foi fechada. Volte a esta aba para abri-la.|La vue 3D a été fermée. Revenez sur cet onglet pour l'ouvrir.
Primero abre una escena 3D: pídeme «muéstrame este mapa en 3D».|Open a 3D scene first: ask me “show me this map in 3D”.|Primeiro abra uma cena 3D: peça-me «mostre este mapa em 3D».|Ouvrez d'abord une scène 3D : demandez-moi « montre-moi cette carte en 3D ».
La capa «%s» no dice cuánto miden sus edificios. Dime una altura («de 6 m») o un campo.|Layer “%s” does not say how tall its buildings are. Give me a height (“6 m”) or a field.|A camada «%s» não diz a altura dos edifícios. Diga uma altura («de 6 m») ou um campo.|La couche « %s » n'indique pas la hauteur des bâtiments. Donnez une hauteur (« 6 m ») ou un champ.
La zona es demasiado grande para verla en 3D. Elige un municipio, una sierra o una vista más cercana.|The area is too large to see in 3D. Choose a municipality, a mountain range or a closer view.|A zona é grande demais para ver em 3D. Escolha um município, uma serra ou uma vista mais próxima.|La zone est trop grande pour la 3D. Choisissez une commune, un massif ou une vue plus rapprochée.
La zona mide %.0f km de lado y el 3D llega a %d km. Elige un municipio, una sierra o una vista más cercana.|The area is %.0f km across and 3D goes up to %d km. Choose a municipality, a mountain range or a closer view.|A zona mede %.0f km de lado e o 3D vai até %d km. Escolha um município, uma serra ou uma vista mais próxima.|La zone mesure %.0f km de côté et la 3D va jusqu'à %d km. Choisissez une commune, un massif ou une vue plus rapprochée.
Terreno: Copernicus DEM GLO-30 (ESA)|Terrain: Copernicus DEM GLO-30 (ESA)|Terreno: Copernicus DEM GLO-30 (ESA)|Terrain : Copernicus DEM GLO-30 (ESA)
Edificios: Overture Maps, OpenStreetMap y otros (ODbL)|Buildings: Overture Maps, OpenStreetMap and others (ODbL)|Edifícios: Overture Maps, OpenStreetMap e outros (ODbL)|Bâtiments : Overture Maps, OpenStreetMap et autres (ODbL)
El MDE no tiene datos en la zona.|The DEM has no data in the area.|O MDE não tem dados na zona.|Le MNT n'a pas de données dans la zone.
No hay terreno en la zona: ¿es mar abierto?|There is no terrain in the area: is it open sea?|Não há terreno na zona: é mar aberto?|Il n'y a pas de terrain dans la zone : est-ce la pleine mer ?
Los edificios se pueden ver en zonas de hasta %d km de lado, y ésta mide %.0f km. Acerca el mapa a un barrio.|Buildings can be shown in areas up to %d km across, and this one is %.0f km. Zoom the map in to a neighborhood.|Os edifícios podem ser vistos em zonas de até %d km de lado, e esta mede %.0f km. Aproxime o mapa a um bairro.|Les bâtiments s'affichent dans des zones de %d km de côté au plus, et celle-ci mesure %.0f km. Rapprochez la carte d'un quartier.
No entendí desde dónde mirar. Usa norte, sur, este, oeste, noreste, noroeste, sureste, suroeste o arriba.|I didn't understand where to look from. Use north, south, east, west, northeast, northwest, southeast, southwest or above.|Não entendi de onde olhar. Use norte, sul, leste, oeste, nordeste, noroeste, sudeste, sudoeste ou de cima.|Je n'ai pas compris d'où regarder. Utilisez nord, sud, est, ouest, nord-est, nord-ouest, sud-est, sud-ouest ou d'en haut.
La exageración del relieve va de 1 a 10.|Relief exaggeration goes from 1 to 10.|O exagero do relevo vai de 1 a 10.|L'exagération du relief va de 1 à 10.
%s: %.1f × %.1f km, de %.0f a %.0f m de altitud, con el relieve ×%g.|%s: %.1f × %.1f km, from %.0f to %.0f m of elevation, with relief ×%g.|%s: %.1f × %.1f km, de %.0f a %.0f m de altitude, com o relevo ×%g.|%s : %.1f × %.1f km, de %.0f à %.0f m d'altitude, avec le relief ×%g.
vista 3D|3D view|vista 3D|vue 3D
Página web: ábrela con doble clic o mándala al teléfono; no necesita Internet.|Web page: open it with a double click or send it to your phone; it needs no Internet.|Página web: abra com um duplo clique ou mande para o telefone; não precisa de Internet.|Page web : ouvrez-la d'un double-clic ou envoyez-la au téléphone ; elle marche sans Internet.
GLB: para Blender o el Visor 3D de Windows.|GLB: for Blender or the Windows 3D Viewer.|GLB: para o Blender ou o Visualizador 3D do Windows.|GLB : pour Blender ou la Visionneuse 3D de Windows.
STL: maqueta de %g mm de lado, escala 1:%s.|STL: model %g mm wide, scale 1:%s.|STL: maquete de %g mm de lado, escala 1:%s.|STL : maquette de %g mm de côté, échelle 1:%s.
La maqueta puede medir de 20 a 1000 mm por lado.|The model can be 20 to 1000 mm per side.|A maquete pode medir de 20 a 1000 mm por lado.|La maquette peut mesurer de 20 à 1000 mm de côté.
No hay relieve en la zona.|There is no relief in the area.|Não há relevo na zona.|Il n'y a pas de relief dans la zone.
Agregué %d terrazas a «%s», una cada %g m.|I added %d terraces to “%s”, one every %g m.|Adicionei %d terraços a «%s», um a cada %g m.|J'ai ajouté %d terrasses à « %s », une tous les %g m.
Agregué curvas con volumen en %d altitudes a «%s», una cada %g m.|I added contours with volume at %d elevations to “%s”, one every %g m.|Adicionei curvas com volume em %d altitudes a «%s», uma a cada %g m.|J'ai ajouté des courbes en volume à %d altitudes à « %s », une tous les %g m.
Esta versión de QGIS no permite cambiar el 3D de una capa desde Owen. Actualiza QGIS a la 3.42 o más nueva.|This version of QGIS does not allow changing a layer's 3D from Owen. Update QGIS to 3.42 or newer.|Esta versão do QGIS não permite mudar o 3D de uma camada pelo Owen. Atualize o QGIS para a 3.42 ou mais nova.|Cette version de QGIS ne permet pas de changer la 3D d'une couche depuis Owen. Mettez QGIS à jour vers la 3.42 ou plus récente.
«%s» quedó plana sobre el terreno.|“%s” is now flat on the terrain.|«%s» ficou plana sobre o terreno.|« %s » est maintenant à plat sur le terrain.
«%s» ya se ve en 3D.|“%s” is now shown in 3D.|«%s» já aparece em 3D.|« %s » s'affiche maintenant en 3D.
La capa «%s» no tiene el campo «%s». Campos: %s.|Layer “%s” has no field “%s”. Fields: %s.|A camada «%s» não tem o campo «%s». Campos: %s.|La couche « %s » n'a pas de champ « %s ». Champs : %s.
Para levantar edificios necesito polígonos; «%s» no lo es.|To raise buildings I need polygons; “%s” is not a polygon layer.|Para levantar edifícios preciso de polígonos; «%s» não é.|Pour élever des bâtiments il me faut des polygones ; « %s » n'en a pas.
«%s» no tiene sistema de referencia. Asígnalo antes de verla en 3D.|“%s” has no coordinate reference system. Assign it before viewing it in 3D.|«%s» não tem sistema de referência. Atribua um antes de vê-la em 3D.|« %s » n'a pas de système de référence. Attribuez-le avant de l'afficher en 3D.
El MDE «%s» no cubre %s.|DEM “%s” does not cover %s.|O MDE «%s» não cobre %s.|Le MNT « %s » ne couvre pas %s.
«%s» no sirve como MDE: hace falta un ráster guardado en el equipo y con sistema de coordenadas.|“%s” can't be used as a DEM: it must be a raster saved on this computer with a coordinate system.|«%s» não serve como MDE: é preciso um raster salvo no computador e com sistema de coordenadas.|« %s » ne peut pas servir de MNT : il faut un raster enregistré sur l'ordinateur, avec un système de coordonnées.
Terreno: capa «%s»|Terrain: layer “%s”|Terreno: camada «%s»|Terrain : couche « %s »
Edificios: capa «%s»|Buildings: layer “%s”|Edifícios: camada «%s»|Bâtiments : couche « %s »
No pude leer el MDE en la zona.|I could not read the DEM in the area.|Não consegui ler o MDE na zona.|Je n'ai pas pu lire le MNT dans la zone.
No pude bajar el terreno. Revisa tu conexión o usa un MDE tuyo: «con el MDE …».|I could not download the terrain. Check your connection or use your own DEM.|Não consegui baixar o terreno. Verifique a conexão ou use um MDE seu.|Je n'ai pas pu télécharger le terrain. Vérifiez votre connexion ou utilisez votre propre MNT.
Ningún polígono de «%s» tiene altura dentro de la zona.|No polygon in “%s” has a height inside the area.|Nenhum polígono de «%s» tem altura dentro da zona.|Aucun polygone de « %s » n'a de hauteur dans la zone.
Overture Maps no tiene edificios en esta zona.|Overture Maps has no buildings in this area.|O Overture Maps não tem edifícios nesta zona.|Overture Maps n'a pas de bâtiments dans cette zone.
Puse los %d edificios más grandes de %d para que el archivo abra bien.|I used the %d largest buildings out of %d so the file opens smoothly.|Coloquei os %d maiores edifícios de %d para que o arquivo abra bem.|J'ai mis les %d plus grands bâtiments sur %d pour que le fichier s'ouvre bien.
%d edificios no se incluyeron: se salen del borde o su contorno se cruza.|%d buildings were left out: they cross the edge or their outline intersects itself.|%d edifícios ficaram de fora: passam da borda ou o contorno se cruza.|%d bâtiments n'ont pas été inclus : ils dépassent du bord ou leur contour se croise.
Arrastra para girar, usa la rueda o dos dedos para acercar y el botón derecho para moverte.|Drag to rotate, use the wheel or two fingers to zoom and the right button to move.|Arraste para girar, use a roda ou dois dedos para aproximar e o botão direito para se mover.|Faites glisser pour tourner, la molette ou deux doigts pour zoomer et le bouton droit pour vous déplacer.
Ver hacia el norte|Look north|Olhar para o norte|Regarder vers le nord
Vista inicial|Initial view|Vista inicial|Vue initiale
Guardar imagen|Save image|Salvar imagem|Enregistrer l'image
Este navegador no puede mostrar 3D. Abre el archivo en Chrome, Edge o Firefox.|This browser cannot show 3D. Open the file in Chrome, Edge or Firefox.|Este navegador não consegue mostrar 3D. Abra o arquivo no Chrome, Edge ou Firefox.|Ce navigateur ne peut pas afficher la 3D. Ouvrez le fichier dans Chrome, Edge ou Firefox.
Listo, la escena «%s» quedó así: %s.|Done, scene “%s” now has: %s.|Pronto, a cena «%s» ficou assim: %s.|C'est fait, la scène « %s » est maintenant ainsi : %s.
relieve ×%g|relief ×%g|relevo ×%g|relief ×%g
vista desde arriba|view from above|vista de cima|vue d'en haut
vista desde el %s|view from the %s|vista do %s|vue depuis le %s
con paredes|with walls|com paredes|avec parois
sin paredes|without walls|sem paredes|sans parois
Abrí el modelo 3D en tu navegador, porque esta versión de QGIS no deja preparar su vista 3D.|I opened the 3D model in your browser, because this version of QGIS does not let me set up its 3D view.|Abri o modelo 3D no navegador, porque esta versão do QGIS não deixa preparar a vista 3D.|J'ai ouvert le modèle 3D dans votre navigateur, car cette version de QGIS ne permet pas de préparer sa vue 3D.
Gira con el botón central del ratón, o con Mayús y arrastrar, y acerca con la rueda.|Rotate with the middle mouse button, or Shift and drag, and zoom with the wheel.|Gire com o botão do meio do mouse, ou com Shift e arrastar, e aproxime com a roda.|Tournez avec le bouton central de la souris, ou Maj et glisser, et zoomez avec la molette.
3D de «%s»|3D of “%s”|3D de «%s»|3D de « %s »
Todavía no hay una escena abierta. Pídeme «muéstrame este mapa en 3D».|There is no open scene yet. Ask me “show me this map in 3D”.|Ainda não há uma cena aberta. Peça-me «mostre este mapa em 3D».|Aucune scène n'est encore ouverte. Demandez-moi « montre-moi cette carte en 3D ».
Todos los edificios miden %s m, como pediste.|All buildings are %s m tall, as you asked.|Todos os edifícios medem %s m, como você pediu.|Tous les bâtiments mesurent %s m, comme demandé.
Alturas del campo «%s», a %.1f m por piso.|Heights from field “%s”, at %.1f m per floor.|Alturas do campo «%s», a %.1f m por andar.|Hauteurs du champ « %s », à %.1f m par étage.
Alturas del campo «%s», en metros.|Heights from field “%s”, in metres.|Alturas do campo «%s», em metros.|Hauteurs du champ « %s », en mètres.
El terreno no tiene datos en %.0f %% de la zona; ahí quedó al nivel más bajo.|The terrain has no data in %.0f %% of the area; there it sits at the lowest level.|O terreno não tem dados em %.0f %% da zona; ali ficou no nível mais baixo.|Le terrain n'a pas de données sur %.0f %% de la zone ; il y est au niveau le plus bas.
%d de %d edificios no tienen altura en los datos; los puse de %g m.|%d of %d buildings have no height in the data; I set them to %g m.|%d de %d edifícios não têm altura nos dados; coloquei %g m.|%d bâtiments sur %d n'ont pas de hauteur dans les données ; je leur ai donné %g m.
Lleva %d edificios.|It has %d buildings.|Tem %d edifícios.|Elle contient %d bâtiments.
Salió sin edificios: no pude bajarlos (%s).|It has no buildings: I could not download them (%s).|Saiu sem edifícios: não consegui baixá-los (%s).|Sans bâtiments : je n'ai pas pu les télécharger (%s).
Preparo el terreno…|Preparing the terrain…|Preparando o terreno…|Je prépare le terrain…
Abrí la escena 3D en su propia pestaña.|I opened the 3D scene in its own tab.|Abri a cena 3D em sua própria aba.|J'ai ouvert la scène 3D dans son propre onglet.
Actualicé la escena 3D.|I updated the 3D scene.|Atualizei a cena 3D.|J'ai mis à jour la scène 3D.
Guardé el modelo 3D.|I saved the 3D model.|Salvei o modelo 3D.|J'ai enregistré le modèle 3D.
«%s» no aplica a «%s». Opciones: %s.|“%s” does not apply to “%s”. Options: %s.|«%s» não se aplica a «%s». Opções: %s.|« %s » ne s'applique pas à « %s ». Options : %s.
Terrazas|Terraces|Terraços|Terrasses
Curvas con volumen|Contours with volume|Curvas com volume|Courbes en volume
Trazo el relieve con volumen…|Drawing the relief with volume…|Traçando o relevo com volume…|Je trace le relief en volume…
El terreno de esta escena es casi plano: no hay relieve para %s.|The terrain of this scene is almost flat: there is no relief for %s.|O terreno desta cena é quase plano: não há relevo para %s.|Le terrain de cette scène est presque plat : il n'y a pas de relief pour %s.
El intervalo debe ser menor que el desnivel de la escena, que es de %.0f m.|The interval must be smaller than the height range of the scene, which is %.0f m.|O intervalo deve ser menor que o desnível da cena, que é de %.0f m.|L'intervalle doit être inférieur au dénivelé de la scène, qui est de %.0f m.
Con un intervalo de %g m saldrían %d escalones. Usa %g m o más.|A %g m interval would give %d steps. Use %g m or more.|Com um intervalo de %g m sairiam %d degraus. Use %g m ou mais.|Un intervalle de %g m donnerait %d marches. Utilisez %g m ou plus.
No salieron %s con ese intervalo.|No %s came out with that interval.|Não saíram %s com esse intervalo.|Aucun résultat (%s) avec cet intervalle.
Elevación|Elevation|Elevação|Élévation
Extrusión|Extrusion|Extrusão|Extrusion
Símbolo|Symbol|Símbolo|Symbole
Mostrar en 3D|Show in 3D|Mostrar em 3D|Afficher en 3D
Sin marcar, la capa se dibuja plana sobre el terreno.|If unchecked, the layer is drawn flat on the terrain.|Sem marcar, a camada é desenhada plana sobre o terreno.|Non cochée, la couche est dessinée à plat sur le terrain.
Las entidades están|Features are|As feições estão|Les entités sont
Subir o bajar|Raise or lower|Subir ou baixar|Monter ou descendre
Campo o expresión|Field or expression|Campo ou expressão|Champ ou expression
Altura fija|Fixed height|Altura fixa|Hauteur fixe
Unidad|Unit|Unidade|Unité
Color|Color|Cor|Couleur
Material|Material|Material|Matériau
Color del borde|Edge color|Cor da borda|Couleur du bord
Línea|Line|Linha|Ligne
Alto del muro|Wall height|Altura do muro|Hauteur du mur
Forma|Shape|Forma|Forme
Archivo|File|Arquivo|Fichier
Esta escena no tiene capas de puntos, líneas o polígonos.|This scene has no point, line or polygon layers.|Esta cena não tem camadas de pontos, linhas ou polígonos.|Cette scène n'a pas de couches de points, lignes ou polygones.
Dibujar bordes|Draw edges|Desenhar bordas|Dessiner les bords
Sobre el suelo|On the ground|Sobre o solo|Au sol
Relativa al suelo|Relative to the ground|Relativa ao solo|Relative au sol
A una altura absoluta|At an absolute height|A uma altura absoluta|À une hauteur absolue
Altura base (la tapa copia el relieve)|Base height (the top follows the relief)|Altura base (o topo copia o relevo)|Hauteur de base (le dessus suit le relief)
Tapa plana|Flat top|Topo plano|Dessus plat
Altura absoluta|Absolute height|Altura absoluta|Hauteur absolue
Ilustración|Illustration|Ilustração|Illustration
Metálico|Metallic|Metálico|Métallique
Franja sobre el suelo|Strip on the ground|Faixa sobre o solo|Bande au sol
Muro|Wall|Muro|Mur
Tubo|Tube|Tubo|Tube
Línea simple|Simple line|Linha simples|Ligne simple
Esfera|Sphere|Esfera|Sphère
Cilindro|Cylinder|Cilindro|Cylindre
Cono|Cone|Cone|Cône
Cubo|Cube|Cubo|Cube
Dona|Torus|Toro|Tore
Modelo 3D (.obj, .glb…)|3D model (.obj, .glb…)|Modelo 3D (.obj, .glb…)|Modèle 3D (.obj, .glb…)
Símbolo del mapa hacia la cámara|Map symbol facing the camera|Símbolo do mapa voltado para a câmera|Symbole de la carte face à la caméra
Colores del mapa|Map colors|Cores do mapa|Couleurs de la carte
Un solo color|A single color|Uma só cor|Une seule couleur
Metros|Metres|Metros|Mètres
Pisos|Floors|Andares|Étages
Kilómetros|Kilometres|Quilômetros|Kilomètres
Pies|Feet|Pés|Pieds
La capa no tiene puntos, líneas ni polígonos.|The layer has no points, lines or polygons.|A camada não tem pontos, linhas nem polígonos.|La couche n'a ni points, ni lignes, ni polygones.
Elige el archivo del modelo 3D.|Choose the 3D model file.|Escolha o arquivo do modelo 3D.|Choisissez le fichier du modèle 3D.
No entendí la altura «%s»: usa un campo, metros o una expresión.|I didn't understand height “%s”: use a field, metres or an expression.|Não entendi a altura «%s»: use um campo, metros ou uma expressão.|Je n'ai pas compris la hauteur « %s » : utilisez un champ, des mètres ou une expression.
Abro la escena 3D y le pongo terrazas apiladas.|I open the 3D scene and add stacked terraces.|Abro a cena 3D e coloco terraços empilhados.|J'ouvre la scène 3D et j'y mets des terrasses empilées.
Abro la escena 3D y le pongo curvas de nivel con volumen.|I open the 3D scene and add contour lines with volume.|Abro a cena 3D e coloco curvas de nível com volume.|J'ouvre la scène 3D et j'y mets des courbes de niveau en volume.
Pongo terrazas apiladas en la escena 3D.|I add stacked terraces to the 3D scene.|Coloco terraços empilhados na cena 3D.|J'ajoute des terrasses empilées à la scène 3D.
Pongo curvas de nivel con volumen en la escena 3D.|I add contour lines with volume to the 3D scene.|Coloco curvas de nível com volume na cena 3D.|J'ajoute des courbes de niveau en volume à la scène 3D.
Dejo «%s» plana sobre el terreno.|I leave “%s” flat on the terrain.|Deixo «%s» plana sobre o terreno.|Je laisse « %s » à plat sur le terrain.
Abro «%s» en 3D con su altura.|I open “%s” in 3D with its height.|Abro «%s» em 3D com a sua altura.|J'ouvre « %s » en 3D avec sa hauteur.
Cambio cómo se ve «%s» en 3D.|I change how “%s” looks in 3D.|Mudo como «%s» aparece em 3D.|Je change l'aspect de « %s » en 3D.
Guardo el modelo 3D para impresora 3D (STL).|I save the 3D model for 3D printing (STL).|Salvo o modelo 3D para impressora 3D (STL).|J'enregistre le modèle 3D pour imprimante 3D (STL).
Guardo el modelo 3D para Blender (GLB).|I save the 3D model for Blender (GLB).|Salvo o modelo 3D para o Blender (GLB).|J'enregistre le modèle 3D pour Blender (GLB).
Guardo el modelo 3D como página web.|I save the 3D model as a web page.|Salvo o modelo 3D como página web.|J'enregistre le modèle 3D en page web.
Cambio la escena 3D.|I change the 3D scene.|Mudo a cena 3D.|Je modifie la scène 3D.
Abro lo que se ve en el mapa en 3D. Consigo el terreno si hace falta.|I open what is shown on the map in 3D. I get the terrain if needed.|Abro em 3D o que se vê no mapa. Consigo o terreno se for preciso.|J'ouvre en 3D ce que montre la carte. Je récupère le terrain s'il le faut.
Abro «%s» en 3D. Consigo el terreno si hace falta.|I open “%s” in 3D. I get the terrain if needed.|Abro «%s» em 3D. Consigo o terreno se for preciso.|J'ouvre « %s » en 3D. Je récupère le terrain s'il le faut.
los polígonos se levantan con una altura|polygons are raised with a height|os polígonos são levantados com uma altura|les polygones s'élèvent avec une hauteur
terrazas|terraces|terraços|terrasses
curvas|contours|curvas|courbes
Abrir en su propia ventana|Open in its own window|Abrir em sua própria janela|Ouvrir dans sa propre fenêtre
Eliminar escena 3D|Delete 3D scene|Excluir cena 3D|Supprimer la scène 3D
Se quitará la escena «%s» del proyecto. Sus archivos se quedan en la carpeta. ¿Continuar?|Scene “%s” will be removed from the project. Its files stay in the folder. Continue?|A cena «%s» será removida do projeto. Os arquivos ficam na pasta. Continuar?|La scène « %s » sera retirée du projet. Ses fichiers restent dans le dossier. Continuer ?
Renombrar escena 3D|Rename 3D scene|Renomear cena 3D|Renommer la scène 3D
Nombre de la escena:|Scene name:|Nome da cena:|Nom de la scène :
Cerrar vista (la escena sigue en el Catálogo)|Close view (the scene stays in the Catalog)|Fechar vista (a cena continua no Catálogo)|Fermer la vue (la scène reste dans le Catalogue)""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v272_3d.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
