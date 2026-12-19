"""Mapas imprimibles sin servicios externos, coordenadas en grados y norte arriba."""
from datetime import date
from html import escape

from . import atlas_mx as atlas, riesgos_mx as mx, ssn


def write(folder, name, shapes, points, box, image, notes, gaps, zone=None):
    x, y, u, v = box
    scale = 768/(u-x)

    def xy(p):
        return "%.2f,%.2f" % ((p[0]-x)*scale, (v-p[1])*scale)

    def path(geometry):
        groups = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        return " ".join("M"+" ".join(map(xy, ring))+"Z" for rings in groups for ring in rings)

    def svg(flood):
        layers = []
        if flood:
            layers.append('<image href="inundabilidad.png" width="768" height="768"/>')
        else:
            if zone:
                layers.append('<path fill="#d18545" fill-opacity=".35" fill-rule="evenodd" d="%s"/>' % path(zone))
            for kind, obj, attr in points:
                xx, yy = xy(obj["coordinates"]).split(",")
                symbol = ('3', '#007d79') if kind == "localidades" else ('7', '#a62d43')
                layers.append('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (xx, yy, *symbol))
        layers.append('<path fill="none" stroke="#152d48" stroke-width="2" d="%s"/>' % path(shapes[0][1]))
        return ('<svg viewBox="0 0 768 768" xmlns="http://www.w3.org/2000/svg">'+
                "".join(layers)+'<text x="20" y="44" font-size="28">↑ N</text></svg>')

    def bullets(items):
        return "".join("<li>"+escape(str(msg))+"</li>" for msg in items)

    parts = ['<!doctype html><html lang="es"><meta charset="utf-8"><title>Atlas municipal</title>',
             '<style>body{font:16px/1.5 system-ui;color:#193651;margin:4% auto;width:92%;max-width:960px}'
             'svg{border:1px solid #748290;width:100%}section{display:flex;gap:2%}figure{margin:0;width:48%}'
             'h1,h2{line-height:1.15}small{color:#33535c}li{margin-bottom:4px}figure,li{break-inside:avoid}'
             '@media print{body{font-size:10pt}}@media(max-width:580px){section{display:block}figure{width:100%}}'
             '</style><body><small>OWEN · FICHA MUNICIPAL · '+date.today().isoformat()+'</small>',
             '<h1>'+escape(name)+'</h1><p>'+atlas.CAUTION+'</p><section><figure>', svg(False),
             '<figcaption>Contorno municipal histórico. Verde azulado para localidades, rojo para epicentros.'+
             (' Ocre para la zona aportada.' if zone else '')+'</figcaption></figure>']
    if image:
        parts.extend(['<figure>', svg(True), '<figcaption>'+atlas.FLOOD+'</figcaption></figure>'])
    parts.append('</section><small>WGS 84 · EPSG:4326 · oeste %.5f° / sur %.5f° / este %.5f° / norte %.5f°</small>'
                 % (x, y, u, v))
    parts.extend(["<h2>Indicadores municipales históricos</h2><ul>",
                  bullets([p["indicador"]+" — "+str(p["grado"] or "sin clasificación") for _, _, p in shapes]),
                  "</ul><h2>Cobertura y método</h2><ul>", bullets(notes), "</ul><h2>Límites y pendientes</h2><ul>",
                  bullets(gaps), '</ul><p>Fuentes consultadas · '])
    for label, link in [("RMGIR", mx.ITEM), ("ANRI", atlas.ANRI+"2"), ("INEGI", atlas.INEGI), ("USGS", ssn.USGS_URL)]:
        parts.append('<a href="%s">%s</a> ' % (link, label))
    target = folder/"atlas.html"
    target.write_text("".join(parts)+"</p></body></html>", encoding="utf8")
    return str(target)
