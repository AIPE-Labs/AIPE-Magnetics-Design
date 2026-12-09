# Gapped ferrite inductor from a magnetic slot

A single-winding magnetic slot can be designed as a gapped ferrite inductor on an E or ETD core pair:
`api.design_magnetic_slot(..., inductor={"construction": "gapped_ferrite", "materials": [...]})`, or directly
`aipe_magnetics_design.design.inductors.gapped_ferrite.design_gapped_ferrite_inductor(GappedFerriteInductorRequest)`.
Data come from the Database design view (Bsat, initial permeability, published loss model, core dimensions).

## Method

Two passes. The analytical pass covers every material / core pair; the field pass decides the turns and the
ranking of a bounded number of them.

| Step | What is done |
| --- | --- |
| Turns, lower limit | `N_min = ceil(L I_pk / (B_allow Ae_min))`; `B_allow` from the flux-limit policy (default 70 % of Bsat at the design temperature), `Ae_min` the smallest effective area over the dimension tolerances |
| Air gap | one gap in the centre leg; `L = mu_0 N^2 Ae F / (lg + le / mu_i)` with McLyman's fringing factor `F = 1 + (lg / sqrt(Ae)) ln(2 G / lg)`, `G` the window height; solved for `lg` |
| Flux | `B(t) = L i(t) / (N Ae)` |
| Core loss (analytical) | published model at `(B_max - B_min) / 2` with the shape of `i(t)` (iGSE for a non-sinusoidal shape) |
| Winding | round wire or litz sized from the RMS current; must fit 80 % of the usable window of a generic coil former, square packing |
| Copper loss (analytical) | DC resistance times, per harmonic, the skin-effect factor of one isolated round conductor. **It does not contain the loss the fringing field of the gap induces in the winding** |
| Analytical pass | per pair, the turn count with the lowest analytical loss inside the gap guard; gives the pool for the field pass and nothing else when the field pass runs |
| **Field pass** (`field_check`, default on) | for up to `field_candidates` (default 8) pairs, spread over the analytical loss-against-size list from the smallest to the largest core: the design is built as the parametric E-core model from the same design-view dimensions and solved with the package's 2-D solvers at up to `field_turn_evaluations` (6) turn counts over the allowed range, then at the neighbours of the best until it has both. **The turn count with the lowest field total is kept and the candidates are ranked by it** |
| Inductance | a turn count is accepted only if the inductance from the field energy is within `inductance_field_tolerance` (15 %) of the required value; the gap itself is not corrected with the field solution |
| Temperature | one lumped surface value from the outline box of the core pair, with the field total when the field pass ran. A design above the limit with the field loss is rejected, also when its analytical figure passes |

Cost of the field pass on the example below: 46 field solutions for 8 candidates in about 12 s (about 0.25 s each).
The analytical figures (`copper_loss`, `total_loss`) stay in the result next to the field figures
(`winding_loss_field`, `total_loss_field`, `inductance_field`, `data.field_check`, `field_turn_scan` per candidate).

### The gap guard

`max_gap_over_window_height` (default 0.1) bounds the gap that is evaluated at all. With the field pass it is a
guard on the scans, not a design rule: the turn count is decided by the field loss inside it, and a selection that
sits on the guard is reported (`turns_on_gap_guard`). On the example it does not bind: with the guard at 0.2 or
0.3 the same turn count is selected. Without the field pass (`field_check=False`) the turn count is chosen by the
analytical loss, which falls all the way to the guard because it omits the fringing loss; the result then warns
`analytical_turn_choice`.

### Winding position and strand

- `winding_to_leg_spacing` (default 1.6 mm, the generic coil former): distance from the centre leg to the first
  layer in the field model. The winding is one block of full layers centred on the gap, so at 1.6 mm it sits in the
  strongest part of the fringing field. A thicker former or a spacer under the winding is the remedy that is
  modelled. The other usual remedy, a winding split into two sections with a void opposite the gap, is not: it
  needs a layout with an axial keep-out zone, which the parametric model does not have. Distributed gaps are not
  modelled either.
- Strand diameter: the default litz strand is 0.1 mm. The result also gives the field figures of the selected
  design with a strand no thicker than the skin depth at the highest harmonic whose amplitude is at least 5 % of
  the fundamental (`data.field_check.strand_choice`), with the same copper area, so that the share of the strand
  choice in the winding loss can be read off.

### Ranking and size

