"""Evidence registry semantics: undecidable range dimensions, missing bundle, reproducible bundle payload."""

from __future__ import annotations

from pathlib import Path

from aipe_magnetics_design.models.contract import ValidityRange
from aipe_magnetics_design.verification.evidence import EvidenceRecord, OperatingRange, VerificationRegistry, VerificationReport
from aipe_magnetics_design.verification.release import bundle_payload
from aipe_magnetics_design.verification.suite import build_report, load_bundled_registry


def _record(id: str, level: str = "L2", status: str = "pass", **range_kwargs) -> EvidenceRecord:
    rng = OperatingRange(**range_kwargs) if range_kwargs else None
    return EvidenceRecord(id=id, capability="cap.x", level=level, kind="analytical_reference", status=status, description="d", method="m",
                          range=rng, check_id=id, tool_version="0.2.0")


def test_missing_condition_is_undecidable_not_outside():
    ranged = _record("f", frequency=ValidityRange(min=1e3, max=1e6, unit="Hz"))
    reg = VerificationRegistry([ranged])
    none = reg.status_for("cap.x")
    assert none.state == "verified" and none.level == "L2" and none.in_verified_range is None
    assert "not checked" in none.statement and "frequency" in none.statement
    inside = reg.status_for("cap.x", frequency=5e5)
    assert inside.in_verified_range is True and inside.state == "verified"
    outside = reg.status_for("cap.x", frequency=5e9)
    assert outside.state == "out_of_range" and outside.in_verified_range is False and outside.level == "L0"
    # two dimensions, one supplied and inside: still undecidable, never 'out of range'
    both = VerificationRegistry([_record("fb", frequency=ValidityRange(min=1e3, max=1e6, unit="Hz"), flux_density_peak=ValidityRange(min=0.01, max=0.3, unit="T"))])
    partial = both.status_for("cap.x", frequency=5e5)
    assert partial.state == "verified" and partial.in_verified_range is None and "flux_density_peak" in partial.statement
    assert both.status_for("cap.x", frequency=5e5, flux_density_peak=1.0).state == "out_of_range"
    # materials-only range queried without a material
    mat = VerificationRegistry([_record("m", materials=["material.a"])])
    assert mat.status_for("cap.x").in_verified_range is None
    assert mat.status_for("cap.x", material="material.b").state == "out_of_range"
    assert mat.status_for("cap.x", material="material.a").in_verified_range is True


def test_unranged_and_ranged_records_combine():
    reg = VerificationRegistry([_record("l1", level="L1"), _record("f", frequency=ValidityRange(min=1e3, max=1e6, unit="Hz"))])
    assert reg.status_for("cap.x").level == "L2"
    out = reg.status_for("cap.x", frequency=5e9)
    assert out.state == "out_of_range" and out.level == "L1" and out.evidence_refs == ["l1"]
    assert reg.status_for("cap.x", frequency=5e5).evidence_refs == ["l1", "f"]


def test_operating_range_decide_reports_undecided_dimensions():
    rng = OperatingRange(frequency=ValidityRange(min=1e3, max=1e6, unit="Hz"), excitation=["sinusoidal"])
    assert rng.decide(frequency=5e5) == (None, ["excitation"])
    assert rng.decide(frequency=5e5, excitation="sinusoidal") == (True, [])
    assert rng.decide(frequency=5e9, excitation="sinusoidal")[0] is False
    assert rng.contains() is None and OperatingRange().decide() == (None, [])


def test_missing_bundle_is_named_in_every_status():
    reg = VerificationRegistry(missing_source=Path("/nowhere/v0.2.0.json"))
    status = reg.status_for("aipe.magnetics.model.igse")
    assert status.state == "unverified" and "nowhere" in status.statement and "--update-bundled" in status.statement
    assert reg.evidence_available is False
    bundled = load_bundled_registry()
    assert bundled.evidence_available == (bundled.missing_source is None and bool(bundled.records))


def test_bundle_payload_has_no_wall_clock_and_is_reproducible():
    report = VerificationReport(tool_version="0.2.0", records=[_record("a")], summary={"_totals": {"checks": 1, "pass": 1, "fail": 0, "duration_s": 1.23}})
    payload = bundle_payload(report)
    assert "duration_s" not in payload["summary"]["_totals"]
    assert payload == bundle_payload(report)
    built = build_report([])
    assert "duration_s" in built.summary["_totals"] and "duration_s" not in bundle_payload(built)["summary"]["_totals"]


