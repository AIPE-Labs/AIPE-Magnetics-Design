# Designing from the Database design view

`design_transformer_from_waveforms(data_source="design_view")` searches the materials and core shapes that the
AIPE-Magnetics-Database design view can serve (Database 0.4 and later) instead of the curated catalogue of
11 materials and 6 datasheet cores. The default is still `data_source="catalogue"`; existing requests give the
same numbers as before.

This page says what is read, what is computed here, which rules the search follows, and what is not validated.
The numbers below were produced with AIPE-Magnetics-Database v0.4.0.

## What is read and what is computed

| Quantity | Source |
| --- | --- |
| Bsat points, initial permeability, density, Curie temperature, resistivity | stored in the Database, read through `material_view` |
| Core-loss model | the record a source published (OpenMagnetics MAS Steinmetz form; manufacturer curve fits for powder cores), or AIPE's typed Steinmetz sets where the Database has them (10 materials) |
| Core dimensions | stored in the Database (`core_view`), nominal or as a tolerance range |
| Effective parameters Ae, le, Ve | manufacturer values wherever the Database stores them for the core (five cores today, also when the core is addressed as a MAS shape of the same name); for every other core **computed here** from the dimensions |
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
- The search lists the 108 materials with Bsat, permeability and a Steinmetz record (density is not required: it
  gives the core mass only, which is otherwise reported as not evaluated). Of the 95 among them that also store a
  density: 23 records have a linear temperature
  factor (no `ct2`), 32 have none (the value is then the same at every temperature, and says so). At 100 degC,
  82 are inside their published frequency range at 100 kHz, 61 at 20 kHz, 57 at 500 kHz.

### Manufacturer curve fits (powder cores)

`magnetics`, `micrometals`, `poco` and `tdg` records are evaluated by `ManufacturerLossEvaluator`
(397 records on 339 powder-alloy materials: magnetics 161 / 131, micrometals 121 / 93,
tdg 67 / 67, poco 48 / 48 records / materials). The transformer search does not use them: it still lists materials by
their Steinmetz record. They are the loss models for the inductor design that follows.

| Form | Equation as evaluated (f in Hz, B amplitude in T, Pv in W/m3) |
| --- | --- |
| `magnetics` | `a B^b f^c` |
| `micrometals` | `f / (a/B^3 + b/B^2.3 + c/B^1.65) + d B^2 f^2` |
| `poco` | `1000 (a (10 B)^b f/1000 + c (10 B f/1000)^2)` |
| `tdg` | `1000 (10 B)^a (b f/1000 + c (f/1000)^d)` |

What is and is not known about them:

- **The Database record carries the coefficients only, neither the equation nor its units.** Both are taken from
  the OpenMagnetics MKF reference implementation (`src/physical_models/CoreLosses.cpp`,
  `CoreLossesProprietaryModel`, read 2026-12-02). Every evaluation says so. The Database should store the equation
  and units with the record.
- Until one published loss point per form has been compared with a manufacturer document, the status of every
  such result reads "published by the source; not re-fitted or verified by AIPE; equation form and units not
  confirmed against a manufacturer document". These models must not rank anything before that check.
- No record states a frequency, flux-density or temperature range, and none has a temperature dependence.
- Checked here: each form against the equation written out by hand, and the order of magnitude of the stored
  records at 100 kHz, 0.1 T (all 397 evaluate; 330 to 1,700 kW/m3 in a sample of 16). **Not
  checked: any value against a manufacturer datasheet.** The implementation and the reference come from the same
  source, so their agreement shows that the code is right, not that the coefficients are.
- Non-sinusoidal flux is AIPE's step: a term proportional to f is an energy per cycle and is taken at the flux
  amplitude (shape-independent while the flux has no minor loops; a shape with minor loops is reported as
  underestimated); power-law terms use iGSE with the published exponents. For the `B^2 f^2` term this equals
  scaling with the mean square of dB/dt.
- 89 of these materials store no density (all 48 `poco`, 41 `magnetics`). Density is needed for the core mass only;
  such a material is not excluded, its mass is reported as not evaluated.

