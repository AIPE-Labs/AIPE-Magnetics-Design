"""Design through the AIPE-Magnetics-Database design view (needs aipe-magnetics-database >= 0.4; skipped with a reason otherwise)."""

from __future__ import annotations

import pytest

import aipe_magnetics_design.api as api
from aipe_magnetics_database.common.errors import DataNotFoundError
from aipe_magnetics_design import design_view as dv
from aipe_magnetics_design.engineering.loss_evaluator import FluxShape
from aipe_magnetics_design.models.empirical.published_loss import DEFAULT_VERIFICATION, PublishedLossEvaluator

pytestmark = pytest.mark.skipif(not dv.available(), reason="the installed aipe-magnetics-database has no design view (needs >= 0.4)")

KHZ100 = {"value": 100, "unit": "kHz"}
SPS = {"kind": "sps", "sps": {"power": {"value": 10, "unit": "kW"}, "primary_voltage": {"value": 800, "unit": "V"},
                              "secondary_voltage": {"value": 400, "unit": "V"}, "series_inductance": {"value": 35, "unit": "uH"}}}
DAB = {"frequency": KHZ100, "turns_ratio_target": 2.0, "waveforms": SPS, "loss_density_target": {"value": 300, "unit": "kW/m^3"}}
# TDK datasheet values held by the Database's curated records (the only check set for computed parameters)
DATASHEET = {"E 65/32/27": ("core.tdk-e65-32-27", 0.01), "E 70/33/32": ("core.tdk-e70-33-32", 0.01)}


def test_view_material_carries_the_stored_quantities_and_both_loss_models():
    n87 = dv.view_material("TDK N87")
    assert n87.id == "material.canonical-tdk-n87" and n87.material_class == "ferrite_mnzn" and n87.initial_permeability == 2200.0
    assert n87.saturation_flux_density(373.15) == (pytest.approx(0.39), "looked_up")
    assert n87.saturation_flux_density(340.0)[1] == "estimated"
    typed, published = n87.loss_evaluator("typed"), n87.loss_evaluator("published")
    assert isinstance(published, PublishedLossEvaluator) and not isinstance(typed, PublishedLossEvaluator)
    assert n87.loss_model_description(published)["verification"] == DEFAULT_VERIFICATION
    assert "fitted by AIPE" in n87.loss_model_description(typed)["verification"]
    a = typed.loss_density(1e5, 0.178, 373.15, FluxShape.triangular()).loss_density
    b = published.loss_density(1e5, 0.178, 373.15, FluxShape.triangular()).loss_density
    assert b == pytest.approx(a, rel=0.10)   # two independent parameter sources agree within 10 % at the DAB operating point


def test_the_view_lists_far_more_materials_than_the_curated_catalogue():
    ids = dv.view_material_ids()
    assert len(ids) >= 90 and "material.canonical-tdk-n87" in ids
    assert len(dv.view_shape_ids("e")) >= 100


@pytest.mark.parametrize("shape", sorted(DATASHEET))
def test_computed_effective_parameters_agree_with_the_datasheet_cores(shape):
    datasheet_id, tolerance = DATASHEET[shape]
    reference, basis = dv.derived_core(datasheet_id)
    assert basis["effective_parameters"] == "datasheet"
    import aipe_magnetics_database.api as db
    shape_id = next(row["id"] for row in db.list_core_views(query=shape, kind="shapes", limit=20) if row["name"] == shape)
    computed, derivation = dv.derived_core(shape_id)
    # the manufacturer values are used for a shape that has them; the computed ones are kept as a comparison
    assert derivation["effective_parameters"] == "datasheet" and derivation["tolerance_rule"] == "midpoint"
    assert derivation["datasheet_record"] == datasheet_id
    for quantity in ("effective_area", "effective_length", "effective_volume"):
        assert getattr(computed, quantity) == getattr(reference, quantity), quantity
        item = derivation["computed_comparison"][quantity]
        assert item["computed"] == pytest.approx(getattr(reference, quantity), rel=tolerance), quantity
        assert derivation["accuracy"][quantity]["value_source"] == "manufacturer_datasheet"
    assert computed.has_e_geometry() and computed.bobbin_window_area < computed.window_area
    assert derivation["tolerance_span"]["relative_to_rule"]["effective_area"]["min"] < 0 < derivation["tolerance_span"]["relative_to_rule"]["effective_area"]["max"]
    assert "generic former" in derivation["coil_former"]["note"]


