"""Published loss models (design-view ``loss_model.models`` records) are evaluated as published and say so."""

from __future__ import annotations

import numpy as np
import pytest

from aipe_magnetics_database.common.errors import DataNotFoundError, OutOfDomainError
from aipe_magnetics_design.engineering.loss_evaluator import FluxShape
from aipe_magnetics_design.models.empirical.igse import igse_coefficient
from aipe_magnetics_design.models.empirical.published_loss import (
    DEFAULT_VERIFICATION,
    PublishedLossEvaluator,
    evaluator_from_models,
    steinmetz_ranges,
)

# the record OpenMagnetics MAS publishes for TDK N87, as served by the Database design view (two frequency ranges)
N87 = {
    "id": "loss-model.mas-tdk-n87-0015-default-0-steinmetz", "architecture": "steinmetz", "data_class": "fitted_parameters",
    "equation": "P_v [W/m^3] = k * f^alpha * B_peak^beta * (ct0 - ct1*T + ct2*T^2), f in Hz, B_peak in T, T in degC",
    "coefficients": {"ranges": [
        {"alpha": 1.5224303492213431, "beta": 2.887871015513804, "ct0": 1.4927840709486713, "ct1": 0.022452893513793756,
         "ct2": 0.000109661227033876, "k": 3.033588306643161, "maximumFrequency": 150000.0, "minimumFrequency": 25000},
        {"alpha": 2.187913366666177, "beta": 2.335358947447829, "ct0": 1.2504668180113665, "ct1": 0.011870520511274928,
         "ct2": 7.407391163281085e-05, "k": 0.0001190999921020533, "maximumFrequency": 1000000.0, "minimumFrequency": 150000.0}]},
    "source_id": "openmagnetics_mas", "license": "Apache-2.0",
    "verification": "published by the source; not re-fitted or verified by AIPE", "flags": ["third_party_unreviewed"]}
T100 = 373.15


def test_sinusoidal_value_is_the_published_equation():
    ev = PublishedLossEvaluator("material.canonical-tdk-n87", N87)
    r = N87["coefficients"]["ranges"][0]
    expected = r["k"] * 1e5 ** r["alpha"] * 0.1 ** r["beta"] * (r["ct0"] - r["ct1"] * 100 + r["ct2"] * 100 ** 2)
    out = ev.loss_density(1e5, 0.1, T100, FluxShape.sinusoid(), policy="reject")
    assert out.loss_density == pytest.approx(expected, rel=1e-12) and out.model == "steinmetz" and out.sets == [N87["id"]]
    # second frequency range
    r2 = N87["coefficients"]["ranges"][1]
    expected2 = r2["k"] * 3e5 ** r2["alpha"] * 0.05 ** r2["beta"] * (r2["ct0"] - r2["ct1"] * 100 + r2["ct2"] * 100 ** 2)
    assert ev.loss_density(3e5, 0.05, T100, FluxShape.sinusoid()).loss_density == pytest.approx(expected2, rel=1e-12)


def test_every_evaluation_carries_the_source_status_and_the_missing_ranges():
    ev = PublishedLossEvaluator("material.canonical-tdk-n87", N87)
    out = ev.loss_density(1e5, 0.1, T100, FluxShape.triangular())
    assert out.warnings[0].endswith(DEFAULT_VERIFICATION)
    assert any("frequency range only" in w for w in out.warnings)
    assert any("iGSE applied by AIPE" in w for w in out.warnings) and out.model == "igse"
    described = ev.describe()
    assert described["verification"] == DEFAULT_VERIFICATION and described["source_id"] == "openmagnetics_mas"
    assert described["frequency_ranges_Hz"] == [[25000.0, 150000.0], [150000.0, 1000000.0]]


def test_igse_reduces_to_the_published_form_for_a_sinusoid_equivalent_coefficient():
    ev = PublishedLossEvaluator("m", N87)
    r = N87["coefficients"]["ranges"][0]
    k = r["k"] * (r["ct0"] - r["ct1"] * 100 + r["ct2"] * 100 ** 2)
    shape = FluxShape.triangular()
    expected = igse_coefficient(k, r["alpha"], r["beta"]) * (2 * 0.1) ** r["beta"] * 1e5 ** r["alpha"] * shape.igse_shape_factor(r["alpha"])
    assert ev.loss_density(1e5, 0.1, T100, shape).loss_density == pytest.approx(expected, rel=1e-12)


