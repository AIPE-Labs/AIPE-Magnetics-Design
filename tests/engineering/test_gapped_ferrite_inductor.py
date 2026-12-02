"""Gapped ferrite inductor from a single-winding slot (needs the Database design view)."""

from __future__ import annotations

import math

import pytest

from aipe_magnetics_design import design_view as dv

pytestmark = pytest.mark.skipif(not dv.available(), reason="the Database design view (aipe-magnetics-database >= 0.4) is not installed")

import aipe_core  # noqa: E402

from aipe_magnetics_design.api.types import GappedFerriteInductorRequest  # noqa: E402
from aipe_magnetics_design.design.inductors import gapped_ferrite as gf  # noqa: E402
from aipe_magnetics_design.models.empirical.bh_curve import MU_0  # noqa: E402

STRESS = {"kind": "component_stress", "path": str(aipe_core.example_path("dab-10kw/component-stress")), "slot": "magnetic.series-inductor"}
L, I_PK = 35e-6, 14.2857143


def _design(**changes):
    payload = {"stress": STRESS, "materials": ["TDK N87"], "cores": ["E 65/32/27", "E 42/21/15", "ETD 39/20/13"], "field_check": False}
    payload.update(changes)
    return gf.design_gapped_ferrite_inductor(GappedFerriteInductorRequest(**payload))


def test_gap_solution_reproduces_the_inductance():
    ae, le, mu, g_window = 5.35e-4, 0.147, 2200.0, 0.045
    gap, factor = gf.solve_gap(inductance=L, turns=10, effective_area=ae, effective_length=le, permeability=mu, window_height=g_window)
    assert factor == pytest.approx(1 + gap / math.sqrt(ae) * math.log(2 * g_window / gap))
    assert MU_0 * 10 ** 2 * ae * factor / (gap + le / mu) == pytest.approx(L, rel=1e-9)
    assert gap > MU_0 * 100 * ae / L - le / mu                   # fringing lengthens the gap needed
    # an ungapped core that already gives less inductance has no solution
    assert gf.solve_gap(inductance=1.0, turns=10, effective_area=ae, effective_length=le, permeability=mu, window_height=g_window) is None
    assert gf.fringing_factor(0.0, ae, g_window) == 1.0


def test_dab_series_inductor():
    result = _design()
    assert result.status == "ok"
    best = result.data["candidates"][0]
    # flux from L i / (N Ae), limited at the smallest effective area
    assert best["flux_density_max_T"] == pytest.approx(L * I_PK / (best["turns"] * best["effective_area_m2"]), rel=1e-9)
    assert best["flux_density_max_at_minimum_area_T"] <= best["flux_density_allowed_T"]
    assert best["effective_area_minimum_m2"] <= best["effective_area_m2"]
    assert best["turns"] >= best["turns_minimum"]
    assert best["air_gap_m"] <= 0.1 * 2 * 0.0226 * 1.5            # gap limit (window height of E 65/32/27 is about 45 mm)
    assert best["total_loss_W"] == pytest.approx(best["core_loss_W"] + best["copper_loss_W"])
    codes = {l.code for l in result.limitations}
    assert {"no_fringing_winding_loss", "no_proximity_effect", "gap_estimate", "loss_model_status"} <= codes
    assert any(a.id == "gap_limit" for a in result.assumptions)
    assert any(w.code == "selection_ignores_size" for w in result.warnings)
    # the loss / size list is ordered by volume and strictly falling in loss
    front = result.data["loss_against_size"]
    assert [c["effective_volume_m3"] for c in front] == sorted(c["effective_volume_m3"] for c in front)
    assert all(a["ranking_loss_W"] > b["ranking_loss_W"] for a, b in zip(front, front[1:]))


