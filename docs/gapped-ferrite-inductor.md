# Gapped ferrite inductor from a magnetic slot

A single-winding magnetic slot can be designed as a gapped ferrite inductor on an E or ETD core pair:
`api.design_magnetic_slot(..., inductor={"construction": "gapped_ferrite", "materials": [...]})`, or directly
`aipe_magnetics_design.design.inductors.gapped_ferrite.design_gapped_ferrite_inductor(GappedFerriteInductorRequest)`.
Data come from the Database design view (Bsat, initial permeability, published loss model, core dimensions).

## Method

| Step | What is done |
| --- | --- |
| Turns, lower limit | `N_min = ceil(L I_pk / (B_allow Ae_min))`; `B_allow` from the flux-limit policy (default 70 % of Bsat at the design temperature), `Ae_min` the smallest effective area over the dimension tolerances |
| Air gap | one gap in the centre leg; `L = mu_0 N^2 Ae F / (lg + le / mu_i)` with McLyman's fringing factor `F = 1 + (lg / sqrt(Ae)) ln(2 G / lg)`, `G` the window height; solved for `lg` |
| Turns, choice | every turn count from `N_min` to the largest that fits the window is evaluated and the lowest loss kept, **within the gap limit** (below) |
| Flux | `B(t) = L i(t) / (N Ae)` |
| Core loss | published model at `(B_max - B_min) / 2` with the shape of `i(t)` (iGSE for a non-sinusoidal shape) |
| Winding | round wire or litz sized from the RMS current; must fit 80 % of the usable window of a generic coil former, square packing |
| Copper loss | DC resistance times, per harmonic, the skin-effect factor of one isolated round conductor |
| Temperature | one lumped surface value from the outline box of the core pair |

### The gap limit

The loss that the fringing field of the gap induces in the nearby turns is not modelled. Minimising the computed
loss alone therefore runs to many turns and a very large gap (12 mm on E 70/33/32 for the example below), where
the omitted loss dominates and the fringing factor is far outside its range. Turn counts whose gap exceeds
`max_gap_over_window_height` (default 0.1) are not considered. When the selected turn count sits on that limit the
result warns `turns_set_by_gap_limit`: the design is then bounded by what the model cannot judge, not by a loss
minimum.

### Ranking and size

Candidates are ranked by loss, which favours large cores. `data.loss_against_size` lists the designs that no
other design beats in both core volume and loss, smallest first; it is the list to choose from under a size
limit. One loss-model class is used for every material (published records by default), as in the transformer search.

## Example: the series inductor of the 10 kW DAB

Core example `dab-10kw/component-stress`, slot `magnetic.series-inductor`: 35 uH, 100 kHz, +/-14.3 A trapezoidal
current, 100 degC, litz 436 x 0.1 mm, forced cooling 40 W/m2/K at 40 degC ambient. Materials offered: N87, 3C94, 3C90;
106 E and 10 ETD shapes. Extract of `data.loss_against_size`:

| Core | Material | Turns | Gap | Core volume | B max | Core loss | Copper loss (lower bound) | Total | Surface |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E 42/21/9 | 3C94 | 20 | 2.9 mm | 11 cm3 | 0.226 T | 12.9 W | 1.8 W | 14.6 W | 100 degC |
| ETD 44/22/15 | 3C94 | 17 | 3.0 mm | 18 cm3 | 0.170 T | 9.4 W | 1.6 W | 11.0 W | 76 degC |
| ETD 54/28/19 | 3C94 | 15 | 3.8 mm | 36 cm3 | 0.119 T | 6.5 W | 1.8 W | 8.3 W | 57 degC |
| ETD 59/31/22 | 3C94 | 14 | 4.3 mm | 52 cm3 | 0.097 T | 5.2 W | 1.8 W | 7.0 W | 52 degC |
| E 65/32/27 | 3C94 | 12 | 4.3 mm | 79 cm3 | 0.078 T | 4.1 W | 2.0 W | 6.1 W | 48 degC |
| E 70/33/32 | 3C94 | 11 | 4.4 mm | 102 cm3 | 0.067 T | 3.4 W | 2.0 W | 5.4 W | 46 degC |
| E 210/125/64 | 3C90 | 7 | 11.5 mm | 2272 cm3 | 0.017 T | 1.4 W | 3.3 W | 4.6 W | 41 degC |

Reading: a gapped ferrite of 20 to 50 cm3 carries this slot with 7 to 11 W of computed loss, against about 27 W
for an ungapped powder ring (`docs/ring-core-inductor.md`). The lowest computed loss, 4.6 W, is on a 2.3 litre core:
ranking by loss alone is not a selection. Every design in the table has its turn count set by the gap limit.
The three ferrites are within the difference between their loss descriptions; the result warns
`selection_not_resolved`.

## What is not modelled or validated

- **Fringing-field winding loss.** The largest omission. For a single centre-leg gap of several millimetres at
  100 kHz it can exceed the DC copper loss. The copper loss given is a lower bound, and the real optimum has
  fewer turns or a distributed gap.
- Proximity effect between turns and layers (litz internal and external).
- The gap length rests on an empirical fringing factor (1.7 to 2.2 in the table: the correction is as large as
  the quantity). It is a starting value for the bench. Gap tolerance, spacers in all three legs and distributed
  gaps are not considered.
- The core-loss fits do not depend on DC bias; an offset is reported and not accounted for.
- The inductance is taken as constant up to the allowed flux density; the fall of the permeability toward
  saturation is not modelled (it enters only through `le / mu_i`).
- Effective parameters are computed from dimensions and checked on three cores (`docs/design-view.md`); the coil
  former is generic.
- The published loss records are "published by the source; not re-fitted or verified by AIPE".
- The temperature is one lumped surface value; losses are evaluated at the requested temperature without iteration.
- No evidence record exists for this capability (verification level L0) and no design has been built or measured.