Candidates are ranked by loss, which favours large cores. `data.loss_against_size` lists the designs that no
other listed design beats in both core volume and loss, smallest first; it is the list to choose from under a
size limit. One loss-model class is used for every material (published records by default).

## Example: the series inductor of the 10 kW DAB

Core example `dab-10kw/component-stress`, slot `magnetic.series-inductor`: 35 uH, 100 kHz, +/-14.3 A trapezoidal
current, 100 degC, litz 436 x 0.1 mm, forced cooling 40 W/m2/K at 40 degC ambient. Materials offered: N87, 3C94,
3C90; 106 E and 10 ETD shapes. `data.loss_against_size`, field figures:

| Core | Material | Turns | Core volume | Total loss (field) |
| --- | --- | --- | --- | --- |
| E 42/21/20 | 3C94 | 12 | 23 cm3 | 22.4 W |
| ETD 59/31/22 | 3C94 | 11 | 51 cm3 | 20.0 W |
| E 70/33/32 | 3C94 | 8 | 102 cm3 | 13.1 W |
| E 155/77/47 | 3C90 | 6 | 786 cm3 | 8.3 W |
| E 210/125/64 | 3C90 | 4 | 2272 cm3 | 8.1 W |

Three designs in 3C94 in detail (one core offered at a time; E 65/32/27 and ETD 59/31/22 with the manufacturer's
Ae, le and Ve since 0.7.0, which moved these figures by at most 0.1 W):

| Core | Turns: analytical choice -> field choice | Gap | Inductance, field / required | Winding loss, field (of which where the strand exceeds the skin depth) | Core loss, field | Total: analytical at these turns -> field | Surface |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ETD 44/22/15 | 17 -> rejected | | | | | | 128 degC with the field loss, limit 110 degC |
| ETD 59/31/22 | 14 -> 11 | 2.2 mm | 0.98 | 11.8 W (3.4 W) | 8.2 W | 11.9 W -> 20.0 W | 73 degC |
| E 65/32/27 | 12 -> 9 | 2.0 mm | 0.97 | 8.7 W (2.5 W) | 5.9 W | 11.1 W -> 14.6 W | 60 degC |

Effect of the winding position and of the strand on E 65/32/27, 3C94 (each row is a new turn choice):

| Spacing from the leg | Strand | Turns | Gap | Winding loss (field) | Total (field) |
| --- | --- | --- | --- | --- | --- |
| 1.6 mm (default) | 0.1 mm | 9 | 2.0 mm | 8.7 W | 14.6 W |
| 3 mm | 0.1 mm | 10 | 2.6 mm | 7.2 W | 11.3 W |
| 5 mm | 0.1 mm | 11 | 3.4 mm | 6.3 W | 9.3 W |
| 8 mm | 0.1 mm | 9 | 2.0 mm | 3.8 W | 10.0 W (turn counts above 9 are not accepted: field inductance more than 15 % high) |
| 1.6 mm | 0.071 mm | 10 | 2.6 mm | 6.2 W | 10.2 W |
| 5 mm | 0.05 mm | 12 | 4.3 mm | 3.3 W | 5.5 W (on the gap guard) |

Strand choice at fixed design (the `strand_choice` entry): the highest significant harmonic of this current is
the 9th (900 kHz, skin depth 0.079 mm), which gives a 0.071 mm strand. With it the winding loss of the selected
E 65/32/27 design falls from 8.7 W to 5.0 W and the total from 14.6 W to 10.9 W; for ETD 59/31/22 from 11.8 W to
6.6 W and 20.0 W to 14.8 W. About 40 % of the field winding loss of the default design is therefore the strand
choice; the rest is the fringing field and falls with the spacing.

## Why the field pass decides: the analytical turn choice checked

Before the field pass existed, the turn count was the one with the lowest analytical loss, which put every
example design on the gap guard. Those designs, solved with the field model (3C94, gap at 0.1 of the window height):

| Design | Inductance, field / required | Fringing factor, McLyman / field | Winding loss, analytical -> field | Total, analytical -> field |
| --- | --- | --- | --- | --- |
| ETD 44/22/15, 17 turns, 3.0 mm | 1.08 | 1.71 / 1.85 | 1.6 W -> 25.3 W | 11.0 W -> 30.8 W |
| ETD 59/31/22, 14 turns, 4.3 mm | 0.99 | 1.68 / 1.66 | 1.8 W -> 19.2 W | 7.0 W -> 22.4 W |
| E 65/32/27, 12 turns, 4.3 mm | 0.95 | 1.56 / 1.50 | 2.0 W -> 15.5 W | 6.1 W -> 17.5 W |