def test_same_material_gives_the_same_dab_design_from_the_catalogue_and_from_the_view():
    catalogue = api.design_transformer_from_waveforms(**DAB, materials=["N87"])
    # same loss parameters as the catalogue (AIPE's typed sets), so that only the core data differ
    view = api.design_transformer_from_waveforms(**DAB, materials=["TDK N87"], data_source="design_view", loss_model_preference="typed")
    assert catalogue.status == view.status == "ok", [e.message for e in view.errors]
    best_c, best_v = catalogue.data["candidates"][0], view.data["candidates"][0]
    assert (best_c["core_name"], best_c["turns"]) == (best_v["core_name"], best_v["turns"]) == ("E 70/33/32", {"primary": 20, "secondary": 10})
    assert best_v["total_loss_W"] == pytest.approx(best_c["total_loss_W"], rel=0.01)
    assert best_v["flux_density_peak_T"] == pytest.approx(best_c["flux_density_peak_T"], rel=0.01)
    # the view result states what the catalogue result did not need to
    assert view.data["core_derivation"]["effective_parameters"] == "datasheet"          # E 70/33/32 has manufacturer values
    assert "not used" in next(a.statement for a in view.assumptions if a.id == "core_effective_parameters")
    ids = {a.id for a in view.assumptions}
    assert {"screening", "core_effective_parameters", "core_dimension_tolerance", "coil_former"} <= ids
    assert view.data["search"]["core_shapes_with_parameters"] >= 100 and catalogue.data["search"]["cores_listed"] == 5


def test_published_loss_model_status_reaches_the_result():
    r = api.design_transformer_from_waveforms(**DAB, materials=["TDK N87"], data_source="design_view")   # default: published records rank
    assert r.status == "ok", [e.message for e in r.errors]
    assert r.data["search"]["ranking_loss_model_class"]["preference"] == "published"
    assert r.data["loss_model"]["verification"] == DEFAULT_VERIFICATION and r.data["loss_model"]["source_id"] == "openmagnetics_mas"
    assert any(w.code == "loss_model_status" and DEFAULT_VERIFICATION in w.message for w in r.warnings)
    assert any(item.code == "loss_model_status" for item in r.limitations)


def test_whole_view_search_counts_what_it_searched():
    r = api.design_transformer_from_waveforms(**DAB, data_source="design_view")
    assert r.status == "ok", [e.message for e in r.errors]
    search = r.data["search"]
    assert search["materials_listed"] >= 90 and search["materials_evaluable"] >= 60
    screening = search["screening"]
    assert screening["pairs_offered"] > 100 and screening["pairs_kept"] == len(screening["kept"]) == screening["pairs_within_margin"]
    assert screening["cut_by_screen_keep"] is False and 1 < screening["margin"] < 2
    assert screening["pairs_not_evaluated_in_detail"] == screening["pairs_estimated"] - screening["pairs_kept"]
    truncated = api.design_transformer_from_waveforms(**DAB, data_source="design_view", screen_keep=3)
    cut = truncated.data["search"]["screening"]
    assert cut["cut_by_screen_keep"] is True and cut["pairs_kept"] == 3 and cut["pairs_not_evaluated_in_detail"] == cut["pairs_estimated"] - 3
    assert "truncated by screen_keep" in next(a.statement for a in truncated.assumptions if a.id == "screening")
    best_estimate = screening["kept"][0]["estimate_W"]
    assert all(row["estimate_W"] <= best_estimate * screening["margin"] * (1 + 1e-9) for row in screening["kept"])
    # the estimate is a lower bound within its stated band for every pair that has a feasible detailed design
    detailed = {}
    for c in r.data["candidates"]:
        detailed.setdefault((c["material"], c["core"]), c["total_loss_W"])
    ratios = [detailed[(row["material"], row["core"])] / row["estimate_W"] for row in screening["kept"] if (row["material"], row["core"]) in detailed]
    assert ratios and 1.10 <= min(ratios) and max(ratios) <= 1.70
    assert screening["pairs_offered"] == screening["pairs_estimated"] + sum(screening["pairs_dropped"].values())
    assert r.data["candidate_counts"]["feasible"] > 0


