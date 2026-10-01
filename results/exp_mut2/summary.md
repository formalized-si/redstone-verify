# exp-mut2: independent wire and timing mutants (748 mutants, 9 layouts)

| class | family | mutants | ACCEPT | REJECT | invalid | wrong ACCEPT | false REJECT | ACCEPT with tick diff (engine/model) | in single-block space |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| wire_remove | wire | 75 | 3 | 72 | 0 | 0 | 0 | 1/1 | 75 |
| wire_add | wire | 86 | 60 | 23 | 3 | 0 | 0 | 1/1 | 86 |
| shift_wire | wire | 77 | 2 | 75 | 0 | 0 | 0 | 0/0 | 0 |
| shift_solid | wire | 3 | 0 | 3 | 0 | 0 | 0 | 0/0 | 0 |
| shift_repeater | component | 43 | 0 | 43 | 0 | 0 | 0 | 0/0 | 0 |
| shift_comparator | component | 33 | 2 | 27 | 4 | 0 | 0 | 0/0 | 0 |
| repeater_rotate | component | 57 | 0 | 57 | 0 | 0 | 0 | 0/0 | 57 |
| comparator_flip | component | 36 | 20 | 16 | 0 | 0 | 0 | 0/0 | 36 |
| comparator_rotate | component | 48 | 1 | 40 | 7 | 0 | 0 | 0/0 | 48 |
| torch_attach | component | 35 | 1 | 34 | 0 | 0 | 0 | 0/0 | 35 |
| repeater_delay | timing | 95 | 95 | 0 | 0 | 0 | 0 | 91/91 | 0 |
| lever_move | port | 50 | 13 | 37 | 0 | 0 | 0 | 0/0 | 0 |
| lamp_move | port | 36 | 0 | 36 | 0 | 0 | 0 | 0/0 | 0 |
| io_swap_in | port | 52 | 27 | 25 | 0 | 0 | 0 | 17/17 | 0 |
| io_swap_out | port | 22 | 0 | 22 | 0 | 0 | 0 | 0/0 | 0 |

| layout | inputs | mutants | ACCEPT | REJECT | invalid | wrong ACCEPT |
|---|---:|---:|---:|---:|---:|---:|
| circuits/add4/seed.rsl | 9 | 156 | 51 | 101 | 4 | 0 |
| circuits/and2/cand_comparator.rsl | 2 | 26 | 7 | 18 | 1 | 0 |
| circuits/and24/seed.rsl | 24 | 76 | 17 | 59 | 0 | 0 |
| circuits/dec2to4/seed.rsl | 2 | 59 | 9 | 50 | 0 | 0 |
| circuits/eq12/seed.rsl | 24 | 133 | 38 | 95 | 0 | 0 |
| circuits/maj3/cand_hillclimb.rsl | 3 | 50 | 13 | 32 | 5 | 0 |
| circuits/mul2/seed.rsl | 4 | 132 | 47 | 81 | 4 | 0 |
| circuits/or24/seed.rsl | 24 | 58 | 31 | 27 | 0 | 0 |
| circuits/xnor2/cand_hillclimb.rsl | 2 | 58 | 11 | 47 | 0 | 0 |

Baselines on refuted mutants (funnel REJECT and ground truth differs): detected / total

| group | n | random | struct1 | struct2 | cosim | bitsim | abc_cec | proof |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all | 510 | 427 | 498 | 510 | 506 | 510 | 510 | 510 |
| narrow (<=16 inputs) | 329 | 329 | 327 | 329 | 329 | 329 | 329 | 329 |
| wide (>16 inputs) | 181 | 98 | 171 | 181 | 177 | 181 | 181 | 181 |

Timing probe on ACCEPTed mutants: {"accepted_probed": 224, "engine_differs": 110, "model_differs": 110, "engine_only": 0, "model_only": 0, "engine_differs_first_probe": 75, "settle_bound_changed": 36, "errors": 0}
