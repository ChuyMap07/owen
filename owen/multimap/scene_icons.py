"""Iconos de la escena 3D: dibujos propios en dos tintas (texto y acento), en vectorial para que se vean nítidos al 125 o 150 %."""
from qgis.PyQt.QtGui import QIcon, QPixmap

from .tabbar import _VectorIconEngine

# Cuadrícula de 24 × 24. {c} es el color del texto y {a} el del acento.
_CUBE = '<path d="M12 3 20 7.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>'
_HILLS = '<path d="M2.5 18 9 8l4 6 2.5-3.5 6 7.5z"/>'
_BLOCK = '<path d="M3 11l4-4 4 3 5-5 5 5v3l-5 3-5-1-4 2-4-2z"/>'
BODIES = {
    "escena": '<path d="M3 20h18"/><path d="M5 20V9l4-2v13M12 20V4l5 2.5V20" stroke="{a}"/><path d="M17 11h3v9"/>',
    "explorar": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 2.5 4 5.5 4 9s-1 6.5-4 9c-3-2.5-4-5.5-4-9s1-6.5 4-9" stroke="{a}"/>',
    "todo": '<path d="M8 4H4v4M16 4h4v4M8 20H4v-4M16 20h4v-4"/><rect x="8.5" y="8.5" width="7" height="7" stroke="{a}"/>',
    "acercar": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/><path d="M10.5 7.5v6M7.5 10.5h6" stroke="{a}"/>',
    "alejar": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/><path d="M7.5 10.5h6" stroke="{a}"/>',
    "marcador": '<path d="M6 3h12v18l-6-4.5L6 21z"/><path d="M9.5 8.5h5" stroke="{a}"/>',
    "datos": '<path d="M12 3 21 7.5 12 12 3 7.5z"/><path d="M3 12l6 3M3 16.5l6 3"/><path d="M17 13v8M13 17h8" stroke="{a}"/>',
    "base": '<path d="M12 4 21 8.5 12 13 3 8.5z" stroke="{a}"/><path d="M3 12.5 12 17l9-4.5M3 16.5 12 21l9-4.5"/>',
    "identificar": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6" stroke="{a}" stroke-width="2"/><circle cx="12" cy="7.5" r="1.2" fill="{a}" stroke="none"/>',
    "medir": '<path d="M3 15 15 3l6 6L9 21z"/><path d="M6.5 11.5l2 2M9.5 8.5l3 3M12.5 5.5l2 2" stroke="{a}"/>',
    "corte": '<path d="M3 18 8 9l4 4 3-5 6 10z"/><path d="M12 2v20" stroke="{a}" stroke-dasharray="3 2"/>',
    "guardar": '<path d="M4 4h13l3 3v13H4z"/><path d="M8 4v5h7V4M7 20v-6h10v6" stroke="{a}"/>',
    "norte": '<path d="M12 20V5M7 10l5-6 5 6" stroke="{a}"/>', "sur": '<path d="M12 4v15M7 14l5 6 5-6" stroke="{a}"/>',
    "este": '<path d="M4 12h15M14 7l6 5-6 5" stroke="{a}"/>', "oeste": '<path d="M20 12H5M10 7l-6 5 6 5" stroke="{a}"/>',
    "arriba": '<rect x="4" y="13" width="16" height="7" rx="1"/><path d="M12 3v7M9 7.5l3 3 3-3" stroke="{a}"/>',
    "sombras": '<circle cx="8" cy="8" r="3.5" stroke="{a}"/><path d="M8 1.5v1.5M1.5 8H3M3.4 3.4l1 1M12.6 3.4l-1 1M3.4 12.6l1-1" stroke="{a}"/>'
               '<path d="M13 20l4-9 4 9z"/><path d="M8 20h13"/>',
    "oclusion": _CUBE + '<path d="M12 12l8-4.5v9L12 21z" fill="{a}" fill-opacity=".45" stroke="none"/>',
    "contornos": _HILLS.replace('/>', ' stroke="{a}" stroke-width="2.2"/>'),
    "fondo": '<rect x="3" y="4" width="18" height="16" rx="1.5"/><path d="M3 15l5-4 4 3 4-5 5 5"/><circle cx="8" cy="8" r="1.5" stroke="{a}"/>',
    "enlazar": '<path d="M10 14l4-4" stroke="{a}"/><path d="M11 7l2-2a4 4 0 0 1 6 6l-2 2M13 17l-2 2a4 4 0 0 1-6-6l2-2"/>',
    "contenido": '<rect x="3" y="4" width="18" height="16" rx="1.5"/><path d="M9 4v16"/><path d="M5 8h2M5 11.5h2M5 15h2" stroke="{a}"/>',
    "simbologia": '<path d="M4 20c0-3 2-4.5 4.5-4.5L18 6l-3-3-9.5 9.5"/><path d="M8.5 15.5 5.5 12.5M14 20h7M17 16h4" stroke="{a}"/>',
    "catalogo": '<path d="M3 19V5h6l2 2.5h10V19z"/><path d="M7 11h10M7 14.5h10" stroke="{a}"/>',
    "navegador": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5.5"/><path d="M12 1.5l2.5 5h-5z" fill="{a}" stroke="{a}"/>',
    "ventana": '<rect x="3" y="7" width="13" height="13" rx="1"/><path d="M13 11l8-8M15 3h6v6" stroke="{a}"/>',
    "animacion": '<rect x="3" y="5" width="18" height="14" rx="1.5"/><path d="M7 5v14M17 5v14"/><path d="M10.5 9.5l4 2.5-4 2.5z" stroke="{a}" fill="{a}"/>',
    "exageracion": _HILLS + '<path d="M20 9V2M17.5 4.5 20 2l2.5 2.5" stroke="{a}"/>',
    "paredes": _BLOCK + '<path d="M3 13v6l4 2 4-2 5 1 5-3v-6" stroke="{a}"/>',
    "zona": '<path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3" stroke="{a}"/>',
    "terrazas": '<path d="M3 20h18v-4H3z"/><path d="M6 16h12v-4H6z"/><path d="M9 12h6V8H9z" stroke="{a}"/>',
    "curvas": '<ellipse cx="12" cy="16" rx="9" ry="4.5"/><ellipse cx="12" cy="11.5" rx="6" ry="3"/><ellipse cx="12" cy="7.5" rx="3" ry="1.7" stroke="{a}"/>',
    "extrusion": '<path d="M4 18l8 3 8-3-8-3z"/><path d="M4 18V9l8-3 8 3v9" /><path d="M12 12V2M9 4.5 12 2l3 2.5" stroke="{a}"/>',
    "campo": '<rect x="3" y="4" width="18" height="16"/><path d="M3 9h18M3 14.500h18"/><path d="M12 4v16" stroke="{a}"/>',
    "unidad": '<path d="M5 3v18M5 3h5M5 9h3M5 15h3M5 21h5"/><path d="M17 5v14M14.5 7.5 17 5l2.5 2.500M14.5 16.5 17 19l2.5-2.5" stroke="{a}"/>',
    "elevacion": '<path d="M3 20h18"/><path d="M7 8l5-3 5 3-5 3z"/><path d="M12 18v-5M10 15l2-2 2 2" stroke="{a}"/>',
    "color": '<path d="M12 3a9 9 0 1 0 0 18c1.5 0 2-1 1.5-2.2-.6-1.5.3-2.8 2-2.800H18a3 3 0 0 0 3-3c0-5.5-4-10-9-10z"/>'
             '<g fill="{a}" stroke="none"><circle cx="8" cy="9" r="1.4"/><circle cx="13" cy="7" r="1.4"/><circle cx="7.5" cy="14" r="1.4"/></g>',
    "pagina": '<rect x="3" y="4" width="18" height="16" rx="1.5"/><path d="M3 8.500h18"/><path d="M9.5 12 7 14.5 9.5 17M14.5 12l2.5 2.5-2.5 2.5" stroke="{a}"/>',
    "modelo": _CUBE.replace('/><path', ' stroke="{a}"/><path', 1),
    "impresora": '<path d="M4 21h16M5 21V3h14v18"/><path d="M12 6v4M10 6h4" stroke="{a}"/><path d="M9 21v-5l3-2 3 2v5z" stroke="{a}"/>',
    "imagen": '<path d="M3 7h4l2-3h6l2 3h4v13H3z"/><circle cx="12" cy="13" r="4" stroke="{a}"/>',
    "mapa": '<path d="M3 6l6-2.5 6 2.5 6-2.500V18l-6 2.500L9 18l-6 2.500z"/><path d="M9 3.500V18M15 6v14.5" stroke="{a}"/>',
    "suelo": _HILLS,
    "plegar": '<path d="M6 15l6-6 6 6"/>', "abrir": '<path d="M6 9l6 6 6-6"/>',
}


def svg(name, color, accent):
    body = BODIES[name].replace("{c}", color).replace("{a}", accent)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="%s" stroke-width="1.5" stroke-linecap="round" '
            'stroke-linejoin="round">%s</g></svg>' % (color, body)).encode("utf-8")


def icon(name, color, accent, chosen=None):
    """`chosen`: color de todo el dibujo cuando está elegido (la pestaña activa)."""
    data = svg(name, color, accent)
    if _VectorIconEngine is not None:
        return QIcon(_VectorIconEngine(data, svg(name, chosen, chosen) if chosen else None))
    pix = QPixmap()
    pix.loadFromData(data, "SVG")
    return QIcon(pix)
