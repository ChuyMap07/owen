"""Indicadores históricos para México. Los nombres de municipios se resuelven por clave."""
from ..core import riesgos_mx as data
from .open_feature_tools import _area, _write
from .registry import Param, ToolError, RISK_EDIT


def register(qtools, root):
    from .source_tools import _in_thread
    from . import atlas_tools
    atlas_tools.register(qtools, root)

    @qtools.registry.tool("download_mx_hazards", "Indicadores históricos de peligros municipales de México, RMGIR.",
                          [Param("municipality", "string", "nombre o clave de cinco dígitos", required=False),
                           Param("state", "string", "estado o clave", required=False),
                           Param("area", "string", "capa de polígonos en lugar de municipio o estado", required=False),
                           Param("themes", "array", "ciclones, frio, nevadas, granizo, sequia", required=False),
                           Param("load", "boolean", "añadir al proyecto", required=False, default=True)], risk=RISK_EDIT)
    def download_mx_hazards(municipality=None, state=None, area=None, themes=None, load=True):
        geom, box = _area(qtools, area) if area else (None, None)
        topics = list(data.TOPICS) if themes is None else themes
        try:
            rows = _in_thread(lambda: data.download(topics, municipality, state, box))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ToolError("RMGIR · %s" % exc)
        note = (data.NOTICE + "\nRed Mesoamericana de Gestión Integral de Riesgos\n" + data.ITEM +
                "\n" + "\n".join(data.TOPICS[t][2]+" · "+data.BASE+str(data.TOPICS[t][0]) for t in topics))
        return _write(qtools, root(), "RMGIR", rows, geom, note, load)