def test_frequency_outside_the_published_ranges_is_rejected_or_flagged():
    ev = PublishedLossEvaluator("m", N87)
    with pytest.raises(OutOfDomainError, match="not 10000 Hz"):
        ev.loss_density(1e4, 0.1, T100, FluxShape.sinusoid(), policy="reject")
    with pytest.raises(OutOfDomainError):
        ev.select(2e6, T100, policy="reject")
    flagged = ev.loss_density(1e4, 0.1, T100, FluxShape.sinusoid(), policy="warn")
    assert any("frequency_extrapolated" in w for w in flagged.warnings)
    assert ev.select(1e5, T100, policy="reject") == ([N87["id"]], [1.0], [])


def test_partial_and_absent_temperature_coefficients():
    linear = {"id": "x", "architecture": "steinmetz", "coefficients": {"ranges": [
        {"k": 2.0, "alpha": 1.5, "beta": 2.5, "ct0": 0.8, "ct1": -0.007, "minimumFrequency": 1e4, "maximumFrequency": 1e6}]}}
    rng = steinmetz_ranges(linear)[0]
    assert rng.ct2 == 0.0 and rng.temperature_factor(100.0) == pytest.approx(0.8 + 0.7)
    none = {"id": "y", "architecture": "steinmetz", "coefficients": {"ranges": [
        {"k": 2.0, "alpha": 1.5, "beta": 2.5, "minimumFrequency": 1e4, "maximumFrequency": 1e6}]}}
    ev = PublishedLossEvaluator("m", none)
    cold, hot = (ev.loss_density(1e5, 0.1, t, FluxShape.sinusoid()) for t in (298.15, 398.15))
    assert cold.loss_density == hot.loss_density == pytest.approx(2.0 * 1e5 ** 1.5 * 0.1 ** 2.5)
    assert any("no temperature dependence" in w for w in cold.warnings)
    assert PublishedLossEvaluator("m", linear).verification == DEFAULT_VERIFICATION  # default wording when the record has none


def test_non_positive_temperature_factor_and_unknown_architectures_are_refused():
    bad = {"id": "z", "architecture": "steinmetz", "coefficients": {"ranges": [
        {"k": 1.0, "alpha": 1.5, "beta": 2.5, "ct0": 1.0, "ct1": 0.02, "ct2": 0.0, "minimumFrequency": 1e4, "maximumFrequency": 1e6}]}}
    with pytest.raises(OutOfDomainError, match="temperature factor"):
        PublishedLossEvaluator("m", bad).loss_density(1e5, 0.1, 273.15 + 60, FluxShape.sinusoid())
    with pytest.raises(DataNotFoundError, match="not the Steinmetz form"):
        PublishedLossEvaluator("m", {"id": "q", "architecture": "micrometals", "coefficients": {}})
    with pytest.raises(DataNotFoundError, match="stored: roshen"):
        evaluator_from_models("m", [{"id": "q", "architecture": "roshen"}])
    assert evaluator_from_models("m", [{"id": "q", "architecture": "roshen"}, N87]).record_id == N87["id"]
    with pytest.raises(DataNotFoundError, match="coefficient 'alpha'"):
        steinmetz_ranges({"id": "w", "coefficients": {"ranges": [{"k": 1.0, "beta": 2.0}]}})


# ---- manufacturer curve fits ------------------------------------------------------------------------------------
from aipe_magnetics_design.models.empirical.published_loss import (  # noqa: E402
    MANUFACTURER_EQUATION_BASIS, ManufacturerLossEvaluator, published_evaluator)


def _record(architecture, **coefficients):
    return {"id": f"loss-model.test-{architecture}", "architecture": architecture, "coefficients": coefficients,
            "source_id": "openmagnetics_mas", "verification": "published by the source; not re-fitted or verified by AIPE"}


F, B, T = 100e3, 0.1, 373.15
# coefficients of stored records (Database v0.4.0); expected values written out from the equations by hand
MANUFACTURER_CASES = [
    ("magnetics", dict(a=0.5024173251603227, b=2.18, c=1.69),
     0.5024173251603227 * B ** 2.18 * F ** 1.69),
    ("micrometals", dict(a=1e-09, b=0.000128142450043, c=0.0007899655138580001, d=0.000204093729506),
     F / (1e-09 / B ** 3 + 0.000128142450043 / B ** 2.3 + 0.0007899655138580001 / B ** 1.65) + 0.000204093729506 * B ** 2 * F ** 2),
    ("poco", dict(a=1.2106, b=2.5171, c=0.0257),
     1000 * (1.2106 * (B * 10) ** 2.5171 * F / 1000 + 0.0257 * (B * 10 * F / 1000) ** 2)),
    ("tdg", dict(a=2.184, b=5.457, c=0.0342, d=2.034),
     1000 * (B * 10) ** 2.184 * (5.457 * F / 1000 + 0.0342 * (F / 1000) ** 2.034)),
]


