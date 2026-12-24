"""Pruebas de construcción de expresiones (no necesitan QGIS)."""

import importlib.util
import os

import pytest

_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "owen", "simbologia", "core", "expressions.py")
_spec = importlib.util.spec_from_file_location("expressions", _PATH)
e = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e)


def test_quote_field_escapes_double_quotes():
    assert e.quote_field('Pob "2020"') == '"Pob ""2020"""'


def test_quote_string_escapes_single_quotes():
    assert e.quote_string("O'Higgins") == "'O''Higgins'"


def test_normalization_none_keeps_plain_field():
    assert e.normalized_expression("pob") == "pob"


def test_normalization_by_field():
    assert e.normalized_expression("pob", mode=e.NORMALIZE_FIELD, normalization_field="area") == (
        '"pob" / nullif("area", 0)'
    )


def test_normalization_percent_and_log():
    assert e.normalized_expression("pob", mode=e.NORMALIZE_PERCENT) == '"pob" / nullif(sum("pob"), 0) * 100'
    assert e.normalized_expression("pob", mode=e.NORMALIZE_LOG) == 'CASE WHEN "pob" > 0 THEN log10("pob") END'


def test_normalization_of_expression_is_parenthesized():
    assert e.normalized_expression('"a" + "b"', True, e.NORMALIZE_LOG).startswith('CASE WHEN ("a" + "b") > 0')


def test_normalization_field_required():
    with pytest.raises(ValueError):
        e.normalized_expression("pob", mode=e.NORMALIZE_FIELD)


def test_unique_values_expressions():
    assert e.unique_values_expression(["tipo"]) == "tipo"
    assert e.unique_values_expression(["tipo"], has_nulls=True) == "coalesce(\"tipo\", '<Nulo>')"
    multi = e.unique_values_expression(["a", "", "b"])
    assert multi == "concat(coalesce(to_string(\"a\"), '<Nulo>'), ', ', coalesce(to_string(\"b\"), '<Nulo>'))"


def test_unique_values_expression_mode():
    assert e.unique_values_expression([], expression='upper("t")') == 'upper("t")'
    assert e.unique_values_expression([], True, 'upper("t")') == "coalesce((upper(\"t\")), '<Nulo>')"
