# Designing from the Database design view

`design_transformer_from_waveforms(data_source="design_view")` searches the materials and core shapes that the
AIPE-Magnetics-Database design view can serve (Database 0.4 and later) instead of the curated catalogue of
11 materials and 6 datasheet cores. The default is still `data_source="catalogue"`; existing requests give the
same numbers as before.

This page says what is read, what is computed here, which rules the search follows, and what is not validated.
The numbers below were produced against Database `main` before its 0.4.0 tag.

## What is read and what is computed

| Quantity | Source |
| --- | --- |
| Bsat points, initial permeability, density, Curie temperature, resistivity | stored in the Database, read through `material_view` |
| Core-loss model | the record a source published (OpenMagnetics MAS Steinmetz form), or AIPE's typed Steinmetz sets where the Database has them (10 materials) |
| Core dimensions | stored in the Database (`core_view`), nominal or as a tolerance range |
| Effective parameters Ae, le, Ve | datasheet values for the five curated cores; for every other core **computed here** from the dimensions |
| Coil former (window, mean turn length) | datasheet for the curated cores; otherwise **assumed here** |

The Database computes nothing. Code: `aipe_magnetics_design.design_view` (the seam),
`geometry/effective.py` (effective parameters), `models/empirical/published_loss.py` (published loss models).

## Loss models and their status

A published record is evaluated exactly as published: `Pv = k f^alpha Bpk^beta (ct0 - ct1 T + ct2 T^2)`, one
coefficient set per frequency range. Every evaluation carries
**"published by the source; not re-fitted or verified by AIPE"**, and the result repeats it as a warning, as a
limitation and in `data.loss_model`. What else the result states about such a model:

- The source gives a frequency range per coefficient set and nothing else. Whether a flux density or temperature
  lies inside the data the parameters were fitted to is unknown.
- For a non-sinusoidal flux, iGSE with the published `alpha`, `beta` and the temperature factor folded into `k` is
  AIPE's step, not the source's.
- Of the 95 materials with Bsat, permeability, density and a Steinmetz record: 23 records have a linear temperature
  factor (no `ct2`), 32 have none (the value is then the same at every temperature, and says so). At 100 degC,
  82 are inside their published frequency range at 100 kHz, 61 at 20 kHz, 57 at 500 kHz.

Not implemented: the manufacturer equations (`magnetics`, `micrometals`, `tdg`, `poco`, `roshen`). A material that
has only such a record is listed as not evaluable with that reason.

## Rules of the search

1. **One provenance ranks.** Candidates are ranked with one class of loss parameters for every material
   (`loss_model_preference`, default `published`, the only class that covers the field). The result names the
   class in `data.search.ranking_loss_model_class`. `typed` mixes AIPE's fits with published records and must not
   be used to rank materials against each other: in the 10 kW DAB example it makes 3C94 look 24 % better than N87
   only because the two fits come from different sources.
2. **The second description is a sensitivity.** Where a material has both classes, every candidate carries
   `core_loss_alternative_W`, and the selected design carries `data.loss_model_sensitivity`.
3. **The result says when the data do not resolve the choice.** `data.selection_resolution` compares the gap
   between the leading candidates with the difference between the two loss descriptions. When several candidates
   lie inside that difference, or their order changes under the second description, the result warns
   `selection_not_resolved` instead of presenting one winner as established.
4. **Screening.** The offered material / core pairs are ranked by an estimate (core loss at the minimum turns plus
   the DC copper loss; the bare copper must fit the window) and the best `screen_keep` (default 12) are evaluated
   in detail. The result records how many pairs were offered, dropped and kept. A pair outside the kept set was
   not evaluated in detail.
5. **Tolerance-only dimensions.** Where a shape gives a dimension as a range with no nominal, `tolerance_rule`
   (default `midpoint`) picks the value. The primary turns are sized, and saturation and the flux limit are checked,
   at the **smallest Ae** over all range-end combinations. Losses are reported at the rule value; each candidate
   also carries the core loss at the unfavourable end (smallest Ae, largest Ve).