- The gap length from the fringing estimate is usable: McLyman's factor is within 8 % of the field value at factors
  of 1.5 to 1.9. It fails for very large gaps (E 210/125/64 at 16.8 mm: field inductance 0.63 of the required
  value), which the inductance criterion of the field pass now excludes.
- The analytical loss was about a third of the field total, because the omitted fringing loss was 8 to 16 times
  the analytical copper loss. On E 65/32/27 the field total over the turn count is 27.1 W (6 turns), 15.6 W (8),
  14.6 W (9), 15.0 W (10), 17.5 W (12): a minimum at 9 turns, where the analytical loss kept falling to 12.
- With the mesh refined by a factor 2 in every direction the winding loss changes by about 1 % and the inductance
  by 0.5 to 1 %.
- The core loss from the field is 0.5 to 0.6 of the analytical one at those large gaps. A reading, not checked
  further: part of the inductance is then flux that does not pass the core over its full depth.

## Against the powder ring on the same slot

By the best figure each construction has:

| Construction | Design | Total loss | What the figure rests on |
| --- | --- | --- | --- |
| Gapped ferrite, default layout | E 65/32/27, 3C94, 9 turns | 14.6 W | 2-D field solution |
| Gapped ferrite, winding 5 mm from the leg | E 65/32/27, 3C94, 11 turns | 9.3 W | 2-D field solution |
| Gapped ferrite, 5 mm and 0.05 mm strand | E 65/32/27, 3C94, 12 turns | 5.5 W | 2-D field solution, on the gap guard |
| Powder ring without a gap | T 58/26/24, Kool Mu 26, 19 turns | 27.4 W | analytical only: manufacturer loss fit with units not confirmed, skin-effect-only copper loss, **no field check** |

On these figures the gapped ferrite is the better construction for this slot, by a factor of about two in the
default layout. The statement is weaker than it looks: the ring's 25.4 W of core loss comes from a loss fit whose
units are confirmed only by the catalogue-number evidence in `docs/ring-core-inductor.md`, its winding loss has
no proximity term, and nothing has checked it; the ferrite figures are an order of magnitude from a 2-D model.
Neither was measured.

## What is not modelled or validated

- **Software-correctness evidence only.** Results read `L1 partially_verified (L1: software correctness only)`:
  the checks cover dispatch, rejection of invalid input and determinism. No loss, temperature or gap figure has
  been compared with an independent reference. What would change that is an independent reference for one design: a published worked example of a gapped ferrite inductor with measured or 3-D loss, or
  the same design solved in AIPE-Field-Simulation (a cross-repository step that has not been taken).
- **The field figures are an order of magnitude, not a design value.** A 2-D planar section stands for the whole
  depth and the whole turn, so the fringing at the front and back faces of the gap and the end turns are not
  resolved. Litz is a homogenised region with low-frequency strand formulas, which overestimate the proximity loss
  at harmonics where the strand is thicker than the skin depth; that part is reported separately (2.5 to 3.4 W of
  the winding loss in the table above). The core is linear. An ETD core has a round centre leg and is modelled as a
  rectangular leg of the same width and area (depth `pi F / 4`), which changes the outer legs and lengthens the
  turn by about 14 %; ETD rows are less reliable than E rows.
- The analytical figures do not contain the fringing-field winding loss or any proximity effect; they are lower
  bounds and are used only to form the pool of the field pass.
- The field pass covers a bounded pool (default 8 pairs). A pair outside the pool is not listed; a pair whose
  record lacks the dimension letters (the five curated datasheet cores) keeps its analytical figures and says so.
- The gap length rests on an empirical fringing factor, confirmed by the field inductance to within the stated
  tolerance and not corrected. It is a starting value for the bench. Gap tolerance, spacers in all three legs,
  distributed gaps and split windings are not considered.
- The core-loss fits do not depend on DC bias; an offset is reported and not accounted for.
- The inductance is taken as constant up to the allowed flux density; the fall of the permeability toward
  saturation is not modelled.
- Effective parameters are computed from dimensions and checked on three cores (`docs/design-view.md`); the coil
  former is generic.
- The published loss records are "published by the source; not re-fitted or verified by AIPE".
- The temperature is one lumped surface value; losses are evaluated at the requested temperature without iteration.
- No design has been built or measured.
