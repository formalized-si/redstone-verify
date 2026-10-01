# Experiment 5, extension: the same faults beyond 14 bits (exp-weak wide)

Every number below comes from `results/exp_weak/wide/runs/*.json` (written by `tools/exp_weak.py run`). Marks: (proof) Yosys/CaDiCaL/funnel verdicts, (cosim) engine runs, (enum) exhaustive enumeration of the miter, (manual) analytic derivations. Intervals are exact Clopper-Pearson 95%; the sampling unit is a faulty layout.

Faulty layouts: 24 at widths [15, 16, 18, 20, 22, 24] (cut 6, no_cin 6, no_notx 6, no_rep 6). Fault-free layouts of the same architecture: 6. Activation probability p: 2^-26 to 2^-15 (exact from full enumeration where the miter has at most 32 inputs, else the analytic value). Model check: exact p equals the analytic value for 4/4 faults with an enumeration.

## 1. Fault-free layouts (the architecture must be ACCEPTed)

| layout | gate | prove | certify | lean | gate co-sim | any method flags a bug | gate wall |
|---|---|---|---|---|---|---|---|
| skip15_ok1 | ACCEPT | 0.51 s | 5.83 s | 27.84 s | agree | none | 69.60 s |
| skip16_ok1 | REJECT | 0.54 s | 6.52 s | 29.25 s | n/a (33 inputs) | none | 36.45 s |
| skip18_ok1 | REJECT | 0.64 s | 7.21 s | 38.91 s | n/a (37 inputs) | none | 46.91 s |
| skip20_ok1 | REJECT | 0.75 s | 11.83 s | 43.15 s | n/a (41 inputs) | none | 55.89 s |
| skip22_ok1 | REJECT | 0.74 s | 12.10 s | 51.14 s | n/a (45 inputs) | none | 64.14 s |
| skip24_ok1 | REJECT | 0.87 s | 12.78 s | 62.44 s | n/a (49 inputs) | none | 76.25 s |

Architecture usable: **yes, all 1 fault-free layouts that the engine can simulate get ACCEPT**.
The other 5 have more than 32 inputs: `rsv cosim` cannot run them, so the gate cannot issue ACCEPT. Their prove, certify and Lean stages pass for 5/5 (proof + certificate).

## 2. Detection by method (faulty layouts)

Time = median over faulty layouts of the method's own time. `+ front end` adds what the method needs before it can start (graph extraction, ports, AIGER export, AIG hashing); engine runs need none. False alarms = fault-free layouts flagged.

| method | detected | rate | 95% CI | median time | + front end | false alarms |
|---|---|---|---|---|---|---|
| gate co-simulation (2n+2 structured + 4096 random) | 0/4 | 0% | [0, 60]% | 11.43 s | 11.43 s | 0/6 |
| S1: zero, ones, walking 1, walking 0 | 0/4 | 0% | [0, 60]% | 0.10 s | 0.10 s | 0/6 |
| S2: S1 + all 2-hot and 2-cold | 0/4 | 0% | [0, 60]% | 1.46 s | 1.46 s | 0/6 |
| S3 (extra): all-propagate patterns, one bit flipped | 4/4 | 100% | [40, 100]% | 0.88 s | 0.88 s | 0/6 |
| random 10^5 (bit-parallel) | 8/24 | 33% | [16, 55]% | 9.9 ms | 3.76 s | 0/6 |
| random 10^6 (bit-parallel) | 14/24 | 58% | [37, 78]% | 0.05 s | 3.80 s | 0/6 |
| random 10^7 (bit-parallel) | 21/24 | 88% | [68, 97]% | 0.51 s | 4.26 s | 0/6 |
| enumeration, stop at first counterexample | 4/4 | 100% | [40, 100]% | 0.05 s | 2.98 s | 0/6 |
| full enumeration 2^n (bit-parallel) | 4/4 | 100% | [40, 100]% | 78.29 s | 81.10 s | 0/6 |
| ABC &cec | 24/24 | 100% | [86, 100]% | 0.22 s | 3.93 s | 0/6 |
| ABC dcec (extra) | 24/24 | 100% | [86, 100]% | 0.07 s | 3.82 s | 0/6 |
| Yosys sat -prove | 24/24 | 100% | [86, 100]% | 0.72 s | 0.82 s | 0/6 |
| CaDiCaL SAT on the certificate CNF | 24/24 | 100% | [86, 100]% | 4.14 s | 4.24 s | 0/6 |
| funnel (verify.py): REJECT with counterexample | 24/24 | 100% | [86, 100]% | 0.78 s | 0.78 s | 0/6 |

