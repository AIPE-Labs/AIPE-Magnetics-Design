"""Magnetisation curve B(H) of a material as stored, for cores without a discrete gap (powder cores).

The Database design view points to B-H tables (``bh_curve_data``): rows of temperature, field strength H (A/m) and
flux density B (T), digitised from a manufacturer datasheet. This module turns one such table into a monotonic
curve and answers three questions without fitting a model:

- ``flux_density(H)``: linear interpolation between the stored points (the curve passes through the origin);
- ``differential_permeability(H)``: slope of that interpolation divided by mu_0, i.e. the permeability a small
  ripple sees at a DC bias;
- ``amplitude_permeability(H)``: ``B(H) / (mu_0 H)``.

Outside the stored field range nothing is extrapolated: the call raises ``OutOfDomainError``.

Known weaknesses, stated with every curve: the table holds one temperature (usually 25 degC); a digitised curve
is noisy at low field, so the differential permeability near zero can differ from the catalogue initial
permeability (the description reports both); the curve is the initial magnetisation curve, so hysteresis and the
manufacturing tolerance of the permeability (typically several percent for powder cores, not stored) are absent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

from aipe_magnetics_database.common.errors import DataNotFoundError, OutOfDomainError

MU_0 = 4.0e-7 * math.pi


@dataclass(frozen=True)
class BHCurve:
    """Monotonic magnetisation curve through the origin; ``field`` in A/m, ``flux`` in T."""

    record_id: str
    field: tuple[float, ...]
    flux: tuple[float, ...]
    temperature: float | None = None       # K
    dropped_points: int = 0

    @classmethod
    def from_points(cls, record_id: str, points: Sequence[tuple[float, float]], temperature: float | None = None) -> "BHCurve":
        """From ``(H, B)`` points with H >= 0. Points that break monotonicity in B are dropped and counted."""
        ordered = sorted((float(h), float(b)) for h, b in points if h > 0 and b > 0 and math.isfinite(h) and math.isfinite(b))
        kept: list[tuple[float, float]] = [(0.0, 0.0)]
        dropped = 0
        for h, b in ordered:
            if h > kept[-1][0] and b > kept[-1][1]:
                kept.append((h, b))
            else:
                dropped += 1
        if len(kept) < 3:
            raise DataNotFoundError(f"{record_id}: fewer than two usable B-H points")
        return cls(record_id=record_id, field=tuple(h for h, _ in kept), flux=tuple(b for _, b in kept), temperature=temperature,
                   dropped_points=dropped)

    @property
    def field_max(self) -> float:
        return self.field[-1]

    def _check(self, h: float) -> None:
        if not (0.0 <= h <= self.field_max * (1 + 1e-12)):
            raise OutOfDomainError(f"{self.record_id}: H = {h:.4g} A/m is outside the stored curve (0..{self.field_max:.4g} A/m)",
                                   details={"field": h})

    def flux_density(self, h: float) -> float:
        self._check(h)
        return float(np.interp(h, self.field, self.flux))

    def differential_permeability(self, h: float) -> float:
        """Relative slope dB/dH / mu_0 of the segment that contains ``h``."""
        self._check(h)
        i = min(max(int(np.searchsorted(self.field, h, side="right")) - 1, 0), len(self.field) - 2)
        return (self.flux[i + 1] - self.flux[i]) / (self.field[i + 1] - self.field[i]) / MU_0

    def amplitude_permeability(self, h: float) -> float:
        self._check(h)
        if h <= 0:
            return self.differential_permeability(0.0)
        return self.flux_density(h) / (MU_0 * h)

    def low_field_permeability(self, fraction: float = 0.1) -> float:
        """Chord permeability at ``fraction`` of the flux range: less sensitive to digitising noise than the first segment."""
        target = fraction * self.flux[-1]
        h = float(np.interp(target, self.flux, self.field))
        return target / (MU_0 * h)

    def describe(self, initial_permeability: float | None = None) -> dict[str, Any]:
        out: dict[str, Any] = {"record": self.record_id, "points": len(self.field) - 1, "field_max_A_per_m": self.field_max,
                               "flux_density_at_field_max_T": self.flux[-1], "temperature_K": self.temperature,
                               "dropped_non_monotonic_points": self.dropped_points,
                               "low_field_permeability": self.low_field_permeability(),
                               "method": "linear interpolation between the stored points; no extrapolation",
                               "limits": ["one temperature only", "initial magnetisation curve: no hysteresis",
                                          "manufacturing tolerance of the permeability is not stored"]}
        if initial_permeability:
            out["catalogue_initial_permeability"] = initial_permeability
            out["low_field_permeability_over_catalogue"] = out["low_field_permeability"] / initial_permeability
        return out


def curve_from_table(table: dict[str, Any]) -> BHCurve:
    """Curve from a ``get_table`` result of a ``bh_curve`` record (columns ``field`` and ``flux_density``; one temperature)."""
    names = [column["name"] for column in table.get("columns") or []]
    if "field" not in names or "flux_density" not in names:
        raise DataNotFoundError(f"{table.get('record_id')}: table has no field / flux_density columns")
    ih, ib = names.index("field"), names.index("flux_density")
    rows = table.get("rows") or []
    temperature = None
    if "temperature" in names:
        temperatures = sorted({float(row[names.index("temperature")]) for row in rows})
        if len(temperatures) > 1:
            raise DataNotFoundError(f"{table.get('record_id')}: table holds several temperatures ({temperatures}); select one")
        temperature = temperatures[0] if temperatures else None
    return BHCurve.from_points(str(table.get("record_id")), [(row[ih], row[ib]) for row in rows], temperature)


__all__ = ["BHCurve", "MU_0", "curve_from_table"]
