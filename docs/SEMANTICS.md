# Formal model (subset v0)

The graph comes from redpiler (MCHPRS @ a056d7f3): `IdentifyNodes` + `InputSearch` +
`ClampWeights`, **without** the optimising passes. A node is a component. An edge `src → dst`
carries `ss` (attenuation along the wire) and a type: base or side.

A signal is a strength 0..15. An edge delivers `max(out(src) − ss, 0)`.

| Component | Steady-state value |
|---|---|
| lever | 15 if the input = 1, otherwise 0 |
| constant | `output_strength` |
| torch | 15 if all inputs deliver 0, otherwise 0 |
| repeater | 15 if at least one base input > 0 (side inputs = locking → outside the subset) |
| comparator | back = max(base), side = max(side); compare: `back ≥ side ? back : 0`; subtract: `max(back − side, 0)` (`far_input` → outside the subset) |
| lamp | lit if at least one input > 0 |
| wire | observer only: redpiler connects sources to consumers directly |

The implementation is `tools/graph2v.py`: it turns the graph into a Verilog module `rs_impl`. This file
**is** the semantics. It changes only through a new epoch (see docs/RULES.md).

## Observer outputs (epoch 1, docs/DECISIONS.md)

A circuit output is either a lamp (as before: `o = lamp ≠ 0`) or an *observer*: the position of a wire, torch,
repeater or comparator, with `o = strength(v) ≠ 0` in the steady state. For a component,
`strength` is its value in the table above; for a wire it is the `max` over its redpiler edges (the sources are
non-wires), that is, exactly what a lamp with the same edges would receive. Third-party
HDL→redstone compilers mark their outputs this way (results/thirdparty/). In graph.json the observers live under the key `observers`,
which exists only in such layouts; for layouts with lamps, graph.json, impl.v and the certificate are
unchanged. In Lean an observer is a virtual lamp (tools/graph2lean.py); the Lean files were not changed.
Checked by cosim: `tools/pbt.py --epoch1` (results/pbt/epoch1_*.json), 0 mismatches between the model and
both backends. In RSL: the suffix `@name` on a component (docs/RSL.md). Importing third-party circuits (`.rsi`):
rsv/src/import.rs, tools/import_pack.py.

## What "equivalent" means in v0

The graph is acyclic → the steady state is unique. A circuit is equivalent to the spec if,
**for every assignment of the levers**, after settling every lamp matches the output of `spec.v`.
This is proved (SAT on a miter) and certified (Tseitin CNF without simplification, an LRAT proof of UNSAT,
checked by our own rup_check and by the verified cake_lpr; docs/CERTIFICATE.md). Independently, the same
statement is proved in Lean 4 (lean/), where the uniqueness of the steady state is proved once.

## What the model does NOT cover (and what covers it)

| Not covered | Covered by now | Plan |
|---|---|---|
| timing, glitches, settling time | cosim: `settle_ticks`, `glitches` | phase 2: a per-tick model (repeater = delay line, torch = 1 rt), SEC via Certifaiger |
| feedback (latches, clocks, T-FF) | rejected (exit 3) | phase 2 |
| locking repeaters, comparators with containers | rejected (exit 2) | phase 2 |
| correspondence of the model to the real game | cosim on the MCHPRS engine (vanilla-port) and redpiler | second oracle: redstone-rs (Java 26.1.2) and vanilla GameTest |
| QC, burnout, pistons, observers, wire update order | outside the subset (MCHPRS does not model them) | only after the second oracle |
| correctness of the redpiler extraction | cosim: model == engine on all vectors (≤16 inputs), otherwise on 2n+2 structured ones (all 0, all 1, running one, running zero) and 4096 fixed pseudo-random ones | differential PBT of the extractor |

## Trusted computing base (TCB)

The full table is in docs/CERTIFICATE.md. In brief: the proof layer is `aig2cnf.py` and one sound
LRAT checker (cake_lpr is verified; `lrat-check` from drat-trim is unsound and remains a third opinion).
The inference layer is the redpiler frontend and `rsv`, `graph2v.py`, the miter text from `verify.py`, and the Yosys frontend and mapping.
The path through Lean (lean/README.md) removes Yosys, the miter and the CNF: what remains is the Lean kernel, the compiled
`bv_decide` checker (or only the kernel via `decide +kernel` for ≤ 8 inputs), `graph2lean.py`, the extraction and
the Lean specs with their cross-check. SAT solvers are not part of the TCB.
