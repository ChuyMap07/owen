"""Cambios a un layout que ya existe, colores pastel y estilos nuevos (2.49.0), por el camino COMPLETO del chat.

Cada frase debe dar exactamente estos pasos sin llegar al modelo. Al final, frases vecinas que NO son de aquí y las
paletas de core/pastel.py. Correr desde la raíz: python3 pruebas/edita_layout_ml.py"""
import json
import os
import sys
from pathlib import Path
os.environ["OWEN_STRICT_RULES"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lote2_usuario_ml import CTX, Modelo
from owen.core import pastel
from owen.core.text import normalize
from owen.providers.edit_layout_rules import edit_intent
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider

WITH = CTX.replace("Layouts: ninguno", "Layouts:\n- layout 'Mapa': 1 página(s), 279.4 x 215.9 mm, 0 guías")
CASES = [      # (idioma, frase, pasos o acción)
    ('es', 'cambia el título del layout a Población de Jalisco',
     [['set_layout_text', {'role': 'titulo', 'text': 'Población de Jalisco'}]]),
    ('es', 'ponle de título «Agua en Colima»',
     [['set_layout_text', {'role': 'titulo', 'text': 'Agua en Colima'}]]),
    ('es', 'haz el título más grande',
     [['edit_layout_item', {'item': 'titulo', 'size_percent': 130}]]),
    ('es', 'el título en rojo',
     [['edit_layout_item', {'item': 'titulo', 'color': 'rojo'}]]),
    ('es', 'pon el título centrado',
     [['edit_layout_item', {'item': 'titulo', 'align': 'centro'}]]),
    ('es', 'cambia la letra del título a Georgia',
     [['edit_layout_item', {'item': 'titulo', 'font': 'Georgia'}]]),
    ('es', 'pon todas las letras en Arial',
     [['edit_layout_item', {'item': 'textos', 'font': 'Arial'}]]),
    ('es', 'pon la letra más grande en todo el layout',
     [['edit_layout_item', {'item': 'textos', 'size_percent': 130}]]),
    ('es', 'mueve la leyenda abajo a la izquierda',
     [['edit_layout_item', {'item': 'leyenda', 'position': 'abajo-izquierda'}]]),
    ('es', 'pon la leyenda en dos columnas',
     [['edit_layout_item', {'item': 'leyenda', 'columns': 2}]]),
    ('es', 'la leyenda más chica',
     [['edit_layout_item', {'item': 'leyenda', 'size_percent': 77}]]),
    ('es', 'quita el fondo de la leyenda',
     [['edit_layout_item', {'item': 'leyenda', 'background': 'no'}]]),
    ('es', 'quita el marco del mapa',
     [['edit_layout_item', {'item': 'mapa', 'frame': 'no'}]]),
    ('es', 'pon un marco negro al mapa',
     [['edit_layout_item', {'item': 'mapa', 'frame': 'negro'}]]),
    ('es', 'quita el título de la leyenda',
     [['edit_layout_legend', {'title': ''}]]),
    ('es', 'cambia el título de la leyenda a Simbología',
     [['edit_layout_legend', {'title': 'Simbología'}]]),
    ('es', 'quita la capa estados de la leyenda',
     [['edit_layout_legend', {'remove': ['estados']}]]),
    ('es', 'en la leyenda cambia municipios por Municipios de Colima',
     [['edit_layout_legend', {'rename': {'municipios': 'Municipios de Colima'}}]]),
    ('es', 'que la leyenda sólo muestre lo que se ve en el mapa',
     [['edit_layout_legend', {'only_visible': True}]]),
    ('es', 'quita el norte',
     [['remove_layout_item', {'item': 'norte'}]]),
    ('es', 'quita la flecha de norte y la escala',
     [['remove_layout_item', {'item': 'norte'}], ['remove_layout_item', {'item': 'escala'}]]),
    ('es', 'cambia el norte por otro',
     [['edit_layout_item', {'item': 'norte', 'symbol': 'otro'}]]),
    ('es', 'haz más grande la flecha del norte',
     [['edit_layout_item', {'item': 'norte', 'size_percent': 130}]]),
    ('es', 'gira el mapa 30 grados',
     [['edit_layout_item', {'item': 'mapa', 'rotation': 30.0}]]),
    ('es', 'cambia la escala del mapa a 1:50000',
     [['set_layout_map', {'scale': 50000}]]),
    ('es', 'pon la barra de escala en millas',
     [['edit_layout_item', {'item': 'escala', 'units': 'mi'}]]),
    ('es', 'la barra de escala con 4 segmentos',
     [['edit_layout_item', {'item': 'escala', 'segments': 4}]]),
    ('es', 'cambia el fondo de la hoja a crema',
     [['edit_layout_page', {'background': 'crema'}]]),
    ('es', 'pon el layout en vertical',
     [['edit_layout_page', {'orientation': 'vertical'}]]),
    ('es', 'cambia el layout a tamaño carta',
     [['edit_layout_page', {'size': 'carta'}]]),
    ('es', 'pon el layout en modo oscuro',
     [['edit_layout_page', {'style': 'oscuro'}]]),
    ('es', 'cambia el estilo del mapa a atlas',
     [['edit_layout_page', {'style': 'atlas'}]]),
    ('es', 'agrega un subtítulo que diga Censo 2020',
     [['set_layout_text', {'role': 'subtitulo', 'text': 'Censo 2020'}]]),
    ('es', 'agrega la fecha de hoy',
     [['set_layout_text', {'role': 'fecha'}]]),
    ('es', 'agrega la fuente INEGI 2020',
     [['set_layout_text', {'role': 'fuente', 'text': 'INEGI 2020'}]]),
    ('es', 'pon mi nombre en el mapa: Jesús Mora',
     [['set_layout_text', {'role': 'autor', 'text': 'Jesús Mora'}]]),
    ('es', 'agrega mi logo',
     'ask'),
    ('es', 'pon un texto que diga Zona de estudio abajo a la derecha',
     [['set_layout_text', {'role': 'nota', 'text': 'Zona de estudio', 'position': 'abajo-derecha'}]]),
    ('es', 'centra el mapa en la capa municipios',
     [['zoom_to_layer', {'layer': 'mun28'}]]),
    ('es', 'acerca el mapa del layout',
     [['edit_layout_item', {'item': 'mapa', 'zoom_percent': 130}]]),
    ('es', 'haz el mapa más grande',
     [['edit_layout_item', {'item': 'mapa', 'size_percent': 130}]]),
    ('es', 'alinea la leyenda con la escala',
     [['edit_layout_item', {'item': 'leyenda', 'align_with': 'escala'}]]),
    ('es', 'pon la leyenda dentro del mapa',
     [['edit_layout_item', {'item': 'leyenda', 'inside': 'mapa'}]]),
    ('es', 'bloquea el mapa',
     [['edit_layout_item', {'item': 'mapa', 'locked': True}]]),
    ('es', 'agrega cuadrícula de coordenadas',
     [['add_map_grid', {}]]),
    ('es', 'quita la cuadrícula',
     [['remove_map_grid', {}]]),
    ('es', 'agrega un mapa de ubicación',
     [['edit_layout_page', {'inset': True}]]),
    ('es', 'agrega una segunda página',
     [['edit_layout_page', {'add_page': True}]]),
    ('es', 'exporta el layout en png a 300 dpi',
     [['export_layout', {'format': 'png', 'dpi': 300}]]),
    ('es', 'exporta el mapa en pdf',
     [['export_layout', {'format': 'pdf'}]]),
    ('es', 'deshaz lo último',
     [['undo_last_change', {}]]),
    ('es', 'la leyenda transparente',
     [['edit_layout_item', {'item': 'leyenda', 'background': 'no'}]]),
    ('es', 'pon el título en negritas',
     [['edit_layout_item', {'item': 'titulo', 'bold': True}]]),
    ('es', 'sube un poco el título',
     [['edit_layout_item', {'item': 'titulo', 'move_y_mm': -4.0}]]),
    ('es', 'mueve el norte 10 mm a la derecha',
     [['edit_layout_item', {'item': 'norte', 'move_x_mm': 10.0}]]),
    ('es', 'oculta la escala',
     [['edit_layout_item', {'item': 'escala', 'visible': False}]]),
    ('es', 'resalta Jalisco en el mapa',
     [['edit_layout_page', {'focus': 'Jalisco'}]]),
    ('es', 'haz un mapa bivariado de población y densidad',
     'ask'),
    ('es', 'pinta los municipios con colores pastel',
     [['apply_pastel_colors', {'layers': ['Municipios de Tamaulipas']}]]),
    ('es', 'usa colores pastel azul, amarillo, verde y morado en municipios',
     [['apply_pastel_colors', {'layers': ['Municipios de Tamaulipas']}]]),
    ('es', 'haz un mapa estadístico de México con colores pastel',
     'ask'),
    ('en', 'make the title bigger',
     [['edit_layout_item', {'item': 'titulo', 'size_percent': 130}]]),
    ('en', 'move the legend to the bottom left',
     [['edit_layout_item', {'item': 'leyenda', 'position': 'abajo-izquierda'}]]),
    ('en', 'put the legend in two columns',
     [['edit_layout_item', {'item': 'leyenda', 'columns': 2}]]),
    ('en', 'change the title font to Georgia',
     [['edit_layout_item', {'item': 'titulo', 'font': 'Georgia'}]]),
    ('pt', 'aumente o título',
     [['edit_layout_item', {'item': 'titulo', 'size_percent': 130}]]),
    ('fr', 'mets la légende en bas à gauche',
     [['edit_layout_item', {'item': 'leyenda', 'position': 'abajo-izquierda'}]]),
    ('es', 'quita el norte y pon la leyenda abajo a la derecha',
     [['remove_layout_item', {'item': 'norte'}], ['edit_layout_item', {'item': 'leyenda', 'position': 'abajo-derecha'}]]),
    ('es', 'haz el título más grande y en rojo, y expórtalo en png a 300 dpi',
     [['edit_layout_item', {'item': 'titulo', 'size_percent': 130, 'color': 'rojo'}], ['export_layout', {'format': 'png', 'dpi': 300}]]),
    ('es', 'en el layout cambia el color de fondo a gris claro',
     [['edit_layout_page', {'background': 'gris claro'}]]),
    ('es', 'pon la escala debajo de la leyenda',
     [['edit_layout_item', {'item': 'escala', 'next_to': 'leyenda', 'side': 'abajo'}]]),
    ('es', 'la leyenda dentro del mapa arriba a la derecha con fondo blanco',
     [['edit_layout_item', {'item': 'leyenda', 'background': 'blanco', 'inside': 'mapa', 'position': 'arriba-derecha'}]]),
    ('es', 'haz un mapa de la población de México por estado con colores pastel',
     [['make_population_map', {'topic': 'poblacion'}]]),
    ('es', 'mapa de escolaridad por estado en pastel',
     [['make_population_map', {'topic': 'variable', 'variable': 'GRAPROES'}]]),
    ('es', 'título a 24 puntos en Georgia y negritas',
     [['edit_layout_item', {'item': 'titulo', 'font': 'Georgia', 'size_pt': 24.0, 'bold': True}]]),
    ('es', 'pon el nombre del mapa: Volcanes de Colima',
     [['set_layout_text', {'role': 'titulo', 'text': 'Volcanes de Colima'}]]),
    ('es', 'haz un mapa estilo brillo',
     [['design_map', {'style': 'brillo'}]]),
    ('es', 'hazme un mapa con efecto recorte de papel de municipios',
     [['design_map', {'style': 'recorte', 'layer': 'Municipios de Tamaulipas'}]]),
    ('es', 'haz un mapa suizo del relieve',
     [['design_map', {'title': 'Relieve', 'style': 'suizo'}]]),
    ('en', 'make a firefly map',
     [['design_map', {'style': 'brillo'}]]),
    ('es', 'crea un mapa académico de municipios',
     [['design_map', {'title': 'Municipios', 'style': 'academico', 'layer': 'Municipios de Tamaulipas'}]]),
    ('es', 'haz un mapa bonito con colores pastel',
     [['design_map', {'style': 'pastel'}]]),
    ('es', 'resalta Jalisco',
     [['edit_layout_page', {'focus': 'Jalisco'}]]),
    ('es', 'pon los municipios en colores pastel por POBTOT',
     [['apply_pastel_colors', {'layers': ['Municipios de Tamaulipas']}]]),
    ('es', 'pinta estos municipios con colores vivos',
     [['apply_pastel_colors', {'layers': ['Municipios de Tamaulipas'], 'colors': 'vivo'}]]),
    ('es', 'sube la leyenda y pon el título en azul',
     [['edit_layout_item', {'item': 'leyenda', 'move_y_mm': -8.0}], ['edit_layout_item', {'item': 'titulo', 'color': 'azul'}]]),
]
NOT_HERE = ["haz la capa municipios más transparente", "quita la capa ríos", "cambia el color de la capa ríos a azul",
            "descarga la carta F14B24", "haz zoom a municipios", "exporta la capa municipios a shp", "revisa mi mapa",
            "pon etiquetas a municipios con el nombre", "cambia el nombre de la capa municipios a Zonas",
            "quita las etiquetas de municipios", "¿qué es una leyenda?", "haz un mapa de calor"]
good = total = 0


def check(name, got, want=True):
    global good, total
    total += 1
    good += got == want
    if got != want:
        print("MAL %s -> %s esperado %s" % (name, got, want))


def main():
    chat = HybridProvider(RulesProvider(), Modelo())
    for lang, text, want in CASES:
        chat.reply_lang = lang
        r = json.loads(chat.chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + WITH},
                                  {"role": "user", "content": text}]))
        got = [[s["tool"], s["args"]] for s in r["steps"]] if r.get("steps") else r["action"]
        check("%s: %s" % (lang, text), got, want)
    for text in NOT_HERE:
        check("no es del layout: " + text, edit_intent(text, normalize(text), WITH), None)
    check("sin layout no hay nada que cambiar", edit_intent("haz el título más grande", "haz el titulo mas grande", CTX), None)
    # ---- paletas
    for name in pastel.RAMPS:
        for count in (3, 5, 7, 9):
            colors = [c.upper() for c in pastel.ramp(name, count)]
            check("%s %d: colores distintos" % (name, count), len(set(colors)), count)
    check("una rampa pastel de 5 es la de Chuy", [c.upper() for c in pastel.ramp("pastel", 5)], [c.upper() for c in pastel.RAMPS["pastel"]])
    check("bivariado 3 x 3", len(pastel.BIVARIATE), 9)


main()
print("%d / %d" % (good, total))
sys.exit(good != total)