Not implemented: `roshen` (10 ferrite records, which also have Steinmetz records).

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
4. **Screening by margin, not by count.** Every offered material / core pair gets an estimate: the lowest sum of
   core loss and DC copper loss over the turn counts the detailed evaluation explores; the bare copper must fit the
   window. The estimate leaves out AC winding loss and the thermal limits, so it is low. On the 10 kW DAB search, the
   only case it has been measured on, the detailed total loss of the 27 pairs with a feasible design was 1.15 to 1.64
   times the estimate, and the order of the pairs was nearly the same. A pair is kept for the detailed evaluation when
   its estimate is within a factor 1.55 of the best estimate (that band, slightly widened: 1.70 / 1.10), so a pair
   cannot be cut while it could still be the best design. The band is checked inside every run: when the detailed
   result of a kept pair lies outside it, the band is widened to the observed ratios, the pairs the wider margin
   admits are evaluated too, and the result reports `band_used`, `band_widened` and the observed ratio. A band
   measured on one litz, loss-limited 100 kHz case is not expected to hold for foil, a flux-limited design or a
   50 Hz inductor with ripple. `screen_keep` (default 30) is only a cap; the result
   says whether it cut anything (`cut_by_screen_keep`) and how many pairs were offered, dropped, within the margin
   and evaluated. An earlier version cut by count on a cruder estimate and dropped N87 on E 70/33/32, which finishes
   second, 0.1 W behind the leader.
5. **Tolerance-only dimensions.** Where a shape gives a dimension as a range with no nominal, `tolerance_rule`
   (default `midpoint`) picks the value. The primary turns are sized, and saturation and the flux limit are checked,
   at the **smallest Ae** over all range-end combinations. Losses are reported at the rule value; each candidate
   also carries the core loss at the unfavourable end (smallest Ae, largest Ve).
6. **A stated criterion for unresolved choices, not applied.** `data.selection_resolution.assumption_dependence`
   gives, for each leading candidate, how far its total loss moves when the second loss description is used and
   when the core dimensions go to the unfavourable end of their tolerances, and names the candidate that moves
   least. A candidate with no second loss description is marked as unknown, not as zero. The criterion is not applied
   automatically because its two terms are of different kinds: the tolerance term is a real spread of a physical
   part, while agreement between two loss fits is not evidence that either is right (two fits to the same data
   agree and can both be wrong). The selection itself is
   still the lowest total loss under the ranking class; the criterion is information for whoever decides.
7. **No invented thermal data.** The Database stores a core thermal conductivity for the two ferrite classes only.
   A candidate of another class has its thermal step reported as not evaluated, is listed in
   `data.candidates_without_thermal_check` and cannot be selected, unless the caller supplies
   `thermal.core_thermal_conductivity`, which is then recorded as an assumption.

## Effective parameters from dimensions

Method: IEC 60205 section method, `C1 = sum(l/A)`, `C2 = sum(l/A^2)`, `le = C1^2/C2`, `Ae = C1/C2`,
`Ve = C1^3/C2^2`. Implemented for pairs of E cores with rectangular legs (five sections), pairs of ETD cores (the
same sections with a round centre leg and the outer-leg area between the circle of diameter E and the outer face),
pairs of U cores (legs, back plates, four corners) and ring cores (closed form). Corner radii, chamfers and slots
are ignored. The Database's E shapes carry the letters A to F only, no radii, so the size of that omission cannot be
bounded from the stored geometry.

Check against the only datasheet values the Database holds, using the MAS dimensions of the same shape
(the curated records' own outline dimensions are maximum-material limits, not nominal values, and must not be
used for this check):

| Shape | Dimensions | le | Ae | Ve | Ae between the range ends |
| --- | --- | --- | --- | --- | --- |
| E 65/32/27 | six tolerance ranges, midpoint | -0.1 % | +0.4 % | +0.3 % | -7.9 % .. +7.6 % |
| E 70/33/32 | five tolerance ranges, midpoint | +0.6 % | 0.0 % | +0.4 % | -4.7 % .. +4.7 % |
| ETD 59/31/22 | six tolerance ranges, midpoint | +1.7 % | 0.0 % | +1.6 % | -11.0 % .. +10.2 % |
| U 93/76/30 (pair UU 93/152/30) | four nominal; window width has a minimum only, which is used | -0.9 % | +2.8 % | +2.1 % | none (no two-sided range) |
| PM 87/70 | eight tolerance ranges, midpoint; slot width G has a minimum only, which is used; alpha 90 degrees | **+9.9 %** | -0.2 % | **+9.5 %** | -5.3 % .. +5.3 % |

Further families compared with manufacturer sheets that are not stored in the Database: see the PM / PQ / ER / EQ
table below.

The ring-core formula reproduces the Princeton MagNet N87 toroid (Ae 82.6 mm2, le 82.06 mm).

### Machine-readable accuracy

