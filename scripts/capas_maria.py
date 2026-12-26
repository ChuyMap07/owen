"""Separa el avatar de María en las capas que mueve `ui/mascot.py` (AvatarMascot).

    python3 scripts/capas_maria.py branding/maria/avatar.png

Necesita Pillow y numpy; no va en el complemento. Las medidas están en pixeles del avatar original de 2048 × 2048: si se cambia
el dibujo hay que volver a medir ojos y cejas (aquí y en `AvatarMascot`). Escribe en `owen/resources/maria/`:
frente (todo el dibujo, con huecos en los ojos y sin cejas), blanco (lo que se ve detrás del iris), iris, piel (párpados),
ceja_i, ceja_d, luces (los circuitos que brillan) e icono (retrato redondo para la pestaña y Configuración).
"""

import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "owen", "resources", "maria")
SIZE, CROP, SIDE = 2048, (235, 205), 1640       # recorte cuadrado que se guarda, a LAYER pixeles por lado
LAYER = 640
EYES = ([(791, 838), (803, 828), (815, 819), (828, 813), (845, 812), (865, 815), (885, 823), (895, 831), (905, 843), (915, 858),
         (906, 860), (835, 861), (820, 859), (800, 850)],
        [(1072, 861), (1085, 848), (1101, 827), (1115, 819), (1135, 817), (1160, 819), (1170, 824), (1190, 835), (1201, 844),
         (1190, 855), (1175, 862), (1160, 867), (1135, 867), (1115, 865), (1095, 863)])
IRIS = ((857.5, 838, 34.5), (1137, 838, 37))
LIDS = ([(752, 814), (775, 800), (800, 792), (845, 792), (885, 800), (908, 822), (922, 855), (919, 866), (880, 868), (845, 871),
         (815, 871), (797, 864), (775, 856), (762, 836)],
        [(1056, 858), (1067, 830), (1088, 808), (1120, 798), (1160, 797), (1197, 803), (1215, 808), (1241, 826), (1239, 838),
         (1217, 853), (1213, 865), (1195, 872), (1170, 875), (1120, 869), (1067, 868)])
BROWS = ([(791, 722), (800, 714), (850, 714), (908, 728), (928, 750), (932, 778), (915, 773), (860, 756), (820, 751), (783, 756)],
         [(1036, 776), (1036, 758), (1050, 735), (1090, 724), (1150, 716), (1184, 718), (1215, 737), (1246, 770), (1236, 775),
          (1200, 757), (1160, 755), (1100, 762), (1050, 775)])


def shape(points, grow=0):
    m = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(m).polygon([tuple(p) for p in points], fill=255)
    return m.filter(ImageFilter.MaxFilter(grow * 2 + 1)) if grow else m


