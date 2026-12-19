"""Compatibilidad de las importaciones históricas del curso. Las reglas se organizan por tema en course_*.py."""

from .course_layers import _plan, _ask, _layers, _named, _DEM_RX, _DERIVED, _dem, _basin, _streams, _num
from .course_layers import _LINE_RX, _QUESTION, _fields, _bands, _field_in, _POB, _images, _image
from .course_layers import _two_by_year, _path, _num_es
from .course_hydro import hydro_intent
from .course_raster import algebra_intent, _IDX, rs_intent
from .course_analysis import analysis_intent, vector_intent
from .course_data import data2_intent, _sqlname, postgis_intent
from .course_maps import carto_intent, auto_intent
from .course_dispatch import course_intent



