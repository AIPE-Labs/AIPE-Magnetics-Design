"""Effective core parameters from dimensions (IEC 60205 section method) and the tolerance-range rule."""

from __future__ import annotations

import math

import pytest

from aipe_magnetics_database.common.errors import DataNotFoundError, InvalidInputError
from aipe_magnetics_design.geometry import effective as ef

# OpenMagnetics MAS tolerance ranges of the shape E 65/32/27 (m), as served by the Database design view
E65_RANGE = {"A": {"minimum_m": 0.0638, "maximum_m": 0.0665}, "B": {"minimum_m": 0.0322, "maximum_m": 0.0328},
             "C": {"minimum_m": 0.0266, "maximum_m": 0.0274}, "D": {"minimum_m": 0.0222, "maximum_m": 0.0230},
             "E": {"minimum_m": 0.0442, "maximum_m": 0.0457}, "F": {"minimum_m": 0.0193, "maximum_m": 0.0200}}
# TDK datasheet values of E 65/32/27 (the curated Database record): Ae, le, Ve
E65_DATASHEET = {"effective_area": 535e-6, "effective_length": 0.147, "effective_volume": 78.65e-6}


def test_e_core_midpoint_of_the_published_ranges_reproduces_the_datasheet():
    values, basis = ef.resolve_dimensions(ef.E_LETTERS, {}, E65_RANGE)
    assert values["A"] == pytest.approx(0.06515) and basis["A"].startswith("midpoint of")
    result = ef.effective_parameters("e", values)
    for quantity, datasheet in E65_DATASHEET.items():
        assert getattr(result, quantity) == pytest.approx(datasheet, rel=0.01), quantity   # within 1 % for this core
    assert result.effective_volume == pytest.approx(result.effective_area * result.effective_length)
    assert result.minimum_area <= result.effective_area * 1.02


def test_tolerance_span_reports_how_far_the_result_moves():
    values, basis = ef.resolve_dimensions(ef.E_LETTERS, {}, E65_RANGE)
    span = ef.tolerance_span("e", values, E65_RANGE, basis)
    assert span["combinations_evaluated"] == 64 and span["letters"] == list(ef.E_LETTERS)
    area = span["relative_to_rule"]["effective_area"]
    assert area["min"] == pytest.approx(-0.079, abs=0.005) and area["max"] == pytest.approx(0.076, abs=0.005)
    assert abs(span["relative_to_rule"]["effective_length"]["min"]) < 0.03
    # nominal letters do not vary: all nominal -> no span
    assert ef.tolerance_span("e", values, {}, {k: "nominal" for k in values}) == {}
    lows, _ = ef.resolve_dimensions(ef.E_LETTERS, {}, E65_RANGE, rule="minimum")
    assert lows["A"] == 0.0638
    mixed, mixed_basis = ef.resolve_dimensions(ef.E_LETTERS, {"A": 0.065}, E65_RANGE)
    assert mixed["A"] == 0.065 and mixed_basis["A"] == "nominal" and mixed_basis["B"].startswith("midpoint")


def test_toroid_closed_form_matches_a_published_ring_core():
    # MagNet N87 toroid R 34.0 x 20.5 x 12.5: Ae 82.6 mm^2, le 82.06 mm (Princeton MagNet documentation)
    result = ef.effective_parameters("t", {"A": 0.034, "B": 0.0205, "C": 0.0125})
    assert result.effective_area == pytest.approx(82.6e-6, rel=2e-3) and result.effective_length == pytest.approx(82.06e-3, rel=2e-3)
    # thin ring limit: le -> pi * mean diameter, Ae -> radial width * height
    thin = ef.toroid({"A": 0.1002, "B": 0.0998, "C": 0.01})
    assert thin.effective_length == pytest.approx(math.pi * 0.1, rel=1e-4) and thin.effective_area == pytest.approx(0.0002 * 0.01, rel=1e-4)


def test_etd_and_u_cores_against_their_datasheets():
    # MAS tolerance midpoints of ETD 59/31/22; TDK datasheet: Ae 368 mm^2, le 139 mm, Ve 51 200 mm^3
    etd = ef.effective_parameters("etd", {"A": 0.0598, "B": 0.031, "C": 0.02165, "D": 0.02245, "E": 0.0447, "F": 0.02165})
    assert etd.effective_area == pytest.approx(368e-6, rel=0.005) and etd.effective_length == pytest.approx(0.139, rel=0.02)
    assert etd.effective_volume == pytest.approx(51.2e-6, rel=0.02)
    # U 93/76/30 (pair UU 93/152/30): Ae 840 mm^2, le 354 mm, Ve 297 000 mm^3; window width at its only published bound
    u = ef.effective_parameters("u", {"A": 0.093, "B": 0.076, "C": 0.030, "D": 0.048, "E": 0.0346})
    assert u.effective_length == pytest.approx(0.354, rel=0.015) and u.effective_area == pytest.approx(840e-6, rel=0.03)
    assert u.effective_volume == pytest.approx(297e-6, rel=0.03)


def test_one_sided_tolerances_use_the_only_published_bound_and_give_no_span():
    values, basis = ef.resolve_dimensions(ef.U_LETTERS, {"A": 0.093, "B": 0.076, "C": 0.030, "D": 0.048}, {"E": {"minimum_m": 0.0346}})
    assert values["E"] == 0.0346 and basis["E"].startswith("only the minimum is published")
    assert ef.tolerance_span("u", values, {"E": {"minimum_m": 0.0346}}, basis) == {}
    # a nominal value wins over a range given for the same letter
    values, basis = ef.resolve_dimensions(("A",), {"A": 0.093}, {"A": {"minimum_m": 0.0912, "maximum_m": 0.0948}})
    assert values["A"] == 0.093 and basis["A"] == "nominal"


