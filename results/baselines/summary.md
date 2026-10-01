# Testing baselines vs the proof, re-run on the LRAT funnel (tools/baselines.py, 2026-09-28 evening)

This study replaces the epoch-0.1 one (now in `epoch01/`). That study measured the funnel at commit
e4a1f89: ABC `write_cnf` + DRAT certificate, and co-simulation above 16 inputs with random vectors
only.

- **Funnel.**
  - `tools/verify.py` with the LRAT certify stage: Tseitin CNF by `aig2cnf.py`, CaDiCaL LRAT,
    rup_check + lrat-check + cake_lpr. Its sha256 is in `killrate.json`.
  - That sha256 is of the version before commit cc01b59, which only bounds the Icarus run of the
    co-simulation stage. The baselines' front end does not run that stage.
  - `rsv` with the new co-simulation vector set: 2n+2 structured + 4096 random vectors above 16
    inputs.
- **Mutants.** 667 mutants, every one refuted by the proof:
  - the same 289 wide bus mutants (or17, or24, and24 seeds) as in epoch 0.1, rebuilt from their
    `results/mutants` records;
  - the same 210 small mutants (15 per ≤5-input layout), rebuilt the same way;
  - all 48 shipped mutants (`circuits/*/mutants`), including the adder, eq and mul ones;
  - a fresh sample of the add15 seed (31 inputs): the first 60 refuted single-block mutants in the
    order `tools/mutate.py --seed 1` samples them. This took 95 candidates (20 invalid, 15
    equivalent).
  - a fresh sample of the eq16 seed (32 inputs), chosen the same way. This took 87 candidates (18
    invalid, 9 equivalent).
- **Machine.** Apple M4, 10 cores, shared with other agents' jobs. Each part ran with 5 worker
  processes.
  - The 1-minute load average at job start/end had median 31 and range 27–138.
  - Every time below is a single run under that load, so read it as an order of magnitude only.

## 1. Detection by circuit family

The table shows detected mutants against refuted ones.
- "cosim" is the funnel's co-simulation vector set, run on the vanilla-port engine.
- At n ≤ 16, "random" and "cosim" both run all 2^n vectors.
- "Wide" means more than 16 inputs.

| mutants | n | refuted | random-4096 | S1 (2n+2) | S2 | funnel cosim (S1 + random) | bit-par. model | ABC `&cec` | proof | certify (LRAT) |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| bus, sampled (or17, or24, and24) | 17–24 | 289 | 125 | 289 | 289 | 289 | 289 | 289 | 289 | 289 |
| adder, sampled (add15) | 31 | 60 | **60** | **58** | 60 | 60 | 60 | 60 | 60 | 60 |
| eq, sampled (eq16) | 32 | 60 | **13** | 60 | 60 | 60 | 60 | 60 | 60 | 60 |
| gates, sampled (≤5 inputs) | 1–5 | 210 | 210 | 210 | 210 | 210 | 210 | 210 | 210 | 210 |
| shipped bus (or17 … and32) | 17–32 | 11 | 3 | 11 | 11 | 11 | 11 | 11 | 11 | 11 |
| shipped adders, wide (add8, add12, add15) | 17–31 | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 |
| shipped eq, wide (eq12, eq16) | 24–32 | 8 | 2 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| shipped, small (add4, eq8, mul2, and2) | 2–16 | 14 | 14 | 14 | 14 | 14 | 14 | 14 | 14 | 14 |
| **all wide** | 17–32 | 443 | 218 | 441 | 443 | **443** | 443 | 443 | 443 | 443 |
| **all** | 1–32 | 667 | 442 | 665 | 667 | **667** | 667 | 667 | 667 | 667 |

- `dcec` gives the same verdicts as `&cec` everywhere.
- `tables.md` has the full per-group tables: median and maximum times, the structured families, and
  the shipped mutants one by one.

## 2. The new co-simulation and the shipped mutants

- **Random alone misses 14 of the 48 shipped mutants:**
  - 8 bus repeater drops: or17, or24, both or32, and24/no_repeater_0, and32/no_repeater_0..2;
  - 2 of the 4 eq12 mutants: no_side_repeater_7, xor_compare_mode_6;
  - all 4 eq16 mutants.
- **The funnel's co-simulation now catches all 14.** Each fails on at least one structured vector
  (`failing_by_part` in the records).
