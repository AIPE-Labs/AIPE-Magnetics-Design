"""Field solution of the analytically chosen gapped ferrite inductor designs (docs/gapped-ferrite-inductor.md).

The design itself now takes its turn count from the field solution. This script reproduces the comparison that
led to that: it runs the design with ``field_check=False`` (turns by the analytical loss, on the gap guard) for one
core in one material and prints the 2-D field solution of that design: inductance from the field energy against
the required value, winding loss with the gap present against the analytical copper loss, core loss from the
local flux.

    python examples/fea_workflow/gapped_inductor_check.py                      # ETD 44/22/15, ETD 59/31/22, E 65/32/27
    python examples/fea_workflow/gapped_inductor_check.py "E 65/32/27"

``check(name, max_gap_over_window_height=..., refinement=...)`` gives the gap and mesh sensitivities quoted in the
document. The limits of the field solution are listed in the module it calls.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import aipe_core

from aipe_magnetics_design import design_view as dv
from aipe_magnetics_design.api.types import GappedFerriteInductorRequest
from aipe_magnetics_design.design.inductors import gapped_ferrite as gf
from aipe_magnetics_design.design.inductors import ring_core as rc
from aipe_magnetics_design.design.inductors.field_check import field_check

STRESS = {"kind": "component_stress", "path": str(aipe_core.example_path("dab-10kw/component-stress")), "slot": "magnetic.series-inductor"}
MATERIAL = "Ferroxcube 3C94"
DESIGNS = ("ETD 44/22/15", "ETD 59/31/22", "E 65/32/27")
TEMPERATURE = 373.15


def shape_id(name: str) -> str:
    family = "etd" if name.startswith("ETD") else "e"
    return next(i for i in dv.view_shape_ids(family) if dv.derived_core(i)[0].name == name)


def check(name: str, *, max_gap_over_window_height: float = 0.1, refinement: float = 1.0) -> dict[str, Any]:
    """Analytical design of ``name`` in :data:`MATERIAL` and the field values of the same geometry."""
    result = gf.design_gapped_ferrite_inductor(GappedFerriteInductorRequest(
        stress=STRESS, materials=[MATERIAL], cores=[shape_id(name)], max_gap_over_window_height=max_gap_over_window_height,
        field_check=False))
    design = result.data["candidates"][0]
    core, derivation = dv.derived_core(design["core"])
    stress = rc.stress_from_component_stress(path=STRESS["path"], slot=STRESS["slot"])
    material = dv.view_material(MATERIAL)
    out = field_check(design=design, dimensions=derivation["dimensions_m"], family=derivation["family"], stress=stress,
                      conductor=rc.size_conductor(stress.current.rms(), 4.0e6, "litz", None), material=material,
                      evaluator=material.loss_evaluator("published"), temperature=TEMPERATURE, effective_area=core.effective_area,
                      effective_length=core.effective_length, refinement=refinement)
    return {"core": name, "material": MATERIAL, "turns": design["turns"], "air_gap_m": design["air_gap_m"], **out}


def main(argv: list[str]) -> int:
    rows = [check(name) for name in (argv or DESIGNS)]
    print(json.dumps(rows, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
