# Changelog

## Unreleased

### Fixed

- CI: the step that runs the release test against the released AIPE-Registry validator piped `pytest` into `tee`
  without `pipefail`. GitHub runs such a step as `bash -e`, so the step took the exit status of `tee`: **from 0.3.0
  to 0.8.0 this step could not fail on a failed test**, only on a skipped one. The logs of the runs behind v0.7.0
  and v0.8.0 (merged pull-request heads and tag commits) each show `1 passed`; nothing slipped through there. The
  step now sets `pipefail`, and a release test fails if any workflow step pipes a command without it or masks a
  failure with `|| true`.

## 0.8.0 — 2026-12-10

### Added

- RM cores: effective parameters from dimensions for all 45 RM shapes of the Database (computed, not designed: no
  winding layout), after the OpenMagnetics MKF implementation of IEC 60205, with the four slot types and the
  optional centre hole. **Needs `aipe-magnetics-database` 0.5.0 or later**, which serves the slot type of a shape
  (`family_subtype`). With an older Database, or for a record that gives no slot type, an RM core is refused with
  the reason and the record that answered; the type is never inferred, and no other record of the same name is
  used in its place.
- RM accuracy, per kind, in `derivation["accuracy"]` (`by_kind`, `outliers`, `not_compared`). Compared with sixteen
  Ferroxcube product sheets (read by an AIPE agent session on 2026-12-09, awaiting owner review, validation only):
  eight without centre hole, four low profile, four with centre hole. Minimum area within 1.7 % on all sixteen;
  length and area within 2.5 % on ten. **Outliers, cause not found, nothing tuned:** RM7/I effective length 6.1 %
  high; RM6S/I, RM5/I and RM14/I effective area 5.2 %, 4.4 % and 4.3 % low; RM5 with centre hole area 3.4 % low;
  RM4 with centre hole length 3.5 % low. Not compared: slot type 4, and a centre hole at RM 10 and larger.

### Changed

- `aipe-magnetics-design verify --check-bundled` without `--output` writes no files. Every `verify` run says on its
  first line whether and where it writes. With `--output DIR`, or without `--check-bundled`, the two report files
  are written as before (default directory `reports/verification`).
- Manifest `quickstart`: `git` added to `requires` (the install line installs from a git tag); the documentation
  entry points link to the files of the release tag, not to the main branch. A release test checks both.
- Supported ranges: `aipe-magnetics-database>=0.4.1,<0.6` (before: `>=0.4.0,<0.5`) and `aipe-core>=0.2.2,<0.3`
  (before: `>=0.2.1`). The lower bounds are now the oldest versions PyPI offers; 0.4.0 and 0.2.1 were never
  published there, so the old bounds named versions nobody could install or test. Tested at 0.4.1 with 0.2.2, at
  0.4.2 and at 0.5.0 with 0.2.3: with a Database before 0.5.0 everything except RM is unchanged and RM is refused
  as described; PM results are identical at 0.4.2 and 0.5.0 (the angle, 120 degrees for PM 50/39, 62/49 and 74/59 and 90 degrees for PM 87/70 and 114/93, was
  and is read as an angle), so no released number changes.
- CI installs `aipe-core` 0.2.3 and `aipe-magnetics-database` 0.5.0 and validates the manifest with AIPE-Registry
  v0.3.2 (before: 0.2.2, 0.4.1, v0.3.1).
- CI: new job `test at the lowest supported AIPE versions` in `ci.yml` (Linux, one Python version): the test suite
  and the verification suite with `aipe-magnetics-database` 0.4.1 and `aipe-core` 0.2.2. It is part of the workflow
  that decides merges and triggers the release, so a change that breaks the lower end of the supported range can
  no longer be merged unnoticed. A release test checks that the job's pins are the lower bounds of `pyproject.toml`.

## 0.7.0 — 2026-12-08

### Added

- Manifest blocks `quickstart` and `tasks` (AIPE-Registry v0.3.0 and later). `quickstart` names the install line, the
  self-test (`aipe-magnetics-design verify --check-bundled`, about 10 s; a bare install reports two checks as
  not run and exits 0), the first command (`aipe-magnetics-design demo dab-10kw`) and the MCP command. Each was
  run from a fresh virtual environment in an empty directory before release. `tasks` maps four user tasks to
  capabilities; the new capability id `magnetics-slot-design` names the slot entry.

