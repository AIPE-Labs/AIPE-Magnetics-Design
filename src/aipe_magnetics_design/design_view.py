"""Materials and cores for design, read through the AIPE-Magnetics-Database design view.

The design view (``aipe_magnetics_database.api.material_view`` / ``core_view``, Database 0.4 and later) states for
every material and core which design quantities are stored, with units, provenance and a status. This module turns
a view into the objects the design code already uses:

* :func:`view_material` -> :class:`ViewMaterial`, the attributes of ``MaterialData`` plus a loss evaluator. The loss
  model is the typed Steinmetz sets where the Database has them, otherwise a record a source published
  (:mod:`aipe_magnetics_design.models.empirical.published_loss`), whose status "published by the source; not
  re-fitted or verified by AIPE" travels with every evaluation.
* :func:`derived_core` -> ``(CoreData, derivation)``. Datasheet effective parameters are used where a source gives
  them (the five curated cores). For every other core they are computed here from the dimensions
  (:mod:`aipe_magnetics_design.geometry.effective`); ``derivation`` records the method, the rule applied to
  tolerance-only dimensions, how far the result moves between the range ends, and the coil-former assumptions.

Nothing is fitted and no material value is stored in this repository.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Mapping, Sequence

from aipe_magnetics_database.common.errors import DataNotFoundError, OutOfDomainError, UnsupportedOperationError
from aipe_magnetics_database.common.results import SourceReference
from aipe_magnetics_design.data_access import CoreData, LossEvaluator
from aipe_magnetics_design.geometry import effective as ef
from aipe_magnetics_design.geometry import reference_points as rp
from aipe_magnetics_design.models.empirical.published_loss import (ARCHITECTURES, ManufacturerLossEvaluator,
                                                                  PublishedLossEvaluator, evaluator_from_models)

#: MAS dimension letters of an E core -> the outline names of the parametric E-core model.
E_OUTLINE = {"A": "length_a", "B": "height_b_half", "C": "depth_c", "D": "window_height_half", "E": "window_width_total",
             "F": "centre_leg_width"}
#: Coil former assumed for a core whose source publishes no coil-former data (the defaults of ``geometry.ecore.BobbinSpec``).
BOBBIN_ASSUMPTION = {"leg_clearance_m": 0.3e-3, "tube_thickness_m": 1.3e-3, "flange_thickness_m": 1.7e-3, "outer_clearance_m": 0.5e-3}
_SOURCE_KINDS = ("datasheet", "publication", "repository", "dataset", "standard", "measurement_record")
#: Status of the reference points that were read from manufacturer sheets for validation.
REFERENCE_STATUS = ("Reference values transcribed from the manufacturer's product sheets by an AIPE agent session on 2026-12-06; "
                    "awaiting owner review.")
#: What the computed effective parameters of each family have been checked against (stated in every result that uses them).
#: What an RM core needs from the Database before it can be computed.
RM_SUBTYPE_REQUIREMENT = "the field family_subtype of the design view, available from aipe-magnetics-database 0.5.0"
VALIDATION = {
    "rm": "compared with sixteen Ferroxcube sheets (RM 4 to RM 14: eight without centre hole, four low profile, four with centre hole); "
          "see the accuracy block for the deviations per kind",
    "e": "checked against the datasheet only for E 65/32/27 and E 70/33/32 (within 1 %); other shapes are unvalidated",
    "etd": "checked against the datasheet only for ETD 59/31/22 (Ae 0.0 %, le +1.7 %, Ve +1.6 %); other shapes are unvalidated",
    "u": "checked against the datasheet only for U 93/76/30 (pair UU 93/152/30: le -0.9 %, Ae +2.8 %, Ve +2.1 %, with the window width "
         "at its only published bound); other shapes are unvalidated",
    "t": "closed form for a rectangular ring, reproduces one published ring core; coating and edge radii ignored",
    "er": "the ETD sections; compared with two Ferroxcube sheets (ER 28/17/11, ER 42/22/15): le within 1 %, Ae +5.5 % / +1.6 %, Ve +4.8 % / "
          "+2.3 %; other shapes are unvalidated. " + REFERENCE_STATUS,
    "eq": "the ETD sections; compared with two Ferroxcube sheets (EQ 30, EQ 25): le +1.5 % / +2.9 %, Ae +0.4 %, Ve +1.9 % / +3.2 %; other "
          "shapes are unvalidated. " + REFERENCE_STATUS,
    "pm": "compared with five Ferroxcube sheets (PM 50/39 to PM 114/93): le +7.9 % to +10.6 % on every size (systematic; cause not found), "
          "Ve +4.4 % to +9.5 %, Ae within 1.2 % on four sizes and -5.9 % on PM 50/39, minimum area within 1 %; the slot width G is "
          "published as a minimum only and used at that bound. " + REFERENCE_STATUS + " " + ef.PM_PQ_FORM_BASIS,
    "pq": "compared with three Ferroxcube sheets: PQ 26/25 and PQ 50/50 within 5 % (le -0.6 % / +0.5 %, Ae +3.5 % / +1.8 %), PQ 35/35 "
          "le -7.4 %, Ae -9.0 %, Ve -15.4 %; the stored dimensions differ from the sheets; " + ef.PQ_APPROXIMATION + ". "
          + REFERENCE_STATUS + " " + ef.PM_PQ_FORM_BASIS}
TYPED_SETS_STATUS = "fitted by AIPE to source data (typed Steinmetz parameter sets with ranges and fit metrics)"


def _api():
    import aipe_magnetics_database.api as api
    if not hasattr(api, "material_view"):
        import aipe_magnetics_database
        raise UnsupportedOperationError(
            f"the design view needs aipe-magnetics-database >= 0.4 (installed: {aipe_magnetics_database.__version__})")
    return api


def available() -> bool:
    """True when the installed Database offers the design view."""
    try:
        _api()
    except UnsupportedOperationError:
        return False
    return True


def _si(typed: Any) -> float | None:
    """SI float of a typed v0.2 value ``{"value": {"value": x, "unit": u, ...}, ...}`` or of a bare quantity."""
    while isinstance(typed, Mapping) and "value" in typed:
        typed = typed["value"]
    return None if typed is None else float(typed)


def _sources(provenance: Mapping[str, Any]) -> tuple[SourceReference, ...]:
    out = []
    for item in provenance.get("evidence") or []:
        if not isinstance(item, Mapping) or not item.get("id"):
            continue
        kind = item.get("kind") if item.get("kind") in _SOURCE_KINDS else "dataset"
        out.append(SourceReference(id=str(item["id"]), kind=kind, reference=str(item.get("reference") or item["id"]),
                                   url=item.get("url"), version=item.get("version"), license=str(item.get("license") or "NOASSERTION"),
                                   note=item.get("review_status")))
    return tuple(out)


# -------------------------------------------------------------------------------------------------
# materials
# -------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ViewMaterial:
    """A material as the design code needs it (SI floats; ``None`` = not stored), built from a design-view record."""

    id: str
    name: str
    grade: str | None
    material_class: str | None
    initial_permeability: float | None
    density: float | None
    resistivity: float | None
    curie_temperature: float | None
    saturation_points: tuple[tuple[float, float, float | None], ...]   # (temperature K, Bsat T, field A/m)
    steinmetz_sets: tuple[Any, ...]
    published_models: tuple[Mapping[str, Any], ...]
    sources: tuple[SourceReference, ...] = field(default_factory=tuple)
    status: Mapping[str, str] = field(default_factory=dict)
    synthetic: bool = False
    record_schema_version: str | None = None
    bh_tables: tuple[str, ...] = ()

    def bh_curve(self) -> Any:
        """Stored magnetisation curve (:class:`BHCurve`) of the first B-H table; ``DataNotFoundError`` when none is stored."""
        from aipe_magnetics_design.models.empirical.bh_curve import curve_from_table
        if not self.bh_tables:
            raise DataNotFoundError(f"{self.id} stores no B-H curve; the inductance under bias cannot be evaluated")
        return curve_from_table(_api().get_table(self.bh_tables[0]))

    def has_saturation_data(self) -> bool:
        return any(not math.isnan(point[0]) for point in self.saturation_points)

    def saturation_flux_density(self, temperature: float) -> tuple[float, str]:
        """``(Bsat, status)`` at ``temperature`` (K): a stored point (``looked_up``) or linear interpolation between points
        (``estimated``), never extrapolated."""
        points = sorted((t, b) for t, b, _ in self.saturation_points if not math.isnan(t))
        if not points:
            raise DataNotFoundError(f"{self.id} has no saturation flux density with a stated temperature")
        for t, b in points:
            if abs(t - temperature) <= 1e-6:
                return b, "looked_up"
        if not (points[0][0] < temperature < points[-1][0]):
            raise OutOfDomainError(f"{self.id}: {temperature - 273.15:.1f} degC is outside the saturation data "
                                   f"({points[0][0] - 273.15:.0f}..{points[-1][0] - 273.15:.0f} degC)", details={"temperature": temperature})
        (t0, b0), (t1, b1) = max(p for p in points if p[0] < temperature), min(p for p in points if p[0] > temperature)
        return b0 + (b1 - b0) * (temperature - t0) / (t1 - t0), "estimated"

    def loss_temperatures(self) -> list[float]:
        return sorted(s.temperature.magnitude("K") for s in self.steinmetz_sets if getattr(s, "temperature", None) is not None)

    def loss_evaluator(self, prefer: str = "typed") -> Any:
        """Evaluator of the loss model: the typed sets (``prefer='typed'``, when stored) or a published record."""
        if self.steinmetz_sets and prefer == "typed":
            return LossEvaluator(self.id, self.steinmetz_sets)
        if any(record.get("architecture") in ARCHITECTURES for record in self.published_models):
            return evaluator_from_models(self.id, self.published_models)
        if self.steinmetz_sets:
            return LossEvaluator(self.id, self.steinmetz_sets)
        stored = sorted({str(record.get("architecture")) for record in self.published_models})
        raise DataNotFoundError(f"{self.id}: no loss model that can be evaluated (stored architectures: {', '.join(stored) or 'none'}; "
                                f"implemented: typed Steinmetz sets, {', '.join(ARCHITECTURES)})")

    def loss_model_description(self, evaluator: Any) -> dict[str, Any]:
        """Identity and verification status of the loss model an evaluator stands for; goes into results and reports."""
        if isinstance(evaluator, (PublishedLossEvaluator, ManufacturerLossEvaluator)):
            return evaluator.describe()
        return {"id": ", ".join(s.id for s in self.steinmetz_sets), "architecture": "steinmetz (typed parameter sets)",
                "verification": TYPED_SETS_STATUS, "source_id": None}


def view_material(query: str) -> ViewMaterial:
    """Material by id or name (``TDK N87``, ``material.canonical-tdk-n87``) from the design view."""
    view = _api().material_view(query)
    quantities = view["quantities"]
    saturation = tuple((_si(p.get("temperature")) if p.get("temperature") else float("nan"), _si(p),
                        _si(p.get("field")) if p.get("field") else None)
                       for p in quantities["saturation_flux_density"].get("values") or [])
    loss = quantities["loss_model"]
    typed_sets: tuple[Any, ...] = ()
    if loss.get("steinmetz_parameter_sets"):
        from aipe_magnetics_database.data.records import SteinmetzParameterSet
        typed_sets = tuple(SteinmetzParameterSet.model_validate(item) for item in loss["steinmetz_parameter_sets"])

    def scalar(name: str) -> float | None:
        item = quantities.get(name) or {}
        return _si(item.get("value")) if item.get("status") in ("present", "partial") and item.get("value") is not None else None

    return ViewMaterial(
        id=view["id"], name=view["name"], grade=view.get("grade"), material_class=view.get("material_class"),
        initial_permeability=scalar("initial_permeability"), density=scalar("density"), resistivity=scalar("resistivity"),
        curie_temperature=scalar("curie_temperature"), saturation_points=saturation, steinmetz_sets=typed_sets,
        published_models=tuple(loss.get("models") or ()), sources=_sources(view.get("provenance") or {}),
        status={name: item.get("status") for name, item in quantities.items()},
        bh_tables=tuple(t["id"] for t in (quantities.get("bh_curve_data") or {}).get("tables") or [] if t.get("rows") in ("inline", "local")))


def view_material_ids(*, uses: Sequence[str] = ("saturation_check", "inductance"), loss_model: str | None = "steinmetz") -> list[str]:
    """Ids of the materials whose ``uses`` are complete and, when given, that store a loss model of that architecture.

    The default asks for stored Bsat and initial permeability. Density is not required: it is needed for the core mass
    only, and a candidate of a material without it reports the mass as not evaluated.
    """
    rows = _api().list_material_views(use=list(uses), loss_model=loss_model)
    return [row["id"] for row in rows]


# -------------------------------------------------------------------------------------------------
# cores
# -------------------------------------------------------------------------------------------------
def _datasheet_core(view: Mapping[str, Any]) -> tuple[CoreData, dict[str, Any]]:
    quantities = view["quantities"]
    eff = quantities["effective_parameters"].get("values") or {}
    window = quantities["winding_window"].get("values") or {}
    dims = {name: _si(value) for name, value in (quantities["dimensions"].get("values") or {}).items()}
    materials = tuple(m.get("canonical") or m.get("record") for m in quantities["material"].get("materials") or [])
    core = CoreData(
        id=view["id"], name=view["name"], shape=(view.get("family") or "").upper() or None, part_number=view.get("part_number"),
        effective_area=_si(eff.get("effective_area")), effective_length=_si(eff.get("effective_length")),
        effective_volume=_si(eff.get("effective_volume")), minimum_area=_si(eff.get("minimum_area")),
        window_area=_si(window.get("window_area")), bobbin_window_area=_si(window.get("bobbin_window_area")),
        mean_turn_length=_si(window.get("mean_turn_length")), mass=_si((quantities.get("mass") or {}).get("value")),
        dimensions={k: v for k, v in dims.items() if v is not None}, material_refs=tuple(m for m in materials if m),
        air_gap_options=(), sources=_sources(view.get("provenance") or {}))
    return core, {"effective_parameters": "datasheet", "data_class": eff.get("data_class") or quantities["effective_parameters"].get("data_class"),
                  "accuracy": {name: {"value_source": "manufacturer_datasheet", "record": view["id"], "reference_points": None,
                                      "largest_observed_deviation": None, "note": "stored manufacturer value, not computed"}
                               for name in ACCURACY_QUANTITIES}}


ACCURACY_QUANTITIES = ("effective_area", "effective_length", "effective_volume", "minimum_area")
#: Shape names whose manufacturer record carries another name (the datasheet describes the pair).
_DATASHEET_ALIASES = {"U 93/76/30": "UU 93/152/30"}
#: What the computed quantities of each family were compared with: ``(reference cores, largest deviation per quantity, note)``.
#: The deviations are those of docs/design-view.md; ``None`` means the quantity was not compared.
_COMPARISONS: dict[str, tuple[tuple[str, ...], dict[str, float | None], str | None]] = {
    "e": (("E 65/32/27", "E 70/33/32"), {"effective_area": 0.004, "effective_length": 0.006, "effective_volume": 0.004, "minimum_area": 0.003}, None),
    "etd": (("ETD 59/31/22",), {"effective_area": 0.000, "effective_length": 0.017, "effective_volume": 0.016, "minimum_area": -0.005}, None),
    "u": (("U 93/76/30",), {"effective_area": 0.028, "effective_length": -0.009, "effective_volume": 0.021, "minimum_area": 0.000},
          "window width used at its only published bound"),
}


def _by_kind(family: str, quantity: str) -> dict[str, Any]:
    """For a family whose reference points are of several kinds (RM): the same figures per kind, and what was not compared."""
    points = [point for point in rp.REFERENCE_POINTS if point["family"] == family]
    if not any("kind" in point for point in points):
        return {}
    kinds: dict[str, dict[str, Any]] = {}
    for index, point in enumerate(points):
        entry = kinds.setdefault(point["kind"], {"reference_points": 0, "reference_cores": [], "observed_deviations": []})
        entry["reference_points"] += 1
        entry["reference_cores"].append(point["core"])
        entry["observed_deviations"].append(rp.OBSERVED[family][quantity][index])
    for entry in kinds.values():
        entry["largest_observed_deviation"] = max(entry["observed_deviations"], key=abs)
    return {"by_kind": kinds, "outliers": list(rp.RM_OUTLIERS), "slot_type_of_reference_cores": dict(rp.RM_SUBTYPE_USED),
            "not_compared": ["slot type 4 (no reference point)", "centre hole at RM 10 and larger (no sheet found)"]}


def accuracy(family: str) -> dict[str, dict[str, Any]]:
    """Per derived quantity: what the computed value of this family was compared with and the largest deviation observed.

    ``reference_points`` is the number of cores with manufacturer values the formula was checked on (0: not compared
    with any reference); ``largest_observed_deviation`` is relative (computed / datasheet - 1) and ``None`` when
    nothing was compared. A consumer can refuse a quantity on these two fields without reading prose.
    """
    if family == "t":
        return {name: {"value_source": "computed_from_dimensions", "compared_with": "one published ring core (MagNet N87 ring: Ae, le)",
                       "reference_points": 1 if name in ("effective_area", "effective_length") else 0,
                       "largest_observed_deviation": 0.0 if name in ("effective_area", "effective_length") else None,
                       "note": None if name in ("effective_area", "effective_length") else "not compared with any reference"}
                for name in ACCURACY_QUANTITIES}
    if family in rp.OBSERVED:
        cores = [point["core"] for point in rp.REFERENCE_POINTS if point["family"] == family]
        return {name: {"value_source": "computed_from_dimensions",
                       "compared_with": f"{rp.SOURCE['manufacturer']} product sheets, transcribed by an AIPE agent session on "
                                        f"{next(p for p in rp.REFERENCE_POINTS if p['family'] == family).get('read_on', rp.SOURCE['read_on'])}; "
                                        f"{rp.SOURCE['review_status']}",
                       "reference_points": rp.OBSERVED[family]["points"], "reference_cores": cores,
                       "largest_observed_deviation": rp.largest(family, name), "observed_deviations": list(rp.OBSERVED[family][name]),
                       "note": rp.NOTES[family], **_by_kind(family, name)} for name in ACCURACY_QUANTITIES}
    cores, deviations, note = _COMPARISONS.get(family, ((), {}, None))
    out = {}
    for name in ACCURACY_QUANTITIES:
        deviation = deviations.get(name)
        compared = deviation is not None
        out[name] = {"value_source": "computed_from_dimensions",
                     "compared_with": "manufacturer datasheet values stored in the Database" if compared else None,
                     "reference_points": len(cores) if compared else 0, "reference_cores": list(cores) if compared else [],
                     "largest_observed_deviation": deviation,
                     "note": (note if compared else "not compared with any reference")}
    return out


@lru_cache(maxsize=256)
def _manufacturer_parameters(name: str) -> tuple[str, dict[str, float | None]] | None:
    """``(record id, values)`` of a Database core record that stores manufacturer effective parameters under this shape name."""
    wanted = _DATASHEET_ALIASES.get(name, name)
    for row in _api().list_core_views(query=wanted, kind="all", has=["effective_parameters"], limit=20):
        if row.get("name") == wanted:
            eff = _api().core_view(row["id"])["quantities"]["effective_parameters"].get("values") or {}
            return row["id"], {key: _si(eff.get(key)) for key in ACCURACY_QUANTITIES}
    return None


@lru_cache(maxsize=4096)
def _derived(core_id: str, rule: str) -> tuple[CoreData, dict[str, Any]]:
    view = _api().core_view(core_id)
    quantities = view["quantities"]
    if quantities["effective_parameters"].get("status") == "present":
        return _datasheet_core(view)
    family = str(view.get("family") or "").lower()
    letters = ef.required_letters(family)
    dims = quantities["dimensions"]
    if dims.get("status") not in ("present", "partial"):
        raise DataNotFoundError(f"{view['id']} stores no dimensions ({dims.get('reason') or dims.get('status')})")
    ranges = dims.get("tolerance_range") or {}
    subtype = None
    if family == "rm":
        # the slot type decides the back-plate section; it is the MAS family subtype, served at the top level of the view
        # by aipe-magnetics-database 0.5.0 and later. It is never inferred here.
        subtype = view.get("family_subtype")
        if subtype is None:
            answered = view.get("answered_by") or {}
            raise DataNotFoundError(
                f"{view['name']} ({view['id']}): RM effective parameters need the slot type of the shape (MAS family subtype). The "
                f"record that answered ({answered.get('record', view['id'])}, {answered.get('kind', 'kind not stated')}) gives none"
                f"{'' if 'family_subtype' in view else ' and this Database version does not serve the field'} ({RM_SUBTYPE_REQUIREMENT}). "
                "It is not inferred from the name or the dimensions, and no other record of the same name is used in its place")
        if "H" in ranges or "H" in (dims.get("nominal") or {}):
            letters = letters + ("H",)                            # centre hole, where the shape has one
    values, basis = ef.resolve_dimensions(letters, dims.get("nominal") or {}, ranges, rule)
    if subtype is not None:
        values["subtype"] = subtype
        basis["subtype"] = "stored MAS family subtype (slot type), as given"
    if family == "pm":
        # the angle is stored in degrees next to the lengths; it is passed on as it is (never scaled like a length)
        angle = (dims.get("angles_deg") or {}).get("alpha")
        values["alpha_deg"] = float(angle) if angle is not None else ef.PM_ALPHA_DEFAULT_DEG
        basis["alpha_deg"] = "stored angle (degrees)" if angle is not None else f"not stored; {ef.PM_ALPHA_DEFAULT_DEG:g} degrees assumed"
    parameters = ef.effective_parameters(family, values)
    span = ef.tolerance_span(family, values, ranges, basis)
    derivation: dict[str, Any] = {
        "effective_parameters": "computed_from_dimensions", "method": parameters.method, "family": family,
        "dimensions_m": values, "dimension_basis": basis, "tolerance_rule": rule if span else None, "tolerance_span": span,
        "validation": VALIDATION[family]}
    outline: dict[str, float] = {}
    window_area = bobbin_area = mean_turn = None
    if family == "e":
        outline = {E_OUTLINE[letter]: values[letter] for letter in letters}
        width = 0.5 * (values["E"] - values["F"])                 # one window
        height = 2.0 * values["D"]
        window_area = width * height
        b = BOBBIN_ASSUMPTION
        usable_width = width - b["leg_clearance_m"] - b["tube_thickness_m"] - b["outer_clearance_m"]
        usable_height = height - 2.0 * b["flange_thickness_m"]
        if usable_width > 0 and usable_height > 0:
            bobbin_area = usable_width * usable_height
            # mean turn at the middle of the usable winding depth around the rectangular tube
            radius = b["leg_clearance_m"] + b["tube_thickness_m"] + 0.5 * usable_width
            mean_turn = 2.0 * (values["F"] + values["C"]) + 2.0 * math.pi * radius
        derivation["coil_former"] = {"assumed": dict(b), "note": "the source publishes no coil former; a generic former is assumed, "
                                     "so window fill and mean turn length are estimates"}
    elif family == "etd":
        # round centre leg: no parametric outline model, the generic layer stack uses the window and a circular mean turn
        outline = {"window_height_half": values["D"], "window_width_total": values["E"], "centre_leg_diameter": values["F"],
                   "length_a": values["A"], "height_b_half": values["B"], "depth_c": values["C"]}
        width = 0.5 * (values["E"] - values["F"])
        height = 2.0 * values["D"]
        window_area = width * height
        b = BOBBIN_ASSUMPTION
        usable_width = width - b["leg_clearance_m"] - b["tube_thickness_m"] - b["outer_clearance_m"]
        usable_height = height - 2.0 * b["flange_thickness_m"]
        if usable_width > 0 and usable_height > 0:
            bobbin_area = usable_width * usable_height
            mean_turn = math.pi * (values["F"] + 2.0 * (b["leg_clearance_m"] + b["tube_thickness_m"]) + usable_width)
        derivation["coil_former"] = {"assumed": dict(b), "note": "the source publishes no coil former; a generic round former is assumed, "
                                     "so window fill and mean turn length are estimates"}
    shape = view.get("shape") or {}
    materials = tuple(m.get("canonical") or m.get("record") for m in quantities["material"].get("materials") or [])
    used = {"effective_area": parameters.effective_area, "effective_length": parameters.effective_length,
            "effective_volume": parameters.effective_volume, "minimum_area": parameters.minimum_area}
    stored = _manufacturer_parameters(view["name"])
    derivation["accuracy"] = accuracy(family)
    if stored is not None:
        # the manufacturer's values are used; the computed ones are kept only as a comparison
        record_id, values_stored = stored
        derivation["effective_parameters"] = "datasheet"
        derivation["datasheet_record"] = record_id
        derivation["computed_comparison"] = {
            name: {"computed": used[name], "datasheet": values_stored[name], "relative_deviation": used[name] / values_stored[name] - 1.0}
            for name in used if values_stored.get(name)}
        used = {name: (values_stored.get(name) or value) for name, value in used.items()}
        derivation["accuracy"] = {name: {"value_source": "manufacturer_datasheet", "record": record_id, "reference_points": None,
                                         "largest_observed_deviation": None, "note": "stored manufacturer value, not computed"}
                                  for name in ACCURACY_QUANTITIES}
        derivation["validation"] = (f"manufacturer values of the Database record {record_id} are used; the values computed from the "
                                    "dimensions are reported in computed_comparison only")
    core = CoreData(
        id=view["id"], name=view["name"], shape=family.upper(), part_number=view.get("part_number"),
        effective_area=used["effective_area"], effective_length=used["effective_length"],
        effective_volume=used["effective_volume"], minimum_area=used["minimum_area"], window_area=window_area,
        bobbin_window_area=bobbin_area, mean_turn_length=mean_turn, mass=None, dimensions=outline,
        material_refs=tuple(m for m in materials if m), air_gap_options=(), sources=_sources(view.get("provenance") or {}))
    if shape:
        derivation["shape_record"] = shape.get("id")
    return core, derivation


def derived_core(query: str, *, rule: str = "midpoint") -> tuple[CoreData, dict[str, Any]]:
    """``(CoreData, derivation)`` of a core by id, name or part number.

    ``rule`` (``midpoint``, ``minimum``, ``maximum``) is applied to dimensions for which the source gives a tolerance
    range and no nominal value; ``derivation['dimension_basis']`` and ``['tolerance_span']`` record its effect.
    """
    view = _api().core_view(query)
    return _derived(view["id"], rule)


def view_shape_ids(family: str = "e") -> list[str]:
    """Ids of the MAS core shapes of a family whose dimensions are stored (nominal or as tolerance ranges)."""
    ef.required_letters(family)
    out = []
    offset = 0
    api = _api()
    while True:
        rows = api.list_core_views(family=family, kind="shapes", limit=1000, offset=offset)
        out.extend(row["id"] for row in rows if row["status"].get("dimensions") in ("present", "partial"))
        if len(rows) < 1000:
            return out
        offset += 1000


def shapes_offered_in(material_name: str, family: str = "e") -> set[str]:
    """Names of the shapes of ``family`` for which the source lists a part in ``material_name`` (e.g. ``TDK N87``)."""
    names: set[str] = set()
    offset = 0
    api = _api()
    while True:
        rows = api.list_core_views(family=family, kind="parts", material=material_name, limit=1000, offset=offset)
        names.update(row["name"].split(" - ")[0] for row in rows)
        if len(rows) < 1000:
            return names
        offset += 1000


__all__ = ["ACCURACY_QUANTITIES", "BOBBIN_ASSUMPTION", "E_OUTLINE", "ManufacturerLossEvaluator", "PublishedLossEvaluator", "TYPED_SETS_STATUS", "ViewMaterial", "accuracy", "available", "derived_core", "shapes_offered_in",
           "view_material", "view_material_ids", "view_shape_ids"]