Every derived core carries `derivation["accuracy"]`: per quantity (`effective_area`, `effective_length`,
`effective_volume`, `minimum_area`) the fields `value_source` (`manufacturer_datasheet` or
`computed_from_dimensions`), `reference_points` (number of cores with manufacturer values the formula of that
family was compared on; 0 = not compared with any reference), `reference_cores`, `largest_observed_deviation`
(computed / datasheet - 1; `null` when nothing was compared) and `note`. A consumer can refuse a quantity on
these fields without reading a sentence. For a computed PM core: five reference points, effective length
`largest_observed_deviation` +0.106 with every `observed_deviations` entry above +0.07, note "systematic; cause not
found". PQ has three points, ER and EQ two each. `compared_with` names the source and its review status.

What remains unvalidated:

- All 106 E shapes, 10 ETD shapes, 44 U shapes and 1,292 ring cores are computable. Each formula is checked on the
  cores in the table and nowhere else: **104 E, 9 ETD and 43 U shapes are unvalidated**. The method ignores radii and
  chamfers, so a small positive bias in Ae is to be expected on shapes with large radii, but the Database holds no
  datasheet value to show it.
- A dimension published with one bound only (for example the window width of U cores: minimum only) is taken at
  that bound. For a window minimum this is the maximum-ferrite case: Ae errs high, which is the unsafe side for
  saturation, and no tolerance span can be stated. The result says which letters were treated this way.
- PM, PQ, ER and EQ shapes are computed (5, 36 of 38, 21 and 48 shapes) and **not designed**: there is no winding
  layout or coil former for them, so no search offers them. PM and PQ take their section terms from the
  OpenMagnetics MKF implementation of IEC 60205; ER and EQ use the ETD sections. They were compared with twelve
  Ferroxcube product sheets, read on 2026-12-06 by an AIPE agent session and **awaiting owner review**
  (`geometry/reference_points.py`; the values are used for validation only and are not in the Database):

  | Family | Reference cores | le | Ae | Ve | Minimum area |
  | --- | --- | --- | --- | --- | --- |
  | PM | 50/39, 62/49, 74/59, 87/70, 114/93 | **+7.9 % to +10.6 %** | -5.9 % (50/39), others -1.2 % to -0.2 % | +4.4 % to +9.5 % | 0.0 % to +1.0 % |
  | PQ | 26/25, 35/35, 50/50 | -0.6 %, **-7.4 %**, +0.5 % | +3.5 %, **-9.0 %**, +1.8 % | +2.6 %, **-15.4 %**, +2.1 % | +4.7 %, -0.2 %, +0.1 % |
  | ER | 28/17/11, 42/22/15 | -0.7 %, +0.5 % | +5.5 %, +1.6 % | +4.8 %, +2.3 % | 0.0 %, -2.3 % |
  | EQ | 30, 25 | +1.5 %, +2.9 % | +0.4 %, +0.4 % | +1.9 %, +3.2 % | 0.0 %, 0.0 % |

  - PM: the effective length is 8 to 11 % high on every size. The deviation is systematic; its cause is not
    found (the sheets print no calculation method). Flux density from Ae is usable on four of five sizes; core
    volume and magnetising inductance are off by up to 10 %. The stored angle `alpha` is in degrees and is passed
    on as it is; the slot width G is published as a minimum only and used at that bound.
  - PQ: the reference needs two dimensions (J, L) that are not stored and replaces them by proportions it describes
    as derived from PQ drawings; that approximation is taken over. PQ 35/35 is far off. The stored dimensions of
    all three sizes differ from the sheets (overall length by about 1 mm), so the comparison mixes formula error
    with a difference in dimensions. Two shapes lack G and are not computed.
  - RM (0.8.0): all 45 RM shapes are computed and **not designed**, and only with `aipe-magnetics-database` 0.5.0 or
    later, which serves the slot type of a shape (`family_subtype`, MAS types 1 to 4: 5, 6, 31 and 3 shapes). The
    back-plate section depends on that type; with an older Database, or for a record that gives none, an RM core
    is refused with the reason and the record that answered. The type is never inferred from a name, a dimension or
    a drawing. Compared with sixteen Ferroxcube sheets read on 2026-12-09 (**awaiting owner review**), slot type as
    the Database gives it (thirteen type 3, RM6S and RM6S/I type 1, RM7/I type 2):

    | Kind | Reference cores | le | Ae | Ve | Minimum area |
    | --- | --- | --- | --- | --- | --- |
    | no centre hole | RM4/I, 5/I, 6S/I, 7/I, 8/I, 10/I, 12/I, 14/I | -3.4 % to **+6.1 %** | **-5.2 %** to +2.3 % | -7.5 % to +7.6 % | -1.7 % to +1.0 % |
    | low profile | RM8/ILP, 10/ILP, 12/ILP, 14/ILP | -1.6 % to +0.1 % | -0.1 % to +1.0 % | -1.2 % to 0.0 % | -1.0 % to +1.0 % |
    | centre hole | RM4, 5, 6S, 8 | -3.5 % to +0.6 % | -3.4 % to 0.0 % | -4.7 % to -0.1 % | -0.7 % to +0.3 % |

    Ten of sixteen points are within 2.5 % in both length and area. **Outliers, cause not found, nothing tuned:**
    RM7/I length +6.1 %; RM6S/I, RM5/I and RM14/I area -5.2 %, -4.4 % and -4.3 %; RM5 with hole area -3.4 %; RM4 with
    hole length -3.5 %. Not compared: slot type 4 (three shapes, no reference point) and a centre hole at RM 10 and
    larger (no sheet found). The slot width G is stored as a minimum only and used at that bound. Sheets compared with
    a shape of another name: RM6S/I with "RM 6/I", RM6S with "RM 6-S", RM12/I with "RM 12" (no "RM 12/I" record).
  - A deviation here compares the formula at the Database's dimensions with one manufacturer's sheet; where the
    two disagree on a dimension the point says less about the formula. The differences found are listed in
    `reference_points.DIMENSION_DIFFERENCES` for the Database.
  - Not reached: the TDK Electronics sheets (the site refuses automated clients), so there is one manufacturer.
