# Experiment 5 (exp-weak): weak carry-chain faults

Status: run and validated on the build host (two full runs, identical detection). 
Marks follow rule 6: (proof) solver or funnel verdict, (certificate) LRAT-checked route, (cosim) engine runs,
(enum) exhaustive enumeration of the miter, (manual) our derivation or reading.

## Question

An EDA reviewer wrote that the baselines only run on refuted mutants. Our mutants are easy: most fail a few
structured vectors. Do faults exist that pass co-simulation, structured suites and large random budgets, and are
still refuted by the proof with a counterexample? For which fraction do full enumeration or ABC also find them,
and at what cost relative to the proof?

## Architecture

`tools/gen_adder_skip.py` builds an n-bit ripple adder (the layout of `tools/gen_adder.py`) with a redundant
whole-word carry-skip network on layers 2 and 3. Fault-free, the layout computes `cout = ripple_cout OR
(cin AND x_0 AND ... AND x_{n-1})` with `x_i = a_i XOR b_i`. When every bit propagates, the ripple carry out is
`cin`, so the skip path is redundant and the layout still implements the frozen adder spec. Each fault is one edit
in the skip network (a torch, a repeater or a dust block). The skip network is built from the same components
the funnel already handles; no semantics were added (rule 5).

| fault | one edit | Q' (skip product with the fault) | activation probability p (manual) |
|---|---|---|---|
| `no_notx_j` | NOT x_j torch removed | cin AND prod_{i != j} x_i | 2^-(n+2) |
| `no_rep_j` | bus repeater of tile j replaced by dust | prod_{i > j} x_i | 2^-(n-j) |
| `rev_rep_j` | bus repeater of tile j reversed | prod_{i > j} x_i | 2^-(n-j) |
| `cut_j` | bus dust block west of tile j removed | prod_{i >= j} x_i | 2^-(n-j+1) |
| `no_cin` | NOT cin torch removed | prod_i x_i | 2^-(n+1) |

The fault shows only when `Q'` is true and the true carry out is 0. Two facts give every row. The carry into any
bit is 1 with probability 1/2 under uniform inputs (fixed point of majority with a random cin). A product of k
independent propagate bits is true with probability 2^-k. Example, `no_notx_j`: cin = 1 (1/2), the other n-1 bits
propagate (2^-(n-1)), bit j kills, so a_j = b_j = 0 (1/4). That gives 2^-(n+2).

Validation (enum): the full enumeration of the miter gives the exact number of failing vectors. Exact p equals the
analytic value for 45/45 faults at 12 to 14 bits and for 4/4 at 15 bits. Where no enumeration exists (above 32 cone
inputs) the number of random hits over 5 seeds at 10^7 vectors stays within Poisson noise of N*p (max |z| = 2.8 at
12 to 14 bits, 1.6 in the extension).

Range of p. At 12 to 14 bits this architecture gives 2^-16 to 2^-10, the upper part of the requested range
[2^-18, 2^-10]. The lower bound is reached only from 16 bits (`no_notx`), so we added an extension (below) that
goes to 2^-26.

## Layouts

| set | widths | faulty | fault-free | p |
|---|---|---|---|---|
| main | 12, 13, 14 | 45 (cut 12, no_cin 3, no_notx 12, no_rep 12, rev_rep 6) | 6 (`ok1`, `ok2` per width) | 2^-16 .. 2^-10 |
| wide | 15, 16, 18, 20, 22, 24 | 24 (cut 6, no_cin 6, no_notx 6, no_rep 6) | 6 (`ok1`) | 2^-26 .. 2^-15 |

Layouts: `results/exp_weak/layouts/*.rsl` and `results/exp_weak/wide/layouts/*.rsl`. Specs: `circuits/add12` and
`circuits/add15` (frozen, used as they are); `results/exp_weak/specs/add{13,14}` and
`results/exp_weak/wide/specs/add{16,18,20,22,24}` come from the same generator (`gen_adder.spec`) and live outside
`circuits/`.

## Methods (one record per layout, `runs/<layout>.json`)

