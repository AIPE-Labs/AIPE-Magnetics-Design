"""Ring-core inductor without a discrete gap (powder cores), designed from the current waveform of a magnetic slot.

Input is the stress of one single-winding magnetic slot: the winding current over one repetition period and the
inductance the circuit needs (an AIPE-Core Component Stress inductor slot, or a DC current with a triangular
ripple). Data come from the Database design view: the stored B-H curve of the material, its published loss
model and the dimensions of ring-core shapes. For one material and each ring core:

1. Field and flux. ``H(t) = N i(t) / le`` and ``B(t)`` from the stored magnetisation curve (odd in H). Nothing is
   extrapolated: a turn count whose peak field leaves the stored curve is not evaluated.
2. Turns. The smallest ``N`` for which the inductance over the current swing,
   ``L = N Ae (B_max - B_min) / (i_max - i_min)``, reaches the required value. The small-signal inductance at
   zero current and at the current peak are reported with it, because a powder core has no single inductance.
3. Bias check. The differential permeability at the peak current, relative to the low-field permeability of the
   same curve, must stay above ``permeability_retained_min``. This replaces a saturation check against one Bsat
   value: the DC bias is in ``H(t)`` from the start.
4. Core loss. Published model at the AC flux amplitude ``(B_max - B_min) / 2`` with the shape of ``B(t)``. The
   published fits do not depend on bias; a DC flux offset is reported and not accounted for.
5. Winding. Round wire or litz sized from the RMS current and the current density, laid out by
   :mod:`aipe_magnetics_design.geometry.toroid_winding`. Loss = DC resistance times the sum over the current
   harmonics of the skin-effect factor of one round conductor (exact Bessel form). Proximity effect is not
   modelled; for more than one layer the result says the loss is underestimated.
6. Temperature. One lumped surface temperature from the total loss and the outer surface of the wound ring (the
   bore is not counted). Losses are evaluated at the requested temperature, not iterated.

Candidates are ranked by total loss within the one requested material. Materials are not ranked against each
other here: the loss models of powder materials are manufacturer curve fits whose units are not yet confirmed
against a manufacturer document.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from aipe_magnetics_database.common.errors import AIPEMagneticsError, DataNotFoundError, InvalidInputError, OutOfDomainError
from aipe_magnetics_database.common.quantity import Quantity
from aipe_magnetics_database.common.results import EngineeringResult, ErrorRecord
from aipe_magnetics_design import design_view as dv
from aipe_magnetics_design.engineering import formulas as F
from aipe_magnetics_design.engineering.loss_evaluator import FluxShape
from aipe_magnetics_design.engineering.periodic import PiecewiseLinear
from aipe_magnetics_design.geometry.conductors import ConductorSpec, litz_for_area
from aipe_magnetics_design.geometry.toroid_winding import toroid_winding
from aipe_magnetics_design.models.empirical.bh_curve import MU_0, BHCurve

CAP_RING_INDUCTOR = "aipe.magnetics.design_ring_core_inductor"
SAMPLES = 2048
MAX_TURNS = 400


@dataclass
class InductorStress:
    """Stress of one single-winding magnetic slot."""

    frequency: float                     # repetition frequency (Hz)
    current: PiecewiseLinear             # winding current over one period (A)
    inductance_required: float           # H
    source: dict[str, Any]
    assumptions: list[tuple[str, str, str]] = field(default_factory=list)


def stress_from_ripple(*, inductance: float, frequency: float, current_dc: float, ripple_peak_to_peak: float, duty: float = 0.5) -> InductorStress:
    """DC current with a triangular ripple that rises for ``duty`` of the period."""
    if not (inductance > 0 and frequency > 0 and ripple_peak_to_peak >= 0 and 0 < duty < 1):
        raise InvalidInputError("inductance and frequency must be positive, the ripple non-negative and the duty in (0, 1)")
    lo, hi = current_dc - 0.5 * ripple_peak_to_peak, current_dc + 0.5 * ripple_peak_to_peak
    return InductorStress(frequency=frequency, current=PiecewiseLinear(points=((0.0, lo), (duty, hi), (1.0, lo)), unit="A", label="inductor current"),
                          inductance_required=inductance,
                          source={"kind": "ripple", "current_dc_A": current_dc, "ripple_peak_to_peak_A": ripple_peak_to_peak, "duty": duty},
                          assumptions=[("triangular_ripple", f"The current is a DC value of {current_dc:g} A with a triangular ripple of "
                                        f"{ripple_peak_to_peak:g} A peak to peak rising for {duty:g} of the period.", "user_input")])


def stress_from_component_stress(*, path: str | None = None, document: dict[str, Any] | None = None, slot: str | None = None) -> InductorStress:
    """Stress of a single-winding magnetic slot of an AIPE-Core Component Stress document, used as given."""
    import aipe_core
    if (path is None) == (document is None):
        raise InvalidInputError("give exactly one of path or document (an AIPE-Core Component Stress document)")
    if path is not None:
        from aipe_magnetics_database.common.jsonio import sha256_file
        doc = aipe_core.load_component_stress(path)
        origin: dict[str, Any] = {"path": str(path), "sha256": sha256_file(path), "uri": Path(path).resolve().as_uri()}
    else:
        problems = aipe_core.validate_component_stress(document)
        if problems:
            raise InvalidInputError("the Component Stress document does not conform to AIPE-Core: " + "; ".join(problems[:5]))
        doc = aipe_core.ComponentStress.from_dict(document)
        origin = {"document": "in-memory"}
    return slot_stress(doc, slot, origin)


@dataclass
class OperatingPoint:
    """One member of a stress set (or the only stress): ``weight`` is its share in the weighted mean, None when not stated."""

    id: str
    role: str
    weight: float | None
    stress: InductorStress


def operating_points_from_stress_set(path: str, slot: str | None = None) -> tuple[list[OperatingPoint], dict[str, Any]]:
    """Members of an AIPE-Core Component Stress Set, each reduced to the stress of the same single-winding slot."""
    import aipe_core
    from aipe_magnetics_database.common.jsonio import sha256_file
    stress_set = aipe_core.load_stress_set(path)
    points = [OperatingPoint(id=m.id, role=m.role, weight=None if m.weight is None else float(m.weight),
                             stress=slot_stress(m.stress, slot, {"member": m.id, "document": (m.document or {}).get("uri")}))
              for m in stress_set.members]
    if not points:
        raise DataNotFoundError(f"stress set {stress_set.id} has no members")
    return points, {"kind": "component_stress_set", "set_id": stress_set.id, "weight_basis": stress_set.weight_basis, "path": str(path),
                    "sha256": sha256_file(path), "members": [{"id": p.id, "role": p.role, "weight": p.weight} for p in points]}


def slot_stress(doc: Any, slot: str | None, origin: dict[str, Any]) -> InductorStress:
    """Stress of a single-winding slot of a loaded ``aipe_core.ComponentStress``."""
    slots = list(doc.magnetic_slots)
    listing = ", ".join(f"{s.id} ({s.kind})" for s in slots) or "none"
    if slot is not None:
        chosen = [s for s in slots if s.id == slot]
        if not chosen:
            raise DataNotFoundError(f"magnetic slot {slot!r} is not in the document (slots: {listing})")
    else:
        chosen = [s for s in slots if len(s.windings) == 1]
        if len(chosen) != 1:
            raise InvalidInputError(f"the document has {len(chosen)} single-winding slots; name one with slot (magnetic slots: {listing})")
    s = chosen[0]
    if len(s.windings) != 1:
        raise InvalidInputError(f"slot {s.id} has {len(s.windings)} windings; this capability designs single-winding inductors")
    if s.inductance is None:
        raise DataNotFoundError(f"slot {s.id} states no inductance; the required inductance is unknown")
    stress = doc.magnetic_classes[s.symmetry_class]
    period = float(stress.period)
    wave = stress.winding_currents[s.windings[0].id]
    if getattr(wave, "unit", "A") != "A":
        raise InvalidInputError(f"current of {s.windings[0].id}: unit {wave.unit!r} where 'A' is required")
    times = [float(x) / period for x in wave.time]
    if abs(times[0]) > 1e-9 or abs(times[-1] - 1.0) > 1e-9:
        raise InvalidInputError(f"slot {s.id}: the current must cover the whole repetition period (0 .. {period:g} s)")
    times[0], times[-1] = 0.0, 1.0
    current = PiecewiseLinear.from_lists(times, [float(x) for x in wave.values], unit="A", label=f"current of {s.windings[0].id}")
    p = stress.provenance
    assumptions = [("component_stress_source", f"The winding current and the inductance of slot {s.id} are taken as given from the Component "
                    f"Stress document {doc.id} (topology {doc.topology}; method {p.method}, fidelity {p.fidelity}; produced by {p.producer_id} "
                    f"{p.producer_version}).", "user_input")]
    assumptions.extend((f"component_stress_{i + 1}", str(text), "model_assumption") for i, text in enumerate(p.assumptions or ()))
    return InductorStress(frequency=1.0 / period, current=current, inductance_required=float(s.inductance),
                          source={"kind": "component_stress", "document_id": doc.id, "topology": doc.topology, "slot": s.id,
                                  "winding": s.windings[0].id, "dc_bias_current_stated_A": float(stress.dc_bias_current or 0.0),
                                  "provenance": {"method": p.method, "fidelity": p.fidelity, "producer_id": p.producer_id,
                                                 "producer_version": p.producer_version}, **origin},
                          assumptions=assumptions)


def round_wire_skin_factor(diameter: float, frequency: float, resistivity: float) -> float:
    """AC/DC resistance ratio of one isolated round conductor: ``Re[(k r / 2) I0(k r) / I1(k r)]`` with ``k = (1 + j) / delta``."""
    if frequency <= 0:
        return 1.0
    from scipy.special import ive
    kr = (1.0 + 1.0j) * (diameter / 2.0) / F.skin_depth(frequency, resistivity)
    return float(np.real(kr / 2.0 * ive(0, kr) / ive(1, kr)))


def _sampled(current: PiecewiseLinear) -> tuple[np.ndarray, np.ndarray]:
    """Uniform samples plus every breakpoint, so that extrema are kept exactly."""
    t = np.unique(np.concatenate([np.linspace(0.0, 1.0, SAMPLES + 1), [p[0] for p in current.points]]))
    ts, vs = np.array([p[0] for p in current.points]), np.array([p[1] for p in current.points])
    return t, np.interp(t, ts, vs)


def _harmonics(current: PiecewiseLinear) -> tuple[float, np.ndarray]:
    """``(mean, rms of harmonics 1..)`` from uniform samples."""
    ts, vs = np.array([p[0] for p in current.points]), np.array([p[1] for p in current.points])
    x = np.interp(np.arange(SAMPLES) / SAMPLES, ts, vs)
    spectrum = np.fft.rfft(x) / SAMPLES
    return float(spectrum[0].real), np.abs(spectrum[1:]) * math.sqrt(2.0)


def _flux(curve: BHCurve, field: np.ndarray) -> np.ndarray:
    return np.sign(field) * np.interp(np.abs(field), curve.field, curve.flux)


def size_conductor(current_rms: float, current_density: float, kind: str, strand_diameter: float | None) -> ConductorSpec:
    area = current_rms / current_density
    if kind == "litz":
        return litz_for_area(area, strand_diameter or 0.1e-3)
    return ConductorSpec(kind="round", bare_diameter=math.sqrt(4.0 * area / math.pi))


def evaluate(*, stress: InductorStress, curve: BHCurve, evaluator: Any, core: Any, dimensions: dict[str, float], turns: int,
             conductor: ConductorSpec, temperature: float, cooling: Any | None, mu_low: float, hole_fraction: float, coating: float) -> dict[str, Any]:
    """One core with one turn count; returns the numbers and the reasons it is not feasible (empty = feasible)."""
    ae, le, ve = core.effective_area, core.effective_length, core.effective_volume
    t, i = _sampled(stress.current)
    i_peak = float(np.max(np.abs(i)))
    h_peak = turns * i_peak / le
    row: dict[str, Any] = {"core": core.id, "core_name": core.name, "turns": turns, "field_peak_A_per_m": h_peak, "reasons": []}
    if h_peak > curve.field_max:
        row["reasons"].append(f"peak field {h_peak:.4g} A/m is outside the stored B-H curve (0..{curve.field_max:.4g} A/m)")
        return row
    b = _flux(curve, turns * i / le)
    b_max, b_min = float(b.max()), float(b.min())
    swing_i = float(i.max() - i.min())
    mu_peak = curve.differential_permeability(h_peak)
    l_zero = MU_0 * curve.differential_permeability(0.0) * turns ** 2 * ae / le
    l_low = MU_0 * mu_low * turns ** 2 * ae / le
    l_peak = MU_0 * mu_peak * turns ** 2 * ae / le
    l_swing = turns * ae * (b_max - b_min) / swing_i if swing_i > 0 else l_peak
    row.update({"flux_density_max_T": b_max, "flux_density_min_T": b_min, "flux_density_ac_amplitude_T": 0.5 * (b_max - b_min),
                "flux_density_offset_T": 0.5 * (b_max + b_min), "inductance_over_current_swing_H": l_swing,
                "inductance_low_field_H": l_low, "inductance_small_signal_at_peak_current_H": l_peak,
                "inductance_first_segment_at_zero_current_H": l_zero, "permeability_retained_at_peak": mu_peak / mu_low,
                "inductance_over_required": l_swing / stress.inductance_required})
    # winding
    d = dimensions
    layout = toroid_winding(outer_diameter=d["A"], inner_diameter=d["B"], height=d["C"], turns=turns,
                            conductor_outer_diameter=conductor.envelope_diameter(), insulation=coating, minimum_hole_fraction=hole_fraction)
    row["winding"] = layout.as_dict()
    if not layout.fits:
        row["reasons"].append(f"{turns} turns of {conductor.describe()} do not fit: {layout.placed_turns} placed with an open bore of "
                              f"{hole_fraction:g} of the inner diameter")
        return row
    rho = F.copper_resistivity(temperature)
    r_dc = F.dc_resistance(rho, layout.wire_length, conductor.copper_area())
    mean, harmonics = _harmonics(stress.current)
    strand = conductor.strand_diameter if conductor.kind == "litz" else conductor.bare_diameter
    factors = np.array([round_wire_skin_factor(strand, (k + 1) * stress.frequency, rho) for k in range(len(harmonics))])
    copper_dc, copper_ac = r_dc * mean ** 2, float(r_dc * np.sum(factors * harmonics ** 2))
    row.update({"conductor": conductor.describe(), "layers": len(layout.layers), "dc_resistance_ohm": r_dc,
                "skin_factor_at_fundamental": float(factors[0]), "copper_loss_dc_W": copper_dc, "copper_loss_ac_W": copper_ac,
                "copper_loss_W": copper_dc + copper_ac, "current_rms_A": stress.current.rms(), "current_peak_A": i_peak})
    # core loss
    amplitude = 0.5 * (b_max - b_min)
    if amplitude > 0:
        shape = FluxShape.piecewise_linear([(float(a), float(v)) for a, v in zip(t, b)])
        loss = evaluator.loss_density(stress.frequency, amplitude, temperature, shape)
        row.update({"loss_density_W_per_m3": float(loss.loss_density), "core_loss_W": float(loss.loss_density) * ve, "loss_notes": loss.warnings})
    else:
        row.update({"loss_density_W_per_m3": 0.0, "core_loss_W": 0.0, "loss_notes": []})
    row["total_loss_W"] = row["core_loss_W"] + row["copper_loss_W"]
    if cooling is not None:
        from aipe_magnetics_design.design.transformers.waveform_informed import _lumped_surface
        dw, hw, hole = layout.wound_outer_diameter, layout.wound_height, max(layout.remaining_hole_diameter, 0.0)
        area = math.pi * dw * hw + 2.0 * math.pi / 4.0 * (dw ** 2 - hole ** 2)
        thermal = _lumped_surface(row["total_loss_W"], area, cooling, hw)
        thermal["assumptions"].append("outer cylinder and both faces of the wound ring exchange heat; the bore is not counted")
        row["thermal"] = thermal
        row["surface_temperature_K"] = thermal["surface_temperature_K"]
    return row


def _required_turns(stress: InductorStress, curve: BHCurve, ae: float, le: float) -> int | None:
    """Smallest turn count whose inductance over the current swing reaches the requirement, inside the stored curve."""
    _, samples = _sampled(stress.current)
    i_peak, swing_i = float(np.max(np.abs(samples))), float(samples.max() - samples.min())
    for n in range(1, MAX_TURNS + 1):
        h_peak = n * i_peak / le
        if h_peak > curve.field_max:
            return None
        b = _flux(curve, n * samples / le)
        l_swing = (n * ae * float(b.max() - b.min()) / swing_i if swing_i > 0
                   else MU_0 * curve.differential_permeability(h_peak) * n ** 2 * ae / le)
        if l_swing >= stress.inductance_required:
            return n
    return None


def _point_summary(stress: InductorStress) -> dict[str, Any]:
    _, samples = _sampled(stress.current)
    return {"frequency_Hz": stress.frequency, "inductance_required_H": stress.inductance_required, "current_rms_A": stress.current.rms(),
            "current_mean_A": stress.current.mean(), "current_peak_A": float(np.max(np.abs(samples))),
            "current_peak_to_peak_A": float(samples.max() - samples.min())}


def design_ring_core_inductor(request: Any) -> EngineeringResult:
    """Design per :class:`aipe_magnetics_design.api.types.RingCoreInductorRequest`.

    With a stress set the turn count is the largest any member needs, every member is evaluated on that design, a
    candidate is feasible only if it is feasible at every member, and candidates are ranked by the weighted mean of
    the total loss (by the highest member loss when the set states no weights).
    """
    inputs = request.model_dump(mode="json", exclude_none=True)
    temperature = request.temperature.value
    try:
        src = request.stress
        if src.kind == "component_stress_set":
            points, source = operating_points_from_stress_set(src.path, src.slot)
        else:
            if src.kind == "component_stress":
                stress = stress_from_component_stress(path=src.path, document=src.document, slot=src.slot)
            else:
                stress = stress_from_ripple(inductance=src.inductance.value, frequency=src.frequency.value, current_dc=src.current_dc.value,
                                            ripple_peak_to_peak=src.ripple_peak_to_peak.value, duty=src.duty)
            points, source = [OperatingPoint(id="point", role="single", weight=None, stress=stress)], stress.source
        material = dv.view_material(request.material)
        curve = material.bh_curve()
        evaluator = material.loss_evaluator("published")
        core_ids = list(request.cores) if request.cores else dv.view_shape_ids("t")
    except AIPEMagneticsError as error:
        return EngineeringResult.rejected(CAP_RING_INDUCTOR, error, inputs=inputs)

    result = EngineeringResult(capability=CAP_RING_INDUCTOR, inputs=inputs)
    for item in material.sources:
        result.cite(item)
    for point in points:
        for id_, text, basis in point.stress.assumptions:
            result.assume(id_ if len(points) == 1 else f"{point.id}.{id_}", text, basis, ["turns", "total_loss"])
    weights = [p.weight for p in points]
    weighted = len(points) > 1 and all(w is not None for w in weights) and sum(weights) > 0
    mu_low = curve.low_field_permeability()
    rms_max = max(p.stress.current.rms() for p in points)
    conductor = size_conductor(rms_max, request.current_density.value, request.conductor, None if request.strand_diameter is None
                               else request.strand_diameter.value)
    cooling = None
    if request.thermal is not None:
        from aipe_magnetics_design.simulation.thermal.convection import Cooling
        th = request.thermal
        h = th.heat_transfer_coefficient.value if th.heat_transfer_coefficient is not None else (40.0 if th.cooling == "forced" else None)
        cooling = Cooling(mode=th.cooling, ambient=th.ambient.value, forced_h=h if th.cooling == "forced" else None, radiation=th.radiation,
                          emissivity=th.emissivity)
    t_limit = None if request.thermal is None else request.thermal.max_winding_hotspot.value
    retained_min = request.permeability_retained_min

    candidates: list[dict[str, Any]] = []
    not_evaluated: list[dict[str, str]] = []
    for core_id in core_ids:
        try:
            core, derivation = dv.derived_core(core_id)
            dims = derivation.get("dimensions_m") or core.dimensions
            if not all(k in dims for k in ("A", "B", "C")):
                raise DataNotFoundError(f"{core.id}: ring dimensions A, B, C are not stored")
        except AIPEMagneticsError as error:
            not_evaluated.append({"core": core_id, "reason": str(error)})
            continue
        ae, le = core.effective_area, core.effective_length
        needed = [_required_turns(p.stress, curve, ae, le) for p in points]
        if any(n is None for n in needed):
            not_evaluated.append({"core": core.id, "core_name": core.name,
                                  "reason": "the required inductance is not reached before the peak field leaves the stored B-H curve "
                                            f"(or within {MAX_TURNS} turns)"})
            continue
        turns = max(needed)
        rows = [evaluate(stress=p.stress, curve=curve, evaluator=evaluator, core=core, dimensions=dims, turns=turns, conductor=conductor,
                         temperature=temperature, cooling=cooling, mu_low=mu_low, hole_fraction=request.minimum_hole_fraction,
                         coating=request.core_coating.value) for p in points]
        for point, row in zip(points, rows):
            if not row["reasons"]:
                if row["permeability_retained_at_peak"] < retained_min:
                    row["reasons"].append(f"differential permeability at the peak current is {row['permeability_retained_at_peak']:.2f} of the "
                                          f"low-field value (limit {retained_min:g})")
                if t_limit is not None and row.get("surface_temperature_K", 0.0) > t_limit:
                    row["reasons"].append(f"estimated surface temperature {row['surface_temperature_K'] - 273.15:.0f} degC exceeds "
                                          f"{t_limit - 273.15:.0f} degC")
        complete = [r for r in rows if "total_loss_W" in r]
        governing = max(complete, key=lambda r: r["total_loss_W"]) if complete else rows[0]
        row = dict(governing)
        prefix = (lambda p: "" if len(points) == 1 else f"{p.id}: ")
        row["reasons"] = [prefix(p) + reason for p, r in zip(points, rows) for reason in r["reasons"]]
        row["core_derivation"] = {k: derivation.get(k) for k in ("effective_parameters", "method", "dimension_basis", "validation")}
        row["effective_area_m2"], row["effective_length_m"], row["effective_volume_m3"] = ae, le, core.effective_volume
        row["feasible"] = not row["reasons"]
        if len(points) > 1:
            row["governing_operating_point"] = points[rows.index(governing)].id
            row["turns_needed_per_operating_point"] = {p.id: n for p, n in zip(points, needed)}
            row["operating_points"] = [{"id": p.id, "role": p.role, "weight": p.weight,
                                        **{k: r.get(k) for k in ("inductance_over_current_swing_H", "inductance_over_required",
                                                                 "inductance_small_signal_at_peak_current_H", "flux_density_max_T",
                                                                 "flux_density_ac_amplitude_T", "permeability_retained_at_peak", "core_loss_W",
                                                                 "copper_loss_W", "total_loss_W", "surface_temperature_K", "reasons")}}
                                       for p, r in zip(points, rows)]
            if len(complete) == len(rows):
                row["total_loss_highest_W"] = governing["total_loss_W"]
                if weighted:
                    row["total_loss_weighted_W"] = sum(w * r["total_loss_W"] for w, r in zip(weights, rows)) / sum(weights)
        row["ranking_loss_W"] = row.get("total_loss_weighted_W", row.get("total_loss_W"))
        candidates.append(row)

    feasible = sorted((c for c in candidates if c["feasible"]), key=lambda c: c["ranking_loss_W"])
    rejected = [c for c in candidates if not c["feasible"]]
    ranking = ("total loss" if len(points) == 1 else "weighted mean of the total loss over the operating points" if weighted
               else "highest total loss over the operating points (the set states no weights)") + ", within the one requested material"
    governing_point = max(points, key=lambda p: p.stress.current.rms())
    result.data.update({
        "stress": {**source, **_point_summary(governing_point.stress)} if len(points) == 1 else
                  {**source, "slot": points[0].stress.source.get("slot"),
                   "operating_points": [{"id": p.id, "role": p.role, "weight": p.weight, **_point_summary(p.stress)} for p in points]},
        "material": {"id": material.id, "name": material.name, "class": material.material_class},
        "bh_curve": curve.describe(material.initial_permeability), "loss_model": material.loss_model_description(evaluator),
        "conductor": {"description": conductor.describe(), "copper_area_m2": conductor.copper_area(),
                      "outer_diameter_m": conductor.envelope_diameter(), "current_density_A_per_m2": request.current_density.value,
                      "sized_at_current_rms_A": rms_max},
        "search": {"cores_offered": len(core_ids), "evaluated": len(candidates), "feasible": len(feasible),
                   "not_evaluated": len(not_evaluated), "operating_points": len(points), "ranking": ranking},
        "candidates": feasible[:request.max_candidates],
        "rejected_candidates": [{k: c.get(k) for k in ("core", "core_name", "turns", "reasons")} for c in rejected][:50],
        "not_evaluated": not_evaluated[:50]})

    description = result.data["loss_model"]
    result.warn("loss_model_status", f"Core loss of {material.name}: {description.get('verification')}.")
    result.limit("loss_model_status", f"The core-loss model is {description.get('verification')}. " + str(description.get("validity_note") or ""))
    if description.get("equation_basis"):
        result.assume("loss_equation_basis", str(description["equation_basis"]), "model_assumption", ["core_loss", "total_loss"])
    result.assume("bh_curve", f"Flux density and inductance follow the stored B-H curve {curve.record_id} "
                  f"({'%.0f degC' % (curve.temperature - 273.15) if curve.temperature else 'temperature not stated'}), linearly interpolated, "
                  f"used at {temperature - 273.15:.0f} degC without correction.", "model_assumption", ["turns", "inductance"])
    result.assume("conductor_sizing", f"Conductor sized for {request.current_density.value / 1e6:g} A/mm2 at the "
                  f"{'highest ' if len(points) > 1 else ''}RMS current ({rms_max:.3g} A): {conductor.describe()}.", "user_input", ["copper_loss"])
    if len(points) > 1:
        result.assume("stress_set", f"The design is sized for the largest turn count any of the {len(points)} operating points needs and is "
                      f"evaluated at each of them; ranking: {ranking}.", "model_assumption", ["turns", "total_loss"])
    result.limit("permeability_tolerance", "The manufacturing tolerance of the permeability (typically several percent for powder cores) is not "
                 "stored; the inductance is a nominal value.")
    result.limit("no_proximity_effect", "Winding loss uses the skin effect of one isolated conductor per harmonic; proximity effect between turns "
                 "and layers is not modelled, so the AC copper loss is a lower bound, more so for more than one layer.")
    result.limit("loss_without_bias", "The published loss fits do not depend on DC bias; a DC flux offset is reported and not accounted for.")
    result.limit("lumped_thermal", "The temperature is one lumped surface value; no hot spot is resolved and losses are evaluated at the "
                 "requested temperature without iteration.")
    result.limit("no_hardware_validation", "No hardware was built or measured; results are design estimates, not qualification data.")
    result.limit("single_material", "Candidates are ranked within one material. Materials are not ranked against each other: the units of the "
                 "manufacturer loss fits are not confirmed against a manufacturer document.")

    from aipe_magnetics_design.engineering._verification import software_only_status
    result.verification = software_only_status(CAP_RING_INDUCTOR, "The loss comes from a manufacturer curve fit whose units are not "
                                               "confirmed against a manufacturer document; the design has no field check.")
    result.limit("no_independent_reference", "No loss, temperature or inductance figure of this design has been compared with an "
                 "independent reference (measurement, field solution or published worked example).")
    if not feasible:
        reasons = sorted({r for c in rejected for r in c["reasons"]} | {n["reason"] for n in not_evaluated})
        result.status = "rejected"
        result.errors.append(ErrorRecord(code="no_feasible_candidate", message="No ring core gave a feasible design. Reasons: "
                                         + "; ".join(reasons[:6]) + (f"; ... ({len(reasons) - 6} more)" if len(reasons) > 6 else ""),
                                         details={"evaluated": len(candidates), "not_evaluated": len(not_evaluated)}))
        return result
    best = feasible[0]
    required = max(p.stress.inductance_required for p in points)
    result.data["selected"] = {"core": best["core"], "core_name": best["core_name"], "turns": best["turns"]}
    result.data["core_derivation"] = best["core_derivation"]
    at = "" if len(points) == 1 else f" (operating point {best['governing_operating_point']}, the one with the highest loss)"
    result.add_value("turns", "Turns", Quantity(value=float(best["turns"]), unit="1"), status="calculated")
    for key, label, unit in (("inductance_over_current_swing_H", "Inductance over the current swing", "H"),
                             ("inductance_low_field_H", "Inductance at low field", "H"),
                             ("inductance_small_signal_at_peak_current_H", "Small-signal inductance at the peak current", "H"),
                             ("flux_density_max_T", "Highest flux density", "T"),
                             ("flux_density_ac_amplitude_T", "AC flux density amplitude", "T"),
                             ("permeability_retained_at_peak", "Differential permeability at the peak current / low-field value", "1"),
                             ("core_loss_W", "Core loss", "W"), ("copper_loss_W", "Copper loss (skin effect only)", "W"),
                             ("total_loss_W", "Total estimated loss", "W"), ("surface_temperature_K", "Estimated surface temperature", "K"),
                             ("total_loss_weighted_W", "Total estimated loss, weighted mean over the operating points", "W")):
        if best.get(key) is not None:
            name = key.rsplit("_", 1)[0] if key.endswith(("_H", "_T", "_W", "_K")) else key
            result.add_value(name, label + ("" if key in ("inductance_low_field_H", "total_loss_weighted_W") else at),
                             Quantity(value=float(best[key]), unit=unit), status="estimated")
    if abs(best["flux_density_offset_T"]) > 1e-3 * max(best["flux_density_ac_amplitude_T"], 1e-12):
        result.warn("dc_bias", f"The flux has a DC offset of {best['flux_density_offset_T']:.3f} T. It is included in the field, the inductance "
                    "and the permeability check; the core-loss fit does not depend on it.")
    if best["layers"] > 1:
        result.warn("multi_layer_winding", f"The winding has {best['layers']} layers; the AC copper loss is underestimated (no proximity effect).")
    for note in best.get("loss_notes") or []:
        if "minor loops" in note:
            result.warn("minor_loops", note)
    if best["inductance_over_required"] > 1.10:
        result.warn("inductance_above_required", f"With an integer turn count the inductance over the current swing is "
                    f"{best['inductance_over_required']:.2f} times the required value{at}.")
    if best["inductance_low_field_H"] > 1.2 * required:
        result.warn("inductance_varies_with_current", f"The inductance at low current is {best['inductance_low_field_H'] / required:.2f} "
                    "times the required value; the circuit sees a current-dependent inductance.")
    return result


__all__ = ["CAP_RING_INDUCTOR", "InductorStress", "OperatingPoint", "operating_points_from_stress_set", "slot_stress", "design_ring_core_inductor", "evaluate", "round_wire_skin_factor", "size_conductor",
           "stress_from_component_stress", "stress_from_ripple"]
