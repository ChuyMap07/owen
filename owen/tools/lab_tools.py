"""Herramientas del Laboratorio de SIG (las prácticas de clase de Chuy, generalizadas a cualquier dato):
marcadores espaciales, visibilidad por escala, escalas del proyecto, zoom a la resolución nativa, relaciones entre
tablas, formato condicional, alias de campos, diagramas, capa vacía para digitalizar, grados-minutos-segundos a
decimales, densidad de Kernel, reclasificar un ráster por límites, ráster a polígonos, tabla dinámica y tabla en
el layout. Todo se puede deshacer."""

import csv
import os
import re

from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer, QgsWkbTypes

from ..core import lab
from ..core.text import normalize, parse_color
from . import rkit
from .registry import RISK_EDIT, RISK_READ, RISK_VIEW, Param, ToolError

PALETTE = ["#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e", "#e6ab02", "#a6761d", "#666666"]


def _ftype(kind):
    try:
        from qgis.PyQt.QtCore import QVariant
        return {"int": QVariant.Int, "double": QVariant.Double, "str": QVariant.String,
                "long": QVariant.LongLong, "date": QVariant.Date}[kind]
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QMetaType
        return {"int": QMetaType.Type.Int, "double": QMetaType.Type.Double, "str": QMetaType.Type.QString,
                "long": QMetaType.Type.LongLong, "date": QMetaType.Type.QDate}[kind]


_TYPES = {"texto": "str", "text": "str", "string": "str", "cadena": "str", "str": "str",
          "entero": "int", "integer": "int", "int": "int", "numero entero": "int",
          "decimal": "double", "real": "double", "double": "double", "float": "double", "numero": "double",
          "fecha": "date", "date": "date", "entero64": "long", "integer64": "long"}


def _num(v, what="número"):
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"(?<=\d)[ ,](?=\d{3}\b)", "", str(v or "").strip())
    m = re.search(r"1\s*:\s*([\d.]+)", s)
    if m:
        s = m.group(1).replace(".", "")
    try:
        return float(s.replace(",", "."))
    except ValueError:
        raise ToolError("No entendí el %s «%s»." % (what, v))


def _scale_num(v):
    if v in (None, "", 0, "0"):
        return None
    sc = lab.scales_in(str(v))
    return float(sc[0]) if sc else _num(v, "valor de escala")


