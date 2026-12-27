"""Respuestas curadas a preguntas conceptuales de las clases (hidrología, percepción remota, SRC, análisis
espacial). Se reconocen por palabras clave en los cuatro idiomas y se contestan al instante, sin modelo.
El texto en español es la clave; las traducciones entran al catálogo de i18n línea por línea."""

import re

from .text import normalize

_Q = re.compile(r"[?¿]|^(?:que|por que|porque|como|cual|cuales|cuando|para que|what|why|how|which|o que|qual|quais|"
                r"por que|pourquoi|quel|quelle|quels|quelles|qu ?est|comment|explica|explicame|explain|explique)\b")

CONCEPTS = [
    # ---- conceptos básicos de cartografía (pedidos en la prueba como usuario real, 18-dic: el modelo los
    # contestaba mal, p. ej. «Lambert es equidistante»). Sólo en español: en otros idiomas contesta el modelo.
    {"id": "lambert",
     "keys": [r"lambert", r"\b(?:que es|que son|que significa\w*|explica\w*|diferencias?|para que sirve\w*|en que consiste|como funciona|definicion|define|caracteristicas)\b"],
     "es": ["**Proyección cónica conforme de Lambert (LCC)**",
            "Es una proyección **cónica** y **conforme**: conserva los ángulos y la forma de áreas pequeñas, pero "
            "deforma las áreas y las distancias conforme te alejas de los paralelos de referencia.",
            "Se proyecta sobre un cono que corta la Tierra en **dos paralelos estándar**; sobre ellos la escala es "
            "exacta, entre ellos queda un poco reducida y fuera de ellos aumenta. Los meridianos son rectas que "
            "convergen hacia el polo y los paralelos son arcos de círculo.",
            "Sirve para territorios más anchos de este a oeste que de norte a sur y en latitudes medias. INEGI la "
            "usa para todo México: **EPSG:6372** (ITRF2008, paralelos estándar 17.5° N y 29.5° N, meridiano central "
            "102° O). También se usa en cartas aeronáuticas.",
            "Si necesitas medir áreas de todo el país, usa una proyección equivalente (Albers, como la de uso del "
            "suelo de INEGI); para trabajo local de detalle, UTM."]},
    {"id": "datum",
     "keys": [r"\bdatum|\bdatums\b|\bdatos geodesicos\b", r"\b(?:que es|que son|que significa\w*|explica\w*|diferencias?|para que sirve\w*|en que consiste|como funciona|definicion|define|caracteristicas)\b"],
     "es": ["**Datum**",
            "Un datum geodésico es el modelo de referencia con el que se dan las coordenadas: un **elipsoide** (la "
            "forma y tamaño de la Tierra, p. ej. GRS80 o WGS84) y su **posición y orientación** respecto a la Tierra "
            "real (cómo está anclado).",
            "La misma latitud y longitud cae en lugares distintos según el datum: entre NAD27 y ITRF2008 hay en "
            "México diferencias de hasta ~200 m; entre WGS84 e ITRF2008, de centímetros a pocos metros.",
            "En México el oficial es **ITRF2008 época 2010.0** (antes ITRF92); las cartas viejas de INEGI y del SGM "
            "pueden venir en NAD27. En QGIS el datum va dentro del SRC (p. ej. EPSG:6372 = ITRF2008 + Lambert).",
            "Si dos capas no empalman por algunos metros o cientos de metros, revisa que el SRC (y su datum) de cada "
            "una esté bien asignado antes de reproyectar."]},
    {"id": "raster_vector",
     "keys": [r"raster|raster", r"vector\w*", r"\b(?:que es|que son|que significa\w*|explica\w*|diferencias?|para que sirve\w*|en que consiste|como funciona|definicion|define|caracteristicas)\b"],
     "es": ["**Ráster y vectorial**",
            "**Vectorial**: representa objetos discretos con geometrías (puntos, líneas, polígonos) y una tabla de "
            "atributos. Ej.: localidades, carreteras, municipios, curvas de nivel. Bordes nítidos, ocupa poco, buena "
            "para medir, consultar y hacer topología.",
            "**Ráster**: una malla de celdas (píxeles) del mismo tamaño, cada una con un valor. Ej.: MDE, imágenes "
            "de satélite, pendiente, temperatura. Ideal para fenómenos continuos y álgebra de mapas; su detalle lo "
            "fija la resolución (15 m, 30 m…).",
            "Se convierten entre sí: vector → ráster (rasterizar) y ráster → vector (poligonizar, curvas de nivel). "
            "Elige según el fenómeno: límites y objetos → vectorial; superficies continuas → ráster."]},
    {"id": "utm",
     "keys": [r"\butm\b|transversa de mercator|mercator transversa", r"\b(?:que es|que son|que significa\w*|explica\w*|diferencias?|para que sirve\w*|en que consiste|como funciona|definicion|define|caracteristicas)\b"],
     "es": ["**UTM (Universal Transversa de Mercator)**",
            "Divide la Tierra en **60 zonas de 6° de longitud**; cada una usa su propia proyección transversa de "
            "Mercator (conforme), con coordenadas en **metros** (este y norte). México ocupa las zonas 11 a 16.",
            "Dentro de su zona la deformación es pequeña (factor de escala 0.9996 en el meridiano central), por eso "
            "sirve para medir distancias y áreas a escala local o regional.",
            "No la uses para un área que cruza varias zonas (todo México o un estado grande): la deformación crece "
            "fuera de la zona. Para eso INEGI usa Lambert (EPSG:6372).",
            "En QGIS: WGS84 / UTM 14N = EPSG:32614; con datum ITRF2008 de INEGI, zona 14N = EPSG:6369 (13N = 6368)."]},
    {"id": "escala",
     "keys": [r"\bescala (?:grafica|numerica|de (?:un|el|los) mapas?|cartografica|grande|pequena|chica)\b|\bque es (?:la )?escala\b|"
              r"\bescala\b.*\b(?:grande|pequena|chica)\b", r"\b(?:que es|que son|que significa\w*|explica\w*|diferencias?|para que sirve\w*|en que consiste|como funciona|definicion|define|caracteristicas)\b"],
     "es": ["**Escala**",
            "Es la relación entre una distancia en el mapa y la real. **1:50 000** significa que 1 cm del mapa son "
            "50 000 cm (500 m) en el terreno.",
            "**Escala grande** = denominador chico (1:10 000, 1:50 000): área pequeña con mucho detalle. **Escala "
            "pequeña** = denominador grande (1:1 000 000): área grande con poco detalle.",
            "La **escala numérica** (1:50 000) deja de ser cierta si amplías o reduces el mapa impreso; la **escala "
            "gráfica** (barra) sí cambia junto con el dibujo, por eso conviene poner las dos.",
            "La escala también decide la generalización: a 1:250 000 no caben los mismos detalles que a 1:50 000."]},
    {"id": "densidad_drenaje",
     "keys": [r"densidad de drenaje|drainage density|densidade de drenagem|densite de drainage"],
     "es": ["**Densidad de drenaje alta**",
            "La densidad de drenaje es la longitud total de los cauces entre el área de la cuenca (Dd = ΣL / A, en "
            "km/km²). Un valor alto significa que la cuenca está muy disectada: hay muchos cauces por unidad de "
            "superficie.",
            "Suele indicar materiales poco permeables (arcillas, lutitas, rocas impermeables), pendientes fuertes, "
            "poca cobertura vegetal o clima con lluvias intensas: el agua escurre en superficie en lugar de "
            "infiltrarse.",
            "Consecuencias: respuesta hidrológica rápida (crecidas súbitas y picos altos), más erosión y aporte de "
            "sedimentos. Una densidad baja sugiere suelos permeables, vegetación densa o relieve suave.",
            "Ojo: el valor depende de la escala y de cómo se extrajo la red (umbral de acumulación o carta "
            "1:50 000): compara cuencas solo con la misma fuente."],
     "en": ["**High drainage density**",
            "Drainage density is the total length of channels divided by the basin area (Dd = ΣL / A, in km/km²). A "
            "high value means the basin is highly dissected: there are many channels per unit of area.",
            "It usually indicates low-permeability materials (clays, shales, impermeable rocks), steep slopes, sparse "
            "vegetation cover or a climate with intense rainfall: water runs off on the surface instead of "
            "infiltrating.",
            "Consequences: a fast hydrological response (flash floods and high peaks), more erosion and sediment "
            "yield. A low density suggests permeable soils, dense vegetation or gentle relief.",
            "Note: the value depends on the scale and on how the network was extracted (accumulation threshold or "
            "1:50,000 map): compare basins only with the same source."],
     "pt": ["**Densidade de drenagem alta**",
            "A densidade de drenagem é o comprimento total dos canais dividido pela área da bacia (Dd = ΣL / A, em "
            "km/km²). Um valor alto significa que a bacia está muito dissecada: há muitos canais por unidade de "
            "área.",
            "Costuma indicar materiais pouco permeáveis (argilas, folhelhos, rochas impermeáveis), declives "
            "fortes, pouca cobertura vegetal ou clima com chuvas intensas: a água escoa na superfície em vez de "
            "infiltrar.",
            "Consequências: resposta hidrológica rápida (cheias súbitas e picos altos), mais erosão e produção de "
            "sedimentos. Uma densidade baixa sugere solos permeáveis, vegetação densa ou relevo suave.",
            "Atenção: o valor depende da escala e de como a rede foi extraída (limiar de acumulação ou carta "
            "1:50 000): compare bacias apenas com a mesma fonte."],
     "fr": ["**Densité de drainage élevée**",
            "La densité de drainage est la longueur totale des cours d'eau divisée par la surface du bassin "
            "(Dd = ΣL / A, en km/km²). Une valeur élevée signifie que le bassin est très disséqué : il y a beaucoup "
            "de chenaux par unité de surface.",
            "Elle indique en général des matériaux peu perméables (argiles, schistes, roches imperméables), des "
            "pentes fortes, un faible couvert végétal ou un climat à pluies intenses : l'eau ruisselle en surface au "
            "lieu de s'infiltrer.",
            "Conséquences : une réponse hydrologique rapide (crues soudaines et pics élevés), plus d'érosion et "
            "d'apport de sédiments. Une densité faible suggère des sols perméables, une végétation dense ou un "
            "relief doux.",
            "Attention : la valeur dépend de l'échelle et de la façon dont le réseau a été extrait (seuil "
            "d'accumulation ou carte au 1:50 000) : ne comparez des bassins qu'avec la même source."]},
    {"id": "pendiente_remocion",
     "keys": [r"pendiente|slope|declive|declividade|pente", r"remocion|deslizamient|movimientos? (?:en masa|de "
              r"ladera)|mass movement|landslide|movimentos? de massa|escorregamento|deslizamento|mouvements? de "
              r"terrain|glissement"],
     "es": ["**Pendiente y remoción en masa**",
            "La pendiente es el factor detonante más directo: al aumentar el ángulo crece la componente del peso que "
            "empuja el material ladera abajo frente a la resistencia (fricción y cohesión). Por eso la "
            "susceptibilidad sube con la pendiente.",
            "No es lineal: en pendientes muy suaves (< 5°) casi no hay deslizamientos; entre unos 15° y 35–40° está "
            "la mayor susceptibilidad en suelos y rocas alteradas; en escarpes muy fuertes suele quedar roca sana y "
            "dominan las caídas de rocas más que los deslizamientos.",
            "La pendiente sola no basta: la litología y su grado de alteración, el agua (lluvia, saturación), la "
            "vegetación, la orientación y los cortes de caminos modifican mucho el resultado. Por eso se combina con "
            "esos factores en un análisis multicriterio y se valida con un inventario de deslizamientos."],
     "en": ["**Slope and mass movements**",
            "Slope is the most direct trigger factor: as the angle increases, the component of weight pushing "
            "material downslope grows against the resistance (friction and cohesion). That is why susceptibility "
            "rises with slope.",
            "It is not linear: on very gentle slopes (< 5°) there are almost no landslides; between about 15° and "
            "35–40° susceptibility is highest in soils and weathered rock; on very steep cliffs sound rock usually "
            "remains and rockfalls dominate rather than landslides.",
            "Slope alone is not enough: lithology and its weathering, water (rain, saturation), vegetation, aspect "
            "and road cuts change the result a lot. That is why it is combined with those factors in a multicriteria "
            "analysis and validated with a landslide inventory."],
     "pt": ["**Declividade e movimentos de massa**",
            "A declividade é o fator deflagrador mais direto: ao aumentar o ângulo cresce a componente do peso que "
            "empurra o material encosta abaixo frente à resistência (atrito e coesão). Por isso a suscetibilidade "
            "aumenta com a declividade.",
            "Não é linear: em declives muito suaves (< 5°) quase não há escorregamentos; entre cerca de 15° e "
            "35–40° está a maior suscetibilidade em solos e rochas alteradas; em escarpas muito íngremes costuma "
            "restar rocha sã e predominam as quedas de blocos mais que os escorregamentos.",
            "A declividade sozinha não basta: a litologia e seu grau de alteração, a água (chuva, saturação), a "
            "vegetação, a orientação e os cortes de estradas mudam muito o resultado. Por isso é combinada com esses "
            "fatores numa análise multicritério e validada com um inventário de escorregamentos."],
     "fr": ["**Pente et mouvements de terrain**",
            "La pente est le facteur déclenchant le plus direct : quand l'angle augmente, la composante du poids qui "
            "pousse le matériau vers le bas croît face à la résistance (frottement et cohésion). C'est pourquoi la "
            "susceptibilité augmente avec la pente.",
            "Ce n'est pas linéaire : sur des pentes très douces (< 5°) il n'y a presque pas de glissements ; entre "
            "environ 15° et 35–40° la susceptibilité est maximale dans les sols et roches altérées ; sur des "
            "escarpements très raides il reste souvent de la roche saine et les chutes de blocs dominent plutôt que "
            "les glissements.",
            "La pente seule ne suffit pas : la lithologie et son altération, l'eau (pluie, saturation), la "
            "végétation, l'orientation et les talus de routes modifient beaucoup le résultat. C'est pourquoi on la "
            "combine avec ces facteurs dans une analyse multicritère et on la valide avec un inventaire de "
            "glissements."]},
    {"id": "ndvi_ndwi",
     "keys": [r"ndvi", r"ndwi"],
     "es": ["**NDVI frente a NDWI**",
            "NDVI = (NIR − Rojo) / (NIR + Rojo). Mide el vigor de la vegetación: la clorofila absorbe el rojo y la "
            "estructura de las hojas refleja mucho el infrarrojo cercano. Va de −1 a 1; > 0.5 suele ser vegetación "
            "densa, 0.2–0.5 escasa o cultivos, cerca de 0 suelo o zonas urbanas y < 0 agua o nubes.",
            "NDWI (McFeeters) = (Verde − NIR) / (Verde + NIR). Resalta el agua superficial: el agua refleja algo de "
            "verde y casi nada de infrarrojo. Valores > 0 suelen ser agua. Existe otro NDWI (Gao) = (NIR − SWIR) / "
            "(NIR + SWIR) que mide humedad de la vegetación (hoy suele llamarse NDMI), y el MNDWI usa SWIR en lugar "
            "de NIR para separar mejor el agua de lo urbano.",
            "En resumen: NDVI para vegetación (cobertura, deforestación, sequía) y NDWI/MNDWI para cuerpos de agua "
            "e inundaciones. Siempre di cuál fórmula usaste y con qué bandas (Landsat 8/9: verde B3, rojo B4, NIR "
            "B5, SWIR1 B6)."],
     "en": ["**NDVI versus NDWI**",
            "NDVI = (NIR − Red) / (NIR + Red). It measures vegetation vigour: chlorophyll absorbs red and leaf "
            "structure strongly reflects near infrared. It ranges from −1 to 1; > 0.5 is usually dense vegetation, "
            "0.2–0.5 sparse vegetation or crops, near 0 soil or urban areas and < 0 water or clouds.",
            "NDWI (McFeeters) = (Green − NIR) / (Green + NIR). It highlights surface water: water reflects some green "
            "and almost no infrared. Values > 0 are usually water. There is another NDWI (Gao) = (NIR − SWIR) / "
            "(NIR + SWIR) that measures vegetation moisture (today often called NDMI), and MNDWI uses SWIR instead "
            "of NIR to better separate water from urban areas.",
            "In short: NDVI for vegetation (cover, deforestation, drought) and NDWI/MNDWI for water bodies and "
            "floods. Always state which formula you used and with which bands (Landsat 8/9: green B3, red B4, NIR "
            "B5, SWIR1 B6)."],
     "pt": ["**NDVI versus NDWI**",
            "NDVI = (NIR − Vermelho) / (NIR + Vermelho). Mede o vigor da vegetação: a clorofila absorve o vermelho e "
            "a estrutura das folhas reflete muito o infravermelho próximo. Vai de −1 a 1; > 0,5 costuma ser "
            "vegetação densa, 0,2–0,5 vegetação rala ou cultivos, perto de 0 solo ou áreas urbanas e < 0 água ou "
            "nuvens.",
            "NDWI (McFeeters) = (Verde − NIR) / (Verde + NIR). Realça a água superficial: a água reflete um pouco de "
            "verde e quase nada de infravermelho. Valores > 0 costumam ser água. Existe outro NDWI (Gao) = (NIR − "
            "SWIR) / (NIR + SWIR) que mede a umidade da vegetação (hoje chamado NDMI), e o MNDWI usa SWIR em vez de "
            "NIR para separar melhor a água das áreas urbanas.",
            "Em resumo: NDVI para vegetação (cobertura, desmatamento, seca) e NDWI/MNDWI para corpos d'água e "
            "inundações. Diga sempre qual fórmula usou e com quais bandas (Landsat 8/9: verde B3, vermelho B4, NIR "
            "B5, SWIR1 B6)."],
     "fr": ["**NDVI ou NDWI**",
            "NDVI = (PIR − Rouge) / (PIR + Rouge). Il mesure la vigueur de la végétation : la chlorophylle absorbe "
            "le rouge et la structure des feuilles réfléchit fortement le proche infrarouge. Il va de −1 à 1 ; > 0,5 "
            "est en général une végétation dense, 0,2–0,5 une végétation clairsemée ou des cultures, près de 0 du "
            "sol ou des zones urbaines et < 0 de l'eau ou des nuages.",
            "NDWI (McFeeters) = (Vert − PIR) / (Vert + PIR). Il fait ressortir l'eau de surface : l'eau réfléchit un "
            "peu de vert et presque pas d'infrarouge. Les valeurs > 0 sont en général de l'eau. Il existe un autre "
            "NDWI (Gao) = (PIR − SWIR) / (PIR + SWIR) qui mesure l'humidité de la végétation (souvent appelé NDMI), "
            "et le MNDWI utilise le SWIR au lieu du PIR pour mieux séparer l'eau des zones urbaines.",
            "En résumé : le NDVI pour la végétation (couvert, déforestation, sécheresse) et le NDWI/MNDWI pour les "
            "plans d'eau et les inondations. Indiquez toujours la formule utilisée et les bandes (Landsat 8/9 : vert "
            "B3, rouge B4, PIR B5, SWIR1 B6)."]},
    {"id": "src_proyectado",
     "keys": [r"proyectad|projected|projetad|projet[eé]", r"superficie|area|surface|calcul|medir|mesur|medida"],
     "es": ["**SRC proyectado para calcular superficies**",
            "En un SRC geográfico (latitud/longitud, como EPSG:4326) las coordenadas están en grados, y un grado "
            "no mide lo mismo en todas partes: un grado de longitud vale ~111 km en el ecuador y cada vez menos "
            "hacia los polos. Un área calculada en «grados cuadrados» no tiene sentido físico.",
            "Un SRC proyectado (UTM, Lambert de INEGI EPSG:6372…) usa metros sobre un plano, así que las áreas y "
            "distancias salen en m² o km². Aun así toda proyección deforma algo: UTM conserva formas (conforme) y "
            "su error de área crece lejos del meridiano central de la zona; para áreas exactas en regiones grandes "
            "conviene una proyección de igual área (Albers, Lambert acimutal) o medir sobre el elipsoide.",
            "En QGIS: reproyecta la capa (o usa $area con el elipsoide del proyecto, que mide sobre el elipsoide) "
            "y no mezcles zonas UTM distintas en un mismo cálculo."],
     "en": ["**Projected CRS for computing areas**",
            "In a geographic CRS (latitude/longitude, such as EPSG:4326) coordinates are in degrees, and a degree "
            "does not measure the same everywhere: a degree of longitude is ~111 km at the equator and less and less "
            "towards the poles. An area computed in «square degrees» has no physical meaning.",
            "A projected CRS (UTM, INEGI Lambert EPSG:6372…) uses metres on a plane, so areas and distances come out "
            "in m² or km². Even so every projection distorts something: UTM preserves shapes (conformal) and its "
            "area error grows away from the zone's central meridian; for exact areas over large regions an "
            "equal-area projection (Albers, Lambert azimuthal) or measuring on the ellipsoid is better.",
            "In QGIS: reproject the layer (or use $area with the project ellipsoid, which measures on the "
            "ellipsoid) and do not mix different UTM zones in the same calculation."],
     "pt": ["**SRC projetado para calcular áreas**",
            "Num SRC geográfico (latitude/longitude, como EPSG:4326) as coordenadas estão em graus, e um grau não "
            "mede o mesmo em todo lugar: um grau de longitude vale ~111 km no equador e cada vez menos rumo aos "
            "polos. Uma área calculada em «graus quadrados» não tem sentido físico.",
            "Um SRC projetado (UTM, Lambert do INEGI EPSG:6372…) usa metros sobre um plano, então áreas e "
            "distâncias saem em m² ou km². Mesmo assim toda projeção deforma algo: a UTM conserva formas (conforme) "
            "e seu erro de área cresce longe do meridiano central do fuso; para áreas exatas em regiões grandes "
            "convém uma projeção de áreas iguais (Albers, Lambert azimutal) ou medir sobre o elipsoide.",
            "No QGIS: reprojete a camada (ou use $area com o elipsoide do projeto, que mede sobre o elipsoide) e não "
            "misture fusos UTM diferentes num mesmo cálculo."],
     "fr": ["**SCR projeté pour calculer des surfaces**",
            "Dans un SCR géographique (latitude/longitude, comme EPSG:4326) les coordonnées sont en degrés, et un "
            "degré ne mesure pas la même chose partout : un degré de longitude vaut ~111 km à l'équateur et de "
            "moins en moins vers les pôles. Une surface calculée en «degrés carrés» n'a pas de sens physique.",
            "Un SCR projeté (UTM, Lambert de l'INEGI EPSG:6372…) utilise des mètres sur un plan, donc surfaces et "
            "distances sortent en m² ou km². Toute projection déforme pourtant quelque chose : l'UTM conserve les "
            "formes (conforme) et son erreur de surface augmente loin du méridien central du fuseau ; pour des "
            "surfaces exactes sur de grandes régions, mieux vaut une projection équivalente (Albers, Lambert "
            "azimutale) ou mesurer sur l'ellipsoïde.",
            "Dans QGIS : reprojetez la couche (ou utilisez $area avec l'ellipsoïde du projet, qui mesure sur "
            "l'ellipsoïde) et ne mélangez pas des fuseaux UTM différents dans un même calcul."]},
    {"id": "mde_30m",
     "keys": [r"\b30 ?m|30 metros|30 meters|30 metres|resolucion|resolution|resolucao", r"cuenca|basin|bacia|bassin"],
     "es": ["**MDE de 30 m en una cuenca pequeña**",
            "Con celdas de 30 m cada píxel cubre 900 m²: una cuenca de 1 km² tiene apenas ~1 100 celdas, y los "
            "detalles menores a 2–3 celdas (60–90 m) no existen en el modelo.",
            "Consecuencias: el parteaguas sale escalonado y desplazado (el área y el perímetro pueden variar varios "
            "por ciento y el índice de Gravelius se infla), los cauces pequeños y las cárcavas desaparecen o se "
            "desvían, las pendientes salen suavizadas (se subestiman las fuertes), y en zonas planas el flujo es "
            "ambiguo; además el SRTM/ASTER mide la parte alta de la vegetación y los edificios, no el terreno.",
            "Qué hacer: usar un MDE más fino (LiDAR o el de INEGI de 5–15 m), forzar la red con los cauces de la "
            "carta (burning), revisar el parteaguas contra las curvas de nivel y reportar la resolución como "
            "limitación del estudio."],
     "en": ["**A 30 m DEM for a small basin**",
            "With 30 m cells each pixel covers 900 m²: a 1 km² basin has only ~1,100 cells, and details smaller "
            "than 2–3 cells (60–90 m) do not exist in the model.",
            "Consequences: the divide comes out stepped and shifted (area and perimeter may vary by several percent "
            "and the Gravelius index is inflated), small channels and gullies disappear or are diverted, slopes are "
            "smoothed (steep ones are underestimated), and in flat areas flow is ambiguous; besides, SRTM/ASTER "
            "measure the top of vegetation and buildings, not the ground.",
            "What to do: use a finer DEM (LiDAR or INEGI's 5–15 m), burn the mapped streams into the DEM, check the "
            "divide against the contour lines and report the resolution as a limitation of the study."],
     "pt": ["**MDE de 30 m numa bacia pequena**",
            "Com células de 30 m cada pixel cobre 900 m²: uma bacia de 1 km² tem apenas ~1 100 células, e os "
            "detalhes menores que 2–3 células (60–90 m) não existem no modelo.",
            "Consequências: o divisor sai escalonado e deslocado (área e perímetro podem variar vários por cento e o "
            "índice de Gravelius aumenta), canais pequenos e ravinas somem ou se desviam, as declividades saem "
            "suavizadas (as fortes são subestimadas), e em áreas planas o fluxo é ambíguo; além disso o SRTM/ASTER "
            "mede o topo da vegetação e dos edifícios, não o terreno.",
            "O que fazer: usar um MDE mais fino (LiDAR ou o do INEGI de 5–15 m), forçar a rede com os cursos d'água "
            "da carta (burning), conferir o divisor com as curvas de nível e relatar a resolução como limitação do "
            "estudo."],
     "fr": ["**MNT de 30 m pour un petit bassin**",
            "Avec des cellules de 30 m chaque pixel couvre 900 m² : un bassin de 1 km² ne compte qu'environ 1 100 "
            "cellules, et les détails inférieurs à 2–3 cellules (60–90 m) n'existent pas dans le modèle.",
            "Conséquences : la ligne de partage des eaux sort en escalier et décalée (surface et périmètre peuvent "
            "varier de plusieurs pour cent et l'indice de Gravelius augmente), les petits chenaux et ravines "
            "disparaissent ou sont déviés, les pentes sont lissées (les fortes sont sous-estimées), et en zone plate "
            "l'écoulement est ambigu ; de plus SRTM/ASTER mesurent le sommet de la végétation et des bâtiments, pas "
            "le sol.",
            "Que faire : utiliser un MNT plus fin (LiDAR ou celui de l'INEGI à 5–15 m), forcer le réseau avec les "
            "cours d'eau de la carte (burning), vérifier la ligne de partage avec les courbes de niveau et signaler "
            "la résolution comme limite de l'étude."]},
    {"id": "clasif_supervisada",
     "keys": [r"supervisad|supervised|supervisionad|supervis[eé]", r"limitac|limitat|limite|desventaj|disadvantag|"
              r"problema|inconvenient|desvantag"],
     "es": ["**Limitaciones de la clasificación supervisada**",
            "Depende por completo de las muestras: si son pocas, mal distribuidas, mal etiquetadas o no cubren toda "
            "la variabilidad de cada clase (sombras, suelos húmedos y secos, cultivos en distintas etapas), el "
            "resultado hereda esos errores.",
            "Hay clases espectralmente parecidas que se confunden (suelo desnudo y zona urbana, pastizal y cultivo, "
            "agua turbia y sombra), y los píxeles mezcla de los bordes no pertenecen a una sola clase; con píxeles "
            "de 30 m esto pesa en paisajes fragmentados.",
            "Es válida para esa imagen y esa fecha: nubes, fenología, iluminación o el sensor cambian las firmas y "
            "no se puede aplicar tal cual a otra escena. Además, la exactitud solo es creíble si se mide con puntos "
            "de validación independientes (matriz de confusión, exactitud global y kappa), no con las mismas "
            "muestras de entrenamiento."],
     "en": ["**Limitations of supervised classification**",
            "It depends completely on the samples: if they are few, poorly distributed, mislabelled or do not cover "
            "the full variability of each class (shadows, wet and dry soils, crops at different stages), the result "
            "inherits those errors.",
            "Some classes are spectrally similar and get confused (bare soil and urban, grassland and cropland, "
            "turbid water and shadow), and mixed pixels at edges do not belong to a single class; with 30 m pixels "
            "this matters in fragmented landscapes.",
            "It is valid for that image and that date: clouds, phenology, illumination or the sensor change the "
            "signatures and it cannot be applied as is to another scene. Moreover, accuracy is only credible if "
            "measured with independent validation points (confusion matrix, overall accuracy and kappa), not with "
            "the same training samples."],
     "pt": ["**Limitações da classificação supervisionada**",
            "Depende totalmente das amostras: se forem poucas, mal distribuídas, mal rotuladas ou não cobrirem toda "
            "a variabilidade de cada classe (sombras, solos úmidos e secos, cultivos em diferentes estágios), o "
            "resultado herda esses erros.",
            "Há classes espectralmente parecidas que se confundem (solo exposto e área urbana, pastagem e cultivo, "
            "água turva e sombra), e os pixels mistos das bordas não pertencem a uma só classe; com pixels de 30 m "
            "isso pesa em paisagens fragmentadas.",
            "Vale para aquela imagem e aquela data: nuvens, fenologia, iluminação ou o sensor mudam as assinaturas e "
            "não se pode aplicá-la tal qual a outra cena. Além disso, a exatidão só é confiável se medida com pontos "
            "de validação independentes (matriz de confusão, exatidão global e kappa), não com as mesmas amostras de "
            "treinamento."],
     "fr": ["**Limites de la classification supervisée**",
            "Elle dépend entièrement des échantillons : s'ils sont peu nombreux, mal répartis, mal étiquetés ou ne "
            "couvrent pas toute la variabilité de chaque classe (ombres, sols humides et secs, cultures à différents "
            "stades), le résultat hérite de ces erreurs.",
            "Certaines classes spectralement proches se confondent (sol nu et bâti, prairie et culture, eau turbide "
            "et ombre), et les pixels mixtes des bordures n'appartiennent pas à une seule classe ; avec des pixels "
            "de 30 m cela pèse dans les paysages fragmentés.",
            "Elle vaut pour cette image et cette date : nuages, phénologie, éclairement ou capteur modifient les "
            "signatures et on ne peut pas l'appliquer telle quelle à une autre scène. De plus, la précision n'est "
            "crédible que si elle est mesurée avec des points de validation indépendants (matrice de confusion, "
            "précision globale et kappa), et non avec les échantillons d'entraînement."]},
    {"id": "datos_inundacion",
     "keys": [r"inundac|flood|inunda[cç]|inondation", r"informacion|datos|necesito|requier|data|need|dados|preciso|"
              r"donnees|besoin|insumos"],
     "es": ["**Información para un análisis de inundaciones**",
            "Terreno: un MDE lo más fino posible (LiDAR o INEGI de 5–15 m), porque unos decímetros de desnivel "
            "deciden qué se inunda; y la red de cauces con su geometría (secciones, bordos, puentes) si vas a "
            "modelar.",
            "Hidrología: precipitación (series, intensidades para distintos periodos de retorno), caudales "
            "registrados en estaciones hidrométricas, y las características de la cuenca: área, pendiente, "
            "suelos (grupo hidrológico) y uso de suelo para el escurrimiento (número de curva).",
            "Evidencia y exposición: inundaciones históricas (imágenes de radar o NDWI/MNDWI de eventos, reportes de "
            "Protección Civil, atlas de riesgo, testimonios), y la exposición: localidades, viviendas, población, "
            "infraestructura y servicios.",
            "Con poco dato se puede hacer una aproximación topográfica (altura sobre el cauce y distancia, tipo "
            "HAND); para cotas y áreas de inundación confiables hace falta un modelo hidráulico (HEC-RAS, Iber) "
            "calibrado."],
     "en": ["**Information for a flood analysis**",
            "Terrain: the finest DEM possible (LiDAR or INEGI's 5–15 m), because a few decimetres of height decide "
            "what floods; and the channel network with its geometry (cross-sections, levees, bridges) if you are "
            "going to model.",
            "Hydrology: precipitation (series, intensities for different return periods), discharges recorded at "
            "gauging stations, and the basin characteristics: area, slope, soils (hydrologic group) and land use for "
            "runoff (curve number).",
            "Evidence and exposure: historical floods (radar images or NDWI/MNDWI of events, civil protection "
            "reports, risk atlases, testimonies), and exposure: localities, dwellings, population, infrastructure "
            "and services.",
            "With little data you can make a topographic approximation (height above the channel and distance, "
            "HAND-type); for reliable flood levels and extents you need a calibrated hydraulic model (HEC-RAS, "
            "Iber)."],
     "pt": ["**Informação para uma análise de inundações**",
            "Terreno: um MDE o mais fino possível (LiDAR ou do INEGI de 5–15 m), porque alguns decímetros de desnível "
            "decidem o que inunda; e a rede de canais com sua geometria (seções, diques, pontes) se for modelar.",
            "Hidrologia: precipitação (séries, intensidades para diferentes períodos de retorno), vazões registradas "
            "em estações fluviométricas, e as características da bacia: área, declividade, solos (grupo "
            "hidrológico) e uso do solo para o escoamento (número de curva).",
            "Evidência e exposição: inundações históricas (imagens de radar ou NDWI/MNDWI de eventos, relatórios da "
            "defesa civil, atlas de risco, depoimentos), e a exposição: localidades, moradias, população, "
            "infraestrutura e serviços.",
            "Com poucos dados dá para fazer uma aproximação topográfica (altura sobre o canal e distância, tipo "
            "HAND); para cotas e áreas de inundação confiáveis é preciso um modelo hidráulico (HEC-RAS, Iber) "
            "calibrado."],
     "fr": ["**Informations pour une analyse des inondations**",
            "Terrain : un MNT le plus fin possible (LiDAR ou celui de l'INEGI à 5–15 m), car quelques décimètres de "
            "dénivelé décident de ce qui est inondé ; et le réseau de chenaux avec sa géométrie (sections, digues, "
            "ponts) si vous allez modéliser.",
            "Hydrologie : précipitations (séries, intensités pour différentes périodes de retour), débits mesurés "
            "aux stations hydrométriques, et les caractéristiques du bassin : surface, pente, sols (groupe "
            "hydrologique) et occupation du sol pour le ruissellement (curve number).",
            "Indices et exposition : inondations historiques (images radar ou NDWI/MNDWI d'événements, rapports de "
            "la protection civile, atlas des risques, témoignages), et l'exposition : localités, logements, "
            "population, infrastructures et services.",
            "Avec peu de données on peut faire une approximation topographique (hauteur au-dessus du chenal et "
            "distance, type HAND) ; pour des cotes et des emprises d'inondation fiables il faut un modèle "
            "hydraulique (HEC-RAS, Iber) calé."]},
    {"id": "errores_multicriterio",
     "keys": [r"multicriterio|multicriteria|multicritério|multicritere|multicritère|ponderad|weighted",
              r"error|erro|errors|erreur|fallas|problema|cuidado|mistake"],
     "es": ["**Errores metodológicos en un análisis multicriterio**",
            "Elegir criterios por disponibilidad y no por el proceso que se modela, o usar criterios redundantes "
            "(pendiente y relieve, dos distancias casi iguales) que cuentan doble.",
            "Pesos arbitrarios sin justificar: conviene derivarlos con un método explícito (AHP de Saaty con su "
            "razón de consistencia < 0.1, opinión de expertos o literatura) y probar su sensibilidad.",
            "Estandarizar mal: mezclar escalas sin normalizar, invertir el sentido de un criterio (¿lejos de "
            "carreteras es mejor o peor?) o reclasificar con cortes que no tienen significado físico.",
            "Problemas de datos: resoluciones, fechas y SRC distintos, capas de escalas muy diferentes (1:250 000 "
            "con un MDE de 5 m) y celdas sin dato que se vuelven 0.",
            "No validar el resultado (con inventarios, campo o casos conocidos) ni reportar la incertidumbre, y "
            "presentarlo como un mapa exacto cuando es una aproximación relativa."],
     "en": ["**Methodological errors in a multicriteria analysis**",
            "Choosing criteria because they are available rather than because of the process being modelled, or "
            "using redundant criteria (slope and relief, two almost identical distances) that count twice.",
            "Arbitrary, unjustified weights: they should be derived with an explicit method (Saaty's AHP with a "
            "consistency ratio < 0.1, expert opinion or literature) and their sensitivity tested.",
            "Poor standardisation: mixing scales without normalising, inverting the direction of a criterion (is far "
            "from roads better or worse?) or reclassifying with breaks that have no physical meaning.",
            "Data problems: different resolutions, dates and CRS, layers of very different scales (1:250,000 with a "
            "5 m DEM) and no-data cells that become 0.",
            "Not validating the result (with inventories, fieldwork or known cases) nor reporting uncertainty, and "
            "presenting it as an exact map when it is a relative approximation."],
     "pt": ["**Erros metodológicos numa análise multicritério**",
            "Escolher critérios pela disponibilidade e não pelo processo que se modela, ou usar critérios "
            "redundantes (declividade e relevo, duas distâncias quase iguais) que contam em dobro.",
            "Pesos arbitrários sem justificativa: convém derivá-los com um método explícito (AHP de Saaty com razão "
            "de consistência < 0,1, opinião de especialistas ou literatura) e testar sua sensibilidade.",
            "Padronizar mal: misturar escalas sem normalizar, inverter o sentido de um critério (longe de estradas é "
            "melhor ou pior?) ou reclassificar com cortes sem significado físico.",
            "Problemas de dados: resoluções, datas e SRC diferentes, camadas de escalas muito distintas (1:250 000 "
            "com um MDE de 5 m) e células sem dado que viram 0.",
            "Não validar o resultado (com inventários, campo ou casos conhecidos) nem relatar a incerteza, e "
            "apresentá-lo como um mapa exato quando é uma aproximação relativa."],
     "fr": ["**Erreurs méthodologiques dans une analyse multicritère**",
            "Choisir des critères parce qu'ils sont disponibles et non en fonction du processus modélisé, ou "
            "utiliser des critères redondants (pente et relief, deux distances presque identiques) qui comptent "
            "double.",
            "Des poids arbitraires non justifiés : il vaut mieux les dériver d'une méthode explicite (AHP de Saaty "
            "avec un ratio de cohérence < 0,1, avis d'experts ou littérature) et tester leur sensibilité.",
            "Mal standardiser : mélanger des échelles sans normaliser, inverser le sens d'un critère (loin des "
            "routes, est-ce mieux ou pire ?) ou reclasser avec des seuils sans signification physique.",
            "Problèmes de données : résolutions, dates et SCR différents, couches d'échelles très différentes "
            "(1:250 000 avec un MNT de 5 m) et cellules sans donnée qui deviennent 0.",
            "Ne pas valider le résultat (inventaires, terrain ou cas connus) ni rapporter l'incertitude, et le "
            "présenter comme une carte exacte alors que c'est une approximation relative."]},
]


