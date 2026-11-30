"""Construye resources/manual_qgis.json.gz: el manual de usuario de QGIS (QGIS-Documentation, rst) partido en
secciones, con los nombres de menús y botones traducidos al español con la traducción oficial de la interfaz
(i18n/qgis_es.ts), y un diccionario español->inglés para buscar con preguntas en español.

Uso:  python training/build_manual.py RUTA/QGIS-Documentation/docs/user_manual RUTA/qgis_es.ts
"""

import gzip
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "owen", "resources", "manual_qgis.json.gz")
BASE_URL = "https://docs.qgis.org/latest/es/docs/user_manual/"
UNDER = re.compile(r"^([=\-~^\"'`#*+])\1{2,}\s*$")


def norm(t):
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def clean_ui(s):
    return re.sub(r"\s+", " ", (s or "").replace("&&", "\0").replace("&", "").replace("\0", "&")
                  .replace("…", "").rstrip(".").strip())


def load_ts(path):
    en_es = {}
    root = ET.parse(path).getroot()
    for msg in root.iter("message"):
        src = msg.find("source")
        tr = msg.find("translation")
        if src is None or tr is None or not (tr.text or "").strip() or tr.get("type") in ("unfinished", "obsolete"):
            continue
        a, b = clean_ui(src.text), clean_ui(tr.text)
        if 1 < len(a) <= 60 and b and a.lower() != b.lower() and a not in en_es:
            en_es[a] = b
    return en_es


