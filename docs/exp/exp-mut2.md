# exp-mut2: independent wire and timing mutants, confidence bounds

Experiment 4 of the EDA-review response. Two parts.

- **A.** `tools/mutate_wire.py`: a mutant generator that does not reuse the block substitutions of
  `tools/mutate.py`. We run the funnel (`tools/verify.py`) and the testing baselines
  (`tools/baselines.py`) on its mutants, and probe the ACCEPTed ones at tick level.
- **B.** `tools/conf_bounds.py`: exact Clopper-Pearson (CP) and rule-of-three bounds for every
  zero-mismatch claim of the paper, and cluster-level intervals for the kill rates.

Each claim carries a tag for what confirms it: **proof** (Yosys/ABC miter, CNF, SAT), **certificate**
(LRAT), **cosim** (MCHPRS engine or redpiler against the model), **manual** (we read the trace or
the layout). 

## Result in one paragraph

748 mutants of 9 accepted layouts. The funnel REJECTs 510 (all at `prove`), ACCEPTs 224, and finds
14 invalid at `subset`. Wrong ACCEPTs: **0 of 510** (95 % CP upper bound 0.59 % per mutant; 28.3 % if
the layout is the unit, 9 layouts). False REJECTs: 0 of 224. The 95 repeater-delay mutants are all
ACCEPTed. This is the scope of the gate: it decides the steady state, not timing. The tick model sees
the delay in 91 of 95; four delays in `mul2` are invisible even over all 256 ordered input
transitions. Testing baselines separate from the proof only on the three wide layouts (24 inputs),
where random vectors kill 98 of 181 refuted mutants, struct1 171, cosim 177 and struct2 181.

## A. Independent mutant generator

### What it generates

The generator reads the layout format (`docs/RSL.md`) and models faults a builder makes. It does not
import `tools/mutate.py` and has no block alphabet. Sixteen classes in four families.

| family | class | edit |
|---|---|---|
| wire | `wire_remove` | delete one wire block |
| wire | `wire_add` | add a wire block on an empty, supported cell next to an occupied cell |
| wire | `shift_wire` | move a wire block to a free neighbour cell |
| wire | `shift_solid` | move a solid block to a free neighbour cell |
| component | `shift_torch`, `shift_repeater`, `shift_comparator` | move the component to a free neighbour cell |
| component | `repeater_rotate`, `comparator_rotate` | turn it to another direction |
| component | `comparator_flip` | compare mode to subtract mode and back |
| component | `torch_attach` | put the torch on another attachment (floor or one of four walls) |
| timing | `repeater_delay` | delay plus or minus 1 (range 1 to 4); `--override repeater_delay=99` keeps all candidates instead of sampling |
| port | `lever_move`, `lamp_move` | move a lever or lamp by one cell |
| port | `io_swap_in`, `io_swap_out` | exchange two port names |

Sampling is per (layout, class), seeded with `seed:layout:class`, so `gen` is deterministic. A
candidate that MCHPRS cannot build, or that changes the port set, is dropped before sampling. Its
count is kept in `manifest.json` under `counts` (`candidates`, `tried`, `buildable_sampled`).

Layouts (all accepted by the funnel; kinds differ): `and2/cand_comparator` (comparator),
`xnor2/cand_hillclimb`, `maj3/cand_hillclimb`, `dec2to4/seed`, `mul2/seed` and `add4/seed`
(repeaters), and the wide `or24`, `and24`, `eq12` (24 inputs each).

### Run

Everything heavy ran on the build host (32 vCPU). The Mac has 16 GB.

```
# 1. generate (pure Python + rsv graph; seed 1, up to 10 per class, all repeater delays)
python3 tools/mutate_wire.py gen circuits/and2/cand_comparator.rsl circuits/xnor2/cand_hillclimb.rsl \
    circuits/maj3/cand_hillclimb.rsl circuits/dec2to4/seed.rsl circuits/mul2/seed.rsl \
    circuits/add4/seed.rsl circuits/or24/seed.rsl circuits/and24/seed.rsl circuits/eq12/seed.rsl \
    --seed 1 --per-class 10 --override repeater_delay=99 --out results/exp_mut2/manifest.json

# 2. funnel + baselines + tick probe, 6 jobs (on the build host; the state dir makes it resumable)
python3 tools/mutate_wire.py run results/exp_mut2/manifest.json --jobs 6 \
    --state .remote/state --out results/exp_mut2/results.json

# 3. redo the tick probe of the ACCEPTed records only (probe v2; v1 kept as tick_v1)
python3 tools/mutate_wire.py retick results/exp_mut2/results.json --manifest results/exp_mut2/manifest.json --jobs 6

# 4. all ordered input pairs for the four mul2 delays the probe did not see (+ one visible control)
python3 tools/mutate_wire.py allpairs mul2.seed.repeater_delay.6 mul2.seed.repeater_delay.7 \
    mul2.seed.repeater_delay.8 mul2.seed.repeater_delay.12 mul2.seed.repeater_delay.0 \
    --manifest results/exp_mut2/manifest.json > results/exp_mut2/allpairs.txt

# 5. tables
python3 tools/mutate_wire.py summary results/exp_mut2/results.json --out-dir results/exp_mut2
```

