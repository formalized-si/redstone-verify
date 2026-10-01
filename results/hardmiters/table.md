CPU seconds (user + sys) per step; `>600` = killed at the 600 s CPU cap; `skip` = not run because the method had timed out on a smaller instance of the family; funnel = tools/verify.py verdict (wall-clock s).

| spec family | n | in | blocks | nodes | CNF vars / clauses | prove | AIGER | aig2cnf | CaDiCaL | LRAT MB | rup_check | lrat-check | cake_lpr | certify total | ABC &cec | Lean (stock) | Lean (long SAT) | funnel |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|
| add: Kogge-Stone spec | 4 | 9 | 699 | 74 | 14573 / 40955 | 0.1 | 0.7 | 0.1 | 0.0 | 0.7 | 0.2 | 0.0 | 0.1 | 1.1 | 0.1 | 3.8 | — | ACCEPT (2 s) |
| add: Kogge-Stone spec | 8 | 17 | 1399 | 146 | 29105 / 81791 | 0.2 | 1.6 | 0.1 | 0.1 | 1.6 | 0.4 | 0.1 | 0.3 | 2.6 | 0.2 | 10.5 | — | ACCEPT (20 s) |
| add: Kogge-Stone spec | 12 | 25 | 2099 | 218 | 43649 / 122663 | 0.6 | 3.5 | 0.3 | 0.6 | 2.9 | 1.2 | 0.1 | 0.6 | 6.4 | 0.3 | 26.1 | — | ACCEPT (40 s) |
| add: Kogge-Stone spec | 15 | 31 | 2624 | 272 | 54557 / 153317 | 0.8 | 4.1 | 0.4 | 0.8 | 4.8 | 1.4 | 0.1 | 0.6 | 7.5 | 0.6 | 41.9 | — | ACCEPT (47 s) |
| add: carry-lookahead spec | 4 | 9 | 699 | 74 | 14589 / 41003 | 0.1 | 0.7 | 0.1 | 0.0 | 0.8 | 0.2 | 0.0 | 0.1 | 1.2 | 0.1 | 3.8 | — | ACCEPT (2 s) |
| add: carry-lookahead spec | 8 | 17 | 1399 | 146 | 29122 / 81842 | 0.2 | 1.4 | 0.1 | 0.1 | 1.6 | 0.4 | 0.1 | 0.3 | 2.4 | 0.2 | 9.7 | — | ACCEPT (19 s) |
| add: carry-lookahead spec | 12 | 25 | 2099 | 218 | 43659 / 122693 | 0.7 | 3.3 | 0.3 | 0.7 | 3.1 | 1.3 | 0.1 | 0.6 | 6.4 | 0.4 | 20.0 | — | ACCEPT (44 s) |
| add: carry-lookahead spec | 15 | 31 | 2624 | 272 | 54562 / 153332 | 0.8 | 4.0 | 0.3 | 0.9 | 4.1 | 1.8 | 0.2 | 0.9 | 8.1 | 0.6 | 40.7 | — | ACCEPT (61 s) |
| add: ripple spec (+) | 4 | 9 | 699 | 74 | 14697 / 41327 | 0.1 | 0.7 | 0.1 | 0.0 | 0.8 | 0.2 | 0.0 | 0.1 | 1.2 | 0.1 | 3.8 | — | ACCEPT (2 s) |
| add: ripple spec (+) | 8 | 17 | 1399 | 146 | 29323 / 82445 | 0.2 | 1.4 | 0.1 | 0.1 | 1.8 | 0.4 | 0.1 | 0.3 | 2.5 | 0.2 | 9.5 | — | ACCEPT (19 s) |
| add: ripple spec (+) | 12 | 25 | 2099 | 218 | 43949 / 123563 | 0.3 | 2.4 | 0.2 | 0.3 | 3.1 | 1.2 | 0.2 | 0.7 | 4.9 | 0.5 | 19.2 | — | ACCEPT (52 s) |
| add: ripple spec (+) | 15 | 31 | 2624 | 272 | 54911 / 154379 | 0.6 | 3.7 | 0.2 | 1.3 | 4.3 | 1.4 | 0.1 | 0.6 | 7.3 | 0.4 | 43.3 | — | ACCEPT (49 s) |
| mul: Wallace-tree + Kogge-Stone spec | 3 | 6 | 2288 | 190 | 37502 / 106007 | 0.3 | 1.9 | 0.2 | 0.2 | 3.2 | 0.8 | 0.1 | 0.4 | 3.5 | 0.2 | 30.2 | — | ACCEPT (5 s) |
| mul: Wallace-tree + Kogge-Stone spec | 4 | 8 | 4386 | 358 | 73843 / 208652 | 0.8 | 4.1 | 0.3 | 0.9 | 11.8 | 2.5 | 0.2 | 1.1 | 9.1 | 0.3 | 201 | — | ACCEPT (15 s) |
| mul: Wallace-tree + Kogge-Stone spec | 5 | 10 | 7142 | 578 | 122147 / 345074 | 3.5 | 7.0 | 0.5 | 3.0 | 45.3 | 12.6 | 1.4 | 7.1 | 31.7 | 0.7 | 187 | — | — |
| mul: Wallace-tree + Kogge-Stone spec | 6 | 12 | 10556 | 850 | 182366 / 515129 | 21.4 | 14.2 | 1.3 | 9.0 | 67.5 | 20.9 | 2.1 | 9.8 | 57.3 | 3.0 | 289 | — | — |
| mul: Wallace-tree + Kogge-Stone spec | 7 | 14 | 14628 | 1174 | 254521 / 718880 | 49.4 | 19.2 | 1.3 | 8.4 | 77.7 | 14.8 | 1.3 | 9.4 | 54.3 | 5.7 | heartbeat_limit | 597 | — |
| mul: Wallace-tree + Kogge-Stone spec | 8 | 16 | 19358 | 1550 | 338612 / 956327 | 292 | 19.0 | 1.4 | 12.7 | 219 | 37.5 | 4.4 | 37.6 | 113 | 57.3 | simp_step_limit | >600 | — |
| mul: Wallace-tree + Kogge-Stone spec | 9 | 18 | 24746 | 1978 | 434690 / 1227623 | >600 | 25.8 | 2.0 | 59.7 | 675 | 115 | 8.5 | 26.8 | 238 | 398 | — | — | — |
| mul: Wallace-tree + Kogge-Stone spec | 10 | 20 | 30792 | 2458 | 542659 / 1532480 | skip | 34.6 | 2.4 | 121 | 1659 | 280 | 20.4 | 62.3 | 520 | >600 | — | — | — |
| mul: Wallace-tree + Kogge-Stone spec | 11 | 22 | 37496 | 2990 | 662564 / 1871033 | skip | 40.4 | 2.9 | >600 | — | — | — | — | >600 | skip | — | — | — |
| mul: a*b spec (Yosys: CSA tree + Brent-Kung) | 3 | 6 | 2288 | 190 | 37682 / 106547 | 0.3 | 2.0 | 0.2 | 0.2 | 3.6 | 0.8 | 0.1 | 0.4 | 3.6 | 0.2 | 29.6 | — | ACCEPT (5 s) |
| mul: a*b spec (Yosys: CSA tree + Brent-Kung) | 4 | 8 | 4386 | 358 | 74149 / 209570 | 0.7 | 4.3 | 0.3 | 1.2 | 10.8 | 2.4 | 0.2 | 1.0 | 9.4 | 0.3 | 202 | — | ACCEPT (14 s) |
| mul: a*b spec (Yosys: CSA tree + Brent-Kung) | 5 | 10 | 7142 | 578 | 122587 / 346394 | 1.8 | 8.0 | 0.5 | 2.6 | 41.3 | 7.7 | 0.6 | 5.2 | 24.6 | 0.9 | 178 | — | ACCEPT (96 s) |
| mul: a*b spec (Yosys: CSA tree + Brent-Kung) | 6 | 12 | 10556 | 850 | 182990 / 517001 | 14.1 | 14.0 | 1.4 | 5.7 | 50.6 | 10.2 | 0.9 | 5.4 | 37.6 | 2.8 | 292 | — | ACCEPT (279 s) |
| mul: a*b spec (Yosys: CSA tree + Brent-Kung) | 7 | 14 | 14628 | 1174 | 255364 / 721409 | 22.5 | 15.4 | 2.2 | 6.2 | 101 | 16.8 | 1.5 | 8.0 | 50.0 | 10.8 | heartbeat_limit | 564 | — |
| mul: a*b spec (Yosys: CSA tree + Brent-Kung) | 8 | 16 | 19358 | 1550 | 339703 / 959600 | 274 | 23.5 | 1.5 | 14.2 | 241 | 37.8 | 4.2 | 11.5 | 92.7 | 49.4 | simp_step_limit | >600 | — |
| mul: a*b spec (Yosys: CSA tree + Brent-Kung) | 9 | 18 | 24746 | 1978 | 436016 / 1231601 | >600 | 28.0 | 2.0 | 61.5 | 803 | 140 | 10.2 | 35.8 | 277 | 448 | — | — | — |
| mul: a*b spec (Yosys: CSA tree + Brent-Kung) | 10 | 20 | 30792 | 2458 | 544291 / 1537376 | skip | 44.0 | 4.0 | 268 | 3929 | >600 | 48.0 | 146 | >600 | >600 | — | — | — |
| mul: a*b spec (Yosys: CSA tree + Brent-Kung) | 11 | 22 | 37496 | 2990 | 664537 / 1876952 | skip | 45.3 | 3.0 | >600 | — | — | — | — | >600 | skip | — | — | — |
| mul: array spec (same architecture) | 3 | 6 | 2288 | 190 | 37392 / 105677 | 0.3 | 1.9 | 0.2 | 0.2 | 3.4 | 0.7 | 0.1 | 0.4 | 3.5 | 0.2 | 30.2 | — | ACCEPT (5 s) |
| mul: array spec (same architecture) | 4 | 8 | 4386 | 358 | 73640 / 208043 | 0.8 | 4.2 | 0.3 | 1.0 | 12.1 | 2.7 | 0.2 | 1.1 | 9.6 | 0.2 | 201 | — | ACCEPT (15 s) |
| mul: array spec (same architecture) | 5 | 10 | 7142 | 578 | 121796 / 344021 | 2.2 | 8.1 | 0.5 | 2.3 | 39.7 | 9.0 | 1.2 | 5.2 | 26.3 | 0.6 | 165 | — | — |
| mul: array spec (same architecture) | 6 | 12 | 10556 | 850 | 181860 / 513611 | 12.3 | 15.5 | 1.3 | 6.0 | 44.1 | 12.0 | 1.5 | 8.0 | 44.3 | 1.4 | 293 | — | — |
| mul: array spec (same architecture) | 7 | 14 | 14628 | 1174 | 253832 / 716813 | 43.7 | 19.0 | 1.7 | 6.8 | 58.7 | 12.0 | 1.7 | 7.0 | 48.2 | 2.1 | heartbeat_limit | 524 | — |
| mul: array spec (same architecture) | 8 | 16 | 19358 | 1550 | 337712 / 953627 | 168 | 23.2 | 2.3 | 5.6 | 75.9 | 14.1 | 1.2 | 9.1 | 55.7 | 2.5 | simp_step_limit | >600 | — |
| mul: array spec (same architecture) | 9 | 18 | 24746 | 1978 | 433500 / 1224053 | >600 | 25.8 | 1.9 | 5.7 | 93.5 | 13.4 | 1.5 | 16.5 | 64.9 | 5.0 | — | — | — |
| mul: array spec (same architecture) | 10 | 20 | 30792 | 2458 | 541196 / 1528091 | skip | 42.5 | 2.7 | 11.0 | 126 | 18.5 | 2.1 | 11.2 | 87.9 | 3.2 | — | — | — |
| mul: array spec (same architecture) | 11 | 22 | 37496 | 2990 | 660800 / 1865741 | skip | 39.7 | 2.9 | 10.5 | 184 | 27.8 | 2.8 | 11.1 | 94.8 | 4.5 | — | — | — |
| mul: array spec (same architecture) | 12 | 24 | 44858 | 3574 | 792312 / 2237003 | skip | 49.4 | 3.6 | 10.7 | 185 | 27.5 | 2.9 | 15.2 | 109 | 5.8 | — | — | — |
| mul: array spec (same architecture) | 13 | 26 | 52878 | 4210 | 935732 / 2641877 | skip | 55.6 | 4.3 | 13.9 | 210 | 30.8 | 3.4 | 13.3 | 121 | 7.5 | — | — | — |
| mul: array spec (same architecture) | 14 | 28 | 61556 | 4898 | 1091060 / 3080363 | skip | 64.5 | 5.0 | 18.1 | 279 | 41.1 | 4.4 | 15.8 | 149 | 9.4 | — | — | — |
| mul: array spec (same architecture) | 15 | 30 | 70892 | 5638 | 1258296 / 3552461 | skip | 78.8 | 5.6 | 15.5 | 271 | 38.4 | 4.4 | 16.3 | 159 | 11.4 | — | — | — |
| mul: array spec (same architecture) | 16 | 32 | 80886 | 6430 | 1437440 / 4058171 | skip | 82.6 | 6.5 | 17.2 | 297 | 39.6 | 4.8 | 17.4 | 168 | 13.9 | — | — | — |

