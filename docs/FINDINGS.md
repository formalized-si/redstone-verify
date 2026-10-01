# Audit findings of 28.09.2026

The label on each claim shows what confirms it: proof / certificate / cosim / manual.

## 1. Holes in the funnel itself (epoch 0 → epoch 0.1)

All cases are in `tests/adversarial/cases.json` and run through `make adversarial`.
The "Before" column was obtained by running the epoch 0 code (commit d4f363a) on the same inputs; it is not a retelling.

| Case | Before (epoch 0) | After |
|---|---|---|
| a spec input is named `g_y` (collision with a miter wire) | **ACCEPT with a DRAT certificate** for a buffer instead of constant 0 | REJECT, prove |
| output `output [1:0] y` | **ACCEPT**: only `y[0]` was compared | REJECT, ports |
| `output y, z` (comma-separated ports) | **ACCEPT**: `z` was not compared | REJECT, ports |
| a wire hangs in the air on the second layer | **ACCEPT**: MCHPRS does not pop off unattached blocks | REJECT, extract |
| a wire stands on a lever | **ACCEPT** | REJECT, extract |
| rerun in the same `--keep`, the CNF export fails | **ACCEPT** on the previous run's certificate | REJECT, certify |
| `x` in the spec | prove passed, because Yosys treated `x` as a don't-care; then a Python crash | REJECT, prove (`setundef -anyseq`) |
| underspecified output, latch | Python crash on `x`/`z` | REJECT |
| a flip-flop in the spec | REJECT, but with the message "counterexample: all inputs 0" | REJECT, ports: "sequential spec" |
| ports `n0`, `n4` (model wire names) | iverilog crash | REJECT, ports: "reserved name" |
| `$div` in the spec | REJECT: the AIGER export did not support `$div` | ACCEPT with a certificate (`techmap`) |
| `run_suite.py` when verify crashes | **7/7 green** from the old JSON files | ERROR |
| `make verify` on macOS | did not work (`grep -P`) | works |

The funnel withstood three more probes even before the fixes: a spec that defines a module with the name of the model or the miter
(Yosys refuses to redefine a module) and an implicit net in the spec. They are in the regression too: 16 cases.

The verdicts for all circuits in the repository did not change after the fixes (`make suite`, cosim + proof).

In the `g_y` and bus cases Yosys printed warnings ("Drivers conflicting with a constant driver",
"Resizing cell port"), but the funnel did not read them. Such warnings are now fatal (`yosys -e`),
and this rule alone would have caught both holes (manual: the old miters were rerun with `-e`).

## 2. Differential PBT: model ↔ MCHPRS vanilla-port ↔ redpiler

- The previous session's run, with a generator that did not check support: 3 MISMATCH and 42 redpiler crashes
  (`Exceeded the maximum number of default inputs 255`). **All 45 minimised examples are
  physically impossible layouts**: wire on wire, wire on a lever, wire above air (manual + cosim).
  On such layouts, without the DedupLinks pass, InputSearch produces hundreds of duplicate edges.
  Physical wire loops give an in-degree of 1.
- After the fixes (the generator builds only physically possible layouts, `rsv` rejects the rest):
  **20,000 layouts, seed 11: 16,873 in the subset, 0 mismatches** between the model and both backends on
  all vectors. Of these, 8,828 have a non-constant output and 7,975 have components. The rest:
  1,800 outside the subset, 1,172 sequential, 155 oscillators (cosim).
- For MCHPRS: on a server such a layout can be obtained through WorldEdit `//paste`, and then
  `/redpiler compile` without `-O` should panic. This is a conclusion from the code (`backend/direct/compile.rs:48`); it was
  not checked on a server. Reported upstream (MCHPRS issue 265; see `docs/DECISIONS.md`).
- In MCHPRS the comparator's side input takes a signal only from a wire, diodes and a redstone block,
  but not from a torch. Vanilla behaves the same way (manual, from the code of `redstone/src/comparator.rs`, a cosim probe).

## 3. Wide circuits: tests versus proof

`tools/gen_wide.py`: OR-N and AND-N (N = 17, 24, 32) plus mutants where one repeater is replaced by a wire.
According to `make bench`, all 11 shipped mutants of the wide circuits (or17, or24, or32, and24, and32)
fail the proof, and **8 of 11 pass 4096 random vectors on the engine** (proof + cosim).
Mutation analysis shows the same. For or17 the proof killed 115 single-cell mutants, 50 of which
pass random tests; for or24 56 of 98, for and24 58 of 76. Exhaustive enumeration of or17 (2^17 vectors) takes
18–23 s per backend, SAT+DRAT 0.3 s; at 20 inputs enumeration takes 160–167 s, at 32 it would take about 8 days.

## 4. Benchmark (make bench, results/bench.md)

17 circuits, 34 seed/cand layouts: all ACCEPT (proof + certificate + cosim). A proof with a certificate
takes 0.14–0.44 s per layout, the whole funnel 0.3–4.4 s (Apple M4). Compact candidates are smaller than the textbook ones
(torch-based) by 22–78%: c17 162→41, full adder 236→71, decoder 124→27, MUX 43→18.
The candidates were designed by LLM agents (results/llm_design): 22 accepted layouts in 56 evaluations.
Certified greedy search (tools/hillclimb.py) finds nothing starting from the textbook circuits; starting from the compact ones
it improved 3 of 10: XOR 33→31, XNOR 34→32, MAJ3 30→29. Each step replaces a wire with a block.
Mutation analysis: 3,991 mutants, 0 mismatches between the model and the engine. On the wide circuits, 164 of the 289
mutants refuted by the proof pass 4096 random vectors.

## 5. Vanilla Minecraft as a second oracle (results/vanilla)

The client mod `tools/mcshots` (Fabric, Minecraft Java 1.21.1, a dev client without an account) runs a script
from `tools/mc_script.py`. It places blocks in the states that MCHPRS computed, toggles the levers with the game's own
code (`onUse`) in Gray-code order, reads the lamp states and takes screenshots. Result: **30 accepted
layouts, 197 vectors (28 layouts in full), 0 mismatches with the spec and with MCHPRS** (cosim vanilla).
The mutants of and2 and or17 differ from the spec in the game exactly on the proof's counterexamples: a=1 and i3=1.

A trap in the oracle itself. The first run showed a "mismatch" for the compact decoder. The cause: `/setblock` creates
a block entity for the comparator with output 0 and does not schedule an update, so the initial
state "all levers off" was stale. Now every comparator is clicked twice (the mode
is toggled there and back and the output is recomputed), and every checked vector is reached by
real lever toggles. After that the mismatch disappeared (manual + a rerun).