def test_tolerance_only_cores_are_checked_at_the_smallest_area_and_the_second_loss_model_is_reported():
    r = api.design_transformer_from_waveforms(**DAB, materials=["TDK N87"], data_source="design_view", loss_model_preference="typed")
    assert r.status == "ok", [e.message for e in r.errors]
    best = r.data["candidates"][0]
    # loss side of the tolerances: smallest Ae with the largest Ve
    assert best["core_loss_at_unfavourable_tolerance_W"] > best["core_loss_W"] and best["core_loss_at_unfavourable_tolerance_relative"] > 0.05
    # every candidate carries the second loss description of its material
    assert all(row["core_loss_alternative_W"] > 0 for row in r.data["candidates"])
    # flux limit checked at the smallest Ae inside the published tolerance ranges, losses reported at the midpoint
    assert best["effective_area_minimum_m2"] < best["effective_area_m2"]
    assert best["flux_density_max_at_minimum_area_T"] == pytest.approx(best["flux_density_max_T"] * best["effective_area_m2"] / best["effective_area_minimum_m2"])
    assert best["flux_density_max_at_minimum_area_T"] <= best["flux_density_allowed_T"]
    assert "smallest Ae" in next(a.statement for a in r.assumptions if a.id == "core_dimension_tolerance")
    # N87 has AIPE's typed sets and a published record: the one not used is a stated sensitivity
    sensitivity = r.data["loss_model_sensitivity"]
    assert sensitivity["alternative"].startswith("loss-model.mas-tdk-n87") and sensitivity["alternative_verification"] == DEFAULT_VERIFICATION
    assert sensitivity["core_loss_alternative_W"] == pytest.approx(sensitivity["core_loss_used_W"] * (1 + sensitivity["relative_difference"]))
    assert any(w.code == "loss_model_sensitivity" for w in r.warnings)
    # a flux-limited request: the turns follow the smallest area, so the limit holds there
    tight = api.design_transformer_from_waveforms(frequency=KHZ100, turns_ratio_target=2.0, waveforms=SPS, materials=["TDK N87"], data_source="design_view",
                                                  cores=["core.mas-shape-00135"])
    rows = tight.data["candidates"] or []
    assert rows and all(row["flux_density_max_at_minimum_area_T"] <= row["flux_density_allowed_T"] * (1 + 1e-9) for row in rows)


def test_ranking_uses_one_provenance_and_says_when_the_data_do_not_resolve_the_choice():
    r = api.design_transformer_from_waveforms(**DAB, data_source="design_view")
    assert r.status == "ok", [e.message for e in r.errors]
    assert r.data["search"]["ranking_loss_model_class"] == {"preference": "published",
                                                            "description": "published by the source for every material (one provenance)"}
    assert r.data["loss_model"]["verification"] == DEFAULT_VERIFICATION
    resolution = r.data["selection_resolution"]
    leaders = resolution["total_loss_W"]
    assert leaders == sorted(leaders) and leaders[-1] / leaders[0] < 1.10          # the leading candidates are within 10 %
    assert resolution["resolved_by_the_data"] is False and len(resolution["candidates_within_that_spread_of_the_best"]) > 1
    assert any(w.code == "selection_not_resolved" for w in r.warnings)
    # N87 on E 70/33/32, 0.1 W behind the leader, must not be cut by the screening
    assert any(c["core_name"] == "E 70/33/32" and c["material_grade"] == "N87" for c in r.data["candidates"][:3])
    dependence = resolution["assumption_dependence"]
    assert dependence["applied_to_the_selection"] is False and dependence["least_dependent"] in resolution["leading_candidates"]
    assert any(item["total_loss_uncertainty_W"] is None and "unknown, not zero" in item["note"] for item in dependence["candidates"])