def register(qtools):  # noqa: C901 - una función por herramienta
    reg = qtools.registry

    def project():
        return QgsProject.instance()

    def _vector(ref):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsVectorLayer):
            raise ToolError("'%s' no es una capa vectorial." % lyr.name())
        return lyr

    def _raster(ref):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsRasterLayer):
            raise ToolError("'%s' no es un ráster." % lyr.name())
        return lyr

    def _add(lyr):
        project().addMapLayer(lyr)
        qtools.mark_result(lyr)
        lid = lyr.id()
        qtools._push_undo("capa '%s'" % lyr.name(), lambda: QgsProject.instance().removeMapLayer(lid))
        return lyr

    def _canvas():
        return qtools.active_canvas()

    def _layer_rect_in_canvas(lyr):
        from qgis.core import QgsCoordinateTransform
        canvas = _canvas()
        xf = QgsCoordinateTransform(lyr.crs(), canvas.mapSettings().destinationCrs(), project())
        return xf.transformBoundingBox(lyr.extent())

    # ------------------------------------------------------------------ marcadores espaciales
    @reg.tool("spatial_bookmark",
              "Marcadores espaciales del proyecto (Ver › Nuevo marcador espacial): action 'crear' guarda la vista "
              "actual (o la extensión de una capa, o centrada a una escala); 'ir' vuelve a un marcador; 'listar'; "
              "'borrar'.",
              [Param("action", "string", "crear | ir | listar | borrar", required=False, default="crear"),
               Param("name", "string", "nombre del marcador", required=False),
               Param("layer", "string", "crear con la extensión de esta capa (o de lo seleccionado en ella)",
                     required=False),
               Param("scale", "string", "escala del marcador (p. ej. 2000000 o 1:2 000 000)", required=False)],
              risk=RISK_VIEW, aliases={"accion": "action", "nombre": "name", "capa": "layer", "escala": "scale"})
    def spatial_bookmark(action="crear", name=None, layer=None, scale=None):
        from qgis.core import QgsBookmark, QgsReferencedRectangle
        mgr = project().bookmarkManager()
        act = normalize(str(action or "crear"))
        marks = mgr.bookmarks()
        if act.startswith(("list", "muestra", "cuales")):
            if not marks:
                return {"message": "El proyecto no tiene marcadores espaciales."}
            return {"message": "Marcadores: %s." % ", ".join("«%s»" % b.name() for b in marks),
                    "bookmarks": [b.name() for b in marks]}

        def find(n):
            hit = [b for b in marks if normalize(b.name()) == normalize(n or "")]
            if not hit and n:
                hit = [b for b in marks if normalize(n) in normalize(b.name())]
            if not hit:
                raise ToolError("No hay un marcador «%s». Marcadores: %s" % (
                    n, ", ".join(b.name() for b in marks) or "ninguno"))
            return hit[0]

        canvas = _canvas()
        if act.startswith(("ir", "ve", "vuel", "regres", "go", "zoom", "abre")):
            b = find(name)
            from qgis.core import QgsCoordinateTransform
            ext = b.extent()
            xf = QgsCoordinateTransform(ext.crs(), canvas.mapSettings().destinationCrs(), project())
            prev = canvas.extent()
            canvas.setExtent(xf.transformBoundingBox(ext))
            canvas.refresh()
            qtools._push_undo("vista del mapa", lambda: (canvas.setExtent(prev), canvas.refresh()))
            return {"message": "Volví al marcador «%s» (escala 1:%s)." % (b.name(), "{:,.0f}".format(canvas.scale()))}
        if act.startswith(("borr", "elim", "quit", "del")):
            b = find(name)
            mgr.removeBookmark(b.id())
            qtools._push_undo("marcador «%s»" % b.name(), lambda: mgr.addBookmark(b))
            return {"message": "Borré el marcador «%s»." % b.name()}
        # crear
        prev = canvas.extent()
        if layer:
            lyr = qtools.resolve_layer(layer)
            if isinstance(lyr, QgsVectorLayer) and lyr.selectedFeatureCount():
                canvas.zoomToSelected(lyr)
            else:
                canvas.setExtent(_layer_rect_in_canvas(lyr))
        sc = _scale_num(scale)
        if sc:
            canvas.zoomScale(sc)
        canvas.refresh()
        ext = canvas.extent()
        bname = (name or "").strip() or ("Vista %d" % (len(marks) + 1))
        b = QgsBookmark()
        b.setName(bname)
        b.setExtent(QgsReferencedRectangle(ext, canvas.mapSettings().destinationCrs()))
        bid = mgr.addBookmark(b)
        bid = bid[0] if isinstance(bid, tuple) else bid

        def undo():
            mgr.removeBookmark(bid)
            canvas.setExtent(prev)
            canvas.refresh()
        qtools._push_undo("marcador «%s»" % bname, undo)
        return {"message": "Creé el marcador espacial «%s» (escala 1:%s). Vuelve a él con «ve al marcador %s» o en "
                           "Ver › Administrador de marcadores espaciales." % (bname, "{:,.0f}".format(canvas.scale()),
                                                                             bname)}

    # ------------------------------------------------------------------ visibilidad por escala
    @reg.tool("set_scale_visibility",
              "Visibilidad dependiente de la escala de una capa (o de sus etiquetas): la capa sólo se dibuja entre "
              "dos escalas. min_scale = la escala MÁS ALEJADA a la que aún se ve (denominador mayor, p. ej. 1000000); "
              "max_scale = la MÁS CERCANA (denominador menor, p. ej. 50000). Sin escalas = quitar el límite.",
              [Param("layer", "string", "capa"),
               Param("min_scale", "string", "escala más alejada (p. ej. 2500000 o 1:2 500 000)", required=False),
               Param("max_scale", "string", "escala más cercana (p. ej. 100000 o 1:100 000)", required=False),
               Param("labels", "boolean", "aplicarlo a las etiquetas en vez de a la capa", required=False,
                     default=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "minimo": "min_scale", "maximo": "max_scale",
                                       "min": "min_scale", "max": "max_scale", "etiquetas": "labels"})
    def set_scale_visibility(layer, min_scale=None, max_scale=None, labels=False):
        lyr = qtools.resolve_layer(layer)
        lo, hi = _scale_num(min_scale), _scale_num(max_scale)
        if lo and hi and lo < hi:
            lo, hi = hi, lo          # el usuario los dio al revés: el mayor es el más alejado
        if labels:
            if not isinstance(lyr, QgsVectorLayer) or lyr.labeling() is None:
                raise ToolError("'%s' no tiene etiquetas. Ponlas primero (p. ej. «etiqueta %s con el nombre»)."
                                % (lyr.name(), lyr.name()))
            prev = lyr.labeling().clone()
            lab_ = lyr.labeling().clone()
            try:
                s = lab_.settings()
                s.scaleVisibility = bool(lo or hi)
                s.minimumScale = lo or 0
                s.maximumScale = hi or 0
                lab_.setSettings(s)
            except Exception as exc:  # noqa: BLE001 - etiquetado por reglas
                raise ToolError("Estas etiquetas son por reglas; ajusta la escala de cada regla en Propiedades › "
                                "Etiquetas (%s)." % exc)
            lyr.setLabeling(lab_)
            lyr.triggerRepaint()
            qtools._push_undo("escala de etiquetas de '%s'" % lyr.name(),
                              lambda: (lyr.setLabeling(prev), lyr.triggerRepaint()))
            what = "Las etiquetas de '%s'" % lyr.name()
        else:
            prev = (lyr.hasScaleBasedVisibility(), lyr.minimumScale(), lyr.maximumScale())
            lyr.setScaleBasedVisibility(bool(lo or hi))
            lyr.setMinimumScale(lo or 0)
            lyr.setMaximumScale(hi or 0)
            lyr.triggerRepaint()

            def undo():
                lyr.setScaleBasedVisibility(prev[0])
                lyr.setMinimumScale(prev[1])
                lyr.setMaximumScale(prev[2])
                lyr.triggerRepaint()
            qtools._push_undo("visibilidad por escala de '%s'" % lyr.name(), undo)
            what = "'%s'" % lyr.name()
        try:
            _canvas().refresh()
        except Exception:  # noqa: BLE001
            pass
        if not (lo or hi):
            return {"message": "%s ya se ve%s a cualquier escala." % (what, "n" if labels else "")}
        parts = []
        if lo:
            parts.append("desde 1:%s (más alejado no se ve)" % "{:,.0f}".format(lo))
        if hi:
            parts.append("hasta 1:%s (más cerca no se ve)" % "{:,.0f}".format(hi))
        return {"message": "%s sólo se dibuja%s %s. Escala actual del mapa: 1:%s." % (
            what, "n" if labels else "", " y ".join(parts), "{:,.0f}".format(_canvas().scale()))}

    # ------------------------------------------------------------------ escalas del proyecto
    @reg.tool("set_project_scales",
              "Escalas predefinidas del proyecto (Proyecto › Propiedades › Vista): agrega escalas a la lista del "
              "selector de escala, o la reemplaza.",
              [Param("scales", "array", "escalas, p. ej. [50000, 250000] o ['1:50 000']"),
               Param("replace", "boolean", "reemplazar la lista en vez de agregar", required=False, default=False)],
              risk=RISK_EDIT, aliases={"escalas": "scales", "scale": "scales", "reemplazar": "replace"})
    def set_project_scales(scales, replace=False):
        if not isinstance(scales, (list, tuple)):
            scales = lab.scales_in(str(scales)) or [scales]
        new = [float(_scale_num(s)) for s in scales if _scale_num(s)]
        if not new:
            raise ToolError("Dime las escalas, p. ej. 1:50 000.")
        vs = project().viewSettings()
        prev = (list(vs.mapScales()), vs.useProjectScales())
        current = [] if replace else list(prev[0])
        merged = sorted(set(current + new), reverse=True)
        vs.setMapScales(merged)
        vs.setUseProjectScales(True)

        def undo():
            vs.setMapScales(prev[0])
            vs.setUseProjectScales(prev[1])
        qtools._push_undo("escalas del proyecto", undo)
        return {"message": "Escalas del proyecto: %s (ya aparecen en el selector de escala de abajo)." % ", ".join(
            "1:%s" % "{:,.0f}".format(s) for s in merged)}

    # ------------------------------------------------------------------ zoom a la resolución nativa
    @reg.tool("zoom_native_resolution",
              "Zoom a la resolución nativa (100 %) de un ráster: un píxel de la imagen = un píxel de la pantalla. "
              "Dice la escala resultante y el tamaño del píxel en el terreno.",
              [Param("layer", "string", "capa ráster")], risk=RISK_VIEW, aliases={"capa": "layer", "raster": "layer"})
    def zoom_native_resolution(layer):
        from qgis.core import QgsCoordinateTransform, QgsRectangle
        lyr = _raster(layer)
        canvas = _canvas()
        prev = canvas.extent()
        dst = canvas.mapSettings().destinationCrs()
        xf = QgsCoordinateTransform(dst, lyr.crs(), project())
        center = xf.transform(canvas.extent().center()) if lyr.extent().contains(
            xf.transform(canvas.extent().center())) else lyr.extent().center()
        px, py = lyr.rasterUnitsPerPixelX(), lyr.rasterUnitsPerPixelY()
        w, h = canvas.width() or 800, canvas.height() or 600
        rect = QgsRectangle(center.x() - w * px / 2, center.y() - h * py / 2, center.x() + w * px / 2,
                            center.y() + h * py / 2)
        canvas.setExtent(QgsCoordinateTransform(lyr.crs(), dst, project()).transformBoundingBox(rect))
        canvas.refresh()
        qtools._push_undo("vista del mapa", lambda: (canvas.setExtent(prev), canvas.refresh()))
        unit = "°" if lyr.crs().isGeographic() else " m"
        return {"message": "Zoom a la resolución nativa de '%s': píxel de %s%s × %s%s; el mapa quedó a 1:%s. "
                           "A esta escala se ve todo su detalle sin inventar píxeles." % (
                               lyr.name(), "%.6g" % px, unit, "%.6g" % py, unit, "{:,.0f}".format(canvas.scale()))}

    # ------------------------------------------------------------------ relaciones entre tablas
    @reg.tool("add_table_relation",
              "Relación entre tablas (Proyecto › Propiedades › Relaciones), para vínculos uno a muchos: cada entidad "
              "de la capa madre (p. ej. estados) muestra en su formulario las entidades hijas que comparten la "
              "clave (p. ej. sus localidades). No copia datos (para uno a uno usa join_table).",
              [Param("parent", "string", "capa madre (el lado «uno»)"),
               Param("child", "string", "capa hija (el lado «muchos»)"),
               Param("parent_field", "string", "campo clave en la madre"),
               Param("child_field", "string", "campo clave en la hija (por defecto el mismo nombre)", required=False),
               Param("name", "string", "nombre de la relación", required=False)],
              risk=RISK_EDIT, aliases={"madre": "parent", "padre": "parent", "hija": "child", "layer": "parent",
                                       "table": "child", "field": "parent_field", "campo": "parent_field",
                                       "nombre": "name"})
    def add_table_relation(parent, child, parent_field, child_field=None, name=None):
        from qgis.core import QgsRelation
        par, chi = _vector(parent), _vector(child)
        pf = qtools._field(par, parent_field)
        cf = qtools._field(chi, child_field or parent_field)
        rel = QgsRelation()
        rel.setReferencingLayer(chi.id())
        rel.setReferencedLayer(par.id())
        rel.addFieldPair(cf, pf)
        rname = name or "%s → %s" % (par.name(), chi.name())
        rid = re.sub(r"\W+", "_", normalize(rname)) + "_owen"
        rel.setId(rid)
        rel.setName(rname)
        if not rel.isValid():
            raise ToolError("QGIS no aceptó la relación (%s)." % getattr(rel, "validationError", lambda: "")())
        mgr = project().relationManager()
        mgr.addRelation(rel)
        qtools._push_undo("relación «%s»" % rname, lambda: mgr.removeRelation(rid))
        keys = {}
        for f in chi.getFeatures():
            keys[f[cf]] = keys.get(f[cf], 0) + 1
        parents = [f[pf] for f in par.getFeatures()]
        linked = sum(1 for k in parents if k in keys)
        top = sorted(((keys.get(k, 0), k) for k in set(parents)), reverse=True)[:3]
        return {"message": "Relación «%s»: cada entidad de '%s' (%s) muestra sus entidades de '%s' (%s). %d de %d "
                           "tienen hijas; las que más: %s. Ábrela en la tabla de '%s' › vista de formulario." % (
                               rname, par.name(), pf, chi.name(), cf, linked, len(parents),
                               ", ".join("%s (%d)" % (k, n) for n, k in top), par.name())}

    # ------------------------------------------------------------------ formato condicional
    @reg.tool("set_conditional_format",
              "Formato condicional de la tabla de atributos: resalta con color de fondo/letra las filas (o las celdas "
              "de un campo) que cumplen una condición. Sólo cambia cómo se ve la tabla.",
              [Param("layer", "string", "capa"),
               Param("expression", "string", "condición QGIS, p. ej. \"TIPO\" = 'Arquidiócesis' (o usa field+values)",
                     required=False),
               Param("field", "string", "campo (con values: filas cuyo campo vale eso; sin expression: celdas)",
                     required=False),
               Param("values", "array", "valores del campo", required=False),
               Param("background", "string", "color de fondo", required=False, default="amarillo"),
               Param("text_color", "string", "color de la letra", required=False),
               Param("bold", "boolean", "negritas", required=False, default=False),
               Param("scope", "string", "fila | celda", required=False, default="fila"),
               Param("clear", "boolean", "quitar el formato condicional", required=False, default=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "condicion": "expression", "fondo": "background",
                                       "color": "background", "letra": "text_color", "campo": "field",
                                       "valores": "values", "negritas": "bold", "ambito": "scope"})
    def set_conditional_format(layer, expression=None, field=None, values=None, background="amarillo",
                               text_color=None, bold=False, scope="fila", clear=False):
        from qgis.core import QgsConditionalStyle
        from qgis.PyQt.QtGui import QColor, QFont
        lyr = _vector(layer)
        cs = lyr.conditionalStyles()
        prev_rows = list(cs.rowStyles())
        fld = qtools._field(lyr, field) if field else None
        prev_field = list(cs.fieldStyles(fld)) if fld else []
        if clear:
            cs.setRowStyles([])
            if fld:
                cs.setFieldStyles(fld, [])
            msg = "Quité el formato condicional de la tabla de '%s'." % lyr.name()
        else:
            if expression:
                rule = qtools.build_expression(lyr, expression=expression)
            elif fld and values:
                rule = qtools.build_expression(lyr, fld, values if isinstance(values, list) else [values])
            elif fld:
                rule = "@value IS NOT NULL"
            else:
                raise ToolError("Dime la condición (expression) o el campo y sus valores.")
            st = QgsConditionalStyle(rule)
            st.setName(rule[:60])
            bg = parse_color(background) if background else None
            if bg:
                st.setBackgroundColor(QColor(bg))
            if text_color and parse_color(text_color):
                st.setTextColor(QColor(parse_color(text_color)))
            if bold:
                f = QFont()
                f.setBold(True)
                st.setFont(f)
            cell = normalize(str(scope or "fila")).startswith(("cel", "campo", "valor")) and fld
            if cell:
                if fld and values and not expression:
                    vals = values if isinstance(values, list) else [values]
                    st.setRule(" OR ".join("@value = %s" % _quote(v) for v in vals))
                cs.setFieldStyles(fld, prev_field + [st])
            else:
                cs.setRowStyles(prev_rows + [st])
            n = len(qtools._feature_ids(lyr, rule)) if "@value" not in rule else None
            msg = "Formato condicional en la tabla de '%s': %s %s%s con fondo %s%s. Ábrela con «abre la tabla de " \
                  "%s»." % (lyr.name(), "celdas de " + fld if cell else "filas donde", "" if cell else rule,
                            (" (%d filas)" % n) if n is not None else "", background or "sin color",
                            (", letra " + text_color) if text_color else "", lyr.name())

        def undo():
            cs.setRowStyles(prev_rows)
            if fld:
                cs.setFieldStyles(fld, prev_field)
        qtools._push_undo("formato condicional de '%s'" % lyr.name(), undo)
        return {"message": msg}

    def _quote(v):
        from qgis.core import QgsExpression
        return QgsExpression.quotedValue(v)

    # ------------------------------------------------------------------ alias de campos
    @reg.tool("set_field_aliases",
              "Alias de campos (Propiedades › Formulario de atributos): el nombre que se ve en la tabla, el "
              "formulario y la leyenda, sin renombrar el campo del archivo. También oculta columnas de la tabla.",
              [Param("layer", "string", "capa"),
               Param("aliases", "object", "{\"campo\": \"alias\"}; alias vacío = quitar el alias", required=False),
               Param("hide", "array", "campos que se ocultan en la tabla de atributos", required=False),
               Param("show", "array", "campos que se vuelven a mostrar", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "alias": "aliases", "ocultar": "hide", "mostrar": "show"})
    def set_field_aliases(layer, aliases=None, hide=None, show=None):
        lyr = _vector(layer)
        done = []
        prev_alias = {f.name(): f.alias() for f in lyr.fields()}
        cfg = lyr.attributeTableConfig()
        prev_cfg = lyr.attributeTableConfig()
        for fname, alias in (aliases or {}).items():
            real = qtools._field(lyr, fname)
            idx = lyr.fields().indexOf(real)
            if alias:
                lyr.setFieldAlias(idx, str(alias))
                done.append("%s → «%s»" % (real, alias))
            else:
                lyr.removeFieldAlias(idx)
                done.append("%s sin alias" % real)
        changed_cols = []
        if hide or show:
            cols = cfg.columns()
            want_hide = {qtools._field(lyr, h) for h in (hide or [])}
            want_show = {qtools._field(lyr, s) for s in (show or [])}
            for c in cols:
                if c.name in want_hide:
                    c.hidden = True
                    changed_cols.append("oculté %s" % c.name)
                elif c.name in want_show:
                    c.hidden = False
                    changed_cols.append("mostré %s" % c.name)
            cfg.setColumns(cols)
            lyr.setAttributeTableConfig(cfg)
        if not done and not changed_cols:
            raise ToolError("Dime los alias ({campo: alias}) o los campos a ocultar/mostrar.")

        def undo():
            for n, a in prev_alias.items():
                i = lyr.fields().indexOf(n)
                if i >= 0:
                    if a:
                        lyr.setFieldAlias(i, a)
                    else:
                        lyr.removeFieldAlias(i)
            lyr.setAttributeTableConfig(prev_cfg)
        qtools._push_undo("alias de '%s'" % lyr.name(), undo)
        return {"message": "En '%s': %s. Se ve al abrir la tabla de atributos (los nombres del archivo no cambian)."
                           % (lyr.name(), "; ".join(done + changed_cols))}

    # ------------------------------------------------------------------ calculadora de campos
    @reg.tool("field_calculator",
              "Calculadora de campos REAL (se guarda en la capa, como Abrir calculadora de campos): crea el campo si "
              "no existe (texto, entero o decimal, con longitud y precisión) o actualiza uno existente, con una "
              "expresión QGIS para todas las entidades, las seleccionadas o las que cumplen 'where'. Ejemplos: "
              "\"NOM_SUE1\" || ' ' || \"NOM_SUB1\"; $area / 1000000; \"POB\" / \"AREA\"; "
              "if(\"POB\"/\"HOG\" < 3.5, 'Alrededor de 3', 'Alrededor de 4'); 'Cuerpo de agua'. Para un campo "
              "que no toque el archivo usa add_calculated_field.",
              [Param("layer", "string", "capa vectorial"),
               Param("field", "string", "campo a crear o actualizar"),
               Param("expression", "string", "expresión QGIS (los textos entre apóstrofes)"),
               Param("where", "string", "sólo donde se cumpla esta condición (o 'seleccion')", required=False),
               Param("type", "string", "texto | entero | decimal (campo nuevo; por omisión según el resultado)",
                     required=False),
               Param("length", "integer", "longitud (campo nuevo)", required=False),
               Param("precision", "integer", "decimales (campo nuevo decimal)", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "campo": "field", "name": "field", "expresion": "expression",
                                       "formula": "expression", "donde": "where", "filtro": "where", "tipo": "type",
                                       "longitud": "length", "precision_": "precision", "decimales": "precision"})
    def field_calculator(layer, field, expression, where=None, type=None, length=None, precision=None):
        from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsField
        lyr = _vector(layer)
        expr = QgsExpression(str(expression))
        if expr.hasParserError():
            raise ToolError("Expresión inválida: %s. Recuerda: campos entre comillas dobles (\"POB\") y textos "
                            "entre apóstrofes ('Cuerpo de agua')." % expr.parserErrorString())
        ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(lyr))
        da = None
        try:
            from qgis.core import QgsDistanceArea
            da = QgsDistanceArea()
            da.setSourceCrs(lyr.crs(), project().transformContext())
            da.setEllipsoid(project().ellipsoid() or "EPSG:7019")
            expr.setGeomCalculator(da)
            expr.setDistanceUnits(project().distanceUnits())
            expr.setAreaUnits(project().areaUnits())
        except Exception:  # noqa: BLE001
            pass
        if where and normalize(str(where)).startswith("selec"):
            ids = list(lyr.selectedFeatureIds())
            if not ids:
                raise ToolError("No hay nada seleccionado en '%s'." % lyr.name())
        elif where:
            ids = qtools._feature_ids(lyr, qtools.build_expression(lyr, expression=where))
        else:
            ids = [f.id() for f in lyr.getFeatures()]
        names = lyr.fields().names()
        real = next((n for n in names if normalize(n) == normalize(field)), None)
        was_editing = lyr.isEditable()
        if not was_editing and not lyr.startEditing():
            raise ToolError("'%s' no se puede editar (¿archivo de sólo lectura o formato sin escritura?)." % lyr.name())
        created = False
        if real is None:
            sample = None
            for f in lyr.getFeatures():
                ctx.setFeature(f)
                sample = expr.evaluate(ctx)
                if sample is not None:
                    break
            t = _TYPES.get(normalize(str(type or "")), None)
            if t is None:
                t = "str" if isinstance(sample, str) else "int" if isinstance(sample, bool) or (
                    isinstance(sample, int)) else "double"
            qf = QgsField(str(field)[:10] if lyr.dataProvider().storageType().lower().startswith("esri") else str(field),
                          _ftype(t))
            if length:
                qf.setLength(int(length))
            elif t == "str":
                qf.setLength(254 if lyr.dataProvider().storageType().lower().startswith("esri") else 0)
            if precision is not None:
                qf.setPrecision(int(precision))
            elif t == "double":
                qf.setLength(int(length or 20))
                qf.setPrecision(3)
            if not lyr.addAttribute(qf):
                lyr.rollBack() if not was_editing else None
                raise ToolError("No pude crear el campo '%s' en '%s'." % (field, lyr.name()))
            lyr.updateFields()
            real = qf.name()
            created = True
        idx = lyr.fields().indexOf(real)
        old = {}
        n_ok = errors = 0
        for f in lyr.getFeatures(ids):
            ctx.setFeature(f)
            v = expr.evaluate(ctx)
            if expr.hasEvalError():
                errors += 1
                continue
            old[f.id()] = f[real] if not created else None
            lyr.changeAttributeValue(f.id(), idx, v)
            n_ok += 1
        if not was_editing:
            if not lyr.commitChanges():
                errs = "; ".join(lyr.commitErrors()[:3])
                lyr.rollBack()
                raise ToolError("QGIS no pudo guardar los cambios en '%s': %s" % (lyr.name(), errs))

        def undo():
            ed = lyr.isEditable()
            if not ed:
                lyr.startEditing()
            if created:
                i = lyr.fields().indexOf(real)
                if i >= 0:
                    lyr.deleteAttribute(i)
            else:
                i = lyr.fields().indexOf(real)
                for fid, v in old.items():
                    lyr.changeAttributeValue(fid, i, v)
            if not ed:
                lyr.commitChanges()
        qtools._push_undo("campo '%s' de '%s'" % (real, lyr.name()), undo)
        sample_vals = []
        for f in lyr.getFeatures(ids[:3]):
            sample_vals.append(str(f[real]))
        return {"message": "%s el campo '%s' de '%s' con %s en %d entidad(es)%s%s. Ejemplos: %s." % (
            "Creé y llené" if created else "Actualicé", real, lyr.name(), expression, n_ok,
            (" (sólo donde %s)" % where) if where else "", (" — %d con error" % errors) if errors else "",
            ", ".join(sample_vals) or "—")}

    # ------------------------------------------------------------------ diagramas
    @reg.tool("set_diagrams",
              "Diagramas sobre cada entidad (Propiedades › Diagramas): pastel, barras o histograma con varios campos "
              "(p. ej. población rural y urbana, o hombres y mujeres). El tamaño puede ser fijo o proporcional a un "
              "campo (p. ej. población total). remove=true los quita.",
              [Param("layer", "string", "capa"),
               Param("fields", "array", "campos numéricos (una rebanada/barra por campo)", required=False),
               Param("kind", "string", "pastel | barras | histograma | texto", required=False, default="pastel"),
               Param("size_field", "string", "campo que define el tamaño (proporcional)", required=False),
               Param("max_size", "number", "tamaño máximo en mm (proporcional)", required=False, default=15),
               Param("size", "number", "tamaño fijo en mm (sin size_field)", required=False),
               Param("labels", "array", "nombre de cada campo en la leyenda", required=False),
               Param("colors", "array", "color de cada campo", required=False),
               Param("remove", "boolean", "quitar los diagramas", required=False, default=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "campos": "fields", "tipo": "kind", "type": "kind",
                                       "tamano": "size", "campo_tamano": "size_field", "etiquetas": "labels",
                                       "colores": "colors", "quitar": "remove", "max": "max_size"})
    def set_diagrams(layer, fields=None, kind="pastel", size_field=None, max_size=15, size=None, labels=None,
                     colors=None, remove=False):
        from qgis.core import (QgsDiagramLayerSettings, QgsDiagramSettings, QgsHistogramDiagram,
                               QgsLinearlyInterpolatedDiagramRenderer, QgsPieDiagram, QgsSingleCategoryDiagramRenderer,
                               QgsStackedBarDiagram, QgsTextDiagram)
        from qgis.PyQt.QtCore import QSizeF
        from qgis.PyQt.QtGui import QColor
        lyr = _vector(layer)
        prev_r = lyr.diagramRenderer().clone() if lyr.diagramRenderer() else None
        prev_s = QgsDiagramLayerSettings(lyr.diagramLayerSettings()) if lyr.diagramLayerSettings() else None

        def undo():
            lyr.setDiagramRenderer(prev_r.clone() if prev_r else None)
            if prev_s is not None:
                lyr.setDiagramLayerSettings(prev_s)
            lyr.triggerRepaint()
        if remove:
            lyr.setDiagramRenderer(None)
            lyr.triggerRepaint()
            qtools._push_undo("diagramas de '%s'" % lyr.name(), undo)
            return {"message": "Quité los diagramas de '%s'." % lyr.name()}
        if isinstance(fields, (list, tuple)):
            fields = ", ".join(str(f) for f in fields)
        fields = [f for f in re.split(r"[,;]| y ", fields or "") if f.strip()]
        flds = [qtools._field(lyr, f.strip()) for f in fields]
        if not flds:
            raise ToolError("Dime los campos del diagrama (p. ej. población rural y urbana).")
        k = normalize(str(kind or "pastel"))
        diag = (QgsHistogramDiagram() if k.startswith(("hist", "barra")) and not k.startswith("barras apil")
                else QgsStackedBarDiagram() if k.startswith(("apil", "barras apil"))
                else QgsTextDiagram() if k.startswith("tex") else QgsPieDiagram())
        ds = QgsDiagramSettings()
        ds.enabled = True
        ds.categoryAttributes = ['"%s"' % f for f in flds]
        labs = list(labels or [])
        ds.categoryLabels = [str(labs[i]) if i < len(labs) and labs[i] else f for i, f in enumerate(flds)]
        cols = list(colors or [])
        ds.categoryColors = [QColor(parse_color(cols[i]) or PALETTE[i % len(PALETTE)]) if i < len(cols)
                             else QColor(PALETTE[i % len(PALETTE)]) for i in range(len(flds))]
        ds.penColor = QColor("#ffffff")
        ds.penWidth = 0.2
        try:
            ds.opacity = 1.0
        except Exception:  # noqa: BLE001
            pass
        if size_field:
            sf = qtools._field(lyr, size_field)
            vals = [float(f[sf]) for f in lyr.getFeatures() if isinstance(f[sf], (int, float))]
            ren = QgsLinearlyInterpolatedDiagramRenderer()
            ren.setDiagram(diag)
            ren.setDiagramSettings(ds)
            ren.setClassificationField(sf)
            ren.setLowerValue(0)
            ren.setUpperValue(max(vals) if vals else 1)
            ren.setLowerSize(QSizeF(0, 0))
            m = float(max_size or 15)
            ren.setUpperSize(QSizeF(m, m))
            how = "tamaño proporcional a %s (máximo %g mm)" % (sf, m)
        else:
            s = float(size or 8)
            ds.size = QSizeF(s, s)
            ren = QgsSingleCategoryDiagramRenderer()
            ren.setDiagram(diag)
            ren.setDiagramSettings(ds)
            how = "tamaño fijo de %g mm" % s
        try:
            ren.setAttributeLegend(True)
        except Exception:  # noqa: BLE001
            pass
        lyr.setDiagramRenderer(ren)
        dls = QgsDiagramLayerSettings()
        for name in ("OverPoint", "AroundPoint"):
            p = getattr(QgsDiagramLayerSettings, name, None)
            if p is None:
                p = getattr(getattr(QgsDiagramLayerSettings, "Placement", None), name, None)
            if p is not None:
                dls.setPlacement(p)
                break
        lyr.setDiagramLayerSettings(dls)
        lyr.triggerRepaint()
        qtools._push_undo("diagramas de '%s'" % lyr.name(), undo)
        qtools._refresh(lyr)
        kname = {"QgsPieDiagram": "pastel", "QgsHistogramDiagram": "barras", "QgsStackedBarDiagram":
                 "barras apiladas", "QgsTextDiagram": "texto"}.get(type(diag).__name__, "pastel")
        return {"message": "Puse diagramas de %s en '%s' con %s, %s. Aparecen en la leyenda; para que se vean dos "
                           "diagramas encimados, duplica la capa y pon los otros en la copia." % (
                               kname, lyr.name(), ", ".join(ds.categoryLabels), how)}

    # ------------------------------------------------------------------ capa vacía
    @reg.tool("create_empty_layer",
              "Crea una capa nueva VACÍA (shapefile o GeoPackage) de puntos, líneas o polígonos, con su SRC y sus "
              "campos, lista para digitalizar a mano (queda en modo edición).",
              [Param("name", "string", "nombre de la capa/archivo"),
               Param("geometry", "string", "puntos | lineas | poligonos"),
               Param("crs", "string", "SRC, p. ej. EPSG:6372 (por defecto el del proyecto)", required=False),
               Param("fields", "array", "campos [{\"name\": \"nombre\", \"type\": \"texto|entero|decimal|fecha\", "
                     "\"length\": 50}]", required=False),
               Param("format", "string", "shp | gpkg", required=False, default="gpkg"),
               Param("folder", "string", "carpeta (por defecto la del proyecto o Documentos)", required=False)],
              risk=RISK_EDIT, aliases={"nombre": "name", "geometria": "geometry", "tipo": "geometry", "src": "crs",
                                       "campos": "fields", "formato": "format", "carpeta": "folder"})
    def create_empty_layer(name, geometry, crs=None, fields=None, format="gpkg", folder=None):
        from qgis.core import QgsCoordinateReferenceSystem, QgsField, QgsFields, QgsVectorFileWriter
        g = normalize(str(geometry or ""))
        wkb = (QgsWkbTypes.Point if g.startswith(("punt", "point", "pt")) else
               QgsWkbTypes.LineString if g.startswith(("lin", "line")) else
               QgsWkbTypes.Polygon if g.startswith(("pol", "area")) else None)
        if wkb is None:
            raise ToolError("Tipo de geometría: puntos, lineas o poligonos.")
        crs_obj = QgsCoordinateReferenceSystem(str(crs)) if crs else project().crs()
        if not crs_obj.isValid():
            raise ToolError("No reconozco el SRC '%s' (usa algo como EPSG:6372)." % crs)
        flds = QgsFields()
        for f in fields or [{"name": "id", "type": "entero"}]:
            if isinstance(f, str):
                f = {"name": f, "type": "texto"}
            t = _TYPES.get(normalize(str(f.get("type", "texto"))), "str")
            qf = QgsField(str(f.get("name", "campo"))[:10 if normalize(str(format)) == "shp" else 60], _ftype(t))
            if f.get("length"):
                qf.setLength(int(f["length"]))
            if f.get("precision") is not None:
                qf.setPrecision(int(f["precision"]))
            flds.append(qf)
        ext = "shp" if normalize(str(format or "gpkg")).startswith(("shp", "shape")) else "gpkg"
        folder = folder or project().homePath() or os.path.join(os.path.expanduser("~"), "Documents")
        if not os.path.isdir(folder):
            folder = os.path.expanduser("~")
        safe = re.sub(r"[^\w\-]+", "_", name).strip("_") or "capa_nueva"
        path = os.path.join(folder, "%s.%s" % (safe, ext))
        i = 2
        while os.path.exists(path):
            path = os.path.join(folder, "%s_%d.%s" % (safe, i, ext))
            i += 1
        opts = QgsVectorFileWriter.SaveVectorOptions()
        opts.driverName = "ESRI Shapefile" if ext == "shp" else "GPKG"
        opts.fileEncoding = "UTF-8"
        try:
            writer = QgsVectorFileWriter.create(path, flds, wkb, crs_obj, project().transformContext(), opts)
        except Exception as exc:  # noqa: BLE001
            raise ToolError("No pude crear el archivo: %s" % exc)
        if writer.hasError():
            raise ToolError("No pude crear el archivo: %s" % writer.errorMessage())
        del writer
        lyr = QgsVectorLayer(path, name, "ogr")
        if not lyr.isValid():
            raise ToolError("Se creó %s pero QGIS no lo abre." % path)
        _add(lyr)
        lyr.startEditing()
        try:
            qtools.iface.setActiveLayer(lyr)
        except Exception:  # noqa: BLE001
            pass
        gname = {QgsWkbTypes.Point: "puntos", QgsWkbTypes.LineString: "líneas"}.get(wkb, "polígonos")
        return {"message": "Creé la capa vacía de %s '%s' (%s, %s) en %s con los campos %s. Ya está en modo "
                           "edición: usa «Añadir %s» de la barra de Digitalización y guarda al terminar." % (
                               gname, name, ext.upper(), crs_obj.authid(), path,
                               ", ".join(f.name() for f in flds), "punto" if gname == "puntos" else
                               "línea" if gname == "líneas" else "polígono"),
                "layers": [lyr.name()]}

    # ------------------------------------------------------------------ grados-minutos-segundos
    @reg.tool("dms_to_decimal",
              "Convierte coordenadas escritas como texto en grados-minutos-segundos (p. ej. 37°34'00\"N 126°58'41\"E, "
              "o un campo de latitud y otro de longitud) a grados decimales en campos nuevos LAT y LON, y con "
              "make_points crea la capa de puntos (EPSG:4326).",
              [Param("layer", "string", "capa o tabla con las coordenadas en texto"),
               Param("field", "string", "campo con las dos coordenadas juntas", required=False),
               Param("lat_field", "string", "campo con la latitud (si vienen separadas)", required=False),
               Param("lon_field", "string", "campo con la longitud (si vienen separadas)", required=False),
               Param("west", "boolean", "longitudes al oeste aunque no digan W/O (México: sí)", required=False,
                     default=False),
               Param("south", "boolean", "latitudes al sur aunque no digan S", required=False, default=False),
               Param("make_points", "boolean", "crear la capa de puntos", required=False, default=True)],
              risk=RISK_EDIT, aliases={"capa": "layer", "tabla": "layer", "campo": "field", "latitud": "lat_field",
                                       "longitud": "lon_field", "oeste": "west", "sur": "south",
                                       "puntos": "make_points"})
    def dms_to_decimal(layer, field=None, lat_field=None, lon_field=None, west=False, south=False, make_points=True):
        from qgis.core import QgsFeature, QgsField, QgsGeometry, QgsPointXY
        src = _vector(layer)
        if not field and not (lat_field and lon_field):
            guess = [f.name() for f in src.fields() if not f.isNumeric()]
            sample = next(src.getFeatures(), None)
            field = next((n for n in guess if sample is not None and lab.lat_lon(sample[n] or "")), None)
            if not field:
                raise ToolError("Dime el campo con las coordenadas (o lat_field y lon_field).")
        fld = qtools._field(src, field) if field else None
        la = qtools._field(src, lat_field) if lat_field else None
        lo = qtools._field(src, lon_field) if lon_field else None
        geom = "Point" if make_points else "None"
        out = QgsVectorLayer("%s?crs=EPSG:4326" % geom, "%s (coordenadas)" % src.name(), "memory")
        pr = out.dataProvider()
        pr.addAttributes(src.fields().toList() + [QgsField("LAT", _ftype("double")), QgsField("LON", _ftype("double"))])
        out.updateFields()
        feats, bad = [], []
        for f in src.getFeatures():
            if fld:
                ll = lab.lat_lon(f[fld], west=west, south=south)
            else:
                a, b = lab.one_angle(f[la], negative=south), lab.one_angle(f[lo], negative=west)
                ll = (a, b) if a is not None and b is not None else None
            if ll is None:
                bad.append(str(f.id()))
                continue
            nf = QgsFeature(out.fields())
            nf.setAttributes(list(f.attributes()) + [ll[0], ll[1]])
            if make_points:
                nf.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(ll[1], ll[0])))
            feats.append(nf)
        if not feats:
            raise ToolError("No pude leer ninguna coordenada de '%s'. Ejemplo del formato que entiendo: "
                            "37°34'00\"N 126°58'41\"E." % (fld or "%s/%s" % (la, lo)))
        pr.addFeatures(feats)
        out.updateExtents()
        _add(out)
        ex = feats[0]
        return {"message": "Convertí %d coordenadas a grados decimales (campos LAT y LON) en '%s'%s. Ejemplo: %.5f, "
                           "%.5f (= grados + minutos/60 + segundos/3600; negativo al oeste y al sur).%s" % (
                               len(feats), out.name(), " como puntos en EPSG:4326" if make_points else "",
                               ex["LAT"], ex["LON"],
                               (" No entendí %d registro(s)." % len(bad)) if bad else ""),
                "layers": [out.name()]}

    # ------------------------------------------------------------------ densidad de Kernel
    @reg.tool("kernel_density",
              "Densidad de Kernel (mapa de calor como ráster) de una capa de puntos, opcionalmente ponderada por un "
              "campo (p. ej. población): radio de búsqueda y tamaño de píxel en metros. Resultado en unidades por km² "
              "(p. ej. habitantes/km²). Con mask lo recorta a un contorno.",
              [Param("layer", "string", "capa de puntos"),
               Param("radius", "number", "radio de búsqueda (m; o km con unit)"),
               Param("pixel_size", "number", "tamaño del píxel (m)", required=False),
               Param("weight_field", "string", "campo de peso (p. ej. población)", required=False),
               Param("unit", "string", "m | km (radio y píxel)", required=False, default="m"),
               Param("mask", "string", "capa de polígonos para recortar", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "radio": "radius", "pixel": "pixel_size", "peso": "weight_field",
                                       "field": "weight_field", "campo": "weight_field", "unidad": "unit",
                                       "recorte": "mask", "clip": "mask"})
    def kernel_density(layer, radius, pixel_size=None, weight_field=None, unit="m", mask=None):
        import processing
        import numpy as np
        from osgeo import gdal
        pts = _vector(layer)
        if pts.geometryType() != QgsWkbTypes.PointGeometry:
            raise ToolError("La densidad de Kernel necesita una capa de puntos; '%s' no lo es." % pts.name())
        k = 1000.0 if normalize(str(unit or "m")).startswith("k") else 1.0
        r = _num(radius, "radio") * k
        px = _num(pixel_size, "tamaño de píxel") * k if pixel_size else max(r / 20.0, 1.0)
        work = pts
        note = ""
        if pts.crs().isGeographic():
            from qgis.core import QgsCoordinateReferenceSystem
            lon = pts.extent().center().x()
            utm = QgsCoordinateReferenceSystem("EPSG:%d" % (32600 + int((lon + 180) // 6) + 1))
            work = processing.run("native:reprojectlayer", {"INPUT": pts, "TARGET_CRS": utm,
                                                            "OUTPUT": "memory:"})["OUTPUT"]
            note = " La capa estaba en grados: la medí en %s." % utm.authid()
        wf = qtools._field(pts, weight_field) if weight_field else None
        tmp = rkit.tmp(".tif")
        params = {"INPUT": work, "RADIUS": r, "RADIUS_FIELD": None, "PIXEL_SIZE": px, "WEIGHT_FIELD": wf,
                  "KERNEL": 0, "DECAY": 0, "OUTPUT_VALUE": 1, "OUTPUT": tmp}
        rkit.run("qgis:heatmapkerneldensityestimation", params)
        # «Escalado»: densidad por unidad de área del SRC (m²) → por km²
        ds = gdal.Open(tmp)
        a = ds.GetRasterBand(1).ReadAsArray().astype("float64") * 1e6
        name = "Densidad Kernel %s%s" % (pts.name(), (" (%s)" % wf) if wf else "")
        if mask:
            # recorte en el mismo proceso (sin gdalwarp externo): fuera del contorno = sin dato
            inside = rkit.geom_mask(ds, _vector(mask)) > 0
            a = np.where(inside, a, np.nan)
            name += " recortada"
        path = rkit.out_path(name)
        rkit.write_like(ds, a.astype("float32"), path, nodata=-9999)
        ds = None
        lyr = QgsRasterLayer(path, name)
        if not lyr.isValid():
            raise ToolError("No pude abrir el resultado de la densidad.")
        _add(lyr)
        dsv = gdal.Open(path)
        vals = dsv.GetRasterBand(1).ReadAsArray()
        dsv = None
        vals = vals[vals > -9999]
        try:
            reg.execute("set_raster_style", {"layer": lyr.id(), "ramp": "YlOrRd", "classes": 6})
        except ToolError:
            pass
        what = ("%s por km²" % wf) if wf else "puntos por km²"
        return {"message": "Densidad de Kernel de '%s'%s: radio %s, píxel %s. Valores de %s a %s %s (cuártica)."
                           "%s%s" % (pts.name(), (" ponderada por %s" % wf) if wf else "",
                                     _dist(r), _dist(px), "{:,.2f}".format(float(np.nanmin(vals))) if vals.size else "0",
                                     "{:,.2f}".format(float(np.nanmax(vals))) if vals.size else "0", what,
                                     (" Recortada con '%s'." % mask) if mask else "", note),
                "layers": [lyr.name()]}

    def _dist(m):
        return ("%g km" % (m / 1000.0)) if m >= 1000 else ("%g m" % m)

    # ------------------------------------------------------------------ reclasificar ráster
    @reg.tool("reclassify_raster",
              "Reclasifica un ráster en clases por límites (Reclasificar por tabla): cada rango de valores pasa a ser "
              "1, 2, 3… (generalización: de continuo a discreto). breaks = límites, p. ej. [50, 200, 1000, 5000] da "
              "5 clases (<50, 50-200, …, >5000). Crea un ráster nuevo con leyenda.",
              [Param("layer", "string", "capa ráster"),
               Param("breaks", "array", "límites de clase en orden"),
               Param("labels", "array", "nombre de cada clase (opcional)", required=False),
               Param("ramp", "string", "colores (YlOrRd, Greens…)", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "raster": "layer", "limites": "breaks", "cortes": "breaks",
                                       "clases": "breaks", "etiquetas": "labels", "rampa": "ramp"})
    def reclassify_raster(layer, breaks, labels=None, ramp=None):
        import numpy as np
        from osgeo import gdal
        from qgis.core import QgsStyle
        src = _raster(layer)
        if isinstance(breaks, (list, tuple)) and any(not isinstance(b, (int, float)) for b in breaks):
            breaks = ", ".join(str(b) for b in breaks)
        auto_k = None
        if isinstance(breaks, str):
            ak = re.match(r"^\s*(?:auto\w*|cuantil\w*|quantil\w*|(\d+)\s*clases)\s*$", normalize(breaks))
            if ak:
                auto_k = int(ak.group(1) or 5)
                breaks = []
            else:
                breaks = lab.parse_breaks(breaks)
        ds = rkit.open_ds(src)
        b = ds.GetRasterBand(1)
        a = b.ReadAsArray().astype("float64")
        nd = b.GetNoDataValue()
        valid = np.isfinite(a) if nd is None else (a != nd) & np.isfinite(a)
        if auto_k:
            sample = a[valid]
            if sample.size > 200000:
                sample = sample[:: int(sample.size // 200000) + 1]
            breaks = lab.auto_breaks(sample.tolist(), auto_k)
        lims = sorted(float(b) for b in breaks or [])
        if not lims:
            raise ToolError("Dime los límites de clase, p. ej. 50, 200, 1000, 5000.")
        out = np.zeros(a.shape, dtype="int16")
        out[valid] = np.digitize(a[valid], lims, right=True) + 1
        name = "%s reclasificado" % src.name()
        path = rkit.out_path(name)
        rkit.write_like(ds, out, path, nodata=0, dtype=gdal.GDT_Int16)
        n = len(lims) + 1
        auto = []
        for i in range(n):
            if i == 0:
                auto.append("≤ %s" % _fmt(lims[0]))
            elif i == n - 1:
                auto.append("> %s" % _fmt(lims[-1]))
            else:
                auto.append("%s – %s" % (_fmt(lims[i - 1]), _fmt(lims[i])))
        labs = [str(labels[i]) if labels and i < len(labels) and labels[i] else auto[i] for i in range(n)]
        lyr = QgsRasterLayer(path, name)
        if not lyr.isValid():
            raise ToolError("No pude abrir el ráster reclasificado.")
        cr = QgsStyle.defaultStyle().colorRamp(ramp or "YlOrRd") or QgsStyle.defaultStyle().colorRamp("Spectral")
        colors = [cr.color(i / max(1, n - 1)).name() for i in range(n)]
        rkit.paletted(lyr, list(range(1, n + 1)), labs, colors)
        _add(lyr)
        px = rkit.pixel_area_m2(ds)
        counts = [int((out == i).sum()) for i in range(1, n + 1)]
        parts = ["%d = %s (%s)" % (i + 1, labs[i], rkit.fmt_ha(counts[i] * px / 1e4)) for i in range(n)]
        return {"message": "Reclasifiqué '%s' en %d clases: %s. Ráster nuevo '%s' (los valores originales se "
                           "pierden: cada píxel queda con el número de su clase)." % (src.name(), n, "; ".join(parts),
                                                                                       lyr.name()),
                "layers": [lyr.name()], "path": path}

    def _fmt(v):
        if v == int(v) or abs(v) >= 100:
            return "{:,.0f}".format(v)
        return "{:,.2f}".format(v) if abs(v) >= 1 else "%.2g" % v

    # ------------------------------------------------------------------ ráster a polígonos
    @reg.tool("raster_to_polygons",
              "Convierte un ráster de clases (p. ej. reclasificado) a polígonos (Ráster › Conversión › Poligonizar): "
              "un polígono por mancha de píxeles iguales, con el valor en el campo DN; dissolve=true une los de la "
              "misma clase. Para imágenes o mapas escaneados usa vectorize_image.",
              [Param("layer", "string", "capa ráster"),
               Param("field", "string", "nombre del campo con el valor", required=False, default="DN"),
               Param("dissolve", "boolean", "un solo multipolígono por clase", required=False, default=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "raster": "layer", "campo": "field", "disolver": "dissolve"})
    def raster_to_polygons(layer, field="DN", dissolve=False):
        from osgeo import gdal, ogr, osr
        src = _raster(layer)
        fname = (field or "DN")[:10]
        gpkg = rkit.out_path("%s poligonos" % src.name(), ".gpkg")
        ds = gdal.Open(rkit.source_path(src))
        band = ds.GetRasterBand(1)
        drv = ogr.GetDriverByName("GPKG")
        out = drv.CreateDataSource(gpkg)
        srs = osr.SpatialReference(wkt=ds.GetProjection()) if ds.GetProjection() else None
        ol = out.CreateLayer("poligonos", srs, ogr.wkbPolygon)
        ol.CreateField(ogr.FieldDefn(fname, ogr.OFTInteger))
        out.StartTransaction()
        gdal.Polygonize(band, band.GetMaskBand(), ol, 0, [], callback=None)
        out.CommitTransaction()
        out = None
        ds = None
        out_src = gpkg
        if dissolve:
            import processing
            out_src = processing.run("native:dissolve", {"INPUT": gpkg, "FIELD": [fname],
                                                         "OUTPUT": rkit.out_path("%s clases" % src.name(),
                                                                                 ".gpkg")})["OUTPUT"]
        lyr = QgsVectorLayer(out_src, "%s (polígonos)" % src.name(), "ogr")
        if not lyr.isValid():
            raise ToolError("No pude abrir los polígonos.")
        # etiquetas de clase del ráster (reclasificado) → campo «clase»
        names = {}
        try:
            for c in src.renderer().classes():
                names[int(c.value)] = c.label
        except Exception:  # noqa: BLE001
            pass
        _add(lyr)
        if names:
            try:
                reg.execute("add_calculated_field", {"layer": lyr.id(), "name": "clase", "expression":
                            "CASE %s END" % " ".join("WHEN \"%s\" = %d THEN '%s'" % (fname, k, str(v).replace("'", "''"))
                                                     for k, v in names.items())})
            except ToolError:
                pass
        try:
            reg.execute("set_categorized_style", {"layer": lyr.id(), "field": "clase" if names else fname,
                                                  "ramp": "YlOrRd"})
        except ToolError:
            pass
        return {"message": "Convertí '%s' a %d polígonos%s en '%s'; el valor de cada píxel quedó en el campo %s%s." % (
            src.name(), lyr.featureCount(), " (uno por clase)" if dissolve else "", lyr.name(), fname,
            " y su nombre en «clase»" if names else ""), "layers": [lyr.name()]}

    # ------------------------------------------------------------------ tabla dinámica
    @reg.tool("pivot_table",
              "Tabla resumen de doble entrada (como Group Stats o una tabla dinámica): filas = valores de un campo, "
              "columnas = valores de otro, celdas = conteo (o suma/promedio de un campo numérico), con totales. Crea "
              "una tabla en el proyecto (para ponerla en un layout) y un CSV.",
              [Param("layer", "string", "capa"),
               Param("row_field", "string", "campo de las filas (p. ej. tipo de escuela)"),
               Param("column_field", "string", "campo de las columnas (p. ej. entidad)"),
               Param("value_field", "string", "campo numérico (vacío = contar)", required=False),
               Param("stat", "string", "conteo | suma | media | minimo | maximo", required=False, default="conteo"),
               Param("name", "string", "nombre de la tabla", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "filas": "row_field", "rows": "row_field",
                                       "columnas": "column_field", "columns": "column_field", "valor": "value_field",
                                       "estadistica": "stat", "nombre": "name", "group_field": "row_field"})
    def pivot_table(layer, row_field, column_field, value_field=None, stat="conteo", name=None):
        from qgis.core import QgsFeature, QgsField
        src = _vector(layer)
        rf, cf = qtools._field(src, row_field), qtools._field(src, column_field)
        vf = qtools._field(src, value_field) if value_field else None
        rows = [{rf: f[rf], cf: f[cf], **({vf: f[vf]} if vf else {})} for f in src.getFeatures()]
        cols, table, totals = lab.pivot(rows, rf, cf, vf, stat)
        if not table:
            raise ToolError("'%s' no tiene datos en %s y %s." % (src.name(), rf, cf))
        tname = name or "Resumen %s por %s y %s" % (src.name(), rf, cf)
        out = QgsVectorLayer("None", tname, "memory")
        pr = out.dataProvider()
        safe = [re.sub(r"[^\w]+", "_", str(c))[:30] or "col" for c in cols]
        is_int = normalize(stat or "conteo").startswith("cont")
        pr.addAttributes([QgsField(rf[:30], _ftype("str"))] +
                         [QgsField(s, _ftype("int" if is_int else "double")) for s in safe] +
                         [QgsField("Total", _ftype("int" if is_int else "double"))])
        out.updateFields()
        feats = []
        for r, vals, tot in table + [("Total", totals, sum(totals))]:
            f = QgsFeature(out.fields())
            f.setAttributes([r] + list(vals) + [tot])
            feats.append(f)
        pr.addFeatures(feats)
        for i, c in enumerate(cols):
            out.setFieldAlias(i + 1, str(c))
        _add(out)
        csv_path = rkit.out_path(tname, ".csv")
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow([rf] + [str(c) for c in cols] + ["Total"])
            for r, vals, tot in table + [("Total", totals, sum(totals))]:
                w.writerow([r] + list(vals) + [tot])
        preview = "\n".join("%s: %s" % (r, ", ".join("%s %s" % (c, v) for c, v in zip(cols, vals) if v))
                            for r, vals, _t in table[:8])
        return {"message": "Tabla resumen '%s' (%d filas × %d columnas, %s%s). CSV: %s.\n%s" % (
            tname, len(table), len(cols), stat or "conteo", (" de " + vf) if vf else "", csv_path, preview),
            "layers": [out.name()], "csv": csv_path}

    # ------------------------------------------------------------------ tabla en el layout
    @reg.tool("add_layout_table",
              "Pone en el layout la tabla de atributos de una capa o tabla (p. ej. una tabla resumen), con título y "
              "fuente opcionales debajo. Para ordenarla usa sort_field.",
              [Param("layer", "string", "capa o tabla"),
               Param("layout", "string", "layout (vacío = el actual o uno nuevo)", required=False),
               Param("title", "string", "título encima de la tabla", required=False),
               Param("source", "string", "texto de la fuente debajo", required=False),
               Param("columns", "array", "columnas a mostrar (vacío = todas)", required=False),
               Param("sort_field", "string", "ordenar por este campo", required=False),
               Param("max_rows", "integer", "máximo de filas", required=False, default=40)],
              risk=RISK_EDIT, aliases={"capa": "layer", "tabla": "layer", "titulo": "title", "fuente": "source",
                                       "columnas": "columns", "ordenar": "sort_field"})
    def add_layout_table(layer, layout=None, title=None, source=None, columns=None, sort_field=None, max_rows=40):
        from qgis.core import (QgsLayoutFrame, QgsLayoutItemAttributeTable, QgsLayoutPoint, QgsLayoutSize,
                               QgsLayoutTableColumn)
        from .layout_tools import _mm, _page_size_mm, resolve_layout
        lyr = _vector(layer)
        mgr = project().layoutManager()
        if not mgr.printLayouts():
            reg.execute("create_layout", {"name": layout or "Tabla", "size": "carta"})
        lay = resolve_layout(layout)
        pw, ph = _page_size_mm(lay.pageCollection().pages()[0])
        table = QgsLayoutItemAttributeTable.create(lay)
        table.setVectorLayer(lyr)
        table.setMaximumNumberOfFeatures(int(max_rows or 40))
        if columns:
            keep = [qtools._field(lyr, c) for c in columns]
            cols = []
            for fname in keep:
                c = QgsLayoutTableColumn()
                c.setAttribute(fname)
                idx = lyr.fields().indexOf(fname)
                c.setHeading(lyr.attributeDisplayName(idx))
                cols.append(c)
            try:
                table.setColumns(cols)
            except Exception:  # noqa: BLE001
                pass
        else:
            try:
                for c in table.columns():
                    idx = lyr.fields().indexOf(c.attribute())
                    if idx >= 0:
                        c.setHeading(lyr.attributeDisplayName(idx))
            except Exception:  # noqa: BLE001
                pass
        if sort_field:
            try:
                sf = qtools._field(lyr, sort_field)
                for c in table.columns():
                    if c.attribute() == sf:
                        c.setSortOrder(0)
                        c.setSortByRank(1)
            except Exception:  # noqa: BLE001
                pass
        lay.addMultiFrame(table)
        frame = QgsLayoutFrame(lay, table)
        top = 30.0 if title else 15.0
        frame.attemptMove(QgsLayoutPoint(15.0, top, _mm()))
        frame.attemptResize(QgsLayoutSize(pw - 30.0, ph - top - 30.0, _mm()))
        table.addFrame(frame)
        table.refresh()
        added = [frame]
        if title:
            reg.execute("add_layout_label", {"layout": lay.name(), "text": title, "font_size": 14, "bold": True,
                                             "x_mm": 15, "y_mm": 12, "item_id": "Título de la tabla"})
        if source:
            reg.execute("add_layout_label", {"layout": lay.name(), "text": source if normalize(source).startswith(
                "fuente") else "Fuente: %s" % source, "font_size": 8, "x_mm": 15, "y_mm": ph - 22,
                "item_id": "Fuente de la tabla"})

        def undo():
            try:
                lay.removeMultiFrame(table)
            except Exception:  # noqa: BLE001
                for fr in added:
                    lay.removeLayoutItem(fr)
        qtools._push_undo("tabla en '%s'" % lay.name(), undo)
        return {"message": "Puse la tabla de '%s' (%d filas) en el layout '%s'%s%s. Ajusta columnas y formato en "
                           "Propiedades del elemento › Atributos." % (
                               lyr.name(), min(lyr.featureCount(), int(max_rows or 40)), lay.name(),
                               (" con el título «%s»" % title) if title else "",
                               (" y la fuente" if source else ""))}

    return reg
