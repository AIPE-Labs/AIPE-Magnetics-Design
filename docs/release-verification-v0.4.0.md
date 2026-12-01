# Release verification record - AIPE Magnetics Design 0.4.0

Run on 2026-12-01 on the release branch. Host: Linux x86-64, Python 3.13.18.
Dependencies at tagged releases: `aipe-magnetics-database` v0.3.0, `aipe-core` v0.2.0; AIPE-Registry v0.1.0
checked out for its validator. This record lists what was **actually executed**.

0.4.0 is a structure release: the private Core and Registry copies are gone, the in-package workflow became an
example, dead code was removed. The record for 0.3.0 is in the Git history at tag `v0.3.0`.

## Executed

| Command | Result |
| --- | --- |
| `python -m pytest -q` | **690 passed, 3 skipped** with `AIPE_ECOSYSTEM_CHECKOUTS` set. Skips: executed converter waveform file not supplied (2), `magnethub` not installed (1). 70 tests fewer than 0.3.0: the tests of the removed Registry copy and of the vendored Core files. |
| `python -m pytest -q -m external tests/release` | **1 passed**: AIPE-Registry's `scripts/validate.py` (v0.1.0) accepts `aipe.yaml` together with the Core v0.2.0 and Database v0.3.0 manifests; one `duplicate_capability` warning (`magnetics-agent-plugin`, also declared by the Database). |
| `aipe-magnetics-design verify --update-bundled`, then `--check-bundled` | **56 checks, 56 passed**; `bundled evidence matches this run`. The 54 checks that also existed in 0.3.0 pass as before; the two Registry checks were removed with the code they tested. |
| `aipe-magnetics-design demo dab-10kw` | E 65/32/27, **21 : 10 turns, core 21.54 W + copper 17.68 W = 39.22 W**: identical to 0.3.0 |
| `python examples/database_to_design.py` | unchanged (77,304.6 W/m^3 at 100 kHz / 100 mT) |
| `tests/test_example_fea_workflow.py` | the example `examples/fea_workflow/dab_transformer_workflow.py` runs end to end and selects E 65/32/27 as before |
| `python -m aipe_magnetics_design.mcp.server --self-test` | 13 tools listed |
| `python tools/sync_plugin_skills.py --check` | skills in sync |
| `python tools/release_notes.py notes.md` | prints `0.4.0` and extracts the changelog section |

## Not executed

- The release workflow itself: it can only run on `main` after the merge. Whether the tag appeared is checked
  after the merge and reported.
- `claude plugin validate` and a Codex plugin installation (host CLIs not available).
- The two tests on the executed ngspice converter waveform file (the file is not in this repository).
- Real `magnethub` / `torch` inference, `gmsh` meshing, `cadquery` export, `matplotlib` plots.
- No hardware was built or measured.