def test_material_class_without_stored_conductivity_stays_visible_or_takes_a_caller_value():
    # a nanocrystalline material: the Database stores no thermal conductivity for its class (its Bsat is stored at 25 degC only)
    request = dict(DAB, data_source="design_view", materials=["AT&M 1K107"], material_offer_policy="standard_size_equivalent",
                   cores=["core.mas-shape-00135"], temperature={"value": 25, "unit": "degC"})
    r = api.design_transformer_from_waveforms(**request)
    assert r.data["materials_considered"][0]["evaluable"], r.data["materials_considered"][0]["reasons"]
    rows = r.data["candidates_without_thermal_check"]
    assert rows, r.data.get("infeasible_summary")
    assert all(row["thermal"]["method"] == "not_evaluated" and "thermal.core_thermal_conductivity" in row["thermal"]["reason"] for row in rows)
    assert any(w.code == "thermal_not_evaluated" for w in r.warnings) and not r.data.get("candidates")
    supplied = api.design_transformer_from_waveforms(**request, thermal={"core_thermal_conductivity": {"value": 10, "unit": "W/m/K"}})
    assert any(a.id == "core_thermal_conductivity" for a in supplied.assumptions)
    assert not supplied.data.get("candidates_without_thermal_check")


def test_screening_band_is_checked_in_the_run_and_widened_when_it_does_not_hold(monkeypatch):
    import aipe_magnetics_design.design.transformers.waveform_informed as wd
    normal = api.design_transformer_from_waveforms(**DAB, data_source="design_view")
    screening = normal.data["search"]["screening"]
    assert screening["band_widened"] is False and screening["band_used"] == screening["band_assumed"]
    ratio = screening["detailed_to_estimate_ratio"]
    assert screening["band_used"][0] <= ratio["min"] <= ratio["max"] <= screening["band_used"][1] and ratio["pairs"] >= 10
    # a band that is too narrow for this case: the run notices, widens the margin and evaluates the pairs the wider margin admits
    monkeypatch.setattr(wd, "SCREEN_ESTIMATE_BAND", (1.25, 1.35))
    monkeypatch.setattr(wd, "SCREEN_MARGIN", 1.35 / 1.25)
    narrow = api.design_transformer_from_waveforms(**DAB, data_source="design_view")
    after = narrow.data["search"]["screening"]
    assert after["band_widened"] is True and after["band_used"][1] > 1.35 and after["band_used"][0] <= 1.25
    # the narrow margin alone admits only the first few pairs; the widened one admits more, and they were evaluated
    within_narrow = sum(1 for row in screening["kept"] if row["estimate_W"] <= screening["kept"][0]["estimate_W"] * 1.35 / 1.25)
    assert after["pairs_kept"] > within_narrow and any(w.code == "screening_band_widened" for w in narrow.warnings)
    assert f"the best {after['pairs_kept']} were evaluated" in next(a.statement for a in narrow.assumptions if a.id == "screening")
    assert [c["id"] for c in narrow.data["candidates"][:3]] == [c["id"] for c in normal.data["candidates"][:3]]


def test_pm_angle_is_passed_in_degrees_and_new_families_are_computed():
    """PM: the stored angle (degrees) reaches the formula unscaled; G is used at its only published bound. PQ / ER / EQ compute."""
    pm = next(i for i in dv.view_shape_ids("pm") if dv.derived_core(i)[0].name == "PM 87/70")
    core, derivation = dv.derived_core(pm)
    assert derivation["dimensions_m"]["alpha_deg"] == 90.0 and derivation["dimension_basis"]["alpha_deg"] == "stored angle (degrees)"
    assert "only the minimum is published" in derivation["dimension_basis"]["G"]
    assert core.effective_area == pytest.approx(910e-6, rel=0.01)                  # datasheet of the curated PM 87/70
    # the manufacturer values of PM 87/70 are used; the computed ones are the comparison, and they show the known deviation
    assert derivation["effective_parameters"] == "datasheet" and core.effective_length == pytest.approx(146e-3)
    assert derivation["computed_comparison"]["effective_length"]["relative_deviation"] == pytest.approx(0.099, abs=0.01)
    assert derivation["accuracy"]["effective_length"]["value_source"] == "manufacturer_datasheet"
    other = next(i for i in dv.view_shape_ids("pm") if dv.derived_core(i)[0].name == "PM 62/49")
    core, derivation = dv.derived_core(other)
    assert derivation["dimensions_m"]["alpha_deg"] == 120.0 and "systematic; cause not found" in derivation["validation"]
    # machine-readable: a consumer can refuse le and Ve of a computed PM core without reading a sentence
    accuracy = derivation["accuracy"]
    assert accuracy["effective_length"]["reference_points"] == 5
    assert accuracy["effective_length"]["largest_observed_deviation"] == pytest.approx(0.106)
    assert min(accuracy["effective_length"]["observed_deviations"]) > 0.07          # high on every size: systematic
    assert accuracy["effective_area"]["largest_observed_deviation"] == pytest.approx(-0.059)
    assert accuracy["effective_volume"]["largest_observed_deviation"] > 0.05 and "cause not found" in accuracy["effective_length"]["note"]
    assert "awaiting owner review" in accuracy["effective_length"]["compared_with"]
    for family, minimum in (("pq", 30), ("er", 20), ("eq", 40)):
        computed = 0
        for shape in dv.view_shape_ids(family):
            try:
                core, derivation = dv.derived_core(shape)
            except Exception:  # noqa: BLE001 - a shape without the needed letters is reported by the caller, counted here
                continue
            computed += 1
            assert core.effective_area > 0 and "awaiting owner review" in derivation["validation"]
            assert all(item["reference_points"] >= 2 for item in derivation["accuracy"].values())
            assert core.bobbin_window_area is None                                  # computed, not designed: no winding layout
        assert computed >= minimum


