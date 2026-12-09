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

``er``, ``eq`` - pairs of ER and EQ cores: the ``etd`` sections (round centre leg, outer legs between the circle of
    diameter E and the outer face). Not checked against any datasheet: the Database holds none for these families.
``pm`` - a pair of PM (pot-like) cores: A outer diameter, B half height, D half window height, E window diameter,
    F centre-post diameter, G slot width, H centre hole, b and t the wire slot, and the angle ``alpha`` (degrees).
    Sections and corner terms follow the OpenMagnetics MKF reference implementation of IEC 60205
    (:data:`PM_PQ_FORM_BASIS`). Checked on one core (PM 87/70): Ae -0.2 %, minimum area +0.9 %, **le and Ve +10 %**.
``pq`` - a pair of PQ cores (A, B, C, D, E, F, G), same basis. The reference needs two further dimensions (J, L) that
    neither MAS nor the Database stores for these shapes and replaces them by proportions "derived from PQ
    drawings"; that approximation is taken over and stated. Not checked against any datasheet.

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
IMPLEMENTED_FAMILIES = ("e", "etd", "er", "eq", "u", "t", "pm", "pq", "rm")
#: Where the section forms of PM and PQ cores come from.
PM_PQ_FORM_BASIS = ("section and corner terms from the OpenMagnetics MKF reference implementation of IEC 60205 "
                    "(src/constructive_models/CorePiece.cpp, CorePiecePm / CorePiecePq, read 2026-12-05)")
PQ_APPROXIMATION = ("the reference needs the dimensions J and L, which are not stored for PQ shapes; it uses J = F / 2 and "
                    "L = F + (C - F) / 3, proportions it describes as derived from PQ drawings")
TOLERANCE_RULES = ("midpoint", "minimum", "maximum")
E_LETTERS = ("A", "B", "C", "D", "E", "F")
T_LETTERS = ("A", "B", "C")
U_LETTERS = ("A", "B", "C", "D", "E")
PM_LETTERS = ("A", "B", "D", "E", "F", "G", "H", "b", "t")
PQ_LETTERS = ("A", "B", "C", "D", "E", "F", "G")
RM_LETTERS = ("A", "B", "C", "D", "E", "F", "G", "J")
#: Slot types of an RM core (IEC 62317-4, Figure 1); the back plate is cut differently in each.
RM_SUBTYPES = ("1", "2", "3", "4")
#: Angle of a PM core when the record states none (the reference uses 120 degrees for subtype 1 and 90 otherwise).
PM_ALPHA_DEFAULT_DEG = 90.0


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