- Effective parameters from dimensions for PM, PQ, ER and EQ cores (computed, not designed: no winding layout).
  PM and PQ follow the OpenMagnetics MKF implementation of IEC 60205; ER and EQ use the ETD sections. Compared
  with twelve Ferroxcube product sheets (transcribed by an AIPE agent session on 2026-12-06, awaiting owner review;
  kept in `geometry/reference_points.py` for validation only). PM: effective length 8 to 11 % high on all five
  sizes (systematic, cause not found), area within 1.2 % on four sizes. PQ: two of three sizes within 5 %,
  PQ 35/35 up to 15 % off; two dimensions the formula needs are not stored and are replaced by the reference's
  proportions. ER: length within 1 %, area up to 5.5 % high. EQ: within 3.2 %. The PM angle is read in degrees from
  the Database (0.4.1 and later) and is never scaled.
- Every derived core carries a machine-readable accuracy statement (`derivation["accuracy"]`): per quantity the
  source of the value, the number of reference cores the formula was compared on and the largest deviation
  observed, with every single deviation. For a computed PM core: five points, effective length +7.9 % to +10.6 %.

### Changed

- Where the Database stores manufacturer effective parameters for a core, the design view uses them also when the
  core is addressed as a MAS shape of the same name (E 65/32/27, E 70/33/32, ETD 59/31/22, U 93/76/30, PM 87/70);
  the values computed from the dimensions are reported as `computed_comparison` only. Design-view results on these
  five cores move by up to 0.2 W: the 10 kW DAB search now selects E 70/33/32, N87, 20 : 10 at 31.0 W, 0.2 W ahead
  of 3C90 on E 65/32/27 (before: the reverse order, 0.1 W apart; the result reports `selection_not_resolved` in
  both cases).
- The `aipe_magnetics` import shim stays. Its removal is announced as "not before 0.8.0, and only after
  AIPE-Workflows has released a version that no longer imports it" (0.6.0 had announced 0.7).
- CI validates the manifest with AIPE-Registry v0.3.1 (before: v0.2.1), together with the AIPE-Core and Database
  manifests only. v0.3.1 accepts a `next` id that the pinned Registry indexes; v0.3.0 reported it as an error.
- CI: the macOS tests run in their own workflow (`ci-macos.yml`, same steps and pins, one Python version), approved
  by the repository owner. `ci.yml` (Linux and Windows) alone decides merges and triggers the release. Reason: a
  macOS job cancelled for lack of a runner failed the whole run three times and held two releases and one merge.
  A test checks that the two workflows run the same commands with the same pins.


## 0.6.1 — 2026-12-04

### Added

- CLI command `aipe-magnetics-design design slot` for `design_magnetic_slot` (stress record or set, slot id,
  construction and materials for a single-winding slot, further options as JSON).
- Skill `magnetic-slot-design` in both plugins: which inputs to ask for, that the inductor construction is the
  user's choice, and which figures of the result to report with which reservation.

- Evidence records for `design_magnetic_slot` and the two inductor designs, level L1 only (software correctness:
  the slot entry equals the direct transformer design, the stress record cannot be overridden, invalid input is
  rejected, equal input gives equal output). Their results read `L1 partially_verified (L1: software correctness
  only)` with, in the same statement, that no loss, temperature or gap figure has been compared with an independent
  reference, and a limitation `no_independent_reference` next to it. No L2 record is registered for the inductor
  designs: it would print "verified" on loss figures that have no reference. 60 checks (56 before).

### Changed

- The two AIPE dependencies are installed from PyPI (`aipe-magnetics-database`, `aipe-core`): one `pip install` of this
  package is enough, the separate install lines are gone from the README and the documents, and CI pins the PyPI
  versions 0.4.1 and 0.2.2. No behaviour changes; the bundled evidence is reproduced with these versions.
- `verify` reports a check that cannot be executed for want of an optional package as *not run*, counted apart from
  passed and failed (`54 passed, 0 failed, 2 not run of 56 checks` in an install without the `[hdf5]` extra) and
  without a failing exit status; `--check-bundled` compares the checks that ran. `--require-all` (CI) keeps a
  complete run mandatory, and `--update-bundled` refuses an incomplete one. Before, such a check counted as failed.

## 0.6.0 — 2026-12-02

### Added

- Manufacturer core-loss curve fits (`magnetics`, `micrometals`, `poco`, `tdg`) are evaluated from the Database
  design view (`ManufacturerLossEvaluator`), with the status "published by the source; not re-fitted or verified
  by AIPE". The equation forms and units come from the OpenMagnetics MKF reference implementation because the
  Database records carry the coefficients only; no value has been compared with a manufacturer datasheet. The
  transformer search is unchanged. See `docs/design-view.md`.
