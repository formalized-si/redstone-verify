# Experiment 3: mutation testing of the translators

Question (CAV reviewer, common-mode): if `tools/graph2v.py`, `tools/graph2lean.py`, `tools/v2lean.py` or `miter_text` in
`tools/verify.py` has a bug, does the gate notice? The gate uses these files on both sides of the proof, so a bug can hide.

Evidence labels: proof / certificate / cosim are gate stages. Survivor analysis is manual (we read every diff).
Nothing in this experiment changes the main tree: every mutant runs in a shadow copy of `tools/` (rule 3).

## Method

- Targets: the four translator files above. A mutant is one AST edit (operator swap, comparison flip, constant +-1, statement
  deleted, `any`/`all` swap, string edit, and so on). We sample 100 mutants each for graph2v, graph2lean and v2lean from
  296, 409 and 354 site-variants (seed 1, no duplicates). `miter_text` has 14 site-variants and we run all 14.
- Pool: 73 layouts (37 accepted, 36 refuted) plus 12 v2lean regression specs. The accepted layouts are the shipped ones plus
  observer-output variants. The refuted layouts are shipped mutants and generated single-cell mutants (pool seed 20260929).
  Baseline: all 37 accepted are ACCEPT, all 36 refuted are REJECT, differential rc 0.
- Per mutant we run `tools/verify.py` on every layout whose translator output changed (output hash pruning) and record the
  stages extract, subset, ports, prove, certify, lean, cosim_redstone, cosim_redpiler, metrics. We also run the Lean vs
  Python differential (`lean/Tools/diff_semantics.py`), the v2lean regression against the hand specs, and the hand-spec Lean check.
- Classes: DETECTED (a gate stage rejects an accepted layout), DETECTED_CI (only differential, regression or hand-spec check
  notices), HOLE (a refuted layout is now ACCEPT), MASKED (a stage that rejects a refuted layout now passes, the verdict is
  still REJECT), SURVIVED (output changed, nothing noticed), INVISIBLE (output identical on every layout), ERROR.
- A layout that runs past the timeout (400 s) counts as loud detection. We skip the remaining layouts of that mutant
  (graph2lean mutant 81), so holes are not checked on them.
- Triage of every undetected mutant. Excluded from the adjusted denominator: equivalent, dead (never executed), metric
  (changes only `meta.json`, which no stage checks) and failclosed (only an error path changes, exit stays nonzero). Kept:
  unexercised (no pool layout reaches the change), redundant (one stage weakened, others still reject) and hole.
- Controls: known-bad edits (2 to 3 per target) must be detected. Identity (source re-rendered by `ast.unparse`) must have no effect.
- Paired mutants: ten hand-made bugs applied to graph2v and graph2lean together (`PAIRED` in the tool). The Lean vs graph2v
  differential cannot see a shared bug.
- Guard probes: 18 hand-built `graph.json` files (unsupported block, locking, container, cycle, odd observers, and so on) run
  through every graph2v and graph2lean mutant. Coverage: line coverage of the originals over the pool and the probes.

## Results

| translator | mutants | gate | gate or CI | 95% CP | adjusted | 95% CP (adjusted) |
|---|---|---|---|---|---|---|
| graph2v | 100 | 57 | 65 | 65.0% [54.8, 74.3] | 65 / 69 | 94.2% [85.8, 98.4] |
| graph2lean | 100 | 57 | 67 | 67.0% [56.9, 76.1] | 67 / 86 | 77.9% [67.7, 86.1] |
| v2lean | 100 | 75 | 77 | 77.0% [67.5, 84.8] | 77 / 92 | 83.7% [74.5, 90.6] |
| miter_text | 14 | 13 | 13 | 92.9% [66.1, 99.8] | 13 / 14 | 92.9% [66.1, 99.8] |

- No hole. Not one mutant (314 AST mutants, 10 paired mutants, 10 controls) makes the gate accept a refuted layout. ERROR: 0.
- Nine of ten controls are detected (`ctl_compare_gt` of graph2v only by the differential). The tenth, `ctl_vacuous_miter`,
  is MASKED: prove passes on refuted layouts, the Lean stage and cosim still reject them. The identity mutant has no
  effect on any target. The `--noprune` re-runs (graph2v 17, graph2lean 5, v2lean 14, miter 1 and 4) give the same status as
  the pruned runs.
- Stage histogram and the full survivor table with diffs: `results/exp_translators/summary.md`.

Survivors (all analysed by reading the diff):

- graph2v, 35: 9 equivalent, 2 dead, 13 metric, 7 failclosed, 4 unexercised (observer guards).
- graph2lean, 33: 14 equivalent, 19 unexercised (`--tick` branch, `check_subset` guards, repeater `delay` and `fdiode`).
- v2lean, 23: 3 equivalent, 5 failclosed, 15 unexercised (AIGER well-formedness guards, CLI checks).
- miter_text, 1: `|` to `&` over the outputs (redundant, MASKED).

Findings:

Real holes: 0. What we did find:

