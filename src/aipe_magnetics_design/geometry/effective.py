"""Effective magnetic parameters of a core computed from its dimensions.

OpenMagnetics MAS, the source of the 21,237 cores in AIPE-Magnetics-Database, publishes dimensions and no effective
parameters. A design needs ``Ae``, ``le`` and ``Ve``; this module computes them. The Database stays a data service
and derives nothing.

Method: IEC 60205 ("Calculation of the effective parameters of magnetic piece parts"). The magnetic path is split
into sections of length ``l_i`` and area ``A_i``; with the core constants ``C1 = sum(l_i / A_i)`` and
``C2 = sum(l_i / A_i^2)``::

    le = C1^2 / C2        Ae = C1 / C2        Ve = le * Ae = C1^3 / C2^2

Implemented shapes (:data:`IMPLEMENTED_FAMILIES`):

``e`` - a pair of E cores with rectangular legs (dimension letters A, B, C, D, E, F of IEC 62317 / MAS: overall
    width, half height, depth, half window height, window width over both windows, centre-leg width). Five
    sections: outer legs, back plates, centre leg, and the two kinds of corner (mean path a quarter circle, area the
    mean of the adjoining sections), as in IEC 60205 for E cores.
``etd`` - a pair of ETD cores: round centre leg of diameter F, outer legs bounded inside by a circle of diameter E
    and outside by the width A, depth C. Same five sections as the E core with the outer-leg area taken from that
    outline and the centre-leg area ``pi F^2 / 4``. Checked on one core (ETD 59/31/22).
``u`` - a pair of U cores (A width, B height of one U, C depth, D window height of one U, E window width): legs,
    back plates and four corners. Checked on one core (U 93/76/30).
``t`` - a toroid of rectangular cross-section (A outer diameter, B inner diameter, C height), closed form of
    IEC 60205 for ring cores.

What the formulas ignore: corner radii, chamfers, the ground centre-leg relief and clip slots. Real cores therefore
have a slightly smaller area than computed; :func:`aipe_magnetics_design.data_access.derived_core` reports the
difference to the datasheet for the cores where a datasheet exists.

Tolerance ranges: where a shape gives only minimum and maximum for a dimension, :func:`resolve_dimensions` applies an
explicit rule (default: the midpoint), and :func:`tolerance_span` evaluates the parameters at every combination of
range ends so that a result can state how far it moves.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from aipe_magnetics_database.common.errors import DataNotFoundError, InvalidInputError

METHOD = "IEC 60205 section method (sharp corners; radii, chamfers and slots ignored)"
IMPLEMENTED_FAMILIES = ("e", "etd", "u", "t")
TOLERANCE_RULES = ("midpoint", "minimum", "maximum")
E_LETTERS = ("A", "B", "C", "D", "E", "F")
T_LETTERS = ("A", "B", "C")
U_LETTERS = ("A", "B", "C", "D", "E")


@dataclass(frozen=True)
class EffectiveParameters:
    """Effective parameters in SI units (m, m^2, m^3) with the core constants they follow from."""

    effective_length: float
    effective_area: float
    effective_volume: float
    minimum_area: float
    c1: float
    c2: float
    family: str
    method: str = METHOD

    def as_dict(self) -> dict[str, float]:
        return {"effective_length": self.effective_length, "effective_area": self.effective_area,
                "effective_volume": self.effective_volume, "minimum_area": self.minimum_area}


def _from_sections(sections: list[tuple[float, float]], family: str) -> EffectiveParameters:
    for length, area in sections:
        if not (length > 0 and area > 0 and math.isfinite(length) and math.isfinite(area)):
            raise InvalidInputError(f"core section with length {length} m and area {area} m^2 is not physical")
    c1 = sum(length / area for length, area in sections)
    c2 = sum(length / area ** 2 for length, area in sections)
    return EffectiveParameters(effective_length=c1 ** 2 / c2, effective_area=c1 / c2, effective_volume=c1 ** 3 / c2 ** 2,
                               minimum_area=min(area for _, area in sections), c1=c1, c2=c2, family=family)


def e_core(dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Pair of E cores with rectangular legs; ``dimensions`` holds A, B, C, D, E, F in metres (B and D per half)."""
    try:
        a, b, c, d, e, f = (float(dimensions[k]) for k in E_LETTERS)
    except KeyError as error:
        raise DataNotFoundError(f"E-core dimension {error.args[0]} is missing; A, B, C, D, E, F are required") from None
    if not (a > e > f > 0 and b > d > 0 and c > 0):
        raise InvalidInputError(f"E-core dimensions are inconsistent (need A > E > F > 0, B > D > 0, C > 0): {dict(dimensions)}")
    back = b - d                    # back plate thickness
    outer = 0.5 * (a - e)           # width of one outer leg
    a_outer = c * (a - e)           # both outer legs (the two flux loops in parallel)
    a_back = 2.0 * c * back         # both sides of a back plate
    a_centre = c * f
    sections = [
        (2.0 * d, a_outer),                                              # outer legs
        (e - f, a_back),                                                 # two back plates, half a window pitch each side
        (2.0 * d, a_centre),                                             # centre leg
        (0.25 * math.pi * (outer + back), 0.5 * (a_outer + a_back)),     # outer corners (two quarter circles in series)
        (0.25 * math.pi * (0.5 * f + back), 0.5 * (a_back + a_centre)),  # centre corners
    ]
    return _from_sections(sections, "e")