- `design_magnetic_slot` (Python API and MCP tool): one entry that designs the magnetic component of one slot of an
  AIPE-Core Component Stress record or stress set. A two-winding slot runs the waveform-informed transformer
  design, a single-winding slot the inductor design the request names (`gapped_ferrite` or `ring_core_powder`). With a stress set the inductor is sized for
  every operating point and ranked by the weighted loss; the transformer is designed at the sizing point and the
  selected design is checked at the others. See `docs/magnetic-slot.md`.
- Gapped ferrite inductor design for a single-winding magnetic slot (`design.inductors.gapped_ferrite`): E and ETD
  pairs of the design view, flux limit at the smallest effective area, one centre-leg gap with a fringing estimate.
  An analytical pass forms a pool; for a bounded number of pairs the turn count is then chosen, and the candidates
  ranked, by the total loss of the package's 2-D field solution of the same geometry, which contains the loss the
  gap's fringing field induces in the winding (`design/inductors/field_check.py`). The analytical loss alone was
  about a third of the field total on the example designs and chose too many turns. A turn count is accepted only
  if the field inductance confirms the gap within 15 %. Winding-to-leg spacing is a parameter; the result also gives
  the figures for a strand chosen against the highest significant harmonic. Verification level L0. See
  `docs/gapped-ferrite-inductor.md`.
- Ring-core inductor design for a single-winding magnetic slot (`design.inductors.ring_core`): field and flux from the stored B-H curve, so the DC bias is part of the inductance and of the permeability
  check; winding layout for ring cores (`geometry/toroid_winding.py`); stress taken from an AIPE-Core Component
  Stress inductor slot or from a DC current with ripple. See `docs/ring-core-inductor.md`.

### Changed

- The `aipe_magnetics` import shim stays in this release; its announced removal moves from 0.6 to 0.7 (0.6.0 adds
  capabilities and removes nothing).
- The design-view search no longer excludes a material that stores no density (13 more materials are listed, 108 in
  all). Density gives the core mass only; a candidate without it reports the mass as not evaluated. The 10 kW DAB
  example selects the same design with the same numbers.

## 0.5.1 — 2026-12-02

Maintenance release; no design number changes.

- Requires `aipe-core>=0.2.1,<0.3`. The manifest declares Core `0.2.x` (dependency and `compatibility.core`), which is
  what the code has used since 0.4.0; `engineering_state` stays `0.1.x` because the states written are Engineering
  State 0.1.0. CI validates the manifest with AIPE-Registry v0.2.1, which accepts `0.2.x`.
- The two AIPE-Core example documents copied into `tests/fixtures` are removed; the tests read them from the
  `aipe-core` package (`aipe_core.example_path`), which ships its examples since 0.2.1.

## 0.5.0 — 2026-12-01

Requires `aipe-magnetics-database>=0.4,<0.5` (the design view). Existing requests give the same numbers: the new
search is opt-in with `data_source="design_view"`.

### Added

- **Design from the Database design view.** `design_transformer_from_waveforms(data_source="design_view")` searches
  the materials and core shapes the design view serves (95 materials with Bsat, permeability, density and a
  published Steinmetz record; 106 E and 10 ETD shapes) instead of the curated catalogue (11 materials, 6 cores).
  See docs/design-view.md for what is read, computed, assumed and not validated.
- **Published loss models** (`models.empirical.published_loss`): the OpenMagnetics MAS Steinmetz records are
  evaluated as published. Every evaluation and every result that uses one carries
  "published by the source; not re-fitted or verified by AIPE".
- **Effective core parameters from dimensions** (`geometry.effective`, IEC 60205 section method) for E, ETD, U and
  ring cores. Checked against the five datasheet cores of the Database where implemented: E 65/32/27 and E 70/33/32
  within 1 %, ETD 59/31/22 Ae 0.0 % / le +1.7 %, U 93/76/30 Ae +2.8 %. Every other shape is unvalidated and the result
  says so.
- Search rules, all visible in the result: one class of loss parameters ranks every material (default: the published
  records); a second loss description is reported per candidate as a sensitivity; `data.selection_resolution` says
  when the leading candidates are closer than the two loss descriptions (`selection_not_resolved`) and offers, without
  applying it, a criterion for such cases; tolerance-only dimensions use an explicit rule, the flux limit is checked at
  the smallest Ae and the core loss at the unfavourable end is reported; the screening keeps every pair whose estimate
  is within the estimate's error band of the best, checks that band inside the run and reports the pairs not
  evaluated in detail.
- `thermal.core_thermal_conductivity`: caller-supplied value for a material class whose conductivity the Database
  does not store. Without it such a candidate is listed in `data.candidates_without_thermal_check` and cannot be
  selected.
- `aipe_magnetics_design.design_view`: the seam (`view_material`, `derived_core`, `view_material_ids`, ...).

### Changed

