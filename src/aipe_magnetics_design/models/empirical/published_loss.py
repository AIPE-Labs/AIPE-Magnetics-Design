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

``magnetics``, ``micrometals``, ``poco``, ``tdg`` (manufacturer curve fits, mostly powder cores)
    The Database record carries the coefficients but neither the equation nor its units. Both are taken here from
    the OpenMagnetics reference implementation (:data:`MANUFACTURER_EQUATION_BASIS`), in which every form takes
    ``f`` in Hz and ``B`` (AC amplitude) in T and returns W/m^3. See :class:`ManufacturerLossEvaluator`. The records
    state no frequency, flux-density or temperature range and no temperature dependence.

For the ``steinmetz`` form the source states a frequency range per coefficient set and nothing else: no flux-density range and no temperature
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
ARCHITECTURES = ("steinmetz", "magnetics", "micrometals", "poco", "tdg")
#: The manufacturer curve fits among them.
MANUFACTURER_ARCHITECTURES = ("magnetics", "micrometals", "poco", "tdg")
#: Equation of each manufacturer form as evaluated here: f in Hz, B (AC amplitude) in T, result in W/m^3.
MANUFACTURER_EQUATIONS = {
    "magnetics": "Pv = a * B^b * f^c",
    "micrometals": "Pv = f / (a/B^3 + b/B^2.3 + c/B^1.65) + d * B^2 * f^2",
    "poco": "Pv = 1000 * (a * (10 B)^b * f/1000 + c * (10 B * f/1000)^2)",
    "tdg": "Pv = 1000 * (10 B)^a * (b * f/1000 + c * (f/1000)^d)",
}
#: Where the equation forms and units come from (the Database record carries the coefficients only).
MANUFACTURER_EQUATION_BASIS = ("equation form and units from the OpenMagnetics MKF reference implementation "
                               "(src/physical_models/CoreLosses.cpp, CoreLossesProprietaryModel, read 2026-12-02); "
                               "the Database record states neither")
#: Added to the verification status of every manufacturer form until one published loss point per form has been compared.
MANUFACTURER_UNCONFIRMED = "equation form and units not confirmed against a manufacturer document"
MANUFACTURER_RANGE_NOTE = ("the record states no frequency, flux-density or temperature range and no temperature "
                           "dependence; the value is the same at every temperature and whether this point lies inside "
                           "the data the curve was fitted to is unknown")
MANUFACTURER_SHAPE_NOTE = ("non-sinusoidal flux: by AIPE, not by the source. Terms proportional to f are taken at the "
                           "flux amplitude (one major loop per period, independent of the shape); power-law terms use "
                           "iGSE with the published exponents")
