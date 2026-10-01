# Third-party compilers through the funnel (epoch 1)

Written from the report of the sub-agent that ran the study (it could not write `.md` files itself).
Full per-layout table: `table.md` / `table.json`; raw runs in `runs/`, `summary.json`, `tool_runs.json`,
`replays/`, `lean/`, `scripts/`. Inputs: `circuits_thirdparty/`.

## Result

504 imported layouts; **470 ACCEPT** with the full eight-stage gate at its default limits (405 shipped + 65 of the 99 compiled from our specifications).
The first version of this study (2026-09-29) ran seven stages, without Lean, and counted 471 (`summary_7stage.json`); the rerun of 2026-10-01
changes four REDA verdicts, all at the Lean stage (add8, add12, add15, eq16; see below and `docs/DECISIONS.md`).
Every REJECT has a located cause. Two compilers ship layouts that are wrong in vanilla while their own
simulators call them correct.

| tool | circuit | blocks (ours) | verdict | LRAT |
|---|---|---|---|---|
| REDA d8f3af0 | not / and2 / nand2 / imply2 | 12 / 54 / 54 / 44 (4 / 16 / 7 / 5) | ACCEPT | 10–60 KB |
| REDA | mux2, half_adder, maj3, full_adder, dec2to4, c17 | 174, 208, 792, 1,636, 648, 1,086 (18, 34, 29, 71, 27, 41) | ACCEPT | 0.1–0.7 MB |
| REDA | mul2, mul3, eq8, eq12 | 1,880, 12,426, 13,806, 28,954 | ACCEPT (eq8 exhaustive, 65,536 vectors) | up to 56 MB |
| REDA | eq16 | 51,436 | REJECT at Lean: `simp` step limit exceeded (SAT, LRAT and co-simulation pass); ACCEPT with `--lean-long` (Lean 851 s) | 56 MB |
| REDA | or24, or32, and24, and32, add4 | 8,250–23,516; add4 16,872 (699) | ACCEPT | up to 18 MB |
| REDA | add8, add12, add15 | 52,016, 93,086, 147,868 (1,399–2,624) | REJECT at Lean (`simp` step limit exceeded); also not settled within 200 ticks on redpiler. With `--max-ticks 600` and `--lean-long`: add8 ACCEPT (Lean 790 s); add12 and add15 REJECT, `bv_decide` does not finish (add12: compile error after 2,505 s with a 7200 s budget; add15: timeout after 7200 s) | 59–167 MB |
| REDA | xor2, xnor2, or17 | 193*, 193*, 1,761* | REJECT: unbuildable (F3) | – |
| Redstone-Compiler cc99773, final world | not / imply2 | 3 (4) / 21 (5) | ACCEPT | 2.5 / 19.5 KB |
| Redstone-Compiler, final world | and2 / nand2 | 32* / 31* | REJECT: oscillates (F1) | – |
| Redstone-Compiler, all 64 candidates | and2 / nand2 / imply2 / not | – | 6, 11, 11, 16 of 16 ACCEPT | – |
| Redstone-Compiler | xor2, xnor2, half_adder, mux2, maj3, dec2to4, c17, full_adder, mul2, add4, eq8, or17 | – | no layout from the tool (F5) | – |
| Redstone-Compiler, its own shipped files (405) | half adder, xor-generated, full-adder, 3-input XOR, and-gate, 400 sampled tiles | 36 (34), 25 (31), 59 (71), 70, 17, tiles 19–70 | all ACCEPT | – |
| rtl2mc cbe416d | and2, xor2, half_adder, full_adder, mux2 | 2,224–17,044* | REJECT: outside the subset (redstone_block) | – |

`*` = counted in the file, because rsv cannot build the world. REDA layouts are 3–124× larger than ours.
Redstone-Compiler's are about our size or smaller (full adder 59 vs 71 blocks, XOR tiles 19 vs 31); their
outputs are wires where ours are lamps with a floor.

## Findings

- **F1. Redstone-Compiler exports input ports that feed back into their own logic** (cosim, the tool's own
  simulator, certificate on a variant). In `and2/final/and2.nbt` the torch at (7,2,5) computes NOT a and, when
  lit, powers (7,3,5), which touches a's own input wire at (7,3,4): a one-torch ring oscillator. With a = 0
  the world never settles; the raw file oscillates without any test bench. The tool's simulator gives y = 1 at
  a=0, b=1 (spec: 0). Root cause: `candidate.rs` checks each layout with levers at the input positions
  (`candidate_matches_truth_table`), then `switchless_candidate_layout` replaces the levers with wire and the
  result is exported unchecked. With levers at the port cells the same world is ACCEPTed with a certificate.
  Across all 64 candidates, 15 never settle and 5 have a feedback loop; in imply2 candidates 1 and 2 the inputs
  are shorted. Over all 68 compiled entries, the tool's simulator disagrees with the spec on exactly the 22 we
  reject and agrees on all 46 we accept.
