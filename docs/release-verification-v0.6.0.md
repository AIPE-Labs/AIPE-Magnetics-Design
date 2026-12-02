# Release verification record - AIPE Magnetics Design 0.6.0

Run on 2026-12-02 on the release branch. Host: Linux x86-64, Python 3.13.18. Dependencies at tagged releases:
`aipe-magnetics-database` v0.4.0, `aipe-core` v0.2.1; AIPE-Registry v0.2.1 checked out for its validator.
This record lists what was **actually executed**.

0.6.0 adds `design_magnetic_slot`, the ring-core powder inductor, the gapped ferrite inductor and the evaluation of
manufacturer core-loss curve fits. None of the three new capabilities has an evidence record; their results report
verification level L0. The numbers of every earlier capability are unchanged.

## Executed

| Command | Result |
| --- | --- |
| `python -m pytest -q` with `AIPE_ECOSYSTEM_CHECKOUTS` set | **759 passed, 3 skipped** (the executed ngspice waveform file, twice; `magnethub` not installed) |
| `python -m pytest -q -m external tests/release` | AIPE-Registry's validator (v0.2.1) accepts `aipe.yaml` with the new capability `aipe.magnetics.design_magnetic_slot`: no diagnostics |
| `aipe-magnetics-design verify --update-bundled`, then `--check-bundled` | **56 checks, 56 passed**; `bundled evidence matches this run`. Only the version in the evidence changed |
| `aipe-magnetics-design demo dab-10kw` | E 65/32/27, 21 : 10 turns, 39.22 W: unchanged |
| design-view DAB search, all materials (script, not in the repository) | 108 materials listed (95 before: density is no longer required), 70 evaluable, same selection E 65/32/27, 3C90, 22 : 11, 31.0 W |
| `design_magnetic_slot` on `aipe-core` examples `dab-10kw/component-stress` and `component-stress-set` | transformer slot equals `design_transformer_from_waveforms` exactly; series-inductor slot as gapped ferrite and as powder ring: the tables in `docs/gapped-ferrite-inductor.md`, `docs/ring-core-inductor.md`, `docs/magnetic-slot.md` |
| independent numerical iGSE integration of the DAB inductor current | 580.285 kW/m3 at 0.072 T for Kool Mu 26, equal to the evaluator |
| all 397 manufacturer loss records at 100 kHz, 0.1 T; all 140 powder B-H tables | every record evaluates; every table reads as a monotonic curve |

## Not executed, not verified

- **No value of a manufacturer loss fit was compared with a manufacturer document.** The manufacturer sites are
  outside the network of the build environment. Results from these fits carry "equation form and units not
  confirmed against a manufacturer document".
- No inductor design (ring core or gapped) was compared with FEA, a measurement or a published worked example.
- The fringing-field winding loss of a gapped inductor and the proximity effect of both inductor designs are not
  modelled; the gap limit of 0.1 of the window height is a modelling choice without a source.
- No CLI command exists for `design_magnetic_slot`; the two plugin skills do not mention it.
- As for 0.5.0: plugin host validation, the executed ngspice waveform file, optional tools, hardware.
