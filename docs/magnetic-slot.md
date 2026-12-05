# Designing the magnetic component of a slot

`api.design_magnetic_slot` (MCP tool `design_magnetic_slot`, CLI `aipe-magnetics-design design slot`) is the one entry for "design the magnetic component
this converter needs here". Its input is an AIPE-Core Component Stress record, or a Component Stress Set, and the
id of one magnetic slot. Frequency, winding currents, flux linkage, turns ratio and slot inductance are taken from
the record as given; they cannot be overridden in the request.

```python
from aipe_magnetics_design import api

# two windings -> transformer
api.design_magnetic_slot(stress={"kind": "component_stress", "path": "component-stress.json", "slot": "magnetic.transformer"},
                         transformer={"data_source": "design_view"})

# one winding -> inductor of the construction named in the request
api.design_magnetic_slot(stress={"kind": "component_stress_set", "path": "component-stress-set.json", "slot": "magnetic.series-inductor"},
                         inductor={"construction": "gapped_ferrite", "materials": ["TDK N87", "Ferroxcube 3C94"]})
api.design_magnetic_slot(stress={"kind": "component_stress", "path": "component-stress.json", "slot": "magnetic.series-inductor"},
                         inductor={"construction": "ring_core_powder", "material": "Magnetics Kool Mµ 26", "conductor": "litz"})
```

| Slot | Design that runs | Options |
| --- | --- | --- |
| two windings | waveform-informed transformer design (`docs/waveform-informed-design.md`, `docs/design-view.md`) | `transformer`: any field of `WaveformInformedTransformerRequest` except `frequency`, `waveforms`, `turns_ratio_target` |
| one winding, `construction: gapped_ferrite` | gapped ferrite inductor on an E or ETD pair (`docs/gapped-ferrite-inductor.md`) | `inductor`: fields of `GappedFerriteInductorRequest` except `stress`; `materials` is required |
| one winding, `construction: ring_core_powder` | ring-core inductor without a discrete gap, powder core (`docs/ring-core-inductor.md`) | `inductor`: fields of `RingCoreInductorRequest` except `stress`; `material` is required |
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
| `magnetic.series-inductor`, `ring_core_powder`, Kool Mu 26, of T 58/26/24, T 50/25/19, T 63/32/26 | T 50/25/19, 24 turns | 30.0 W | 9.2 W | 15.5 W |

The transformer's core loss is the same at both points (same voltages), only the copper loss falls.

## What the entry does not do

- The construction of a single-winding slot is not chosen for the caller: `inductor.construction` is required.
  The two constructions are not compared on one basis (different loss-model status, different omissions). For the
  DAB series inductor the best figures are 14.5 W for a gapped ferrite on E 65/32/27 in the default layout (9.2 W
  with the winding 5 mm from the leg), from a 2-D field solution, and 27.4 W for an ungapped powder ring, from an
  analytical estimate with no field check (`docs/gapped-ferrite-inductor.md`).
- Powder materials are not ranked against each other (one material per request): the units of the manufacturer
  loss fits are not confirmed against a manufacturer document.
- Slots of the three-phase inverter example (250 uH, 238 A peak, 50 Hz with switching ripple) are not designable:
  no stored ring shape reaches the inductance inside the stored B-H curve, and the stored E and ETD ferrite shapes
  are far too small. A cut core or block core is not a construction of this entry.
- Sampled files (HDF5, CSV, JSON) and the SPS model are not inputs of this entry; they remain inputs of
  `design_transformer_from_waveforms`.
- Sampled files and converter parameters cannot be given on the command line either; `design slot` reads a stress
  record or set only.