Steps 2 to 4 need the built `rsv` binary and `third_party/drat-trim/lrat-check`; a worktree without
them REJECTs the parent control at `certify`. We ran them on the build host and pulled
for `results/exp_mut2/results.json`. `mutate_wire.py show MANIFEST ID` prints one mutant as `.rsl`.

`run` also sends every parent layout through the funnel as a control (all ACCEPT) and every mutant
that gets past the port check through the baselines.

### Ground truth

"The mutant computes the spec" is decided independently of the funnel:

- up to 16 inputs: the exhaustive engine run (`rsv`, all input vectors) **[cosim]**;
- above 16 inputs: exhaustive bit-parallel simulation of the miter. This is model level, not engine
  level **[proof-adjacent, manual]**.

A mutant is *refuted* when the funnel REJECTs and the ground truth differs. It is a *wrong ACCEPT*
when the funnel ACCEPTs and the ground truth differs. It is a *false REJECT* when the funnel REJECTs
and the ground truth agrees. Rule 4 of `docs/RULES.md` was the stop condition: one wrong ACCEPT would
mean the gate is broken.

### Findings

Per class (`results/exp_mut2/summary.md` has the full tables, also per layout).

| class | mutants | ACCEPT | REJECT | invalid | ACCEPT with tick diff |
|---|---:|---:|---:|---:|---:|
| wire_remove | 75 | 3 | 72 | 0 | 1 |
| wire_add | 86 | 60 | 23 | 3 | 1 |
| shift_wire | 77 | 2 | 75 | 0 | 0 |
| shift_solid | 3 | 0 | 3 | 0 | 0 |
| shift_repeater | 43 | 0 | 43 | 0 | 0 |
| shift_comparator | 33 | 2 | 27 | 4 | 0 |
| repeater_rotate | 57 | 0 | 57 | 0 | 0 |
| comparator_flip | 36 | 20 | 16 | 0 | 0 |
| comparator_rotate | 48 | 1 | 40 | 7 | 0 |
| torch_attach | 35 | 1 | 34 | 0 | 0 |
| repeater_delay | 95 | 95 | 0 | 0 | 91 |
| lever_move | 50 | 13 | 37 | 0 | 0 |
| lamp_move | 36 | 0 | 36 | 0 | 0 |
| io_swap_in | 52 | 27 | 25 | 0 | 17 |
| io_swap_out | 22 | 0 | 22 | 0 | 0 |
| **all** | **748** | **224** | **510** | **14** | **110** |

1. **The gate never accepted a wrong circuit: 0 of 510 refuted mutants** **[proof; the 224 ACCEPTs
   are cross-checked by the exhaustive engine run or bit-simulation, i.e. cosim/manual]**. No false
   REJECT among the 224 accepted-by-truth mutants either. All 510 REJECTs are at `prove`; for each we
   also see the failing Lean and cosim outcome in `results.json`. The parent controls ACCEPT
   (on the build host).
2. **The accepted mutants are equivalences by the independent ground truth, not gate holes.**
   Wire additions (60 accepted of 86) and comparator flips (20 of 36) dominate; we did not classify
   why each one is redundant. No accepted mutant has a final-state difference in the tick trace
   **[cosim, engine and Python tick model agree]**.
3. **Timing is out of scope of the gate, and we say so.** Every one of the 95 repeater-delay
   mutants is ACCEPTed, because a delay change does not change the steady state. That is the stated
   semantics (`docs/SEMANTICS.md` lists timing, glitches and settling time as not covered by the
   model), not a bug, and the ACCEPT here is correct for that claim. Timing is a separate model, the tick model. The tick probe applies each input
   alone, all-high, each input alone low and 16 random vectors, holding long enough to settle, and
   compares the per-tick lamp trace of parent and mutant.
   - The trace differs in **91 of 95** delays, on the vanilla-port engine and on the Python tick
     model alike (engine and model agree in every one of the 110 differing mutants **[cosim]**).
   - **4 of 95** (mul2 delays .6, .7, .8, .12) show no difference. We ran all 256 ordered pairs of
     input vectors on each (`allpairs.txt`: 0 of 19,456 ticks differ, settle bounds 15/15), while
     the visible control `.0` differs in 352 of 20,480 ticks (bounds 15/16). So the delay sits in
     a masked or redundant path **[manual: exhaustive over all input transitions at the tick level
     for n = 4]**.
   - The first probe (v1, only 10 inputs walked, no all-high part) saw 75 of 224 accepted mutants
     (62 of 95 delays). We kept it as `tick_v1` and tightened the probe (v2: 110 of 224). We report
     both; v2 is the one we stand behind and it is still a probe, not a proof. For n up to 6 the
     `allpairs` command is exhaustive.
   - Beyond delays, 110 of 224 accepted mutants differ at tick level: repeater delays 91, input
     swaps 17 (the functions are symmetric, so the swap is steady-state equivalent but changes which
     lever drives which path), one wire removal, one wire addition. The settle bound changed in 36.
   The claim for the paper: the funnel proves steady-state equivalence; a repeater-delay change is
   invisible to it and visible to the tick model in 91 of 95 cases.