## 3. Faults that pass the tests and are still refuted by the proof

A fault passes a tier when none of its members detects it. `refuted` = the funnel's prove stage fails with a counterexample that, replayed on the engine, gives engine != spec (proof + cosim). Layouts above 32 inputs have no engine, so only the R tiers (random vectors alone) cover them and their counterexamples are not replayed (proof only).

| tier | passes | refuted by the proof with an engine-confirmed counterexample | full enumeration finds | ABC &cec finds | Yosys sat finds | median proof time | median full enumeration | median ABC |
|---|---|---|---|---|---|---|---|---|
| T0: gate co-sim + S1 + S2 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 0.58 s | 78.29 s | 0.29 s |
| T1: T0 + random 10^5 | 1/4 | 1/1 | 1/1 | 1/1 | 1/1 | 0.56 s | 78.17 s | 0.14 s |
| T2: T0 + random 10^6 | 0/4 | 0/0 | 0/0 | 0/0 | 0/0 | - | - | - |
| T3: T0 + random 10^7 | 0/4 | 0/0 | 0/0 | 0/0 | 0/0 | - | - | - |
| T4: T0 + random 10^5, 10^6, 10^7 | 0/4 | 0/0 | 0/0 | 0/0 | 0/0 | - | - | - |
| R5: random 10^5 alone | 16/24 | 16/16 | 1/1 | 16/16 | 16/16 | 0.93 s | 78.17 s | 0.22 s |
| R6: random 10^6 alone | 10/24 | 10/10 | n/a (> 32 inputs) | 10/10 | 10/10 | 0.97 s | - | 0.31 s |
| R7: random 10^7 alone | 3/24 | 3/3 | n/a (> 32 inputs) | 3/3 | 3/3 | 1.00 s | - | 0.48 s |

## 4. Detection against the exact activation probability p

`exp` = mean of 1-(1-p)^k over the group (analytic, k = vectors); it is what an ideal uniform sampler would detect. The gate's own vector set is fixed, so its column is one deterministic trial per layout.

| p | faults | gate co-sim (exp) | S1 / S2 / S3 | random 10^5 (exp) | 10^6 (exp) | 10^7 (exp) | enum | ABC | proof |
|---|---|---|---|---|---|---|---|---|---|
| 2^-15 | 2 | 0 (0.2) | 0 / 0 / 2 | 2 (1.9) | 2 (2.0) | 2 (2.0) | 2 | 2 | 2 |
| 2^-16 | 3 | 0 (0.2) | 0 / 0 / 1 | 2 (2.3) | 3 (3.0) | 3 (3.0) | 1 | 3 | 3 |
| 2^-17 | 2 | 0 (0.1) | 0 / 0 / 1 | 2 (1.1) | 2 (2.0) | 2 (2.0) | 1 | 2 | 2 |
| 2^-18 | 3 | n/a (0.0) | n/a / n/a / n/a | 2 (1.0) | 3 (2.9) | 3 (3.0) | n/a | 3 | 3 |
| 2^-19 | 1 | n/a (0.0) | n/a / n/a / n/a | 0 (0.2) | 1 (0.9) | 1 (1.0) | n/a | 1 | 1 |
| 2^-20 | 3 | n/a (0.0) | n/a / n/a / n/a | 0 (0.3) | 2 (1.8) | 3 (3.0) | n/a | 3 | 3 |
| 2^-21 | 1 | n/a (0.0) | n/a / n/a / n/a | 0 (0.0) | 0 (0.4) | 1 (1.0) | n/a | 1 | 1 |
| 2^-22 | 3 | n/a (0.0) | n/a / n/a / n/a | 0 (0.1) | 1 (0.6) | 3 (2.7) | n/a | 3 | 3 |
| 2^-23 | 1 | n/a (0.0) | n/a / n/a / n/a | 0 (0.0) | 0 (0.1) | 1 (0.7) | n/a | 1 | 1 |
| 2^-24 | 3 | n/a (0.0) | n/a / n/a / n/a | 0 (0.0) | 0 (0.2) | 1 (1.3) | n/a | 3 | 3 |
| 2^-25 | 1 | n/a (0.0) | n/a / n/a / n/a | 0 (0.0) | 0 (0.0) | 1 (0.3) | n/a | 1 | 1 |
| 2^-26 | 1 | n/a (0.0) | n/a / n/a / n/a | 0 (0.0) | 0 (0.0) | 0 (0.1) | n/a | 1 | 1 |