def test_extrapolated_result_is_not_reported_as_verified_in_range():
    """policy='warn' lets a model run outside its parameter-set domain; the verification block must say so."""
    import aipe_magnetics_design.api as api
    point = {"material": "N87", "frequency": {"value": 100, "unit": "kHz"}, "temperature": {"value": 100, "unit": "degC"},
             "waveform": {"kind": "sinusoidal"}}
    inside = api.estimate_core_loss(**point, flux_density_peak={"value": 150, "unit": "mT"})
    assert inside.status == "ok" and inside.verification.state == "verified" and inside.verification.in_verified_range is True
    rejected = api.estimate_core_loss(**point, flux_density_peak={"value": 250, "unit": "mT"})
    assert rejected.status == "rejected" and rejected.errors[0].code == "out_of_domain"
    warned = api.estimate_core_loss(**point, flux_density_peak={"value": 250, "unit": "mT"}, policy="warn")
    assert warned.status == "ok" and any(w.code == "out_of_domain" for w in warned.warnings)
    assert warned.verification.state == "out_of_range" and warned.verification.in_verified_range is False
    assert "extrapolation" in warned.verification.statement


def test_measurement_requests_claim_no_verification_level_without_evidence():
    import aipe_magnetics_design.api as api
    r = api.measurement_requests(materials=["N87"], frequency={"value": 100, "unit": "kHz"}, temperature={"value": 100, "unit": "degC"})
    assert r.status == "ok", [e.message for e in r.errors]
    assert r.verification.level == "L0" and r.verification.state != "verified"


def test_check_that_cannot_run_is_neither_passed_nor_failed(tmp_path, monkeypatch, capsys):
    """Without the optional HDF5 package two checks are reported as not run, counted separately, and do not fail the run."""
    from aipe_magnetics_design.verification import release
    from aipe_magnetics_design.verification.checks import check_data, check_sources
    from aipe_magnetics_design.verification.suite import CheckResult

    skipped = CheckResult.skipped("needs something")
    assert skipped.not_run == "needs something" and not skipped.passed

    monkeypatch.setattr(check_data, "h5py_available", lambda: False)
    monkeypatch.setattr(check_sources, "h5py_available", lambda: False)
    assert release.main_cli(output=tmp_path, check_bundled=True) == 0
    out = capsys.readouterr().out
    assert "58 passed, 0 failed, 2 not run of 60 checks" in out
    assert out.count("NOT RUN") == 2 and "needs the hdf5 extra" in out
    assert "2 check(s) were not run and are not compared" in out and "bundled evidence matches this run\n" not in out
    # CI and releases demand a complete run; the bundled evidence cannot be written from an incomplete one
    assert release.main_cli(output=tmp_path, check_bundled=True, require_all=True) == 1
    assert release.main_cli(output=tmp_path, update_bundled=True) == 1
    assert "refusing --update-bundled" in capsys.readouterr().err


def test_the_self_test_writes_no_files_and_says_where_a_run_writes(tmp_path, monkeypatch, capsys):
    """`verify --check-bundled` is what a newcomer and the Registry's job run: it must not leave files in their directory."""
    from aipe_magnetics_design.cli import main as cli

    monkeypatch.chdir(tmp_path)
    assert cli.main(["verify", "--check-bundled", "--capability", "aipe.magnetics.design_magnetic_slot"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "verify: writing no files (pass --output DIR for the report files)"
    assert list(tmp_path.iterdir()) == []
    # any other run writes its reports and names the directory first
    assert cli.main(["verify", "--capability", "aipe.magnetics.design_magnetic_slot"]) == 0
    assert capsys.readouterr().out.splitlines()[0].startswith("verify: writing reports to reports")
    assert (tmp_path / "reports" / "verification" / "verification-report.json").is_file()
    assert cli.main(["verify", "--check-bundled", "--capability", "aipe.magnetics.design_magnetic_slot", "--output", "out"]) == 0
    assert (tmp_path / "out" / "verification-report.md").is_file()
