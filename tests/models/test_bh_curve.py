"""B-H curve as stored: interpolation, slope, refusal outside the data."""

from __future__ import annotations

import math

import pytest

from aipe_magnetics_database.common.errors import DataNotFoundError, OutOfDomainError
from aipe_magnetics_design.models.empirical.bh_curve import MU_0, BHCurve, curve_from_table


def _curve():
    # mu_r 100 up to 1000 A/m, then mu_r 50 up to 3000 A/m
    return BHCurve.from_points("bh.test", [(1000.0, 100 * MU_0 * 1000), (3000.0, 100 * MU_0 * 1000 + 50 * MU_0 * 2000)])


def test_interpolation_and_slopes():
    c = _curve()
    assert c.flux_density(500.0) == pytest.approx(100 * MU_0 * 500)
    assert c.differential_permeability(500.0) == pytest.approx(100.0)
    assert c.differential_permeability(2000.0) == pytest.approx(50.0)
    assert c.amplitude_permeability(3000.0) == pytest.approx((100 * 1000 + 50 * 2000) / 3000)
    assert c.amplitude_permeability(0.0) == pytest.approx(100.0)


def test_nothing_is_extrapolated():
    with pytest.raises(OutOfDomainError):
        _curve().flux_density(3001.0)
    with pytest.raises(OutOfDomainError):
        _curve().differential_permeability(-1.0)


def test_non_monotonic_points_are_dropped_and_counted():
    c = BHCurve.from_points("bh.noisy", [(100.0, 0.010), (200.0, 0.009), (300.0, 0.030), (400.0, 0.040)])
    assert c.dropped_points == 1 and c.field == (0.0, 100.0, 300.0, 400.0)
    with pytest.raises(DataNotFoundError):
        BHCurve.from_points("bh.empty", [(100.0, 0.01)])


def test_table_reader_and_description():
    table = {"record_id": "measurement.x", "columns": [{"name": "temperature"}, {"name": "field"}, {"name": "flux_density"}],
             "rows": [[298.15, 1000.0, 0.03], [298.15, 2000.0, 0.06], [298.15, 4000.0, 0.10]]}
    c = curve_from_table(table)
    assert c.temperature == 298.15
    d = c.describe(initial_permeability=26.0)
    assert d["low_field_permeability"] == pytest.approx(0.03 / (MU_0 * 1000.0))
    assert d["low_field_permeability_over_catalogue"] == pytest.approx(d["low_field_permeability"] / 26.0)
    assert math.isclose(d["field_max_A_per_m"], 4000.0)
    table["rows"].append([373.15, 1000.0, 0.03])
    with pytest.raises(DataNotFoundError, match="several temperatures"):
        curve_from_table(table)
