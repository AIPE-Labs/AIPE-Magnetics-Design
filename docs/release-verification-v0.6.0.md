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
| `python -m pytest -q` with `AIPE_ECOSYSTEM_CHECKOUTS` set | **761 passed, 3 skipped** (the executed ngspice waveform file, twice; `magnethub` not installed) |
| `python -m pytest -q -m external tests/release` | AIPE-Registry's validator (v0.2.1) accepts `aipe.yaml` with the new capability `aipe.magnetics.design_magnetic_slot`: no diagnostics |
| `aipe-magnetics-design verify --update-bundled`, then `--check-bundled` | **56 checks, 56 passed**; `bundled evidence matches this run`. Only the version in the evidence changed |
| `aipe-magnetics-design demo dab-10kw` | E 65/32/27, 21 : 10 turns, 39.22 W: unchanged |
| design-view DAB search, all materials (script, not in the repository) | 108 materials listed (95 before: density is no longer required), 70 evaluable, same selection E 65/32/27, 3C90, 22 : 11, 31.0 W |
| `design_magnetic_slot` on `aipe-core` examples `dab-10kw/component-stress` and `component-stress-set` | transformer slot equals `design_transformer_from_waveforms` exactly; series-inductor slot as gapped ferrite and as powder ring: the tables in `docs/gapped-ferrite-inductor.md`, `docs/ring-core-inductor.md`, `docs/magnetic-slot.md` |
| `python examples/fea_workflow/gapped_inductor_check.py` (2-D field check of ETD 44/22/15, ETD 59/31/22, E 65/32/27 in 3C94; also with mesh refinement 0.5 and gap limits 0.02 to 0.1) | inductance 1.08 / 0.99 / 0.95 of the required value; winding loss 25.3 / 19.2 / 15.5 W against 1.6 / 1.8 / 2.0 W analytical; total 30.8 / 22.4 / 17.5 W against 11.0 / 7.0 / 6.1 W; refinement changes the winding loss by about 1 %; on E 65/32/27 the field total is lowest near a gap limit of 0.05 (14.6 W), not at the default 0.1 |
| independent numerical iGSE integration of the DAB inductor current | 580.285 kW/m3 at 0.072 T for Kool Mu 26, equal to the evaluator |
| all 397 manufacturer loss records at 100 kHz, 0.1 T; all 140 powder B-H tables | every record evaluates; every table reads as a monotonic curve |

## Not executed, not verified

- **No value of a manufacturer loss fit was compared with a manufacturer document.** The manufacturer sites are
  outside the network of the build environment. Results from these fits carry "equation form and units not
  confirmed against a manufacturer document".
- The gapped ferrite designs were compared with the package's own 2-D field solution only (result above: the
  analytical loss is about a third of the field value). No inductor design was compared with a 3-D solution, a
  measurement or a published worked example; the ring-core design was compared with nothing.
- The fringing-field winding loss is not in the gapped design or its ranking (it is reported by the field check);
  proximity effect is not modelled in either inductor design. The gap limit of 0.1 of the window height is a
  modelling choice without a source, and the field check indicates it is too large for a single litz layer next
  to a centre-leg gap. It was not changed to fit one example.
- No CLI command exists for `design_magnetic_slot`; the two plugin skills do not mention it.
- As for 0.5.0: plugin host validation, the executed ngspice waveform file, optional tools, hardware.