def spread(rgb, hole, known, turns=2500):
    """Rellena `hole` extendiendo con suavidad los colores de `known`; lo que no es ni uno ni otro (líneas negras) no cuenta."""
    ys, xs = np.where(hole)
    y0, y1, x0, x1 = ys.min() - 14, ys.max() + 14, xs.min() - 14, xs.max() + 14
    a, k = rgb[y0:y1, x0:x1].astype(np.float32), (known & ~hole)[y0:y1, x0:x1]
    v = np.where(k[..., None], a, a[k].mean(0))
    for _ in range(turns):
        p = np.pad(v, ((1, 1), (1, 1), (0, 0)), "edge")
        v = np.where(k[..., None], a, (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4)
    out = rgb.astype(np.float32).copy()
    part = out[y0:y1, x0:x1]
    part[hole[y0:y1, x0:x1]] = v[hole[y0:y1, x0:x1]]
    return out


def layer(rgb, alpha, side=LAYER, box=None):
    """RGB + máscara → capa recortada y reducida (con alfa premultiplicado: sin orillas oscuras ni claras)."""
    x, y, w = box or (CROP[0], CROP[1], SIDE)
    al = np.asarray(alpha, np.float32)[..., None] / 255.0
    stack = np.concatenate([np.asarray(rgb, np.float32) * al, al * 255], -1)[y:y + w, x:x + w]
    s = np.stack([np.asarray(Image.fromarray(stack[..., i]).resize((side, side), Image.LANCZOS)) for i in range(4)], -1)
    s = s.clip(0, 255)
    s[..., :3] = np.where(s[..., 3:] >= 1, s[..., :3] / np.maximum(s[..., 3:], 1e-3) * 255, 0)
    return Image.fromarray(s.clip(0, 255).round().astype(np.uint8), "RGBA")


def main(path):
    im = Image.open(path).convert("RGBA").resize((SIZE, SIZE), Image.LANCZOS)
    src = np.asarray(im)
    rgb, alpha = src[..., :3], src[..., 3]
    lum = rgb.astype(np.float32) @ np.array([.299, .587, .114], np.float32)
    warm = rgb[..., 0].astype(int) - rgb[..., 2] > 25
    skin = (lum > 150) & warm
    os.makedirs(OUT, exist_ok=True)
    soft = ImageFilter.GaussianBlur(1.5)

    lids = np.maximum(*[np.asarray(shape(p)) for p in LIDS])
    bare = rgb.astype(np.float32)
    for p in LIDS:
        bare = spread(bare, np.asarray(shape(p)) > 0, skin)
    layer(bare, Image.fromarray(lids).filter(soft)).save(os.path.join(OUT, "piel.png"), optimize=True)

    front = rgb.astype(np.float32)
    for name, p in zip(("ceja_i", "ceja_d"), BROWS):
        area = np.asarray(shape(p)) > 0
        clean = spread(rgb, area, (lum > 165) & warm)
        ref = clean @ np.array([.299, .587, .114], np.float32)
        a = np.where(area, ((ref - lum - 18) / 40).clip(0, 1) * 255, 0).astype(np.uint8)
        layer(rgb, a).save(os.path.join(OUT, name + ".png"), optimize=True)
        front[area] = clean[area]

    holes = np.maximum(*[np.asarray(shape(p)) for p in EYES])
    white, iris, iris_a = rgb.astype(np.float32), rgb.astype(np.float32), Image.new("L", (SIZE, SIZE), 0)
    yy, xx = np.mgrid[:SIZE, :SIZE]
    for p, (cx, cy, r) in zip(EYES, IRIS):
        hole = np.asarray(shape(p)) > 0
        d = np.hypot(xx - cx, yy - cy)
        inside = np.asarray(shape(p).filter(ImageFilter.MinFilter(7))) > 0
        near = np.asarray(shape(p, 14)) > 0
        white = spread(white, near & ~(inside & (d > r + 5)), inside & (d > r + 5) & (lum > 140))
        iris[(d <= r + 2) & ~inside] = (40, 27, 28)
        ImageDraw.Draw(iris_a).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    layer(white, Image.fromarray(np.maximum(*[np.asarray(shape(p, 8)) for p in EYES]))).save(os.path.join(OUT, "blanco.png"), optimize=True)
    layer(iris, iris_a.filter(ImageFilter.GaussianBlur(1))).save(os.path.join(OUT, "iris.png"), optimize=True)
    cut = 255 - np.asarray(Image.fromarray(holes).filter(soft)).astype(int)
    layer(front, np.minimum(alpha, cut).astype(np.uint8)).save(os.path.join(OUT, "frente.png"), optimize=True)

    r, g, b = [rgb[..., i].astype(int) for i in range(3)]
    cloth = np.asarray(shape([(560, 640), (700, 500), (1000, 440), (1230, 500), (1420, 720), (1420, 200), (560, 200)])) > 0
    cloth |= np.asarray(shape([(440, 1420), (690, 1310), (900, 1310), (1180, 1250), (1400, 1310), (1680, 1420), (1680, 1850), (440, 1850)])) > 0
    lit = cloth & (alpha > 0) & (((b > 170) & (g > 150) & (r < 190) & (b - r > 60)) | ((r > 215) & (g > 120) & (r - b > 90)))
    dots = Image.fromarray((lit * 255).astype(np.uint8))
    halo = np.maximum(np.asarray(dots.filter(ImageFilter.GaussianBlur(3))), np.asarray(dots.filter(ImageFilter.GaussianBlur(16))) * 1.3)
    near = [np.asarray(Image.fromarray((lit & c).astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(12))).astype(int)
            for c in (b > r, b <= r)]           # el halo lleva el color de la luz más cercana
    tint = np.where((near[0] >= near[1])[..., None], (90, 235, 255), (255, 176, 96))
    layer(tint, np.minimum(halo.clip(0, 255), alpha).astype(np.uint8)).save(os.path.join(OUT, "luces.png"), optimize=True)

    cx, cy, r = 995, 810, 450
    t = np.linspace(0, 1, SIZE)[None, :, None] * np.ones((SIZE, 1, 1))
    back = Image.fromarray((np.array((94, 214, 220)) * (1 - t) + np.array((245, 158, 96)) * t).astype(np.uint8)).convert("RGBA")
    back.alpha_composite(ImageEnhance.Contrast(ImageEnhance.Brightness(im).enhance(1.12)).enhance(1.05))
    disc = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(disc).ellipse([cx - r + 2, cy - r + 2, cx + r - 2, cy + r - 2], fill=255)
    layer(np.asarray(back)[..., :3], disc, 192, (cx - r, cy - r, 2 * r)).save(os.path.join(OUT, "icono.png"), optimize=True)


if __name__ == "__main__":
    main(sys.argv[1])
