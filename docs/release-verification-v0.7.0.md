# Release verification record - AIPE Magnetics Design 0.7.0

Run on 2026-12-08 and 2026-12-09 on the release branch. Host: Linux x86-64, Python 3.13.18. Dependencies from PyPI:
`aipe-magnetics-database` 0.4.1, `aipe-core` 0.2.2; AIPE-Registry v0.3.1 checked out for its validator.
This record lists what was **actually executed**.

0.7.0 adds effective parameters for PM, PQ, ER and EQ cores, a machine-readable accuracy statement on every
derived core, the use of manufacturer effective parameters where the Database stores them, and the manifest
blocks `quickstart` and `tasks`.

## Executed

| Command | Result |
| --- | --- |
| `python -m pytest -q` with `AIPE_ECOSYSTEM_CHECKOUTS` set | **772 passed, 3 skipped** |
| `python -m pytest -q -m external tests/release` | AIPE-Registry's validator (v0.3.1, 1ae4ab8) accepts `aipe.yaml` with `quickstart` and `tasks`, validated together with the AIPE-Core and Database manifests only (three manifests). The three `next` ids are accepted because the pinned Registry indexes them |
| `aipe-magnetics-design verify --update-bundled`, then `--check-bundled --require-all` | **60 passed, 0 failed, 0 not run of 60 checks**; `bundled evidence matches this run`. All 60 records are identical to 0.6.1 apart from version and timing fields (compared record by record) |
| `quickstart.install`, run as `pip install "<this branch>[mcp]"` in a fresh virtual environment | installs `aipe-core 0.2.2`, `aipe-magnetics-database 0.4.1`, `mcp 2.3.0` from PyPI; no `h5py` |
| `quickstart.self_test` in an empty directory: `aipe-magnetics-design verify --check-bundled` | 58 passed, 0 failed, 2 not run of 60 checks, **exit 0**, 12 s wall time (9 s in the checks). The two checks not run are named with the reason (`hdf5` extra) |
| `quickstart.first_command` in the same directory: `aipe-magnetics-design demo dab-10kw` | exit 0, 1.1 s, 39.22 W total loss: unchanged |
| `quickstart.mcp` command: `aipe-magnetics-design-mcp --self-test` | exit 0 |
| `quickstart.plugins` (claude-code), claude CLI 2.1.339 with `HOME` and `CLAUDE_CONFIG_DIR` pointing at an empty directory, empty working directory: `claude plugin marketplace add AIPE-Labs/AIPE-Magnetics-Design`, then `claude plugin install aipe-magnetics-design@aipe-magnetics-design` | both exit 0; the plugin is listed as enabled. The marketplace is read from the default branch, so this run installed the plugin as published with 0.6.1 |

## What changes in results

- Design-view results on the five cores for which the Database stores manufacturer effective parameters move by
  up to 0.2 W. The 10 kW DAB design-view search selects E 70/33/32, N87, 20 : 10 at 31.0 W, 0.2 W ahead of 3C90
  on E 65/32/27; the result reports `selection_not_resolved`. The catalogue demo (39.22 W) is unchanged.

## What the accuracy statements do and do not say

- The comparison uses twelve Ferroxcube product-sheet points transcribed by an AIPE agent session on 2026-12-06.
  **They await the owner's review** and are used for validation only; none is written into the Database.
- PM effective length is 8 to 11 % high on all five sizes. The cause was not found and nothing was tuned.
- PQ 35/35 deviates by up to 15 %; two dimensions the formula needs are not stored and are replaced by the
  reference implementation's proportions.
- PM, PQ, ER and EQ cores can be computed, not designed: no winding layout exists for them.
- The inductor designs still have L1 (software) evidence only, as in 0.6.1.

## Not executed, not verified

- The install line with the tag `v0.7.0`: the tag does not exist until this is merged. The three quickstart
  commands are repeated from the tag after release.
- The plugin was installed, not exercised inside a Claude Code session. No Codex host was available; the manifest
  declares no Codex commands.
- RM, EP, P, EFD and EC effective parameters: not implemented.
- As for 0.6.1: no manufacturer document for the powder loss fits; no 3-D solution, measurement or published
  worked example for any inductor design; the executed ngspice waveform file; optional tools; hardware.