MINOR_LOOP_NOTE = "the flux shape has minor loops; the term proportional to f counts the major loop only, so the loss is underestimated"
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
        if architecture != "steinmetz":
            raise DataNotFoundError(f"{material_id}: loss model architecture {architecture!r} is not the Steinmetz form "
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


def _manufacturer_terms(architecture: str, c: Mapping[str, Any], record_id: str):
    """``(per_cycle, power_terms)`` in SI: ``Pv = f * per_cycle(B) + sum(k f^alpha B^beta)``; ``per_cycle`` may be ``None``."""
    def n(key: str) -> float:
        return _number(c, key, record_id)

    if architecture == "magnetics":
        return None, [(n("a"), n("c"), n("b"))]
    if architecture == "micrometals":
        a, b, cc, d = n("a"), n("b"), n("c"), n("d")

        def per_cycle(peak: np.ndarray) -> np.ndarray:
            out = np.zeros_like(peak)
            positive = peak > 0
            x = peak[positive]
            out[positive] = 1.0 / (a / x ** 3 + b / x ** 2.3 + cc / x ** 1.65)
            return out
        return per_cycle, [(d, 2.0, 2.0)]
    if architecture == "poco":
        a, b, cc = n("a"), n("b"), n("c")
        return (lambda peak: a * np.power(10.0 * peak, b)), [(0.1 * cc, 2.0, 2.0)]
    if architecture == "tdg":
        a, b, cc, d = n("a"), n("b"), n("c"), n("d")
        return (lambda peak: b * np.power(10.0 * peak, a)), [(1000.0 * cc * 10.0 ** a * 1000.0 ** (-d), d, a)]
    raise DataNotFoundError(f"{record_id}: architecture {architecture!r} is not a manufacturer curve fit")


class ManufacturerLossEvaluator:
    """Loss density from one manufacturer curve-fit record; the same call surface as ``LossEvaluator``.

    The four forms (:data:`MANUFACTURER_EQUATIONS`) are sums of a term proportional to ``f`` (hysteresis: an energy
    per cycle that depends on the flux amplitude only) and power-law terms ``k f^alpha B^beta``. For a sinusoidal
    flux the published equation is evaluated as it stands. For another shape the term proportional to ``f`` is kept
    (it does not depend on the shape as long as the flux has no minor loops) and iGSE is applied to each power-law
    term; that step is AIPE's and is stated in the evaluation.
    """

    def __init__(self, material_id: str, record: Mapping[str, Any]):
        architecture = record.get("architecture")
        if architecture not in MANUFACTURER_ARCHITECTURES:
            raise DataNotFoundError(f"{material_id}: {architecture!r} is not a manufacturer curve fit "
                                    f"(implemented: {', '.join(MANUFACTURER_ARCHITECTURES)})")
        self.material_id = material_id
        self.record_id = str(record.get("id"))
        self.architecture = str(architecture)
        self.equation = MANUFACTURER_EQUATIONS[self.architecture] + " (f in Hz, B amplitude in T, Pv in W/m^3)"
        self.source_id = record.get("source_id")
        self.license = record.get("license")
        self.verification = f"{record.get('verification') or DEFAULT_VERIFICATION}; {MANUFACTURER_UNCONFIRMED}"
        coefficients = record.get("coefficients")
        if not isinstance(coefficients, Mapping):
            raise DataNotFoundError(f"{self.record_id}: no coefficients")
        self._per_cycle, self._power_terms = _manufacturer_terms(self.architecture, coefficients, self.record_id)
        self.sets = [self.record_id]

    def describe(self) -> dict[str, Any]:
        """What a result must carry about this model."""
        return {"id": self.record_id, "architecture": self.architecture, "equation": self.equation,
                "equation_basis": MANUFACTURER_EQUATION_BASIS, "source_id": self.source_id, "license": self.license,
                "verification": self.verification, "frequency_ranges_Hz": [], "validity_note": MANUFACTURER_RANGE_NOTE}

    def select(self, frequency: float, temperature: float, *, interpolate_temperature: bool = True,
               policy: Literal["reject", "warn"] = "warn") -> tuple[list[str], list[float], list[str]]:
        """``([record id], [1.0], [])``: the record states no range, so nothing can be rejected."""
        return [self.record_id], [1.0], []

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
        warnings = [f"{self.record_id}: {self.verification}", f"{self.record_id}: {MANUFACTURER_EQUATION_BASIS}",
                    f"{self.record_id}: {MANUFACTURER_RANGE_NOTE}"]
        work = np.atleast_1d(peak)
        value = np.zeros_like(work)
        if self._per_cycle is not None:
            value = value + frequency * self._per_cycle(work)
        if shape.sinusoidal:
            for k, alpha, beta in self._power_terms:
                value = value + k * frequency ** alpha * np.power(work, beta)
        else:
            from aipe_magnetics_design.models.empirical.igse import igse_coefficient
            for k, alpha, beta in self._power_terms:
                if k == 0.0:
                    continue
                value = value + (igse_coefficient(k, alpha, beta) * np.power(2.0 * work, beta) * frequency ** alpha
                                 * shape.igse_shape_factor(alpha))
            warnings.append(f"{self.record_id}: {MANUFACTURER_SHAPE_NOTE}")
            if self._per_cycle is not None and sum(abs(db) for _, db in shape.segments) > 2.0 + 1e-9:
                warnings.append(f"{self.record_id}: {MINOR_LOOP_NOTE}")
        out = value.reshape(peak.shape) if peak.ndim else float(value[0])
        return LossEvaluation(loss_density=out, sets=[self.record_id], weights=[1.0],
                              model="steinmetz" if shape.sinusoidal and self.architecture == "magnetics" else
                              ("manufacturer" if shape.sinusoidal else "igse"),
                              temperature=temperature, interpolated=False, warnings=warnings)


def published_evaluator(material_id: str, record: Mapping[str, Any]) -> "PublishedLossEvaluator | ManufacturerLossEvaluator":
    """Evaluator for one published record of an implemented architecture."""
    if record.get("architecture") in MANUFACTURER_ARCHITECTURES:
        return ManufacturerLossEvaluator(material_id, record)
    return PublishedLossEvaluator(material_id, record)


def evaluator_from_models(material_id: str, models: Sequence[Mapping[str, Any]]) -> "PublishedLossEvaluator | ManufacturerLossEvaluator":
    """Evaluator for the first record with an implemented architecture (a ``steinmetz`` record first, since it states a
    frequency range and, mostly, a temperature factor); ``DataNotFoundError`` when there is none."""
    for wanted in ARCHITECTURES:
        for record in models:
            if record.get("architecture") == wanted:
                return published_evaluator(material_id, record)
    found = sorted({str(record.get("architecture")) for record in models})
    raise DataNotFoundError(f"{material_id}: no published loss model with an implemented architecture "
                            f"(stored: {', '.join(found) or 'none'}; implemented: {', '.join(ARCHITECTURES)})")


__all__ = ["ARCHITECTURES", "DEFAULT_VERIFICATION", "IGSE_NOTE", "MANUFACTURER_ARCHITECTURES", "MANUFACTURER_EQUATIONS",
           "MANUFACTURER_EQUATION_BASIS", "MANUFACTURER_RANGE_NOTE", "MANUFACTURER_UNCONFIRMED", "ManufacturerLossEvaluator", "NO_RANGE_NOTE",
           "PublishedLossEvaluator", "SteinmetzRange", "evaluator_from_models", "published_evaluator", "steinmetz_ranges"]
