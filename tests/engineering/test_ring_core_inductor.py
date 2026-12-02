"""Ring-core powder inductor from a single-winding magnetic slot (needs the Database design view)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from aipe_magnetics_design import design_view as dv

pytestmark = pytest.mark.skipif(not dv.available(), reason="the Database design view (aipe-magnetics-database >= 0.4) is not installed")

from aipe_magnetics_design.api.types import RingCoreInductorRequest  # noqa: E402
from aipe_magnetics_design.design.inductors import ring_core as rc  # noqa: E402
from aipe_magnetics_design.engineering import formulas as F  # noqa: E402
from aipe_magnetics_design.models.empirical.bh_curve import MU_0  # noqa: E402

MATERIAL = "Magnetics Kool Mµ 26"
# a winding that fits at high current, so that the bias behaviour itself is tested
TIGHT = {"current_density": {"value": 3.0e7, "unit": "A/m^2"}, "minimum_hole_fraction": 0.1}
CORES = ["T 58/26/24", "T 50/25/19", "T 63/32/26", "T 2.5/1.5/1"]


def _dab_request(**changes):
    import aipe_core
    document = aipe_core.load_example("dab-10kw/component-stress")
    payload = {"stress": {"kind": "component_stress", "document": document, "slot": "magnetic.series-inductor"}, "material": MATERIAL,
               "cores": CORES, "conductor": "litz"}
    payload.update(changes)
    return RingCoreInductorRequest(**payload)


def test_dab_series_inductor_from_the_core_example():
    result = rc.design_ring_core_inductor(_dab_request())
    assert result.status == "ok"
    best = result.data["candidates"][0]
    stress = result.data["stress"]
    assert stress["inductance_required_H"] == pytest.approx(35e-6) and stress["frequency_Hz"] == pytest.approx(100e3)
    assert stress["current_peak_A"] == pytest.approx(14.2857143)
    # the turn count is the smallest that reaches the inductance
    assert 1.0 <= best["inductance_over_required"] < 1.15
    # hand check of the flux: B(H) on the stored curve at N i_pk / le
    curve = dv.view_material(MATERIAL).bh_curve()
    h = best["turns"] * 14.2857143 / best["effective_length_m"]
    assert best["flux_density_max_T"] == pytest.approx(curve.flux_density(h), rel=1e-9)
    assert best["flux_density_ac_amplitude_T"] == pytest.approx(curve.flux_density(h), rel=1e-9)     # symmetric current
    assert best["inductance_over_current_swing_H"] == pytest.approx(best["turns"] * best["effective_area_m2"] * curve.flux_density(h) / 14.2857143, rel=1e-9)
    assert best["total_loss_W"] == pytest.approx(best["core_loss_W"] + best["copper_loss_W"])
    assert best["surface_temperature_K"] > 313.15
    # status of the loss model reaches the result
    text = " ".join(w.message for w in result.warnings) + " ".join(l.statement for l in result.limitations)
    assert "not re-fitted or verified by AIPE" in text and "not confirmed against a manufacturer document" in text
    assert any(l.code == "no_proximity_effect" for l in result.limitations)
    assert any(a.id == "component_stress_source" for a in result.assumptions)
    # the tiny ring cannot be wound and says why
    assert any(r["core_name"] == "T 2.5/1.5/1" for r in result.data["rejected_candidates"] + result.data["not_evaluated"])


def test_core_loss_of_an_ungapped_core_is_set_by_the_stored_energy_when_beta_is_two():
    # Pv ~ B^beta with beta = 1.988: core loss ~ B^2 Ve ~ mu L I^2, nearly the same on every core of one material
    result = rc.design_ring_core_inductor(_dab_request(cores=CORES[:3]))
    losses = [c["core_loss_W"] / c["inductance_over_required"] for c in result.data["candidates"]]
    assert max(losses) / min(losses) < 1.05


def test_dc_bias_reduces_the_inductance_and_is_checked():
    base = {"kind": "ripple", "inductance": {"value": 100e-6, "unit": "H"}, "frequency": {"value": 50e3, "unit": "Hz"}, "ripple_peak_to_peak": {"value": 4.0, "unit": "A"}}
    low = rc.design_ring_core_inductor(RingCoreInductorRequest(stress={**base, "current_dc": {"value": 5.0, "unit": "A"}}, material=MATERIAL, cores=["T 58/26/24"]))
    high = rc.design_ring_core_inductor(RingCoreInductorRequest(stress={**base, "current_dc": {"value": 60.0, "unit": "A"}}, material=MATERIAL, cores=["T 58/26/24"],
                                                               permeability_retained_min=0.2, thermal=None, **TIGHT))
    a, b = low.data["candidates"][0], high.data["candidates"][0]
    assert b["turns"] > a["turns"]                                    # roll-off under bias needs more turns
    assert b["permeability_retained_at_peak"] < 0.9 < a["permeability_retained_at_peak"]
    assert b["inductance_low_field_H"] > 1.2 * 100e-6
    assert b["flux_density_offset_T"] > 0.2
    assert any(w.code == "dc_bias" for w in high.warnings) and any(w.code == "inductance_varies_with_current" for w in high.warnings)
    # the same case under the default limit is refused with the reason
    refused = rc.design_ring_core_inductor(RingCoreInductorRequest(stress={**base, "current_dc": {"value": 60.0, "unit": "A"}}, material=MATERIAL, cores=["T 58/26/24"],
                                                                  permeability_retained_min=0.95, thermal=None, **TIGHT))
    assert refused.status == "rejected" and "differential permeability" in refused.errors[0].message


def test_field_outside_the_stored_curve_is_not_extrapolated():
    stress = {"kind": "ripple", "inductance": {"value": 5e-3, "unit": "H"}, "frequency": {"value": 50e3, "unit": "Hz"}, "current_dc": {"value": 300.0, "unit": "A"}, "ripple_peak_to_peak": {"value": 10.0, "unit": "A"}}
    result = rc.design_ring_core_inductor(RingCoreInductorRequest(stress=stress, material=MATERIAL, cores=["T 50/25/19"]))
    assert result.status == "rejected"
    assert "leaves the stored B-H curve" in result.data["not_evaluated"][0]["reason"]


def test_material_without_bh_curve_is_rejected():
    without = next(i for i in dv.view_material_ids(loss_model="magnetics") if not dv.view_material(i).bh_tables)
    stress = {"kind": "ripple", "inductance": {"value": 100e-6, "unit": "H"}, "frequency": {"value": 50e3, "unit": "Hz"}, "current_dc": {"value": 5.0, "unit": "A"}, "ripple_peak_to_peak": {"value": 2.0, "unit": "A"}}
    result = rc.design_ring_core_inductor(RingCoreInductorRequest(stress=stress, material=without, cores=["T 50/25/19"]))
    assert result.status == "rejected" and "B-H curve" in result.errors[0].message


def test_skin_factor_limits():
    rho = F.copper_resistivity(373.15)
    delta = F.skin_depth(100e3, rho)
    assert rc.round_wire_skin_factor(0.05 * delta, 100e3, rho) == pytest.approx(1.0, abs=1e-6)
    thick = 40 * delta                                    # r >> delta: R_ac / R_dc -> r / (2 delta) + 1/4
    assert rc.round_wire_skin_factor(thick, 100e3, rho) == pytest.approx(thick / 2 / (2 * delta) + 0.25, rel=5e-3)


def test_stored_magnetics_coefficients_are_the_catalogue_form_in_si():
    # a_SI = 1000 a (1000)^-c for P[mW/cm^3] = a B[T]^b f[kHz]^c: the back-converted a has the few decimals of a catalogue value
    for name in ("Magnetics Kool Mµ 26", "Magnetics MPP 60", "Magnetics High Flux 60", "Magnetics XFlux 60"):
        c = dv.view_material(name).published_models[0]["coefficients"]
        catalogue = c["a"] / (1000.0 * 1000.0 ** (-c["c"]))
        assert abs(catalogue - round(catalogue, 2)) < 1e-9, (name, catalogue)
