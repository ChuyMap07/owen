"""Escribe documentos de Word (.docx) sin bibliotecas: un ZIP con OOXML. Lo usan los informes.

El documento es una lista de bloques; `to_html` escribe los mismos bloques para el PDF, así las dos versiones dicen lo mismo:

    ("title", texto) ("subtitle", texto) ("h1", texto) ("h2", texto) ("p", texto) ("list", [textos]) ("todo", texto)
    ("caption", texto) ("image", ruta, ancho_px, alto_px) ("table", [encabezados], [[celdas]], [anchos relativos]) ("break",)

En los textos, **negrita** y [R3] (referencia a la fila R3 de la tabla de rastreo) se convierten en formato y en enlace.
Una celda que empieza con «#R3» es el destino de ese enlace.
"""

import html
import os
import re
import zipfile

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" ' \
     'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")
_MARK = re.compile(r"(\*\*.+?\*\*|\[R\d+\])")
ACCENT, INK, SOFT, TODO = "0B7A55", "222524", "5F6B66", "FFF3C4"
WIDTH = 9360               # ancho útil de una hoja carta con márgenes de 1", en veinteavos de punto


def _x(text):
    return html.escape(_BAD.sub("", str(text)), quote=True)


def _run(text, bold=False, props=""):
    if not text:
        return ""
    return '<w:r><w:rPr>%s%s</w:rPr><w:t xml:space="preserve">%s</w:t></w:r>' % (props, "<w:b/>" if bold else "", _x(text))


def _runs(text, bold=False):
    out = []
    for part in _MARK.split(str(text)):
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            out.append(_run(part[2:-2], True))
        elif re.fullmatch(r"\[R\d+\]", part):
            out.append('<w:hyperlink w:anchor="%s">%s</w:hyperlink>' % (part[1:-1], _run(part, bold, '<w:color w:val="%s"/>' % ACCENT)))
        else:
            out.append(_run(part, bold))
    return "".join(out)


def _p(text, style=None, extra="", bold=False):
    props = ('<w:pStyle w:val="%s"/>' % style if style else "") + extra
    return "<w:p><w:pPr>%s</w:pPr>%s</w:p>" % (props, _runs(text, bold))


def _cell(text, width, head, marks):
    text, start, end = str(text), "", ""
    anchor = re.match(r"#(R\d+)", text)
    if anchor:
        marks.append(anchor.group(1))
        start = '<w:bookmarkStart w:id="%d" w:name="%s"/>' % (len(marks), anchor.group(1))
        end = '<w:bookmarkEnd w:id="%d"/>' % len(marks)
        text = text[1:]
    shade = '<w:shd w:val="clear" w:color="auto" w:fill="E7F4EE"/>' if head else ""
    return ('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/>%s</w:tcPr><w:p><w:pPr><w:pStyle w:val="Celda"/></w:pPr>%s%s%s</w:p></w:tc>'
            % (width, shade, start, _runs(text, head), end))


def _table(head, rows, widths, marks):
    widths = widths or [1] * len(head)
    cols = [int(WIDTH * w / sum(widths)) for w in widths]
    line = '<w:%s w:val="single" w:sz="4" w:space="0" w:color="C9D3CE"/>'
    borders = "".join(line % side for side in ("top", "left", "bottom", "right", "insideH", "insideV"))
    out = ['<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:tblBorders>%s</w:tblBorders><w:tblLayout w:type="fixed"/>'
           '<w:tblCellMar><w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>%s</w:tblGrid>'
           % (sum(cols), borders, "".join('<w:gridCol w:w="%d"/>' % c for c in cols))]
    out.append("<w:tr><w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>%s</w:tr>" % "".join(_cell(h, c, True, marks) for h, c in zip(head, cols)))
    for row in rows:
        out.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>%s</w:tr>" % "".join(_cell(v, c, False, marks) for v, c in zip(row, cols)))
    return "".join(out) + "</w:tbl>" + _p("", extra='<w:spacing w:after="60"/>')


def _image(rel, number, w, h, alt):
    cx = min(6.5, w / 150.0)                                    # pulgadas
    cy = cx * h / max(w, 1)
    if cy > 7.2:
        cx, cy = cx * 7.2 / cy, 7.2
    cx, cy = int(cx * 914400), int(cy * 914400)
    return ('<w:p><w:pPr><w:keepNext/><w:jc w:val="center"/></w:pPr><w:r><w:drawing>'
            '<wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" distT="0" distB="0" distL="0" distR="0">'
            '<wp:extent cx="%d" cy="%d"/><wp:docPr id="%d" name="Imagen %d" descr="%s"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="%d" name="Imagen %d"/>'
            '<pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
            % (cx, cy, number, number, _x(alt), number, number, rel, cx, cy))


