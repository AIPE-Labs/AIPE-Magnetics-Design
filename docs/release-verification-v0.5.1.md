# Release verification record - AIPE Magnetics Design 0.5.1

Run on 2026-12-02 on the release branch. Host: Linux x86-64, Python 3.13.18. Dependencies at tagged releases:
`aipe-magnetics-database` v0.4.0, `aipe-core` v0.2.1; AIPE-Registry v0.2.1 checked out for its validator.
This record lists what was **actually executed**. 0.5.1 moves the Core and Registry pins and removes copied test
fixtures; the record of what the design-view search was and was not validated on is unchanged from 0.5.0
(docs/design-view.md).

## Executed

| Command | Result |
| --- | --- |
| `python -m pytest -q` | **717 passed, 3 skipped with `AIPE_ECOSYSTEM_CHECKOUTS` set** |
| `python -m pytest -q -m external tests/release` | AIPE-Registry's validator (v0.2.1) accepts `aipe.yaml`, which now declares Core `0.2.x`, together with the Core v0.2.1 and Database v0.4.0 manifests: no diagnostics |
| `tests/engineering/test_component_stress_input.py` | passes on the example documents shipped in `aipe-core` 0.2.1 (same results as with the copies) |
| `aipe-magnetics-design verify --update-bundled`, then `--check-bundled` | **56 checks, 56 passed**; `bundled evidence matches this run` |
| `aipe-magnetics-design demo dab-10kw` | E 65/32/27, 21 : 10 turns, 39.22 W: unchanged |

## Not executed

- As for 0.5.0: plugin host validation, the executed ngspice waveform file, optional tools, hardware.
