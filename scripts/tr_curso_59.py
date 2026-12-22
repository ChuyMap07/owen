"""Textos de la 2.59.0: estudio de ubicación («¿dónde conviene poner una clínica en Reynosa?»). Escribe {en,pt,fr}.v13_estudio.json."""
import json
from pathlib import Path

T = [tuple(row.split("|")) for row in """¿Dónde conviene?|Where is it best?|Onde convém?|Où convient-il ?
clínica|clinic|clínica|clinique
hospital|hospital|hospital|hôpital
guardería|day care|creche|crèche
preescolar|preschool|pré-escola|école maternelle
primaria|primary school|escola primária|école primaire
secundaria|secondary school|escola secundária|collège
preparatoria|high school|ensino médio|lycée
universidad|university|universidade|université
escuela|school|escola|école
biblioteca|library|biblioteca|bibliothèque
farmacia|pharmacy|farmácia|pharmacie
mercado|market|mercado|marché
parque|park|parque|parc
centro deportivo|sports centre|centro esportivo|centre sportif
estación de bomberos|fire station|corpo de bombeiros|caserne de pompiers
estación de policía|police station|delegacia de polícia|poste de police
centro para adultos mayores|centre for older adults|centro para idosos|centre pour personnes âgées
gasolinera|petrol station|posto de gasolina|station-service
banco|bank|banco|banque
clínicas y hospitales|clinics and hospitals|clínicas e hospitais|cliniques et hôpitaux
hospitales|hospitals|hospitais|hôpitaux
guarderías y jardines de niños|day cares and kindergartens|creches e jardins de infância|crèches et écoles maternelles
jardines de niños|kindergartens|jardins de infância|écoles maternelles
escuelas|schools|escolas|écoles
universidades|universities|universidades|universités
bibliotecas|libraries|bibliotecas|bibliothèques
farmacias|pharmacies|farmácias|pharmacies
mercados y supermercados|markets and supermarkets|mercados e supermercados|marchés et supermarchés
parques|parks|parques|parcs
centros deportivos y canchas|sports centres and pitches|centros esportivos e quadras|centres sportifs et terrains
estaciones de bomberos|fire stations|corpos de bombeiros|casernes de pompiers
estaciones de policía|police stations|delegacias de polícia|postes de police
asilos y centros sociales|nursing homes and social centres|asilos e centros sociais|maisons de retraite et centres sociaux
gasolineras|petrol stations|postos de gasolina|stations-service
bancos y cajeros|banks and ATMs|bancos e caixas eletrônicos|banques et distributeurs
habitantes|inhabitants|habitantes|habitants
niños de 0 a 2 años|children aged 0 to 2|crianças de 0 a 2 anos|enfants de 0 à 2 ans
niños de 3 a 5 años|children aged 3 to 5|crianças de 3 a 5 anos|enfants de 3 à 5 ans
niños de 6 a 11 años|children aged 6 to 11|crianças de 6 a 11 anos|enfants de 6 à 11 ans
adolescentes de 12 a 14 años|teenagers aged 12 to 14|adolescentes de 12 a 14 anos|adolescents de 12 à 14 ans
jóvenes de 15 a 17 años|young people aged 15 to 17|jovens de 15 a 17 anos|jeunes de 15 à 17 ans
jóvenes de 18 a 24 años|young people aged 18 to 24|jovens de 18 a 24 anos|jeunes de 18 à 24 ans
niños de 0 a 14 años|children aged 0 to 14|crianças de 0 a 14 anos|enfants de 0 à 14 ans
habitantes de 15 a 64 años|inhabitants aged 15 to 64|habitantes de 15 a 64 anos|habitants de 15 à 64 ans
personas de 60 años y más|people aged 60 and over|pessoas de 60 anos ou mais|personnes de 60 ans et plus
habitantes de 18 años y más|inhabitants aged 18 and over|habitantes de 18 anos ou mais|habitants de 18 ans et plus
una capa de puntos|a point layer|uma camada de pontos|une couche de points
una capa de líneas|a line layer|uma camada de linhas|une couche de lignes
una capa de polígonos|a polygon layer|uma camada de polígonos|une couche de polygones
servicios existentes|existing services|serviços existentes|services existants
zonas que se evitan|areas to avoid|zonas a evitar|zones à éviter
alternativas|alternatives|alternativas|alternatives
población|population|população|population
vías|roads|vias|voies
Dime el municipio. Por ejemplo «Reynosa, Tamaulipas».|Tell me the municipality. For example «Reynosa, Tamaulipas».|Diga o município. Por exemplo «Reynosa, Tamaulipas».|Dites la municipalité. Par exemple «Reynosa, Tamaulipas».
Hay %d municipios que se llaman así. ¿Cuál es? %s.|There are %d municipalities with that name. Which one? %s.|Há %d municípios com esse nome. Qual é? %s.|Il y a %d municipalités de ce nom. Laquelle ? %s.
No sé qué servicio es «%s». Puedo estudiar: %s.|I don’t know what service «%s» is. I can study: %s.|Não sei que serviço é «%s». Posso estudar: %s.|Je ne sais pas quel service est «%s». Je peux étudier : %s.
No encontré el municipio con clave %s.|I did not find the municipality with code %s.|Não encontrei o município com código %s.|Je n’ai pas trouvé la municipalité de code %s.
No encontré el municipio «%s». Escríbelo con su estado, por ejemplo «Reynosa, Tamaulipas».|I did not find the municipality «%s». Write it with its state, for example «Reynosa, Tamaulipas».|Não encontrei o município «%s». Escreva-o com o estado, por exemplo «Reynosa, Tamaulipas».|Je n’ai pas trouvé la municipalité «%s». Écrivez-la avec son État, par exemple «Reynosa, Tamaulipas».
Los pesos son tres números: población, distancia al servicio y cercanía a la vía.|The weights are three numbers: population, distance to the service and closeness to a road.|Os pesos são três números: população, distância ao serviço e proximidade da via.|Les poids sont trois nombres : population, distance au service et proximité d’une voie.
La zona es demasiado grande para compararla con medidas en metros. Selecciona una ciudad o un municipio.|The area is too large to compare in metres. Select a city or a municipality.|A zona é grande demais para comparar em metros. Selecione uma cidade ou um município.|La zone est trop grande pour être comparée en mètres. Sélectionnez une ville ou une municipalité.
El Censo no trae esa población por AGEB. Prueba con otro servicio.|The Census does not have that population by AGEB. Try another service.|O Censo não traz essa população por AGEB. Tente outro serviço.|Le Recensement n’a pas cette population par AGEB. Essayez un autre service.
La capa «%s» no sirve como %s: hace falta %s.|The layer «%s» cannot be used as %s: it takes %s.|A camada «%s» não serve como %s: é preciso %s.|La couche «%s» ne convient pas comme %s : il faut %s.
La capa «%s» no tiene sistema de coordenadas. Asígnaselo y vuelve a pedirlo.|The layer «%s» has no coordinate system. Set it and ask again.|A camada «%s» não tem sistema de coordenadas. Defina-o e peça de novo.|La couche «%s» n’a pas de système de coordonnées. Définissez-le et redemandez.
%s no tiene AGEB urbanas en el Censo: es un municipio rural. Usa tu propia capa de población.|%s has no urban AGEBs in the Census: it is a rural municipality. Use your own population layer.|%s não tem AGEB urbanas no Censo: é um município rural. Use sua própria camada de população.|%s n’a pas d’AGEB urbaines dans le Recensement : c’est une municipalité rurale. Utilisez votre propre couche de population.
Detuve el estudio. Lo que ya se bajó se queda guardado.|I stopped the study. What was already downloaded stays saved.|Parei o estudo. O que já foi baixado fica salvo.|J’ai arrêté l’étude. Ce qui est déjà téléchargé reste enregistré.
No pude guardar el estudio en «%s».|I could not save the study in «%s».|Não consegui salvar o estudo em «%s».|Je n’ai pas pu enregistrer l’étude dans «%s».
No pude abrir la capa «%s» del estudio.|I could not open the study layer «%s».|Não consegui abrir a camada «%s» do estudo.|Je n’ai pas pu ouvrir la couche «%s» de l’étude.
Usa un radio de 100 m a 20 km y de 1 a 20 zonas recomendadas.|Use a radius from 100 m to 20 km and 1 to 20 recommended areas.|Use um raio de 100 m a 20 km e de 1 a 20 zonas recomendadas.|Utilisez un rayon de 100 m à 20 km et de 1 à 20 zones recommandées.
¿En qué municipio? Por ejemplo «una clínica en Reynosa, Tamaulipas». También puedes usar tu propia capa de población.|In which municipality? For example «a clinic in Reynosa, Tamaulipas». You can also use your own population layer.|Em qual município? Por exemplo «uma clínica em Reynosa, Tamaulipas». Você também pode usar sua própria camada de população.|Dans quelle municipalité ? Par exemple «une clinique à Reynosa, Tamaulipas». Vous pouvez aussi utiliser votre propre couche de population.
Hacen falta al menos dos polígonos con población para comparar.|At least two polygons with population are needed to compare.|São necessários ao menos dois polígonos com população para comparar.|Il faut au moins deux polygones avec une population pour comparer.
Guardo el estudio…|Saving the study…|Salvo o estudo…|J’enregistre l’étude…
Consigo la población del Censo…|Getting the population from the Census…|Obtenho a população do Censo…|Je récupère la population du Recensement…
Busco en OpenStreetMap los servicios que ya existen…|Looking up existing services in OpenStreetMap…|Busco no OpenStreetMap os serviços que já existem…|Je cherche dans OpenStreetMap les services existants…
Busco en OpenStreetMap las vías principales…|Looking up main roads in OpenStreetMap…|Busco no OpenStreetMap as vias principais…|Je cherche dans OpenStreetMap les voies principales…
Comparo %d zonas y pruebo otros pesos…|Comparing %d areas and trying other weights…|Comparo %d zonas e testo outros pesos…|Je compare %d zones et j’essaie d’autres poids…
Mejores zonas para %s en %s:|Best areas for: %s, in %s:|Melhores zonas para %s em %s:|Meilleures zones pour : %s, à %s :
%d. %s personas (%s) a menos de %s|%d. %s people (%s) within %s|%d. %s pessoas (%s) a menos de %s|%d. %s personnes (%s) à moins de %s
el servicio más cercano está a %s|the nearest service is %s away|o serviço mais próximo está a %s|le service le plus proche est à %s
vía principal a %s|main road at %s|via principal a %s|voie principale à %s
La zona 1 sigue en primer lugar aunque cambien los pesos (%d pruebas).|Area 1 stays first even when the weights change (%d tests).|A zona 1 continua em primeiro lugar mesmo mudando os pesos (%d testes).|La zone 1 reste première même si les poids changent (%d essais).
Ojo: el primer lugar cambia en %d de %d pruebas con otros pesos. Decide qué te importa más y dímelo.|Note: first place changes in %d of %d tests with other weights. Decide what matters most to you and tell me.|Atenção: o primeiro lugar muda em %d de %d testes com outros pesos. Decida o que mais importa e me diga.|Attention : la première place change dans %d essais sur %d avec d’autres poids. Décidez ce qui compte le plus et dites-le-moi.
Pesos: población %d %%, lejanía del servicio %d %%, cercanía a una vía %d %%.|Weights: population %d %%, distance from the service %d %%, closeness to a road %d %%.|Pesos: população %d %%, distância do serviço %d %%, proximidade de uma via %d %%.|Poids : population %d %%, éloignement du service %d %%, proximité d’une voie %d %%.
Son distancias en línea recta y OpenStreetMap puede estar incompleto: úsalo para elegir qué lugares visitar, no como decisión final.|These are straight-line distances and OpenStreetMap may be incomplete: use this to choose which places to visit, not as a final decision.|São distâncias em linha reta e o OpenStreetMap pode estar incompleto: use para escolher quais lugares visitar, não como decisão final.|Ce sont des distances à vol d’oiseau et OpenStreetMap peut être incomplet : servez-vous-en pour choisir les lieux à visiter, pas comme décision finale.
Guardé el estudio y su método en %s|I saved the study and its method in %s|Salvei o estudo e seu método em %s|J’ai enregistré l’étude et sa méthode dans %s
Usé los pesos que guardaste para este proyecto.|I used the weights you saved for this project.|Usei os pesos que você salvou para este projeto.|J’ai utilisé les poids enregistrés pour ce projet.
Dime qué campo de «%s» tiene la población. Campos con números: %s.|Tell me which field of «%s» has the population. Numeric fields: %s.|Diga qual campo de «%s» tem a população. Campos numéricos: %s.|Dites quel champ de «%s» contient la population. Champs numériques : %s.
Son %d zonas; el límite es %d. Selecciona una parte de la capa y vuelve a pedirlo.|There are %d areas; the limit is %d. Select part of the layer and ask again.|São %d zonas; o limite é %d. Selecione uma parte da camada e peça de novo.|Il y a %d zones ; la limite est de %d. Sélectionnez une partie de la couche et redemandez.
El campo «%s» está vacío en esta zona.|The field «%s» is empty in this area.|O campo «%s» está vazio nesta zona.|Le champ «%s» est vide dans cette zone.
El campo «%s» tiene valores negativos: no es una población.|The field «%s» has negative values: it is not a population.|O campo «%s» tem valores negativos: não é uma população.|Le champ «%s» a des valeurs négatives : ce n’est pas une population.
Hacen falta de 2 a %d alternativas en «%s».|2 to %d alternatives are needed in «%s».|São necessárias de 2 a %d alternativas em «%s».|Il faut de 2 à %d alternatives dans «%s».
No pude consultar la lista de municipios. Dime también el estado, por ejemplo «%s, Tamaulipas».|I could not get the list of municipalities. Tell me the state too, for example «%s, Tamaulipas».|Não consegui consultar a lista de municípios. Diga também o estado, por exemplo «%s, Tamaulipas».|Je n’ai pas pu consulter la liste des municipalités. Dites aussi l’État, par exemple «%s, Tamaulipas».
OpenStreetMap no respondió después de %d intentos, y sin los servicios que ya existen no puedo decir dónde faltan.|OpenStreetMap did not answer after %d attempts, and without the existing services I cannot say where they are missing.|O OpenStreetMap não respondeu após %d tentativas, e sem os serviços existentes não posso dizer onde faltam.|OpenStreetMap n’a pas répondu après %d tentatives, et sans les services existants je ne peux pas dire où il en manque.
La población ya quedó guardada: escribe «reintenta» en unos minutos, o usa una capa tuya: «con los servicios de la capa …».|The population is already saved: write «retry» in a few minutes, or use a layer of yours: «with the services in layer …».|A população já ficou salva: escreva «tente de novo» em alguns minutos, ou use uma camada sua: «com os serviços da camada …».|La population est déjà enregistrée : écrivez «réessaie» dans quelques minutes, ou utilisez une de vos couches : «avec les services de la couche …».
La capa «%s» no tiene servicios: la lejanía al servicio no contó.|The layer «%s» has no services: distance to the service did not count.|A camada «%s» não tem serviços: a distância ao serviço não contou.|La couche «%s» n’a pas de services : l’éloignement du service n’a pas compté.
OpenStreetMap no tiene %s registrados ahí. No significa que no existan: la lejanía al servicio no contó.|OpenStreetMap has none recorded there (%s). That does not mean they do not exist: distance to the service did not count.|O OpenStreetMap não tem registros ali (%s). Não significa que não existam: a distância ao serviço não contou.|OpenStreetMap n’en a pas d’enregistrés là (%s). Cela ne veut pas dire qu’il n’y en a pas : l’éloignement du service n’a pas compté.
OpenStreetMap no respondió con las vías: la cercanía a una vía no contó esta vez.|OpenStreetMap did not return the roads: closeness to a road did not count this time.|O OpenStreetMap não respondeu com as vias: a proximidade de uma via não contou desta vez.|OpenStreetMap n’a pas renvoyé les voies : la proximité d’une voie n’a pas compté cette fois.
No entrego el estudio porque no pasó mi revisión: %s|I am not delivering the study because it failed my check: %s|Não entrego o estudo porque não passou na minha revisão: %s|Je ne livre pas l’étude car elle n’a pas passé ma vérification : %s
Prioridad para %s · %s|Priority for %s · %s|Prioridade para %s · %s|Priorité pour %s · %s
Zonas recomendadas para %s · %s|Recommended areas for %s · %s|Zonas recomendadas para %s · %s|Zones recommandées pour %s · %s
Vías principales (OpenStreetMap)|Main roads (OpenStreetMap)|Vias principais (OpenStreetMap)|Voies principales (OpenStreetMap)
Ya existen: %s (OpenStreetMap)|Already there: %s (OpenStreetMap)|Já existem: %s (OpenStreetMap)|Existent déjà : %s (OpenStreetMap)
Lugar|Place|Lugar|Rang
Puntos (0 a 100)|Score (0 to 100)|Pontos (0 a 100)|Points (0 à 100)
Personas dentro del radio|People within the radius|Pessoas dentro do raio|Personnes dans le rayon
Metros al servicio más cercano|Metres to the nearest service|Metros até o serviço mais próximo|Mètres jusqu’au service le plus proche
Metros a una vía principal|Metres to a main road|Metros até uma via principal|Mètres jusqu’à une voie principale
Mejor puesto al cambiar pesos|Best rank when weights change|Melhor posição ao mudar os pesos|Meilleur rang quand les poids changent
Peor puesto al cambiar pesos|Worst rank when weights change|Pior posição ao mudar os pesos|Pire rang quand les poids changent
Estudio dónde conviene poner %s con tu capa de población.|I study where it is best to put this: %s, with your population layer.|Estudo onde convém colocar %s com sua camada de população.|J’étudie où implanter ceci : %s, avec votre couche de population.
Estudio dónde conviene poner %s en %s.|I study where it is best to put this: %s, in %s.|Estudo onde convém colocar %s em %s.|J’étudie où implanter ceci : %s, à %s.
Repito el estudio con ese cambio.|I repeat the study with that change.|Repito o estudo com essa mudança.|Je refais l’étude avec ce changement.
Yo consigo lo que falta: la población por zona del Censo de INEGI, los servicios que ya existen, las vías principales.|I get what is missing: population by area from the INEGI Census, existing services, main roads.|Eu consigo o que falta: a população por zona do Censo do INEGI, os serviços existentes, as vias principais.|Je récupère ce qui manque : la population par zone du Recensement de l’INEGI, les services existants, les voies principales.
Yo consigo lo que falta: la población por zona del Censo de INEGI, los servicios que ya existen.|I get what is missing: population by area from the INEGI Census, existing services.|Eu consigo o que falta: a população por zona do Censo do INEGI, os serviços existentes.|Je récupère ce qui manque : la population par zone du Recensement de l’INEGI, les services existants.
Yo consigo lo que falta: los servicios que ya existen, las vías principales.|I get what is missing: existing services, main roads.|Eu consigo o que falta: os serviços existentes, as vias principais.|Je récupère ce qui manque : les services existants, les voies principales.
Yo consigo lo que falta: los servicios que ya existen.|I get what is missing: existing services.|Eu consigo o que falta: os serviços existentes.|Je récupère ce qui manque : les services existants.
No cambio tus capas y el resultado se puede deshacer.|I do not change your layers and the result can be undone.|Não altero suas camadas e o resultado pode ser desfeito.|Je ne modifie pas vos couches et le résultat peut être annulé.
¿Qué campo de «%s» tiene la población? Dímelo así: «con la capa %s, campo …».|Which field of «%s» has the population? Say it like this: «with layer %s, field …».|Qual campo de «%s» tem a população? Diga assim: «com a camada %s, campo …».|Quel champ de «%s» contient la population ? Dites-le ainsi : «avec la couche %s, champ …».
¿En qué municipio?|In which municipality?|Em qual município?|Dans quelle municipalité ?
Por ejemplo «Reynosa, Tamaulipas».|For example «Reynosa, Tamaulipas».|Por exemplo «Reynosa, Tamaulipas».|Par exemple «Reynosa, Tamaulipas».
En otro país, dime qué capa de polígonos tiene la población.|In another country, tell me which polygon layer has the population.|Em outro país, diga qual camada de polígonos tem a população.|Dans un autre pays, dites quelle couche de polygones contient la population.
¿En qué municipio de %s?|In which municipality of %s?|Em qual município de %s?|Dans quelle municipalité de %s ?
Lo estudio ciudad por ciudad.|I study it city by city.|Estudo cidade por cidade.|Je l’étudie ville par ville.
¿No tienes las capas? Yo las consigo:|Don’t have the layers? I can get them:|Não tem as camadas? Eu consigo:|Vous n’avez pas les couches ? Je les récupère :
Municipio y estado, p. ej. Reynosa, Tamaulipas|Municipality and state, e.g. Reynosa, Tamaulipas|Município e estado, p. ex. Reynosa, Tamaulipas|Municipalité et État, p. ex. Reynosa, Tamaulipas
Buscar los datos y comparar|Get the data and compare|Buscar os dados e comparar|Chercher les données et comparer
Comparé los lugares con tres criterios medidos en metros y personas: cuánta gente vive cerca, qué tan lejos está el servicio que ya existe y qué tan cerca pasa una vía. Cada uno se lleva a la misma escala (0 a 1) antes de sumarlo con su peso; si no, los metros pesarían más que las personas sólo por ser números más grandes.|I compared the places with three criteria measured in metres and people: how many people live nearby, how far the existing service is and how close a road passes. Each is put on the same scale (0 to 1) before adding it with its weight; otherwise metres would count more than people just for being bigger numbers.|Comparei os lugares com três critérios medidos em metros e pessoas: quanta gente mora perto, quão longe está o serviço existente e quão perto passa uma via. Cada um vai para a mesma escala (0 a 1) antes de somar com seu peso; senão, os metros pesariam mais que as pessoas só por serem números maiores.|J’ai comparé les lieux avec trois critères mesurés en mètres et en personnes : combien de gens vivent à côté, à quelle distance est le service existant et à quelle distance passe une voie. Chacun est ramené à la même échelle (0 à 1) avant d’être additionné avec son poids ; sinon les mètres compteraient plus que les personnes, simplement parce que ce sont de plus grands nombres.
Vectorial › Herramientas de geometría › Centroides, sobre la capa de población por AGEB.|Vector › Geometry Tools › Centroids, on the population-by-AGEB layer.|Vetor › Geometrias › Centroides, na camada de população por AGEB.|Vecteur › Outils de géométrie › Centroïdes, sur la couche de population par AGEB.
Vectorial › Herramientas de geoproceso › Buffer con tu radio de atención, y Unir atributos por localización (resumen) para sumar la población.|Vector › Geoprocessing Tools › Buffer with your service radius, and Join Attributes by Location (Summary) to add up the population.|Vetor › Geoprocessamento › Buffer com seu raio de atendimento, e Unir atributos por localização (resumo) para somar a população.|Vecteur › Outils de géotraitement › Tampon avec votre rayon de service, puis Joindre les attributs par localisation (résumé) pour additionner la population.
Caja de herramientas › Distancia al eje más próximo (línea a eje), hacia los servicios que ya existen y hacia las vías.|Processing Toolbox › Distance to Nearest Hub (Line to Hub), towards the existing services and towards the roads.|Caixa de ferramentas › Distância ao eixo mais próximo (linha ao eixo), até os serviços existentes e até as vias.|Boîte à outils › Distance au plus proche centre (ligne vers centre), vers les services existants et vers les voies.
Calculadora de campos: lleva cada criterio a la escala 0–1 con (valor − mínimo) / (máximo − mínimo) y suma cada uno por su peso.|Field Calculator: put each criterion on a 0–1 scale with (value − minimum) / (maximum − minimum) and add each one times its weight.|Calculadora de campo: leve cada critério à escala 0–1 com (valor − mínimo) / (máximo − mínimo) e some cada um vezes seu peso.|Calculatrice de champ : ramenez chaque critère à l’échelle 0–1 avec (valeur − minimum) / (maximum − minimum) et additionnez chacun multiplié par son poids.
Cambia los pesos y repite la suma: si el primer lugar cambia, la decisión depende de lo que más te importe.|Change the weights and repeat the sum: if first place changes, the decision depends on what matters most to you.|Mude os pesos e repita a soma: se o primeiro lugar mudar, a decisão depende do que mais importa para você.|Changez les poids et refaites la somme : si la première place change, la décision dépend de ce qui compte le plus pour vous.""".split("\n")]

if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[1] / "owen/resources/i18n"
    assert all(len(r) == 4 for r in T), [r for r in T if len(r) != 4]
    for i, code in enumerate(("en", "pt", "fr"), 1):
        (folder / (code + ".v13_estudio.json")).write_text(
            json.dumps({r[0]: r[i] for r in T}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(len(T), "textos")