| method | what it is |
|---|---|
| gate | full `tools/verify.py` (8 stages), timed; its own co-simulation is 2n+2 structured vectors + 4096 xorshift random (cosim) |
| S1, S2 | `baselines.structured` tiers 1 and 2: zero/ones/walking (S1), plus all 2-hot and 2-cold (S2). Engine vs spec (cosim) |
| S3 (extra) | adder-aware structured suite: all-propagate patterns (a = ~b) with one bit flipped, cin 0/1. Written by us to fit this fault family, so it is unfair to test-only baselines; shown for completeness |
| random 10^5, 10^6, 10^7 | uniform vectors on the extracted miter AIG, numpy, 64 vectors per word; 5 seeds per budget, seed 0 in the tables |
| enum first / full | exhaustive bit-parallel enumeration of the miter cone: time to the first counterexample, and the full run (exact p). Skipped above 32 cone inputs |
| ABC `&cec`, `dcec` | ABC on the same miter AIG |
| Yosys `sat -prove` | the funnel's stage 4 re-run alone |
| CaDiCaL on the certificate CNF | the funnel's stage 5 on the refuted miter (Tseitin CNF, SAT) |
| funnel | extract + subset + ports + prove stage times of `verify.py`; REJECT with a counterexample |
| replay | every counterexample from a model-based method is replayed on the engine: engine != spec (cosim) |

Times are wall clock on a shared box. The column `+ front end` in `table.md` adds what a method needs before it
can start (graph extraction, AIGER export, AIG hashing). The AIGER export costs about 2.5 s at these sizes, so
ABC's solve time (0.03 s) and its end-to-end time (2.5 s) differ by two orders of magnitude. We report both.

## Results

Full tables: `results/exp_weak/table.md` (main) and `results/exp_weak/wide/table.md` (extension). Intervals are
exact Clopper-Pearson 95%; the sampling unit is a faulty layout, so layouts of one width share structure and the
intervals are indicative.

### Fault-free layouts

6/6 fault-free layouts at 12 to 14 bits get ACCEPT from the full gate (proof, certificate, Lean, cosim on both
backends), and so does the 15-bit one: 7/7. The architecture is usable. Prove takes 0.4 to 0.5 s, certify 5.2 to
6.0 s, Lean 21 to 28 s.

Limit found (cosim): `rsv cosim` accepts at most 32 inputs ("Error: 37 inputs: at most 32 supported"). An n-bit
adder has 2n+1 inputs, so n >= 16 (33 inputs) cannot be co-simulated and the gate cannot issue ACCEPT for it.
For 16 to 24 bits the fault-free layouts pass extract, subset, ports, prove, certify and Lean (5/5, proof and
certificate) but the gate says REJECT because of the cosim stage. The engine-based methods (gate cosim, S1 to S3,
replay) do not exist there, and enumeration is skipped above 32 cone inputs. The extension therefore compares
only random, ABC, Yosys and the funnel.

### Detection at 12 to 14 bits (45 faults, p from 2^-16 to 2^-10)

| method | detected | rate | 95% CI | median time |
|---|---|---|---|---|
| gate co-simulation (2n+2 structured + 4096 random) | 25/45 | 56% | [40, 70]% | 10.2 s |
| S1 | 0/45 | 0% | [0, 8]% | 0.09 s |
| S2 | 0/45 | 0% | [0, 8]% | 1.0 s |
| S3 (extra) | 45/45 | 100% | [92, 100]% | 0.62 s |
| random 10^5 | 44/45 | 98% | [88, 100]% | 7 ms (2.5 s with export) |
| random 10^6 | 45/45 | 100% | [92, 100]% | 0.03 s (2.5 s) |
| random 10^7 | 45/45 | 100% | [92, 100]% | 0.35 s (2.8 s) |
| enumeration, first counterexample | 45/45 | 100% | [92, 100]% | 0.04 s (2.6 s) |
| full enumeration 2^n | 45/45 | 100% | [92, 100]% | 4.3 s (6.9 s) |
| ABC `&cec` | 45/45 | 100% | [92, 100]% | 0.03 s (2.5 s) |
| Yosys `sat -prove` | 45/45 | 100% | [92, 100]% | 0.40 s (0.48 s) |
| CaDiCaL on the certificate CNF | 45/45 | 100% | [92, 100]% | 2.7 s |
| funnel (REJECT with counterexample) | 45/45 | 100% | [92, 100]% | 0.49 s |

