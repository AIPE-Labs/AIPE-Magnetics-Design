"""Gapped ferrite inductor on an E or ETD core pair, designed from the current waveform of a single-winding slot.

Data come from the Database design view: Bsat, initial permeability and the published loss model of the
material, core dimensions and the effective parameters computed from them, a generic coil former. For every
material / core pair and a few turn counts:

1. Turns. ``N_min = ceil(L I_pk / (B_allow Ae_min))`` with ``B_allow`` from the flux-limit policy and Bsat at the
   design temperature, and ``Ae_min`` the smallest effective area over the dimension tolerances. Every turn count
   from ``N_min`` to the largest that fits the window is evaluated (more turns: less flux and core loss, more
   copper) and the one with the lowest loss is kept. Turn counts whose gap exceeds ``max_gap_over_window_height``
   (default 0.1) are excluded: the loss of a large gap in the winding is not modelled, so minimising the computed
   loss alone would run to a very large gap.
2. Air gap. Series reluctance of core and one gap in the centre leg, with a fringing factor:
   ``L = mu_0 N^2 Ae F / (lg + le / mu_i)``, ``F = 1 + (lg / sqrt(Ae)) ln(2 G / lg)`` (McLyman), ``G`` the window
   height. Solved for ``lg`` by iteration. The gap length is a starting value for the bench, not a tolerance-grade
   number: the fringing factor is an empirical estimate.
3. Flux. ``B(t) = L i(t) / (N Ae)``: with a gap the inductance is taken as constant up to ``B_allow``.
4. Core loss. Published model at the amplitude ``(B_max - B_min) / 2`` with the shape of ``i(t)``.
5. Winding. Round wire or litz sized from the RMS current; it must fit the usable window of the coil former with
   square packing. Loss = DC resistance times, per harmonic, the skin-effect factor of one isolated conductor.
6. Temperature. One lumped surface value from the outline of the core pair.

Not modelled, and stated in every result: the loss the fringing field of the gap induces in the turns next to it
(for a single centre-leg gap this can exceed the DC copper loss; it is the largest omission), proximity effect,
the DC-bias dependence of the core loss, the variation of the permeability with flux and temperature (it enters
only through ``le / mu_i``, small against the gap), gap tolerance, and distributed or multiple gaps.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from aipe_magnetics_database.common.errors import AIPEMagneticsError, DataNotFoundError, InvalidInputError
from aipe_magnetics_database.common.quantity import Quantity
from aipe_magnetics_database.common.results import EngineeringResult, ErrorRecord
from aipe_magnetics_design import design_view as dv
from aipe_magnetics_design.design.inductors import ring_core as rc
from aipe_magnetics_design.engineering import formulas as F
from aipe_magnetics_design.engineering.loss_evaluator import FluxShape
from aipe_magnetics_design.engineering.saturation import flux_limit_from_policy
from aipe_magnetics_design.models.empirical.bh_curve import MU_0

CAP_GAPPED_INDUCTOR = "aipe.magnetics.design_gapped_ferrite_inductor"
FERRITE_CLASSES = ("ferrite_mnzn", "ferrite_nizn")


def fringing_factor(gap: float, effective_area: float, window_height: float) -> float:
    """McLyman's estimate ``1 + (lg / sqrt(Ae)) ln(2 G / lg)``; 1 for no gap."""
    if gap <= 0:
        return 1.0
    return 1.0 + gap / math.sqrt(effective_area) * math.log(max(2.0 * window_height / gap, 1.0))


def solve_gap(*, inductance: float, turns: int, effective_area: float, effective_length: float, permeability: float,
              window_height: float) -> tuple[float, float] | None:
    """``(gap length, fringing factor)`` for the inductance, or ``None`` when the ungapped core already gives less."""
    core_term = effective_length / permeability
    if MU_0 * turns ** 2 * effective_area / core_term < inductance:
        return None
    gap = max(MU_0 * turns ** 2 * effective_area / inductance - core_term, 0.0)
    for _ in range(200):
        factor = fringing_factor(gap, effective_area, window_height)
        new = max(MU_0 * turns ** 2 * effective_area * factor / inductance - core_term, 0.0)
        if abs(new - gap) < 1e-12:
            gap = new
            break
        gap = 0.5 * (gap + new)
    return gap, fringing_factor(gap, effective_area, window_height)


#: Outline names of the curated datasheet cores -> dimension letters (these outline values are maximum-material limits).
CURATED_OUTLINE = {"length_a": "A", "height_b_half": "B", "depth_c": "C", "window_height_half": "D", "window_width_total": "E",
                   "centre_leg_width": "F"}


def _letters(dims: dict[str, float]) -> dict[str, float]:
    if "A" in dims:
        return dims
    return {CURATED_OUTLINE[k]: v for k, v in dims.items() if k in CURATED_OUTLINE}


def _area_span(derivation: dict[str, Any], nominal: float) -> float:
    """Smallest effective area over the dimension tolerances (the nominal value when no span is known)."""
    low = (((derivation.get("tolerance_span") or {}).get("range") or {}).get("effective_area") or {}).get("min")
    return float(low) if low else nominal


def point_cache(stress: rc.InductorStress, conductor: Any, temperature: float) -> dict[str, Any]:
    """What does not depend on core and turns: current samples, flux shape, harmonic sum of the copper loss."""
    _, samples = rc._sampled(stress.current)
    rho = F.copper_resistivity(temperature)
    mean, harmonics = rc._harmonics(stress.current)
    strand = conductor.strand_diameter if conductor.kind == "litz" else conductor.bare_diameter
    factors = np.array([rc.round_wire_skin_factor(strand, (k + 1) * stress.frequency, rho) for k in range(len(harmonics))])
    swing = float(samples.max() - samples.min())
    return {"i_max": float(samples.max()), "i_min": float(samples.min()), "i_peak": float(np.max(np.abs(samples))), "rho": rho,
            "dc_square": mean ** 2, "ac_square_weighted": float(np.sum(factors * harmonics ** 2)),
            "shape": FluxShape.piecewise_linear(list(stress.current.points)) if swing > 0 else None}


