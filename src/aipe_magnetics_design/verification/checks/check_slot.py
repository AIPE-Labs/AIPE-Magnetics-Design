"""L1 verification checks (software correctness only) for the slot entry and the two inductor designs.

These records say that the code does what it says: the slot entry dispatches as documented, quantities of the
stress record cannot be overridden, invalid input is rejected, and equal input gives equal output. They say
**nothing** about the physics: no loss, temperature or gap figure of the inductor designs has been compared with
an independent reference, so no L2 or L3 record is registered for them, and their results state that scope next
to the status (``engineering._verification.SOFTWARE_ONLY_SCOPE``).

* ``slot.transformer-slot-equals-direct-design`` (software)
* ``slot.stress-record-is-authoritative`` (invalid_input_rejection)
* ``ring-core-inductor.deterministic-and-rejects-invalid-input`` (determinism)
* ``gapped-ferrite-inductor.deterministic-and-rejects-invalid-input`` (determinism)

All four use the example records shipped in the ``aipe-core`` package (``dab-10kw/component-stress``).
"""

from __future__ import annotations

from typing import Any

from aipe_magnetics_design.design.inductors.gapped_ferrite import CAP_GAPPED_INDUCTOR
from aipe_magnetics_design.design.inductors.ring_core import CAP_RING_INDUCTOR
from aipe_magnetics_design.design.slot import CAP_SLOT
from aipe_magnetics_design.engineering._verification import SOFTWARE_ONLY_SCOPE
from aipe_magnetics_design.verification.suite import CheckResult, check

TRANSFORMER, INDUCTOR = "magnetic.transformer", "magnetic.series-inductor"
POWDER, FERRITE = "Magnetics Kool Mµ 26", "TDK N87"


def _stress() -> str:
    import aipe_core
    return str(aipe_core.example_path("dab-10kw/component-stress"))


def _rejected(result: Any, text: str) -> bool:
    return result.status == "rejected" and any(text in e.message for e in result.errors)


@check(id="slot.transformer-slot-equals-direct-design", capability=CAP_SLOT, level="L1", kind="software",
       description="For a two-winding slot design_magnetic_slot returns the result of design_transformer_from_waveforms on the same "
                   "stress record: same capability id, material, core, turns and total loss; data.slot_entry names the path.",
       method="AIPE-Core example dab-10kw/component-stress, slot magnetic.transformer: design through the slot entry and directly "
              "(frequency 100 kHz, turns ratio 2 from the record) and compare.")
def transformer_slot_equals_direct_design() -> CheckResult:
    import aipe_magnetics_design.api as api
    by_slot = api.design_magnetic_slot(stress={"kind": "component_stress", "path": _stress(), "slot": TRANSFORMER})
    direct = api.design_transformer_from_waveforms(frequency={"value": 100e3, "unit": "Hz"}, turns_ratio_target=2.0,
                                                   waveforms={"kind": "component_stress", "path": _stress(), "slot": TRANSFORMER})
    if by_slot.status != "ok" or direct.status != "ok":
        return CheckResult(passed=False, notes=[f"status {by_slot.status} / {direct.status}"])
    a, b = by_slot.data["candidates"][0], direct.data["candidates"][0]
    problems = []
    if by_slot.capability != direct.capability:
        problems.append("capability ids differ")
    if (a["core"], a["material"], a["turns"]) != (b["core"], b["material"], b["turns"]):
        problems.append("selected designs differ")
    if abs(a["total_loss_W"] - b["total_loss_W"]) > 1e-12 * b["total_loss_W"]:
        problems.append("total losses differ")
    if by_slot.data.get("slot_entry", {}).get("path") != "waveform_informed_transformer":
        problems.append("slot_entry.path is not the transformer path")
    return CheckResult(passed=not problems, notes=problems, metrics={"total_loss_W": a["total_loss_W"]})


@check(id="slot.stress-record-is-authoritative", capability=CAP_SLOT, level="L1", kind="invalid_input_rejection",
       description="The slot entry rejects a request that overrides a quantity of the stress record, a record with several slots and no "
                   "slot id (listing the slots), an unknown slot id, and a single-winding slot without a named construction.",
       method="AIPE-Core example dab-10kw/component-stress: four invalid requests; each must be rejected with the stated reason.")