4. **Testing baselines on the 510 refuted mutants.** Detected / total.

   | group | n | random (4096) | struct1 | struct2 | cosim | bitsim | abc_cec | proof |
   |---|---:|---:|---:|---:|---:|---:|---:|---:|
   | all | 510 | 427 | 498 | 510 | 506 | 510 | 510 | 510 |
   | narrow, at most 16 inputs (6 layouts) | 329 | 329 | 327 | 329 | 329 | 329 | 329 | 329 |
   | wide, 24 inputs (3 layouts) | 181 | 98 | 171 | 181 | 177 | 181 | 181 | 181 |

   Up to 16 inputs, every engine baseline that enumerates all vectors is complete, so the layouts
   with at most 9 inputs cannot separate the methods. The separation shows only on the wide layouts.
   **Cosim (struct1 vectors + random) misses 4 of 181 wide mutants**, all `eq12` `io_swap_in`: the
   swaps a2/a7, b8/b10, a1/a8, b0/a3. S2 (two-hot and two-cold vectors), bitsim, abc_cec and the
   proof catch them **[cosim for the misses; proof for the catches]**. This differs from the paper's
   sentence about the `mutate.py` sample, where cosim was complete. Against this independent set,
   cosim is not complete on wide layouts.

### Caveats (please carry them into the paper)

- `shift_torch` produced 0 buildable mutants and `shift_solid` only 3: most shifted candidates are
  unbuildable in MCHPRS (torch or solid block with nothing to attach to). Counts are in the manifest.
- **337 of 748 mutants lie in `mutate.py`'s single-block space** (`wire_remove`, `wire_add`,
  `repeater_rotate`, `comparator_flip`, `comparator_rotate`, `torch_attach`: single-cell block
  substitution can express them). The classes that are new are the shifts, the delays, the lever
  and lamp moves and the I/O swaps (411 mutants). We do not claim the whole set is disjoint from the
  funnel author's imagination, only that it is generated from the layout format and not from the
  author's block table.
- A symmetric-function I/O swap (or24, and24, eq12 inputs) is legitimately equivalent. The ground
  truth says so. It is counted as accepted and equal, not as a wrong ACCEPT.
- Ground truth above 16 inputs is model-level (bit-parallel miter), not engine-level, and cannot be
  checked exhaustively in the engine (2^24 vectors times ticks).
- The layouts are few and unequal (nine, three wide). Layout-bootstrap intervals are wide and often
  degenerate at 1.0. Per-layout CP intervals are exact.
- Mutants of one layout are not independent, so the per-mutant CP bound is a statement about this
  sampling design, not about all mutants of all layouts.
- The tick probe is a probe. 91 of 95 says "visible", not "the other four are correct".

## B. Confidence bounds

`tools/conf_bounds.py` reads committed results only; it measures nothing. Rerun:

```
python3 tools/conf_bounds.py --selftest      # checks the CP code against scipy.stats.beta
python3 tools/conf_bounds.py                 # writes results/exp_mut2/bounds.json and bounds.tex
```

Options: `--alpha 0.05`, `--boot 10000`, `--seed 1`, `--wire results/exp_mut2/results.json`,
`--out-dir results/exp_mut2`. Sources: `results/pbt/*.json`, `vanilla/`, `vanilla_parts/`,
`tick/exact/`, `lean_negctl.json`, `lean_gate.json`, `bench.json`, `mutants/*.json`,
`adversarial.json`, `baselines/killrate.json` and the wire results above; `paper/numbers.tex` was
used to match the paper's totals, not edited.

### Method

- Zero-mismatch claim "0 of n": exact one-sided 95 % CP upper bound `1 - alpha^(1/n)`, and the
  rule of three `3/n`. Both need independent trials from one population.
- Where trials share a circuit or a layout (vanilla vectors, mutants), we add the bound with the
  **layout as the trial**. It is much weaker and it is the honest one.
- Kill rates: CP interval per layout, pooled CP, bootstrap over layouts (10,000 resamples of the
  layouts with replacement, percentile interval, seed 1), and the number of layouts with a miss.
