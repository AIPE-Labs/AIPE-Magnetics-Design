# Release verification record - AIPE Magnetics Design 0.5.0

Run on 2026-12-01 on the release branch. Host: Linux x86-64, Python 3.13.18. Dependencies at tagged releases:
`aipe-magnetics-database` v0.4.0 (`19237e1`), `aipe-core` v0.2.0; AIPE-Registry v0.1.0 checked out for its
validator. This record lists what was **actually executed**.

0.5.0 adds the design-view search (opt-in). The default search and every existing number are unchanged.

## Executed

| Command | Result |
| --- | --- |
| `python -m pytest -q` | **717 passed, 3 skipped** with `AIPE_ECOSYSTEM_CHECKOUTS` set. Skips: executed converter waveform file not supplied (2), `magnethub` not installed (1). The design-view tests ran (none skipped). |
| `python -m pytest -q -m external tests/release` | AIPE-Registry's validator (v0.1.0) accepts `aipe.yaml` with the Core v0.2.0 and Database v0.4.0 manifests: no diagnostics |
| `aipe-magnetics-design verify --update-bundled`, then `--check-bundled` | **56 checks, 56 passed**; `bundled evidence matches this run`. The design-view search has no evidence record: its results report the sizing as `L0 unverified`. |
| `aipe-magnetics-design demo dab-10kw` | E 65/32/27, 21 : 10 turns, 39.22 W: unchanged |
| `python examples/database_to_design.py` | unchanged with Database 0.4.0 |
| 10 kW DAB, `data_source="catalogue"` (default) | E 70/33/32, N87, 20 : 10, 34.9 W: unchanged |
| 10 kW DAB, `data_source="design_view"`, N87 only, typed sets | E 70/33/32, N87, 20 : 10, 34.8 W: the computed core parameters reproduce the catalogue design to 0.3 % |
| 10 kW DAB, `data_source="design_view"`, all materials | 95 materials listed, 70 evaluable, 106 E shapes, 171 pairs offered, 141 do not fit the window, 19 evaluated in detail. Leaders: 3C90 on E 65/32/27 22 : 11 31.0 W, N87 on E 70/33/32 20 : 10 31.1 W, 3C94 on E 65/32/27 22 : 11 31.3 W; `selection_not_resolved` |
| Effective parameters against the datasheet cores (tests) | E 65/32/27, E 70/33/32 within 1 %; ETD 59/31/22 Ae 0.0 %, le +1.7 %, Ve +1.6 %; U 93/76/30 le -0.9 %, Ae +2.8 %, Ve +2.1 % |
| `python -m aipe_magnetics_design.mcp.server --self-test` | 13 tools listed |

## Not executed, not validated

- Effective parameters of every shape other than the four above (104 E, 9 ETD, 43 U shapes, all ring cores but one).
  PM, the fifth datasheet core, is not implemented.
- The published loss records themselves: they are evaluated as published and are not verified by AIPE.
- The screening band (detailed loss 1.15 to 1.64 times the estimate) is measured on the 10 kW DAB search only; the run
  checks and widens it, but no other converter has been run.
- Designs with powder, nanocrystalline, amorphous or steel materials: the Database stores no thermal conductivity for
  those classes, so their thermal step is not evaluated unless the caller supplies a value.
- `claude plugin validate` and a Codex plugin installation; the two tests on the executed ngspice waveform file;
  `magnethub` / `torch` inference, `gmsh`, `cadquery`, `matplotlib`.
- No hardware was built or measured.
