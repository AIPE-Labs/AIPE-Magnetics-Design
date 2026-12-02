"""One entry for "design the magnetic component of this slot".

Input is an AIPE-Core Component Stress document, or a Component Stress Set (the same design at several operating
points), and the id of one magnetic slot. The slot decides the construction:

- two windings  -> waveform-informed transformer design (:mod:`...design.transformers.waveform_informed`);
- one winding   -> an inductor of the construction the request names: a gapped ferrite E / ETD pair
  (:mod:`...design.inductors.gapped_ferrite`) or a ring core without a discrete gap (:mod:`...design.inductors.ring_core`).

Nothing is recomputed from converter parameters: frequency, turns ratio, currents, flux linkage and the slot
inductance are those of the stress record. The result is the result of the design that ran (its capability id and
verification status are unchanged) with ``data.slot_entry`` saying which slot was designed, by which path, and for
a set which member sized the design and what the design does at the other members.

Stress sets:

- single-winding slot: handled inside the ring-core design (largest turn count any member needs; every member
  evaluated; ranking by the weighted mean loss).
- two-winding slot: the design is made at the member with the largest flux-linkage swing (it sets the turns). The
  selected material, core and turns are then looked for among the feasible candidates of every other member. A
  member at which that design is not among the feasible candidates is reported; the design is then not shown to
  work at that member. This is a check of the selected design, not a joint optimisation over the members.
"""

from __future__ import annotations

from typing import Any

from aipe_magnetics_database.common.errors import AIPEMagneticsError, DataNotFoundError, InvalidInputError
from aipe_magnetics_database.common.results import EngineeringResult

CAP_SLOT = "aipe.magnetics.design_magnetic_slot"
#: Request fields of the two designs that the slot entry sets itself from the stress record.
TRANSFORMER_FROM_STRESS = ("frequency", "waveforms", "turns_ratio_target")
INDUCTOR_FROM_STRESS = ("stress",)


def _load(spec: Any) -> tuple[list[tuple[str, str, float | None, Any]], dict[str, Any]]:
    """``[(member id, role, weight, ComponentStress)]`` and a description of the source."""
    import aipe_core
    if spec.kind == "component_stress_set":
        stress_set = aipe_core.load_stress_set(spec.path)
        members = [(m.id, m.role, None if m.weight is None else float(m.weight), m.stress) for m in stress_set.members]
        if not members:
            raise DataNotFoundError(f"stress set {stress_set.id} has no members")
        return members, {"kind": spec.kind, "set_id": stress_set.id, "weight_basis": stress_set.weight_basis, "path": str(spec.path)}
    if spec.path is not None:
        doc = aipe_core.load_component_stress(spec.path)
        return [("point", "single", None, doc)], {"kind": spec.kind, "document_id": doc.id, "path": str(spec.path)}
    problems = aipe_core.validate_component_stress(spec.document)
    if problems:
        raise InvalidInputError("the Component Stress document does not conform to AIPE-Core: " + "; ".join(problems[:5]))
    doc = aipe_core.ComponentStress.from_dict(spec.document)
    return [("point", "single", None, doc)], {"kind": spec.kind, "document_id": doc.id, "document": "in-memory"}


def _slot(doc: Any, slot_id: str | None) -> Any:
    slots = list(doc.magnetic_slots)
    listing = ", ".join(f"{s.id} ({s.kind}, {len(s.windings)} winding{'s' if len(s.windings) != 1 else ''})" for s in slots) or "none"
    if slot_id is None:
        if len(slots) != 1:
            raise InvalidInputError(f"the document has {len(slots)} magnetic slots; name one with stress.slot (slots: {listing})")
        return slots[0]
    for s in slots:
        if s.id == slot_id:
            return s
    raise DataNotFoundError(f"magnetic slot {slot_id!r} is not in the document {doc.id} (slots: {listing})")


def _swing(doc: Any, slot: Any) -> float:
    linkage = doc.magnetic_classes[slot.symmetry_class].flux_linkage
    values = [float(v) for v in linkage.values]
    return max(values) - min(values)


