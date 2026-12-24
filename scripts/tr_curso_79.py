"""Traducciones de la escena 3D con cinta, Contenido y navegador (2.76.0). Una línea por texto: español|inglés|portugués|francés."""
import json
import os

T = [line.split("|") for line in """\
E|E|E|E
S|S|S|S
O|W|O|O
Escenas|Scenes|Cenas|Scènes
Escena|Scene|Cena|Scène
Escena %d|Scene %d|Cena %d|Scène %d
Escena: %s|Scene: %s|Cena: %s|Scène : %s
Escena 3D|3D scene|Cena 3D|Scène 3D
Nueva escena|New scene|Nova cena|Nouvelle scène
Nueva escena 3D|New 3D scene|Nova cena 3D|Nouvelle scène 3D
Nuevo mapa, escena 3D o Layout|New map, 3D scene or layout|Novo mapa, cena 3D ou layout|Nouvelle carte, scène 3D ou mise en page
Escena 3D: abre la que ya tienes o crea una|3D scene: opens the one you have or creates one|Cena 3D: abre a que você já tem ou cria uma|Scène 3D : ouvre celle que vous avez ou en crée une
Esta versión de QGIS no trae vista 3D. Pídele a Owen «muéstrame este mapa en 3D» y la abre en tu navegador.|This version of QGIS has no 3D view here. Ask Owen “show me this map in 3D” and it opens in your browser.|Esta versão do QGIS não tem vista 3D aqui. Peça ao Owen «mostre-me este mapa em 3D» e ela abre no seu navegador.|Cette version de QGIS n'a pas de vue 3D ici. Demandez à Owen « montre-moi cette carte en 3D » et elle s'ouvre dans votre navigateur.
Esta versión de QGIS no puede mostrar la escena aquí. La abrí en tu navegador.|This version of QGIS cannot show the scene here. I opened it in your browser.|Esta versão do QGIS não pode mostrar a cena aqui. Abri no seu navegador.|Cette version de QGIS ne peut pas afficher la scène ici. Je l'ai ouverte dans votre navigateur.
Claro|Light|Claro|Clair
Azul cielo|Sky blue|Azul-céu|Bleu ciel
Blanco|White|Branco|Blanc
Oscuro|Dark|Escuro|Sombre
¿Qué zona quieres ver en 3D?|Which area do you want to see in 3D?|Que área você quer ver em 3D?|Quelle zone voulez-vous voir en 3D ?
Un cerro, un municipio, una capa o «lat, lon, 5 km»|A mountain, a town, a layer or “lat, lon, 5 km”|Um morro, um município, uma camada ou «lat, lon, 5 km»|Une montagne, une commune, une couche ou « lat, lon, 5 km »
Usar lo que se ve en el mapa|Use what the map shows|Usar o que se vê no mapa|Utiliser ce que montre la carte
Crear escena|Create scene|Criar cena|Créer la scène
Regresar|Back|Voltar|Retour
Navegar|Navigate|Navegar|Naviguer
Explorar|Explore|Explorar|Explorer
Arrastra para moverte, gira con el botón central y acerca con la rueda.|Drag to move, rotate with the middle button and zoom with the wheel.|Arraste para mover, gire com o botão central e aproxime com a roda.|Glissez pour vous déplacer, tournez avec le bouton central et zoomez avec la molette.
Ver todo|Full view|Ver tudo|Tout voir
La escena completa|The whole scene|A cena completa|La scène entière
Capas|Layers|Camadas|Couches
Agregar datos|Add data|Adicionar dados|Ajouter des données
Agregar datos…|Add data…|Adicionar dados…|Ajouter des données…
Abre el administrador de fuentes de datos de QGIS|Opens the QGIS data source manager|Abre o gerenciador de fontes de dados do QGIS|Ouvre le gestionnaire de sources de données de QGIS
Tiende un mapa o una imagen sobre el terreno|Drapes a map or an image over the terrain|Estende um mapa ou uma imagem sobre o terreno|Drape une carte ou une image sur le terrain
Pulsa un objeto para ver sus datos|Click an object to see its data|Clique em um objeto para ver seus dados|Cliquez sur un objet pour voir ses données
Distancias sobre la escena|Distances over the scene|Distâncias sobre a cena|Distances sur la scène
Corta la escena con una línea dibujada en el mapa|Cuts the scene along a line drawn on the map|Corta a cena com uma linha desenhada no mapa|Coupe la scène selon une ligne tracée sur la carte
Cambia el lugar o el terreno de esta escena|Changes the place or the terrain of this scene|Muda o lugar ou o terreno desta cena|Change le lieu ou le terrain de cette scène
Abre otra escena en su pestaña|Opens another scene in its own tab|Abre outra cena em sua aba|Ouvre une autre scène dans son onglet
Guarda el proyecto con sus mapas, layouts y escenas|Saves the project with its maps, layouts and scenes|Salva o projeto com seus mapas, layouts e cenas|Enregistre le projet avec ses cartes, mises en page et scènes
Mirar desde|Look from|Olhar de|Regarder depuis
Efectos|Effects|Efeitos|Effets
Sombras|Shadows|Sombras|Ombres
El sol proyecta la sombra del relieve y los edificios|The sun casts the shadows of relief and buildings|O sol projeta a sombra do relevo e dos edifícios|Le soleil projette l'ombre du relief et des bâtiments
Profundidad|Depth|Profundidade|Profondeur
Oscurece las esquinas y los valles|Darkens corners and valleys|Escurece os cantos e os vales|Assombrit les coins et les vallées
Contornos|Outlines|Contornos|Contours
Remarca los bordes del relieve|Emphasizes the edges of the relief|Realça as bordas do relevo|Souligne les arêtes du relief
Fondo|Background|Fundo|Fond
Enlazar con el mapa|Link to the map|Vincular ao mapa|Lier à la carte
Ventanas|Windows|Janelas|Fenêtres
Contenido|Contents|Conteúdo|Contenu
Altura, forma y color de cada capa|Height, shape and color of each layer|Altura, forma e cor de cada camada|Hauteur, forme et couleur de chaque couche
Exageración vertical|Vertical exaggeration|Exagero vertical|Exagération verticale
Suelo|Ground|Solo|Sol
Cambiar terreno|Change terrain|Mudar terreno|Changer le terrain
Usa otro modelo de elevación u otra zona|Use another elevation model or another area|Use outro modelo de elevação ou outra área|Utilisez un autre modèle d'élévation ou une autre zone
Convierte el relieve en una maqueta de capas apiladas|Turns the relief into a stacked-layer model|Transforma o relevo em uma maquete de camadas empilhadas|Transforme le relief en maquette à couches empilées
Curvas de nivel gruesas a su altura|Thick contour lines at their elevation|Curvas de nível grossas em sua altitude|Courbes de niveau épaisses à leur altitude
Capa 3D|3D layer|Camada 3D|Couche 3D
Dónde se apoyan las entidades|What the features rest on|Onde as feições se apoiam|Sur quoi reposent les entités
Cómo se levanta la capa|How the layer is raised|Como a camada se levanta|Comment la couche s'élève
El campo que da la altura|The field that gives the height|O campo que dá a altura|Le champ qui donne la hauteur
Dibujo|Drawing|Desenho|Dessin
Todas las opciones de la capa|All the layer options|Todas as opções da camada|Toutes les options de la couche
Compartir|Share|Compartilhar|Partager
Página web|Web page|Página web|Page web
Se gira con el dedo y abre sin Internet|Rotates with a finger and opens without Internet|Gira com o dedo e abre sem Internet|Se tourne au doigt et s'ouvre sans Internet
También abre en el Visor 3D de Windows|Also opens in Windows 3D Viewer|Também abre no Visualizador 3D do Windows|S'ouvre aussi dans la Visionneuse 3D de Windows
Impresora 3D (STL)|3D printer (STL)|Impressora 3D (STL)|Imprimante 3D (STL)
Un sólido cerrado, listo para imprimir|A closed solid, ready to print|Um sólido fechado, pronto para imprimir|Un solide fermé, prêt à imprimer
Presentar|Present|Apresentar|Présenter
Imagen|Image|Imagem|Image
Guarda lo que se ve|Saves what you see|Salva o que se vê|Enregistre ce qui est affiché
Animación|Animation|Animação|Animation
Recorrido de la cámara por fotogramas|Camera path by keyframes|Percurso da câmera por quadros|Parcours de caméra par images clés
Marcador|Bookmark|Marcador|Signet
Marcadores|Bookmarks|Marcadores|Signets
Nombre de esta vista:|Name of this view:|Nome desta vista:|Nom de cette vue :
Vista %d|View %d|Vista %d|Vue %d
Guardar esta vista…|Save this view…|Salvar esta vista…|Enregistrer cette vue…
Guarda la posición de la cámara para volver a ella|Saves the camera position so you can return to it|Salva a posição da câmera para voltar a ela|Enregistre la position de la caméra pour y revenir
Dibujar el corte en el mapa|Draw the cut on the map|Desenhar o corte no mapa|Tracer la coupe sur la carte
Quitar el corte|Remove the cut|Remover o corte|Retirer la coupe
Distancia de la cámara. Elige o escribe otra.|Camera distance. Pick or type another.|Distância da câmera. Escolha ou escreva outra.|Distance de la caméra. Choisissez-en ou saisissez-en une autre.
Mostrar u ocultar el Contenido|Show or hide Contents|Mostrar ou ocultar o Conteúdo|Afficher ou masquer le Contenu
Automático (tu MDE o Copernicus de 30 m)|Automatic (your DEM or 30 m Copernicus)|Automático (seu MDE ou Copernicus de 30 m)|Automatique (votre MNT ou Copernicus 30 m)
Escribe un lugar o usa lo que se ve en el mapa.|Type a place or use what the map shows.|Escreva um lugar ou use o que se vê no mapa.|Saisissez un lieu ou utilisez ce que montre la carte.
El mapa sigue a la escena|The map follows the scene|O mapa segue a cena|La carte suit la scène
La escena sigue al mapa|The scene follows the map|A cena segue o mapa|La scène suit la carte
Ver mi cámara en el mapa|Show my camera on the map|Ver minha câmera no mapa|Voir ma caméra sur la carte
Navegador|Navigator|Navegador|Navigateur
En su ventana|In its own window|Em sua janela|Dans sa fenêtre
Altura para todas las entidades:|Height for all features:|Altura para todas as feições:|Hauteur pour toutes les entités :
Seleccionadas: %d|Selected: %d|Selecionadas: %d|Sélectionnées : %d
Sólo el relieve|Relief only|Só o relevo|Relief seul
La misma altura para todas…|Same height for all…|A mesma altura para todas…|Même hauteur pour toutes…
Un solo color…|A single color…|Uma só cor…|Une seule couleur…
Buscar capa|Search layer|Buscar camada|Chercher une couche
Orden de dibujo|Drawing order|Ordem de desenho|Ordre de dessin
Capas 2D|2D layers|Camadas 2D|Couches 2D
Superficies de elevación|Elevation surfaces|Superfícies de elevação|Surfaces d'élévation
Propiedades|Properties|Propriedades|Propriétés
Simbología 3D|3D symbology|Simbologia 3D|Symbologie 3D
Tabla de atributos|Attribute table|Tabela de atributos|Table attributaire
Cambiar la zona o el terreno…|Change the area or the terrain…|Mudar a área ou o terreno…|Changer la zone ou le terrain…
Pasar a Capas 2D|Move to 2D layers|Passar para Camadas 2D|Passer dans Couches 2D
Pasar a Capas 3D|Move to 3D layers|Passar para Camadas 3D|Passer dans Couches 3D
Ver la escena completa|See the whole scene|Ver a cena completa|Voir toute la scène
Ver desde arriba|See from above|Ver de cima|Voir d'en haut
Arrastra para girar. Un clic en la flecha pone el norte arriba.|Drag to rotate. Click the arrow to put north up.|Arraste para girar. Um clique na seta põe o norte para cima.|Glissez pour tourner. Un clic sur la flèche remet le nord en haut.
Arrastra para inclinar y girar|Drag to tilt and rotate|Arraste para inclinar e girar|Glissez pour incliner et tourner
Mostrar la cinta|Show the ribbon|Mostrar a faixa|Afficher le ruban
Ocultar la cinta|Hide the ribbon|Ocultar a faixa|Masquer le ruban
Enciende en el Contenido una capa de puntos, líneas o polígonos para levantarla.|Turn on a point, line or polygon layer in Contents to raise it.|Ative no Conteúdo uma camada de pontos, linhas ou polígonos para levantá-la.|Activez dans le Contenu une couche de points, lignes ou polygones pour l'élever.
Imagen de satélite|Satellite image|Imagem de satélite|Image satellite
Copernicus de 30 m|30 m Copernicus|Copernicus de 30 m|Copernicus 30 m
Owen está ocupado con otra tarea. Espera a que termine y vuelve a intentarlo.|Owen is busy with another task. Wait for it to finish and try again.|O Owen está ocupado com outra tarefa. Espere terminar e tente de novo.|Owen est occupé par une autre tâche. Attendez qu'elle se termine et réessayez.
Lo detuviste.|You stopped it.|Você parou.|Vous l'avez arrêté.
«%s» no está en la zona de esta escena.|“%s” is not in the area of this scene.|«%s» não está na área desta cena.|« %s » n'est pas dans la zone de cette scène.
Mostrar u ocultar los mapas, layouts y escenas del proyecto|Show or hide the project's maps, layouts and scenes|Mostrar ou ocultar os mapas, layouts e cenas do projeto|Afficher ou masquer les cartes, mises en page et scènes du projet
Preparo el terreno…|Preparing the terrain…|Preparando o terreno…|Je prépare le terrain…""".split("\n")]

if __name__ == "__main__":
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", "resources", "i18n")
    assert all(len(row) == 4 for row in T), [r for r in T if len(r) != 4]
    known = {}
    for name in os.listdir(here):
        if name.startswith("en") and "v276_" not in name:
            with open(os.path.join(here, name), encoding="utf-8") as fh:
                known.update(json.load(fh))
    for k, lang in enumerate(("en", "pt", "fr"), 1):
        with open(os.path.join(here, lang + ".v276_escena.json"), "w", encoding="utf-8") as fh:
            json.dump({row[0]: row[k] for row in T if row[0] not in known}, fh, ensure_ascii=False, indent=1, sort_keys=True)
