"""Textos de la sección Datos y conexiones."""
T = [tuple(row.split("|")) for row in """Datos y conexiones|Data and connections|Dados e conexões|Données et connexions
Excel y CSV|Excel and CSV|Excel e CSV|Excel et CSV
Exportar|Export|Exportar|Exporter
Exportar capa|Export layer|Exportar camada|Exporter la couche
Elegir archivo|Choose file|Escolher arquivo|Choisir un fichier
Elegir conexión…|Choose a connection…|Escolher conexão…|Choisir une connexion…
Usa una conexión guardada en QGIS. Tus claves se gestionan allí.|Use a saved QGIS connection. QGIS manages your credentials.|Use uma conexão salva no QGIS. O QGIS gerencia suas credenciais.|Utilisez une connexion enregistrée dans QGIS. QGIS gère vos identifiants.
Conectar|Connect|Conectar|Se connecter
Nueva conexión en QGIS|New connection in QGIS|Nova conexão no QGIS|Nouvelle connexion QGIS
Actualizar|Refresh|Atualizar|Actualiser
Esquema|Schema|Esquema|Schéma
Tabla o vista|Table or view|Tabela ou vista|Table ou vue
Añadir tabla al mapa|Add table to map|Adicionar tabela ao mapa|Ajouter la table à la carte
Guardar una capa en PostGIS|Save a layer to PostGIS|Salvar camada no PostGIS|Enregistrer une couche dans PostGIS
Capa|Layer|Camada|Couche
Tabla nueva|New table|Nova tabela|Nouvelle table
Revisar antes de importar|Review before importing|Revisar antes de importar|Vérifier avant importation
Crear tabla en PostGIS|Create PostGIS table|Criar tabela no PostGIS|Créer la table PostGIS
Abrir pgAdmin|Open pgAdmin|Abrir pgAdmin|Ouvrir pgAdmin
Ir a PostGIS|Go to PostGIS|Ir ao PostGIS|Accéder à PostGIS
Abrir Excel|Open Excel|Abrir Excel|Ouvrir Excel
Hoja|Sheet|Planilha|Feuille
Excel, CSV o LibreOffice|Excel, CSV or LibreOffice|Excel, CSV ou LibreOffice|Excel, CSV ou LibreOffice
X · Longitud|X · Longitude|X · Longitude|X · Longitude
Y · Latitud|Y · Latitude|Y · Latitude|Y · Latitude
SRC|CRS|SRC|SCR
Sistema de coordenadas|Coordinate system|Sistema de coordenadas|Système de coordonnées
Añadir como tabla|Add as table|Adicionar como tabela|Ajouter comme table
Crear puntos|Create points|Criar pontos|Créer des points
Vista previa local|Local preview|Prévia local|Aperçu local
Hasta 6 filas y 30 columnas|Up to 6 rows and 30 columns|Até 6 linhas e 30 colunas|6 lignes et 30 colonnes maximum
Formato|Format|Formato|Format
Sólo la selección|Selected features only|Somente a seleção|Sélection uniquement
Guardar copia…|Save a copy…|Salvar uma cópia…|Enregistrer une copie…
Crea una copia sin reemplazar archivos existentes. Para conservar la geometría usa GeoPackage.|Save a new file. Choose GeoPackage to keep geometries.|Crie um novo arquivo. Use GeoPackage para preservar a geometria.|Créez un fichier. Choisissez GeoPackage pour conserver les géométries.
Crea una conexión en QGIS y pulsa Actualizar.|Create a QGIS connection and click Refresh.|Crie uma conexão no QGIS e clique em Atualizar.|Créez une connexion QGIS puis cliquez sur Actualiser.
Tablas disponibles en el esquema|Tables in this schema|Tabelas neste esquema|Tables dans ce schéma
Conecta y elige una tabla de la lista.|Connect and choose a listed table.|Conecte e escolha uma tabela da lista.|Connectez-vous et choisissez une table.
Conecta y elige una capa del proyecto.|Connect and choose a project layer.|Conecte e escolha uma camada do projeto.|Connectez-vous et choisissez une couche du projet.
Esa tabla ya existe. Escribe un nombre nuevo.|Table already exists. Enter a new name.|A tabela já existe. Escolha outro nome.|Cette table existe déjà. Choisissez un autre nom.
Se copiará la capa completa. La tabla quedará en la base de datos.|The entire layer will be copied. The table will remain in the database.|A camada inteira será copiada. A tabela ficará no banco de dados.|La couche entière sera copiée. La table restera dans la base.
Administra PostgreSQL en pgAdmin. Owen no le envía tu contraseña ni ejecuta SQL al abrirlo.|Manage PostgreSQL in pgAdmin. Owen opens it without sending your password or running SQL.|Administre o PostgreSQL no pgAdmin. Owen abre o aplicativo sem enviar senhas nem executar SQL.|Gérez PostgreSQL dans pgAdmin. Owen le lance sans transmettre de mot de passe ni exécuter de SQL.
Para trabajar con una tabla en el mapa, guarda la conexión en QGIS y elige su esquema.|To map a table, save the connection in QGIS and select its schema.|Para mapear uma tabela, salve a conexão no QGIS e escolha o esquema.|Pour afficher une table, enregistrez la connexion dans QGIS et choisissez son schéma.
No se encontró la aplicación. Puedes seguir trabajando aquí con tus datos.|Application unavailable. You can still use your data here.|Aplicativo indisponível. Você pode usar seus dados aqui.|Application indisponible. Vous pouvez utiliser vos données ici.
Capa añadida al proyecto.|Layer added to project.|Camada adicionada ao projeto.|Couche ajoutée au projet.
Elige un archivo primero.|Select a file first.|Escolha um arquivo primeiro.|Choisissez un fichier.
Revisa la conexión, los permisos y el nombre de la tabla en QGIS.|Check the connection, permissions and table name in QGIS.|Verifique a conexão, as permissões e o nome da tabela no QGIS.|Vérifiez la connexion, les droits et le nom de table dans QGIS.
No se pudo completar la operación. Revisa el origen y los permisos.|Operation failed. Check the source and permissions.|Falha na operação. Verifique a origem e as permissões.|Échec de l’opération. Vérifiez la source et les droits.
Elige dos columnas distintas para X e Y.|Choose different X and Y columns.|Escolha colunas diferentes para X e Y.|Choisissez deux colonnes distinctes pour X et Y.
Termina o cancela el plan del chat antes de continuar.|Finish or cancel the chat plan first.|Conclua ou cancele o plano do chat primeiro.|Terminez ou annulez d’abord le plan du chat.
Elige un archivo compatible guardado en el equipo.|Choose a supported local file.|Escolha um arquivo local compatível.|Choisissez un fichier local compatible.
No encontré hojas ni capas compatibles en el archivo.|No supported sheets or layers found.|Sem planilhas ou camadas compatíveis.|Aucune feuille ou couche compatible.
Elige una capa vectorial del proyecto.|Choose a project vector layer.|Escolha uma camada vetorial do projeto.|Choisissez une couche vectorielle du projet.
Selecciona entidades antes de exportar.|Select features before exporting.|Selecione feições antes de exportar.|Sélectionnez des entités avant l’export.
Elige el sistema de coordenadas de la tabla.|Select the table coordinate system.|Escolha o sistema de coordenadas da tabela.|Choisissez le système de coordonnées de la table.
Esta capa ya está en el proyecto.|The layer is already in the project.|A camada já está no projeto.|La couche est déjà dans le projet.
No se pudo abrir la capa.|Could not open layer.|Não foi possível abrir a camada.|Impossible d’ouvrir la couche.
Pon nombres de columna distintos en la primera fila.|Provide unique column names in the first row.|Use nomes distintos na primeira linha.|Indiquez des noms de colonnes distincts à la première ligne.
Usa letras minúsculas, números y guiones bajos. Empieza con una letra.|Use lowercase letters, digits and underscores. Start with a letter.|Use minúsculas, números e sublinhados. Comece com uma letra.|Utilisez des minuscules, chiffres et tirets bas. Commencez par une lettre.
Revisar unión|Review join|Verificar união|Vérifier la jointure
Capa de destino|Target layer|Camada de destino|Couche cible
Clave de la capa|Layer key|Chave da camada|Clé de la couche
Tabla de origen|Source table|Tabela de origem|Table source
Clave de la tabla|Table key|Chave da tabela|Clé de la table
Comparar claves|Compare keys|Comparar chaves|Comparer les clés
Unir en el proyecto|Join in project|Unir no projeto|Joindre au projet
Con geometría|Spatial|Com geometria|Avec géométrie
Tabla|Table|Tabela|Table
La tabla ya está unida a esta capa.|The table is already joined to this layer.|A tabela já está unida à camada.|Cette table est déjà jointe à la couche.
¿Qué debo revisar en mi proyecto?|What should I check in my project?|O que devo verificar no projeto?|Que vérifier dans mon projet ?
Elige dos capas cargadas y sus claves. La revisión utiliza todas las filas.|Choose two loaded layers and their keys. All rows are checked.|Escolha duas camadas e suas chaves. Todas as linhas serão verificadas.|Choisissez deux couches et leurs clés. Toutes les lignes sont vérifiées.""".splitlines()]