- `data.search` is present in every result of `design_transformer_from_waveforms` (catalogue: materials and cores
  listed).

### Not in this release

- The default is still `data_source="catalogue"`.
- Manufacturer loss equations (`magnetics`, `micrometals`, `tdg`, `poco`, `roshen`); PM, EQ, PQ, RM effective
  parameters; winding layouts for U and ring cores.

## 0.4.1 — 2026-12-01

### Added

- **Component Stress input.** `design_transformer_from_waveforms` accepts
  `waveforms={"kind": "component_stress", "path": ...}` (or `"document": {...}`, optional `"slot"`): a two-winding
  magnetic slot of an AIPE-Core 0.2 Component Stress document. Winding currents, flux linkage, turns ratio and the
  provenance of the waveforms are taken from the contract unchanged; the file's SHA-256, document id, topology and
  slot are recorded in the result. For AIPE-Core's 10 kW DAB example the design equals the `kind="sps"` request
  (same candidates, losses equal to six digits). See docs/waveform-informed-design.md.
- `tools/bump_version.py` sets the version everywhere it is written.

### Changed

- CI: the macOS job no longer decides the result of the workflow (GitHub's macOS runners queue for a long time and a
  job cancelled for lack of a runner must not block a release); one Python version runs on macOS. Linux and Windows
  stay required. Approved by the repository owner.

### Not covered yet

- Inductor slots (one winding) are refused with that reason. A stated DC bias current is reported but not added
  to the saturation check. Component Stress sets (several operating points) are not read.

## 0.4.0 — 2026-12-01

Structure release. No design, loss or verification number changes; `demo dab-10kw` gives the same
E 65/32/27, 21 : 10, 39.22 W.

### Changed

- **AIPE-Core is a dependency** (`aipe-core[validation]>=0.2,<0.3`). `integrations.aipe_core.state` is a thin
  layer over the package; `validate_engineering_state`, `load_state`, `state_validator` and
  `load_core_example` keep their names. Exported states are still Engineering State 0.1.0.
- Manifest: the server capability is `magnetics-design-mcp-server` (was `magnetics-mcp-server`) and the plugin capability
  `magnetics-design-agent-plugin` (was `magnetics-agent-plugin`);
  `magnetics-material-lookup` is no longer declared, it belongs to AIPE-Magnetics-Database; `aipe.core` is a
  required dependency. Compatibility fields stay at `0.1.x` until the Registry schema accepts `0.2.x`.
- Runtime dependencies `referencing` and `PyYAML` dropped (PyYAML is a development dependency).
- An unsupported `schema_version` in a state is now reported by Core against its current schema
  (`'0.2.0' was expected`) instead of `'0.1.0'`.

### Removed

- The private copy of the Core schemas, their hash pins, the ported validator and the command
  `python -m aipe_magnetics_design.integrations.aipe_core` (use `aipe-core validate`). Removed names:
  `CORE_COMMIT`, `VENDORED_SHA256`, `SCHEMA_DIR`, `core_schema_ids`, `load_core_schemas`, `vendored_files`,
  `verify_vendored_integrity`; `CORE_PACKAGE_VERSION` replaces the commit pin.
- `integrations.aipe_registry` (schema copy and re-implemented manifest validator) and the two verification
  checks `integration.registry-manifest-*`. AIPE-Registry's own validator runs on `aipe.yaml` in CI; the rule
  that no claimed verification level exceeds the bundled evidence is a release test. The bundled evidence has
  56 checks (was 58).
- `aipe_magnetics_design.workflows` is no longer part of the package. The FEA / thermal-FE / CAD workflow is the
  example `examples/fea_workflow/dab_transformer_workflow.py`, with its smoke test kept. Orchestration across
  repositories belongs to AIPE-Workflows.
- Dead code: `design.inductors.gapped` and `InductorSpec` (imported by nothing; the API uses
  `engineering.inductor`), and the unreferenced functions `formulas.field_strength`,
  `formulas.core_loss_from_density`, `formulas.rms_of_triangular_current`, `saturation.screening_to_json`,
  `winding.winding_to_json`, `conductors.round_for_area`, `primitives.mesh_volume`,
  `cad_cadquery.step_volumes`, `torch_backend.numpy_to_state_dict`, `suite.bundled_evidence_available`.

### Added

- Release workflow: after CI succeeds on `main`, a version that has a changelog section and no tag is tagged
  and published as a GitHub Release with that section as notes.

### Unchanged on purpose

- The `aipe_magnetics` import name remains a deprecation shim and will be removed in 0.6, one minor release later than 0.3.0 announced, so that
  AIPE-Workflows can move to `aipe_magnetics_design.api` first.


## 0.3.0 — 2026-11-27