No method raises a false alarm on the 6 fault-free layouts. All methods agree on every verdict where they decide.

Headline (proof + cosim):

- 20/45 faults (44%, CI [30, 60]%) pass the gate's co-simulation, S1 and S2 together. The funnel refutes all 20
  with a counterexample, and the engine replay confirms engine != spec on every one: 20/20, CI [83, 100]%.
- S1 and S2 detect none of the 45. They need at least n-1 propagate bits set at once; walking and 2-hot vectors
  have at most 2.
- Adding random 10^5 leaves 1/45 faults undetected. 10^6 and 10^7 leave 0/45. Over all 5 seeds, random detects
  220/225 (10^5), 225/225 (10^6) and 225/225 (10^7) runs.
- So at this size the proof is not the only method that finds these faults. Full enumeration, ABC, Yosys and the
  certificate CNF also catch 20/20 of the test-surviving faults and 45/45 overall. The value of the proof route here
  is the certificate (the refutation is a counterexample the engine reproduces; the ACCEPT side is LRAT-checked),
  not detection power.
- Cost against the proof (funnel prove stage, median 0.49 s): full enumeration takes 1.0 s, 4.2 s and 17.8 s at 12,
  13 and 14 bits (36 times slower at 14 bits, and it grows by 4 per width). ABC solves in 0.03 s, 16 times faster
  than the funnel, but 2.5 s end to end, 5 times slower, because of the AIGER export. Yosys takes 0.40 s: the
  funnel's prove stage is that call plus extraction. Random 10^7 takes 0.35 s plus export.

### Extension: 15 to 24 bits (24 faults, p from 2^-26 to 2^-15)

| method | detected | rate | 95% CI | median time |
|---|---|---|---|---|
| gate co-simulation | 0/4 | 0% | [0, 60]% | 11.4 s |
| S1, S2 | 0/4 | 0% | [0, 60]% | 0.10 s, 1.5 s |
| S3 (extra) | 4/4 | 100% | [40, 100]% | 0.88 s |
| random 10^5 | 8/24 | 33% | [16, 55]% | 10 ms |
| random 10^6 | 14/24 | 58% | [37, 78]% | 0.05 s |
| random 10^7 | 21/24 | 88% | [68, 97]% | 0.51 s |
| full enumeration (15 bits only) | 4/4 | 100% | [40, 100]% | 78 s |
| ABC `&cec` | 24/24 | 100% | [86, 100]% | 0.22 s (3.9 s with export) |
| Yosys `sat -prove` | 24/24 | 100% | [86, 100]% | 0.72 s |
| CaDiCaL on the certificate CNF | 24/24 | 100% | [86, 100]% | 4.1 s |
| funnel | 24/24 | 100% | [86, 100]% | 0.78 s |

The gate and structured columns cover the four 15-bit faults only (the engine takes at most 32 inputs).

- 3/24 faults (12.5%, CI [3, 32]%) pass even random 10^7 alone: `skip22_no_notx_11` and `skip24_cut_1` (p = 2^-24)
  and `skip24_no_notx_12` (p = 2^-26). ABC finds them in 0.2 to 0.5 s, Yosys in 0.8 to 0.9 s, the funnel in
  about 1 s (proof; the counterexamples are not replayed because there is no engine at these sizes).
- Full enumeration stops being an option: 15 bits took 78 s, 16 bits (2^33 vectors) would take about 5 minutes
  (manual, extrapolated, not run), and each width adds a factor of 4. Our evaluator does not run above 32 cone inputs.
- The same reading holds: ABC and Yosys match the proof on detection and are as fast or faster. What the proof
  route adds is the certificate, and for the fault-free layouts a full ACCEPT chain: prove + certify takes 6 to
  14 s and Lean 28 to 62 s at 15 to 24 bits, against ABC's 0.3 to 0.5 s that gives an uncertified verdict.

### Where the proof route does and does not help