- **`make suite` confirms this.** Before the change, these 14 were the mutants reported as "tests
  PASS, proof FAILS"; now every mutant is reported as "tests fail too".
- **The other 34 shipped mutants were already caught by random.** This covers all 20 adder mutants,
  all mul2 mutants, the eq8 mutants, and the and2 mutant.

## 3. Structured and random vectors miss different bugs

- **eq16: random misses 47 of 60.**
  - An equality comparator outputs 1 only when a = b, and with 32 inputs 4096 uniform vectors
    almost never draw such a vector.
  - The first counterexample of each escape, in counting order, has at most 3 inputs on.
  - For 33 of the 47, all-zero or all-one alone is a counterexample.
  - S1 catches all 60.
- **add15: S1 misses 2 of 60.**
  - The two mutants: a torch replaced by a comparator (`tS → cN` at row 10, column 164) and a wire
    replaced by a repeater (`w → r1W` at row 11, column 125).
  - Their first counterexamples in counting order need a carry through 9–12 bits, e.g. a0..a11 and
    b0 on. S1 contains no such vector.
  - About 500 of the 4096 random vectors fail on each, so random catches both.
  - S2 (2-hot/2-cold) catches both too.
- **S1 + random together catch all 667 refuted mutants.** That is the set the funnel's co-simulation
  now runs; no single test family does this alone.
- **The bus benchmark still suits structured tests.** Random misses 164 of the 289 bus mutants
  (157.6 expected over random seeds; 81 fail on a single vector), while S1 kills all 289.
- **The constructed `match12or3` circuit (epoch-0.1 study) still escapes S1, S2 and random.** It was
  not re-run, since its verdicts do not depend on the certificate path.

## 4. Cost (median per mutant, single runs under load 27–138)

| mutants | random | S1 | cosim | bit-par. model (to 1st cex) | `&cec` | proof | certify (LRAT) | front end |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| bus, sampled | 1.97 s | 0.08 s | 2.0 s | 0.011 s | 0.06 s | 0.08 s | 0.44 s | 0.83 s |
| add15, sampled | 47 s | 0.28 s | 49 s | 1.0 s (max 279 s) | 0.07 s | 2.0 s | 8.2 s | 9.9 s |
| eq16, sampled | 17.5 s | 0.13 s | 16.7 s | 0.42 s (max 299 s) | 0.10 s | 0.59 s | 2.3 s | 3.2 s |
| shipped, all | 18.8 s | 0.12 s | 22 s | 0.07 s (max 225 s) | 0.06 s | 0.52 s | 2.2 s | 3.9 s |

- **The certify column is now the LRAT stage.**
  - For a refuted mutant it covers AIGER export, the Tseitin CNF and CaDiCaL's SAT answer; there is
    no proof to check.
  - On the bus mutants it takes 0.44 s against 0.28 s in epoch 0.1, under higher load.
  - Nothing is optimised away before the solver. The certificate AIG has a median of 1,756 AND
    gates for the or17 mutants and 51,296 for add15.
- **`timing_lrat.json` has repeated timings of proof and certificate.**
  - It covers the five bus seeds, add15 and eq16, plus one shipped mutant each, with 5 runs at load
    30–49.
  - Medians on the accepted seeds: or32 1.23 s, and32 1.65 s, eq16 11.9 s, add15 29.6 s.
  - `results/bench.json` has add15 at 5.2 s for proof plus certificate. The gap is load, so an idle
    re-timing is still needed.
- **Bit-parallel enumeration and ABC use the certificate's own miter.** They read `miter.aag` after
  structural hashing, cut to the output cone.
  - The median cone has 166 AND gates for the or17 mutants and 4,407 for add15.
  - On the or32 and add15 seeds, the hashed certificate AIG has exactly as many AND gates as the
    hashed Yosys-optimised AIG that epoch 0.1 used: 703 and 4,454.
  - The certificate AIG's thousands of unused free inputs fall outside the cone.
  - Enumeration takes up to 5 minutes when the first counterexample comes late in counting order.
- **Engine time dominates every engine method.**
  - At 31–32 inputs, 4096 vectors take 17–49 s.
  - The structured part adds 2n+2 = 36–66 vectors to the 4096, i.e. at most 1.6 % more engine time
    in the funnel.
  - For eq8 (16 inputs, exhaustive), each engine method takes 4–5 minutes under this load.

## 5. Consistency with epoch 0.1

