# Designing the magnetic component of a slot

`api.design_magnetic_slot` (MCP tool `design_magnetic_slot`) is the one entry for "design the magnetic component
this converter needs here". Its input is an AIPE-Core Component Stress record, or a Component Stress Set, and the
id of one magnetic slot. Frequency, winding currents, flux linkage, turns ratio and slot inductance are taken from
the record as given; they cannot be overridden in the request.

```python
from aipe_magnetics_design import api

# two windings -> transformer
api.design_magnetic_slot(stress={"kind": "component_stress", "path": "component-stress.json", "slot": "magnetic.transformer"},
                         transformer={"data_source": "design_view"})

# one winding -> ring-core inductor in one material
api.design_magnetic_slot(stress={"kind": "component_stress_set", "path": "component-stress-set.json", "slot": "magnetic.series-inductor"},
                         inductor={"material": "Magnetics Kool Mµ 26", "conductor": "litz"})
```

| Slot | Design that runs | Options |
| --- | --- | --- |
| two windings | waveform-informed transformer design (`docs/waveform-informed-design.md`, `docs/design-view.md`) | `transformer`: any field of `WaveformInformedTransformerRequest` except `frequency`, `waveforms`, `turns_ratio_target` |
| one winding | ring-core inductor without a discrete gap, powder core (`docs/ring-core-inductor.md`) | `inductor`: fields of `RingCoreInductorRequest` except `stress`; `material` is required |
| more | rejected | |

The result is the result of the design that ran: its capability id, values, warnings, limitations and verification
status are unchanged. `data.slot_entry` adds the slot, the path taken and, for a set, the operating points.

## Stress sets

- **Single-winding slot.** The turn count is the largest any member needs. Every member is evaluated on that
  design; a candidate is feasible only if it is feasible at every member. Ranking: weighted mean of the total loss
  when the set states weights, otherwise the highest member loss.
- **Two-winding slot.** The design is made at the member with the largest flux-linkage swing, which sets the
  turns. The selected material, core, turns and arrangement are then looked for among the feasible candidates of
  every other member; `data.slot_entry.operating_points` gives the losses there, or the reason the design was not
  found. A design that is not found at a member is not shown to work there, and the result warns
  `selected_design_not_shown_at_member`. This checks the selected design; it does not optimise over the members.

On the AIPE-Core example set `dab-10kw/component-stress-set` (rated, weight 0.3; half load, weight 0.7):

| Slot | Selected | Rated | Half load | Weighted |
| --- | --- | --- | --- | --- |
| `magnetic.transformer` (catalogue data, default options) | E 65/32/27, 18 : 9 | 42.0 W | 34.3 W | 36.6 W |
| `magnetic.series-inductor`, Kool Mu 26, of T 58/26/24, T 50/25/19, T 63/32/26 | T 50/25/19, 24 turns | 30.0 W | 9.2 W | 15.5 W |

The transformer's core loss is the same at both points (same voltages), only the copper loss falls.

## What the entry does not do

- A single-winding slot is designed as an ungapped powder ring only. A gapped ferrite inductor, which is the
  usual construction for the DAB series inductor, is not offered yet; the powder result for that slot (about 25 W
  of core loss for 35 uH) shows why it is needed.
- Materials of a single-winding slot are not ranked against each other (one material per request): the units of
  the manufacturer loss fits are not confirmed against a manufacturer document.
- Slots of the three-phase inverter example (250 uH, 238 A peak, 50 Hz with switching ripple) are rejected as
  ungapped rings: no stored ring shape reaches the inductance inside the stored B-H curve.
- Sampled files (HDF5, CSV, JSON) and the SPS model are not inputs of this entry; they remain inputs of
  `design_transformer_from_waveforms`.
- There is no CLI command for this entry yet.
