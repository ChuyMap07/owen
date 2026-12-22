"""Textos del rediseño de la interfaz (2.47.0) y nombres legibles de los pasos (ui/step_names.py)."""
T = [tuple(row.split("|")) for row in """Cartas INEGI|INEGI charts|Cartas INEGI|Cartes INEGI
Buffer 500 m|500 m buffer|Buffer 500 m|Tampon 500 m
Simbología categorizada|Categorized symbology|Simbologia categorizada|Symbologie catégorisée
Mapa de climas|Climate map|Mapa de climas|Carte des climats
Hoja carta horizontal|Letter page, landscape|Folha carta horizontal|Page lettre, paysage
Título, leyenda y escala|Title, legend and scale|Título, legenda e escala|Titre, légende et échelle
Guías a 5 mm|5 mm guides|Guias a 5 mm|Repères à 5 mm
Exportar a PDF|Export to PDF|Exportar para PDF|Exporter en PDF
Te muestro cada cambio antes de aplicarlo.|I show you every change before applying it.|Mostro cada mudança antes de aplicá-la.|Je montre chaque changement avant de l’appliquer.
Conectar|Connect|Conectar|Connecter
Topografía y censo|Topography and census|Topografia e censo|Topographie et recensement
Clima y estaciones|Climate and stations|Clima e estações|Climat et stations
Geología|Geology|Geologia|Géologie
Áreas protegidas|Protected areas|Áreas protegidas|Aires protégées
Sismos|Earthquakes|Sismos|Séismes
Riesgos|Hazards|Riscos|Risques
Cartas de Latinoamérica|Latin American sheets|Cartas da América Latina|Cartes d’Amérique latine
Otros censos|Other censuses|Outros censos|Autres recensements
Brasil, Chile, Colombia|Brazil, Chile, Colombia|Brasil, Chile, Colômbia|Brésil, Chili, Colombie
Relieve e imágenes|Terrain and imagery|Relevo e imagens|Relief et images
Todo el mundo|Worldwide|O mundo todo|Monde entier
Mapas abiertos|Open maps|Mapas abertos|Cartes ouvertes
Calles y especies|Streets and species|Ruas e espécies|Rues et espèces
México|Mexico|México|Mexique
Otros países y el mundo|Other countries and the world|Outros países e o mundo|Autres pays et le monde
Idioma de los menús|Menu language|Idioma dos menus|Langue des menus
Cambia al reiniciar QGIS · En el chat responde en tu idioma|Changes when QGIS restarts · The chat replies in your language|Muda ao reiniciar o QGIS · No chat responde no seu idioma|Change au redémarrage de QGIS · Le chat répond dans votre langue
Búho animado|Animated owl|Coruja animada|Hibou animé
Sigue el cursor y reacciona al estado de Owen|Follows the cursor and reacts to what Owen is doing|Segue o cursor e reage ao estado do Owen|Suit le curseur et réagit à l’état d’Owen
Precargar modelo al iniciar QGIS|Preload model when QGIS starts|Pré-carregar modelo ao iniciar o QGIS|Précharger le modèle au démarrage de QGIS
Responde más rápido · ~2 GB de RAM|Faster replies · ~2 GB of RAM|Responde mais rápido · ~2 GB de RAM|Réponses plus rapides · ~2 Go de RAM
Zoom suave del mapa|Smooth map zoom|Zoom suave do mapa|Zoom fluide de la carte
Transición fluida al acercar o alejar|Fluid transition when zooming in or out|Transição fluida ao aproximar ou afastar|Transition fluide en zoomant
Modo clase|Class mode|Modo aula|Mode cours
Explica cada paso e incluye instrucciones manuales en QGIS|Explains each step and how to do it by hand in QGIS|Explica cada passo e inclui instruções manuais no QGIS|Explique chaque étape et comment la faire à la main dans QGIS
Sólo reglas (0 MB)|Rules only (0 MB)|Só regras (0 MB)|Règles seulement (0 Mo)
Órdenes comunes como «pinta México de verde», «oculta la capa ríos» o «buffer de 500 m a escuelas».|Common commands such as “paint Mexico green”, “hide the rivers layer” or “500 m buffer around schools”.|Pedidos comuns como «pinte o México de verde», «oculte a camada rios» ou «buffer de 500 m nas escolas».|Commandes courantes comme « peins le Mexique en vert », « masque la couche rivières » ou « tampon de 500 m autour des écoles ».
Modelo entrenado de Owen (recomendado)|Owen’s trained model (recommended)|Modelo treinado do Owen (recomendado)|Modèle entraîné d’Owen (recommandé)
Hacer permanentes las capas|Make layers permanent|Tornar camadas permanentes|Rendre les couches permanentes
Sugerir qué sigue|Suggest what is next|Sugerir próximos passos|Suggérer la suite
Revisar la unión|Check the join|Verificar a união|Vérifier la jointure
Dividir con líneas|Split by lines|Dividir com linhas|Découper par des lignes
Extraer por ubicación|Extract by location|Extrair por localização|Extraire par localisation
Reclasificar la pendiente|Reclassify slope|Reclassificar a declividade|Reclasser la pente
Buscar depresiones|Find depressions|Buscar depressões|Trouver les dépressions
Acumulación de flujo|Flow accumulation|Acumulação de fluxo|Accumulation de flux
Orden de corrientes|Stream order|Ordem dos cursos d’água|Ordre des cours d’eau
Cauce principal|Main channel|Canal principal|Cours principal
Morfometría de la cuenca|Basin morphometry|Morfometria da bacia|Morphométrie du bassin
Curva hipsométrica|Hypsometric curve|Curva hipsométrica|Courbe hypsométrique
Perfil del terreno|Terrain profile|Perfil do terreno|Profil du terrain
Cuenca visual|Viewshed|Bacia visual|Bassin visuel
Georreferenciar imagen|Georeference image|Georreferenciar imagem|Géoréférencer l’image
Cargar Landsat|Load Landsat|Carregar Landsat|Charger Landsat
Composición de bandas|Band composite|Composição de bandas|Composition de bandes
Índice espectral|Spectral index|Índice espectral|Indice spectral
Clasificación no supervisada|Unsupervised classification|Classificação não supervisionada|Classification non supervisée
Cambio de vegetación|Vegetation change|Mudança de vegetação|Changement de végétation
Cobertura vegetal|Vegetation cover|Cobertura vegetal|Couvert végétal
Rugosidad del terreno|Terrain ruggedness|Rugosidade do terreno|Rugosité du terrain
Zonas inundables|Flood zones|Zonas inundáveis|Zones inondables
Mapa de proximidad|Proximity map|Mapa de proximidade|Carte de proximité
Susceptibilidad a deslizamientos|Landslide susceptibility|Suscetibilidade a deslizamentos|Susceptibilité aux glissements
Comparar periodos|Compare periods|Comparar períodos|Comparer des périodes
Cambio de uso de suelo|Land use change|Mudança de uso do solo|Changement d’occupation du sol
Zona por tiempo de traslado|Travel time area|Área por tempo de viagem|Zone par temps de trajet
Crear carpeta de resultados|Create results folder|Criar pasta de resultados|Créer le dossier de résultats
Convertir geometría|Convert geometry|Converter geometria|Convertir la géométrie
Polígonos de Voronoi|Voronoi polygons|Polígonos de Voronoi|Polygones de Voronoï
Áreas de los polígonos|Polygon areas|Áreas dos polígonos|Surfaces des polygones
Buscar valores vacíos|Find empty values|Buscar valores vazios|Trouver les valeurs vides
Quitar duplicados|Remove duplicates|Remover duplicados|Supprimer les doublons
Estadísticas por polígono|Statistics by polygon|Estatísticas por polígono|Statistiques par polygone
Mapa de densidad|Density map|Mapa de densidade|Carte de densité
Mapa bivariado|Bivariate map|Mapa bivariado|Carte bivariée
Mapa multivariado|Multivariate map|Mapa multivariado|Carte multivariée
Crear atlas|Create atlas|Criar atlas|Créer un atlas
Cargar carpeta|Load folder|Carregar pasta|Charger un dossier
Proceso por lotes|Batch process|Processamento em lote|Traitement par lots
Escribir script de PyQGIS|Write PyQGIS script|Escrever script PyQGIS|Écrire un script PyQGIS
Importar a PostGIS|Import to PostGIS|Importar para o PostGIS|Importer dans PostGIS
Ejecutar SQL en PostGIS|Run SQL in PostGIS|Executar SQL no PostGIS|Exécuter du SQL dans PostGIS
Guardar nota|Save note|Salvar nota|Enregistrer la note
Consultar notas|View notes|Consultar notas|Consulter les notes
Borrar nota|Delete note|Apagar nota|Supprimer la note
Descargar cartas de INEGI|Download INEGI charts|Baixar cartas do INEGI|Télécharger les cartes INEGI
Cartas de INEGI descargadas|Downloaded INEGI charts|Cartas do INEGI baixadas|Cartes INEGI téléchargées
Cargar capas de INEGI|Load INEGI layers|Carregar camadas do INEGI|Charger les couches INEGI
Índice de cartas de INEGI|INEGI chart index|Índice de cartas do INEGI|Index des cartes INEGI
Cartas de INEGI del área|INEGI charts for the area|Cartas do INEGI da área|Cartes INEGI de la zone
Descargar estaciones del SMN|Download SMN stations|Baixar estações do SMN|Télécharger les stations SMN
Ver estaciones del SMN|Show SMN stations|Ver estações do SMN|Afficher les stations SMN
Descargar datos del SMN|Download SMN data|Baixar dados do SMN|Télécharger les données SMN
Estaciones del SMN del área|SMN stations for the area|Estações do SMN da área|Stations SMN de la zone
Estaciones descargadas|Downloaded stations|Estações baixadas|Stations téléchargées
Hacer climograma|Make climograph|Fazer climograma|Créer un climogramme
Clasificar el clima|Classify climate|Classificar o clima|Classer le climat
Mapas de climas|Climate maps|Mapas de climas|Cartes des climats
Descargar cartas del SGM|Download SGM charts|Baixar cartas do SGM|Télécharger les cartes SGM
Índice de cartas del SGM|SGM chart index|Índice de cartas do SGM|Index des cartes SGM
Cartas del SGM del área|SGM charts for the area|Cartas do SGM da área|Cartes SGM de la zone
Cargar capas del SGM|Load SGM layers|Carregar camadas do SGM|Charger les couches SGM
Cartas del SGM descargadas|Downloaded SGM charts|Cartas do SGM baixadas|Cartes SGM téléchargées
Descargar hojas de otro país|Download sheets from another country|Baixar folhas de outro país|Télécharger des feuilles d’un autre pays
Cargar capas de otro país|Load layers from another country|Carregar camadas de outro país|Charger des couches d’un autre pays
Índice de hojas del país|Country sheet index|Índice de folhas do país|Index des feuilles du pays
Hojas descargadas|Downloaded sheets|Folhas baixadas|Feuilles téléchargées
Preparar proyecto de campo|Prepare field project|Preparar projeto de campo|Préparer le projet de terrain
Importar datos de campo|Import field data|Importar dados de campo|Importer les données de terrain
Fichas de campo|Field report|Fichas de campo|Fiches de terrain
Revisar proyecto de campo|Check field project|Revisar projeto de campo|Vérifier le projet de terrain
Preparar datos sin Internet|Prepare offline data|Preparar dados offline|Préparer les données hors ligne
Descargar Marco Geoestadístico|Download Geostatistical Framework|Baixar Marco Geoestatístico|Télécharger le Cadre géostatistique
Marco Geoestadístico descargado|Downloaded Geostatistical Framework|Marco Geoestatístico baixado|Cadre géostatistique téléchargé
Relieve de Copernicus|Copernicus terrain|Relevo do Copernicus|Relief Copernicus
Imagen Sentinel-2|Sentinel-2 image|Imagem Sentinel-2|Image Sentinel-2
Cobertura WorldCover|WorldCover land cover|Cobertura WorldCover|Occupation du sol WorldCover
Relieve de INEGI (CEM)|INEGI terrain (CEM)|Relevo do INEGI (CEM)|Relief INEGI (CEM)
Relieve descargado|Downloaded terrain|Relevo baixado|Relief téléchargé
Censo de otro país|Census of another country|Censo de outro país|Recensement d’un autre pays
Censos descargados|Downloaded censuses|Censos baixados|Recensements téléchargés
Uso de suelo descargado|Downloaded land use|Uso do solo baixado|Occupation du sol téléchargée
Atlas del municipio|Municipal atlas|Atlas do município|Atlas de la municipalité
Peligros de CENAPRED|CENAPRED hazards|Perigos do CENAPRED|Aléas du CENAPRED
Descargar OpenStreetMap|Download OpenStreetMap|Baixar OpenStreetMap|Télécharger OpenStreetMap
Descargar biodiversidad|Download biodiversity|Baixar biodiversidade|Télécharger la biodiversité
Riqueza de especies|Species richness|Riqueza de espécies|Richesse spécifique
Capas de CONABIO descargadas|Downloaded CONABIO layers|Camadas da CONABIO baixadas|Couches CONABIO téléchargées
Marcador espacial|Spatial bookmark|Marcador espacial|Signet spatial
Visibilidad por escala|Scale visibility|Visibilidade por escala|Visibilité selon l’échelle
Escalas del proyecto|Project scales|Escalas do projeto|Échelles du projet
Ver a resolución nativa|Zoom to native resolution|Ver em resolução nativa|Zoom à la résolution native
Relacionar tablas|Relate tables|Relacionar tabelas|Relier les tables
Formato condicional|Conditional formatting|Formatação condicional|Mise en forme conditionnelle
Alias de los campos|Field aliases|Apelidos dos campos|Alias des champs
Calculadora de campos|Field calculator|Calculadora de campos|Calculatrice de champs
Diagramas en el mapa|Map diagrams|Diagramas no mapa|Diagrammes sur la carte
Crear capa vacía|Create empty layer|Criar camada vazia|Créer une couche vide
Convertir coordenadas a decimal|Convert coordinates to decimal|Converter coordenadas para decimal|Convertir les coordonnées en décimal
Densidad kernel|Kernel density|Densidade kernel|Densité par noyau
Reclasificar ráster|Reclassify raster|Reclassificar raster|Reclasser le raster
Ráster a polígonos|Raster to polygons|Raster para polígonos|Raster vers polygones
Tabla dinámica|Pivot table|Tabela dinâmica|Tableau croisé
Añadir tabla al layout|Add table to layout|Adicionar tabela ao layout|Ajouter un tableau à la mise en page
Descargar datos|Download data|Baixar dados|Télécharger des données
Cargar lo descargado|Load downloaded data|Carregar o que foi baixado|Charger les données téléchargées
Ver el índice|Show the index|Ver o índice|Afficher l’index
Ver lo descargado|View downloads|Ver o que foi baixado|Voir les téléchargements
Buscar datos del área|Find data for the area|Buscar dados da área|Chercher les données de la zone
Dar estilo|Apply style|Aplicar estilo|Appliquer un style
Añadir elemento al layout|Add layout item|Adicionar elemento ao layout|Ajouter un élément à la mise en page
Organizar layouts|Manage layouts|Organizar layouts|Gérer les mises en page
Consultar recetas|View recipes|Consultar receitas|Consulter les recettes
Ejecutar receta|Run recipe|Executar receita|Exécuter la recette""".splitlines()]