def test_unknown_families_missing_letters_and_inconsistent_cores_are_refused():
    with pytest.raises(DataNotFoundError, match="not implemented for core family 'rm'"):
        ef.effective_parameters("rm", {})
    with pytest.raises(DataNotFoundError, match="dimension F"):
        ef.e_core({"A": 0.065, "B": 0.0325, "C": 0.027, "D": 0.0226, "E": 0.045})
    with pytest.raises(InvalidInputError, match="inconsistent"):
        ef.e_core({"A": 0.04, "B": 0.0325, "C": 0.027, "D": 0.0226, "E": 0.045, "F": 0.02})
    with pytest.raises(DataNotFoundError, match="neither a nominal value nor a tolerance bound"):
        ef.resolve_dimensions(("A",), {}, {"A": {}})
    with pytest.raises(InvalidInputError, match="tolerance rule"):
        ef.resolve_dimensions(("A",), {"A": 0.01}, {}, rule="guess")


# ---- PM, PQ, ER, EQ ---------------------------------------------------------------------------------------------
import math as _math  # noqa: E402

from aipe_magnetics_design.geometry import effective as _ef  # noqa: E402

# PM 87/70: midpoints of the stored tolerance ranges (mm); G is published as a minimum only
PM_87_70 = {"A": 85.5e-3, "B": 34.8e-3, "D": 24.2e-3, "E": 68.15e-3, "F": 31.2e-3, "G": 40.0e-3, "H": 8.65e-3, "b": 5.0e-3, "t": 3.7e-3,
            "alpha_deg": 90.0}


def test_pm_core_against_the_only_stored_datasheet():
    """TDK PM 87/70: Ae 910 mm2, le 146 mm, Ve 133 cm3, Amin 700 mm2. The area agrees; the length does not, and that is pinned."""
    r = _ef.pm_core(PM_87_70)
    assert r.effective_area == pytest.approx(910e-6, rel=0.01)
    assert r.minimum_area == pytest.approx(700e-6, rel=0.02)
    assert r.effective_length / 146e-3 - 1.0 == pytest.approx(0.099, abs=0.01)        # +10 %: a known, stated deviation
    assert r.effective_volume / 133e-6 - 1.0 == pytest.approx(0.095, abs=0.01)
    assert r.effective_volume == pytest.approx(r.effective_length * r.effective_area)
    assert "OpenMagnetics MKF" in r.method


def test_pm_sections_written_out():
    d = PM_87_70
    beta = _math.pi / 2 - _math.asin(d["G"] / d["E"])
    walls = beta / 2 * (d["A"] ** 2 - d["E"] ** 2) - 2 * d["b"] * d["t"]
    post = _math.pi / 4 * (d["F"] ** 2 - d["H"] ** 2)
    r = _ef.pm_core(d)
    assert r.minimum_area == pytest.approx(min(walls, post))
    assert post < walls                                              # the centre post with its hole is the smallest section
    # a wider angle of the plate cut-out leaves less plate: longer effective path
    assert _ef.pm_core({**d, "alpha_deg": 120.0}).c1 < r.c1
    with pytest.raises(InvalidInputError):
        _ef.pm_core({**d, "F": 70e-3})
    with pytest.raises(DataNotFoundError):
        _ef.pm_core({k: v for k, v in d.items() if k != "H"})


PQ_20_16 = {"A": 20.5e-3, "B": 8.1e-3, "C": 14.0e-3, "D": 5.15e-3, "E": 18.0e-3, "F": 8.8e-3, "G": 12.0e-3}


def test_pq_core_sections_and_the_stated_approximation():
    r = _ef.pq_core(PQ_20_16)
    post = _math.pi / 4 * PQ_20_16["F"] ** 2
    assert r.minimum_area <= post + 1e-12 and r.effective_area == pytest.approx(post, rel=0.15)
    assert 2 * 2 * PQ_20_16["D"] < r.effective_length < 4 * (PQ_20_16["B"] + PQ_20_16["A"] / 2)
    # J and L are not stored: the proportions of the reference are used unless they are given
    explicit = _ef.pq_core({**PQ_20_16, "J": PQ_20_16["F"] / 2, "L": PQ_20_16["F"] + (PQ_20_16["C"] - PQ_20_16["F"]) / 3})
    assert explicit.c1 == pytest.approx(r.c1) and explicit.c2 == pytest.approx(r.c2)
    assert _ef.pq_core({**PQ_20_16, "L": 12.0e-3}).c1 != pytest.approx(r.c1)
    assert "J = F / 2" in _ef.PQ_APPROXIMATION
    with pytest.raises(InvalidInputError):
        _ef.pq_core({**PQ_20_16, "G": 19.0e-3})


def test_er_and_eq_use_the_etd_sections():
    dims = {"A": 59.8e-3, "B": 31.0e-3, "C": 22.1e-3, "D": 22.5e-3, "E": 44.7e-3, "F": 21.65e-3}
    etd = _ef.etd_core(dims)
    for family in ("er", "eq"):
        r = _ef.effective_parameters(family, dims)
        assert r.family == family and r.c1 == etd.c1 and r.c2 == etd.c2
    assert set(_ef.IMPLEMENTED_FAMILIES) == {"e", "etd", "er", "eq", "u", "t", "pm", "pq"}
