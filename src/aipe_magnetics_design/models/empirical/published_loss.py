"""Core-loss models published by a data source, evaluated as published.

The AIPE-Magnetics-Database design view lists, per material, fitted-parameter records that a source published
(``quantities.loss_model.models``). Each record carries the equation text, the coefficients and the statement
``published by the source; not re-fitted or verified by AIPE``. This module evaluates those records without
fitting anything, and every evaluation carries that statement so that it reaches the result and the report.

Implemented architectures (:data:`ARCHITECTURES`):

``steinmetz`` (OpenMagnetics MAS form)
    ``Pv [W/m^3] = k f^alpha Bpk^beta (ct0 - ct1 T + ct2 T^2)`` with ``f`` in Hz, ``Bpk`` in T, ``T`` in degC and one
    coefficient set per frequency range. Records that omit ``ct2`` have a linear factor; records with no ``ct`` term have
    no temperature dependence, which the evaluation states. For a non-sinusoidal flux the improved generalised Steinmetz equation is
    applied with the same ``alpha`` and ``beta`` and the temperature factor folded into ``k``; that step is AIPE's,
    not the source's, and is stated in the evaluation.

The source states a frequency range per coefficient set and nothing else: no flux-density range and no temperature
range. An evaluation therefore cannot tell whether a flux density or temperature is inside the fitted data; it
says so instead of guessing, and it refuses a temperature at which the published temperature factor is not positive.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal, Mapping, Sequence

import numpy as np

from aipe_magnetics_database.common.errors import DataNotFoundError, InvalidInputError, OutOfDomainError
from aipe_magnetics_design.engineering.loss_evaluator import FluxShape, LossEvaluation

#: Architectures of ``loss_model.models`` records this module can evaluate.
ARCHITECTURES = ("steinmetz",)
#: Wording used when a record does not carry its own verification statement.
DEFAULT_VERIFICATION = "published by the source; not re-fitted or verified by AIPE"
NO_RANGE_NOTE = ("the source states a frequency range only; whether this flux density and temperature lie inside the "
                 "data the parameters were fitted to is unknown")
IGSE_NOTE = ("non-sinusoidal flux: iGSE applied by AIPE with the published alpha and beta and the published temperature "
             "factor folded into k (the source publishes the sinusoidal form)")


@dataclass(frozen=True)
class SteinmetzRange:
    """One coefficient set of the MAS Steinmetz form, valid between ``f_min`` and ``f_max`` (Hz)."""

    k: float
    alpha: float
    beta: float
    ct0: float
    ct1: float
    ct2: float
    f_min: float | None
    f_max: float | None
    #: which temperature coefficients the source published (absent ones are zero terms; none at all means factor 1)
    temperature_terms: tuple[str, ...] = ("ct0", "ct1", "ct2")

    def covers(self, frequency: float) -> bool:
        return (self.f_min is None or frequency >= self.f_min) and (self.f_max is None or frequency <= self.f_max)

    def temperature_factor(self, temperature_c: float) -> float:
        return self.ct0 - self.ct1 * temperature_c + self.ct2 * temperature_c * temperature_c

    def distance(self, frequency: float) -> float:
        if self.covers(frequency):
            return 0.0
        edges = [e for e in (self.f_min, self.f_max) if e is not None]
        return min(abs(math.log(frequency / e)) for e in edges)


def _number(mapping: Mapping[str, Any], key: str, record_id: str, default: float | None = None) -> float:
    value = mapping.get(key, default)
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise DataNotFoundError(f"{record_id}: coefficient {key!r} is missing or not a finite number")
    return float(value)


def steinmetz_ranges(record: Mapping[str, Any]) -> tuple[SteinmetzRange, ...]:
    """Coefficient sets of a ``steinmetz`` record. A record without the temperature coefficients has factor 1."""
    record_id = str(record.get("id"))
    coefficients = record.get("coefficients") or {}
    raw = coefficients.get("ranges") if isinstance(coefficients, Mapping) else None
    if not raw:
        raise DataNotFoundError(f"{record_id}: no coefficient ranges")
    out = []
    for item in raw:
        terms = tuple(key for key in ("ct0", "ct1", "ct2") if key in item)
        out.append(SteinmetzRange(
            k=_number(item, "k", record_id), alpha=_number(item, "alpha", record_id), beta=_number(item, "beta", record_id),
            # a published factor always has ct0; a term the source left out is a zero term, no factor at all is 1
            ct0=_number(item, "ct0", record_id) if terms else 1.0,
            ct1=_number(item, "ct1", record_id, 0.0), ct2=_number(item, "ct2", record_id, 0.0),
            f_min=None if item.get("minimumFrequency") is None else float(item["minimumFrequency"]),
            f_max=None if item.get("maximumFrequency") is None else float(item["maximumFrequency"]),
            temperature_terms=terms))
    return tuple(out)


class PublishedLossEvaluator:
    """Loss density from one published ``steinmetz`` record; the same call surface as ``LossEvaluator``.

    ``sets`` lists the record id, ``select`` checks the frequency coverage, ``loss_density`` returns a
    :class:`LossEvaluation` whose ``warnings`` always begin with the verification statement of the record.
    """

    def __init__(self, material_id: str, record: Mapping[str, Any]):
        architecture = record.get("architecture")
        if architecture not in ARCHITECTURES:
            raise DataNotFoundError(f"{material_id}: loss model architecture {architecture!r} is not implemented "
                                    f"(implemented: {', '.join(ARCHITECTURES)})")
        self.material_id = material_id
        self.record_id = str(record.get("id"))
        self.architecture = str(architecture)
        self.equation = str(record.get("equation") or "")
        self.source_id = record.get("source_id")
        self.license = record.get("license")
        self.verification = str(record.get("verification") or DEFAULT_VERIFICATION)
        self.ranges = steinmetz_ranges(record)
        self.sets = [self.record_id]

    # -- description ------------------------------------------------------------------------------------
    def describe(self) -> dict[str, Any]:
        """What a result must carry about this model."""
        return {"id": self.record_id, "architecture": self.architecture, "equation": self.equation, "source_id": self.source_id,
                "license": self.license, "verification": self.verification,
                "frequency_ranges_Hz": [[r.f_min, r.f_max] for r in self.ranges], "validity_note": NO_RANGE_NOTE}

    # -- selection --------------------------------------------------------------------------------------
    def _range(self, frequency: float, policy: str) -> tuple[SteinmetzRange, list[str]]:
        covering = [r for r in self.ranges if r.covers(frequency)]
        if covering:
            return covering[0], []
        spans = ", ".join(f"{r.f_min:g}..{r.f_max:g} Hz" for r in self.ranges if r.f_min is not None and r.f_max is not None)
        message = f"{self.material_id}: {self.record_id} covers {spans or 'no stated frequency range'}, not {frequency:g} Hz"
        if policy == "reject":
            raise OutOfDomainError(message, details={"frequency": frequency})
        nearest = min(self.ranges, key=lambda r: r.distance(frequency))
        return nearest, [message + "; frequency_extrapolated: the nearest coefficient set is used"]

    def select(self, frequency: float, temperature: float, *, interpolate_temperature: bool = True,
               policy: Literal["reject", "warn"] = "warn") -> tuple[list[str], list[float], list[str]]:
        """``([record id], [1.0], warnings)``; raises ``OutOfDomainError`` under ``policy='reject'`` outside the frequency ranges."""
        chosen, warnings = self._range(frequency, policy)
        self._factor(chosen, temperature)
        return [self.record_id], [1.0], warnings

    def _factor(self, chosen: SteinmetzRange, temperature: float) -> float:
        factor = chosen.temperature_factor(temperature - 273.15)
        if not (factor > 0 and math.isfinite(factor)):
            raise OutOfDomainError(f"{self.material_id}: the published temperature factor of {self.record_id} is {factor:.3g} at "
                                   f"{temperature - 273.15:.1f} degC; the model cannot be evaluated there",
                                   details={"temperature": temperature})
        return factor

    # -- evaluation -------------------------------------------------------------------------------------
    def loss_density(self, frequency: float, flux_density_peak: float | np.ndarray, temperature: float, shape: FluxShape, *,
                     interpolate_temperature: bool = True, policy: Literal["reject", "warn"] = "warn") -> LossEvaluation:
        """Loss density (W/m^3) for scalar or array ``flux_density_peak`` (T; half the peak-to-peak swing), ``temperature`` in K."""
        if not (frequency > 0 and math.isfinite(frequency)):
            raise InvalidInputError(f"frequency must be positive, got {frequency}")
        if not (temperature > 0 and math.isfinite(temperature)):
            raise InvalidInputError(f"temperature must be positive (K), got {temperature}")
        peak = np.asarray(flux_density_peak, dtype=float)
        if np.any(peak < 0) or not np.all(np.isfinite(peak)):
            raise InvalidInputError("flux_density_peak must be finite and non-negative")
        chosen, range_warnings = self._range(frequency, policy)
        k = chosen.k * self._factor(chosen, temperature)
        warnings = [f"{self.record_id}: {self.verification}", f"{self.record_id}: {NO_RANGE_NOTE}", *range_warnings]
        if not chosen.temperature_terms:
            warnings.append(f"{self.record_id}: the source publishes no temperature dependence; the value is the same at every temperature")
        if shape.sinusoidal:
            value = k * frequency ** chosen.alpha * np.power(peak, chosen.beta)
        else:
            from aipe_magnetics_design.models.empirical.igse import igse_coefficient
            value = (igse_coefficient(k, chosen.alpha, chosen.beta) * np.power(2.0 * peak, chosen.beta) * frequency ** chosen.alpha
                     * shape.igse_shape_factor(chosen.alpha))
            warnings.append(f"{self.record_id}: {IGSE_NOTE}")
        out = value if peak.ndim else float(value)
        return LossEvaluation(loss_density=out, sets=[self.record_id], weights=[1.0], model="steinmetz" if shape.sinusoidal else "igse",
                              temperature=temperature, interpolated=False, warnings=warnings)


def evaluator_from_models(material_id: str, models: Sequence[Mapping[str, Any]]) -> PublishedLossEvaluator:
    """Evaluator for the first record with an implemented architecture; ``DataNotFoundError`` when there is none."""
    for record in models:
        if record.get("architecture") in ARCHITECTURES:
            return PublishedLossEvaluator(material_id, record)
    found = sorted({str(record.get("architecture")) for record in models})
    raise DataNotFoundError(f"{material_id}: no published loss model with an implemented architecture "
                            f"(stored: {', '.join(found) or 'none'}; implemented: {', '.join(ARCHITECTURES)})")


__all__ = ["ARCHITECTURES", "DEFAULT_VERIFICATION", "IGSE_NOTE", "NO_RANGE_NOTE", "PublishedLossEvaluator", "SteinmetzRange",
           "evaluator_from_models", "steinmetz_ranges"]
