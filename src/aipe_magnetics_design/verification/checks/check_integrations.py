"""L1 verification checks for the AIPE-Core adapter.

* ``integration.core-example-validates`` (schema): the installed ``aipe-core`` package accepts Core's own
  synthetic DAB example and rejects mutated states.
* ``integration.core-roundtrip`` (software): an illustrative transformer summary with assumption,
  source and analytical evidence exports to a contract-valid Engineering State, imports back equal,
  preserves foreign extensions when extending a base state and re-exports idempotently (evidence,
  requirements and validation checks included).

The capability manifest ``aipe.yaml`` is not checked here: AIPE-Registry's own validator runs on it in CI,
and ``tests/release`` checks that the verification levels it claims are backed by the bundled evidence.

The fixture values below are illustrative design inputs for a 10 kW, 800 V to 400 V, 100 kHz
dual-active-bridge transformer (turns ratio from the ideal transformer relation n = V1/V2 = 2);
they are labelled synthetic in the exported evidence and are not datasheet or measured data.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any


from aipe_magnetics_database.common.quantity import Quantity
from aipe_magnetics_database.common.results import SourceReference
from aipe_magnetics_design.integrations.aipe_core.export import (
    EXTENSION_KEY,
    CoreEvidence,
    CoreValidationCheck,
    DesignRequirements,
    MagneticComponentSummary,
    from_engineering_state,
    to_engineering_state,
    tool_attribution,
)
from aipe_magnetics_design.integrations.aipe_core.state import (
    CORE_PACKAGE_VERSION,
    CORE_REPOSITORY,
    CORE_SCHEMA_VERSION,
    load_core_example,
    state_validator,
    validate_engineering_state,
)
from aipe_magnetics_design.verification.evidence import OperatingRange
from aipe_magnetics_design.verification.suite import CheckResult, check

CORE_CAPABILITY = "aipe.magnetics.integration.aipe-core"
FIXTURE_TIMESTAMP = "2026-10-19T00:00:00Z"  # authored fixture time, not build time

CORE_REFERENCE = SourceReference(
    id="src.aipe-core", kind="repository", reference="AIPE-Core: versioned SI Engineering State schemas, "
    "evidence conventions and contract validator (package aipe-core)",
    url=CORE_REPOSITORY, version=CORE_PACKAGE_VERSION, license="MIT",
    note="Validation is performed by the installed aipe-core package; this repository holds no copy of a Core schema.")
NO_PHYSICAL_RANGE = OperatingRange(note="Schema/software interoperability check; no physical operating range applies.")


# --------------------------------------------------------------------------------------------------
# Illustrative fixture shared with tests/integrations
# --------------------------------------------------------------------------------------------------
def illustrative_dab_transformer() -> dict[str, Any]:
    """Synthetic 10 kW DAB transformer summary, requirements and an analytical check (illustrative only)."""
    tool = tool_attribution()
    brief = CoreEvidence(
        id="evidence.magnetics-design-brief", kind="assumption",
        description="Illustrative DAB transformer design inputs: 10 kW, 800 V to 400 V, 100 kHz. Synthetic "
                    "fixture values; not a datasheet, simulation or measurement.",
        source={"type": "synthetic_example", "reference": "AIPE Magnetics v0.2 integration fixture (illustrative)"},
        provenance={"created_at": FIXTURE_TIMESTAMP, "activity": "Record illustrative design inputs for the "
                    "round-trip check; no engineering calculation claimed.", "inputs": []})
    inductances = CoreEvidence(
        id="evidence.inductance-assumptions", kind="assumption",
        description="Illustrative magnetising inductance 850 uH and leakage inductance 12 uH assumed for the "
                    "fixture; not derived from a core or winding design.",
        source={"type": "synthetic_example", "reference": "AIPE Magnetics v0.2 integration fixture (illustrative)"},
        provenance={"created_at": FIXTURE_TIMESTAMP, "activity": "State fixture assumptions", "inputs": []})
    material = CoreEvidence(
        id="evidence.material-reference", kind="source",
        description="Core material referenced by record id only; no material properties are reproduced here.",
        source={"type": "repository", "reference": "AIPE Magnetics material record example-synthetic-ferrite",
                "locator": "core_material_ref"},
        provenance={"created_at": FIXTURE_TIMESTAMP, "activity": "Cite the material record", "inputs": []})
    turns_ratio = CoreEvidence(
        id="evidence.turns-ratio-analytical", kind="analytical",
        description="Ideal transformer relation n = V1/V2 = 800 V / 400 V = 2 (unity voltage-transfer DAB "
                    "operating point); neglects leakage drop and dead time.",
        source={"type": "document", "reference": "Ideal transformer relation N1/N2 = V1/V2 (textbook)"},
        provenance={"created_at": FIXTURE_TIMESTAMP, "activity": "Analytical turns-ratio estimate",
                    "inputs": ["evidence.magnetics-design-brief"], "tool": tool})
    summary = MagneticComponentSummary(
        id="magnetics.dab-transformer", role="DAB isolation transformer", kind="transformer",
        design_status="candidate", inductance=Quantity.si(850, "uH"), leakage_inductance=Quantity.si(12, "uH"),
        turns_ratio=Quantity(value=2.0, unit="1"), core_material_ref="material:example-synthetic-ferrite",
        database_ref="records/example-dab-transformer.json",
        evidence=[brief, inductances, material, turns_ratio],
        limitations=["Inductances are illustrative assumptions, not design results or measurements.",
                     "No core, winding, loss, thermal or hardware verification is claimed by this fixture."],
        detail={"fixture": "illustrative", "turns": {"primary": 16, "secondary": 8},
                "flux_density_peak_assumed": {"value": 0.1, "unit": "T"}})
    requirements = DesignRequirements(
        nominal_power=Quantity.si(10, "kW"), input_voltage=Quantity(value=800, unit="V"),
        output_voltage=Quantity(value=400, unit="V"), switching_frequency=Quantity.si(100, "kHz"),
        evidence=[CoreEvidence(
            id="evidence.design-inputs", kind="assumption",
            description="Requested converter design inputs (synthetic fixture).",
            source={"type": "user_requirement", "reference": "AIPE Magnetics v0.2 integration fixture"},
            provenance={"created_at": FIXTURE_TIMESTAMP, "activity": "Record requested inputs", "inputs": []})])
    checks = [CoreValidationCheck(id="check.turns-ratio-consistency", status="pass",
                                  description="Turns ratio equals the requested voltage ratio (analytical).",
                                  evidence_refs=["evidence.turns-ratio-analytical"])]
    return {"summary": summary, "requirements": requirements, "checks": checks, "created_at": FIXTURE_TIMESTAMP,
            "project_id": "project.dab-10kw-fixture"}


def export_fixture_state(fixture: dict[str, Any] | None = None) -> dict[str, Any]:
    fixture = fixture or illustrative_dab_transformer()
    return to_engineering_state(fixture["summary"], created_at=fixture["created_at"], project_id=fixture["project_id"],
                                requirements=fixture["requirements"], checks=fixture["checks"],
                                project_name="Illustrative 10 kW DAB transformer fixture", project_purpose="example",
                                converter_topology="dual-active-bridge")


# --------------------------------------------------------------------------------------------------
# Core checks
# --------------------------------------------------------------------------------------------------
@check(
    id="integration.core-example-validates", capability=CORE_CAPABILITY, level="L1", kind="schema",
    description="The installed aipe-core package accepts Core's synthetic DAB example (Engineering State 0.1.0) "
                "without errors and rejects representative contract violations.",
    method="aipe_core.validator('engineering-state', '0.1.0') is available; validate_engineering_state(example) == []; "
           "three mutations (wrong unit dimension, missing evidence, provenance cycle) must each produce errors.",
    range=NO_PHYSICAL_RANGE, reference=CORE_REFERENCE, tags=("integration", "core", "schema"),
)
def core_example_validates() -> CheckResult:
    validator_available = state_validator() is not None
    example_errors = validate_engineering_state(load_core_example())

    def wrong_unit(state: dict[str, Any]) -> None:
        state["requirements"]["input_voltage"]["unit"] = "W"

    def missing_evidence(state: dict[str, Any]) -> None:
        state["requirements"]["evidence_refs"] = ["evidence.missing"]

    def cycle(state: dict[str, Any]) -> None:
        state["evidence"][0]["provenance"]["inputs"] = ["evidence.design-brief"]

    rejected: dict[str, int] = {}
    for mutate in (wrong_unit, missing_evidence, cycle):
        mutated = load_core_example()
        mutate(mutated)
        rejected[mutate.__name__] = len(validate_engineering_state(mutated))
    passed = validator_available and not example_errors and all(count > 0 for count in rejected.values())
    # the package version is deliberately not a metric: the evidence must not change with every Core patch release
    notes = [f"Engineering State {CORE_SCHEMA_VERSION} validated by the installed aipe-core package; example id aipe.example.dab-10kw."]
    if example_errors:
        notes.extend(f"example error: {error}" for error in example_errors)
    return CheckResult(passed=passed, metrics={"example_errors": len(example_errors), "mutation_error_counts": rejected}, notes=notes)


@check(
    id="integration.core-roundtrip", capability=CORE_CAPABILITY, level="L1", kind="software",
    description="An illustrative transformer summary with assumption, source and analytical evidence exports to a "
                "contract-valid Core Engineering State 0.1.0, imports back field-for-field equal, keeps foreign "
                "extensions when extending Core's DAB example and re-exports idempotently (the identical summary, "
                "requirements and checks exported onto the state's own output leave it unchanged).",
    method="to_engineering_state -> validate_engineering_state == [] -> from_engineering_state == [summary]; "
           "validation.status is analytically_checked only with the supplied passing analytical check; the same "
           "summary extended onto Core's example preserves extensions['example.custom']; the second export "
           "of summary + requirements + checks onto the first output (replace_existing=True) is equal to the first "
           "output, and the second export onto the extended example is unchanged too.",
    range=NO_PHYSICAL_RANGE, reference=CORE_REFERENCE, tags=("integration", "core", "roundtrip"),
)
def core_roundtrip() -> CheckResult:
    fixture = illustrative_dab_transformer()
    summary = fixture["summary"]
    state = export_fixture_state(fixture)
    errors = validate_engineering_state(state)
    imported = from_engineering_state(state)
    equal = imported == [summary]
    status_ok = state["validation"]["status"] == "analytically_checked"
    plain = to_engineering_state(summary, created_at=fixture["created_at"], project_id=fixture["project_id"],
                                 requirements=fixture["requirements"], project_purpose="example")
    plain_not_run = plain["validation"]["status"] == "not_run"
    extension_kept = state["magnetics"][0]["extensions"][EXTENSION_KEY]["detail"] == summary.detail
    again_state = to_engineering_state(summary, created_at=fixture["created_at"], base_state=state,
                                       requirements=fixture["requirements"], checks=fixture["checks"],
                                       replace_existing=True)
    idempotent_full = again_state == state

    base = load_core_example()
    base["extensions"] = {"example.custom": {"independent_domain": 3}}
    extended = to_engineering_state(summary, created_at=fixture["created_at"], base_state=base)
    base_errors = validate_engineering_state(extended)
    foreign_kept = extended["extensions"] == {"example.custom": {"independent_domain": 3}}
    base_untouched = base["magnetics"] == [] and len(base["evidence"]) == 1
    again = to_engineering_state(summary, created_at=fixture["created_at"], base_state=extended, replace_existing=True)
    idempotent_extended = again == extended

    passed = (not errors and equal and status_ok and plain_not_run and extension_kept and idempotent_full
              and not base_errors and foreign_kept and base_untouched and idempotent_extended)
    notes = [f"Exported state id {state['id']} with {len(state['evidence'])} evidence records; "
             f"validation.status={state['validation']['status']}."]
    notes.extend(f"export error: {error}" for error in errors + base_errors)
    return CheckResult(passed=passed, metrics={
        "export_errors": len(errors), "roundtrip_equal": equal, "status_analytically_checked": status_ok,
        "status_not_run_without_check": plain_not_run, "extension_detail_kept": extension_kept,
        "idempotent_reexport": idempotent_full, "base_state_errors": len(base_errors),
        "foreign_extension_kept": foreign_kept, "idempotent_reexport_on_example": idempotent_extended,
        "evidence_records": len(state["evidence"])}, notes=notes)


__all__ = ["core_example_validates", "core_roundtrip", "export_fixture_state", "illustrative_dab_transformer"]
