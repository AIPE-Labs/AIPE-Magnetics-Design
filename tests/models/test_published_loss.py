"""Published loss models (design-view ``loss_model.models`` records) are evaluated as published and say so."""

from __future__ import annotations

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
    with pytest.raises(DataNotFoundError, match="not implemented"):
        PublishedLossEvaluator("m", {"id": "q", "architecture": "micrometals", "coefficients": {}})
    with pytest.raises(DataNotFoundError, match="stored: micrometals"):
        evaluator_from_models("m", [{"id": "q", "architecture": "micrometals"}])
    assert evaluator_from_models("m", [{"id": "q", "architecture": "micrometals"}, N87]).record_id == N87["id"]
    with pytest.raises(DataNotFoundError, match="coefficient 'alpha'"):
        steinmetz_ranges({"id": "w", "coefficients": {"ranges": [{"k": 1.0, "beta": 2.0}]}})
