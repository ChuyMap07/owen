"""Pruebas del motor de clasificación (no necesitan QGIS)."""

import importlib.util
import math
import os
import random

import pytest

# Se carga el módulo directamente para no importar el paquete del plugin (que requiere QGIS).
_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "owen", "simbologia", "core", "classification.py")
_spec = importlib.util.spec_from_file_location("classification", _PATH)
c = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(c)

VALUES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]


def assert_valid(result, values):
    data = c.clean_values(values)
    assert result.minimum == data[0]
    assert result.breaks == sorted(result.breaks)
    assert len(set(result.breaks)) == len(result.breaks)
    assert result.breaks[-1] >= data[-1]
    assert sum(c.class_counts(values, result)) == len(data)


def test_clean_values_drops_nulls_nan_and_text():
    assert c.clean_values([3, None, "x", float("nan"), "2", float("inf"), 1]) == [1.0, 2.0, 3.0]


def test_equal_interval():
    result = c.equal_interval(VALUES, 3)
    assert result.minimum == 1
    assert result.breaks == pytest.approx([4, 7, 10])
    assert_valid(result, VALUES)


def test_quantile_counts_are_balanced():
    values = list(range(1, 101))
    result = c.quantile(values, 4)
    assert c.class_counts(values, result) == [25, 25, 25, 25]


def test_defined_interval_uses_multiples():
    result = c.defined_interval([3, 17, 42, 58], 20)
    assert result.breaks == [20, 40, 60]
    assert_valid(result, [3, 17, 42, 58])


def test_defined_interval_rejects_too_many_classes():
    with pytest.raises(ValueError):
        c.defined_interval([0, 1_000_000], 1)


def test_natural_breaks_finds_obvious_groups():
    values = [1, 2, 3, 50, 51, 52, 100, 101, 102]
    result = c.natural_breaks(values, 3)
    assert result.breaks == [3, 52, 102]


def test_natural_breaks_python_fallback_matches_numpy():
    rng = random.Random(1)
    values = sorted(rng.gauss(50, 20) for _ in range(300))
    with_numpy = c._jenks_numpy(values, 5) if c._np is not None else None
    pure = c._jenks_python(values, 5)
    if with_numpy is not None:
        assert pure == pytest.approx(with_numpy)


def test_natural_breaks_large_input_is_sampled():
    rng = random.Random(2)
    values = [rng.expovariate(0.1) for _ in range(20000)]
    result = c.natural_breaks(values, 7)
    assert result.class_count == 7
    assert_valid(result, values)


def test_natural_breaks_with_fewer_distinct_values_than_classes():
    result = c.natural_breaks([1, 1, 2, 2, 3], 5)
    assert result.breaks == [1, 2, 3]


def test_geometric_interval_widths_form_geometric_series():
    rng = random.Random(3)
    values = [rng.lognormvariate(0, 1) for _ in range(2000)]
    result = c.geometric_interval(values, 5)
    assert_valid(result, values)
    widths = [upper - lower for lower, upper in result.ranges()]
    ratios = [b / a for a, b in zip(widths, widths[1:])]
    assert max(ratios) == pytest.approx(min(ratios), rel=1e-6)
    # Para datos sesgados a la derecha, las clases crecen.
    assert ratios[0] > 1


def test_geometric_interval_balances_counts_better_than_equal_interval():
    rng = random.Random(4)
    values = [rng.expovariate(1) for _ in range(3000)]
    target = len(values) / 5

    def spread(result):
        return sum((n - target) ** 2 for n in c.class_counts(values, result))

    assert spread(c.geometric_interval(values, 5)) < spread(c.equal_interval(values, 5))


def test_standard_deviation_one_is_centered_on_mean():
    rng = random.Random(5)
    values = [rng.gauss(100, 10) for _ in range(5000)]
    stats = c.statistics(values)
    result = c.standard_deviation(values, 1.0)
    assert_valid(result, values)
    assert len(result.labels) == result.class_count
    assert "-0.5 – 0.5 desv. est." in result.labels
    middle = result.labels.index("-0.5 – 0.5 desv. est.")
    lower, upper = result.ranges()[middle]
    assert (lower + upper) / 2 == pytest.approx(stats["mean"], abs=1e-6)


def test_standard_deviation_half_starts_at_mean():
    rng = random.Random(6)
    values = [rng.gauss(0, 1) for _ in range(5000)]
    result = c.standard_deviation(values, 0.5)
    stats = c.statistics(values)
    assert any(math.isclose(b, stats["mean"], abs_tol=1e-9) for b in result.breaks)
    assert result.labels[0].startswith("< ")
    assert result.labels[-1].startswith("> ")


def test_manual_keeps_breaks_and_extends_to_max():
    result = c.manual([1, 5, 9], [3, 6])
    assert result.breaks == [3, 6, 9]


def test_constant_values_produce_single_class():
    for method in (c.EQUAL_INTERVAL, c.QUANTILE, c.NATURAL_BREAKS, c.GEOMETRIC_INTERVAL, c.STANDARD_DEVIATION):
        result = c.classify([4, 4, 4], method, classes=5, interval=1)
        assert result.breaks == [4]


def test_empty_values():
    assert c.classify([], c.QUANTILE, 5).breaks == []


def test_classes_are_clamped():
    assert c.equal_interval(VALUES, 500).class_count <= c.MAX_CLASSES
    assert c.equal_interval(VALUES, 0).class_count == 1


def test_class_index_boundaries_are_inclusive_upper():
    breaks = [10, 20, 30]
    assert c.class_index(10, breaks) == 0
    assert c.class_index(10.0001, breaks) == 1
    assert c.class_index(30, breaks) == 2
    assert c.class_index(99, breaks) == 2


def test_range_labels_arcgis_style():
    result = c.Classification(0, [10, 20, 30])
    assert c.range_labels(result, 0) == ["≤ 10", "11 - 20", "21 - 30"]
    assert c.range_labels(c.Classification(0, [1500.5]), 1) == ["≤ 1,500.5"]


def test_histogram_counts_everything():
    counts, edges = c.histogram(VALUES, bins=4)
    assert sum(counts) == len(VALUES)
    assert len(edges) == 5


def test_suggested_interval_is_round():
    assert c.suggested_interval([0, 1000], 5) == 200
    assert c.suggested_interval([0, 7], 5) == 2