First tagged release, published from `AIPE-Labs/AIPE-Magnetics-Design`.

### Release preparation

- **Licence: MIT** (`LICENSE`), declared in `pyproject.toml`, `aipe.yaml` and both plugin manifests; it was
  `NOASSERTION` before. `LICENSING.md` rewritten with a corrected third-party table.
- Repository address is `AIPE-Labs`. Install commands and CI use the tagged Database release `v0.3.0`.
- The pinned AIPE-Core schemas and the AIPE-Registry manifest schema are the `v0.1.0` release files (their `$id`
  now names `AIPE-Labs`). CI runs the released Core and Registry validators against this repository.
- **Changed behaviour:** a result that carries an `out_of_domain` warning (a model evaluated outside the validity
  window of its parameter set under `policy="warn"`) reports verification `out_of_range` with
  `in_verified_range: false`. It used to report `verified`.
- **Changed behaviour:** `measurement_requests` reports `L0` (no evidence record exists) instead of a hard-coded
  `L1 verified`.
- The magnetic engineering state schema `$id` is
  `https://raw.githubusercontent.com/AIPE-Labs/AIPE-Magnetics-Design/v0.3.0/schemas/state/v0.3.0/...`
  (it named the Database repository).
- Bundled verification evidence regenerated in this repository (58 checks, all passing).
- Tests: the HDF5 import-to-design path runs on a generated file; the tests on the executed converter file read
  `AIPE_DAB_WAVEFORM_FILE`; a smoke test runs the experimental FEA / thermal / CAD workflow.
- Documentation corrected where it described the pre-split repository; `docs/review-v0.3.0.md` records the
  pre-release review and what is left open.
- The `aipe_magnetics` import name remains a deprecation shim and will be removed in 0.5. Import
  `aipe_magnetics_design.api`.

### Repository separation

Repository separation: AIPE-Magnetics-Design is the engineering half of the former single
`aipe-magnetics` 0.2.0 package (AIPE-Magnetics-Database repository).

- New distribution `aipe-magnetics-design`, import package `aipe_magnetics_design`; it depends on
  `aipe-magnetics-database>=0.3,<0.4` and reads every material, core and measurement record through
  `aipe_magnetics_design.data_access`. No magnetic data are stored here.
- Migrated unchanged in behaviour: models (Steinmetz, iGSE, Bertotti, Jiles-Atherton, ODE, data-driven),
  engineering calculations, inductor / transformer / waveform-informed design, geometry, simulation,
  optimisation, visualisation, workflows (10 kW DAB demo), verification registry, AIPE-Core / Registry
  integrations, typed API, CLI, MCP server and Codex / Claude Code plugins.
- Moved from the v0.2 database layer because they predict loss: `LossEvaluator` / `FluxShape`
  (`engineering.loss_evaluator`) and `estimate_material_loss` (`engineering.material_loss`); MagNet-Hub
  model inference (`models.datadriven.magnethub_backend.run_magnethub_model`).
- CLI `aipe-magnetics-design` (the v0.2 name `aipe-magnetics` is kept as an alias), MCP server
  `aipe-magnetics-design-mcp`, plugin name `aipe-magnetics-design`.
- Compatibility: the `aipe_magnetics` import name is provided as a deprecation shim that maps v0.2 module
  paths onto the two new packages (docs/migration-v0.3.md).

## 0.3.0, continued: changes developed on branch `feat/dab-10kw-workflow` after 0.2.0

Written before the repository split, so module paths below still say `aipe_magnetics`; everything listed here is
part of 0.3.0.

### Added
- **Waveform import** (`aipe_magnetics.engineering.waveform_import`): sampled converter waveforms from the AIPE DAB
  HDF5 layout (`/time`, `/channels/<name>` with `unit` / `description` / `sign_convention` attributes, JSON
  `metadata`; optional `h5py`), CSV (explicit units, strict numerals) and JSON documents; window selection, period
  detection (unbiased autocorrelation + zero-crossing refinement, checked against a frequency hint), extraction of the
  last complete period with explicit closure residual and steady-state metrics, exact piecewise-linear waveforms
  (`PiecewiseLinear`), flux linkage by trapezoidal integration of a voltage (drift removed), flux-density waveforms.
