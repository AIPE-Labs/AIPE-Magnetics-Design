"""Release verification runner: run every check, write machine- and human-readable reports, compare with the bundled evidence.

``aipe-magnetics verify --output reports/verification [--check-bundled] [--update-bundled]``

The bundled evidence file (``src/aipe_magnetics_design/verification/evidence/v<version>.json``) is what the
API consults when it reports a verification status. ``--check-bundled`` fails when the set of
``(check id, status, level, capability)`` of a fresh run differs from the bundled file, so stale or
optimistic evidence cannot ship. ``--update-bundled`` rewrites the file (maintainers, before release).

Some checks consult the bundled file themselves (the AIPE-Registry acceptance check cross-checks the
manifest's verification claims against it), so ``--update-bundled`` writes the bundle, re-runs the suite
against it and repeats until the fingerprint is stable; the persisted bundle omits wall-clock durations
so that two runs with identical outcomes produce identical files.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from aipe_magnetics_design import __version__
from aipe_magnetics_database.common.jsonio import load
from aipe_magnetics_design.verification.evidence import VerificationReport
from aipe_magnetics_design.verification.suite import build_report, bundled_evidence_path, run_suite, write_reports


MAX_UPDATE_PASSES = 3


def fingerprint(report: VerificationReport) -> set[tuple[str, str, str, str]]:
    return {(r.id, r.status, r.level, r.capability) for r in report.records}


def bundle_payload(report: VerificationReport) -> dict:
    """The report as persisted in the bundled evidence file: no wall-clock duration, so identical outcomes give identical bytes."""
    payload = report.model_dump(mode="json", exclude_none=True)
    totals = payload.get("summary", {}).get("_totals")
    if isinstance(totals, dict):
        totals.pop("duration_s", None)
    return payload


def _counts(statuses: list[str]) -> str:
    """``N passed, F failed, K not run of T checks``: the three never add up silently to a pass count."""
    return (f"{statuses.count('pass')} passed, {statuses.count('fail')} failed, {statuses.count('not_run')} not run "
            f"of {len(statuses)} checks")


def main_cli(*, output: Path | None, capability: str | None = None, check_bundled: bool = False, update_bundled: bool = False,
             require_all: bool = False) -> int:
    """Run the suite. Exit status 1 for a failed check or a difference from the bundled evidence.

    A check that could not be executed because an optional package is absent is reported as *not run* with what it
    needs; it is not a failure and not a pass, and ``--check-bundled`` compares the checks that ran. ``require_all``
    (CI, releases) turns any not-run check into a failure, and ``--update-bundled`` refuses an incomplete run.

    ``output`` is the directory for the two report files; ``None`` writes no file. The first line printed says which.
    """
    print(f"verify: writing reports to {output}{os.sep}" if output is not None else
          "verify: writing no files (pass --output DIR for the report files)", flush=True)
    outcomes = run_suite(capability=capability)
    report = build_report(outcomes)
    json_path, md_path = write_reports(report, output) if output is not None else (None, None)
    totals = report.summary.get("_totals", {})
    failed = [o for o in outcomes if o.status == "fail"]
    not_run = [o for o in outcomes if o.status == "not_run"]
    print(f"verification: {_counts([o.status for o in outcomes])} in {totals.get('duration_s', 0)} s")
    for o in failed:
        print(f"  FAIL {o.spec.id} ({o.spec.capability})" + (f": {o.error.strip().splitlines()[-1]}" if o.error else ""))
    for o in not_run:
        print(f"  NOT RUN {o.spec.id} ({o.spec.capability}): {o.result.not_run}")
    if output is not None:
        print(f"reports: {json_path} ; {md_path}")
    status = 0 if not failed else 1
    if require_all and not_run:
        print(f"--require-all: {len(not_run)} check(s) were not run", file=sys.stderr)
        status = 1
    bundled = bundled_evidence_path()
    if update_bundled:
        if capability:
            print("refusing --update-bundled for a partial (capability-filtered) run", file=sys.stderr)
            return 1
        if not_run:
            print(f"refusing --update-bundled: {len(not_run)} check(s) were not run; the bundled evidence must come from a complete run",
                  file=sys.stderr)
            return 1
        bundled.parent.mkdir(parents=True, exist_ok=True)
        from aipe_magnetics_database.common.jsonio import dump
        stable = False
        for _ in range(MAX_UPDATE_PASSES):
            dump(bundle_payload(report), bundled, overwrite=True)
            rerun = build_report(run_suite())
            if fingerprint(rerun) == fingerprint(report):
                stable = True
                break
            print("checks that consult the bundled evidence changed outcome after the update; re-running the suite")
            report = rerun
        if not stable:
            print(f"bundled evidence did not stabilise within {MAX_UPDATE_PASSES} passes", file=sys.stderr)
            return 1
        json_path, md_path = write_reports(report, output)
        failed_records = [r for r in report.records if r.status == "fail"]
        status = 0 if not failed_records else 1
        print(f"bundled evidence updated: {bundled} ({_counts([r.status for r in report.records if r.check_id])} after re-run)")
        for r in failed_records:
            print(f"  FAIL {r.check_id} ({r.capability})")
    if check_bundled:
        if not bundled.exists():
            print(f"bundled evidence missing: {bundled}", file=sys.stderr)
            return 1
        stored = VerificationReport.model_validate(load(bundled))
        skipped_ids = {r.id for r in report.records if r.status == "not_run"}
        fresh = {x for x in fingerprint(report) if x[0] not in skipped_ids}
        stored_fp = {x for x in fingerprint(stored) if x[0] not in skipped_ids}
        if capability:
            stored_fp = {x for x in stored_fp if x[3] == capability}
        if fresh != stored_fp:
            missing = sorted(stored_fp - fresh)
            extra = sorted(fresh - stored_fp)
            print("bundled evidence differs from this run:", file=sys.stderr)
            for item in missing:
                print(f"  bundled-only: {item}", file=sys.stderr)
            for item in extra:
                print(f"  run-only:     {item}", file=sys.stderr)
            return 1
        if stored.tool_version != __version__:
            print(f"bundled evidence tool version {stored.tool_version} != {__version__}", file=sys.stderr)
            return 1
        if skipped_ids:
            print(f"bundled evidence matches this run for the {len(fresh)} records of the checks that ran; "
                  f"{len(skipped_ids)} check(s) were not run and are not compared")
        else:
            print("bundled evidence matches this run")
    return status