def stress_record_is_authoritative() -> CheckResult:
    import aipe_magnetics_design.api as api
    stress = {"kind": "component_stress", "path": _stress()}
    cases = {
        "override": _rejected(api.design_magnetic_slot(stress={**stress, "slot": TRANSFORMER}, transformer={"turns_ratio_target": 3.0}),
                              "taken from the stress record"),
        "no_slot_id": _rejected(api.design_magnetic_slot(stress=stress), "magnetic.series-inductor (inductor, 1 winding)"),
        "unknown_slot": _rejected(api.design_magnetic_slot(stress={**stress, "slot": "magnetic.none"}), "is not in the document"),
        "no_construction": _rejected(api.design_magnetic_slot(stress={**stress, "slot": INDUCTOR}), "inductor.construction"),
    }
    return CheckResult(passed=all(cases.values()), notes=[k for k, ok in cases.items() if not ok], metrics={k: float(v) for k, v in cases.items()})


def _same(first: Any, second: Any, keys: tuple[str, ...]) -> list[str]:
    if first.status != "ok" or second.status != "ok":
        return [f"status {first.status} / {second.status}"]
    a, b = first.data["candidates"][0], second.data["candidates"][0]
    return [f"{k} differs between two runs" for k in keys if a.get(k) != b.get(k)]


@check(id="ring-core-inductor.deterministic-and-rejects-invalid-input", capability=CAP_RING_INDUCTOR, level="L1", kind="determinism",
       description="The ring-core inductor design gives identical output for identical input, rejects a field outside the stored B-H "
                   "curve instead of extrapolating, and is rejected for a single-winding slot when no material is named.",
       method="AIPE-Core example dab-10kw/component-stress, slot magnetic.series-inductor, Kool Mu 26 on two ring shapes, run twice; "
              "a 300 A / 5 mH request on T 50/25/19; a request without inductor.material.")
def ring_core_inductor_software() -> CheckResult:
    import aipe_magnetics_design.api as api
    request = dict(stress={"kind": "component_stress", "path": _stress(), "slot": INDUCTOR},
                   inductor={"construction": "ring_core_powder", "material": POWDER, "conductor": "litz", "cores": ["T 58/26/24", "T 50/25/19"]})
    problems = _same(api.design_magnetic_slot(**request), api.design_magnetic_slot(**request),
                     ("core", "turns", "total_loss_W", "inductance_over_current_swing_H", "surface_temperature_K"))
    from aipe_magnetics_design.api.types import RingCoreInductorRequest
    from aipe_magnetics_design.design.inductors.ring_core import design_ring_core_inductor
    q = lambda value, unit: {"value": value, "unit": unit}  # noqa: E731
    far = design_ring_core_inductor(RingCoreInductorRequest(
        stress={"kind": "ripple", "inductance": q(5e-3, "H"), "frequency": q(50e3, "Hz"), "current_dc": q(300.0, "A"),
                "ripple_peak_to_peak": q(10.0, "A")}, material=POWDER, cores=["T 50/25/19"]))
    if far.status != "rejected" or "leaves the stored B-H curve" not in far.data["not_evaluated"][0]["reason"]:
        problems.append("a field outside the stored curve was not refused")
    if not _rejected(api.design_magnetic_slot(stress=request["stress"], inductor={"construction": "ring_core_powder"}), "inductor.material"):
        problems.append("a request without a material was not rejected")
    return CheckResult(passed=not problems, notes=problems)


@check(id="gapped-ferrite-inductor.deterministic-and-rejects-invalid-input", capability=CAP_GAPPED_INDUCTOR, level="L1", kind="determinism",
       description="The gapped ferrite inductor design, including its 2-D field pass, gives identical output for identical input and "
                   "rejects a powder material.",
       method="AIPE-Core example dab-10kw/component-stress, slot magnetic.series-inductor, N87 on the design-view shape E 65/32/27 with "
              "the field pass, run twice; the same request with Kool Mu 26.")
def gapped_ferrite_inductor_software() -> CheckResult:
    import aipe_magnetics_design.api as api
    from aipe_magnetics_design import design_view as dv
    shape = next(i for i in dv.view_shape_ids("e") if dv.derived_core(i)[0].name == "E 65/32/27")
    stress = {"kind": "component_stress", "path": _stress(), "slot": INDUCTOR}
    request = dict(stress=stress, inductor={"construction": "gapped_ferrite", "materials": [FERRITE], "cores": [shape]})
    first, second = api.design_magnetic_slot(**request), api.design_magnetic_slot(**request)
    problems = _same(first, second, ("core", "turns", "air_gap_m", "total_loss_W", "total_loss_field_W", "winding_loss_field_W"))
    if not problems and "total_loss_field_W" not in first.data["candidates"][0]:
        problems.append("the field pass did not run")
    powder = api.design_magnetic_slot(stress=stress, inductor={"construction": "gapped_ferrite", "materials": [POWDER], "cores": [shape]})
    if not _rejected(powder, "this design is for ferrites"):
        problems.append("a powder material was not rejected")
    return CheckResult(passed=not problems, notes=problems)


__all__ = ["SOFTWARE_ONLY_SCOPE"]
