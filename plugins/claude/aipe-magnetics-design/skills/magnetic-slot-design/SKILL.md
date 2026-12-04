---
name: magnetic-slot-design
description: Design the magnetic component of one slot of an AIPE-Core Component Stress record (or stress set) with the AIPE Magnetics engine - a transformer for a two-winding slot, a gapped ferrite inductor or an ungapped powder ring for a single-winding slot. Use when the user has a Component Stress file from a converter design (AIPE-Electrical-Design or another producer) and asks for the transformer or inductor that slot needs. All calculations run in aipe-magnetics-design (design_magnetic_slot); the skill guides the choice of slot and construction and the honest reporting of what the figures rest on.
---

# Designing the magnetic component of a slot

Tool: `design_magnetic_slot` (MCP) or `aipe-magnetics-design design slot ...` (CLI). Reference:
`docs/magnetic-slot.md`, `docs/gapped-ferrite-inductor.md`, `docs/ring-core-inductor.md`.

## 1. What to ask for

| Input | Notes |
| --- | --- |
| Component Stress file, or a stress set | produced by the converter design; frequency, winding currents, flux linkage, turns ratio and slot inductance are taken from it and cannot be overridden |
| slot id | required when the record has more than one magnetic slot; a call without it is rejected with the list of slots, so run it once to see them |
| single-winding slot: construction | `gapped_ferrite` (E or ETD pair with one centre-leg gap) or `ring_core_powder` (ring core without a discrete gap). **Ask the user; do not choose.** The two are not compared on one basis |
| materials | `gapped_ferrite`: one or more ferrites; `ring_core_powder`: exactly one powder material (powder materials are not ranked against each other) |
| cores, temperature, cooling, flux limit | optional; defaults are recorded as assumptions in the result |

If the user has no stress record but waveform files or converter parameters, this entry does not apply: use
`design_transformer_from_waveforms` (skill `transformer-design`) or `design_inductor` (skill `inductor-design`).

## 2. Run

```sh
aipe-magnetics-design design slot --stress component-stress.json --slot magnetic.transformer
aipe-magnetics-design design slot --stress component-stress.json --slot magnetic.series-inductor \
    --construction gapped_ferrite --material "TDK N87" --material "Ferroxcube 3C94"
aipe-magnetics-design design slot --stress component-stress-set.json --stress-set --slot magnetic.series-inductor \
    --construction ring_core_powder --material "Magnetics Kool Mµ 26" --options '{"conductor": "litz"}'
```

The result is the result of the design that ran; `data.slot_entry` names the path. With a stress set it lists
every operating point.

## 3. Read the result before reporting it

- **Gapped ferrite.** Turn count and ranking of the listed candidates come from a 2-D field solution
  (`total_loss_field`, `winding_loss_field`, `inductance_field`), which contains the winding loss caused by the gap's
  fringing field. `total_loss` and `copper_loss` are the analytical figures at the same turns and are lower
  bounds. Report the field figures as the estimate and say that they are an order of magnitude from a planar
  model. Candidates are ranked by loss alone: for a size limit use `data.loss_against_size`.
- **Powder ring.** The inductance depends on the current: report the three inductances the result gives. The loss
  comes from a manufacturer curve fit whose units are not confirmed against a manufacturer document, and there
  is no field check.
- **Transformer with a stress set.** It is designed at one operating point and checked at the others; a point
  at which the selected design was not found is named in a warning.
- Relay every warning. In particular `strand_thicker_than_skin_depth` (with the figures for a finer strand),
  `turns_on_gap_guard`, `field_pass_not_run`, `selection_not_resolved`, `selected_design_not_shown_at_member`.

## 4. Communicate honestly

- The inductor designs report `L1 partially_verified (L1: software correctness only)`. That means the code was
  checked (dispatch, rejection of invalid input, determinism), not the physics: nothing was compared with a
  measurement, a 3-D solution or a published worked example. Quote the status with its scope; never shorten it to
  "partially verified", and do not present a design as validated.
- If the status is `rejected`, give the reason verbatim (for example a design that passes analytically but
  exceeds the temperature limit with the field loss) and propose concrete next steps: a larger core, more
  distance between winding and gap (`winding_to_leg_spacing`), a finer strand, another construction. Do not relax
  inputs on your own.
- Do not compare the two inductor constructions as if their figures were of the same kind.
