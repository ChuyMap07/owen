"""Prioridad de los ejercicios de clase."""

from .course_hydro import hydro_intent
from .course_raster import algebra_intent, rs_intent
from .course_analysis import analysis_intent, vector_intent
from .course_data import data2_intent, postgis_intent
from .course_maps import carto_intent, auto_intent


def course_intent(text, n, context):
    for fn in (hydro_intent, algebra_intent, postgis_intent, analysis_intent, rs_intent, auto_intent, carto_intent,
               data2_intent, vector_intent):
        r = fn(text, n, context)
        if r:
            return r
    return None
