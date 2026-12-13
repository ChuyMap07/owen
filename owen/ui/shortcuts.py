"""Atajos de teclado y frases de ejemplo de Owen (se muestran en Configuración; se traducen con tr())."""

TOGGLE_KEY = "Ctrl+Alt+O"        # abrir o cerrar Owen (en todo QGIS)
NEW_CHAT_KEY = "Ctrl+Alt+N"      # nueva conversación (dentro del panel)
DICTATE_KEY = "Ctrl+Shift+Space"

# (grupo, [(teclas, qué hace, nota)])
SHORTCUTS = [
    ("Caja de texto", [
        ("Enter", "Enviar el mensaje", ""),
        ("Shift+Enter", "Nueva línea", ""),
        ("↑", "Recuperar tu último mensaje", "Con la caja vacía; vuelve a presionarla para ir más atrás"),
        ("@", "Mencionar una capa del proyecto", "Escribe @ y elige la capa de la lista"),
        ("Ctrl+Shift+Space", "Dictar con la voz", "Enter o clic para terminar"),
    ]),
    ("Panel", [
        ("Ctrl+Alt+O", "Abrir o cerrar Owen", "Funciona desde cualquier parte de QGIS"),
        ("Ctrl+Alt+N", "Nueva conversación", ""),
        ("Esc", "Detener lo que Owen está haciendo", "También cancela un plan sin aplicar"),
        ("Ctrl+Z", "Deshacer la última petición", "Con la caja de texto vacía"),
    ]),
]

# (grupo, [frases]) — ideas para la página «Aprender»
EXAMPLES = [
    ("Capas y mapa", [
        "Pinta Jalisco de rojo",
        "Oculta la capa de ríos y acerca el mapa a Chiapas",
        "Etiqueta los municipios con su nombre",
    ]),
    ("Análisis", [
        "Haz un buffer de 500 m a las escuelas",
        "¿Cuántas localidades hay dentro de cada municipio?",
        "Delimita las cuencas del MDE",
    ]),
    ("Fuentes de datos", [
        "Descarga las cartas H13A11 y G14C15",
        "Agrega las curvas de nivel de todas las cartas",
        "Carga los ríos y caminos de H13A11",
        "Muestra el índice de cartas",
        "Descarga las cartas que caen en la capa activa",
        "Muestra las estaciones climatológicas",
        "Descarga los datos de la estación 28001",
        "Haz el climograma de la estación 28001",
        "Explícame el clima de la estación 28001 paso a paso",
        "Clasifica el clima de las estaciones que caen en la capa activa",
        "Haz el climograma de la estación 28001 en Excel",
        "Haz el mapa de climas de la capa activa",
        "Descarga la carta geológica G14-A61",
        "Muestra el índice de cartas geológicas",
        "Descarga las cartas geológicas que caen en la capa activa",
    ]),
    ("Percepción remota", [
        "Carga las imágenes Landsat de la carpeta C:\\landsat",
        "Calcula el NDVI de la imagen",
        "Clasifica la imagen en 5 clases",
    ]),
    ("Cartografía", [
        "Crea un layout tamaño carta con título, leyenda, escala y norte",
        "Haz un mapa bivariado de población y densidad",
        "Exporta el layout a PDF a 300 dpi",
    ]),
    ("Complementos", [
        "Desde el complemento de índices, carga las zonas UTM",
        "¿Qué complementos tengo instalados?",
    ]),
]
