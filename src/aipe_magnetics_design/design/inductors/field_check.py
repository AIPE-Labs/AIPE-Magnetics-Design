"""Field check of one gapped ferrite inductor design with the package's 2-D solvers.

The analytical design cannot judge two things: the empirical fringing factor behind the gap length, and the loss
the fringing field of the gap induces in the winding, which it does not model. This module builds the design as
the parametric E-core model from the same dimensions and returns

- the inductance from the magnetostatic field energy, against the required inductance;
- the winding loss with the gap present (litz: strand proximity loss from the local field of every harmonic plus
  DC and strand skin loss; solid wire: eddy-current solution per harmonic), against the analytical copper loss;
- the core loss from the local flux density.

It is a check of a finished design, not part of the search: nothing is ranked by it.

Limits of the check (2-D planar section): the section through the centre of the core stands for the whole depth
and the whole turn, so the fringing field at the front and back faces of the gap and the end turns outside the
core are not resolved; litz is a homogenised region with low-frequency strand formulas (the proximity loss at
harmonics where the strand is thicker than the skin depth is reported separately); the core is linear; the winding
is placed by the generic layout (full layers on the coil former, centred on the gap). An ETD core has a round
centre leg: it is modelled as a rectangular leg of the same width and area (depth ``pi F / 4``), which changes the
outer legs and lengthens the turn by about 14 %.
"""

from __future__ import annotations

import math
from typing import Any

LIMITS = ("2-D planar section: fringing at the front and back faces of the gap and the end turns are not resolved",
          "litz as a homogenised region with low-frequency strand formulas; linear core",
          "generic winding layout: full layers on the coil former, centred on the gap")
ROUND_LEG_NOTE = "round centre leg modelled as a rectangle of the same width and area (depth pi F / 4); the turn is about 14 % long"


def field_check(*, design: dict[str, Any], dimensions: dict[str, float], family: str, stress: Any, conductor: Any, material: Any,
                evaluator: Any, temperature: float, effective_area: float, effective_length: float, refinement: float = 1.0,
                leg_spacing: float | None = None) -> dict[str, Any]:
    """Field values of ``design`` (a candidate row of the gapped ferrite design); ``dimensions`` are the letters A..F (m).

    ``leg_spacing``: distance from the centre leg to the first layer (m); ``None`` = the generic coil former (1.6 mm).
    """
    from aipe_magnetics_design.engineering.loss_evaluator import FluxShape
    from aipe_magnetics_design.geometry.ecore import BobbinSpec, ECoreDimensions, ECoreMagnetic, GapSpec, WindingLayout, WindingSection
    from aipe_magnetics_design.simulation.electromagnetic.analysis import CoreModel, EMSettings, analyse_inductor, default_mesh_settings
    from aipe_magnetics_design.simulation.mesh import MeshSettings

    d = dimensions
    round_leg = family == "etd"
    dims = ECoreDimensions(length_a=d["A"], height_b_half=d["B"], depth_c=math.pi * d["F"] / 4.0 if round_leg else d["C"],
                           window_height_half=d["D"], window_width_total=d["E"], centre_leg_width=d["F"], source=design["core"])
    bobbin = BobbinSpec()
    if leg_spacing is not None:
        if leg_spacing < bobbin.tube_thickness:
            bobbin = BobbinSpec(leg_clearance=0.0, tube_thickness=leg_spacing)
        else:
            bobbin = BobbinSpec(leg_clearance=leg_spacing - bobbin.tube_thickness)
    model = ECoreMagnetic(core=dims, core_material=material.id, gap=GapSpec(centre_grind=design["air_gap_m"]), bobbin=bobbin,
                          layout=WindingLayout(sections=[WindingSection(winding="L", turns=design["turns"], conductor=conductor)]))
    geometry = model.build()
    core_model = CoreModel(material_id=material.id, mu_r=material.initial_permeability, bsat=design["saturation_flux_density_T"],
                           loss=evaluator, shape=FluxShape.piecewise_linear(list(stress.current.points)), temperature=temperature)
    settings = EMSettings(nonlinear=False)
    if refinement != 1.0:
        base = default_mesh_settings(geometry, stress.frequency, temperature, settings.harmonics_fea)
        settings.mesh = MeshSettings(**{**base.to_json(), "refinement": refinement})
    report = analyse_inductor(geometry, frequency=stress.frequency, core=core_model, current=stress.current, winding_temperature=temperature,
                              settings=settings, datasheet_area=effective_area, datasheet_length=effective_length)
    q = {k: v["value"] for k, v in report.quantities.items()}
    w = report.winding_losses["L"]
    winding = w["selected_W"]
    out = {
        "method": "2-D magnetostatic and per-harmonic field solution of the same geometry (aipe_magnetics_design.simulation)",
        "layout_feasible": geometry.feasible, "winding_to_leg_spacing_m": bobbin.leg_clearance + bobbin.tube_thickness, "mesh_elements": int(report.diagnostics["mesh"]["elements"]), "mesh_refinement": refinement,
        "inductance_required_H": design["inductance_H"], "inductance_field_H": q["inductance"],
        "inductance_field_over_required": q["inductance"] / design["inductance_H"],
        "fringing_factor_analytical": design["fringing_factor"], "fringing_factor_field": q["fringing_factor_fea"],
        "copper_loss_analytical_W": design["copper_loss_W"], "winding_loss_field_W": winding,
        "winding_loss_field_over_analytical": winding / design["copper_loss_W"],
        "core_loss_analytical_W": design["core_loss_W"], "core_loss_field_W": q["core_loss"],
        "total_loss_analytical_W": design["total_loss_W"], "total_loss_field_W": q["total_loss"],
        "total_loss_field_over_analytical": q["total_loss"] / design["total_loss_W"],
        "limits": list(LIMITS) + ([ROUND_LEG_NOTE] if round_leg else [])}
    if "litz_proximity_W" in w:
        out.update({"winding_dc_and_skin_field_W": w["litz_dc_and_skin_W"], "winding_proximity_field_W": w["litz_proximity_W"],
                    "winding_proximity_beyond_strand_validity_W": w["litz_proximity_beyond_strand_validity_W"]})
    return out


__all__ = ["LIMITS", "ROUND_LEG_NOTE", "field_check"]
