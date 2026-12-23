"""Traducciones de la 2.71.0: trazo de carreteras y vías férreas. Escribe owen/resources/i18n/{en,pt,fr}.v271_trazo.json."""
import json
import os

T = [tuple(p.strip() for p in row.split("|")) for row in """\
Radio de curva|Curve radius|Raio de curva|Rayon de courbe
Espirales de transición|Transition spirals|Espirais de transição|Spirales de transition
Sobreelevación|Superelevation|Superelevação|Dévers
Sobreelevación de la vía|Track superelevation|Superelevação da via|Dévers de la voie
Desbalance|Cant deficiency|Deficiência de superelevação|Insuffisance de dévers
Curvas y tangentes sin encimarse|Curves and tangents do not overlap|Curvas e tangentes sem sobreposição|Courbes et alignements sans chevauchement
Tangente más larga|Longest tangent|Tangente mais longa|Alignement droit le plus long
Pendiente media|Mean grade|Rampa média|Pente moyenne
Pendiente mínima en corte|Minimum grade in cut|Rampa mínima em corte|Pente minimale en déblai
Curvas verticales en cresta|Crest vertical curves|Curvas verticais convexas|Raccordements en angle saillant
Curvas verticales en columpio|Sag vertical curves|Curvas verticais côncavas|Raccordements en angle rentrant
Longitud de curvas verticales|Length of vertical curves|Comprimento das curvas verticais|Longueur des raccordements verticaux
Altura de viaductos|Viaduct height|Altura dos viadutos|Hauteur des viaducs
Obra dentro del derecho de vía|Works inside the right of way|Obra dentro da faixa de domínio|Ouvrage dans l'emprise
mínimo %.0f m (%.2f°)|minimum %.0f m (%.2f°)|mínimo %.0f m (%.2f°)|minimum %.0f m (%.2f°)
de %.0f a %.0f m|%.0f to %.0f m|de %.0f a %.0f m|de %.0f à %.0f m
según V y sobreelevación|by speed and superelevation|conforme V e superelevação|selon V et le dévers
máxima %.1f %%|maximum %.1f %%|máxima %.1f %%|maximum %.1f %%
máxima %.2f %%|maximum %.2f %%|máxima %.2f %%|maximum %.2f %%
máxima %.0f mm|maximum %.0f mm|máxima %.0f mm|maximum %.0f mm
máximo %.0f mm|maximum %.0f mm|máximo %.0f mm|maximum %.0f mm
faltan %.0f m|%.0f m short|faltam %.0f m|il manque %.0f m
caben|they fit|cabem|ils tiennent
tangente mínima %.0f m|minimum tangent %.0f m|tangente mínima %.0f m|alignement minimal %.0f m
junto a las curvas más seguidas|next to the closest curves|junto às curvas mais próximas|près des courbes les plus rapprochées
≤ %g %% compensada|≤ %g %% compensated|≤ %g %% compensada|≤ %g %% compensée
≤ %g %% (gobernadora)|≤ %g %% (ruling)|≤ %g %% (de projeto)|≤ %g %% (déterminante)
todo el trazo|the whole alignment|todo o traçado|tout le tracé
%.0f m con menos de 0.5 %%|%.0f m below 0.5 %%|%.0f m com menos de 0.5 %%|%.0f m à moins de 0.5 %%
K mínimo %.0f m/%%|minimum K %.0f m/%%|K mínimo %.0f m/%%|K minimal %.0f m/%%
mínima %.0f m|minimum %.0f m|mínima %.0f m|minimum %.0f m
hasta %.0f m del eje|up to %.0f m from the axis|até %.0f m do eixo|jusqu'à %.0f m de l'axe
hasta %.0f m|up to %.0f m|até %.0f m|jusqu'à %.0f m
%g m a cada lado como mínimo|at least %g m on each side|no mínimo %g m de cada lado|au moins %g m de chaque côté
conviene más ancho en %s|should be wider at %s|convém mais largo em %s|à élargir à %s
cumple|complies|cumpre|conforme
no cumple|does not comply|não cumpre|non conforme
aviso|warning|aviso|avis
Calculo curvas, rasante y volúmenes…|Computing curves, profile and volumes…|Calculo curvas, greide e volumes…|Calcul des courbes, du profil et des volumes…
Acomodo tangentes y curvas…|Fitting tangents and curves…|Ajusto tangentes e curvas…|Ajustement des alignements et des courbes…
Busco por dónde pasa mejor…|Looking for the best way through…|Procuro por onde passa melhor…|Recherche du meilleur passage…
La ruta pasa de la pendiente máxima: busco otra más larga…|The route exceeds the maximum grade: looking for a longer one…|A rota passa da rampa máxima: procuro outra mais longa…|Le tracé dépasse la pente maximale : j'en cherche un plus long…
Busco la ruta…|Looking for the route…|Procuro a rota…|Recherche du tracé…
Preparo el terreno…|Preparing the terrain…|Preparo o terreno…|Préparation du terrain…
Bajo el terreno (Copernicus, 30 m)…|Downloading the terrain (Copernicus, 30 m)…|Baixo o terreno (Copernicus, 30 m)…|Téléchargement du terrain (Copernicus, 30 m)…
Bajo la cobertura del suelo (agua y zonas construidas)…|Downloading land cover (water and built-up areas)…|Baixo a cobertura do solo (água e áreas construídas)…|Téléchargement de l'occupation du sol (eau et zones bâties)…
El origen o el destino queda fuera del terreno que se analizó.|The start or the end is outside the terrain that was analysed.|A origem ou o destino fica fora do terreno analisado.|Le départ ou l'arrivée est hors du terrain analysé.
El trazo sale del terreno disponible. Usa un MDE que cubra toda la zona.|The alignment leaves the available terrain. Use a DEM that covers the whole area.|O traçado sai do terreno disponível. Use um MDE que cubra toda a área.|Le tracé sort du terrain disponible. Utilisez un MNT qui couvre toute la zone.
No hay paso entre el origen y el destino sin tocar las zonas que pediste evitar.|There is no way between start and end without touching the areas you asked to avoid.|Não há passagem entre a origem e o destino sem tocar as áreas que você pediu para evitar.|Aucun passage entre le départ et l'arrivée sans toucher les zones à éviter.
El %s cae en una zona que pediste evitar o sin datos de terreno.|The %s falls in an area you asked to avoid or without terrain data.|O %s cai em uma área que você pediu para evitar ou sem dados de terreno.|Le point « %s » tombe dans une zone à éviter ou sans données de terrain.
de carga|freight|de carga|de fret
de carga y pasajeros|mixed freight and passenger|de carga e passageiros|mixte fret et voyageurs
de pasajeros|passenger|de passageiros|de voyageurs
plano|flat|plano|plat
lomerío|rolling|ondulado|vallonné
montañoso|mountainous|montanhoso|montagneux
El tipo de carretera debe ser ET, A, B, C o D.|The road type must be ET, A, B, C or D.|O tipo de rodovia deve ser ET, A, B, C ou D.|Le type de route doit être ET, A, B, C ou D.
De cuatro carriles sólo trazo carreteras ET4 o A4.|With four lanes I only design ET4 or A4 roads.|De quatro faixas só traço rodovias ET4 ou A4.|À quatre voies, je ne trace que des routes ET4 ou A4.
La velocidad de proyecto debe ir de 30 a 110 km/h, de 10 en 10.|The design speed must be 30 to 110 km/h, in steps of 10.|A velocidade de projeto deve ir de 30 a 110 km/h, de 10 em 10.|La vitesse de projet doit aller de 30 à 110 km/h, par pas de 10.
La pendiente máxima debe ser mayor que cero.|The maximum grade must be greater than zero.|A rampa máxima deve ser maior que zero.|La pente maximale doit être supérieure à zéro.
La vía férrea puede ser de carga, mixta o de pasajeros.|The railway can be freight, mixed or passenger.|A ferrovia pode ser de carga, mista ou de passageiros.|La voie ferrée peut être de fret, mixte ou de voyageurs.
Trazo una o dos vías.|I design one or two tracks.|Traço uma ou duas vias.|Je trace une ou deux voies.
El manual no da %d km/h para una carretera tipo %s en terreno %s (da %s): usé la pendiente máxima de %d km/h.|The manual gives no %d km/h for a type %s road in %s terrain (it gives %s): I used the maximum grade for %d km/h.|O manual não dá %d km/h para uma rodovia tipo %s em terreno %s (dá %s): usei a rampa máxima de %d km/h.|Le manuel ne donne pas %d km/h pour une route de type %s en terrain %s (il donne %s) : j'ai pris la pente maximale de %d km/h.
Pediste %g %% de pendiente, pero el máximo de norma es %g %%: usé %g %%.|You asked for a %g %% grade, but the standard allows %g %%: I used %g %%.|Você pediu %g %% de rampa, mas o máximo da norma é %g %%: usei %g %%.|Vous avez demandé %g %% de pente, mais la norme admet %g %% : j'ai pris %g %%.
Para vía %s trazo de 20 a %d km/h: es lo que cubren las clases de vía que revisé en la NOM-003-ARTF-2023.|For a %s track I design from 20 to %d km/h: that is what the track classes I checked in NOM-003-ARTF-2023 cover.|Para via %s traço de 20 a %d km/h: é o que cobrem as classes de via que revisei na NOM-003-ARTF-2023.|Pour une voie %s, je trace de 20 à %d km/h : c'est ce que couvrent les classes de voie vérifiées dans la NOM-003-ARTF-2023.
Pediste %g %% de pendiente. Trenes pesados no la suben con seguridad: usé 1.5 %%, que es el límite de las referencias.|You asked for a %g %% grade. Heavy trains cannot climb it safely: I used 1.5 %%, the limit in the references.|Você pediu %g %% de rampa. Trens pesados não a sobem com segurança: usei 1.5 %%, que é o limite das referências.|Vous avez demandé %g %% de pente. Les trains lourds ne la montent pas en sécurité : j'ai pris 1.5 %%, la limite des références.
Velocidad de proyecto|Design speed|Velocidade de projeto|Vitesse de projet
Grado máximo de curvatura|Maximum degree of curve|Grau máximo de curvatura|Degré maximal de courbure
Radio mínimo|Minimum radius|Raio mínimo|Rayon minimal
Sobreelevación máxima|Maximum superelevation|Superelevação máxima|Dévers maximal
Espiral mínima en la curva más cerrada|Minimum spiral on the sharpest curve|Espiral mínima na curva mais fechada|Spirale minimale dans la courbe la plus serrée
Tangente mínima entre curvas|Minimum tangent between curves|Tangente mínima entre curvas|Alignement minimal entre courbes
Tangente máxima (72 s de recorrido)|Maximum tangent (72 s of travel)|Tangente máxima (72 s de percurso)|Alignement maximal (72 s de parcours)
Pendiente gobernadora|Ruling grade|Rampa de projeto|Pente déterminante
Pendiente máxima|Maximum grade|Rampa máxima|Pente maximale
Distancia de visibilidad de parada|Stopping sight distance|Distância de visibilidade de parada|Distance de visibilité d'arrêt
K mínimo en cresta|Minimum K, crest|K mínimo convexo|K minimal en saillant
K mínimo en columpio|Minimum K, sag|K mínimo côncavo|K minimal en rentrant
Longitud mínima de curva vertical|Minimum length of vertical curve|Comprimento mínimo de curva vertical|Longueur minimale du raccordement vertical
Ancho de corona|Roadbed width|Largura da plataforma|Largeur de plateforme
Ancho de calzada|Carriageway width|Largura da pista|Largeur de chaussée
Bombeo|Cross slope|Abaulamento|Bombement
20 m a cada lado del eje|20 m on each side of the axis|20 m de cada lado do eixo|20 m de chaque côté de l'axe
Clase de vía|Track class|Classe de via|Classe de voie
Escantillón|Track gauge|Bitola|Écartement
Sobreelevación máxima de proyecto|Maximum design superelevation|Superelevação máxima de projeto|Dévers maximal de projet
Desbalance máximo de proyecto|Maximum design cant deficiency|Deficiência máxima de projeto|Insuffisance maximale de projet
%d mm (la NOM permite hasta 152 mm)|%d mm (the NOM allows up to 152 mm)|%d mm (a NOM permite até 152 mm)|%d mm (la NOM admet jusqu'à 152 mm)
%d mm (la NOM permite hasta 76 mm)|%d mm (the NOM allows up to 76 mm)|%d mm (a NOM permite até 76 mm)|%d mm (la NOM admet jusqu'à 76 mm)
%s m, menos media suma de las espirales|%s m, minus half the sum of the spirals|%s m, menos meia soma das espirais|%s m, moins la demi-somme des spirales
Pendiente máxima compensada|Maximum compensated grade|Rampa máxima compensada|Pente maximale compensée
Compensación por curvatura|Curvature compensation|Compensação por curvatura|Compensation de courbure
0.04 % por grado|0.04 % per degree|0.04 % por grau|0.04 % par degré
K mínimo de curva vertical|Minimum K of vertical curve|K mínimo de curva vertical|K minimal du raccordement vertical
Distancia entre ejes de vía|Distance between track centres|Distância entre eixos de via|Entraxe des voies
15 m a cada lado del eje de la vía exterior|15 m on each side of the outer track axis|15 m de cada lado do eixo da via externa|15 m de chaque côté de l'axe de la voie extérieure
Paso superior sobre la vía|Overpass above the track|Passagem superior sobre a via|Passage supérieur au-dessus de la voie
7.50 m de altura sobre el riel y 3.50 m del eje|7.50 m above the rail and 3.50 m from the axis|7.50 m de altura sobre o trilho e 3.50 m do eixo|7.50 m au-dessus du rail et 3.50 m de l'axe
Taludes|Side slopes|Taludes|Talus
Viaducto o puente|Viaduct or bridge|Viaduto ou ponte|Viaduc ou pont
Túnel|Tunnel|Túnel|Tunnel
corte %g:1, terraplén %g:1|cut %g:1, fill %g:1|corte %g:1, aterro %g:1|déblai %g:1, remblai %g:1
sobre agua o con más de %g m de terraplén|over water or with more than %g m of fill|sobre água ou com mais de %g m de aterro|sur l'eau ou avec plus de %g m de remblai
con más de %g m de corte|with more than %g m of cut|com mais de %g m de corte|avec plus de %g m de déblai
una vía férrea|a railway|uma ferrovia|une voie ferrée
una carretera tipo %s|a type %s road|uma rodovia tipo %s|une route de type %s
Trazo una vía férrea siguiendo «%s».|I design a railway along “%s”.|Traço uma ferrovia seguindo “%s”.|Je trace une voie ferrée en suivant « %s ».
Trazo una carretera tipo %s siguiendo «%s».|I design a type %s road along “%s”.|Traço uma rodovia tipo %s seguindo “%s”.|Je trace une route de type %s en suivant « %s ».
Trazo una vía férrea de %s a %s.|I design a railway from %s to %s.|Traço uma ferrovia de %s a %s.|Je trace une voie ferrée de %s à %s.
Trazo una carretera tipo %s de %s a %s.|I design a type %s road from %s to %s.|Traço uma rodovia tipo %s de %s a %s.|Je trace une route de type %s de %s à %s.
Bajo el terreno si hace falta, busco la mejor ruta y la reviso contra las normas.|I download the terrain if needed, look for the best route and check it against the standards.|Baixo o terreno se for preciso, procuro a melhor rota e a confiro com as normas.|Je télécharge le terrain si besoin, je cherche le meilleur tracé et je le vérifie avec les normes.
Es un anteproyecto y se puede deshacer.|It is a preliminary design and can be undone.|É um anteprojeto e pode ser desfeito.|C'est un avant-projet et il peut être annulé.
Después trazo la otra para que las compares.|Then I design the other one so you can compare them.|Depois traço a outra para você comparar.|Ensuite je trace l'autre pour que vous les compariez.
Repito el trazo con ese cambio.|I repeat the alignment with that change.|Repito o traçado com essa mudança.|Je refais le tracé avec ce changement.
Te muestro los valores que se usan y de qué documento sale cada uno.|These are the values in use and the document each one comes from.|Mostro os valores usados e de que documento sai cada um.|Voici les valeurs utilisées et le document d'où vient chacune.
¿De dónde a dónde va el trazo?|Where does it start and end?|De onde para onde vai o traçado?|D'où à où va le tracé ?
Por ejemplo «de Ciudad Victoria a Jaumave, Tamaulipas».|For example “from Ciudad Victoria to Jaumave, Tamaulipas”.|Por exemplo “de Ciudad Victoria a Jaumave, Tamaulipas”.|Par exemple « de Ciudad Victoria à Jaumave, Tamaulipas ».
También puedo seguir una línea que hayas dibujado: dime el nombre de su capa.|I can also follow a line you have drawn: tell me the name of its layer.|Também posso seguir uma linha que você desenhou: diga o nome da camada.|Je peux aussi suivre une ligne que vous avez dessinée : dites-moi le nom de sa couche.
¿Cuál es tu línea? Dímelo así: «con la línea de la capa %s».|Which one is your line? Say it like this: “with the line of the layer %s”.|Qual é a sua linha? Diga assim: “com a linha da camada %s”.|Quelle est votre ligne ? Dites-le ainsi : « avec la ligne de la couche %s ».
Carretera|Road|Rodovia|Route
Vía férrea|Railway|Ferrovia|Voie ferrée
Longitud (m)|Length (m)|Comprimento (m)|Longueur (m)
Radio (m)|Radius (m)|Raio (m)|Rayon (m)
Grado de curvatura|Degree of curve|Grau de curvatura|Degré de courbure
Espiral (m)|Spiral (m)|Espiral (m)|Spirale (m)
Velocidad (km/h)|Speed (km/h)|Velocidade (km/h)|Vitesse (km/h)
Distancia (m)|Distance (m)|Distância (m)|Distance (m)
Terreno (m)|Ground (m)|Terreno (m)|Terrain (m)
Rasante (m)|Profile grade (m)|Greide (m)|Ligne rouge (m)
Recomendación|Recommendation|Recomendação|Recommandation
Altura o profundidad (m)|Height or depth (m)|Altura ou profundidade (m)|Hauteur ou profondeur (m)
Giro de la marca|Mark rotation|Rotação da marca|Rotation du repère
Corte|Cut|Corte|Déblai
Terraplén|Fill|Aterro|Remblai
Terreno|Ground|Terreno|Terrain
Rasante|Profile grade|Greide|Ligne rouge
Puente o viaducto|Bridge or viaduct|Ponte ou viaduto|Pont ou viaduc
Elevación (m)|Elevation (m)|Elevação (m)|Altitude (m)
Corte − terraplén\\nacumulado (miles m³)|Cut − fill\\ncumulative (thousand m³)|Corte − aterro\\nacumulado (mil m³)|Déblai − remblai\\ncumulé (milliers m³)
Cadenamiento (km)|Station (km)|Estaca (km)|Point kilométrique (km)
Cadenamiento|Stationing|Estaqueamento|Points kilométriques
perfil|profile|perfil|profil en long
Derecho de vía|Right of way|Faixa de domínio|Emprise
Cortes y terraplenes|Cuts and fills|Cortes e aterros|Déblais et remblais
Tangentes, espirales y curvas|Tangents, spirals and curves|Tangentes, espirais e curvas|Alignements, spirales et courbes
Puentes y túneles|Bridges and tunnels|Pontes e túneis|Ponts et tunnels
Cruces y alcantarillas|Crossings and culverts|Cruzamentos e bueiros|Croisements et dalots
Tangente|Tangent|Tangente|Alignement droit
Espiral|Spiral|Espiral|Spirale
Curva circular|Circular curve|Curva circular|Courbe circulaire
Corriente de agua|Watercourse|Curso d'água|Cours d'eau
Carretera o camino|Road or track|Rodovia ou caminho|Route ou chemin
Alcantarilla propuesta|Proposed culvert|Bueiro proposto|Dalot proposé
Memoria del trazo · anteproyecto|Alignment report · preliminary design|Memória do traçado · anteprojeto|Mémoire du tracé · avant-projet
Longitud: **%.2f km**.|Length: **%.2f km**.|Comprimento: **%.2f km**.|Longueur : **%.2f km**.
Corte: %s m³.|Cut: %s m³.|Corte: %s m³.|Déblai : %s m³.
Terraplén: %s m³.|Fill: %s m³.|Aterro: %s m³.|Remblai : %s m³.
Puentes y viaductos: %s m.|Bridges and viaducts: %s m.|Pontes e viadutos: %s m.|Ponts et viaducs : %s m.
Túneles: %s m.|Tunnels: %s m.|Túneis: %s m.|Tunnels : %s m.
Cumple todos los valores revisados.|It meets every value checked.|Cumpre todos os valores revisados.|Il respecte toutes les valeurs vérifiées.
Puntos del trazo|Points on the alignment|Pontos do traçado|Points du tracé
Valores de proyecto|Design values|Valores de projeto|Valeurs de projet
Revisión del trazo|Alignment check|Revisão do traçado|Vérification du tracé
Puentes, viaductos y túneles|Bridges, viaducts and tunnels|Pontes, viadutos e túneis|Ponts, viaducs et tunnels
Concepto|Item|Conceito|Élément
Encontrado|Found|Encontrado|Trouvé
Límite|Limit|Limite|Limite
Resultado|Result|Resultado|Résultat
Dónde|Where|Onde|Où
Inicio|Start|Início|Début
Fin|End|Fim|Fin
Altura o profundidad máxima (m)|Maximum height or depth (m)|Altura ou profundidade máxima (m)|Hauteur ou profondeur maximale (m)
El trazo no necesita puentes ni túneles según los criterios usados.|The alignment needs no bridges or tunnels under the criteria used.|O traçado não precisa de pontes nem túneis pelos critérios usados.|Le tracé n'a besoin ni de ponts ni de tunnels selon les critères utilisés.
Alcantarillas propuestas|Proposed culverts|Bueiros propostos|Dalots proposés
Puntos bajos del terreno donde el terraplén corta el paso del agua: %s.|Low points where the fill blocks the water: %s.|Pontos baixos do terreno onde o aterro corta a passagem da água: %s.|Points bas où le remblai coupe le passage de l'eau : %s.
Cruces con lo que ya existe (OpenStreetMap)|Crossings with what already exists (OpenStreetMap)|Cruzamentos com o que já existe (OpenStreetMap)|Croisements avec l'existant (OpenStreetMap)
Qué cruza|What it crosses|O que cruza|Ce qu'il croise
Documentos consultados|Documents consulted|Documentos consultados|Documents consultés
Pasa por encima del túnel|Passes over the tunnel|Passa por cima do túnel|Passe au-dessus du tunnel
Pasa bajo el viaducto|Passes under the viaduct|Passa sob o viaduto|Passe sous le viaduc
Puente, según el estudio hidrológico|Bridge, subject to the hydrological study|Ponte, conforme o estudo hidrológico|Pont, selon l'étude hydrologique
Alcantarilla, según el estudio hidrológico|Culvert, subject to the hydrological study|Bueiro, conforme o estudo hidrológico|Dalot, selon l'étude hydrologique
Paso a desnivel: 7.50 m libres sobre el riel|Grade separation: 7.50 m clear above the rail|Passagem em desnível: 7.50 m livres sobre o trilho|Passage dénivelé : 7.50 m libres au-dessus du rail
Paso a desnivel|Grade separation|Passagem em desnível|Passage dénivelé
Entronque o cruce a nivel|Junction or level crossing|Entroncamento ou cruzamento em nível|Carrefour ou croisement à niveau
Es un anteproyecto para comparar rutas y platicar con quien va a proyectar la obra. No sustituye el proyecto ejecutivo ni la firma de un perito.|This is a preliminary design to compare routes and talk with whoever designs the works. It does not replace the detailed design or an engineer's signature.|É um anteprojeto para comparar rotas e conversar com quem vai projetar a obra. Não substitui o projeto executivo nem a assinatura de um engenheiro.|C'est un avant-projet pour comparer des tracés et discuter avec le concepteur. Il ne remplace ni le projet d'exécution ni la signature d'un ingénieur.
El terreno mundial tiene celdas de 30 m e incluye árboles y edificios: los volúmenes son una primera idea. Con un MDE más fino mejoran.|The world terrain has 30 m cells and includes trees and buildings: volumes are a first idea. A finer DEM improves them.|O terreno mundial tem células de 30 m e inclui árvores e edifícios: os volumes são uma primeira ideia. Com um MDE mais fino melhoram.|Le terrain mondial a des cellules de 30 m et inclut arbres et bâtiments : les volumes sont une première idée. Un MNT plus fin les améliore.
No revisa geología, hidrología, drenaje menor, tenencia de la tierra, impacto ambiental, entronques, señalamiento ni costo.|It does not check geology, hydrology, minor drainage, land tenure, environmental impact, junctions, signing or cost.|Não revisa geologia, hidrologia, drenagem menor, posse da terra, impacto ambiental, entroncamentos, sinalização nem custo.|Il ne vérifie pas la géologie, l'hydrologie, le petit drainage, le foncier, l'impact environnemental, les carrefours, la signalisation ni le coût.
La visibilidad lateral en las curvas se revisa en el proyecto ejecutivo.|Lateral visibility in curves is checked in the detailed design.|A visibilidade lateral nas curvas é verificada no projeto executivo.|La visibilité latérale en courbe se vérifie dans le projet d'exécution.
Ancho de cada acotamiento|Width of each shoulder|Largura de cada acostamento|Largeur de chaque accotement
Ampliación en la curva más cerrada|Widening at the tightest curve|Alargamento na curva mais fechada|Surlargeur dans la courbe la plus serrée
Es un anteproyecto: sirve para comparar rutas, no para construir.|It is a preliminary design: use it to compare routes, not to build.|É um anteprojeto: serve para comparar rotas, não para construir.|C'est un avant-projet : il sert à comparer des tracés, pas à construire.
Corte %s m³ y terraplén %s m³. Puentes y viaductos: %.1f km. Túneles: %.1f km.|Cut %s m³ and fill %s m³. Bridges and viaducts: %.1f km. Tunnels: %.1f km.|Corte %s m³ e aterro %s m³. Pontes e viadutos: %.1f km. Túneis: %.1f km.|Déblai %s m³ et remblai %s m³. Ponts et viaducs : %.1f km. Tunnels : %.1f km.
No cumple:|Does not comply:|Não cumpre:|Non conforme :
Para revisar:|To review:|Para revisar:|À vérifier :
límite|limit|limite|limite
Con viaductos de más de 100 m esta ruta no es realista. Prueba otro punto intermedio o menos velocidad.|With viaducts over 100 m this route is not realistic. Try another intermediate point or a lower speed.|Com viadutos de mais de 100 m esta rota não é realista. Tente outro ponto intermediário ou menos velocidade.|Avec des viaducs de plus de 100 m, ce tracé n'est pas réaliste. Essayez un autre point intermédiaire ou une vitesse plus faible.
Guardé el plano, el perfil, las tablas y la memoria en %s|I saved the plan, profile, tables and report in %s|Salvei a planta, o perfil, as tabelas e a memória em %s|J'ai enregistré le plan, le profil, les tableaux et le mémoire dans %s
Carretera tipo %s a %d km/h, terreno %s. Pendiente máxima permitida %g %%, radio mínimo %.0f m.|Type %s road at %d km/h, %s terrain. Maximum grade allowed %g %%, minimum radius %.0f m.|Rodovia tipo %s a %d km/h, terreno %s. Rampa máxima permitida %g %%, raio mínimo %.0f m.|Route de type %s à %d km/h, terrain %s. Pente maximale admise %g %%, rayon minimal %.0f m.
Vía férrea %s a %d km/h, clase %d. Pendiente máxima compensada %g %%, radio mínimo %.0f m.|Railway (%s) at %d km/h, class %d. Maximum compensated grade %g %%, minimum radius %.0f m.|Ferrovia %s a %d km/h, classe %d. Rampa máxima compensada %g %%, raio mínimo %.0f m.|Voie ferrée %s à %d km/h, classe %d. Pente maximale compensée %g %%, rayon minimal %.0f m.
Cumple los %d valores de norma o referencia que revisé.|It meets the %d standard or reference values I checked.|Cumpre os %d valores de norma ou referência que revisei.|Il respecte les %d valeurs de norme ou de référence que j'ai vérifiées.
Cruza %d caminos, vías o corrientes que ya existen.|It crosses %d existing roads, railways or watercourses.|Cruza %d caminhos, vias ou cursos d'água que já existem.|Il croise %d routes, voies ou cours d'eau existants.
Carretera tipo %s en terreno %s|Type %s road in %s terrain|Rodovia tipo %s em terreno %s|Route de type %s en terrain %s
Vía férrea %s|Railway: %s|Ferrovia %s|Voie ferrée %s
norma o reglamento de México|Mexican standard or regulation|norma ou regulamento do México|norme ou règlement du Mexique
referencia: en México no encontré un límite oficial|reference: I found no official limit in Mexico|referência: no México não encontrei um limite oficial|référence : je n'ai pas trouvé de limite officielle au Mexique
criterio de Owen, se puede cambiar|Owen's criterion, can be changed|critério do Owen, pode ser alterado|critère d'Owen, modifiable
De dónde sale cada valor:|Where each value comes from:|De onde sai cada valor:|D'où vient chaque valeur :
«%s» aparece como municipio o zona, no como población: usé su centro. Si no es ahí, da las coordenadas.|“%s” appears as a municipality or area, not as a town: I used its center. If that is not the place, give the coordinates.|“%s” aparece como município ou área, não como povoação: usei o centro. Se não for ali, informe as coordenadas.|« %s » apparaît comme une municipalité ou une zone, pas comme une localité : j'ai utilisé son centre. Si ce n'est pas là, donnez les coordonnées.
Lugares usados: %s.|Places used: %s.|Lugares usados: %s.|Lieux utilisés : %s.
OpenStreetMap no respondió: faltan los cruces con caminos, vías y ríos. Escribe «repite el trazo» más tarde.|OpenStreetMap did not answer: crossings with roads, railways and rivers are missing. Type “repeat the alignment” later.|O OpenStreetMap não respondeu: faltam os cruzamentos com caminhos, vias e rios. Escreva “repita o traçado” mais tarde.|OpenStreetMap n'a pas répondu : il manque les croisements avec les routes, voies et rivières. Écrivez « repete le tracé » plus tard.
No pude bajar la cobertura del suelo: el trazo no sabe dónde hay agua ni zonas construidas. Revísalo con cuidado.|I could not download land cover: the alignment does not know where water and built-up areas are. Check it carefully.|Não consegui baixar a cobertura do solo: o traçado não sabe onde há água nem áreas construídas. Revise com cuidado.|Je n'ai pas pu télécharger l'occupation du sol : le tracé ignore où sont l'eau et les zones bâties. Vérifiez-le avec soin.
No pude bajar el terreno. Revisa tu conexión o usa un MDE tuyo: «con el MDE …».|I could not download the terrain. Check your connection or use your own DEM: “with the DEM …”.|Não consegui baixar o terreno. Verifique a conexão ou use um MDE seu: “com o MDE …”.|Je n'ai pas pu télécharger le terrain. Vérifiez la connexion ou utilisez votre MNT : « avec le MNT … ».
No pude leer el MDE en la zona del trazo.|I could not read the DEM in the area.|Não consegui ler o MDE na área do traçado.|Je n'ai pas pu lire le MNT dans la zone.
El MDE no tiene datos en la zona del trazo.|The DEM has no data in the area.|O MDE não tem dados na área do traçado.|Le MNT n'a pas de données dans la zone.
No tracé nada: falta elegir la carpeta de descargas.|Nothing was designed: choose the download folder first.|Não tracei nada: falta escolher a pasta de downloads.|Rien n'a été tracé : choisissez d'abord le dossier de téléchargement.
No encontré «%s». Escribe también el estado, o da sus coordenadas.|I did not find “%s”. Add the state, or give its coordinates.|Não encontrei “%s”. Escreva também o estado, ou dê as coordenadas.|Je n'ai pas trouvé « %s ». Ajoutez l'État, ou donnez ses coordonnées.
No pude buscar «%s» en OpenStreetMap: %s. También puedes dar las coordenadas o una capa de puntos.|I could not search “%s” in OpenStreetMap: %s. You can also give coordinates or a point layer.|Não consegui buscar “%s” no OpenStreetMap: %s. Você também pode dar as coordenadas ou uma camada de pontos.|Je n'ai pas pu chercher « %s » dans OpenStreetMap : %s. Vous pouvez aussi donner des coordonnées ou une couche de points.
«%s» no son coordenadas válidas. Escríbelas como latitud, longitud.|“%s” are not valid coordinates. Write them as latitude, longitude.|“%s” não são coordenadas válidas. Escreva como latitude, longitude.|« %s » ne sont pas des coordonnées valides. Écrivez-les en latitude, longitude.
La capa «%s» tiene %d elementos. Selecciona uno para usarlo como punto del trazo.|The layer “%s” has %d features. Select one to use it as a point of the alignment.|A camada “%s” tem %d elementos. Selecione um para usar como ponto do traçado.|La couche « %s » a %d entités. Sélectionnez-en une pour servir de point du tracé.
Para evitar una zona necesito una capa de polígonos; «%s» no lo es.|To avoid an area I need a polygon layer; “%s” is not one.|Para evitar uma área preciso de uma camada de polígonos; “%s” não é.|Pour éviter une zone, il me faut une couche de polygones ; « %s » n'en est pas une.
«%s» no sirve como MDE: hace falta un ráster guardado en el equipo y con sistema de coordenadas.|“%s” cannot be used as a DEM: it must be a raster stored on this computer with a coordinate system.|“%s” não serve como MDE: é preciso um raster salvo no computador e com sistema de coordenadas.|« %s » ne peut pas servir de MNT : il faut un raster enregistré sur l'ordinateur, avec un système de coordonnées.
La capa «%s» no tiene al menos dos puntos.|The layer “%s” does not have at least two points.|A camada “%s” não tem pelo menos dois pontos.|La couche « %s » n'a pas au moins deux points.
Selecciona una sola línea de «%s» para usarla como trazo.|Select a single line of “%s” to use it as the alignment.|Selecione uma única linha de “%s” para usar como traçado.|Sélectionnez une seule ligne de « %s » pour servir de tracé.
«%s» tiene %d puntos. Usa hasta 12, en el orden en que debe pasar el trazo.|“%s” has %d points. Use up to 12, in the order the alignment must follow.|“%s” tem %d pontos. Use até 12, na ordem em que o traçado deve passar.|« %s » a %d points. Utilisez-en 12 au plus, dans l'ordre du tracé.
¿De dónde a dónde? Por ejemplo «de Ciudad Victoria a Jaumave, Tamaulipas».|From where to where? For example “from Ciudad Victoria to Jaumave, Tamaulipas”.|De onde para onde? Por exemplo “de Ciudad Victoria a Jaumave, Tamaulipas”.|D'où à où ? Par exemple « de Ciudad Victoria à Jaumave, Tamaulipas ».
Entre los puntos hay %.1f km en línea recta. Trazo de 0.5 a %d km; divide los proyectos más largos en tramos.|The points are %.1f km apart in a straight line. I design from 0.5 to %d km; split longer projects into sections.|Entre os pontos há %.1f km em linha reta. Traço de 0.5 a %d km; divida os projetos mais longos em trechos.|Il y a %.1f km à vol d'oiseau entre les points. Je trace de 0.5 à %d km ; divisez les projets plus longs en sections.
No pude guardar el trazo en «%s».|I could not save the alignment in “%s”.|Não consegui salvar o traçado em “%s”.|Je n'ai pas pu enregistrer le tracé dans « %s ».
Trazar carretera o vía férrea|Design a road or railway|Traçar rodovia ou ferrovia|Tracer une route ou une voie ferrée
Normas de trazo|Design standards|Normas de traçado|Normes de tracé""".split("\n")]
T = [tuple(p.replace("\\n", "\n") for p in row) for row in T]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v271_trazo.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T}, fh, ensure_ascii=False, indent=1, sort_keys=True)