def er_core(dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Pair of ER cores: the ETD sections (round centre leg F, outer legs outside the circle of diameter E)."""
    result = etd_core(dimensions)
    return EffectiveParameters(**{**result.__dict__, "family": "er"})


def eq_core(dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Pair of EQ cores: the ETD sections (the reference implementation treats EQ as ETD; the letter G is not used)."""
    result = etd_core(dimensions)
    return EffectiveParameters(**{**result.__dict__, "family": "eq"})


def _from_constants(c1: float, c2: float, areas: list[float], family: str) -> EffectiveParameters:
    if not (c1 > 0 and c2 > 0 and all(a > 0 and math.isfinite(a) for a in areas) and math.isfinite(c1) and math.isfinite(c2)):
        raise InvalidInputError(f"{family} core dimensions give no physical magnetic path (C1 {c1}, C2 {c2}, areas {areas})")
    return EffectiveParameters(effective_length=c1 ** 2 / c2, effective_area=c1 / c2, effective_volume=c1 ** 3 / c2 ** 2,
                               minimum_area=min(areas), c1=c1, c2=c2, family=family, method=METHOD + "; " + PM_PQ_FORM_BASIS)


def pm_core(dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Pair of PM cores. Lengths in metres; ``alpha_deg`` in degrees (default :data:`PM_ALPHA_DEFAULT_DEG`).

    A outer diameter, B half height, D half window height, E window (inner) diameter of the outer wall, F centre-post
    diameter, G width of the slot between the wall segments, H centre hole diameter, b and t width and depth of the
    wire slot in the wall. The sums are those of the reference for the pair of halves.
    """
    try:
        d1, half_b, half_d, d2, d3, f, d4, b, t = (float(dimensions[k]) for k in PM_LETTERS)
    except KeyError as error:
        raise DataNotFoundError(f"PM-core dimension {error.args[0]} is missing; {', '.join(PM_LETTERS)} are required") from None
    gamma = math.radians(float(dimensions.get("alpha_deg", PM_ALPHA_DEFAULT_DEG)))
    if not (d1 > d2 > d3 > d4 >= 0 and half_b > half_d > 0 and 0 < f < d2 and b >= 0 and t >= 0 and 0 < gamma < math.pi):
        raise InvalidInputError(f"PM-core dimensions are inconsistent: {dict(dimensions)}")
    h1, h2 = 2.0 * half_b, 2.0 * half_d
    alpha = 0.5 * math.pi
    beta = alpha - math.asin(f / d2)
    l_min = 0.5 * (d2 - d3)
    l_max = math.sqrt(0.25 * (d2 ** 2 + d3 ** 2) - 0.5 * d2 * d3 * math.cos(alpha - beta))
    g = (l_min + l_max) / (2.0 * l_min)
    a7 = beta / 8.0 * d2 ** 2 + f ** 2 * math.tan(beta) / 8.0 - f ** 2 * math.tan(alpha - 0.5 * gamma) / 8.0 - math.pi / 16.0 * d3 ** 2
    a8 = alpha / 8.0 * (d2 ** 2 - d3 ** 2)
    share = a7 / a8                                             # part of the plate that carries flux
    a1 = beta / 2.0 * (d1 ** 2 - d2 ** 2) - 2.0 * b * t          # wall segments
    a3 = math.pi / 4.0 * (d3 ** 2 - d4 ** 2)                    # centre post
    l4 = math.pi / 8.0 * (h1 - h2 + d1 - d2)
    a4 = 0.5 * (a1 + 2.0 * beta * d2 * (h1 - h2))
    l5 = math.pi / 4.0 * (d3 + h1 - h2 - math.sqrt(0.5 * (d3 ** 2 + d4 ** 2)))
    a5 = math.pi / 8.0 * (d3 ** 2 - d4 ** 2) + alpha * d3 * (h1 - h2)
    plate = share * math.pi * (h1 - h2) / 2.0
    if not plate > 0:
        raise InvalidInputError(f"PM-core dimensions leave no plate cross-section: {dict(dimensions)}")
    c1 = h2 / a1 + math.log(d2 / d3) * g / plate + h2 / a3 + l4 / a4 + l5 / a5
    c2 = h2 / a1 ** 2 + (1.0 / d3 - 1.0 / d2) * g / plate ** 2 + h2 / a3 ** 2 + l4 / a4 ** 2 + l5 / a5 ** 2
    return _from_constants(c1, c2, [a1, a3, a4, a5], "pm")


def rm_core(dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Pair of RM cores. Lengths in metres; ``subtype`` is the slot type ``"1"`` to ``"4"`` and must be given.

    A width across the legs, B half height, C distance between the slot bottoms (or apexes), D half window height,
    E window (inner) diameter of the legs, F centre-post diameter, G slot width between the leg tips, J side of the
    square outline, H centre hole diameter (absent or 0: no hole). The sums are those of the reference for the pair
    of halves. The slot type is not a length and is never guessed: without it the function refuses.
    """
    try:
        a_width, half_b, c, half_d, d2, d3, e, a = (float(dimensions[k]) for k in RM_LETTERS)
    except KeyError as error:
        raise DataNotFoundError(f"RM-core dimension {error.args[0]} is missing; {', '.join(RM_LETTERS)} are required") from None
    subtype = dimensions.get("subtype")
    if subtype is None:
        raise DataNotFoundError("RM-core slot type (subtype 1 to 4) is not given; the back-plate section depends on it "
                                "and it is not inferred from the name or the dimensions")
    subtype = str(int(subtype)) if isinstance(subtype, (int, float)) else str(subtype).strip()
    if subtype not in RM_SUBTYPES:
        raise InvalidInputError(f"RM-core subtype must be one of {', '.join(RM_SUBTYPES)}, got {subtype!r}")
    d4 = float(dimensions.get("H") or 0.0)
    if not (d2 > d3 > d4 >= 0 and half_b > half_d > 0 and 0 < e < d2 and a > 0 and a_width > d2 and c > 0):
        raise InvalidInputError(f"RM-core dimensions are inconsistent: {dict(dimensions)}")
    h = half_b - half_d                                         # thickness of one back plate
    p = math.sqrt(2.0) * a - a_width
    alpha = 0.5 * math.pi
    gamma = 0.5 * math.pi
    beta = alpha - math.asin(e / d2)
    l_min = 0.5 * (d2 - d3)
    chord = math.sqrt(0.25 * (d2 ** 2 + d3 ** 2) - 0.5 * d2 * d3 * math.cos(alpha - beta))
    if subtype == "1":                                          # V-notch with its apex at C / 2 on the slot axis
        apex_to_tip = a / math.sqrt(2.0) - 0.5 * e - 0.5 * c
        if not apex_to_tip > 0:
            raise InvalidInputError(f"RM type 1: the slot apex (C / 2) does not lie inside the leg tips: {dict(dimensions)}")
        gamma = 2.0 * math.atan(0.5 * e / apex_to_tip)
        l_max = chord
        a7 = 0.25 * (beta / 2.0 * d2 ** 2 + 0.5 * e ** 2 * math.tan(beta) - 0.5 * e ** 2 * math.tan(alpha - 0.5 * gamma)
                     - math.pi / 4.0 * d3 ** 2)
    elif subtype == "2":                                        # flat slot bottom of width b, corners on the centre post
        if d3 < c:
            raise InvalidInputError(f"RM type 2: centre-post diameter F is smaller than the slot-bottom distance C: {dict(dimensions)}")
        b = math.sqrt(d3 ** 2 - c ** 2)
        bottom_to_tip = a / math.sqrt(2.0) - 0.5 * e - 0.5 * c
        spread = 0.5 * (e - b)
        if not (bottom_to_tip > 0 and spread > 0):
            raise InvalidInputError(f"RM type 2: the slot walls cannot run from the slot bottom to the leg tips: {dict(dimensions)}")
        gamma = 2.0 * math.atan(spread / bottom_to_tip)
        l_max = chord - b / (2.0 * math.sin(0.5 * gamma))
        a7 = 0.25 * (beta / 2.0 * d2 ** 2 - math.pi / 4.0 * d3 ** 2 + 0.5 * (b ** 2 - e ** 2) * math.tan(alpha - 0.5 * gamma)
                     + 0.5 * e ** 2 * math.tan(beta))
    elif subtype == "3":
        l_max = 0.5 * e + 0.5 * (1.0 - math.sin(0.5 * gamma)) * (d2 - c)
        a7 = 0.25 * (beta / 2.0 * d2 ** 2 - math.pi / 4.0 * d3 ** 2 + 0.5 * c ** 2 * math.tan(alpha - beta))
    else:
        l_max = chord
        a7 = 0.25 * (beta / 2.0 * d2 ** 2 + 0.5 * d2 * d3 * math.sin(alpha - beta) + 0.5 * (c - d3) ** 2 * math.tan(0.5 * gamma)
                     - math.pi / 4.0 * d3 ** 2)
    a8 = alpha / 8.0 * (d2 ** 2 - d3 ** 2)
    f = (l_min + l_max) / (2.0 * l_min)
    plate = a7 / a8 * math.pi * h                               # part of the plate that carries flux, times its thickness
    if not plate > 0:
        raise InvalidInputError(f"RM-core dimensions leave no plate cross-section: {dict(dimensions)}")
    l1 = l3 = 2.0 * half_d
    a1 = 0.5 * a ** 2 * (1.0 + math.tan(beta - math.pi / 4.0)) - beta / 2.0 * d2 ** 2 - 0.5 * p ** 2   # both legs
    a3 = math.pi / 4.0 * (d3 ** 2 - d4 ** 2)                    # centre post
    l4 = math.pi / 4.0 * (h + 0.5 * a - 0.5 * d2)
    a4 = 0.5 * (a1 + 2.0 * beta * d2 * h)
    l5 = math.pi / 4.0 * (d3 + h - math.sqrt(0.5 * (d3 ** 2 + d4 ** 2)))
    a5 = 0.5 * (math.pi / 4.0 * (d3 ** 2 - d4 ** 2) + 2.0 * alpha * d3 * h)
    if not (a1 > 0 and a4 > 0 and a5 > 0):
        raise InvalidInputError(f"RM-core dimensions give no leg or corner cross-section: {dict(dimensions)}")
    c1 = l1 / a1 + math.log(d2 / d3) * f / plate + l3 / a3 + l4 / a4 + l5 / a5
    c2 = l1 / a1 ** 2 + (1.0 / d3 - 1.0 / d2) * f / plate ** 2 + l3 / a3 ** 2 + l4 / a4 ** 2 + l5 / a5 ** 2
    return _from_constants(c1, c2, [a1, a3, a4, a5], "rm")


def pq_core(dimensions: Mapping[str, float]) -> EffectiveParameters:
    """Pair of PQ cores; A, B, C, D, E, F, G in metres (B and D per half). J and L follow :data:`PQ_APPROXIMATION` unless given."""
    try:
        a, half_b, c, half_d, e, f, g_dim = (float(dimensions[k]) for k in PQ_LETTERS)
    except KeyError as error:
        raise DataNotFoundError(f"PQ-core dimension {error.args[0]} is missing; {', '.join(PQ_LETTERS)} are required") from None
    if not (a > e > f > 0 and half_b > half_d > 0 and c > 0 and 0 < g_dim < e):
        raise InvalidInputError(f"PQ-core dimensions are inconsistent: {dict(dimensions)}")
    j = float(dimensions.get("J") or 0.5 * f)
    length_l = float(dimensions.get("L") or f + (c - f) / 3.0)
    plate = half_b - half_d
    beta = math.acos(g_dim / e)
    alpha = math.atan(length_l / j)
    i = e * math.sin(beta)
    a7 = (beta * e ** 2 - alpha * f ** 2 + g_dim * length_l - j * i) / 8.0
    a8 = math.pi / 16.0 * (e ** 2 - f ** 2)
    a9 = 2.0 * alpha * f * plate
    a10 = 2.0 * beta * e * plate
    l_min = 0.5 * (e - f)
    l_max = 0.5 * math.sqrt(e ** 2 + f ** 2 - 2.0 * e * f * math.cos(alpha - beta))
    factor = (l_min + l_max) / (2.0 * l_min)
    share = a7 / a8
    l1 = 2.0 * half_d
    a1 = c * (a - g_dim) - beta * e ** 2 / 2.0 + 0.5 * g_dim * i               # outer legs
    a2 = math.pi * share * e * f * plate / (e - f) * math.log(e / f)            # plates
    l2 = factor * e * f / (e - f) * math.log(e / f) ** 2
    l3 = 2.0 * half_d
    a3 = math.pi / 4.0 * f ** 2                                                 # centre post
    l4 = math.pi / 4.0 * (plate + 0.5 * a - 0.5 * e)
    a4 = 0.5 * (a1 + a10)
    l5 = math.pi / 4.0 * (plate + (1.0 - 1.0 / math.sqrt(2.0)) * f)
    a5 = 0.5 * (a3 + a9)
    pairs = [(l1, a1), (l2, a2), (l3, a3), (l4, a4), (l5, a5)]
    if any(not (length > 0 and area > 0) for length, area in pairs):
        raise InvalidInputError(f"PQ-core dimensions give a non-physical section: {dict(dimensions)}")
    c1 = sum(length / area for length, area in pairs)
    c2 = sum(length / area ** 2 for length, area in pairs)
    return _from_constants(c1, c2, [a1, a3, a2, a4, a5], "pq")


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
    "e": (e_core, E_LETTERS), "etd": (etd_core, E_LETTERS), "er": (er_core, E_LETTERS), "eq": (eq_core, E_LETTERS),
    "u": (u_core, U_LETTERS), "t": (toroid, T_LETTERS), "pm": (pm_core, PM_LETTERS), "pq": (pq_core, PQ_LETTERS),
    "rm": (rm_core, RM_LETTERS)}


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


__all__ = ["E_LETTERS", "EffectiveParameters", "IMPLEMENTED_FAMILIES", "METHOD", "PM_ALPHA_DEFAULT_DEG", "PM_LETTERS", "PM_PQ_FORM_BASIS",
           "PQ_APPROXIMATION", "PQ_LETTERS", "RM_LETTERS", "RM_SUBTYPES", "TOLERANCE_RULES", "T_LETTERS", "U_LETTERS", "e_core", "eq_core", "er_core", "etd_core",
           "effective_parameters", "pm_core", "pq_core", "required_letters", "rm_core", "resolve_dimensions", "tolerance_span", "toroid", "u_core"]
