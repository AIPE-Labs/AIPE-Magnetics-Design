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
    assert any(a.id == "gap_guard" for a in result.assumptions)
    assert any(w.code == "analytical_turn_choice" for w in result.warnings)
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
    assert at_limit == any(w.code == "turns_set_by_gap_guard" for w in result.warnings)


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


def _shape(name):
    return next(i for i in dv.view_shape_ids("e") if dv.derived_core(i)[0].name == name)


def test_field_solution_chooses_the_turns_and_ranks():
    analytical = _design(cores=[_shape("E 65/32/27")], materials=["Ferroxcube 3C94"])
    result = _design(cores=[_shape("E 65/32/27")], materials=["Ferroxcube 3C94"], field_check=True)
    assert result.status == "ok"
    best, old = result.data["candidates"][0], analytical.data["candidates"][0]
    check = result.data["field_check"]
    # the analytical choice sits on the gap guard; the field loss has its minimum at fewer turns and a smaller gap
    assert old["turns"] == old["turns_at_gap_limit"]
    assert best["turns"] < old["turns"] and best["turns_by_analytical_loss"] == old["turns"] and not best["turns_on_gap_guard"]
    scan = {row["turns"]: row for row in best["field_turn_scan"]}
    assert scan[best["turns"]]["total_loss_field_W"] == min(row["total_loss_field_W"] for row in scan.values() if row["accepted"])
    assert {best["turns"] - 1, best["turns"] + 1} <= set(scan)              # both neighbours were solved
    assert scan[old["turns"]]["total_loss_field_W"] > 1.1 * best["total_loss_field_W"]
    # the field figures decide; the analytical ones stay next to them
    assert best["ranking_loss_W"] == pytest.approx(best["total_loss_field_W"])
    assert result.values["total_loss_field"].quantity.value == pytest.approx(check["total_loss_field_W"])
    assert result.values["total_loss"].quantity.value == pytest.approx(best["total_loss_W"])
    assert check["winding_loss_field_W"] > 2.0 * check["copper_loss_analytical_W"]
    # the gap from the fringing estimate is confirmed by the field inductance
    assert check["inductance_field_over_required"] == pytest.approx(1.0, abs=0.15)
    # cost and cap are stated
    field_pass = result.data["field_pass"]
    assert field_pass["candidates_from_the_analytical_pass"] == 1 and field_pass["field_solutions"] >= len(scan)
    assert {a.id for a in result.assumptions} >= {"turn_choice", "gap_guard", "inductance_confirmed_by_field", "winding_position"}
    assert {l.code for l in result.limitations} >= {"field_solution_limits", "no_independent_reference", "no_fringing_winding_loss"}
    # L1 evidence only, and the status says what that covers in the same string
    status = result.verification
    assert status.level == "L1" and status.state == "partially_verified"
    assert status.statement.startswith("partially_verified (L1: software correctness only)")
    assert "no loss, temperature or gap figure has been compared with an independent reference" in status.statement
    assert "8 to 16 times" in next(l.statement for l in result.limitations if l.code == "no_independent_reference")
    # strand chosen against the highest significant harmonic: less winding loss in the same design
    strand = check["strand_choice"]
    assert strand["harmonic"] > 1 and strand["winding_loss_field_W"] < check["winding_loss_field_W"]
    assert any(w.code == "strand_thicker_than_skin_depth" for w in result.warnings)


def test_winding_further_from_the_gap_loses_less():
    near = _design(cores=[_shape("E 65/32/27")], materials=["Ferroxcube 3C94"], field_check=True)
    far = _design(cores=[_shape("E 65/32/27")], materials=["Ferroxcube 3C94"], field_check=True,
                  winding_to_leg_spacing={"value": 5.0e-3, "unit": "m"})
    assert far.data["field_check"]["winding_to_leg_spacing_m"] == pytest.approx(5.0e-3)
    assert far.data["candidates"][0]["total_loss_field_W"] < 0.8 * near.data["candidates"][0]["total_loss_field_W"]


def test_a_design_the_field_solution_rejects_is_not_listed():
    # analytically 76 degC; with the winding loss of the field solution it exceeds the temperature limit
    shape = next(i for i in dv.view_shape_ids("etd") if dv.derived_core(i)[0].name == "ETD 44/22/15")
    assert _design(cores=[shape], materials=["Ferroxcube 3C94"]).status == "ok"
    result = _design(cores=[shape], materials=["Ferroxcube 3C94"], field_check=True)
    assert result.status == "rejected" and "with the field loss exceeds" in result.errors[0].message


def test_record_without_the_dimension_letters_keeps_its_analytical_figures_and_says_so():
    result = _design(cores=["ETD 59/31/22"], field_check=True)          # datasheet record: outline without the letters E and F
    assert result.status == "ok"
    assert result.data["field_pass"]["without_field_solution"][0]["reason"].startswith("the dimensions A to F")
    assert any(w.code == "field_pass_not_run" for w in result.warnings)