- **Waveform-informed DAB transformer design** - public capability `design_transformer_from_waveforms`
  (`WaveformInformedTransformerRequest`, CLI `design waveform-transformer`, MCP tool): actual primary / secondary
  currents and the transformer voltage (or SPS parameters synthesised with `design/transformers/dab.py`) -> exact RMS
  and Fourier harmonics, flux from the voltage integral, iGSE core loss on that flux at the design temperature
  (temperature interpolation / flagged extrapolation), per-layer harmonic Dowell copper loss for litz (strand
  sub-layers) and foil with the MMF profile of the arrangement, 1-D leakage inductance and the external inductance
  still required (`L_total - L_leak`), magnetising inductance (reluctance model with a stated residual gap and the
  datasheet AL where recorded), window fill, current density, thermal network (E cores, electrothermal) or lumped
  surface estimate; ranked integer-turn candidates with explicit violations, comparison with the square-current
  approximation (same geometry with `P / V` RMS and Dowell at the fundamental, actual RMS at the fundamental, and the
  public `design_transformer`), material comparison for the excitation (missing data listed), optional AIPE-Core
  Engineering State export whose analytical evidence derives from the waveform source evidence (path + SHA-256;
  evidence kinds stay assumption / analytical / source).
- **Measurement requests** - public capability `measurement_requests` (`MeasurementRequestSpec`, CLI
  `measurement-requests`, MCP tool): per material the coverage of B-H data, core loss vs f/B/T, DC bias, saturation vs
  temperature, complex permeability, winding AC resistance and thermal conductivity, and one structured request per
  gap with test conditions and priority (schema `aipe.magnetics.measurement-request/0.3`).
- Packaged MES 0.3.0 JSON Schema (`src/aipe_magnetics/schemas/state/v0.3.0/magnetic-engineering-state.schema.json`,
  mirrored under `schemas/state/v0.3.0/`), which `state/schema.py` already referenced.
- Optional-dependency extras `viz` (matplotlib), `mesh` (gmsh), `cad` (cadquery) named by the v0.3 install hints.
- Tests for the v0.3 `design/transformers/dab.py` path (SPS power / inductance / phase-shift relations, exact
  piecewise-linear current against the executed ngspice metrics), the waveform import, the waveform-informed design
  (synthetic sources and, when present, the executed DAB waveform file), the measurement requests, the loss-evaluator
  range check, the packaged state schema, the workflow verification record and the new CLI commands.
- `aipe.yaml`: capabilities `magnetics-waveform-informed-transformer-design`, `magnetics-measurement-requests`,
  inputs / outputs for converter waveforms and measurement requests, optional extras, model maturity entries.

### Fixed
- `database/loss.py`: the flux-density range check tested the lower bound with the two-sided `_covers`, so a value
  above the fitted range also produced the "below the fitted range" message and a value below produced "exceeds";
  upper and lower bounds are now checked separately (array inputs report the smallest non-zero element).
- `workflows/dab_transformer.py`: `WorkflowOptions.created_at` no longer defaults to a literal date; the caller must
  pass the run timestamp. The verification record is built from what was executed (`build_verification_record`):
  the software/schema level is `passed` only after the state validated in that run, the numerical level is at most
  `partial` because the workflow's energy-balance / convergence / mesh checks are self-consistency checks, and the
  reference to a non-existent `docs/release-verification-v0.3.0.md` is gone.
- `integrations/aipe_core/bridge.py`: a design result of any `design_transformer*` capability is exported as a
  transformer (previously only an exact `design_transformer` suffix).

### Known limitations of the new capability
- No evidence record exists yet in the bundled registry for `aipe.magnetics.design_transformer_from_waveforms`;
  its results therefore report `L0 unverified` for the sizing relations (the iGSE loss model keeps its own L2
  status in `data.loss_model_verification`). Adding `@check` evidence changes the bundle fingerprint and needs the
  maintainer's `verify --update-bundled` release step.
- Catalogue materials other than N87 carry loss parameter sets up to 90 degC only; at a 100 degC design temperature
  their losses are extrapolated from the 90 degC set and flagged. Only N87, 3C90 and 3C94 have saturation data; the
  other grades are listed as not evaluable with the missing data named, and the measurement requests ask for it.

## 0.2.0 — AIPE Magnetics v0.2 (unified magnetic engineering & standalone expert plugin)

Branch `feature/aipe-magnetics-v0.2`. The v0.1 files, commands and tests are preserved unchanged.

### Added
- **Python package `aipe-magnetics`** (`src/aipe_magnetics`, Python ≥ 3.10, `pyproject.toml`) with
  five functional modules (`data`, `models`, `engineering`, `verification`, `integrations`) and thin
  interaction layers (`api`, `cli`, `mcp`). All mathematics is callable without a language model.
- **Magnetic Data Schema v0.2** (`aipe_magnetics.data.records`, generated JSON Schema 2020-12 in
  `src/aipe_magnetics/schemas/v0.2` mirrored to `schemas/v0.2`): manufacturers, materials with
  datasheet parameters and Steinmetz parameter sets, core families/geometries, winding geometry,
  components, operating conditions, excitation waveforms, measurements, B-H loops, core-loss tables,
  HDF5 waveform datasets, datasets, model metadata; explicit SI with original units, checksums,
  provenance, quality, uncertainty (never fabricated), licence per record and evidence item.
