# Release verification record - AIPE Magnetics Design 0.4.1

Run on 2026-12-01 on the release branch. Host: Linux x86-64, Python 3.13.18. Dependencies at tagged releases:
`aipe-magnetics-database` v0.3.0, `aipe-core` v0.2.0; AIPE-Registry v0.1.0 checked out for its validator.
This record lists what was **actually executed**. 0.4.1 adds the Component Stress input; no existing number changes.

## Executed

| Command | Result |
| --- | --- |
| `python -m pytest -q` | **694 passed, 3 skipped with `AIPE_ECOSYSTEM_CHECKOUTS` set. Skips: executed converter waveform file not supplied (2), `magnethub` not installed (1)** |
| `tests/engineering/test_component_stress_input.py` | AIPE-Core's `examples/dab-10kw/component-stress.json` gives the same 10 candidates as the `kind="sps"` request, total loss 34.9053 W in both, every loss, flux density, leakage and temperature equal to 1e-6 relative; the exported Engineering State validates; the inverter example is read and its one-winding inductor slots are refused with the reason |
| `python -m pytest -q -m external tests/release` | 1 passed: AIPE-Registry's validator (v0.1.0) accepts `aipe.yaml` with the Core v0.2.0 and Database v0.3.0 manifests, no diagnostics |
| `aipe-magnetics-design verify --update-bundled`, then `--check-bundled` | **56 checks, 56 passed**; `bundled evidence matches this run` |
| `aipe-magnetics-design demo dab-10kw` | E 65/32/27, 21 : 10 turns, 39.22 W: unchanged |
| `python -m aipe_magnetics_design.mcp.server --self-test` | 13 tools listed |

## Not executed

- Inductor slots, Component Stress sets and the DC bias in the saturation check: not implemented, so not tested.
- `claude plugin validate` and a Codex plugin installation (host CLIs not available).
- The two tests on the executed ngspice converter waveform file (the file is not in this repository).
- Real `magnethub` / `torch` inference, `gmsh` meshing, `cadquery` export, `matplotlib` plots.
- No hardware was built or measured.