def es_to_en_words(en_es):
    """Palabra española -> palabras inglesas, de las traducciones cortas (1-3 palabras) de la interfaz."""
    pairs = {}
    for en, es in en_es.items():
        ew, sw = en.split(), es.split()
        if 1 <= len(ew) <= 3 and 1 <= len(sw) <= 4:
            for w in sw:
                w = norm(re.sub(r"[^\wáéíóúñü]", "", w))
                if len(w) < 4:
                    continue
                pairs.setdefault(w, {})
                for e in ew:
                    e = re.sub(r"[^\w]", "", e.lower())
                    if len(e) >= 3:
                        pairs[w][e] = pairs[w].get(e, 0) + 1
    out = {}
    for w, cands in pairs.items():
        best = sorted(cands.items(), key=lambda kv: -kv[1])[:2]
        if best and best[0][1] >= 2:
            out[w] = [e for e, c in best if c >= max(2, best[0][1] // 3)]
    return out


GLOSSARY = {  # términos de SIG que la interfaz no deja claros
    "capa": ["layer"], "capas": ["layers"], "recortar": ["clip"], "recorte": ["clip"], "reproyectar": ["reproject"],
    "reproyeccion": ["reproject"], "georreferenciar": ["georeference", "georeferencer"],
    "georreferenciador": ["georeferencer"], "etiqueta": ["label"], "etiquetas": ["labels", "labeling"],
    "simbologia": ["symbology", "renderer"], "disolver": ["dissolve"], "unir": ["join"], "union": ["union", "join"],
    "tabla": ["table"], "atributos": ["attributes", "attribute"], "campo": ["field"], "campos": ["fields"],
    "calculadora": ["calculator"], "expresion": ["expression"], "expresiones": ["expressions"],
    "seleccionar": ["select", "selection"], "filtro": ["filter"], "filtrar": ["filter"], "consulta": ["query"],
    "diseno": ["layout"], "composicion": ["layout", "composer"], "leyenda": ["legend"], "escala": ["scale"],
    "exportar": ["export"], "imprimir": ["print"], "raster": ["raster"], "vectorial": ["vector"],
    "pendiente": ["slope"], "sombreado": ["hillshade"], "curvas": ["contour", "contours"], "nivel": ["contour"],
    "interpolacion": ["interpolation"], "mapa": ["map"], "lienzo": ["canvas"], "proyecto": ["project"],
    "complemento": ["plugin"], "complementos": ["plugins"], "edicion": ["editing", "edit"], "editar": ["edit"],
    "digitalizar": ["digitize", "digitizing"], "vertices": ["vertex", "vertices"], "geometria": ["geometry"],
    "topologia": ["topology"], "estilo": ["style"], "transparencia": ["transparency", "opacity"],
    "bandas": ["bands"], "banda": ["band"], "mosaico": ["mosaic", "merge"], "teselas": ["tiles"],
    "servicio": ["service"], "wms": ["wms"], "wfs": ["wfs"], "postgis": ["postgis"], "base": ["database"],
    "datos": ["data"], "src": ["crs"], "coordenadas": ["coordinates", "coordinate"], "atlas": ["atlas"],
    "modelador": ["modeler", "model"], "lotes": ["batch"], "procesamiento": ["processing"], "medir": ["measure"],
    "distancia": ["distance"], "area": ["area"], "buffer": ["buffer"], "centroides": ["centroids"],
    "mapa de calor": ["heatmap"], "calor": ["heatmap"], "graduado": ["graduated"], "categorizado": ["categorized"],
    "reglas": ["rule", "based"], "diagramas": ["diagrams"], "3d": ["3d"], "nube": ["point", "cloud"],
    "malla": ["mesh"], "temporal": ["temporal"], "marcadores": ["bookmarks"], "anotaciones": ["annotations"],
}


def clean_rst(text, en_es):
    def ui(m):
        s = m.group(1)
        parts = [p.strip() for p in s.split("-->")]
        return " › ".join(en_es.get(clean_ui(re.sub(r"\|[^|]+\|", "", p)).strip(), clean_ui(re.sub(r"\|[^|]+\|", "",
                                                                                                    p))) for p in parts)
    t = re.sub(r":menuselection:`([^`]+)`", ui, text)
    t = re.sub(r":guilabel:`([^`]+)`", ui, t)
    t = re.sub(r":kbd:`([^`]+)`", r"\1", t)
    t = re.sub(r":ref:`([^`<]+?)\s*<[^>]+>`", r"\1", t)
    t = re.sub(r":ref:`([^`]+)`", lambda m: m.group(1).replace("_", " ").replace("-", " "), t)
    t = re.sub(r":(?:file|code|sup|sub|abbr|term|doc|class|func|mod|envvar|program|samp|command|math):`([^`]+)`",
               r"\1", t)
    t = re.sub(r"`([^`<]+?)\s*<[^>]+>`_+", r"\1", t)
    t = re.sub(r"\|[A-Za-z0-9_]+\|", "", t)
    t = re.sub(r"``([^`]+)``", r"\1", t)
    lines, skip = [], False
    for line in t.splitlines():
        s = line.strip()
        if s.startswith(".. "):
            if re.match(r"\.\. (?:note|tip|warning|important|seealso|hint|attention)::", s):
                rest = s.split("::", 1)[1].strip()
                lines.append(("Nota: " + rest) if rest else "Nota:")
                skip = False
            else:
                skip = True
            continue
        if skip and (not s or line.startswith((" ", "\t"))):
            if s and not re.match(r":\w[\w ]*:", s) and not line.startswith("   :"):
                skip = False if not line.startswith(" ") else skip
            continue
        skip = False
        if re.match(r"^\s*[*\-]\s*$", line) or re.match(r"^[+|=\-]{4,}", s):
            continue
        lines.append(line.rstrip())
    out = "\n".join(lines)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def sections(path):
    raw = open(path, encoding="utf-8").read().splitlines()
    secs, title, buf = [], None, []
    page = None
    i = 0
    while i < len(raw):
        line = raw[i]
        nxt = raw[i + 1] if i + 1 < len(raw) else ""
        if line.strip() and UNDER.match(nxt) and len(nxt.strip()) >= len(line.strip()) - 2 and \
                not line.startswith((" ", ".. ")):
            if title is not None or buf:
                secs.append((title, buf))
            title = line.strip()
            if page is None:
                page = title
            buf = []
            i += 2
            continue
        if UNDER.match(line) and i + 2 < len(raw) and UNDER.match(raw[i + 2]):   # título con línea arriba y abajo
            if title is not None or buf:
                secs.append((title, buf))
            title = raw[i + 1].strip()
            if page is None:
                page = title
            buf = []
            i += 3
            continue
        buf.append(line)
        i += 1
    secs.append((title, buf))
    return page, secs


def main(doc_dir, ts_path):
    en_es = load_ts(ts_path)
    dic = es_to_en_words(en_es)
    for k, v in GLOSSARY.items():
        dic[k] = v
    chunks = []
    for root, _d, files in os.walk(doc_dir):
        for f in sorted(files):
            if not f.endswith(".rst") or f == "index.rst":
                continue
            p = os.path.join(root, f)
            rel = os.path.relpath(p, doc_dir)[:-4].replace(os.sep, "/")
            page, secs = sections(p)
            for title, buf in secs:
                text = clean_rst("\n".join(buf), en_es)
                if len(text) < 120:
                    continue
                for k in range(0, len(text), 1400):
                    part = text[k:k + 1600]
                    chunks.append({"page": page or rel, "title": title or page or rel, "text": part,
                                   "url": BASE_URL + rel + ".html", "alg": "processing_algs" in rel})
    data = {"source": "QGIS-Documentation (CC BY-SA), interfaz traducida con i18n/qgis_es.ts",
            "chunks": chunks, "es_en": dic}
    with gzip.open(OUT, "wt", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    print("%d secciones, %d palabras en el diccionario -> %s (%.1f MB)" % (len(chunks), len(dic), OUT,
                                                                            os.path.getsize(OUT) / 1e6))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