- **v0.1 → v0.2 migration** (`aipe-magnetics schema migrate`), strict validation of both versions.
- **HDF5 waveform store** (`aipe.magnetics.waveforms/0.2` layout) with per-array units, sampling,
  timebase, sign convention, NaN missing values and SHA-256 checksums.
- **Bundled catalogue** generated by `tools/build_catalog.py` with full provenance: TDK N87 datasheet
  parameters (June 2025 datasheet), ten MnZn ferrites with temperature-specific Steinmetz sets fitted
  reproducibly from the Princeton MagNet scalar databases (MIT), Mühlethaler 2012 N87 parameters,
  five TDK core geometries (E 65/32/27, E 70/33/32, ETD 59/31/22, PM 87/70, UU 93/152/30).
- **Source adapters** for Princeton MagNet, MagNet Challenge 2, Paderborn materialdatabase and
  mag-net-hub (discovery, metadata, extraction, normalisation, integrity, attribution, pinned
  versions, licence checks, caching, explicit errors); no third-party data redistributed.
- **Model framework**: Magnetic Model Contract (identity, validity domain, domain policy),
  classical Steinmetz, iGSE (analytic PWL and sampled waveforms, minor-loop detection), Bertotti
  loss separation, Jiles-Atherton hysteresis on a reusable ODE framework (state, excitation, solver
  configuration, convergence study, periodic steady state, energy accounting), data-driven adapter
  (architecture / weights / inference configuration separation; numpy ANN + LSTM, Neural ODE,
  optional torch and mag-net-hub backends, verified synthetic reference ANN).
- **Engineering engine**: material lookup/comparison, flux density, core-loss estimation,
  inductor and transformer sizing (every catalogue core offered in the material evaluated and the
  feasible, completely evaluated candidates ranked by total estimated loss), saturation screening,
  Dowell winding resistance and copper loss, operating-point validation, Markdown/JSON reports.
- **Verification framework**: evidence per capability and operating range at levels L1/L2/L3,
  check suite with machine- and human-readable reports, release evidence file consulted by every
  API result (`verified` / `partially_verified` / `out_of_range` / `unverified`; `L0 unverified` with an
  explicit statement while the file has not been recorded by the release step).
- **Stable API and CLI** (`aipe_magnetics.api`, `aipe-magnetics`), typed requests and result
  envelopes (`aipe.magnetics.result/0.2`).
- **Local stdio MCP server** (`aipe-magnetics-mcp`, mcp SDK 2.x): read-only by default, gated and
  path-confined report writing, no keys, no cloud, no shell execution.
- **Codex and Claude Code plugins** sharing five skills and one `.mcp.json`; marketplaces at the
  repository root (`.agents/plugins/marketplace.json`, `.claude-plugin/marketplace.json`).
- **AIPE-Core round-trip adapter** (export → offline contract validation → import) with pinned
  Core/Registry schemas; `aipe.yaml` updated to v0.2 capabilities (`integration: native`).
- **10 kW / 100 kHz DAB transformer demonstration** (`aipe-magnetics demo dab-10kw`).
- **CI** workflow (Linux/Windows/macOS × Python 3.10/3.12), clean-environment wheel install test,
  offline check, plugin packaging checks. Its `verify --check-bundled` step passes only once the
  bundled evidence file is committed (release step); no green run is recorded in this branch state.
- Documentation: architecture, v0.1 audit, data standard, models, verification, API, MCP,
  plugins (install/uninstall/troubleshooting), sources and licensing, Core integration, demo.

### Fixed during the pre-release review
- Catalogue: `core.tdk-e70-33-32` mean turn length corrected from 230.5 mm (two-core-set former) to
  209 mm (B66372B1000T001, one core set, AR 15.8 uOhm) per the TDK datasheet coil-former table p.4; AR
  values recorded for every coil former; UU 93/152/30 window height stored as the drawn single-U 48 mm
  with the derived 96 mm marked as derived; Muhlethaler 2012 N87 set validity reduced to the Table I
  fit span (20-50 kHz); unsupported `power` tags and E/U-family standards removed.