def etd_core(dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Pair of ETD cores; A, B, C, D, E, F in metres (B and D per half, E the inner diameter of the outer legs, F the centre-leg diameter)."""
    try:
        a, b, c, d, e, f = (float(dimensions[k]) for k in E_LETTERS)
    except KeyError as error:
        raise DataNotFoundError(f"ETD-core dimension {error.args[0]} is missing; A, B, C, D, E, F are required") from None
    if not (a > e > f > 0 and b > d > 0 and 0 < c < e):
        raise InvalidInputError(f"ETD-core dimensions are inconsistent (need A > E > F > 0, B > D > 0, 0 < C < E): {dict(dimensions)}")
    back = b - d
    # one outer leg: the strip between the circle of diameter E and the outer face at A/2, over the depth C
    leg = 0.5 * a * c - (0.5 * c * math.sqrt((0.5 * e) ** 2 - (0.5 * c) ** 2) + (0.5 * e) ** 2 * math.asin(c / e))
    if leg <= 0:
        raise InvalidInputError(f"ETD-core dimensions leave no outer leg: {dict(dimensions)}")
    a_outer = 2.0 * leg
    a_back = 2.0 * c * back
    a_centre = 0.25 * math.pi * f * f
    sections = [
        (2.0 * d, a_outer),
        (e - f, a_back),
        (2.0 * d, a_centre),
        (0.25 * math.pi * (leg / c + back), 0.5 * (a_outer + a_back)),     # outer corners, equivalent leg width = area / depth
        (0.25 * math.pi * (0.5 * f + back), 0.5 * (a_back + a_centre)),
    ]
    return _from_sections(sections, "etd")


def u_core(dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Pair of U cores; A width, B height of one U, C depth, D window height of one U, E window width (m)."""
    try:
        a, b, c, d, e = (float(dimensions[k]) for k in U_LETTERS)
    except KeyError as error:
        raise DataNotFoundError(f"U-core dimension {error.args[0]} is missing; A, B, C, D, E are required") from None
    if not (a > e > 0 and b > d > 0 and c > 0):
        raise InvalidInputError(f"U-core dimensions are inconsistent (need A > E > 0, B > D > 0, C > 0): {dict(dimensions)}")
    leg = 0.5 * (a - e)
    back = b - d
    sections = [
        (4.0 * d, leg * c),                                               # two legs, each 2 D long
        (2.0 * e, back * c),                                              # two back plates
        (0.5 * math.pi * (leg + back), 0.5 * (leg + back) * c),           # four corners
    ]
    return _from_sections(sections, "u")


def toroid(dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Ring core of rectangular cross-section; A outer diameter, B inner diameter, C height (m)."""
    try:
        outer, inner, height = (float(dimensions[k]) for k in T_LETTERS)
    except KeyError as error:
        raise DataNotFoundError(f"toroid dimension {error.args[0]} is missing; A, B, C are required") from None
    if not (outer > inner > 0 and height > 0):
        raise InvalidInputError(f"toroid dimensions are inconsistent (need A > B > 0, C > 0): {dict(dimensions)}")
    log = math.log(outer / inner)
    c1 = 2.0 * math.pi / (height * log)
    c2 = 4.0 * math.pi * (1.0 / inner - 1.0 / outer) / (height ** 2 * log ** 3)
    return EffectiveParameters(effective_length=c1 ** 2 / c2, effective_area=c1 / c2, effective_volume=c1 ** 3 / c2 ** 2,
                               minimum_area=0.5 * (outer - inner) * height, c1=c1, c2=c2, family="t")


_CALCULATORS: dict[str, tuple[Callable[[Mapping[str, float]], EffectiveParameters], tuple[str, ...]]] = {
    "e": (e_core, E_LETTERS), "etd": (etd_core, E_LETTERS), "u": (u_core, U_LETTERS), "t": (toroid, T_LETTERS)}


def required_letters(family: str) -> tuple[str, ...]:
    if family not in _CALCULATORS:
        raise DataNotFoundError(f"effective parameters are not implemented for core family {family!r} "
                                f"(implemented: {', '.join(IMPLEMENTED_FAMILIES)})")
    return _CALCULATORS[family][1]


def effective_parameters(family: str, dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Effective parameters of a core of ``family`` (MAS family name, lower case) from nominal dimensions in metres."""
    required_letters(family)
    return _CALCULATORS[family][0](dimensions)


def resolve_dimensions(letters: tuple[str, ...], nominal: Mapping[str, float], tolerance_range: Mapping[str, Mapping[str, float]],
                       rule: str = "midpoint") -> tuple[dict[str, float], dict[str, str]]:
    """``(values, basis)``: a value per letter and where it comes from (``nominal`` or the tolerance rule applied).

    A nominal value always wins. A letter with a range only gets ``rule`` applied to its ``minimum_m`` / ``maximum_m``.
    """
    if rule not in TOLERANCE_RULES:
        raise InvalidInputError(f"tolerance rule must be one of {', '.join(TOLERANCE_RULES)}, got {rule!r}")
    values: dict[str, float] = {}
    basis: dict[str, str] = {}
    for letter in letters:
        if letter in nominal and nominal[letter] is not None:
            values[letter], basis[letter] = float(nominal[letter]), "nominal"
            continue
        bounds = tolerance_range.get(letter) or {}
        low_raw, high_raw = bounds.get("minimum_m"), bounds.get("maximum_m")
        if low_raw is None and high_raw is None:
            raise DataNotFoundError(f"dimension {letter} has neither a nominal value nor a tolerance bound")
        if low_raw is None or high_raw is None:
            # one-sided tolerance: the only published bound is used; no rule can be applied and no span follows from it
            which = "minimum" if high_raw is None else "maximum"
            values[letter] = float(low_raw if high_raw is None else high_raw)
            basis[letter] = f"only the {which} is published ({values[letter]:g} m)"
            continue
        low, high = float(low_raw), float(high_raw)
        values[letter] = {"midpoint": 0.5 * (low + high), "minimum": low, "maximum": high}[rule]
        basis[letter] = f"{rule} of {low:g}..{high:g} m"
    return values, basis


def tolerance_span(family: str, values: Mapping[str, float], tolerance_range: Mapping[str, Mapping[str, float]],
                   basis: Mapping[str, str]) -> dict[str, Any]:
    """Smallest and largest ``Ae``, ``le``, ``Ve`` over every combination of range ends of the non-nominal letters.

    Combinations that are not a consistent core (for example window wider than the core) are skipped and counted.
    Returns ``{}`` when every letter is nominal.
    """
    free = [letter for letter in required_letters(family) if basis.get(letter, "").split(" ")[0] in TOLERANCE_RULES]
    if not free:
        return {}
    lows = {q: math.inf for q in ("effective_length", "effective_area", "effective_volume")}
    highs = {q: -math.inf for q in lows}
    skipped = evaluated = 0
    for ends in itertools.product(("minimum_m", "maximum_m"), repeat=len(free)):
        trial = dict(values)
        trial.update({letter: float(tolerance_range[letter][end]) for letter, end in zip(free, ends)})
        try:
            result = effective_parameters(family, trial).as_dict()
        except InvalidInputError:
            skipped += 1
            continue
        evaluated += 1
        for quantity in lows:
            lows[quantity] = min(lows[quantity], result[quantity])
            highs[quantity] = max(highs[quantity], result[quantity])
    if not evaluated:
        return {"letters": free, "combinations_evaluated": 0, "combinations_skipped": skipped}
    centre = effective_parameters(family, values).as_dict()
    return {"letters": free, "combinations_evaluated": evaluated, "combinations_skipped": skipped,
            "range": {q: {"min": lows[q], "max": highs[q]} for q in lows},
            "relative_to_rule": {q: {"min": lows[q] / centre[q] - 1.0, "max": highs[q] / centre[q] - 1.0} for q in lows}}


__all__ = ["E_LETTERS", "EffectiveParameters", "IMPLEMENTED_FAMILIES", "METHOD", "TOLERANCE_RULES", "T_LETTERS", "U_LETTERS", "e_core", "etd_core",
           "effective_parameters", "required_letters", "resolve_dimensions", "tolerance_span", "toroid", "u_core"]
