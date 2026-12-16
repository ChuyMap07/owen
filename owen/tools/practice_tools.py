"""Prácticas para alumnos (A4): escribe la hoja de la práctica (HTML y PDF) con los datos que ya preparó el plan.

El plan de la regla baja y carga los datos del tema (download_inegi_charts, load_inegi_layers, download_sgm_charts o
download_smn_data) y al final llama a write_practice_sheet, que arma la hoja con `core/practice.py` y la guarda en
`<descargas>/Practicas/<título>/`."""

import os

from qgis.core import QgsProject

from ..core import practice
from .registry import RISK_EDIT, Param, ToolError


def _folder_of(topic, code, base):
    need = practice.TOPICS[topic]["needs"]
    path = os.path.join(base, *(([code]) if need == "inegi" else ["SGM_Cartas", code] if need == "sgm"
                                else ["SMN_Estaciones", code]))
    return path if os.path.isdir(path) else None


def _pdf(html_text, path):
    """HTML → PDF con Qt (sin dependencias). Devuelve True si se escribió."""
    try:
        from qgis.PyQt.QtGui import QPageSize, QPdfWriter, QTextDocument
        from qgis.PyQt.QtCore import QMarginsF, QSizeF
        try:
            from qgis.PyQt.QtGui import QPageLayout
        except ImportError:
            QPageLayout = None
        writer = QPdfWriter(path)
        letter = getattr(QPageSize, "Letter", None) or QPageSize.PageSizeId.Letter
        writer.setPageSize(QPageSize(letter))
        writer.setResolution(96)
        try:
            unit = getattr(QPageLayout, "Millimeter", None) or QPageLayout.Unit.Millimeter
            writer.setPageMargins(QMarginsF(18, 16, 18, 16), unit)
        except Exception:  # noqa: BLE001
            pass
        doc = QTextDocument()
        doc.setHtml(html_text)
        doc.setPageSize(QSizeF(writer.width(), writer.height()))
        doc.print(writer) if hasattr(doc, "print") else doc.print_(writer)
        return os.path.exists(path) and os.path.getsize(path) > 0
    except Exception:  # noqa: BLE001
        return False


def register(qtools):
    reg = qtools.registry
    topics = ", ".join(practice.TOPICS)

    @reg.tool("write_practice_sheet",
              "Escribe la hoja de una práctica para alumnos (HTML y PDF listos para imprimir): objetivo, datos y su "
              "fuente, actividades con los menús de QGIS, preguntas, entregable (mapa con norma) y rúbrica. Temas: "
              "%s. Los datos se bajan y cargan ANTES con las herramientas de cada fuente; el análisis lo hacen los "
              "alumnos." % topics,
              [Param("topic", "string", "tema: %s" % topics),
               Param("codes", "array", "claves: cartas de INEGI (F14B24), del SGM (G14-C67) o estaciones del SMN",
                     required=False),
               Param("title", "string", "título de la práctica", required=False),
               Param("author", "string", "profesor(a)", required=False),
               Param("course", "string", "materia o grupo", required=False)],
              risk=RISK_EDIT, aliases={"tema": "topic", "claves": "codes", "titulo": "title", "autor": "author",
                                       "materia": "course", "clave": "codes", "stations": "codes"})
    def write_practice_sheet(topic, codes=None, title=None, author=None, course=None):
        from ..core import map_review as R
        from ..core import settings
        key = topic if topic in practice.TOPICS else practice.topic_of(str(topic or ""))
        if key is None:
            raise ToolError("No conozco el tema '%s'. Temas: %s." % (topic, topics))
        if isinstance(codes, str):
            codes = [codes]
        codes = [str(c).strip().upper() for c in (codes or []) if str(c).strip()]
        base = settings.download_dir() or os.path.join(os.path.expanduser("~"), "Documents")
        layers = [l for l in QgsProject.instance().mapLayers().values()
                  if any(c.replace("-", "") in l.name().upper().replace("-", "") for c in codes)]
        info = [{"name": l.name(), "source": l.source(), "provider": l.providerType()} for l in layers]
        sources = R.guess_sources(info, base)
        if not sources:
            sources = {"inegi": ["INEGI, carta topográfica 1:50 000 %s" % ", ".join(codes)] if codes else [],
                       "sgm": ["Servicio Geológico Mexicano (SGM), carta geológico-minera %s" % ", ".join(codes)]
                       if codes else [],
                       "smn": ["Servicio Meteorológico Nacional (SMN-CONAGUA)"]}[practice.TOPICS[key]["needs"]]
        folders = [f for f in (_folder_of(key, c, base) for c in codes) if f]
        sheet = practice.sheet(key, codes, title, author, course, sources=sources,
                               layers=[l.name() for l in layers], folder="; ".join(folders) or None)
        out_dir = os.path.join(base, "Practicas", practice.slug(sheet["title"]))
        os.makedirs(out_dir, exist_ok=True)
        html_text = practice.to_html(sheet)
        html_path = os.path.join(out_dir, "practica.html")
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(html_text)
        pdf_path = os.path.join(out_dir, "practica.pdf")
        ok_pdf = _pdf(html_text, pdf_path)
        msg = "Escribí la hoja de la práctica «%s» con %d actividades, %d preguntas y rúbrica: %s" % (
            sheet["title"], len(sheet["activities"]), len(sheet["questions"]), pdf_path if ok_pdf else html_path)
        if practice.TOPICS[key]["needs"] == "smn" and folders:
            msg += ". Los datos de la estación están en %s." % "; ".join(folders)
        elif layers:
            msg += ". Los datos ya están cargados en el proyecto; guárdalo en esa carpeta para dárselo a los alumnos."
        elif codes:
            msg += ". No encontré capas cargadas de %s: revisa que la descarga haya terminado." % ", ".join(codes)
        return {"message": msg, "path": pdf_path if ok_pdf else html_path, "html": html_path, "folder": out_dir}

    return reg