def _styles():
    def style(sid, name, size, color=INK, bold=False, before=0, after=120, keep=False, based="Normal", jc=""):
        return ('<w:style w:type="paragraph" w:styleId="%s"><w:name w:val="%s"/>%s<w:qFormat/><w:pPr>%s<w:spacing w:before="%d" w:after="%d"/>%s'
                '%s</w:pPr><w:rPr>%s<w:color w:val="%s"/><w:sz w:val="%d"/></w:rPr></w:style>'
                % (sid, name, '<w:basedOn w:val="%s"/>' % based if sid != "Normal" else "", "<w:keepNext/>" if keep else "", before, after,
                   '<w:jc w:val="%s"/>' % jc if jc else "",
                   '<w:outlineLvl w:val="%s"/>' % (int(sid[-1]) - 1) if sid.startswith("Heading") else "",
                   "<w:b/>" if bold else "", color, size))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles %s><w:docDefaults><w:rPrDefault><w:rPr>'
            '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri" w:eastAsia="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>'
            '</w:docDefaults>%s</w:styles>' % (_W, "".join([
                style("Normal", "Normal", 22), style("Title", "Title", 48, bold=True, before=1200, after=120),
                style("Subtitle", "Subtitle", 26, SOFT, after=360), style("Heading1", "heading 1", 32, ACCENT, True, 360, 120, True),
                style("Heading2", "heading 2", 25, INK, True, 240, 80, True), style("Caption", "caption", 18, SOFT, after=240, jc="center"),
                style("Celda", "Celda", 18, before=30, after=30), style("Lista", "Lista", 22, after=60)])))