@pytest.mark.parametrize("architecture, coefficients, expected", MANUFACTURER_CASES)
def test_manufacturer_form_reproduces_the_reference_equation_for_a_sinusoid(architecture, coefficients, expected):
    evaluator = published_evaluator("m", _record(architecture, **coefficients))
    assert isinstance(evaluator, ManufacturerLossEvaluator)
    result = evaluator.loss_density(F, B, T, FluxShape.sinusoid())
    assert result.loss_density == pytest.approx(expected, rel=1e-12)
    assert 1e5 < result.loss_density < 5e6          # 100 to 5000 mW/cm^3: the order of magnitude of powder cores here
    text = " | ".join(result.warnings)
    assert "not re-fitted or verified by AIPE" in text and MANUFACTURER_EQUATION_BASIS in text
    assert "no temperature" in text
    assert "not confirmed against a manufacturer document" in text
    assert "not confirmed against a manufacturer document" in evaluator.describe()["verification"]
    assert evaluator.loss_density(F, B, 300.0, FluxShape.sinusoid()).loss_density == result.loss_density


@pytest.mark.parametrize("architecture, coefficients, expected", MANUFACTURER_CASES)
def test_manufacturer_form_for_a_triangular_flux(architecture, coefficients, expected):
    evaluator = published_evaluator("m", _record(architecture, **coefficients))
    sine = evaluator.loss_density(F, B, T, FluxShape.sinusoid()).loss_density
    triangle = evaluator.loss_density(F, B, T, FluxShape.triangular())
    assert 0.85 * sine < triangle.loss_density < sine        # a symmetric triangle loses slightly less than a sinusoid
    assert any("by AIPE, not by the source" in w for w in triangle.warnings)
    arrays = evaluator.loss_density(F, np.array([0.0, B]), T, FluxShape.triangular()).loss_density
    assert arrays[0] == 0.0 and arrays[1] == pytest.approx(triangle.loss_density)


def test_term_proportional_to_frequency_does_not_depend_on_the_shape():
    # poco with c = 0 is a pure hysteresis term (stored so for Poco NPH-L 26)
    evaluator = published_evaluator("m", _record("poco", a=1.2, b=2.5, c=0.0))
    sine = evaluator.loss_density(F, B, T, FluxShape.sinusoid()).loss_density
    assert evaluator.loss_density(F, B, T, FluxShape.triangular(0.2)).loss_density == pytest.approx(sine)


def test_eddy_term_follows_the_mean_square_rate_of_change():
    # d B^2 f^2 for a sinusoid is d/(2 pi^2) <(dB/dt)^2>; a symmetric triangle has <(dB/dt)^2> = 16 B^2 f^2
    evaluator = published_evaluator("m", _record("micrometals", a=1e30, b=1e30, c=1e30, d=2e-4))
    triangle = evaluator.loss_density(F, B, T, FluxShape.triangular()).loss_density
    assert triangle == pytest.approx(2e-4 / (2 * np.pi ** 2) * 16 * B ** 2 * F ** 2, rel=1e-6)


def test_minor_loops_are_reported():
    shape = FluxShape.piecewise_linear([(0, 0), (0.2, 1), (0.3, 0.6), (0.5, 1), (0.7, -1), (1, 0)])
    result = published_evaluator("m", _record("tdg", a=2.2, b=5.4, c=0.03, d=2.0)).loss_density(F, B, T, shape)
    assert any("minor loops" in w for w in result.warnings)


def test_missing_coefficient_is_refused_and_steinmetz_record_is_preferred():
    with pytest.raises(DataNotFoundError):
        published_evaluator("m", _record("micrometals", a=1.0, b=1.0, c=1.0))
    models = [_record("magnetics", a=1.0, b=2.0, c=1.5),
              {"id": "s", "architecture": "steinmetz", "coefficients": {"ranges": [{"k": 1.0, "alpha": 1.5, "beta": 2.5}]}}]
    assert evaluator_from_models("m", models).record_id == "s"
    assert evaluator_from_models("m", models[:1]).architecture == "magnetics"