- Against tests (gate cosim, structured, random up to 10^7, enumeration beyond about 16 bits) the proof route finds
  faults with p down to 2^-26 that these methods miss, and hands back a counterexample. This answers the reviewer:
  the gate's own tests are blind to many of them (S1 and S2 find 0/45, and 20/45 pass the gate cosim as well), and
  random 10^7 alone misses 3/24 once p is 2^-24 or smaller.
- Against SAT-based equivalence checkers (ABC, Yosys) the proof route does not detect more. We do not claim it does.
  The certificate (rule 2) is the difference: the checker's verdict is trusted, our chain is checked by
  `lrat-check` and `cake_lpr`.

## Caveats

- Random and enumeration methods run on the extracted miter model, not on the engine. We validated this by
  replaying counterexamples on the engine (45/45 faulty layouts at 12 to 14 bits, 4/4 at 15) and by agreement of
  the engine's cosim verdict with the gate's on 51/51 (main) and 5/5 (wide) layouts (cosim).
- Timings are wall clock on a shared box (host ip-private, AMD EPYC 7R13, Python 3.10.12, numpy 2.2.6,
  Yosys 0.64) with 1-minute load about 12 to 14 at layout start. We ran everything twice: detection matched exactly (seeded), timings
  drifted by up to about 5%. Read ratios, not absolute times.
- S3 is adder-aware and written after we knew the fault family. It shows that the structure of these faults is
  easy for a matching suite (45/45), not that a generic baseline would find them.
- The 12 fault-free layouts are `ok1` and `ok2` at 12 to 14 bits and `ok1` at 15 to 24 bits. The wide set has no
  `ok2`, so the extension has one fault-free layout per width.
- The p range at 12 to 14 bits does not reach the lower bound requested (2^-18); the extension does.
- Provenance: `_env.json` in each `runs/` directory records the SHA-256 of `tools/exp_weak.py` at run time
  (`22757b39...`). The committed file differs (`5b07dfa6...`): after the runs we edited only the table code (display
  of empty tiers as 0/0). Regenerating the tables from the records reproduces `table.md`. The run code paths
  (`run_layout`, `cmd_run`) are unchanged. `verify.py`, `baselines.py` and `gen_adder_skip.py` hashes match.
- We did not edit `tools/baselines.py`, `paper/`, `README`, `Makefile` or `docs/DECISIONS.md`. The 32-input limit of
  `rsv cosim` is a finding: the gate cannot ACCEPT any layout with more than 32 inputs.

## Rerun

Needs the funnel toolchain (`make setup`), Yosys and ABC on PATH, and numpy. Heavy work runs on a Linux host, not
the 16 GB Mac.
The gate takes about 1 minute per layout, so run at most 4 jobs and keep to 6 processes in total.

```
# 1. layouts and specs (deterministic; never overwrites specs)
python3 tools/gen_adder_skip.py 12 13 14
python3 tools/gen_adder_skip.py --plan wide --dir results/exp_weak/wide 15 16 18 20 22 24

# 2. main run: 51 layouts, about 20 minutes with 4 jobs
nice -n 10 python3 tools/exp_weak.py run --jobs 4 --repeat 3 --seeds 5 --widths 12 13 14

# 3. extension: 30 layouts, about 11 minutes
EXP_WEAK_DIR=$PWD/results/exp_weak/wide nice -n 10 python3 tools/exp_weak.py run --jobs 4 --repeat 3 --seeds 5

# 4. tables (fast, reads the records)
python3 tools/exp_weak.py table
EXP_WEAK_DIR=$PWD/results/exp_weak/wide python3 tools/exp_weak.py table \
    --title "Experiment 5, extension: the same faults beyond 14 bits (exp-weak wide)"
```

`run` is resumable (`--redo` recomputes, `--only SUBSTR` selects layouts). Records go to `runs/<layout>.json`,
`table` writes `table.md`, `summary.json`, `faults.json` and `gate_fault_free.json` next to them.

## Files

- `tools/gen_adder_skip.py`: generator for the skip-adder family and its faults.
- `tools/exp_weak.py`: runner (`run`) and table writer (`table`).
- `results/exp_weak/`: `layouts/`, `specs/`, `runs/`, `table.md`, `summary.json`, `faults.json`, `gate_fault_free.json`.
- `results/exp_weak/wide/`: the same for the extension.