Random budgets over all seeds (independent runs; layouts are not independent of each other's p): 10^5: 39/120 runs detect; 10^6: 72/120 runs detect; 10^7: 104/120 runs detect.

## 5. Median time by width

| width | inputs | gate co-simulation | random 10^7 | full enumeration 2^n | ABC &cec | Yosys sat -prove | CaDiCaL SAT on the certificate CNF | funnel |
|---|---|---|---|---|---|---|---|---|
| 15 | 31 | 11.43 s | 0.40 s | 78.29 s | 0.29 s | 0.53 s | 3.17 s | 0.58 s |
| 16 | 33 | - | 0.43 s | - | 0.03 s | 0.56 s | 3.41 s | 0.70 s |
| 18 | 37 | - | 0.48 s | - | 0.17 s | 0.65 s | 3.79 s | 0.75 s |
| 20 | 41 | - | 0.54 s | - | 0.20 s | 0.76 s | 4.17 s | 0.84 s |
| 22 | 45 | - | 0.59 s | - | 0.30 s | 0.83 s | 4.61 s | 0.99 s |
| 24 | 49 | - | 0.64 s | - | 0.48 s | 0.88 s | 5.11 s | 1.04 s |

Fault-free layouts (nothing to find): full enumeration vs the certified ACCEPT route.

| layout | full enumeration | ABC &cec | Yosys sat | prove + certify (funnel) | gate wall |
|---|---|---|---|---|---|
| skip15_ok1 | 77.70 s | 0.31 s | 0.57 s | 6.34 s | 69.60 s |
| skip16_ok1 | n/a | 0.32 s | 0.50 s | 7.06 s | 36.45 s |
| skip18_ok1 | n/a | 0.36 s | 0.60 s | 7.85 s | 46.91 s |
| skip20_ok1 | n/a | 0.41 s | 0.83 s | 12.58 s | 55.89 s |
| skip22_ok1 | n/a | 0.45 s | 0.80 s | 12.84 s | 64.14 s |
| skip24_ok1 | n/a | 0.51 s | 1.08 s | 13.64 s | 76.25 s |

## 6. Checks

- Counterexamples confirmed on the engine (engine != spec on the prove counterexample, the first enumeration counterexample and up to 8 random hits): 4/4 faulty layouts the engine can run (20 layouts have more than 32 inputs).
- Engine co-simulation agrees with the gate's own co-simulation verdict on 5/5 layouts.
- Every method agrees on the verdict for all layouts where it decided: yes.
- Random hits of the 10^7 budget over all seeds against N*p: max |z| = 1.6 over 24 faulty layouts (Poisson z-score; validates p where no enumeration exists).
- Median front end (graph extraction, subset, ports): 0.09 s; the cone of the miter has 39.0 inputs and 5899.0 AND gates (median).
- Hosts: ip-private; 1-minute load average at layout start: median 12.87, max 14.32. Timings are wall clock on a shared box: read ratios, not absolute values.