def loss_over_turns(*, stress: rc.InductorStress, cache: dict[str, Any], evaluator: Any, core: Any, turns: np.ndarray, conductor: Any,
                    temperature: float) -> np.ndarray:
    """Core plus copper loss for an array of turn counts (the quantity the turn count is chosen by)."""
    amplitude = stress.inductance_required * 0.5 * (cache["i_max"] - cache["i_min"]) / (turns * core.effective_area)
    core_loss = (np.asarray(evaluator.loss_density(stress.frequency, amplitude, temperature, cache["shape"]).loss_density) * core.effective_volume
                 if cache["shape"] is not None else np.zeros_like(amplitude))
    r_dc = cache["rho"] * turns * core.mean_turn_length / conductor.copper_area()
    return core_loss + r_dc * (cache["dc_square"] + cache["ac_square_weighted"])


def evaluate(*, stress: rc.InductorStress, cache: dict[str, Any], evaluator: Any, core: Any, dims: dict[str, float], turns: int, conductor: Any,
             temperature: float, permeability: float, cooling: Any | None) -> dict[str, Any]:
    ae, le, ve = core.effective_area, core.effective_length, core.effective_volume
    row: dict[str, Any] = {"core": core.id, "core_name": core.name, "turns": turns, "reasons": []}
    window_height = 2.0 * dims["D"]
    solved = solve_gap(inductance=stress.inductance_required, turns=turns, effective_area=ae, effective_length=le, permeability=permeability,
                       window_height=window_height)
    if solved is None:
        row["reasons"].append("the ungapped core gives less than the required inductance at this turn count")
        return row
    gap, factor = solved
    scale = stress.inductance_required / (turns * ae)
    b_max, b_min = scale * cache["i_max"], scale * cache["i_min"]
    row.update({"air_gap_m": gap, "fringing_factor": factor, "gap_over_window_height": gap / window_height,
                "flux_density_max_T": scale * cache["i_peak"], "flux_density_ac_amplitude_T": 0.5 * (b_max - b_min),
                "flux_density_offset_T": 0.5 * (b_max + b_min), "inductance_H": stress.inductance_required,
                "inductance_without_gap_H": MU_0 * permeability * turns ** 2 * ae / le})
    d = conductor.envelope_diameter()
    row.update({"conductor": conductor.describe(), "window_fill_square_packing": turns * d * d / core.bobbin_window_area})
    r_dc = F.dc_resistance(cache["rho"], turns * core.mean_turn_length, conductor.copper_area())
    copper_dc, copper_ac = r_dc * cache["dc_square"], r_dc * cache["ac_square_weighted"]
    row.update({"dc_resistance_ohm": r_dc, "copper_loss_dc_W": copper_dc, "copper_loss_ac_W": copper_ac, "copper_loss_W": copper_dc + copper_ac})
    amplitude = 0.5 * (b_max - b_min)
    if amplitude > 0:
        loss = evaluator.loss_density(stress.frequency, amplitude, temperature, cache["shape"])
        row.update({"loss_density_W_per_m3": float(loss.loss_density), "core_loss_W": float(loss.loss_density) * ve, "loss_notes": loss.warnings})
    else:
        row.update({"loss_density_W_per_m3": 0.0, "core_loss_W": 0.0, "loss_notes": []})
    row["total_loss_W"] = row["core_loss_W"] + row["copper_loss_W"]
    if cooling is not None:
        from aipe_magnetics_design.design.transformers.waveform_informed import _lumped_surface
        width, height, depth = dims["A"], 2.0 * dims["B"], dims["C"]
        area = 2.0 * (width * height + width * depth + height * depth)
        thermal = _lumped_surface(row["total_loss_W"], area, cooling, height)
        thermal["assumptions"].append("the outline box of the core pair exchanges heat; the winding surface outside the core is not counted")
        row["thermal"] = thermal
        row["surface_temperature_K"] = thermal["surface_temperature_K"]
    return row


