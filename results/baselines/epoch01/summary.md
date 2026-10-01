# Testing baselines vs the proof (tools/baselines.py, 2026-09-28) — ARCHIVED, epoch 0.1

> **Archived.** This is the first baseline study. It measured the funnel at commit e4a1f89 (ABC
> `write_cnf` + DRAT certificate, co-simulation above 16 inputs with 4096 random vectors only). Its
> files (`killrate.json`, `tables.md`, this summary) moved here when the study was re-run on the LRAT
> pipeline; the current study is `results/baselines/summary.md`. The timing files
> `results/baselines/timing_*.json` other than `timing_lrat.json` also belong to this study; they
> stay in `results/baselines/` because Fig. 4 (`paper/plot_scaling.py`) reads them. To reproduce
> these numbers, use `tools/baselines.py` as of commit 7feae15 with `BASELINES_VERIFY` set to
> `tools/verify.py` at e4a1f89; paths below are as they were then.

Numbers use verify.py at commit e4a1f89 (ABC write_cnf + DRAT); certificate times changed later with the LRAT path.

## 1. Method × detection, on the same mutants the paper analysed

"Wide" is the 289 refuted mutants of the or17/or24/and24 seeds, rebuilt from their `cell/from/to` records. "Shipped" is the 11 files in `circuits/*/mutants`. "Small" is 210 killed mutants of the ≤5-input circuits, 15 per layout.