- **F2. Redstone-Compiler's `interface.json` gives input positions without the placement offset** ((−1, 0, +4)
  for and2) and lists no outputs; ports were recovered by matching the final world to its candidate.
- **F3. REDA places redstone dust with nothing to stand on** (manual, cosim, the tool's simulator, proof):
  xor2/xnor2 dust at (26,3,28) on dust at (26,2,28); or17 dust at (137,2,57) on a repeater. REDA's simulator
  calls all three correct. With the dust removed, as vanilla does on the first update, REDA's simulator and
  MCHPRS agree with the proof's counterexamples (xor2: a=b=0 gives 1; xnor2: a=b=0 gives 0; or17: only i16 or
  only i15 on gives 0). For or17 all 4,096 random co-simulation vectors pass; only the proof finds the bug.
  REDA's default `build_circuit verilog` path never calls its `unsupported_component` check, which the `--synth` path uses (docs/upstream/reda-dust-support/).
- **F4. rtl2mc is outside the subset**: every NOR cell is a subtract comparator with a redstone block behind it.
  Accepting it needs a new, co-simulated component (CLAUDE.md rule 5); not done.
- **F5. Redstone-Compiler cannot compile most of the benchmark**: no ANSI ports, `?:` or `{}` in its parser
  (16 specs were rewritten in its dialect and proved equal to ours with Yosys); with its default configuration
  it is killed for memory (35–46 GB on build-host); with a sampling limit of 64 only not, nand2, imply2 and and2
  compile.

- **Vanilla oracle for F1 and F3** (manual: vanilla Minecraft 1.21.1 client via `tools/mcshots`, blocks
  placed raw, no fixes; `tools/mc_thirdparty.py`, `mc_thirdparty_check.py`, `mc_thirdparty_ring.py`; data in
  `results/vanilla_thirdparty/`, screenshots in its `img/`). Two runs are identical.
  - *F3 confirmed.* Vanilla removes the unsupported dust when the layout is placed (one block each in xor2,
    xnor2, or17). The outputs then equal the dust-dropped engine variant on every probed vector (5, 5 and 45
    vectors, 0 differences) and differ from the spec where the proof says: xor2 gives y=1 and xnor2 gives y=0
    at a=b=0; or17 gives y=0 with only i15 or only i16 on. The outputs stay stable for 40 more ticks.
  - *F1: ring confirmed, mechanism differs.* `rsv osc` shows endless toggling. In vanilla the ring of and2 and
    nand2 starts at tick 1, runs with period 4 for eight pulses (ticks 1 to 31), then the torch (7,2,5) burns
    out and the ring stays dead: torch and ring wires unlit for at least 1,190 ticks in real time, and no ring
    cell changes at any test vector. A block update next to the torch relights it and it burns out again after
    eight pulses. An isolated torch driven by hand for eight toggles relights about 160 ticks after burnout
    (`burnout_control/`); why the ring's torch is not relit by that timer was not root-caused.
  - *Function.* nand2 is wrong in vanilla: a=0, b=1 gives y=0 (spec 1), so the REJECT holds. and2 matches the
    spec on all five probed vectors after the burnout, and its output cell does not toggle during the ring, so
    vanilla disagrees with the tool's simulator (y=1 at a=0, b=1) but the self-feeding port stays. Controls: the
    levers-at-ports variants of both layouts match spec and engine on every vector.

No semantic gap on our side was found. MinecraftHDL was not run: it places blocks into a running world and
exports no file.

## Epoch 1 (docs/DECISIONS.md, e57ac40, committed before use)

Observer outputs (an output may be a wire, torch, repeater or comparator position; value = strength > 0) and
`.rsi` import (the compiler's `.nbt` / `.schem` / `.litematic` embedded as base64, plus an I/O map and test-bench
blocks). Validation: `pbt.py --epoch1`, 20,000 layouts (seed 11), 16,683 in the subset, 0 mismatches between the
model and both engines over 32,250 observer outputs (9,404 toggle). All 98 existing `.rsl` files give
byte-identical `rsv`, `graph2v` and `graph2lean` output; `make check` on build-host: 92/92 + 21/21.
Rule-3 note: after the first Redstone-Compiler rejections a guard against emitting one observed wire twice was
added to `graph2v.py`; it changes no output, and those rejections failed before `graph2v` runs.

Upstream reports (F1, F3) are NOT filed: that needs the authors' decision (CLAUDE.md rule 1).