6. **No invented thermal data.** The Database stores a core thermal conductivity for the two ferrite classes only.
   A candidate of another class has its thermal step reported as not evaluated, is listed in
   `data.candidates_without_thermal_check` and cannot be selected, unless the caller supplies
   `thermal.core_thermal_conductivity`, which is then recorded as an assumption.

## Effective parameters from dimensions

Method: IEC 60205 section method, `C1 = sum(l/A)`, `C2 = sum(l/A^2)`, `le = C1^2/C2`, `Ae = C1/C2`,
`Ve = C1^3/C2^2`. Implemented for pairs of E cores with rectangular legs (five sections) and for ring cores
(closed form). Corner radii, chamfers and slots are ignored.

Check against the only datasheet values the Database holds, using the MAS dimensions of the same shape
(the curated records' own outline dimensions are maximum-material limits, not nominal values, and must not be
used for this check):

| Shape | Dimensions | le | Ae | Ve | Ae between the range ends |
| --- | --- | --- | --- | --- | --- |
| E 65/32/27 | six tolerance ranges, midpoint | -0.1 % | +0.4 % | +0.3 % | -7.9 % .. +7.6 % |
| E 70/33/32 | five tolerance ranges, midpoint | +0.6 % | 0.0 % | +0.4 % | -4.7 % .. +4.7 % |

The ring-core formula reproduces the Princeton MagNet N87 toroid (Ae 82.6 mm2, le 82.06 mm).

What remains unvalidated:

- 103 of 106 E shapes are computable (three lack a dimension). **101 of them are unvalidated**: the method ignores
  radii and chamfers, so a small positive bias in Ae is to be expected on shapes with large radii, but the Database
  holds no datasheet value to show it.
- ETD, PM and U (three of the five datasheet cores), EQ, PQ, RM, EFD and the planar families are not implemented.
- Ring cores are computed but not designed: there is no toroid winding layout yet.
- Coil former: MAS publishes none. A generic former is assumed (tube 1.3 mm, flange 1.7 mm, clearances 0.3 and
  0.5 mm). For E 65/32/27 this gives a usable window of 441 mm2 where the TDK coil former has 426 mm2 (+3.5 %).

## The 10 kW DAB transformer, before and after

800 V : 400 V, 100 kHz, single phase shift, 35 uH, 100 degC, loss ceiling 300 kW/m3, litz 0.1 mm at 4 A/mm2.

| Search | Materials | Cores | Selected | Total loss |
| --- | --- | --- | --- | --- |
| catalogue (default) | 10 listed, 3 evaluable | 5 | E 70/33/32, N87, 20 : 10 | 34.9 W |
| view, N87 only, typed sets (same loss parameters as the catalogue) | 1 | 103 E shapes, 29 offered in N87 | E 70/33/32, N87, 20 : 10 | 34.8 W |
| view, N87 only, published record | 1 | same | E 70/33/32, N87, 20 : 10 | 31.1 W |
| view, all materials, published records (the rule) | 95 listed, 70 evaluable | 103 E shapes, 164 offered pairs, 12 in detail | E 65/32/27, 3C90, 22 : 11 | 31.0 W |

Reading:

- With the same loss parameters the view reproduces the catalogue design to 0.3 %: the computed core parameters
  are consistent with the datasheet ones.
- The two loss descriptions of N87 differ by 19 % in core loss for this design (15.5 W published, 19.2 W typed).
- Over the whole view the five leading candidates are within 5 % of each other (31.0 to 32.6 W: 3C90, 3C94 and
  Cosmo CF297 on E 65/32/27 and E 70/33/32), which is less than the difference between the loss descriptions.
  The result reports `selection_not_resolved`. The honest statement is: several ferrites on these two cores are
  equivalent within what the data can tell.
- Turns are set by the loss ceiling here, not by the flux limit, so sizing at the smallest Ae does not change them
  (B_max 0.154 T at the smallest area of E 70/33/32, 0.273 T allowed). The loss side of the tolerance is not small:
  at the smallest Ae and largest Ve the core loss is 36 % higher for E 65/32/27 and 16 % higher for E 70/33/32.
