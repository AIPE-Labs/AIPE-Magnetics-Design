"""One entry for a magnetic slot of an AIPE-Core Component Stress record or stress set."""

from __future__ import annotations

import pytest

import aipe_core
from aipe_magnetics_design import api, design_view as dv

STRESS = str(aipe_core.example_path("dab-10kw/component-stress"))
STRESS_SET = str(aipe_core.example_path("dab-10kw/component-stress-set"))
needs_view = pytest.mark.skipif(not dv.available(), reason="the Database design view (aipe-magnetics-database >= 0.4) is not installed")
INDUCTOR = {"construction": "ring_core_powder", "material": "Magnetics Kool Mµ 26", "conductor": "litz", "cores": ["T 58/26/24", "T 50/25/19"]}


def test_two_winding_slot_gives_the_waveform_informed_transformer_design():
    by_slot = api.design_magnetic_slot(stress={"kind": "component_stress", "path": STRESS, "slot": "magnetic.transformer"})
    direct = api.design_transformer_from_waveforms(frequency={"value": 100e3, "unit": "Hz"}, turns_ratio_target=2.0,
                                                   waveforms={"kind": "component_stress", "path": STRESS, "slot": "magnetic.transformer"})
    assert by_slot.status == direct.status == "ok"
    assert by_slot.capability == direct.capability                       # the result of the design that ran
    a, b = by_slot.data["candidates"][0], direct.data["candidates"][0]
    assert (a["core"], a["material"], a["turns"]) == (b["core"], b["material"], b["turns"])
    assert a["total_loss_W"] == pytest.approx(b["total_loss_W"], rel=1e-12)
    assert by_slot.data["slot_entry"]["path"] == "waveform_informed_transformer"


def test_slot_must_be_named_when_the_record_has_several():
    result = api.design_magnetic_slot(stress={"kind": "component_stress", "path": STRESS})
    assert result.status == "rejected"
    assert "magnetic.series-inductor (inductor, 1 winding)" in result.errors[0].message
    unknown = api.design_magnetic_slot(stress={"kind": "component_stress", "path": STRESS, "slot": "magnetic.none"})
    assert unknown.status == "rejected" and "is not in the document" in unknown.errors[0].message


def test_quantities_of_the_stress_record_cannot_be_overridden():
    result = api.design_magnetic_slot(stress={"kind": "component_stress", "path": STRESS, "slot": "magnetic.transformer"},
                                      transformer={"turns_ratio_target": 3.0})
    assert result.status == "rejected" and "taken from the stress record" in result.errors[0].message


@needs_view
def test_single_winding_slot_gives_the_ring_core_inductor_and_needs_a_material():
    missing = api.design_magnetic_slot(stress={"kind": "component_stress", "path": STRESS, "slot": "magnetic.series-inductor"})
    assert missing.status == "rejected" and "inductor.construction" in missing.errors[0].message
    no_material = api.design_magnetic_slot(stress={"kind": "component_stress", "path": STRESS, "slot": "magnetic.series-inductor"},
                                           inductor={"construction": "ring_core_powder"})
    assert no_material.status == "rejected" and "inductor.material" in no_material.errors[0].message
    result = api.design_magnetic_slot(stress={"kind": "component_stress", "path": STRESS, "slot": "magnetic.series-inductor"}, inductor=INDUCTOR)
    assert result.status == "ok" and result.capability == "aipe.magnetics.design_ring_core_inductor"
    assert result.data["slot_entry"]["path"] == "ring_core_inductor"
    # software-correctness evidence only: the status carries that scope, and the limitation stands next to it
    assert result.verification.level == "L1" and result.verification.state == "partially_verified"
    assert result.verification.statement.startswith("partially_verified (L1: software correctness only)")
    assert any(l.code == "no_independent_reference" for l in result.limitations)
    assert result.values["inductance_over_current_swing"].quantity.value >= 35e-6


@needs_view
def test_stress_set_inductor_is_sized_for_every_member_and_ranked_by_the_weighted_loss():
    result = api.design_magnetic_slot(stress={"kind": "component_stress_set", "path": STRESS_SET, "slot": "magnetic.series-inductor"},
                                      inductor=INDUCTOR)
    assert result.status == "ok"
    best = result.data["candidates"][0]
    points = {p["id"]: p for p in best["operating_points"]}
    assert set(points) == {"member.rated", "member.half-load"}
    assert best["turns"] == max(best["turns_needed_per_operating_point"].values())
    assert all(p["inductance_over_required"] >= 1.0 for p in points.values())
    assert best["total_loss_weighted_W"] == pytest.approx(0.3 * points["member.rated"]["total_loss_W"] + 0.7 * points["member.half-load"]["total_loss_W"])
    assert best["governing_operating_point"] == "member.rated"
    assert points["member.half-load"]["total_loss_W"] < points["member.rated"]["total_loss_W"]
    ranked = [c["total_loss_weighted_W"] for c in result.data["candidates"]]
    assert ranked == sorted(ranked)


def test_stress_set_transformer_is_designed_at_the_sizing_member_and_checked_at_the_others():
    result = api.design_magnetic_slot(stress={"kind": "component_stress_set", "path": STRESS_SET, "slot": "magnetic.transformer"})
    assert result.status == "ok"
    entry = result.data["slot_entry"]
    assert entry["sizing_member"]["id"] == "member.rated"
    points = {p["id"]: p for p in entry["operating_points"]}
    assert all(p["found"] for p in points.values())
    # same voltages at half load: the flux and the core loss are the same, the copper loss is lower
    assert points["member.half-load"]["core_loss_W"] == pytest.approx(points["member.rated"]["core_loss_W"], rel=1e-9)
    assert points["member.half-load"]["copper_loss_W"] < points["member.rated"]["copper_loss_W"]
    assert entry["total_loss_weighted_W"] == pytest.approx(0.3 * points["member.rated"]["total_loss_W"] + 0.7 * points["member.half-load"]["total_loss_W"])
    assert any(l.code == "stress_set_check_only" for l in result.limitations)


@needs_view
def test_single_winding_slot_as_a_gapped_ferrite_inductor():
    result = api.design_magnetic_slot(stress={"kind": "component_stress", "path": STRESS, "slot": "magnetic.series-inductor"},
                                      inductor={"construction": "gapped_ferrite", "materials": ["TDK N87"], "cores": ["E 65/32/27", "E 42/21/15"], "field_check": False})
    assert result.status == "ok" and result.capability == "aipe.magnetics.design_gapped_ferrite_inductor"
    assert result.data["slot_entry"]["path"] == "gapped_ferrite_inductor"
    assert any(l.code == "no_fringing_winding_loss" for l in result.limitations)
