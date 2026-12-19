"""Nombres para la petición. El contorno procede de la capa countries de QGIS."""
import re

from .text import normalize

# Nombres en los cuatro idiomas de Owen. Sin mapas ni coordenadas precargados.
COUNTRIES = {
    "CL": "Chile|chili", "PE": "Perú|perou", "CO": "Colombia|colombie",
    "AR": "Argentina|argentine", "BO": "Bolivia|bolivie", "BR": "Brasil|brazil|bresil",
    "EC": "Ecuador|equateur|equador", "VE": "Venezuela", "UY": "Uruguay|uruguai",
    "PY": "Paraguay|paraguai", "PA": "Panamá", "CR": "Costa Rica", "NI": "Nicaragua",
    "HN": "Honduras", "GT": "Guatemala", "SV": "El Salvador", "BZ": "Belice|belize",
    "CU": "Cuba", "DO": "República Dominicana|dominican republic|republique dominicaine",
    "HT": "Haití", "US": "Estados Unidos|united states|estados unidos da america|etats unis|usa|eeuu",
    "CA": "Canadá", "JP": "Japón|japan|japao", "CN": "China|chine",
    "TW": "Taiwán", "PH": "Filipinas|philippines", "TR": "Turquía|turkey|turkiye|turquie",
    "ID": "Indonesia|indonesie", "IN": "India|inde", "NP": "Nepal", "IT": "Italia|italy|italie",
    "NZ": "Nueva Zelanda|nueva zelandia|new zealand|nova zelandia|nouvelle zelande",
    "ES": "España|spain|espagne|espanha", "PT": "Portugal", "FR": "Francia|france|franca",
    "DE": "Alemania|germany|allemagne|alemanha", "GR": "Grecia|greece|grece",
    "IS": "Islandia|iceland|islande", "AU": "Australia|australie", "MA": "Marruecos|morocco|maroc",
    "IR": "Irán|irao", "PK": "Pakistán|paquistao",
}
NAMES = {normalize(alias): iso for iso, aliases in COUNTRIES.items() for alias in aliases.split("|")}
_PATTERN = re.compile(r"\b(" + "|".join(map(re.escape, sorted(NAMES, key=len, reverse=True))) + r")\b")


def places(text):
    return list(dict.fromkeys(NAMES[m] for m in _PATTERN.findall(normalize(text).replace("-", " "))))


def name(iso):
    return COUNTRIES[iso].split("|")[0]


def iso_code(text):
    iso = str(text).upper()
    return iso if iso in COUNTRIES else NAMES.get(normalize(text))