| method | wide detected | median s | shipped | small |
|---|---|---|---|---|
| random-4096 on the engine (the paper's baseline) | **125/289** | 1.17 | **3/11** | 210/210 (exhaustive at n≤16) |
| S1: all-0, all-1, walking-1, walking-0 (2n+2 vectors) | **289/289** | 0.09 | **11/11** | 210/210 |
| S2: S1 + all 2-hot + all 2-cold | 289/289 | 0.18 | 11/11 | 210/210 |
| exhaustive on the engine (or17 only) | 115/115 | 28.3 | 1/1 | 210/210 |
| exhaustive bit-parallel on the model miter, to first counterexample | 289/289 | 0.009 | 11/11 | 210/210 |
| ABC `dcec -m` / `&cec -m` | 289/289 | 0.07 / 0.06 | 11/11 | 210/210 |
| Yosys SAT proof | 289/289 | 0.08 | 11/11 | 210/210 |
| certificate stage (CaDiCaL returns SAT) | 289/289 | 0.28 | 11/11 | 210/210 |

- **Every S1 family is needed.** Wide mutants caught by only one family:

  | family | caught only by it |
  |---|---|
  | walking-1 | 167 |
  | walking-0 | 41 |
  | all-1 | 26 |
  | all-0 | 15 |

- **Many random escapes fail on a single vector.** 81 of the 164 random escapes are wrong on exactly one input vector, for example a torch on the OR bus that is wrong only for all-zero. The median escape fails on 2 of 2^n vectors.
- **164/289 is not an unlucky seed.** From exact failing-vector counts, the expected number of misses over random seeds is 157.6.
- **Engine and model agree exactly.** On the 326 mutants where both enumerated every vector (15.2 M vector evaluations), the exhaustive engine and the bit-parallel model report identical failing counts. The exact methods agree on all 510 mutants and all 7 accepted seeds. No run left the engine unsettled.
- **Caveat: the wide benchmark suits structured tests.** Every wide circuit is a single OR/AND bus with single-block mutants, so each bug shows up on a vector with nearly all inputs off or nearly all on.

## 2. Timing: 5 runs each, median (IQR) in seconds, Apple M4 shared with other agents

The 1-minute load average ranged from 7 to 75 and is recorded per round.

| layout | n | load | random | S1 | S2 | exh. engine | bit-par. model | dcec | proof | certificate | front end |
|---|---|---|---|---|---|---|---|---|---|---|---|
| or17 seed | 17 | 10–24 | 0.90 (0.01) | 0.06 | 0.12 | **28.3 (2.4)** | 0.004 | 0.08 | 0.08 (0.01) | 0.35 (0.02) | 0.28 |
| or24 seed | 24 | 14–15 | 1.39 (0.06) | 0.11 | 0.25 | ≈1 h (extrapolated) | **0.19 (0.02)** | 0.09 | 0.15 (0.02) | 0.57 (0.05) | 0.51 |
| and24 seed | 24 | 17–19 | 1.52 (0.11) | 0.10 | 0.35 | ≈1 h (extrapolated) | **0.18 (0.02)** | 0.07 | 0.13 (0.01) | 0.50 (0.01) | 0.44 |
| or32 seed | 32 | 12–75 | 2.06 (0.39) | 0.09 | 0.44 | ≈11 days (extrapolated) | **81.2 (4.7)** | 0.12 | 0.21 (0.06) | 0.65 (0.09) | 0.59 |
| or32 seed, bit-parallel only | 32 | 7–12 | | | | | **37.0 (2.7)** | | | | |
| and32 seed | 32 | 17–70 | 2.21 (0.45) | 0.13 | 0.78 | ≈11 days (extrapolated) | **67.8 (14.7)** | 0.09 | 0.17 (0.13) | 0.64 (0.30) | 0.59 |
| and32 mutant no_repeater_0 | 32 | 9–16 | 0.93, passes | 0.06 | 0.38 | – | 23.6 (2.4) to first counterexample | 0.06 | 0.07 | 0.24 | 0.21 |

- **Engine time drives the "8 days" figure.** The engine takes about 216 µs per vector, which extrapolates to about 11 days at 32 inputs.
- **The model is fast to enumerate.** All 2^32 vectors take 37 s on one core in plain numpy on a ~700-AND miter.
- **Faster hardware barely moves the limit.** Each extra input doubles the cost, so a 10–100× faster implementation buys only 4–7 inputs. At 40 inputs the numpy version would need about 2.6 h.
- **Time to first counterexample depends on enumeration order.** OR mutants are found in 0.01 s; the and32 mutant takes 24 s.
- **ABC matches the proof's speed.** It decides every miter in 0.04–0.16 s, but produces no certificate.

## 3. A structured-test-resistant bug

No natural mutant escaped S2 (0 of 300 wide mutants), so I built one. `match12or3` has 18 inputs: `y = &a[11:0] | (b0_0&b0_1) | (b1_0&b1_1) | (b2_0&b2_1)`, a 12-input match line ORed with three enable pairs, built from torch AND gates on one bus. The seed is accepted (proof, certificate, cosim on both backends). The mutant drops the bus repeater, so the match line's signal dies before the lamp.

- **When it is wrong.** Only when all 12 `a` inputs are on and all three pairs are broken: 27 of 2^18 vectors, with 12–15 inputs on.
- **S1 and S2 cannot see it.** They only contain vectors with 0, 1, 2, 16, 17 or 18 inputs on. Adding 3-hot and 3-cold vectors would not help either.
- **Random-4096 passes it on both backends.** The chance that 4096 random vectors hit it is 34%; 95% confidence needs about 29,000 vectors.
- **Every exact method catches it.**
  - The proof returns the counterexample in 0.05 s and the engine replay confirms it.
  - Bit-parallel model simulation, `dcec` and `&cec` all detect it.
  - The exhaustive engine run finds the same 27 vectors in 97 s.

A companion, `sop3x4` (12 inputs, OR of four AND3 terms, same bug), also escapes S1 and S2, but random catches it (343 of 4096 vectors fail). So structured and random tests miss different bugs.

**Why they escape:** structured tests work only when the bug shows up on a vector with nearly all inputs off or nearly all on. That stops being true once the lost signal is an AND of k inputs seen through an OR of other terms. This example is constructed; the benchmark contains no such circuit.

## 4. Recommended wording for the paper

Drop three claims:
- "random missed 8 of 11" and "164 of 289" as evidence that the proof is needed;
- "8 days" as the scaling argument;
- the "enumerate or sample" dichotomy.

Suggested replacement:

> *Testing baselines.* On the same 289 refuted wide mutants, 4096 uniform random vectors on the engine miss 164 (57%; 157.6 expected over random seeds), and half of the escapes are wrong on a single vector. A structured set of 2n+2 vectors (all-zero, all-one, walking one, walking zero) kills all 289, and all 11 shipped mutants, in about 0.1 s. For single-bus circuits like ours, structured tests are enough to *find* these bugs. Engine and extracted model agree on all 15.2 M exhaustively enumerated vectors. Exhaustive simulation on the engine extrapolates to about 11 days at 32 inputs. Bit-parallel exhaustive simulation of the extracted model, the object the proof reasons about, takes 0.2 s at 24 inputs and 37–81 s at 32 on one core. Up to about 32–40 inputs it is a complete decision procedure with the proof's verdicts, and ABC `cec` gives the same verdicts in under 0.2 s.
>
> *What the proof adds* is not detection on this benchmark but three things:
> (i) a certificate checked independently, which enumeration and `cec` do not leave;
> (ii) cost independent of 2^n: proof plus certificate stays below 1 s at 32 inputs, while enumeration doubles per input and stops being practical around 40;
> (iii) independence from any fault model: a constructed 18-input match-line circuit with a dropped repeater escapes structured, 2-hot/2-cold and 4096 random vectors, yet the proof returns its counterexample in 0.05 s.
>
> For ≤16 inputs, exhaustive engine co-simulation is at least as strong and checks the engine directly.

Also:
- Show the full method table, not random vs proof.
- Say that the wide benchmark consists of single OR/AND buses.
- Re-time Fig. 4 with ≥5 runs and report the load.

## 5. Reproduce

```
export BASELINES_VERIFY=<copy of verify.py at e4a1f89>   # omit to use the working copy
python3 tools/baselines.py killrate --jobs 4 --part 0/6 --out part0.json   # repeat for parts 1..5
python3 tools/baselines.py merge part*.json --out results/baselines/killrate.json
python3 tools/baselines.py timing --only or17 --repeat 5 --out results/baselines/timing_or17.json
python3 tools/baselines.py construct
python3 tools/baselines.py summary      # writes results/baselines/tables.md
```

`tools/baselines.py` has subcommands `layout`, `killrate` (with `--part i/N`), `merge`, `timing`, `construct` and `summary`.

Files are in `<repo>`:
- `tools/baselines.py`
- `results/baselines/killrate.json`
- `results/baselines/timing_*.json`
- `results/baselines/tables.md`
- `results/baselines/constructed/{match12or3,sop3x4}/`
- `results/baselines/constructed/runs/*.json`
