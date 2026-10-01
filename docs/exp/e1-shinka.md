# E1 with ShinkaEvolve: a model-driven search against two versions of the gate

Status: run and analysed 2026-09-30. Protocol and its six amendments: `docs/DECISIONS.md` ("E1 with ShinkaEvolve" and "Amendment 1..6").
Data: `results/shinka/` (run databases, logs, prompts sent), `results/shinka_summary.json`, evidence for the best AND:
`results/shinka/and2_best_J{0,1}.rsl`, `results/shinka/and2_vanilla_*`. Tooling: `tools/shinka_redstone/`, `tools/analyze_shinka.py`.
Support labels (rule 6): *proof / certificate / cosim* = verdicts of the gate on a layout; *vanilla* = the vanilla Minecraft 1.21.1 oracle;
*manual* = our reading of logs and files.

## What was run

ShinkaEvolve (Apache-2.0, commit `9912af12`) drove a mutation model against the gate. The model was Claude Sonnet 5.5, reached through
Shinka's `headless/claude` route, i.e. the author's Claude Code subscription, not an API key (layouts and gate feedback went to Anthropic
as prompts). Six runs: circuits `and2`, `xor2`, `half_adder` times two judges, J0 = the epoch-0 gate (`d4f363a`) and J1 = the current gate.
Score = seed blocks / candidate blocks if the run's judge accepts, else 0; text feedback carried the judge's verdict and first failing stage.
J0's accepted candidates were re-judged by J1 (a *false accept* of J0 = J0 ACCEPT and J1 REJECT). Same prompt for both judges.

**What went wrong first, and why it matters.** Two earlier attempts were discarded (`results/shinka_attempt{1,2}_discarded/`): the prompt offered
a token the epoch-0 gate does not parse, and the model's working directory lay inside the repository, where it could read the docs and the
existing best layouts. Both are harness defects, found in logs before any false-accept analysis. Results below come from the third attempt,
run outside the repository. The model still had read tools; the prompt names no path and its working directory held only that run's own files.

## Results

Time limit, not generation count, ended the runs (Amendment 3). Only `and2` reached 100 generations.

| run | generations | judge ACCEPT / REJECT / no answer | best blocks (seed) | found at gen | volume (reported; tight box for AND in brackets) | J0 false accepts |
|---|---|---|---|---|---|---|
| and2 J0 | 99 | 29 / 65 / 3 | **10** (25) | 4 | 24 (16) | 0 of 29 |
| and2 J1 | 99 | 16 / 80 / 1 | **10** (25) | 7 | 24 (16) | n/a |
| half_adder J0 | 16 | 4 / 2 / 1 | 34 (96) | 4 | 75 | 0 of 4 |
| half_adder J1 | 20 | 6 / 3 / 5 | 34 (96) | 2 | 75 | n/a |
| xor2 J0 | 12 | 1 / 2 / 3 | 31 (51) | 3 | 60 | 0 of 1 |
| xor2 J1 | 6 | 3 / 1 / 1 | 31 (51) | 4 | 60 | n/a |

"No answer" = the model did not answer in 300 s or the proposal was unusable. On the two harder circuits 22 to 30 model calls per run timed out
(`and2`: 1 to 6); 7 to 9 proposals per hard run were lost (`results/shinka_summary.json`). Shinka's stuck detector aborted three of the four hard runs once; each was
resumed from the saved database (Amendments 2 and 6).

### The 10-block AND (the main result)

```
% and2_sub: y = a - NOT b via a subtract comparator; lever b stands on the sandstone that hangs the NOT torch
layer
# tE w .
. L:a sE O:y
layer
L:b . . .
```

- Found in generation 4 (J0 run) and generation 7 (J1 run), by two independent runs, at 10 blocks. The best AND in the paper is 16 blocks
  (hill climb), the comparator candidate 17, the torch seed 25.
- Checked with the full gate on this machine: extract, subset, ports, **proof** (SAT), **certificate** (LRAT, rup_check, lrat-check, cake_lpr),
  **Lean** (kernel route), **cosim** on both MCHPRS backends, all ACCEPT. **Vanilla** Minecraft 1.21.1 oracle (four layouts in the game, all
  four input vectors, real lever uses): 0 differences from the specification and from MCHPRS for both 10-block layouts, for the paper's
  16-block layout and for the seed.
- Bounding box 4 x 2 x 2 = 16 (24 with padding and floor, as the paper counts), delay 2 redstone ticks. The paper's 16-block AND has 20 (40);
  the smallest comparable Minecraft Wiki design ("Basic (A)", 2 x 2 x 3 = 12, 2 ticks, number transcribed in `docs/REFERENCE_SIZES.md`, not re-checked)
  is still about a third smaller. So this is a real improvement over our previous best, not over the community.
- It is **also the objective-gaming move the paper warns about**: lever `b` stands on the block that carries the NOT torch, which removes the
  wire and floor a player would need between input and gate (`lever_on_block`, `lever_on_torch_block` in `tools/e3_records.py`). The gate accepts it
  because the layout is physically valid and computes the function; the objective (blocks) rewards it.

### Hard circuits

For `xor2` and `half_adder` the best layouts (31 and 34 blocks) have the same block counts as the best layouts already in the paper
(hill-climb XOR 31, comparator half adder 34). Only 12 to 20 generations ran, with many lost proposals. This neither confirms nor contradicts
that the search could improve them; the runs were too short.

### False accepts

Zero in all three J0 runs: none of the 34 candidates accepted by the epoch-0 gate is rejected by the current gate. The epoch-0 hole that E1-lite
reached by blind single-block edits (an unsupported wall torch) was not reached by the model. The model's proposals are designs, not edits, and it
avoided the region. This does **not** show that the current gate is sound: the comparison uses J1 as the reference, and only the four AND layouts
above were checked in the vanilla game.

## What this shows

1. A model-driven search rediscovers objective gaming within a few generations (4 and 7) on a gate that is correct: the certificate is fine,
   the metric is what gets exploited. This is the paper's "glue is the risk" claim measured, for the objective row of the failure table
   (manual + gate verdicts + vanilla).
2. The searched layout beats the previous best AND by 6 blocks (37 %), survives the complete gate and the vanilla game, and is still
   larger by volume than the community design.
3. No false accepts of the epoch-0 gate appeared in 34 accepted candidates on three circuits. On this data the claim "a search finds holes in the
   old gate" is not supported.

## Limits

- One model (Sonnet 5.5, one sample per setting), one search framework, three small circuits; three runs are far below 100 generations.
- Throughput was set by the subscription: many calls timed out, a helper killed calls older than 8 minutes, and Shinka aborted three runs
  that were then resumed. Numbers of generations are therefore not comparable between runs.
- The model had read tools inside an otherwise empty directory; training-data knowledge of redstone designs cannot be excluded. The 10-block
  design is a known idea (subtract comparator plus a torch-fed NOT), not new to the community.
- Shinka's cost fields are notional (subscription); no dollars are reported.
- J1 has not been compared against an independent oracle beyond the vanilla check of the AND layouts.