- `design_transformer` / `design_inductor`: candidates whose copper loss or window fill cannot be
  evaluated are reported as not feasible (`evaluation: incomplete`) instead of being ranked on core
  loss alone; a winding the Dowell model cannot evaluate or a foil wider than the window makes the
  candidate infeasible; the selected candidate's warnings, Curie/frequency-range/loss-parameter
  checks, a `zero_dc_bias` and (for trapezoidal voltage) a `trapezoidal_voltage_as_square` assumption
  reach the top level; several secondaries share the throughput power (equal split or `power_share`);
  user-supplied currents are labelled `specified`; the no-feasible-candidate error names the reasons.
- `design_inductor`: `ripple_duty` (default 0.5) controls the triangular ripple waveform used by iGSE
  and is recorded as an assumption; a ripple larger than 2 x the peak current is rejected.
- Dowell porosity for round wire uses the equivalent square-conductor width (eta = h / pitch);
  conductor temperatures outside the stated validity of the linear resistivity model are flagged.
- `compare_materials` derives its verification block from the evidence registry (per material in
  `data.comparison[].loss_verification`) instead of asserting L2.
- Bertotti with user coefficients works (`model_parameters` k_h, beta_h, k_c, k_e).
- `validate_design` reports `data.passed = null` (inconclusive) when a required check could not be
  evaluated; the Curie check repeats the record note about the datasheet bound.
- Evidence registry: a condition that is not supplied no longer counts as out of range
  (`in_verified_range: null` with the unchecked dimension named); the missing bundled evidence file is
  named in every status, in `aipe-magnetics info` and in `verification_status()`; `--update-bundled`
  re-runs the suite until the bundle is stable and omits wall-clock durations.
- MCP server: unknown or misspelled tool arguments are refused instead of silently dropped;
  `evaluate_hysteresis` defaults match the API (`periods=10`, `steady_state_tol` exposed); write
  authorisation requires an output directory at construction; `AIPE_MAGNETICS_MCP_ALLOW_WRITE` is parsed
  explicitly; an existing destination is `destination_exists`, not `authorization_required`.
- CLI: `--flux-fraction 0` reaches validation (rejected explicitly); `--duty-rise` alone derives the
  symmetric trapezoid; malformed `--param`, missing files and non-envelope inputs give one
  `ERROR <code>: <message>` line (exit 1); `report` accepts single envelopes, JSON reports and the demo
  `steps[]` output; `mcp serve --allow-write` requires `--output-dir`.
- Typed inputs: numeric strings and booleans are rejected for quantities, integers and floats; an
  `unknown` uncertainty carries no numbers; the trapezoid constraint `2*(duty_rise + duty_flat) == 1`
  is enforced at validation (`duty_flat` derived when omitted); `flux_density_peak` must be positive;
  sampled waveforms declare `endpoint_included`.
- Reports render material comparisons and validation check verdicts, print quantified uncertainties,
  escape table pipes and no longer truncate candidate notes.
- Documentation, manifest, skills and CI wording no longer claim area-product screening, an executed
  ecosystem release run, host-validation runs, a reviewer-run torch test or committed release
  evidence; the state of the bundled evidence file is stated wherever verification is mentioned.

### Known issues (maintainer)
- The bundled evidence `src/aipe_magnetics/verification/evidence/v0.2.0.json` (58 checks, all passing)
  and its Markdown twin `docs/verification-report-v0.2.0.md` were produced by the release run on
  2026-10-19 (`verify --update-bundled`); re-run the release step after changing any check, otherwise
  `verify --check-bundled` and CI fail.
- Verification evidence is L1/L2 only (software, numerical and physical consistency); no L3
  experimental validation is bundled. Linux/macOS CI legs are defined but had not run at release time.
- `.github/workflows/validate.yml` runs its original `python -m unittest discover -s tests -v`
  unchanged: the pytest-only suites live in sub-directories without package markers (and the release
  tests in `tests/release/`), so unittest discovery still finds exactly the 17 v0.1 tests.

### Changed
- `aipe.yaml`: `name` AIPE Magnetics, `type: tool`, capabilities and tools extended, `aipe.core`
  dependency optional, `extensions["aipe.magnetics"]` added; manifest `schema_version` stays 0.1.0.
- `LICENSING.md` extended with the third-party component table; repository licence stays
  `NOASSERTION`.

### Unchanged (preserved)
- `schemas/magnetic-record.schema.json` (v0.1.0), `scripts/validate.py`, `importers/json_record.py`,
  `tests/test_records.py`, `examples/synthetic-transformer.json`, `.github/workflows/validate.yml`.

## 0.1.0 — proposed scaffold

- Establish canonical AIPE Magnetics Database identity and Registry manifest.
- Define strict SI magnetic record kinds with source/evidence metadata.
- Add offline validation, conservative JSON import and negative tests.
- Document Core mappings and raw/canonical/derived provenance boundaries.
- Add one synthetic identity-only example, with no fabricated real data.