# Definiciones breves del chat. Se mantienen aparte de CONCEPTS, que también se
# usa para generar con la misma semilla los ejercicios de cursos anteriores.
_GLOSSARY = [
    {"keys": [r"^¿?(?:que (?:es|significan?)|explicame) (?:(?:el|un|las) )?(?:siglas? |termino )?"
              r"(?:src|crs)(?: en qgis)?[?.! ]*(?:responde en una frase[.!]?)?$"],
     "es": ["SRC significa **sistema de referencia de coordenadas** (CRS en inglés) y define cómo se ubican las coordenadas en la Tierra."],
     "en": ["CRS stands for **coordinate reference system** and defines how coordinates locate positions on Earth."],
     "pt": ["SRC significa **sistema de referência de coordenadas** e define como as coordenadas localizam posições na Terra."],
     "fr": ["Un **système de coordonnées de référence** (SCR) définit comment les coordonnées situent un point sur la Terre."]},
]


def match(text):
    """Respuesta curada (en español) si la frase es una pregunta conceptual conocida; si no, None."""
    n = normalize(text or "")
    if not _Q.search(n) and not (text or "").strip().endswith("?"):
        return None
    if re.search(r"\b(?:calcula|haz|hazme|genera|crea|dibuja|aplica|puedes|podrias|me ayudas a|can you|could you|"
                 r"voce pode|pode|peux tu|pouvez vous)\b", n):
        return None
    for c in CONCEPTS + _GLOSSARY:
        if all(re.search(normalize(k), n) for k in c["keys"]):
            return "\n\n".join(c["es"])
    return None


def translations(code):
    """{línea en español: traducción} para el catálogo de i18n."""
    out = {}
    for c in CONCEPTS + _GLOSSARY:
        for es, tr in zip(c["es"], c.get(code, [])):
            out[es] = tr
    return out