def _transformer(request: Any, members: list, slot_id: str, source: dict[str, Any], created_at: str | None, export_state: bool) -> EngineeringResult:
    from aipe_magnetics_design.api.types import WaveformInformedTransformerRequest
    from aipe_magnetics_design.design.transformers import waveform_informed as wd

    options = dict(request.transformer or {})
    fixed = [k for k in TRANSFORMER_FROM_STRESS if k in options]
    if fixed:
        raise InvalidInputError(f"transformer options {fixed} are taken from the stress record and cannot be given")

    def build(doc: Any, **override: Any) -> Any:
        slot = _slot(doc, slot_id)
        stress = doc.magnetic_classes[slot.symmetry_class]
        by_id = {w.id: w for w in slot.windings}
        primary = by_id.get(stress.reference_winding) or slot.windings[0]
        secondary = next(w for w in slot.windings if w.id != primary.id)
        if not primary.relative_turns or not secondary.relative_turns:
            raise InvalidInputError(f"slot {slot.id}: relative_turns of both windings are required for a transformer")
        return WaveformInformedTransformerRequest(
            frequency={"value": 1.0 / float(stress.period), "unit": "Hz"},
            waveforms={"kind": "component_stress", "document": doc.to_dict(), "slot": slot.id},
            turns_ratio_target=float(primary.relative_turns) / float(secondary.relative_turns), **{**options, **override})

    sizing = max(members, key=lambda m: _swing(m[3], _slot(m[3], slot_id)))
    result = wd.design_transformer_from_waveforms(build(sizing[3]), created_at=created_at, export_state=export_state)
    entry: dict[str, Any] = {"capability": CAP_SLOT, "slot": slot_id, "path": "waveform_informed_transformer", "source": source}
    result.data["slot_entry"] = entry
    if len(members) == 1 or result.status != "ok":
        return result
    best = result.data["candidates"][0]
    entry["sizing_member"] = {"id": sizing[0], "basis": "largest flux-linkage swing of the slot"}
    points = [{"id": sizing[0], "role": sizing[1], "weight": sizing[2], "found": True, "total_loss_W": best["total_loss_W"],
               "core_loss_W": best["core_loss_W"], "copper_loss_W": best["copper_loss_W"]}]
    for member_id, role, weight, doc in members:
        if member_id == sizing[0]:
            continue
        point: dict[str, Any] = {"id": member_id, "role": role, "weight": weight, "found": False}
        try:
            other = wd.design_transformer_from_waveforms(build(doc, materials=[best["material"]], cores=[best["core"]], max_candidates=50))
            same = [c for c in other.data.get("candidates") or []
                    if c["turns"] == best["turns"] and c.get("arrangement") == best.get("arrangement") and c["material"] == best["material"]]
            if same:
                point.update({"found": True, "total_loss_W": same[0]["total_loss_W"], "core_loss_W": same[0]["core_loss_W"],
                              "copper_loss_W": same[0]["copper_loss_W"]})
            else:
                point["reason"] = ("the selected design is not among the feasible candidates at this operating point"
                                   + (f" ({other.errors[0].message[:200]})" if other.errors else ""))
        except AIPEMagneticsError as error:
            point["reason"] = str(error)
        points.append(point)
    entry["operating_points"] = points
    missing = [p["id"] for p in points if not p["found"]]
    if missing:
        result.warn("selected_design_not_shown_at_member", "The selected design was not found among the feasible candidates at operating "
                    f"point(s) {', '.join(missing)}; it is not shown to work there.")
    elif all(p["weight"] is not None for p in points) and sum(p["weight"] for p in points) > 0:
        entry["total_loss_weighted_W"] = sum(p["weight"] * p["total_loss_W"] for p in points) / sum(p["weight"] for p in points)
    result.limit("stress_set_check_only", "With a stress set the transformer is designed at one member (largest flux-linkage swing) and the "
                 "selected design is checked at the others; the members are not optimised jointly.")
    return result


CONSTRUCTIONS = ("ring_core_powder", "gapped_ferrite")


def _inductor(request: Any, members: list, slot_id: str, source: dict[str, Any]) -> EngineeringResult:
    from aipe_magnetics_design.api.types import GappedFerriteInductorRequest, RingCoreInductorRequest

    options = dict(request.inductor or {})
    fixed = [k for k in INDUCTOR_FROM_STRESS if k in options]
    if fixed:
        raise InvalidInputError(f"inductor options {fixed} are taken from the stress record and cannot be given")
    construction = options.pop("construction", None)
    if construction not in CONSTRUCTIONS:
        raise InvalidInputError("a single-winding slot needs inductor.construction: 'gapped_ferrite' (E or ETD core pair with an air gap; "
                                "give inductor.materials) or 'ring_core_powder' (ring core without a discrete gap; give inductor.material). "
                                "The construction is not chosen for you: the two are not compared on one basis")
    spec = request.stress
    stress = {"kind": spec.kind, "slot": slot_id, **({"path": spec.path} if spec.path is not None else {"document": spec.document})}
    entry = {"capability": CAP_SLOT, "slot": slot_id, "source": source}
    if construction == "ring_core_powder":
        from aipe_magnetics_design.design.inductors import ring_core as rc
        if "material" not in options:
            raise InvalidInputError("ring_core_powder is designed in one material: give inductor.material (powder materials are not ranked "
                                    "against each other; see the limitations of the ring-core design)")
        result = rc.design_ring_core_inductor(RingCoreInductorRequest(stress=stress, **options))
        entry.update({"path": "ring_core_inductor", "construction": "ring core without a discrete gap (powder core)"})
    else:
        from aipe_magnetics_design.design.inductors import gapped_ferrite as gf
        if "materials" not in options:
            raise InvalidInputError("gapped_ferrite needs inductor.materials (one or more ferrites of the design view)")
        result = gf.design_gapped_ferrite_inductor(GappedFerriteInductorRequest(stress=stress, **options))
        entry.update({"path": "gapped_ferrite_inductor", "construction": "E or ETD core pair with one air gap in the centre leg"})
    result.data["slot_entry"] = entry
    return result


def design_magnetic_slot(request: Any, *, created_at: str | None = None, export_state: bool = False) -> EngineeringResult:
    """Design per :class:`aipe_magnetics_design.api.types.MagneticSlotDesignRequest`."""
    inputs = request.model_dump(mode="json", exclude_none=True)
    try:
        members, source = _load(request.stress)
        slot = _slot(members[0][3], request.stress.slot)
        windings = len(slot.windings)
        for _id, _role, _weight, doc in members[1:]:
            if len(_slot(doc, slot.id).windings) != windings:
                raise InvalidInputError(f"slot {slot.id} has a different number of windings in member {_id}")
        if windings == 2:
            return _transformer(request, members, slot.id, source, created_at, export_state)
        if windings == 1:
            return _inductor(request, members, slot.id, source)
        raise InvalidInputError(f"slot {slot.id} has {windings} windings; slots with one or two windings are designed")
    except AIPEMagneticsError as error:
        return EngineeringResult.rejected(CAP_SLOT, error, inputs=inputs)
    except ValueError as error:      # request of the dispatched design is invalid (pydantic)
        return EngineeringResult.rejected(CAP_SLOT, InvalidInputError(str(error)), inputs=inputs)


__all__ = ["CAP_SLOT", "CONSTRUCTIONS", "INDUCTOR_FROM_STRESS", "TRANSFORMER_FROM_STRESS", "design_magnetic_slot"]
