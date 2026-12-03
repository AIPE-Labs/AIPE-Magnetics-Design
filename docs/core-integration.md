# AIPE-Core / AIPE-Registry integration

## Versions and compatibility

| Contract | Version | How it is satisfied |
| --- | --- | --- |
| AIPE-Core Engineering State | written: `0.1.0`; validated by the installed `aipe-core` package (`>=0.2,<0.3`, which accepts 0.1.0 and 0.2.0 states) | executable export/import adapter (`aipe_magnetics_design.integrations.aipe_core`); no copy of a Core schema is kept here |
| AIPE Magnetic Data Schema | `0.2.0` (AIPE-Magnetics-Database, independent of the Core version) | `aipe_magnetics_database.data.records` |
| AIPE-Registry capability manifest | `0.1.0` (`aipe.yaml`) | validated by AIPE-Registry's own validator in CI (the Registry is not an installable package) |

`aipe.yaml` declares `compatibility.integration: native` because the round trip below is implemented
and tested; v0.1 was `mapped` (documentation only). The Registry schema is closed
(`additionalProperties: false`), so v0.2 metadata (model maturity, verification evidence, platforms,
interfaces, optional integrations, engineering limitations, standalone-operation guarantees) lives
under `extensions["aipe.magnetics"]`.

**Dependencies:** `aipe-core` is a required Python dependency (validation of every exported state). Nothing at
runtime needs an AIPE-Registry service, an orchestrator or another domain expert. The manifest's compatibility
fields declare Core `0.2.x`; `engineering_state` stays `0.1.x` because the states written are Engineering State 0.1.0.

## Round trip (tested)

```
EngineeringResult (design_transformer / design_inductor)
   │  aipe_magnetics_design.integrations.aipe_core.bridge.component_summary_from_design
   ▼
MagneticComponentSummary  (id, role, kind, design_status, turns_ratio / inductance / leakage, core_material_ref,
                           database_ref, evidence[assumption | analytical | source], limitations, detail)
   │  to_engineering_state(summary, created_at=..., project_id=..., requirements=...)
   ▼
Core Engineering State 0.1.0 (project, requirements with operating point, converter, magnetics[1], evidence[], validation)
   │  validate_engineering_state(state) == []        <- aipe_core.validate_state
   │  from_engineering_state(state) -> [MagneticComponentSummary]   (equal to the input summary)
   │  extract_requirements(state) -> design inputs
   ▼
```

Mapping rules follow Core's `docs/metadata.md` and `contracts/database-contract.md`:

| Magnetics concept | Core location |
| --- | --- |
| component kind (transformer, inductor, coupled_inductor, other) | `magnetics[].kind`, `role`, `design_status` |
| turns ratio, inductance, leakage inductance | `magnetics[]` SI quantities (`1`, `H`) |
| material record id, core record id | `core_material_ref`, `database_ref` (uri-references into this repository's records) |
| assumptions (flux limit, fill factor, currents ...) | evidence `kind: assumption` |
| the design calculation itself | evidence `kind: analytical` with `provenance.inputs` = the assumption / source evidence ids and `tool` attribution `aipe.magnetics@<version>` |
| datasheets and publications | evidence `kind: source` |
| flux density, losses, verification status, warnings | `extensions["aipe.magnetics-detail"]` (namespaced; Core fields are never overloaded) |
| converter requirements (power, voltages, frequency) | `requirements` + `operating_points[0]` with their own evidence |

The adapter never promotes an assumption to a measurement, never sets `validation.status` above
`analytically_checked`, and only emits `analytically_checked` when a passing analytical check with
analytical evidence is supplied. The demonstration writes the exported state to
`reports/demo/dab-10kw-engineering-state.json`.

## Checks with the released validators

- Every exported state is validated by `aipe_core.validate_state` in the tests and in the verification check
  `integration.core-roundtrip`. Command line: `aipe-core validate <state.json>`.
- `tests/release/test_release_integrity.py::test_registry_reference_validator_accepts_repository_manifest`
  (marker `external`) runs AIPE-Registry's `scripts/validate.py` on `aipe.yaml` together with the Core and
  Database manifests when `AIPE_ECOSYSTEM_CHECKOUTS=<dir containing AIPE-Registry, AIPE-Core and
  AIPE-Magnetics-Database>` is set. The CI job `ecosystem` checks the three repositories out at tagged releases
  and fails if the test skips.
- The same test file checks that no verification level claimed in `aipe.yaml` exceeds the bundled evidence.