def test_reference_points_reproduce_the_recorded_deviations():
    """The deviations stored with the reference points are what the formulas give at the Database dimensions today."""
    import aipe_magnetics_database.api as db

    from aipe_magnetics_design.geometry import effective as ef
    from aipe_magnetics_design.geometry import reference_points as rp
    quantities = {"effective_length": ("le", 1e3), "effective_area": ("Ae", 1e6), "effective_volume": ("Ve", 1e9), "minimum_area": ("Amin", 1e6)}
    seen: dict[str, int] = {}
    for point in rp.REFERENCE_POINTS:
        family = point["family"]
        index = seen.get(family, 0)
        seen[family] = index + 1
        row = next(r for r in db.list_core_views(family=family, kind="shapes", limit=1000) if r["name"] == point["database_shape"])
        view = db.core_view(row["id"])
        dims = view["quantities"]["dimensions"]
        letters = ef.required_letters(family)
        if family == "rm":
            # the slot type comes from the Database (0.5.0 and later) and from nowhere else; without it the RM points cannot be
            # recomputed here and are left out (the refusal itself is tested above)
            if view.get("family_subtype") is None:
                seen[family] = index
                continue
            letters = letters + (("H",) if "H" in dims.get("tolerance_range", {}) else ())
        values, _basis = ef.resolve_dimensions(letters, dims.get("nominal") or {}, dims.get("tolerance_range") or {})
        if family == "rm":
            values["subtype"] = view["family_subtype"]
            assert rp.RM_SUBTYPE_USED[point["core"]] == view["family_subtype"]
        if family == "pm":
            values["alpha_deg"] = dims["angles_deg"]["alpha"]
        computed = ef.effective_parameters(family, values)
        for name, (key, scale) in quantities.items():
            deviation = getattr(computed, name) * scale / point[key] - 1.0
            assert deviation == pytest.approx(rp.OBSERVED[family][name][index], abs=0.0006), (point["core"], name)
    if seen.get("rm") == 0:
        del seen["rm"]                       # Database without slot types: nothing recomputed for RM
        assert {family: item["points"] for family, item in rp.OBSERVED.items() if family != "rm"} == seen
    else:
        assert seen == {family: item["points"] for family, item in rp.OBSERVED.items()}
    assert rp.SOURCE["review_status"] == "awaiting owner review" and len(rp.DIMENSION_DIFFERENCES) >= 4


class _WithSubtype:
    """The installed Database with the top-level ``family_subtype`` of 0.5.0 added to (or removed from) every core view."""

    def __init__(self, api, subtype):
        self._api, self._subtype = api, subtype

    def __getattr__(self, name):
        return getattr(self._api, name)

    def core_view(self, core_id):
        view = dict(self._api.core_view(core_id))
        if self._subtype is None:
            view.pop("family_subtype", None)
        else:
            view["family_subtype"] = self._subtype
        return view


def _rm_id(name):
    return next(row["id"] for row in dv._api().list_core_views(kind="shapes", family="rm", limit=100) if row["name"] == name)