def test_turn_count_is_the_loss_minimum_inside_the_limits():
    result = _design(cores=["E 65/32/27"])
    best = result.data["candidates"][0]
    core, derivation = dv.derived_core("E 65/32/27")
    material = dv.view_material("TDK N87")
    from aipe_magnetics_design.design.inductors import ring_core as rc
    import numpy as np
    stress = rc.stress_from_component_stress(path=STRESS["path"], slot=STRESS["slot"])
    conductor = rc.size_conductor(stress.current.rms(), 4.0e6, "litz", None)
    cache = gf.point_cache(stress, conductor, 373.15)
    around = np.array([best["turns"] - 1, best["turns"], best["turns"] + 1], dtype=float)
    losses = gf.loss_over_turns(stress=stress, cache=cache, evaluator=material.loss_evaluator("published"), core=core, turns=around,
                                conductor=conductor, temperature=373.15)
    assert losses[1] == pytest.approx(best["total_loss_W"], rel=1e-9)
    at_limit = best["turns"] == best["turns_at_gap_limit"]
    assert losses[1] <= losses[0] and (at_limit or losses[1] <= losses[2])
    assert at_limit == any(w.code == "turns_set_by_gap_limit" for w in result.warnings)


def test_a_tighter_gap_limit_gives_fewer_turns_and_more_core_loss():
    wide, tight = _design(cores=["E 65/32/27"]), _design(cores=["E 65/32/27"], max_gap_over_window_height=0.03)
    a, b = wide.data["candidates"][0], tight.data["candidates"][0]
    assert b["turns"] < a["turns"] and b["air_gap_m"] < a["air_gap_m"] and b["core_loss_W"] > a["core_loss_W"]


def test_powder_material_and_missing_data_are_rejected():
    powder = _design(materials=["Magnetics Kool Mµ 26"])
    assert powder.status == "rejected" and "ring core" in powder.errors[0].message
    small = _design(cores=["E 13/7/4"])
    assert small.status == "rejected" and small.errors[0].code == "no_feasible_candidate"


def test_stress_set_keeps_one_design_for_all_operating_points():
    stress = {"kind": "component_stress_set", "path": str(aipe_core.example_path("dab-10kw/component-stress-set")),
              "slot": "magnetic.series-inductor"}
    result = _design(stress=stress, cores=["E 65/32/27"])
    best = result.data["candidates"][0]
    points = {p["id"]: p for p in best["operating_points"]}
    assert best["total_loss_weighted_W"] == pytest.approx(0.3 * points["member.rated"]["total_loss_W"] + 0.7 * points["member.half-load"]["total_loss_W"])
    assert points["member.half-load"]["flux_density_max_T"] < points["member.rated"]["flux_density_max_T"]
    assert best["flux_density_max_at_minimum_area_T"] <= best["flux_density_allowed_T"]       # checked at the highest peak current


def test_field_check_reports_the_winding_loss_the_analytical_design_omits():
    result = _design(cores=["E 65/32/27"], field_check=True)
    check = result.data["field_check"]
    # the fringing estimate holds: field inductance within 10 % of the required value
    assert check["inductance_field_over_required"] == pytest.approx(1.0, abs=0.10)
    assert check["fringing_factor_field"] == pytest.approx(check["fringing_factor_analytical"], rel=0.10)
    # the omitted loss is not small: several times the analytical copper loss on this design
    assert check["winding_loss_field_over_analytical"] > 3.0
    assert check["winding_proximity_field_W"] > check["winding_dc_and_skin_field_W"]
    assert any(w.code == "field_check_disagrees" for w in result.warnings)
    assert result.values["total_loss_field"].quantity.value == pytest.approx(check["total_loss_field_W"])
    # reported, not used: the ranking figure is still the analytical one
    best = result.data["candidates"][0]
    assert best["ranking_loss_W"] == pytest.approx(best["total_loss_W"])
    assert result.verification.level == "L0"


def test_field_check_that_cannot_run_is_reported():
    result = _design(cores=["ETD 59/31/22"], field_check=True)          # datasheet record: outline without the letters E and F
    assert result.status == "ok"
    assert "not_run" in result.data["candidates"][0]["field_check"]
    assert any(w.code == "field_check_not_run" for w in result.warnings)