Mutants (must be refuted):

| mutant | spec | prove | CaDiCaL | ABC | Lean (stock) | funnel |
|---|---|--:|--:|--:|--:|---|
| circuits/add12_cla/mutants/no_carry_repeater_6.rsl | add12_cla | refuted 0.7 | refuted 0.1 | refuted 0.0 | refuted 25.9 | — |
| circuits/add12_cla/mutants/no_side_repeater_6.rsl | add12_cla | refuted 0.7 | refuted 0.2 | refuted 0.1 | refuted 25.7 | — |
| circuits/add12_cla/mutants/xor_compare_mode_6.rsl | add12_cla | refuted 0.6 | refuted 0.1 | refuted 0.1 | refuted 26.0 | — |
| circuits/add12_ks/mutants/no_carry_repeater_6.rsl | add12_ks | refuted 0.5 | refuted 0.1 | refuted 0.1 | refuted 24.3 | — |
| circuits/add12_ks/mutants/no_side_repeater_6.rsl | add12_ks | refuted 0.5 | refuted 0.1 | refuted 0.1 | refuted 20.0 | — |
| circuits/add12_ks/mutants/xor_compare_mode_6.rsl | add12_ks | refuted 0.5 | refuted 0.1 | refuted 0.1 | refuted 27.5 | — |
| circuits/add15_cla/mutants/no_carry_repeater_7.rsl | add15_cla | refuted 0.7 | refuted 0.1 | refuted 0.1 | refuted 34.7 | — |
| circuits/add15_cla/mutants/no_side_repeater_7.rsl | add15_cla | refuted 0.8 | refuted 0.1 | refuted 0.1 | refuted 43.9 | — |
| circuits/add15_cla/mutants/xor_compare_mode_7.rsl | add15_cla | refuted 0.4 | refuted 0.1 | refuted 0.1 | refuted 31.3 | — |
| circuits/add15_ks/mutants/no_carry_repeater_7.rsl | add15_ks | refuted 0.6 | refuted 0.1 | refuted 0.1 | refuted 32.0 | — |
| circuits/add15_ks/mutants/no_side_repeater_7.rsl | add15_ks | refuted 0.7 | refuted 0.2 | refuted 0.1 | refuted 30.1 | — |
| circuits/add15_ks/mutants/xor_compare_mode_7.rsl | add15_ks | refuted 0.5 | refuted 0.1 | refuted 0.0 | refuted 30.9 | — |
| circuits/add4_cla/mutants/no_carry_repeater_2.rsl | add4_cla | refuted 0.1 | refuted 0.0 | refuted 0.0 | refuted 3.2 | — |
| circuits/add4_cla/mutants/no_side_repeater_2.rsl | add4_cla | refuted 0.1 | refuted 0.0 | refuted 0.0 | refuted 3.2 | — |
| circuits/add4_cla/mutants/xor_compare_mode_2.rsl | add4_cla | refuted 0.1 | refuted 0.0 | refuted 0.0 | refuted 3.3 | — |
| circuits/add4_ks/mutants/no_carry_repeater_2.rsl | add4_ks | refuted 0.1 | refuted 0.0 | refuted 0.0 | refuted 3.2 | — |
| circuits/add4_ks/mutants/no_side_repeater_2.rsl | add4_ks | refuted 0.1 | refuted 0.0 | refuted 0.0 | refuted 3.2 | — |
| circuits/add4_ks/mutants/xor_compare_mode_2.rsl | add4_ks | refuted 0.1 | refuted 0.0 | refuted 0.0 | refuted 3.2 | — |
| circuits/add8_cla/mutants/no_carry_repeater_4.rsl | add8_cla | refuted 0.2 | refuted 0.0 | refuted 0.0 | refuted 8.4 | — |
| circuits/add8_cla/mutants/no_side_repeater_4.rsl | add8_cla | refuted 0.2 | refuted 0.1 | refuted 0.0 | refuted 8.9 | — |
| circuits/add8_cla/mutants/xor_compare_mode_4.rsl | add8_cla | refuted 0.2 | refuted 0.0 | refuted 0.0 | refuted 9.0 | — |
| circuits/add8_ks/mutants/no_carry_repeater_4.rsl | add8_ks | refuted 0.2 | refuted 0.0 | refuted 0.0 | refuted 9.2 | — |
| circuits/add8_ks/mutants/no_side_repeater_4.rsl | add8_ks | refuted 0.2 | refuted 0.1 | refuted 0.0 | refuted 9.4 | — |
| circuits/add8_ks/mutants/xor_compare_mode_4.rsl | add8_ks | refuted 0.2 | refuted 0.0 | refuted 0.0 | refuted 10.6 | — |
| build/hardmiters_layouts/mul10/mutants/c4_rotated.rsl | mul10 | refuted 16.7 | refuted 2.9 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul10/mutants/no_and_spur.rsl | mul10 | refuted 14.4 | refuted 2.7 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul10/mutants/no_generate_repeater.rsl | mul10 | refuted 12.3 | refuted 6.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul10/mutants/c4_rotated.rsl | mul10_array | refuted 10.8 | refuted 6.9 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul10/mutants/no_and_spur.rsl | mul10_array | refuted 10.1 | refuted 2.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul10/mutants/no_generate_repeater.rsl | mul10_array | refuted 11.9 | refuted 1.2 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul10/mutants/c4_rotated.rsl | mul10_wallace | refuted 10.7 | refuted 3.4 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul10/mutants/no_and_spur.rsl | mul10_wallace | refuted 11.3 | refuted 2.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul10/mutants/no_generate_repeater.rsl | mul10_wallace | refuted 13.5 | refuted 7.2 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul13/mutants/c4_rotated.rsl | mul13 | refuted 24.5 | refuted 1.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul13/mutants/no_and_spur.rsl | mul13 | refuted 28.3 | refuted 9.9 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul13/mutants/no_generate_repeater.rsl | mul13 | refuted 30.4 | refuted 1.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul13/mutants/c4_rotated.rsl | mul13_array | refuted 27.9 | refuted 1.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul13/mutants/no_and_spur.rsl | mul13_array | refuted 29.1 | refuted 4.5 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul13/mutants/no_generate_repeater.rsl | mul13_array | refuted 27.7 | refuted 1.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul13/mutants/c4_rotated.rsl | mul13_wallace | refuted 25.5 | refuted 1.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul13/mutants/no_and_spur.rsl | mul13_wallace | refuted 28.9 | refuted 10.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul13/mutants/no_generate_repeater.rsl | mul13_wallace | refuted 27.6 | refuted 1.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul16/mutants/c4_rotated.rsl | mul16 | refuted 45.0 | refuted 15.7 | refuted 0.2 |  — | — |
| build/hardmiters_layouts/mul16/mutants/no_and_spur.rsl | mul16 | refuted 54.8 | refuted 17.7 | refuted 0.2 |  — | — |
| build/hardmiters_layouts/mul16/mutants/no_generate_repeater.rsl | mul16 | refuted 60.1 | refuted 18.5 | refuted 0.2 |  — | — |
| build/hardmiters_layouts/mul16/mutants/c4_rotated.rsl | mul16_array | refuted 48.2 | refuted 14.9 | refuted 0.2 |  — | — |
| build/hardmiters_layouts/mul16/mutants/no_and_spur.rsl | mul16_array | refuted 49.0 | refuted 3.6 | refuted 0.2 |  — | — |
| build/hardmiters_layouts/mul16/mutants/no_generate_repeater.rsl | mul16_array | refuted 50.6 | refuted 15.7 | refuted 0.2 |  — | — |
| build/hardmiters_layouts/mul16/mutants/c4_rotated.rsl | mul16_wallace | refuted 33.6 | refuted 4.5 | refuted 0.2 |  — | — |
| build/hardmiters_layouts/mul16/mutants/no_and_spur.rsl | mul16_wallace | refuted 49.7 | refuted 8.3 | refuted 0.2 |  — | — |
| build/hardmiters_layouts/mul16/mutants/no_generate_repeater.rsl | mul16_wallace | refuted 36.9 | refuted 6.1 | refuted 0.2 |  — | — |
| circuits/mul3/mutants/c4_rotated.rsl | mul3 | refuted 0.3 | refuted 0.1 | refuted 0.0 | refuted 42.8 | — |
| circuits/mul3/mutants/no_and_spur.rsl | mul3 | refuted 0.2 | refuted 0.1 | refuted 0.0 | refuted 40.6 | — |
| circuits/mul3/mutants/no_generate_repeater.rsl | mul3 | refuted 0.4 | refuted 0.1 | refuted 0.0 | refuted 44.7 | — |
| circuits/mul3/mutants/c4_rotated.rsl | mul3_array | refuted 0.4 | refuted 0.1 | refuted 0.0 | refuted 59.3 | — |
| circuits/mul3/mutants/no_and_spur.rsl | mul3_array | refuted 0.3 | refuted 0.2 | refuted 0.0 | refuted 34.2 | — |
| circuits/mul3/mutants/no_generate_repeater.rsl | mul3_array | refuted 0.4 | refuted 0.1 | refuted 0.1 | refuted 43.8 | — |
| circuits/mul3/mutants/c4_rotated.rsl | mul3_wallace | refuted 0.5 | refuted 0.1 | refuted 0.0 | refuted 53.1 | — |
| circuits/mul3/mutants/no_and_spur.rsl | mul3_wallace | refuted 0.5 | refuted 0.1 | refuted 0.1 | refuted 31.5 | — |
| circuits/mul3/mutants/no_generate_repeater.rsl | mul3_wallace | refuted 0.4 | refuted 0.1 | refuted 0.0 | refuted 39.3 | — |
| circuits/mul4/mutants/c4_rotated.rsl | mul4 | refuted 1.0 | refuted 0.5 | refuted 0.0 | refuted 166 | — |
| circuits/mul4/mutants/no_and_spur.rsl | mul4 | refuted 0.6 | refuted 0.3 | refuted 0.0 | refuted 89.6 | — |
| circuits/mul4/mutants/no_generate_repeater.rsl | mul4 | refuted 0.6 | refuted 0.3 | refuted 0.0 | refuted 179 | — |
| circuits/mul4/mutants/c4_rotated.rsl | mul4_array | refuted 1.0 | refuted 0.4 | refuted 0.1 | refuted 205 | — |
| circuits/mul4/mutants/no_and_spur.rsl | mul4_array | refuted 1.0 | refuted 0.5 | refuted 0.0 | refuted 97.6 | — |
| circuits/mul4/mutants/no_generate_repeater.rsl | mul4_array | refuted 0.7 | refuted 0.4 | refuted 0.0 | refuted 109 | — |
| circuits/mul4/mutants/c4_rotated.rsl | mul4_wallace | refuted 1.1 | refuted 0.2 | refuted 0.0 | refuted 154 | — |
| circuits/mul4/mutants/no_and_spur.rsl | mul4_wallace | refuted 0.6 | refuted 0.2 | refuted 0.0 | refuted 117 | — |
| circuits/mul4/mutants/no_generate_repeater.rsl | mul4_wallace | refuted 0.7 | refuted 0.1 | refuted 0.0 | refuted 112 | — |
| build/hardmiters_layouts/mul5/mutants/c4_rotated.rsl | mul5 | refuted 1.1 | refuted 0.2 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul5/mutants/no_and_spur.rsl | mul5 | refuted 1.2 | refuted 0.6 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul5/mutants/no_generate_repeater.rsl | mul5 | refuted 1.2 | refuted 0.2 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul5/mutants/c4_rotated.rsl | mul5_array | refuted 1.2 | refuted 0.2 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul5/mutants/no_and_spur.rsl | mul5_array | refuted 1.2 | refuted 0.2 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul5/mutants/no_generate_repeater.rsl | mul5_array | refuted 1.1 | refuted 0.2 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul5/mutants/c4_rotated.rsl | mul5_wallace | refuted 1.2 | refuted 0.2 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul5/mutants/no_and_spur.rsl | mul5_wallace | refuted 1.2 | refuted 0.5 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul5/mutants/no_generate_repeater.rsl | mul5_wallace | refuted 1.2 | refuted 0.2 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul6/mutants/c4_rotated.rsl | mul6 | refuted 2.1 | refuted 1.5 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul6/mutants/no_and_spur.rsl | mul6 | refuted 2.3 | refuted 0.9 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul6/mutants/no_generate_repeater.rsl | mul6 | refuted 2.2 | refuted 1.1 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul6/mutants/c4_rotated.rsl | mul6_array | refuted 2.0 | refuted 1.1 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul6/mutants/no_and_spur.rsl | mul6_array | refuted 2.1 | refuted 0.7 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul6/mutants/no_generate_repeater.rsl | mul6_array | refuted 2.0 | refuted 1.2 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul6/mutants/c4_rotated.rsl | mul6_wallace | refuted 2.0 | refuted 0.4 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul6/mutants/no_and_spur.rsl | mul6_wallace | refuted 2.2 | refuted 0.6 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul6/mutants/no_generate_repeater.rsl | mul6_wallace | refuted 2.0 | refuted 0.5 | refuted 0.0 |  — | — |
| build/hardmiters_layouts/mul7/mutants/c4_rotated.rsl | mul7 | refuted 3.3 | refuted 0.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul7/mutants/no_and_spur.rsl | mul7 | refuted 3.6 | refuted 0.9 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul7/mutants/no_generate_repeater.rsl | mul7 | refuted 3.5 | refuted 0.4 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul7/mutants/c4_rotated.rsl | mul7_array | refuted 3.5 | refuted 0.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul7/mutants/no_and_spur.rsl | mul7_array | refuted 3.0 | refuted 1.0 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul7/mutants/no_generate_repeater.rsl | mul7_array | refuted 2.8 | refuted 0.4 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul7/mutants/c4_rotated.rsl | mul7_wallace | refuted 3.5 | refuted 0.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul7/mutants/no_and_spur.rsl | mul7_wallace | refuted 3.1 | refuted 1.0 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul7/mutants/no_generate_repeater.rsl | mul7_wallace | refuted 3.4 | refuted 0.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul8/mutants/c4_rotated.rsl | mul8 | refuted 5.5 | refuted 0.9 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul8/mutants/no_and_spur.rsl | mul8 | refuted 6.2 | refuted 1.1 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul8/mutants/no_generate_repeater.rsl | mul8 | refuted 5.5 | refuted 1.9 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul8/mutants/c4_rotated.rsl | mul8_array | refuted 5.3 | refuted 0.7 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul8/mutants/no_and_spur.rsl | mul8_array | refuted 5.5 | refuted 1.5 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul8/mutants/no_generate_repeater.rsl | mul8_array | refuted 5.1 | refuted 4.6 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul8/mutants/c4_rotated.rsl | mul8_wallace | refuted 5.5 | refuted 3.3 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul8/mutants/no_and_spur.rsl | mul8_wallace | refuted 5.1 | refuted 0.8 | refuted 0.1 |  — | — |
| build/hardmiters_layouts/mul8/mutants/no_generate_repeater.rsl | mul8_wallace | refuted 5.2 | refuted 2.5 | refuted 0.1 |  — | — |
