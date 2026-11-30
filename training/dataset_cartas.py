"""Conjunto de entrenamiento para el modelo de vectorización de cartas geológicas ESCANEADAS.

Las cartas en PDF vectorial traen la respuesta exacta (polígonos y estructuras): de ellas se sacan pares
imagen/máscara para enseñar a un modelo de segmentación a reconocer lo mismo en cartas escaneadas o fotos.

Para cada carta se renderiza el mapa (solo el marco) en mosaicos y se dibuja una máscara con clases:
    0 fondo (interior de unidades)       4 falla lateral
    1 contacto entre unidades            5 eje de anticlinal
    2 falla normal                       6 eje de sinclinal
    3 falla inversa / cabalgadura      255 fuera del mapa (se ignora)
Las estructuras se toman de core/structures.py (las mismas que entrega Owen) y los contactos de los bordes de
los rellenos de color del PDF.

Uso:
    python training/dataset_cartas.py carpeta_con_pdfs salida/ [--dpi 150] [--tile 512]
Genera salida/img/*.png, salida/mask/*.png y salida/index.json. Las curvas de nivel, ríos, caminos y
poblados quedan como fondo: el modelo aprende a ignorarlos.
"""

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "owen", "core"))

CLASSES = {"fondo": 0, "contacto": 1, "falla_normal": 2, "falla_inversa": 3, "falla_lateral": 4,
           "anticlinal": 5, "sinclinal": 6}


def carta(pdf, out, dpi=150, tile=512, overlap=64):
    import pymupdf as fitz
    from PIL import Image, ImageDraw
    import pdfmap
    import structures
    page = fitz.open(pdf)[0]
    drawings = page.get_drawings()
    geo = pdfmap.georef(page, drawings)
    if not geo:
        code = pdfmap.sheet_code(pdf, page)
        if code:
            b = pdfmap.sheet_bounds(code)
            z = pdfmap.utm_zone((b[0] + b[2]) / 2)
            geo = pdfmap.georef_sheet(page, drawings, b, 4267, 26700 + z)
    if not geo:
        print("  sin georreferencia, se omite:", os.path.basename(pdf))
        return []
    x0, y0, x1, y1 = geo["frame"]
    s = dpi / 72.0
    clip = fitz.Rect(x0, y0, x1, y1)
    pix = page.get_pixmap(clip=clip, dpi=dpi)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    mask = Image.new("L", img.size, 0)
    dr = ImageDraw.Draw(mask)

    def P(p):
        return ((p[0] - x0) * s, (p[1] - y0) * s)
    # contactos: bordes de los rellenos de color dentro del marco
    lw = max(1, int(round(0.6 * s)))
    for d in drawings:
        if d.get("type") not in ("f", "fs") or not d.get("fill"):
            continue
        r = d["rect"]
        if r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1 or r.width * r.height < 25:
            continue
        if min(d["fill"]) > 0.985:      # fondos blancos de rótulos
            continue
        for ring in pdfmap._rings(d):
            if len(ring) > 2:
                dr.line([P(p) for p in ring] + [P(ring[0])], fill=CLASSES["contacto"], width=lw)
    # estructuras (encima de los contactos)
    sw = max(2, int(round(1.2 * s)))
    for kind, _inf, line, *_ in structures.extract(drawings, (x0 - 25, y0 - 25, x1 + 25, y1 + 25),
                                                   words=pdfmap._words(page)):
        dr.line([P(p) for p in line], fill=CLASSES[kind], width=sw)
    # fuera del marco geográfico (esquinas en UTM) -> ignorar
    if geo.get("corners"):
        outside = Image.new("L", img.size, 255)
        ImageDraw.Draw(outside).polygon([P(c) for c in geo["corners"]], fill=0)
        mask.paste(255, mask=outside)
    base = os.path.splitext(os.path.basename(pdf))[0]
    os.makedirs(os.path.join(out, "img"), exist_ok=True)
    os.makedirs(os.path.join(out, "mask"), exist_ok=True)
    items = []
    step = tile - overlap
    for ty in range(0, max(1, img.height - overlap), step):
        for tx in range(0, max(1, img.width - overlap), step):
            box = (tx, ty, min(tx + tile, img.width), min(ty + tile, img.height))
            m = mask.crop(box)
            hist = m.histogram()
            valid = sum(hist[:255])
            if valid < 0.3 * tile * tile:
                continue
            name = "%s_%04d_%04d.png" % (base, ty, tx)
            img.crop(box).save(os.path.join(out, "img", name))
            m.save(os.path.join(out, "mask", name))
            items.append({"file": name, "carta": base, "clases": {k: hist[v] for k, v in CLASSES.items()}})
    print("  %s: %d mosaicos" % (base, len(items)))
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("carpeta")
    ap.add_argument("salida")
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--tile", type=int, default=512)
    a = ap.parse_args()
    items = []
    for pdf in sorted(glob.glob(os.path.join(a.carpeta, "*.pdf"))):
        try:
            items += carta(pdf, a.salida, a.dpi, a.tile)
        except Exception as e:  # noqa: BLE001
            print("  error en", os.path.basename(pdf), e)
    cartas = sorted({i["carta"] for i in items})
    # validación por carta (no por mosaico) para medir de verdad con cartas nuevas
    val = set(cartas[::5])
    for i in items:
        i["split"] = "val" if i["carta"] in val else "train"
    with open(os.path.join(a.salida, "index.json"), "w", encoding="utf-8") as fh:
        json.dump({"clases": CLASSES, "ignorar": 255, "items": items}, fh, ensure_ascii=False, indent=1)
    print("%d mosaicos de %d cartas" % (len(items), len(cartas)))


if __name__ == "__main__":
    main()