def design_gapped_ferrite_inductor(request: Any) -> EngineeringResult:
    """Design per :class:`aipe_magnetics_design.api.types.GappedFerriteInductorRequest`."""
    inputs = request.model_dump(mode="json", exclude_none=True)
    temperature = request.temperature.value
    try:
        src = request.stress
        if src.kind == "component_stress_set":
            points, source = rc.operating_points_from_stress_set(src.path, src.slot)
        else:
            if src.kind == "component_stress":
                stress = rc.stress_from_component_stress(path=src.path, document=src.document, slot=src.slot)
            else:
                stress = rc.stress_from_ripple(inductance=src.inductance.value, frequency=src.frequency.value, current_dc=src.current_dc.value,
                                               ripple_peak_to_peak=src.ripple_peak_to_peak.value, duty=src.duty)
            points, source = [rc.OperatingPoint(id="point", role="single", weight=None, stress=stress)], stress.source
        required = {round(p.stress.inductance_required, 15) for p in points}
        if len(required) != 1:
            raise InvalidInputError("the operating points state different inductances for the slot; one gapped inductor has one inductance")
        materials = []
        for query in request.materials:
            material = dv.view_material(query)
            if material.material_class not in FERRITE_CLASSES:
                raise InvalidInputError(f"{material.name} is {material.material_class}; this design is for ferrites (a powder material is "
                                        "designed as a ring core without a discrete gap)")
            if material.initial_permeability is None:
                raise DataNotFoundError(f"{material.name} stores no initial permeability")
            bsat, bsat_status = material.saturation_flux_density(temperature)
            materials.append((material, material.loss_evaluator(request.loss_model_preference), bsat, bsat_status))
        core_ids = list(request.cores) if request.cores else [i for family in request.core_families for i in dv.view_shape_ids(family)]
    except AIPEMagneticsError as error:
        return EngineeringResult.rejected(CAP_GAPPED_INDUCTOR, error, inputs=inputs)

    result = EngineeringResult(capability=CAP_GAPPED_INDUCTOR, inputs=inputs)
    for material, *_ in materials:
        for item in material.sources:
            result.cite(item)
    for point in points:
        for id_, text, basis in point.stress.assumptions:
            result.assume(id_ if len(points) == 1 else f"{point.id}.{id_}", text, basis, ["turns", "total_loss"])
    weights = [p.weight for p in points]
    weighted = len(points) > 1 and all(w is not None for w in weights) and sum(weights) > 0
    inductance = points[0].stress.inductance_required
    i_peak = max(rc._point_summary(p.stress)["current_peak_A"] for p in points)
    rms_max = max(p.stress.current.rms() for p in points)
    conductor = rc.size_conductor(rms_max, request.current_density.value, request.conductor, None if request.strand_diameter is None
                                  else request.strand_diameter.value)
    cooling = None
    if request.thermal is not None:
        from aipe_magnetics_design.simulation.thermal.convection import Cooling
        th = request.thermal
        h = th.heat_transfer_coefficient.value if th.heat_transfer_coefficient is not None else (40.0 if th.cooling == "forced" else None)
        cooling = Cooling(mode=th.cooling, ambient=th.ambient.value, forced_h=h if th.cooling == "forced" else None, radiation=th.radiation,
                          emissivity=th.emissivity)
    caches = [point_cache(p.stress, conductor, temperature) for p in points]
    t_limit = None if request.thermal is None else min(request.thermal.max_winding_hotspot.value, request.thermal.max_core_hotspot.value)

    cores: list[tuple[Any, dict[str, Any]]] = []
    not_evaluated: list[dict[str, str]] = []
    for core_id in core_ids:
        try:
            core, derivation = dv.derived_core(core_id, rule=request.tolerance_rule)
            dims = _letters(derivation.get("dimensions_m") or core.dimensions)
            if core.bobbin_window_area is None or core.mean_turn_length is None or not all(k in dims for k in ("A", "B", "C", "D")):
                raise DataNotFoundError(f"{core.name}: window, mean turn length or the dimensions A, B, C, D are not available")
            cores.append((core, derivation))
        except AIPEMagneticsError as error:
            not_evaluated.append({"core": core_id, "reason": str(error)})

    def build_row(context: dict[str, Any], turns: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Analytical evaluation of one material / core pair at ``turns``: the merged row and the row of every operating point."""
        material, evaluator, bsat, bsat_status = context["material"]
        core, derivation, dims, allowed = context["core"], context["derivation"], context["dims"], context["allowed"]
        rows = [evaluate(stress=p.stress, cache=c, evaluator=evaluator, core=core, dims=dims, turns=turns, conductor=conductor,
                         temperature=temperature, permeability=material.initial_permeability, cooling=cooling)
                for p, c in zip(points, caches)]
        for item in rows:
            item.update({"saturation_flux_density_T": bsat, "material": material.id})
            if not item["reasons"] and t_limit is not None and item.get("surface_temperature_K", 0.0) > t_limit:
                item["reasons"].append(f"estimated surface temperature {item['surface_temperature_K'] - 273.15:.0f} degC exceeds "
                                       f"{t_limit - 273.15:.0f} degC")
        complete = [r for r in rows if "total_loss_W" in r]
        governing = max(complete, key=lambda r: r["total_loss_W"]) if complete else rows[0]
        row = dict(governing)
        row["reasons"] = [("" if len(points) == 1 else f"{p.id}: ") + reason for p, r in zip(points, rows) for reason in r["reasons"]]
        row.update({"material": material.id, "material_name": material.name, "saturation_flux_density_T": bsat,
                    "saturation_status": bsat_status, "flux_density_allowed_T": context["b_allow"], "turns_minimum": context["n_min"],
                    "effective_area_m2": core.effective_area, "effective_area_minimum_m2": context["ae_min"],
                    "effective_length_m": core.effective_length, "effective_volume_m3": core.effective_volume,
                    "core_derivation": {k: derivation.get(k) for k in ("effective_parameters", "method", "dimension_basis", "validation")}})
        if "flux_density_max_T" in row:
            row["flux_density_max_at_minimum_area_T"] = inductance * i_peak / (turns * context["ae_min"])
            row["saturation_margin"] = 1.0 - row["flux_density_max_at_minimum_area_T"] / bsat
        row["turns_at_gap_limit"] = allowed[-1] if allowed[-1] < context["n_fit"] else None
        row["feasible"] = not row["reasons"]
        if len(points) > 1 and len(complete) == len(rows):
            row["governing_operating_point"] = points[rows.index(governing)].id
            row["operating_points"] = [{"id": p.id, "role": p.role, "weight": p.weight,
                                        **{k: r.get(k) for k in ("flux_density_max_T", "flux_density_ac_amplitude_T", "core_loss_W",
                                                                 "copper_loss_W", "total_loss_W", "surface_temperature_K")}}
                                       for p, r in zip(points, rows)]
            if weighted:
                row["total_loss_weighted_W"] = sum(w * r["total_loss_W"] for w, r in zip(weights, rows)) / sum(weights)
        row["ranking_loss_W"] = row.get("total_loss_weighted_W", row.get("total_loss_W"))
        return row, rows

    candidates: list[dict[str, Any]] = []
    flux_assumption = None
    for material, evaluator, bsat, bsat_status in materials:
        b_allow, flux_assumption = flux_limit_from_policy(request.flux_limit, bsat)
        for core, derivation in cores:
            dims = _letters(derivation.get("dimensions_m") or core.dimensions)
            ae_min = _area_span(derivation, core.effective_area)
            n_min = max(1, math.ceil(inductance * i_peak / (b_allow * ae_min) - 1e-9))
            n_fit = int(math.floor(request.window_utilisation * core.bobbin_window_area / conductor.envelope_diameter() ** 2))
            if n_fit < n_min:
                candidates.append({"core": core.id, "core_name": core.name, "material": material.id, "material_name": material.name,
                                   "turns": n_min, "feasible": False,
                                   "reasons": [f"{n_min} turns of {conductor.describe()} do not fit the window ({n_fit} fit at a utilisation of "
                                               f"{request.window_utilisation:g})"]})
                continue
            n_gap = max(1, math.ceil(math.sqrt(inductance * core.effective_length / (MU_0 * material.initial_permeability * core.effective_area))
                                     - 1e-9))
            low = max(n_min, n_gap)
            if n_fit < low:
                candidates.append({"core": core.id, "core_name": core.name, "material": material.id, "material_name": material.name,
                                   "turns": low, "feasible": False,
                                   "reasons": ["the ungapped core gives less than the required inductance at every turn count that fits"]})
                continue
            window_height = 2.0 * dims["D"]
            allowed = []
            for n in range(low, n_fit + 1):          # the gap grows with the turn count; stop at the gap limit
                solved = solve_gap(inductance=inductance, turns=n, effective_area=core.effective_area, effective_length=core.effective_length,
                                   permeability=material.initial_permeability, window_height=window_height)
                if solved is None or solved[0] > request.max_gap_over_window_height * window_height:
                    break
                allowed.append(n)
            if not allowed:
                candidates.append({"core": core.id, "core_name": core.name, "material": material.id, "material_name": material.name,
                                   "turns": low, "feasible": False,
                                   "reasons": [f"the gap exceeds {request.max_gap_over_window_height:g} of the window height already at the "
                                               "smallest turn count the flux limit allows"]})
                continue
            grid = np.array(allowed, dtype=float)
            per_point = [loss_over_turns(stress=p.stress, cache=c, evaluator=evaluator, core=core, turns=grid, conductor=conductor,
                                         temperature=temperature) for p, c in zip(points, caches)]
            objective = (sum(w * x for w, x in zip(weights, per_point)) / sum(weights)) if weighted else np.max(per_point, axis=0)
            turns = int(grid[int(np.argmin(objective))])
            context = {"material": (material, evaluator, bsat, bsat_status), "core": core, "derivation": derivation, "dims": dims,
                       "b_allow": b_allow, "ae_min": ae_min, "n_min": n_min, "n_fit": n_fit, "allowed": allowed}
            row, _rows = build_row(context, turns)
            row["_context"] = context
            candidates.append(row)

    feasible = sorted((c for c in candidates if c["feasible"]), key=lambda c: c["ranking_loss_W"])
    rejected = [c for c in candidates if not c["feasible"]]
    best_per_pair: dict[tuple[str, str], dict[str, Any]] = {}
    for c in feasible:
        best_per_pair.setdefault((c["material"], c["core"]), c)
    shown = list(best_per_pair.values())
    ranking = ("total loss" if len(points) == 1 else "weighted mean of the total loss over the operating points" if weighted
               else "highest total loss over the operating points")
    analytical_shown = list(shown)
    field_refusals: list[str] = []
    field_pass: dict[str, Any] = {"enabled": bool(request.field_check)}
    if request.field_check and shown:
        import time as _time

        from aipe_magnetics_design.design.inductors.field_check import field_check
        started = _time.perf_counter()
        # pool: designs spread over the analytical loss-against-size list (all sizes), filled up with the lowest analytical loss
        front_keys = [(c["material_name"], c["core_name"]) for c in _front(shown)]
        by_key = {(c["material_name"], c["core_name"]): c for c in shown}
        take = min(len(front_keys), max(request.field_candidates - 2, 1))
        spread = [front_keys[round(i * (len(front_keys) - 1) / max(take - 1, 1))] for i in range(take)] if front_keys else []
        pool = [by_key[k] for k in dict.fromkeys(spread)]
        pool += [c for c in shown if c not in pool][:max(request.field_candidates - len(pool), 0)]
        spacing = request.winding_to_leg_spacing.value
        solutions = 0
        chosen: list[dict[str, Any]] = []
        without: list[dict[str, str]] = []
        for candidate in pool:
            context = candidate["_context"]
            family = str(context["derivation"].get("family") or (context["core"].shape or "")).lower()
            material, evaluator = context["material"][0], context["material"][1]
            core = context["core"]
            if not all(k in context["dims"] for k in "ABCDEF"):
                without.append({"core_name": candidate["core_name"], "material_name": candidate["material_name"],
                                "reason": "the dimensions A to F are not all stored for this record"})
                continue
            allowed = context["allowed"]
            done: dict[int, tuple[float, dict[str, Any], list[dict[str, Any]]]] = {}

            def solve(turns: int) -> float:
                nonlocal solutions
                if turns not in done:
                    row, rows = build_row(context, turns)
                    checks = [field_check(design=r, dimensions=context["dims"], family=family, stress=p.stress, conductor=conductor,
                                          material=material, evaluator=evaluator, temperature=temperature, effective_area=core.effective_area,
                                          effective_length=core.effective_length, leg_spacing=spacing) for p, r in zip(points, rows)]
                    solutions += len(checks)
                    totals = [k["total_loss_field_W"] for k in checks]
                    objective = (sum(w * x for w, x in zip(weights, totals)) / sum(weights)) if weighted else max(totals)
                    if not all(k["layout_feasible"] for k in checks):
                        objective = math.inf
                    if any(abs(k["inductance_field_over_required"] - 1.0) > request.inductance_field_tolerance for k in checks):
                        objective = math.inf           # the gap from the fringing estimate does not give the inductance here
                    done[turns] = (objective, row, checks)
                return done[turns][0]

            try:
                step = max(1, math.ceil(len(allowed) / request.field_turn_evaluations))
                for turns in sorted(set(allowed[::step]) | {allowed[-1]}):
                    solve(turns)
                while True:                              # refine: the best turn count must have both neighbours evaluated
                    best_turns = min(done, key=lambda n: done[n][0])
                    todo = [n for n in (best_turns - 1, best_turns + 1) if n in allowed and n not in done]
                    if not todo:
                        break
                    for turns in todo:
                        solve(turns)
            except Exception as error:  # noqa: BLE001 - a failed field solution is reported; the pair keeps its analytical figures
                without.append({"core_name": candidate["core_name"], "material_name": candidate["material_name"],
                                "reason": f"{type(error).__name__}: {error}"})
                continue
            objective, row, checks = done[best_turns]
            if not math.isfinite(objective):
                ratios = sorted(k["inductance_field_over_required"] for _o, _r, ks in done.values() for k in ks)
                without.append({"core_name": candidate["core_name"], "material_name": candidate["material_name"],
                                "reason": "at every evaluated turn count the winding does not fit the layout of the field model or the field "
                                          f"inductance is outside {request.inductance_field_tolerance:.0%} of the required value "
                                          f"(field / required from {ratios[0]:.2f} to {ratios[-1]:.2f}): the gap from the fringing "
                                          "estimate does not give the inductance on this core"})
                continue
            governing = max(checks, key=lambda k: k["total_loss_field_W"])
            row.update({"field_check": governing, "total_loss_field_W": governing["total_loss_field_W"],
                        "winding_loss_field_W": governing["winding_loss_field_W"], "core_loss_field_W": governing["core_loss_field_W"],
                        "turns_by_analytical_loss": candidate["turns"], "total_loss_analytical_at_those_turns_W": candidate["total_loss_W"],
                        "field_turn_scan": [{"turns": n, "accepted": math.isfinite(done[n][0]),
                                             "total_loss_field_W": max(k["total_loss_field_W"] for k in done[n][2]),
                                             "inductance_field_over_required": done[n][2][0]["inductance_field_over_required"],
                                             "total_loss_analytical_W": done[n][1].get("ranking_loss_W")} for n in sorted(done)],
                        "turns_on_gap_guard": best_turns == allowed[-1] and allowed[-1] < context["n_fit"], "ranking_loss_W": objective})
            if len(points) > 1:
                row["total_loss_field_weighted_W" if weighted else "total_loss_field_highest_W"] = objective
                for op, k in zip(row.get("operating_points") or [], checks):
                    op["total_loss_field_W"], op["winding_loss_field_W"] = k["total_loss_field_W"], k["winding_loss_field_W"]
            if cooling is not None and "thermal" in row:
                from aipe_magnetics_design.design.transformers.waveform_informed import _lumped_surface
                thermal = _lumped_surface(governing["total_loss_field_W"], row["thermal"]["exposed_area_m2"], cooling, 2.0 * context["dims"]["B"])
                row["surface_temperature_analytical_K"] = row["surface_temperature_K"]
                row["surface_temperature_K"] = thermal["surface_temperature_K"]
                row["reasons"] = [r for r in row["reasons"] if "surface temperature" not in r]
                if t_limit is not None and row["surface_temperature_K"] > t_limit:
                    row["reasons"].append(f"estimated surface temperature {row['surface_temperature_K'] - 273.15:.0f} degC with the field "
                                          f"loss exceeds {t_limit - 273.15:.0f} degC")
                row["feasible"] = not row["reasons"]
            row["_context"] = context
            chosen.append(row)
        usable = sorted((c for c in chosen if c["feasible"]), key=lambda c: c["ranking_loss_W"])
        field_pass.update({"candidates_from_the_analytical_pass": len(pool), "cap": request.field_candidates,
                           "selection_of_the_pool": "pairs spread over the analytical loss-against-size list (smallest to largest core), "
                                                    "filled up with the lowest analytical loss",
                           "field_solutions": solutions, "time_s": _time.perf_counter() - started,
                           "turn_counts_per_candidate": f"up to {request.field_turn_evaluations} spread over the allowed range, then the "
                                                        "neighbours of the best until it has both",
                           "ranked_by_field_loss": len(usable),
                           "rejected_with_the_field_loss": [{"core_name": c["core_name"], "material_name": c["material_name"],
                                                             "reasons": c["reasons"]} for c in chosen if not c["feasible"]],
                           "without_field_solution": without, "winding_to_leg_spacing_m": spacing})
        if usable:
            shown = usable
            ranking += ", from the 2-D field solution (winding loss with the gap present)"
            lead = usable[0]
            context = lead["_context"]
            point = points[[p.id for p in points].index(lead["governing_operating_point"])] if len(points) > 1 else points[0]
            finer = strand_for_harmonics(point.stress, conductor, temperature)
            if finer is not None:
                try:
                    _row, rows = build_row(context, lead["turns"])
                    other = field_check(design=rows[points.index(point)], dimensions=context["dims"],
                                        family=str(context["derivation"].get("family") or (context["core"].shape or "")).lower(),
                                        stress=point.stress, conductor=finer["conductor"], material=context["material"][0],
                                        evaluator=context["material"][1], temperature=temperature,
                                        effective_area=context["core"].effective_area, effective_length=context["core"].effective_length,
                                        leg_spacing=spacing)
                    lead["field_check"]["strand_choice"] = {
                        "note": "same design and copper area with a strand no thicker than the skin depth at the highest significant "
                                "harmonic: shows how much of the winding loss is the strand choice and how much the fringing field",
                        "conductor": finer["conductor"].describe(), "harmonic": finer["harmonic"], "frequency_Hz": finer["frequency_Hz"],
                        "skin_depth_m": finer["skin_depth_m"], "significant_means": finer["criterion"],
                        "winding_loss_field_W": other["winding_loss_field_W"], "winding_proximity_field_W": other.get("winding_proximity_field_W"),
                        "winding_proximity_beyond_strand_validity_W": other.get("winding_proximity_beyond_strand_validity_W"),
                        "total_loss_field_W": other["total_loss_field_W"], "layout_feasible": other["layout_feasible"]}
                    field_pass["field_solutions"] += 1
                except Exception as error:  # noqa: BLE001
                    lead["field_check"]["strand_choice"] = {"not_run": f"{type(error).__name__}: {error}"}
        else:
            # a candidate the field solution rejected is not listed with its analytical figures
            refused = {(c["core_name"], c["material_name"]) for c in chosen if not c["feasible"]}
            refused |= {(w["core_name"], w["material_name"]) for w in without if "field inductance" in w["reason"]}
            field_refusals = ([f"{c['core_name']} / {c['material_name']}: " + "; ".join(c["reasons"]) for c in chosen if not c["feasible"]]
                              + [f"{w['core_name']} / {w['material_name']}: {w['reason']}" for w in without if "field inductance" in w["reason"]])
            shown = [c for c in shown if (c["core_name"], c["material_name"]) not in refused and c in pool]
            field_pass["note"] = ("no candidate has a usable field solution; "
                                  + ("the remaining candidates are listed with their analytical figures" if shown
                                     else "every candidate of the pool was rejected with the field figures"))
    for c in candidates + shown + analytical_shown:
        c.pop("_context", None)
    first = materials[0]
    first = materials[0]
    result.data.update({
        "stress": {**source, **rc._point_summary(points[0].stress)} if len(points) == 1 else
                  {**source, "slot": points[0].stress.source.get("slot"),
                   "operating_points": [{"id": p.id, "role": p.role, "weight": p.weight, **rc._point_summary(p.stress)} for p in points]},
        "materials": [{"id": m.id, "name": m.name, "class": m.material_class, "initial_permeability": m.initial_permeability,
                       "saturation_flux_density_T": bsat, "loss_model": m.loss_model_description(ev)} for m, ev, bsat, _ in materials],
        "loss_model": first[0].loss_model_description(first[1]),
        "conductor": {"description": conductor.describe(), "copper_area_m2": conductor.copper_area(),
                      "outer_diameter_m": conductor.envelope_diameter(), "current_density_A_per_m2": request.current_density.value,
                      "sized_at_current_rms_A": rms_max},
        "search": {"materials": len(materials), "cores_offered": len(core_ids), "cores_with_parameters": len(cores),
                   "candidates_evaluated": len(candidates), "feasible": len(feasible), "operating_points": len(points),
                   "ranking": ranking + "; one loss-model class for every material (" + request.loss_model_preference + ")",
                   "turn_counts": "analytical pass: every turn count from the flux-limit minimum to the largest that fits inside the gap "
                                  "guard, lowest analytical loss kept; field pass: see field_pass"},
        "field_pass": field_pass,
        "candidates": shown[:request.max_candidates],
        "loss_against_size": _front(shown),
        "rejected_summary": _summary(rejected), "not_evaluated": not_evaluated[:50]})
    if flux_assumption is not None:
        result.assumptions.append(flux_assumption)
    result.assume("gap_model", "One air gap in the centre leg; series reluctance of core and gap with McLyman's fringing factor "
                  "1 + (lg / sqrt(Ae)) ln(2 G / lg). The gap length is a starting value for the bench.", "model_assumption", ["air_gap"])
    field_ranked = bool(shown) and "total_loss_field_W" in shown[0]
    if field_ranked:
        result.assume("turn_choice", "The turn count of the listed candidates is the one with the lowest total loss in the 2-D field solution "
                      "(winding loss with the gap present), not the one with the lowest analytical loss. Candidates are ranked by that field "
                      f"loss. {field_pass['field_solutions']} field solutions in {field_pass['time_s']:.1f} s for "
                      f"{field_pass['candidates_from_the_analytical_pass']} candidates (cap {request.field_candidates}).", "model_assumption",
                      ["turns", "air_gap", "total_loss"])
        result.assume("gap_guard", f"Turn counts whose gap exceeds {request.max_gap_over_window_height:g} of the window height are not "
                      "evaluated. This is a guard that bounds the analytical pass and the field scan, not a design rule: the turn count is "
                      "decided by the field loss inside it, and a result on the guard is reported.", "model_assumption", ["turns", "air_gap"])
        result.assume("inductance_confirmed_by_field", f"A turn count is accepted only if the inductance from the field energy is within "
                      f"{request.inductance_field_tolerance:.0%} of the required value; outside that the gap from the fringing estimate does "
                      "not give the inductance and the design is not listed. The gap itself is not corrected with the field solution.",
                      "model_assumption", ["turns", "air_gap"])
        result.assume("winding_position", f"Field model: one winding in full layers starting {request.winding_to_leg_spacing.value * 1e3:g} mm "
                      "from the centre leg, centred on the gap.", "user_input" if "winding_to_leg_spacing" in request.model_fields_set
                      else "default", ["winding_loss", "total_loss"])
    else:
        result.assume("gap_guard", f"Turn counts whose gap exceeds {request.max_gap_over_window_height:g} of the window height are not "
                      "considered. Without the field pass the turn count is chosen by the analytical loss, which omits the loss of the "
                      "gap's fringing field in the winding and therefore falls all the way to this guard.", "model_assumption",
                      ["turns", "air_gap", "total_loss"])
    result.assume("constant_inductance", "With the gap the inductance is taken as constant up to the allowed flux density; the core "
                  "contributes le / mu_i at the catalogue initial permeability.", "model_assumption", ["flux_density_max", "air_gap"])
    result.assume("coil_former", "Generic coil former (the source publishes none); the winding must fit "
                  f"{request.window_utilisation:g} of its usable window with square packing.", "model_assumption", ["copper_loss"])
    result.assume("conductor_sizing", f"Conductor sized for {request.current_density.value / 1e6:g} A/mm2 at the "
                  f"{'highest ' if len(points) > 1 else ''}RMS current ({rms_max:.3g} A): {conductor.describe()}.", "user_input", ["copper_loss"])
    for material, evaluator, *_ in materials:
        description = material.loss_model_description(evaluator)
        result.warn("loss_model_status", f"Core loss of {material.name}: {description.get('verification')}.")
    result.limit("loss_model_status", f"The core-loss model is {result.data['loss_model'].get('verification')}. "
                 + str(result.data["loss_model"].get("validity_note") or ""))
    result.limit("no_fringing_winding_loss", "The analytical figures (copper_loss, total_loss) do not contain the loss that the fringing "
                 "field of the gap induces in the winding; they are lower bounds. That loss is in the field figures (winding_loss_field, "
                 "total_loss_field), which choose the turns and rank the listed candidates when the field pass ran.")
    result.limit("field_solution_limits", "The field figures come from a 2-D planar section: fringing at the front and back faces of the gap "
                 "and the end turns are not resolved; litz is a homogenised region with low-frequency strand formulas that overestimate "
                 "the proximity loss at harmonics where the strand is thicker than the skin depth (reported separately); the core is "
                 "linear; an ETD leg is modelled as a rectangle of the same width and area. They are an order of magnitude for the "
                 "winding loss, not a measured or 3-D value.")
    result.limit("no_independent_reference", "No loss, temperature or gap figure of this design has been compared with an independent "
                 "reference. A published worked example with measured or 3-D loss, or the same design solved in AIPE-Field-Simulation, "
                 "would be the first independent evidence. The only comparison made is internal: on three example designs (35 uH, "
                 "100 kHz, litz 0.1 mm) the package's 2-D field solution gave a winding loss 8 to 16 times the analytical copper loss "
                 "and a total loss about three times the analytical total, which is why the field figures decide the turns.")
    from aipe_magnetics_design.engineering._verification import software_only_status
    result.verification = software_only_status(
        CAP_GAPPED_INDUCTOR, "The field figures that choose the turns are an order of magnitude from a 2-D planar model (analytical "
        "copper loss was 8 to 16 times too low on the checked examples).")
    result.limit("no_proximity_effect", "Winding loss uses the skin effect of one isolated conductor per harmonic; proximity effect between "
                 "turns and layers is not modelled.")
    result.limit("loss_without_bias", "The published loss fits do not depend on DC bias; a DC flux offset is reported and not accounted for.")
    result.limit("gap_estimate", "The gap length comes from an empirical fringing factor and the nominal core dimensions; gap tolerance, "
                 "distributed gaps and the permeability spread of the core are not considered.")
    result.limit("lumped_thermal", "The temperature is one lumped surface value from the outline of the core pair; no hot spot is resolved "
                 "and losses are evaluated at the requested temperature without iteration.")
    result.limit("no_hardware_validation", "No hardware was built or measured; results are design estimates, not qualification data.")

    if feasible and not shown:
        result.status = "rejected"
        result.errors.append(ErrorRecord(code="no_feasible_candidate", message="No design passed the field solution. " + " | ".join(field_refusals[:6]),
                                         details={"field_pass": {k: v for k, v in field_pass.items() if k != "without_field_solution"}}))
        return result
    if not feasible:
        reasons = sorted({r for c in rejected for r in c["reasons"]})
        result.status = "rejected"
        result.errors.append(ErrorRecord(code="no_feasible_candidate", message="No core gave a feasible design. Reasons: "
                                         + "; ".join(reasons[:6]) + (f"; ... ({len(reasons) - 6} more)" if len(reasons) > 6 else ""),
                                         details={"evaluated": len(candidates)}))
        return result
    best = shown[0]
    result.data["selected"] = {"core": best["core"], "core_name": best["core_name"], "material": best["material"],
                               "material_name": best["material_name"], "turns": best["turns"], "air_gap_m": best["air_gap_m"]}
    result.data["core_derivation"] = best["core_derivation"]
    result.add_value("turns", "Turns", Quantity(value=float(best["turns"]), unit="1"), status="calculated")
    for key, label, unit in (("air_gap_m", "Air gap in the centre leg (with fringing estimate)", "m"),
                             ("flux_density_max_T", "Highest flux density", "T"),
                             ("flux_density_max_at_minimum_area_T", "Highest flux density at the smallest effective area", "T"),
                             ("saturation_margin", "Margin to saturation at the smallest effective area", "1"),
                             ("flux_density_ac_amplitude_T", "AC flux density amplitude", "T"),
                             ("core_loss_W", "Core loss", "W"), ("copper_loss_W", "Copper loss (skin effect only; lower bound)", "W"),
                             ("total_loss_W", "Total estimated loss", "W"), ("surface_temperature_K", "Estimated surface temperature", "K"),
                             ("total_loss_weighted_W", "Total estimated loss, weighted mean over the operating points", "W")):
        if best.get(key) is not None:
            name = key.rsplit("_", 1)[0] if key.endswith(("_H", "_T", "_W", "_K", "_m")) else key
            result.add_value(name, label, Quantity(value=float(best[key]), unit=unit), status="estimated")
    if abs(best["flux_density_offset_T"]) > 1e-3 * max(best["flux_density_ac_amplitude_T"], 1e-12):
        result.warn("dc_bias", f"The flux has a DC offset of {best['flux_density_offset_T']:.3f} T. It is included in the flux-limit check; "
                    "the core-loss fit does not depend on it.")
    check = best.get("field_check") or {}
    if "total_loss_field_W" in check:
        result.data["field_check"] = check
        result.add_value("total_loss_field", "Total loss from the 2-D field solution (decides turns and ranking)",
                         Quantity(value=check["total_loss_field_W"], unit="W"), status="estimated",
                         note="2-D planar section; total_loss is the analytical figure at the same turns and omits the fringing loss")
        result.add_value("winding_loss_field", "Winding loss with the gap present, from the 2-D field solution",
                         Quantity(value=check["winding_loss_field_W"], unit="W"), status="estimated")
        result.add_value("inductance_field", "Inductance from the 2-D field energy", Quantity(value=check["inductance_field_H"], unit="H"),
                         status="estimated")
        if check["total_loss_field_over_analytical"] > 1.25 or abs(check["inductance_field_over_required"] - 1.0) > 0.1:
            result.warn("field_and_analytical_differ", f"Selected design: winding loss {check['winding_loss_field_W']:.1f} W in the field "
                        f"solution against {check['copper_loss_analytical_W']:.1f} W analytically, total {check['total_loss_field_W']:.1f} W "
                        f"against {check['total_loss_analytical_W']:.1f} W, inductance {check['inductance_field_over_required']:.2f} of the "
                        "required value.")
        beyond = check.get("winding_proximity_beyond_strand_validity_W") or 0.0
        if beyond > 0.1 * check["winding_loss_field_W"]:
            finer = check.get("strand_choice") or {}
            result.warn("strand_thicker_than_skin_depth", f"{beyond:.1f} W of the winding loss comes from harmonics at which the strand is "
                        "thicker than the skin depth, where the strand formula overestimates."
                        + (f" With {finer['conductor']} the field solution gives {finer['winding_loss_field_W']:.1f} W of winding loss "
                           f"and {finer['total_loss_field_W']:.1f} W in total." if "winding_loss_field_W" in finer else ""))
        if best.get("turns_on_gap_guard"):
            result.warn("turns_on_gap_guard", "The field loss of the selected design is lowest at the largest gap the guard allows; the loss "
                        "minimum may lie beyond it. Raise max_gap_over_window_height to see.")
    elif request.field_check:
        reason = next((w["reason"] for w in field_pass.get("without_field_solution") or []
                       if w["core_name"] == best["core_name"] and w["material_name"] == best["material_name"]), field_pass.get("note"))
        result.warn("field_pass_not_run", "No field solution for the selected design (" + str(reason or "unknown reason") + "). Its turn "
                    "count and ranking rest on the analytical loss, which omits the loss of the gap's fringing field in the winding.")
        if best["turns"] == best.get("turns_at_gap_limit"):
            result.warn("turns_set_by_gap_guard", "The turn count of the selected design sits on the gap guard, not on a loss minimum.")
    else:
        result.warn("analytical_turn_choice", "field_check is off: turn count and ranking rest on the analytical loss, which omits the loss of "
                    "the gap's fringing field in the winding (several times the copper loss on the checked examples).")
        if best["turns"] == best.get("turns_at_gap_limit"):
            result.warn("turns_set_by_gap_guard", "The turn count of the selected design sits on the gap guard, not on a loss minimum.")
    result.warn("selection_ignores_size", "Candidates are ranked by loss alone, which favours large cores. data.loss_against_size lists "
                "the designs that no other design beats in both core volume and loss; choose from it for a size limit.")
    if len(shown) > 1 and shown[1]["ranking_loss_W"] < 1.05 * best["ranking_loss_W"]:
        result.warn("selection_not_resolved", "The next candidate is within 5 % of the selected one; with the field figures an order of "
                    "magnitude and the loss models unverified, the data do not establish one winner.")
    return result


def _front(shown: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Candidates that no other candidate beats in both core volume and loss, smallest first."""
    out: list[dict[str, Any]] = []
    for c in sorted(shown, key=lambda c: (c["effective_volume_m3"], c["ranking_loss_W"])):
        if not out or c["ranking_loss_W"] < out[-1]["ranking_loss_W"]:
            out.append(c)
    keys = ("core_name", "material_name", "turns", "air_gap_m", "effective_volume_m3", "flux_density_max_T", "core_loss_W", "copper_loss_W",
            "total_loss_W", "core_loss_field_W", "winding_loss_field_W", "total_loss_field_W", "ranking_loss_W", "surface_temperature_K")
    return [{k: c.get(k) for k in keys} for c in out]


STANDARD_STRANDS = (0.2e-3, 0.1e-3, 0.071e-3, 0.05e-3, 0.04e-3, 0.032e-3)
SIGNIFICANT_HARMONIC = 0.05


def strand_for_harmonics(stress: rc.InductorStress, conductor: Any, temperature: float) -> dict[str, Any] | None:
    """A litz bundle of the same copper area whose strand is no thicker than the skin depth at the highest significant harmonic.

    Significant: amplitude at least :data:`SIGNIFICANT_HARMONIC` of the fundamental. ``None`` when the conductor is not
    litz, the present strand already satisfies it, or no listed strand does.
    """
    if conductor.kind != "litz":
        return None
    _mean, harmonics = rc._harmonics(stress.current)
    if harmonics[0] <= 0:
        return None
    significant = [k + 1 for k, a in enumerate(harmonics) if a >= SIGNIFICANT_HARMONIC * harmonics[0]]
    highest = max(significant)
    depth = F.skin_depth(highest * stress.frequency, F.copper_resistivity(temperature))
    fitting = [d for d in STANDARD_STRANDS if d <= depth]
    if not fitting or fitting[0] >= conductor.strand_diameter:
        return None
    from aipe_magnetics_design.geometry.conductors import litz_for_area
    return {"conductor": litz_for_area(conductor.copper_area(), fitting[0]), "harmonic": highest, "frequency_Hz": highest * stress.frequency,
            "skin_depth_m": depth, "criterion": f"amplitude at least {SIGNIFICANT_HARMONIC:g} of the fundamental"}


def _summary(rejected: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for c in rejected:
        for reason in c["reasons"]:
            key = ("gap limit" if "gap exceeds" in reason else "window" if "do not fit" in reason else "temperature" if "temperature" in reason
                   else "inductance not reached" if "ungapped" in reason else reason[:60])
            counts[key] = counts.get(key, 0) + 1
    return [{"reason": k, "candidates": v} for k, v in sorted(counts.items(), key=lambda kv: -kv[1])]


__all__ = ["CAP_GAPPED_INDUCTOR", "design_gapped_ferrite_inductor", "evaluate", "fringing_factor", "loss_over_turns", "point_cache", "strand_for_harmonics",
           "solve_gap"]