def write_docx(path, blocks, title="", author="", lang="es", page_word="Página"):
    """Escribe el .docx y devuelve su ruta."""
    body, marks, images = [], [], []
    for b in blocks:
        kind = b[0]
        if kind == "title":
            body.append(_p(b[1], "Title"))
        elif kind == "subtitle":
            body.append(_p(b[1], "Subtitle"))
        elif kind in ("h1", "h2"):
            body.append(_p(b[1], "Heading" + kind[1]))
        elif kind == "p":
            body.append(_p(b[1]))
        elif kind == "caption":
            body.append(_p(b[1], "Caption"))
        elif kind == "todo":
            body.append(_p(b[1], extra='<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % TODO))
        elif kind == "list":
            body += [_p(t, "Lista", '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>') for t in b[1]]
        elif kind == "table":
            body.append(_table(b[1], b[2], b[3] if len(b) > 3 else None, marks))
        elif kind == "image":
            images.append(b[1])
            body.append(_image("rImg%d" % len(images), len(images), b[2], b[3], b[4] if len(b) > 4 else ""))
        elif kind == "break":
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
    sect = ('<w:sectPr><w:footerReference w:type="default" r:id="rPie"/><w:pgSz w:w="12240" w:h="15840"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1200" w:left="1440" w:header="720" w:footer="600" w:gutter="0"/></w:sectPr>')
    head = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    document = "%s<w:document %s><w:body>%s%s</w:body></w:document>" % (head, _W, "".join(body), sect)
    footer = ('%s<w:ftr %s><w:p><w:pPr><w:jc w:val="right"/></w:pPr>%s<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText> PAGE </w:instrText></w:r>'
              '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>' % (head, _W, _run(page_word + " ")))
    numbering = ('%s<w:numbering %s><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/>'
                 '<w:lvlText w:val="•"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="500" w:hanging="260"/></w:pPr></w:lvl></w:abstractNum>'
                 '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>' % (head, _W))
    base = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    rel = '<Relationship Id="%s" Type="' + base + '%s" Target="%s"/>'
    rels = rel % ("rEst", "styles", "styles.xml") + rel % ("rNum", "numbering", "numbering.xml") + rel % ("rPie", "footer", "footer1.xml")
    rels += "".join(rel % ("rImg%d" % (i + 1), "image", "media/img%d.png" % (i + 1)) for i in range(len(images)))
    pack = "http://schemas.openxmlformats.org/package/2006/"
    types = ('%s<Types xmlns="%scontent-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>%s'
             '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>' % (
                 head, pack, "".join('<Override PartName="/word/%s.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                                     'wordprocessingml.%s+xml"/>' % (p, t) for p, t in (
                                         ("document", "document.main"), ("styles", "styles"), ("numbering", "numbering"), ("footer1", "footer")))))
    core = ('%s<cp:coreProperties xmlns:cp="%smetadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>%s</dc:title>'
            '<dc:creator>%s</dc:creator><dc:language>%s</dc:language></cp:coreProperties>' % (head, pack, _x(title), _x(author), _x(lang)))
    top = ('%s<Relationships xmlns="%srelationships"><Relationship Id="r1" Type="%sofficeDocument" Target="word/document.xml"/>'
           '<Relationship Id="r2" Type="%srelationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>' % (head, pack, base, pack))
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", top)
        z.writestr("docProps/core.xml", core)
        z.writestr("word/document.xml", document)
        z.writestr("word/styles.xml", _styles())
        z.writestr("word/numbering.xml", numbering)
        z.writestr("word/footer1.xml", footer)
        z.writestr("word/_rels/document.xml.rels", '%s<Relationships xmlns="%srelationships">%s</Relationships>' % (head, pack, rels))
        for i, src in enumerate(images):
            z.write(src, "word/media/img%d.png" % (i + 1))
    os.replace(tmp, path)
    return path


# ------------------------------------------------------------------ los mismos bloques para el PDF
def _inline(text):
    out = []
    for part in _MARK.split(str(text)):
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            out.append("<b>%s</b>" % _x(part[2:-2]))
        elif re.fullmatch(r"\[R\d+\]", part):
            out.append('<span style="color:#%s">%s</span>' % (ACCENT, part))
        else:
            out.append(_x(part))
    return "".join(out)


def to_html(blocks, width=660):
    """HTML que entiende QTextDocument (tablas y estilos sencillos)."""
    out = ['<html><head><meta charset="utf-8"><style>body{font-family:Calibri,Arial,sans-serif;font-size:10.5pt;color:#%s}'
           'h1{font-size:15pt;color:#%s}h2{font-size:12pt}td,th{font-size:8.5pt;padding:3px}th{background:#E7F4EE;text-align:left}'
           '.cap{font-size:8.5pt;color:#%s;text-align:center}.todo{background:#%s}</style></head><body>' % (INK, ACCENT, SOFT, TODO)]
    for b in blocks:
        kind = b[0]
        if kind == "title":
            out.append('<p style="font-size:24pt;font-weight:bold;margin-top:90px">%s</p>' % _inline(b[1]))
        elif kind == "subtitle":
            out.append('<p style="font-size:12pt;color:#%s">%s</p>' % (SOFT, _inline(b[1])))
        elif kind in ("h1", "h2"):
            out.append("<%s>%s</%s>" % (kind, _inline(b[1]), kind))
        elif kind == "p":
            out.append("<p>%s</p>" % _inline(b[1]))
        elif kind == "caption":
            out.append('<p class="cap" align="center">%s</p>' % _inline(b[1]))
        elif kind == "todo":
            out.append('<table width="100%%" cellspacing="0"><tr><td bgcolor="#%s">%s</td></tr></table><p></p>' % (TODO, _inline(b[1])))
        elif kind == "list":
            out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % _inline(t) for t in b[1]))
        elif kind == "table":
            widths = b[3] if len(b) > 3 and b[3] else [1] * len(b[1])
            pct = [round(100.0 * w / sum(widths)) for w in widths]
            out.append('<table width="100%%" border="1" cellspacing="0" cellpadding="3" style="border-collapse:collapse;border-color:#C9D3CE">'
                       '<thead><tr>%s</tr></thead>%s</table><p></p>' % (
                           "".join('<th width="%d%%">%s</th>' % (p, _inline(h)) for p, h in zip(pct, b[1])),
                           "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _inline(re.sub(r"^#(?=R\d)", "", str(v))) for v in r) for r in b[2])))
        elif kind == "image":
            w = min(width, b[2])
            h = w * b[3] / max(b[2], 1)
            if h > 700:
                w, h = w * 700 / h, 700
            out.append('<p align="center"><img src="%s" width="%d" height="%d"></p>' % (_x(b[1].replace("\\", "/")), w, h))
        elif kind == "break":
            out.append('<p style="page-break-before:always"></p>')
    return "".join(out) + "</body></html>"
