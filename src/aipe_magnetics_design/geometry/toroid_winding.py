"""Winding layout of one winding on a ring core.

Turns are laid in layers on the inner circumference, where they touch; on the outer circumference the same turns
spread out. Layer ``k`` (1 = on the core) has its wire centres on the circle of radius

    r_k = inner_diameter / 2 - insulation - (k - 1/2) d

in the bore, with ``d`` the outer diameter of the conductor, and holds

    n_k = floor(coverage * pi / asin(d / (2 r_k)))

turns (touching circles of diameter ``d`` on a circle of radius ``r_k``). Layers are added until the turns are
placed or the bore that must stay open (``minimum_hole_fraction`` of the inner diameter, for the winding tool) is
reached.

The length of a turn in layer ``k`` is the perimeter of the core cross-section, offset by the insulation, plus
``2 pi (k - 1/2) d`` (a rounded rectangle at the distance of the wire centre). The build on the outer circumference
is thinner than in the bore, so this is slightly long for layers above the first.

What this layout is not: it places no second winding, no sector gaps for a common-mode choke and no bank winding;
it does not compute a proximity-effect factor.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from aipe_magnetics_database.common.errors import InvalidInputError


@dataclass(frozen=True)
class ToroidLayer:
    index: int
    turns: int
    capacity: int
    centre_radius: float          # wire centres in the bore (m)
    turn_length: float            # m


@dataclass(frozen=True)
class ToroidWinding:
    """Layout of ``turns`` turns; ``fits`` is False when the open bore would be smaller than required."""

    turns: int
    placed_turns: int
    conductor_outer_diameter: float
    layers: tuple[ToroidLayer, ...]
    fits: bool
    wire_length: float            # of the placed turns (m), without leads
    mean_turn_length: float       # m
    remaining_hole_diameter: float
    bore_fill_factor: float       # conductor envelope area in the bore / bore area
    wound_outer_diameter: float
    wound_height: float
    assumptions: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {"turns": self.turns, "placed_turns": self.placed_turns, "fits": self.fits,
                "layers": [{"layer": l.index, "turns": l.turns, "capacity": l.capacity, "turn_length_m": l.turn_length} for l in self.layers],
                "wire_length_m": self.wire_length, "mean_turn_length_m": self.mean_turn_length,
                "remaining_hole_diameter_m": self.remaining_hole_diameter, "bore_fill_factor": self.bore_fill_factor,
                "wound_outer_diameter_m": self.wound_outer_diameter, "wound_height_m": self.wound_height,
                "assumptions": list(self.assumptions)}


def layer_capacity(centre_radius: float, conductor_outer_diameter: float, coverage: float = 1.0) -> int:
    """Touching conductors of the given diameter with their centres on a circle of ``centre_radius``."""
    if centre_radius <= conductor_outer_diameter / 2.0:
        return 0
    return int(math.floor(coverage * math.pi / math.asin(conductor_outer_diameter / (2.0 * centre_radius)) + 1e-9))


def toroid_winding(*, outer_diameter: float, inner_diameter: float, height: float, turns: int, conductor_outer_diameter: float,
                   insulation: float = 0.0, coverage: float = 1.0, minimum_hole_fraction: float = 0.5) -> ToroidWinding:
    """Layout of ``turns`` turns of a conductor with the given outer diameter on a ring core (all lengths in m).

    ``insulation``: coating or tape on the core surface, each side. ``coverage``: fraction of the circumference the
    winding may occupy (1 = full circle). ``minimum_hole_fraction``: open bore diameter that must remain, as a
    fraction of the inner diameter of the core.
    """
    if not (outer_diameter > inner_diameter > 0 and height > 0):
        raise InvalidInputError("ring core needs outer_diameter > inner_diameter > 0 and height > 0")
    if turns < 1 or conductor_outer_diameter <= 0:
        raise InvalidInputError("turns must be at least 1 and the conductor diameter positive")
    if not (0 < coverage <= 1) or not (0 <= minimum_hole_fraction < 1) or insulation < 0:
        raise InvalidInputError("coverage must be in (0, 1], minimum_hole_fraction in [0, 1), insulation non-negative")
    d = conductor_outer_diameter
    bore_radius = inner_diameter / 2.0 - insulation
    hole_radius = minimum_hole_fraction * inner_diameter / 2.0
    section_perimeter = 2.0 * (height + 2.0 * insulation) + 2.0 * ((outer_diameter - inner_diameter) / 2.0 + 2.0 * insulation)
    layers: list[ToroidLayer] = []
    remaining = turns
    k = 0
    while remaining > 0:
        k += 1
        centre = bore_radius - (k - 0.5) * d
        if centre - d / 2.0 < hole_radius - 1e-12:
            break
        capacity = layer_capacity(centre, d, coverage)
        if capacity < 1:
            break
        placed = min(capacity, remaining)
        layers.append(ToroidLayer(index=k, turns=placed, capacity=capacity, centre_radius=centre,
                                  turn_length=section_perimeter + 2.0 * math.pi * (k - 0.5) * d))
        remaining -= placed
    placed_turns = turns - remaining
    build = len(layers) * d
    wire_length = sum(l.turns * l.turn_length for l in layers)
    return ToroidWinding(
        turns=turns, placed_turns=placed_turns, conductor_outer_diameter=d, layers=tuple(layers), fits=remaining == 0,
        wire_length=wire_length, mean_turn_length=wire_length / placed_turns if placed_turns else 0.0,
        remaining_hole_diameter=2.0 * (bore_radius - build),
        bore_fill_factor=placed_turns * (d / 2.0) ** 2 / (inner_diameter / 2.0) ** 2,
        wound_outer_diameter=outer_diameter + 2.0 * insulation + 2.0 * build, wound_height=height + 2.0 * insulation + 2.0 * build,
        assumptions=(
            f"turns touch in the bore; open bore of at least {minimum_hole_fraction:g} of the inner diameter is kept for winding",
            "turn length = perimeter of the core cross-section plus 2 pi times the distance of the wire centre; the build on the "
            "outer circumference is taken as thick as in the bore, which is long for layers above the first and overstates the "
            "wound outer diameter",
            f"core coating or tape: {insulation * 1e3:g} mm per side" + (" (none assumed; the stored dimensions are used as the winding surface)"
                                                                       if insulation == 0 else "")))


__all__ = ["ToroidLayer", "ToroidWinding", "layer_capacity", "toroid_winding"]