- The CP implementation is bisection on the log-space binomial CDF, checked against
  `scipy.stats.beta` by `--selftest`.

### Zero-mismatch claims (one-sided 95 % CP upper bound; layout-level in parentheses)

| claim | k / n | bound |
|---|---|---:|
| PBT layouts, campaign 2 (seed 11) | 0 / 16,873 | 0.0178 % |
| PBT layouts, epoch 1 | 0 / 16,683 | 0.018 % |
| PBT observers, epoch 1 | 0 / 32,250 | 0.0093 % |
| vanilla-port engine vs model, vectors | 0 / 1,108 | 0.27 % (6.58 %, 44 layouts) |
| vanilla-port, parts | 0 / 166 | 1.79 % (52.7 %, 4 layouts) |
| tick model vs redpiler | 0 / 10,282 | 0.029 % |
| Lean negative controls | 0 / 116 | 2.55 % |
| Lean gate on mutants | 0 / 116 | same n |
| shipped mutants wrongly accepted | 0 / 48 | 6.05 % (19.3 %, 14 circuits) |
| benchmark cosim | 0 / 115,765 | 0.0026 % |
| mutants, model vs engine | 0 / 2,723 | 0.11 % (16.2 %, 17 layouts) |
| proved but differs | 0 / 477 | 0.63 % (16.2 %) |
| adversarial suite | 0 / 22 | 12.7 % |
| **independent mutants, wrong ACCEPT** | **0 / 510** | **0.59 % (28.3 %, 9 layouts)** |
| independent mutants, false REJECT | 0 / 224 | 1.33 % |

Two nonzero rows are reported as rates, not zero claims: tick model vs vanilla residual 72 / 10,282
(0.85 %) and redpiler vs engine 269 / 10,282.

Notes that matter for reading these numbers:

- The 1,108 vanilla vectors belong to 44 layouts; the parts run has 166 vectors over 4 layouts. The
  directive's 1,247 is 1,108 plus 139 vectors of mutants.
- PBT trials are layouts. The number of lever assignments per layout was not recorded, so the bound
  is per generated layout and holds for the generator's distribution, not for all layouts.
- `bench cosim 0` is zero by construction: the gate cannot accept a layout that fails cosim.
- The adversarial 22 and the negative-control 116 are selected sets. They are existence checks, not
  estimates of a rate.

### Kill rates with cluster-level intervals

| set | method | k / n | pooled CP (95 %) | layout bootstrap |
|---|---|---:|---:|---:|
| `mutate.py`, wide (5 layouts) | random | 198 / 409 | 0.435 to 0.534 | 0.28 to 0.71 |
| `mutate.py`, wide | struct1 | 407 / 409 | 0.982 to 0.999 | 0.982 to 1.0 |
| `mutate.py`, wide | struct2, cosim | 409 / 409 | 0.991 to 1.0 | 1.0 to 1.0 |
| independent, wide (3 layouts) | random | 98 / 181 | 0.466 to 0.616 | 0.254 to 0.741 |
| independent, wide | struct1 | 171 / 181 | 0.901 to 0.973 | 0.895 to 1.0 |
| independent, wide | struct2 | 181 / 181 | 0.98 to 1.0 | 1.0 to 1.0 |
| independent, wide | cosim | 177 / 181 | 0.944 to 0.994 | 0.958 to 1.0 |
| independent, all (9 layouts) | random | 427 / 510 | 0.802 to 0.868 | 0.644 to 1.0 |
| independent, all | cosim | 506 / 510 | 0.98 to 0.998 | 0.978 to 1.0 |

Random vectors miss half the wide mutants with a layout-level interval that spans 0.25 to 0.74. That
is the main separation of testing and proof. The struct2 and cosim results depend on the vector set
being tuned to the fault class; the proof does not.

### Tables for the paper

`results/exp_mut2/bounds.tex` defines two `table*` tables (bounds; kill rates with the independent
rows) and two paragraphs (the zero-claims, the independent mutants). They need `booktabs` and an
`\ACC` macro (`\textsc{accept}`). Numbers in the text should be regenerated from `bounds.json`
rather than copied from this file.

## Files

| path | what |
|---|---|
| `tools/mutate_wire.py` | generator, runner, retick, allpairs, summary |
| `tools/conf_bounds.py` | CP, rule of three, cluster intervals, TeX output |
| `results/exp_mut2/manifest.json` | 748 mutants as cell edits, sampling counts |
| `results/exp_mut2/results.json` | per-mutant funnel verdict, failing stage, baselines, tick probe (`tick`, `tick_v1`) |
| `results/exp_mut2/summary.{json,md}` | tables above |
| `results/exp_mut2/allpairs.txt` | all-pairs tick check of the four invisible mul2 delays |
| `results/exp_mut2/bounds.{json,tex}` | part B output |