- RM, EP, P, EFD, EC and the planar families are not implemented.
- E and ETD cores are designed (ETD on the generic layer stack with an assumed round former: usable window
  391 mm2 against 366 mm2 and mean turn 107.7 mm against 106.1 mm on the TDK coil former of ETD 59/31/22).
  U and ring cores are computed but not designed: there is no winding layout for them yet.
- Coil former: MAS publishes none. A generic former is assumed (tube 1.3 mm, flange 1.7 mm, clearances 0.3 and
  0.5 mm). For E 65/32/27 this gives a usable window of 441 mm2 where the TDK coil former has 426 mm2 (+3.5 %).

## The 10 kW DAB transformer, before and after

800 V : 400 V, 100 kHz, single phase shift, 35 uH, 100 degC, loss ceiling 300 kW/m3, litz 0.1 mm at 4 A/mm2.

| Search | Materials | Cores | Selected | Total loss |
| --- | --- | --- | --- | --- |
| catalogue (default) | 10 listed, 3 evaluable | 5 | E 70/33/32, N87, 20 : 10 | 34.9 W |
| view, N87 only, typed sets (same loss parameters as the catalogue) | 1 | 106 E shapes, 29 offered in N87 | E 70/33/32, N87, 20 : 10 | 34.7 W |
| view, N87 only, published record | 1 | same | E 70/33/32, N87, 20 : 10 | 31.0 W |
| view, all materials, published records (the rule) | 108 listed, 70 evaluable | 106 E shapes, 171 offered pairs, 30 in detail | E 70/33/32, N87, 20 : 10 | 31.0 W |

Reading:

- With the same loss parameters the view reproduces the catalogue design to 0.5 %. Since 0.7.0 the view uses the
  manufacturer's Ae, le and Ve for E 70/33/32 and E 65/32/27 (the computed ones are reported as a comparison), so
  what remains different is the coil former, which is generic in the view.
- The two loss descriptions of N87 differ by 19 % in core loss for this design (15.5 W published, 19.2 W typed).
- Over the whole view the five leading candidates are within 5 % of each other (31.0 to 32.5 W: N87, 3C90, 3C94
  and Cosmo CF297 on E 70/33/32 and E 65/32/27; N87 on E 70/33/32 leads 3C90 on E 65/32/27 by 0.2 W), which is less than the difference between the loss descriptions.
  The result reports `selection_not_resolved`. The honest statement is: several ferrites on these two cores are
  equivalent within what the data can tell.
- Turns are set by the loss ceiling here, not by the flux limit, so sizing at the smallest Ae does not change them
  (B_max 0.154 T at the smallest area of E 70/33/32, 0.273 T allowed). The loss side of the tolerance is not small:
  at the smallest Ae and largest Ve the core loss is 36 % higher for E 65/32/27 and 16 % higher for E 70/33/32.
