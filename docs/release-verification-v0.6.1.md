# Release verification record - AIPE Magnetics Design 0.6.1

Run on 2026-12-04 on the release branch. Host: Linux x86-64, Python 3.13.18. Dependencies from PyPI:
`aipe-magnetics-database` 0.4.1, `aipe-core` 0.2.2; AIPE-Registry v0.2.1 checked out for its validator.
This record lists what was **actually executed**.

0.6.1 changes no engineering number. It adds the CLI command `design slot`, the skill `magnetic-slot-design`,
L1 evidence records for the slot entry and the two inductor designs, the *not run* status of `verify`, and the
installation of both AIPE dependencies from PyPI.

## Executed

| Command | Result |
| --- | --- |
| `python -m pytest -q` with `AIPE_ECOSYSTEM_CHECKOUTS` set | **765 passed, 3 skipped** |
| `python -m pytest -q -m external tests/release` | AIPE-Registry's validator (v0.2.1) accepts `aipe.yaml`, which now claims L1 for `aipe.magnetics.design_magnetic_slot`; the claim is backed by the bundled evidence (release test) |
| `aipe-magnetics-design verify --update-bundled`, then `--check-bundled --require-all` | **60 passed, 0 failed, 0 not run of 60 checks**; `bundled evidence matches this run`. The 56 earlier records are unchanged; 4 new L1 records |
| bare install of this branch in a clean virtual environment, no `h5py` | `verify --check-bundled`: 58 passed, 0 failed, 2 not run of 60 checks, exit 0; `--require-all` exits 1; `--update-bundled` refuses |
| clean virtual environment, one command: `pip install "aipe-magnetics-design @ git+https://github.com/AIPE-Labs/AIPE-Magnetics-Design@v0.6.0"` | installs `aipe-core 0.2.2` and `aipe-magnetics-database 0.4.1` from PyPI; `design_magnetic_slot` runs; `demo dab-10kw` 39.22 W |
| `aipe-magnetics-design design slot` on the AIPE-Core DAB example | transformer slot: ok; series-inductor slot as `gapped_ferrite` (3C94, E 70/33/32): 13.2 W field total; without `--construction`: rejected with the reason |
| `aipe-magnetics-design demo dab-10kw` | E 65/32/27, 21 : 10 turns, 39.22 W: unchanged |

## What the new evidence does and does not say

- The four new records are L1: dispatch, rejection of invalid input, determinism. They are software checks.
- **No loss, temperature, gap or inductance figure of the inductor designs has been compared with an independent
  reference.** No L2 or L3 record exists for them. Their results say so inside the verification statement and in
  the limitation `no_independent_reference`; the gapped design repeats the internal field-check finding
  (analytical copper loss 8 to 16 times too low on three examples).
- The status type comes from the Database package and has no field for the scope of a level, so the scope is
  carried in the statement text.

## Not executed, not verified

- As for 0.6.0: no manufacturer document for the powder loss fits; no 3-D solution, measurement or published
  worked example for any inductor design; plugin host validation; the executed ngspice waveform file; optional
  tools; hardware.
- The one-command install was run for the tag v0.6.0, not for v0.6.1, which does not exist until this is merged.
