# Experiment 5: weak carry-chain faults (exp-weak)

Every number below comes from `results/exp_weak/runs/*.json` (written by `tools/exp_weak.py run`). Marks: (proof) Yosys/CaDiCaL/funnel verdicts, (cosim) engine runs, (enum) exhaustive enumeration of the miter, (manual) analytic derivations. Intervals are exact Clopper-Pearson 95%; the sampling unit is a faulty layout.

Faulty layouts: 45 at widths [12, 13, 14] (cut 12, no_cin 3, no_notx 12, no_rep 12, rev_rep 6). Fault-free layouts of the same architecture: 6. Activation probability p: 2^-16 to 2^-10 (exact from full enumeration where the miter has at most 32 inputs, else the analytic value). Model check: exact p equals the analytic value for 45/45 faults with an enumeration.

## 1. Fault-free layouts (the architecture must be ACCEPTed)

| layout | gate | prove | certify | lean | gate co-sim | any method flags a bug | gate wall |
|---|---|---|---|---|---|---|---|
| skip12_ok1 | ACCEPT | 0.42 s | 5.24 s | 20.93 s | agree | none | 55.68 s |
| skip12_ok2 | ACCEPT | 0.44 s | 5.81 s | 20.73 s | agree | none | 55.77 s |
| skip13_ok1 | ACCEPT | 0.49 s | 5.61 s | 23.43 s | agree | none | 60.95 s |
| skip13_ok2 | ACCEPT | 0.49 s | 6.00 s | 23.23 s | agree | none | 61.66 s |
| skip14_ok1 | ACCEPT | 0.52 s | 6.08 s | 26.99 s | agree | none | 67.17 s |
| skip14_ok2 | ACCEPT | 0.51 s | 5.99 s | 27.08 s | agree | none | 67.20 s |

Architecture usable: **yes, all 6 fault-free layouts that the engine can simulate get ACCEPT**.

## 2. Detection by method (faulty layouts)

Time = median over faulty layouts of the method's own time. `+ front end` adds what the method needs before it can start (graph extraction, ports, AIGER export, AIG hashing); engine runs need none. False alarms = fault-free layouts flagged.

| method | detected | rate | 95% CI | median time | + front end | false alarms |
|---|---|---|---|---|---|---|
| gate co-simulation (2n+2 structured + 4096 random) | 25/45 | 56% | [40, 70]% | 10.23 s | 10.23 s | 0/6 |
| S1: zero, ones, walking 1, walking 0 | 0/45 | 0% | [0, 8]% | 0.09 s | 0.09 s | 0/6 |
| S2: S1 + all 2-hot and 2-cold | 0/45 | 0% | [0, 8]% | 1.03 s | 1.03 s | 0/6 |
| S3 (extra): all-propagate patterns, one bit flipped | 45/45 | 100% | [92, 100]% | 0.62 s | 0.62 s | 0/6 |
| random 10^5 (bit-parallel) | 44/45 | 98% | [88, 100]% | 7.0 ms | 2.51 s | 0/6 |
| random 10^6 (bit-parallel) | 45/45 | 100% | [92, 100]% | 0.03 s | 2.54 s | 0/6 |
| random 10^7 (bit-parallel) | 45/45 | 100% | [92, 100]% | 0.35 s | 2.84 s | 0/6 |
| enumeration, stop at first counterexample | 45/45 | 100% | [92, 100]% | 0.04 s | 2.63 s | 0/6 |
| full enumeration 2^n (bit-parallel) | 45/45 | 100% | [92, 100]% | 4.26 s | 6.90 s | 0/6 |
| ABC &cec | 45/45 | 100% | [92, 100]% | 0.03 s | 2.53 s | 0/6 |
| ABC dcec (extra) | 45/45 | 100% | [92, 100]% | 0.06 s | 2.57 s | 0/6 |
| Yosys sat -prove | 45/45 | 100% | [92, 100]% | 0.40 s | 0.48 s | 0/6 |
| CaDiCaL SAT on the certificate CNF | 45/45 | 100% | [92, 100]% | 2.69 s | 2.76 s | 0/6 |
| funnel (verify.py): REJECT with counterexample | 45/45 | 100% | [92, 100]% | 0.49 s | 0.49 s | 0/6 |

## 3. Faults that pass the tests and are still refuted by the proof

A fault passes a tier when none of its members detects it. `refuted` = the funnel's prove stage fails with a counterexample that, replayed on the engine, gives engine != spec (proof + cosim). Layouts above 32 inputs have no engine, so only the R tiers (random vectors alone) cover them and their counterexamples are not replayed (proof only).

