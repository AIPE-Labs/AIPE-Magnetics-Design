# Release verification record - AIPE Magnetics Design 0.8.0

Run on 2026-12-09 and 2026-12-10 on the release branch. Host: Linux x86-64, Python 3.13.18. Dependencies from
PyPI: `aipe-core` 0.2.3 and `aipe-magnetics-database` 0.5.0 and, for the lower end of the supported range, 0.4.2;
AIPE-Registry v0.3.2 (f031118) checked out for its validator. This record lists what was **actually executed**.

0.8.0 adds RM cores (effective parameters from dimensions, computed and not designed), widens the supported
Database range to `>=0.4.1,<0.6` (lower bounds of both AIPE dependencies moved to the oldest versions PyPI offers), makes the self-test write no files, and corrects two entries of the manifest
`quickstart`.

## Executed

| Command | Result |
| --- | --- |
| `python -m pytest -q` with `AIPE_ECOSYSTEM_CHECKOUTS`, Database 0.5.0 | **784 passed, 3 skipped** |
| the same with Database 0.4.2 (and the Database checkout at v0.4.2), before the test of the CI pins was added | **783 passed, 3 skipped**; the test that recomputes the reference deviations leaves the RM points out, because 0.4.2 serves no slot type |
| full suite with Database 0.4.1 and `aipe-core` 0.2.2 (the lower bounds; no ecosystem checkouts) | **783 passed, 4 skipped**; `verify --check-bundled --require-all`: 60 passed, evidence matches |
| `pip install aipe-magnetics-database==0.4.0`, `pip index versions` | 0.4.0 is not on PyPI; available: Database 0.5.0, 0.4.2, 0.4.1; Core 0.2.3, 0.2.2. The lower bounds were raised to 0.4.1 and 0.2.2 |
| `aipe-magnetics-design verify --update-bundled` (Database 0.5.0), then `--check-bundled --require-all` at 0.5.0 and at 0.4.2 | **60 passed, 0 failed, 0 not run of 60 checks**, `bundled evidence matches this run`, at both versions. 57 records are identical to 0.7.0 apart from the tool version; 3 also record a newer library or `aipe-core` version (0.2.3). No engineering number changed |
| RM cores, Database 0.5.0: every RM shape through the design view | 45 of 45 computed (slot types 1: 5, 2: 6, 3: 31, 4: 3); none refused |
| RM cores, Database 0.4.2 | refused: "RM effective parameters need the slot type of the shape ... this Database version does not serve the field ... available from aipe-magnetics-database 0.5.0" |
| PM cores at 0.4.2 and at 0.5.0 | the five PM shapes give identical values at both versions (angle 120 degrees for PM 50/39, 62/49, 74/59; 90 degrees for PM 114/93; PM 87/70 uses the stored manufacturer values) |
| AIPE-Registry validator v0.3.2 on this manifest with the AIPE-Core (v0.2.3) and Database (v0.5.0) manifests | 3 manifests, no diagnostics |
| `quickstart.install`, run as `pip install "<this branch>[mcp]"` in a fresh virtual environment | installs `aipe-core 0.2.3`, `aipe-magnetics-database 0.5.0`, `mcp 2.3.0`; no `h5py` |
| `quickstart.self_test` in an empty directory: `aipe-magnetics-design verify --check-bundled` | first line `verify: writing no files (pass --output DIR for the report files)`; 58 passed, 0 failed, 2 not run of 60 (both named, `hdf5` extra); **exit 0**; 12.7 s; the directory is still empty afterwards |
| `quickstart.first_command`: `aipe-magnetics-design demo dab-10kw` | exit 0; 39.22 W total loss: unchanged |
| `quickstart.mcp` command: `aipe-magnetics-design-mcp --self-test` | exit 0 |
| one RM core in that environment: `derived_core("RM 8/I")` | Ae 63.44 mm², le 38.25 mm, slot type 3 from the Database |
| `quickstart.plugins` (claude-code), claude CLI 2.1.340, `HOME` and `CLAUDE_CONFIG_DIR` pointing at an empty directory, on 2026-12-09 | both commands exit 0; `claude plugin list` shows version 0.7.0, enabled (the marketplace is read from the default branch, which held 0.7.0) |

## RM: what was compared and what was found

- Sixteen Ferroxcube product sheets, read by an AIPE agent session on 2026-12-09. **They await the owner's review**;
  they are used for validation only and none is written into the Database. No sheet states a slot type or a
  calculation method.
- The slot type of each shape comes from the Database (MAS `familySubtype`) and from nowhere else: thirteen of the
  sixteen reference shapes are type 3, RM6S and RM6S/I type 1, RM7/I type 2. It was not chosen by fit.
- Minimum area within 1.7 % on all sixteen. Effective length and area within 2.5 % on ten.
- **Outliers, cause not found, nothing tuned:** RM7/I effective length 6.1 % high; RM6S/I, RM5/I and RM14/I effective
  area 5.2 %, 4.4 % and 4.3 % low; RM5 with centre hole area 3.4 % low; RM4 with centre hole length 3.5 % low.
- Not compared: slot type 4 (three shapes, no reference point); a centre hole at RM 10 and larger (no sheet found).
- The slot width G is stored as a minimum only and used at that bound. Three sheets are compared with a shape of
  another name (RM6S/I with "RM 6/I", RM6S with "RM 6-S", RM12/I with "RM 12").
- RM cores are computed, not designed: no winding layout exists for them and no search offers them.

## Not executed, not verified

- The install line with the tag `v0.8.0`: the tag does not exist until this is merged. The quickstart commands are
  repeated from the tag after release.
- The plugin commands against the 0.8.0 plugin (same reason); the plugin was installed, not exercised inside a
  Claude Code session.
- The new CI job at the lowest versions has run only as far as this pull request's own run shows; before the
  merge it was run locally as recorded above.
- EP, P, EFD and EC effective parameters: not implemented.
- As before: no manufacturer document for the powder loss fits; no independent reference for any inductor design
  (L1 evidence only); the twelve reference points of 2026-12-06 also await the owner's review.
