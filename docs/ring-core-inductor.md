# Ring-core inductor from a magnetic slot (powder cores)

A single-winding magnetic slot is designed as an inductor without a discrete gap on a ring core. It is reached
through `api.design_magnetic_slot` (see `docs/magnetic-slot.md`); the function itself is
`aipe_magnetics_design.design.inductors.ring_core.design_ring_core_inductor(RingCoreInductorRequest)`, which also
accepts a DC current with a triangular ripple instead of a stress record.

## Input

- The stress of the slot: an AIPE-Core Component Stress inductor slot (winding current over one period and the
  inductance of the slot, used as given), a Component Stress Set (several operating points), or a DC current with
  a triangular ripple.
- One material of the Database design view that stores a B-H curve and a published loss model (140 powder
  materials store both).
- Ring-core shapes of the design view (1,292), or a list.

## Method

| Step | What is done |
| --- | --- |
| Field and flux | `H(t) = N i(t) / le`; `B(t)` from the stored B-H curve, linearly interpolated, odd in H. Never extrapolated. |
| Turns | smallest N with `N Ae (B_max - B_min) / (i_max - i_min)` at least the required inductance |
| Bias | differential permeability at the peak current, relative to the low-field value of the same curve, must stay above `permeability_retained_min` (default 0.5). The DC bias is part of `H(t)`; there is no separate check against one Bsat value. |
| Core loss | published model at the amplitude `(B_max - B_min) / 2` with the shape of `B(t)` |
| Winding | round wire or litz sized from the RMS current; layout of `geometry/toroid_winding.py` (touching turns in the bore, open bore of half the inner diameter kept) |
| Copper loss | DC resistance times, per current harmonic, the skin-effect factor of one isolated round conductor (exact Bessel form) |
| Temperature | one lumped surface value from the outer surface of the wound ring |

The result reports three inductances (over the current swing, at low field, small-signal at the peak current),
because a powder core has no single inductance.

## Example: the series inductor of the 10 kW DAB (Core example `dab-10kw/component-stress`)

35 uH, 100 kHz, +/-14.3 A trapezoidal current, 100 degC, litz 436 x 0.1 mm, forced cooling 40 W/m2/K at 40 degC.

| Material | Selected | Turns | AC flux amplitude | Core loss | Copper loss | Surface |
| --- | --- | --- | --- | --- | --- | --- |
| Magnetics Kool Mu 26 | T 58/26/24 | 19 | 0.072 T | 25.4 W | 2.0 W | 90 degC |
| Magnetics MPP 26 | T 63/31/51 | 14 | 0.045 T | 25.4 W | 2.4 W | 72 degC |
| Magnetics Kool Mu 60 | T 100/55/20 | 16 | 0.073 T | 76.8 W | 1.8 W | 114 degC |

Reading: the core loss is almost the same on every core of one material. With a loss exponent of B close to 2, the
core loss of an ungapped core is proportional to `mu L I^2` and does not depend on the core size; only the
temperature does. An ungapped powder ring is therefore a poor choice for this slot (25 W for a 35 uH inductor
carrying a full AC current at 100 kHz), which the design shows rather than hides. The rows are three separate
designs; they are not a ranking of the materials.

The core-loss value was cross-checked by an independent numerical iGSE integration of the same waveform
(580.285 kW/m3 both ways at 0.072 T; 2.79 times the sinusoidal value because of the steep current edges).

## What is not validated

- Results read `L1 partially_verified (L1: software correctness only)`: the checks cover dispatch, rejection of
  invalid input and determinism. No loss, temperature or inductance figure has been compared with an independent
  reference, and this design has no field check.
- The loss models are manufacturer curve fits: "published by the source; not re-fitted or verified by AIPE;
  equation form and units not confirmed against a manufacturer document". Supporting evidence for the units of the
  `magnetics` form, short of a document: converting the stored `a` back with `a = a_SI / (1000 * 1000^-c)` gives
  values with two decimals (32.22, 72.15, 73.92, 436.16 for Kool Mu 26, MPP 60, High Flux 60, XFlux 60), as a
  catalogue in mW/cm3, T and kHz would print them. No such evidence exists for the other three forms.
- The loss fits do not depend on DC bias. A DC flux offset is reported and not accounted for.
- No proximity effect: the AC copper loss is a lower bound, more so for more than one layer.
- The B-H curve is stored at one temperature (25 degC) and used at the design temperature without correction.
  For 121 of 140 powder materials its low-field permeability is within 15 % of the catalogue initial
  permeability; for Micrometals iron-powder mixes it is up to 2.9 times higher (their permeability rises with
  flux density), so "low field" there is not the initial permeability.
- The manufacturing tolerance of the permeability is not stored; inductances are nominal.
- Ring-core effective parameters come from the nominal dimensions (closed form, checked on one published ring);
  coating and edge radii are ignored, and the winding is laid on the stored dimensions unless `core_coating` is given.
- The winding layout places one winding in full layers; it is not checked against a wound part.
- No design has been built or measured.
