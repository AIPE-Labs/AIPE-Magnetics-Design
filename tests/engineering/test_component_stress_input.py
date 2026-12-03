"""An AIPE-Core Component Stress document as the input of the transformer design."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import aipe_magnetics_design.api as api
from aipe_magnetics_database.common.jsonio import sha256_file
from aipe_magnetics_design.integrations.aipe_core.state import validate_engineering_state

import aipe_core

# AIPE-Core ships its example documents in the package (0.2.1 and later); no copy is kept in this repository
DAB = Path(aipe_core.example_path("dab-10kw/component-stress"))
INVERTER = Path(aipe_core.example_path("inverter-100kw/component-stress"))
KHZ100 = {"value": 100, "unit": "kHz"}
BASE = {"frequency": KHZ100, "turns_ratio_target": 2.0, "loss_density_target": {"value": 300, "unit": "kW/m^3"}, "max_candidates": 10}
SPS = {"kind": "sps", "sps": {"power": {"value": 10, "unit": "kW"}, "primary_voltage": {"value": 800, "unit": "V"},
                              "secondary_voltage": {"value": 400, "unit": "V"}, "series_inductance": {"value": 35, "unit": "uH"}}}


@pytest.fixture(scope="module")
def from_sps():
    r = api.design_transformer_from_waveforms(**BASE, waveforms=SPS)
    assert r.status == "ok", [e.message for e in r.errors]
    return r


def _same_design(a, b):
    assert len(a.data["candidates"]) == len(b.data["candidates"])
    for x, y in zip(a.data["candidates"], b.data["candidates"]):
        assert (x["core"], x["turns"], x["arrangement"]) == (y["core"], y["turns"], y["arrangement"])
        for key in ("total_loss_W", "core_loss_W", "copper_loss_W", "flux_density_peak_T", "leakage_inductance_H", "temperature_rise_K"):
            assert y[key] == pytest.approx(x[key], rel=1e-6), key


def test_dab_transformer_from_component_stress_equals_the_sps_request(from_sps):
    r = api.design_transformer_from_waveforms(**BASE, waveforms={"kind": "component_stress", "path": str(DAB)},
                                              series_inductance_total={"value": 35, "unit": "uH"}, created_at="2026-12-01T00:00:00Z", export_state=True)
    assert r.status == "ok", [e.message for e in r.errors]
    _same_design(from_sps, r)
    assert r.data["candidates"][0]["external_inductance_required_H"] == pytest.approx(from_sps.data["candidates"][0]["external_inductance_required_H"])
    ex = r.data["excitation"]
    assert ex["basis"] == "component_stress" and ex["flux_basis"] == "component_stress_flux_linkage"
    assert ex["source"]["slot"] == "magnetic.transformer" and ex["source"]["topology"] == "dual-active-bridge"
    assert ex["source"]["sha256"] == sha256_file(DAB) and ex["source"]["provenance"]["fidelity"] == "ideal_switching"
    assert r.values["current_rms_primary"].status == "specified"
    # the provenance of the waveforms travels as assumptions
    statements = {a.id: a.statement for a in r.assumptions}
    assert "taken as given from the Component Stress" in statements["component_stress_source"]
    assert any(key.startswith("component_stress_") and "Ideal switches" in text for key, text in statements.items())
    assert validate_engineering_state(r.data["engineering_state"]) == []


def test_in_memory_document_and_explicit_slot(from_sps):
    document = json.loads(DAB.read_text(encoding="utf-8"))
    r = api.design_transformer_from_waveforms(**BASE, waveforms={"kind": "component_stress", "document": document, "slot": "magnetic.transformer"})
    assert r.status == "ok", [e.message for e in r.errors]
    _same_design(from_sps, r)
    assert r.data["candidates"][0]["external_inductance_required_H"] is None   # the slot states no leakage target and the request none


def test_rejections_are_explicit():
    def run(**over):
        waveforms = {"kind": "component_stress", "path": str(DAB), **over.pop("waveforms", {})}
        return api.design_transformer_from_waveforms(**{**BASE, **over}, waveforms=waveforms)

    wrong_ratio = run(turns_ratio_target=3.0)
    assert wrong_ratio.status == "rejected" and "differs from the slot's turns ratio 2" in wrong_ratio.errors[0].message
    wrong_frequency = run(frequency={"value": 50, "unit": "kHz"})
    assert wrong_frequency.status == "rejected" and "repetition frequency" in wrong_frequency.errors[0].message
    unknown = run(waveforms={"slot": "magnetic.none"})
    assert unknown.status == "rejected" and "magnetic.series-inductor" in unknown.errors[0].message
    inductor = run(waveforms={"slot": "magnetic.series-inductor"})
    assert inductor.status == "rejected" and "needs exactly two" in inductor.errors[0].message
    broken = json.loads(DAB.read_text(encoding="utf-8"))
    del broken["topology"]
    invalid = api.design_transformer_from_waveforms(**BASE, waveforms={"kind": "component_stress", "document": broken})
    assert invalid.status == "rejected" and "does not conform to AIPE-Core" in invalid.errors[0].message
    both = api.design_transformer_from_waveforms(**BASE, waveforms={"kind": "component_stress"})
    assert both.status == "rejected" and "exactly one of path or document" in both.errors[0].message


def test_inverter_document_is_read_and_its_inductor_slots_are_named():
    """The inverter example has three one-winding inductor slots and no transformer: read without error, refused with the reason."""
    r = api.design_transformer_from_waveforms(frequency={"value": 50, "unit": "Hz"}, turns_ratio_target=1.0,
                                              waveforms={"kind": "component_stress", "path": str(INVERTER)})
    assert r.status == "rejected"
    message = r.errors[0].message
    assert "0 transformer slots" in message and "magnetic.phase-inductor-a (inductor)" in message
    named = api.design_transformer_from_waveforms(frequency={"value": 50, "unit": "Hz"}, turns_ratio_target=1.0,
                                                  waveforms={"kind": "component_stress", "path": str(INVERTER), "slot": "magnetic.phase-inductor-a"})
    assert named.status == "rejected" and "inductor slots are not designed by this capability yet" in named.errors[0].message