| tier | passes | refuted by the proof with an engine-confirmed counterexample | full enumeration finds | ABC &cec finds | Yosys sat finds | median proof time | median full enumeration | median ABC |
|---|---|---|---|---|---|---|---|---|
| T0: gate co-sim + S1 + S2 | 20/45 | 20/20 | 20/20 | 20/20 | 20/20 | 0.49 s | 17.44 s | 0.03 s |
| T1: T0 + random 10^5 | 1/45 | 1/1 | 1/1 | 1/1 | 1/1 | 0.51 s | 17.65 s | 0.08 s |
| T2: T0 + random 10^6 | 0/45 | 0/0 | 0/0 | 0/0 | 0/0 | - | - | - |
| T3: T0 + random 10^7 | 0/45 | 0/0 | 0/0 | 0/0 | 0/0 | - | - | - |
| T4: T0 + random 10^5, 10^6, 10^7 | 0/45 | 0/0 | 0/0 | 0/0 | 0/0 | - | - | - |
| R5: random 10^5 alone | 1/45 | 1/1 | 1/1 | 1/1 | 1/1 | 0.51 s | 17.65 s | 0.08 s |
| R6: random 10^6 alone | 0/45 | 0/0 | 0/0 | 0/0 | 0/0 | - | - | - |
| R7: random 10^7 alone | 0/45 | 0/0 | 0/0 | 0/0 | 0/0 | - | - | - |

## 4. Detection against the exact activation probability p

`exp` = mean of 1-(1-p)^k over the group (analytic, k = vectors); it is what an ideal uniform sampler would detect. The gate's own vector set is fixed, so its column is one deterministic trial per layout.

| p | faults | gate co-sim (exp) | S1 / S2 / S3 | random 10^5 (exp) | 10^6 (exp) | 10^7 (exp) | enum | ABC | proof |
|---|---|---|---|---|---|---|---|---|---|
| 2^-10 | 6 | 6 (5.9) | 0 / 0 / 6 | 6 (6.0) | 6 (6.0) | 6 (6.0) | 6 | 6 | 6 |
| 2^-11 | 7 | 7 (6.1) | 0 / 0 / 7 | 7 (7.0) | 7 (7.0) | 7 (7.0) | 7 | 7 | 7 |
| 2^-12 | 8 | 6 (5.1) | 0 / 0 / 8 | 8 (8.0) | 8 (8.0) | 8 (8.0) | 8 | 8 | 8 |
| 2^-13 | 7 | 3 (2.8) | 0 / 0 / 7 | 7 (7.0) | 7 (7.0) | 7 (7.0) | 7 | 7 | 7 |
| 2^-14 | 8 | 1 (1.8) | 0 / 0 / 8 | 8 (8.0) | 8 (8.0) | 8 (8.0) | 8 | 8 | 8 |
| 2^-15 | 5 | 2 (0.6) | 0 / 0 / 5 | 5 (4.8) | 5 (5.0) | 5 (5.0) | 5 | 5 | 5 |
| 2^-16 | 4 | 0 (0.2) | 0 / 0 / 4 | 3 (3.1) | 4 (4.0) | 4 (4.0) | 4 | 4 | 4 |

Random budgets over all seeds (independent runs; layouts are not independent of each other's p): 10^5: 220/225 runs detect; 10^6: 225/225 runs detect; 10^7: 225/225 runs detect.

## 5. Median time by width

| width | inputs | gate co-simulation | random 10^7 | full enumeration 2^n | ABC &cec | Yosys sat -prove | CaDiCaL SAT on the certificate CNF | funnel |
|---|---|---|---|---|---|---|---|---|
| 12 | 25 | 9.41 s | 0.32 s | 0.98 s | 0.03 s | 0.39 s | 2.56 s | 0.46 s |
| 13 | 27 | 10.14 s | 0.35 s | 4.24 s | 0.03 s | 0.41 s | 2.72 s | 0.50 s |
| 14 | 29 | 10.65 s | 0.37 s | 17.77 s | 0.03 s | 0.41 s | 2.67 s | 0.50 s |

Fault-free layouts (nothing to find): full enumeration vs the certified ACCEPT route.

| layout | full enumeration | ABC &cec | Yosys sat | prove + certify (funnel) | gate wall |
|---|---|---|---|---|---|
| skip12_ok1 | 0.97 s | 0.23 s | 0.48 s | 5.66 s | 55.68 s |
| skip12_ok2 | 0.95 s | 0.24 s | 0.45 s | 6.24 s | 55.77 s |
| skip13_ok1 | 4.49 s | 0.27 s | 0.49 s | 6.10 s | 60.95 s |
| skip13_ok2 | 4.42 s | 0.27 s | 0.48 s | 6.48 s | 61.66 s |
| skip14_ok1 | 18.52 s | 0.29 s | 0.53 s | 6.60 s | 67.17 s |
| skip14_ok2 | 18.27 s | 0.29 s | 0.50 s | 6.50 s | 67.20 s |

## 6. Checks

- Counterexamples confirmed on the engine (engine != spec on the prove counterexample, the first enumeration counterexample and up to 8 random hits): 45/45 faulty layouts the engine can run (0 layouts have more than 32 inputs).
- Engine co-simulation agrees with the gate's own co-simulation verdict on 51/51 layouts.
- Every method agrees on the verdict for all layouts where it decided: yes.
- Random hits of the 10^7 budget over all seeds against N*p: max |z| = 2.8 over 45 faulty layouts (Poisson z-score; validates p where no enumeration exists).
- Median front end (graph extraction, subset, ports): 0.07 s; the cone of the miter has 27 inputs and 4026 AND gates (median).
- Hosts: ip-private; 1-minute load average at layout start: median 12.44, max 13.55. Timings are wall clock on a shared box: read ratios, not absolute values.