1. `meta.json` (`critical_path_rt`, `components`) is checked by no stage: 13 graph2v mutants change it and survive.
2. The repeater `delay` and `fdiode` fields of the Lean layout are read only by the tick models. The steady-state theorem the
   gate checks does not depend on them (graph2lean 12 and 69). The certified property says nothing about repeater delay.
3. `miter_text` with `&` instead of `|` (mutant 4) proves a layout equal when only some outputs are wrong. Prove and
   certify pass on 14 refuted multi-output layouts. The Lean stage and cosim still reject them (proof, certificate, cosim).
4. Guards are duplicated in graph2v and graph2lean. Removing one copy is seen only by the differential (graph2v 3, 33, 52,
   84, 92). Removing both (paired) still leaves three refuted locking layouts rejected by all five later stages.
   graph2lean accepts an observed wire with a side link that graph2v rejects (probe `obs_wire_side`).
5. The differential is the only detector for 8 graph2v and 10 graph2lean mutants, and the v2lean regression for 2. Gate-only rates
   are 57, 57 and 75 out of 100.
6. Paired (common-mode) mutants: 5 of 10 reject accepted layouts (ss_plus1, side_dropped, side_swapped, cmp_mode_swapped,
   torch_as_repeater). With ss_plus1 and ss_minus1 the refuted layout `S_and2_long_side_wire` passes prove, certify and lean
   and only the two cosim engines reject it. The other five (ss_minus1, locking, far_input, observer_threshold,
   comparator_first_base) change the translator output of some layouts but reject no accepted layout: the pool does not separate them.

## Limits

- The pool comes from the RSL front end, which emits only lever, wire, torch, repeater, comparator, lamp and solid. Unsupported
  blocks, containers and constants arise only from schematic import, so those guards are unexercised. We built probes for them, not layouts.
- The pool is attenuation-symmetric: comparator back and side links pass through one wire, so an ss bug of +-1 cancels in `a - b`.
- Cosim is exhaustive up to 16 inputs. The 17-input layout (or17) is sampled.
- The adjusted rates depend on our triage. Unexercised mutants stay in the denominator (conservative). Triage is manual.
- Mutants are sampled (100 of 296, 409 and 354). Intervals are Clopper-Pearson over the sample, not over all site-variants.
- graph2v mutant 33 (cycle check disabled): the differential catches it and graph2lean has its own cycle check. We did not
  run that combination end to end, so we do not claim the gate rejects it.

## Rerun

Run everything on the box (the build host, Python 3.10.12), at most 6 concurrent processes. From the repo root of a synced worktree
(`rsv` built, `third_party` linked). The outputs land in `results/exp_translators/`. Use `nice -n 10`.

```
python3 tools/exp_translator_mutants.py pool                       # candidate pool, seed 20260929
python3 tools/exp_translator_mutants.py baseline --jobs 6          # verdicts and signatures of the unmutated gate
for t in graph2v graph2lean v2lean; do python3 tools/exp_translator_mutants.py gen $t --n 100; done   # seed 1
python3 tools/exp_translator_mutants.py gen miter                  # all 14
for t in graph2v graph2lean v2lean miter; do python3 tools/exp_translator_mutants.py run $t --jobs 6; done
python3 tools/exp_translator_mutants.py paired --jobs 3
python3 tools/exp_translator_mutants.py cover
python3 tools/exp_translator_mutants.py probes --jobs 2
python3 tools/exp_translator_mutants.py run graph2v --noprune --tag _noprune --ids 0,17 --jobs 2
python3 tools/exp_translator_mutants.py run graph2lean --noprune --tag _noprune --ids 0,5 --jobs 2
python3 tools/exp_translator_mutants.py run v2lean --noprune --tag _noprune --ids 0,14 --jobs 2
python3 tools/exp_translator_mutants.py run miter --noprune --tag _noprune --ids 0,1,4 --jobs 2
python3 tools/exp_translator_mutants.py report                     # summary.md, summary.json (needs triage.json)
```

Notes:

- `report` runs on any machine. It reads the JSON files and writes `summary.md`, `summary.json` and `classified.json`.
  `triage.json` holds the manual survivor analysis (class and reason per mutant id). Without it every survivor is `untriaged`.
- Time on 6 jobs: graph2v about 19 min, graph2lean about 25 min (mutant 81 alone about 25 min before we added the timeout rule),
  v2lean about 13 min at 3 jobs, miter about 7 min at 2 jobs, probes about 10 min at 2 jobs, paired about 25 min at 3 jobs.
- `run` resumes: it skips ids already in `run_<target><tag>.jsonl`. Delete the line to redo one mutant.
- When syncing a worktree to the box, do not use a `--delete` rsync over the results directory. Copy only the tool file.
- Shadow trees live in `~/wt/exp-tm-shadow`, workdirs in `~/wt/exp-tm-work`. `run` removes its own shadow tree.

## Files

- `tools/exp_translator_mutants.py`: the driver.
- `results/exp_translators/`: `pool/` (layouts), `pool_candidates.json`, `baseline.json`, `mutants_<t>.json`,
  `run_<t>.jsonl` and `run_<t>_noprune.jsonl` (raw per-mutant, per-layout results), `paired.json`, `probes.json`,
  `coverage.json`, `triage.json`, `classified.json`, `summary.json`, `summary.md`.