def test_rm_core_is_refused_with_the_reason_when_the_database_gives_no_slot_type(monkeypatch):
    """A Database before 0.5.0 (no ``family_subtype``), or a shape MAS leaves without one: a clear refusal, never a guess."""
    core_id = _rm_id("RM 8/I")
    for api in (_WithSubtype(dv._api(), None), type("Null", (_WithSubtype,), {"core_view": lambda self, i: {**self._api.core_view(i), "family_subtype": None}})(dv._api(), None)):
        monkeypatch.setattr(dv, "_api", lambda api=api: api)
        with pytest.raises(DataNotFoundError, match="slot type") as refusal:
            dv._derived(core_id, "midpoint")
        assert "0.5.0" in str(refusal.value) and "not inferred" in str(refusal.value)
        assert f"record that answered ({core_id}, shape)" in str(refusal.value)


def test_rm_refusal_names_the_record_that_answered_and_does_not_follow_other_matches(monkeypatch):
    """A name can resolve to a curated record without slot type while a MAS shape of that name has one: no silent switch."""
    core_id = _rm_id("RM 8/I")

    class Curated(_WithSubtype):
        def core_view(self, query):
            view = dict(self._api.core_view(core_id))
            view.update(id="core.curated-rm-8-i", family_subtype=None,
                        answered_by={"record": "core.curated-rm-8-i", "kind": "curated_core", "also_matches": [core_id]})
            return view

    api = Curated(dv._api(), None)
    monkeypatch.setattr(dv, "_api", lambda: api)
    with pytest.raises(DataNotFoundError, match="core.curated-rm-8-i, curated_core") as refusal:
        dv._derived("RM 8/I", "midpoint")
    assert "no other record of the same name is used" in str(refusal.value) and "does not serve the field" not in str(refusal.value)


def test_rm_accuracy_is_stated_per_kind_with_the_outliers_and_what_was_not_compared():
    from aipe_magnetics_design.geometry import reference_points as rp
    block = dv.accuracy("rm")
    for name in dv.ACCURACY_QUANTITIES:
        entry = block[name]
        assert entry["reference_points"] == 16 and "2026-12-09" in entry["compared_with"] and "awaiting owner review" in entry["compared_with"]
        assert {kind: item["reference_points"] for kind, item in entry["by_kind"].items()} == {"no_hole": 8, "low_profile": 4, "centre_hole": 4}
        assert sum((item["observed_deviations"] for item in entry["by_kind"].values()), []) == list(rp.OBSERVED["rm"][name])
        assert any("slot type 4" in text for text in entry["not_compared"]) and any("RM 10" in text for text in entry["not_compared"])
        assert any(text.startswith("RM7/I") for text in entry["outliers"])
    assert block["effective_length"]["largest_observed_deviation"] == pytest.approx(0.061)
    assert block["effective_area"]["by_kind"]["low_profile"]["largest_observed_deviation"] == pytest.approx(0.010)
    assert set(rp.RM_SUBTYPE_USED.values()) == {"1", "2", "3"} and len(rp.RM_SUBTYPE_USED) == 16
    assert "by_kind" not in dv.accuracy("pm")["effective_length"]


def test_rm_core_is_computed_from_the_stored_slot_type_and_the_centre_hole(monkeypatch):
    api = _WithSubtype(dv._api(), "3")           # test input: the slot type is given by hand here, not taken from MAS
    monkeypatch.setattr(dv, "_api", lambda: api)
    solid, derivation = dv._derived(_rm_id("RM 8/I"), "midpoint")
    assert derivation["effective_parameters"] == "computed_from_dimensions" and derivation["family"] == "rm"
    assert derivation["dimensions_m"]["subtype"] == "3" and "as given" in derivation["dimension_basis"]["subtype"]
    assert "H" not in derivation["dimensions_m"]
    assert solid.effective_area == pytest.approx(63.4e-6, rel=0.01) and solid.window_area is None    # computed, not designed
    assert derivation["tolerance_span"]["combinations_evaluated"] > 0
    holed, with_hole = dv._derived(_rm_id("RM 8"), "midpoint")
    assert with_hole["dimensions_m"]["H"] == pytest.approx(4.5e-3) and holed.minimum_area < solid.minimum_area
    # the subtype is passed on as MAS states it, also when it is a number
    number = _WithSubtype(dv._api(), 3)
    monkeypatch.setattr(dv, "_api", lambda: number)
    assert dv._derived(_rm_id("RM 8/I"), "midpoint")[0].effective_area == solid.effective_area