- **Every shared verdict is identical: 4,584 of 4,584.** This covers every mutant both studies ran
  (the 499 records and the 11 old shipped mutants) and every method both used: random, S1, S2,
  bit-parallel, bit-parallel full, `dcec`, `&cec`, proof and certificate.
- **Exact failing-vector counts also agree.** For example, both give 157.6 expected random misses on
  the bus mutants.

What changed in the methods:
- `cert` calls `verify.certify` (the LRAT pipeline) instead of ABC `write_cnf` + DRAT.
- `bitsim` and ABC read the certificate's `miter.aag`, hashed and cut to its output cone, instead of
  an AIG from `prep; opt`.
- `random` is `rsv cosim --random-only`: the same xorshift vectors, now without duplicates.
- `cosim` is a new method: the funnel's co-simulation set.
- The front end runs verify.py without its own co-simulation stage, which the `cosim` and `random`
  methods measure instead. On add15 that stage alone would cost more than all the other methods
  together.
- `exh_engine` was not run. Epoch 0.1 has it for or17: 115/115, 28 s per mutant when idle, about
  90 s under this load.

## 6. The paper

`paper/gen.py` now generates Table IV (`tab_baselines.tex`) and the first half of the "Testing
baselines" paragraph (`baselines_sentence.tex`) from `killrate.json`.

- **Table IV** has 8 methods. Its columns are the number detected among the bus (289), add31 (60),
  eq32 (60) and shipped (48) mutants, plus the median time for the bus mutants and for the 31–32
  input ones.
- **The caption** now says what each group is. It also defines the structured set and the
  co-simulation set and gives the load range.
- **The sentence** is built from the data, and asserts every fact it states:
  - random misses 164/289 bus and 47/60 eq16 mutants;
  - S1 kills those, but misses 2/60 add15 mutants, which random catches;
  - the funnel's co-simulation runs both sets and catches the 14 shipped random escapes;
  - bit-parallel enumeration detects everything, 0.42–1.0 s median at 31–32 inputs;
  - `&cec` decides every miter in under 1 s;
  - proof + LRAT certificate take 0.53 s per bus mutant and 2.9–10 s at 31–32 inputs.

Edits still needed by hand in `paper/main.tex`:
- **Stage 6 (Co-simulate).**
  - Replace "all $2^n$ lever assignments for $n\le16$, otherwise 4096 fixed pseudo-random ones"
  - with "all $2^n$ lever assignments for $n\le16$, otherwise the $2n{+}2$ structured vectors
    (all-zero, all-one, walking one, walking zero) followed by 4096 fixed pseudo-random ones".
- **Introduction, after "4096 random vectors miss it 63\,\% of the time".**
  - Replace "(Structured tests catch this bug; \cref{sec:bench} gives one that they miss.)"
  - with "(Structured tests catch this bug, and the funnel's co-simulation now includes them;
    \cref{sec:bench} gives a bug that they miss.)"
- **Fig. 4 caption.** The bit-parallel curve comes from the epoch-0.1 timing runs, not from the
  study now in Table IV.
  - Replace "(median of 5, from \cref{tab:baselines}'s study)"
  - with "(median of 5 runs, tools/baselines.py)".
- **Table II's "mutants rejected (tests pass)" column** comes from `results/bench.json`, which was
  run before this change.
  - A re-run of `make bench` would show 0 escapes everywhere, since the funnel's co-simulation now
    catches all 48 shipped mutants.
  - Otherwise, say in the caption that "tests pass" means the 4096 random vectors alone.

## 7. Reproduce

```
M="random struct1 struct2 cosim bitsim bitsim_full abc_dcec abc_cec proof cert"
python3 tools/baselines.py killrate --jobs 5 --state stA --out partA.json --methods $M      # records + shipped, ~25 min
python3 tools/baselines.py killrate --no-records --no-shipped --fresh add15:60 eq16:60 \
        --jobs 5 --state stB --out partB.json --methods $M                                  # fresh samples, ~60 min
python3 tools/baselines.py merge partA.json partB.json --out results/baselines/killrate.json
python3 tools/baselines.py timing --only or17 or24 and24 or32 and32 add15 eq16 --repeat 5 --mutants 1 \
        --methods proof cert --out results/baselines/timing_lrat.json
python3 tools/baselines.py summary      # writes results/baselines/tables.md
```

- The wall times above were measured under the load given in the header.
- `--state` makes a run resumable: each finished mutant is one file in that directory, and a rerun
  skips it.
