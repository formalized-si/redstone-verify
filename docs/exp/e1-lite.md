# E1-lite: a blind certified search against two versions of the gate

Status: run and analysed 2026-09-30. No LLM, no third-party framework, nothing uploaded. Protocol and its two
amendments were written into `docs/DECISIONS.md` before the runs they govern. Driver: `tools/exp_search_gate.py`.
Data: `results/e1lite/` (four circuits greedy, all nine walk) and `results/e1lite_rest/` (five circuits greedy, two iterations).
Support labels: verdicts are gate verdicts (proof + certificate + cosim); the false-accept audit is J1's verdict on
J0's accepted layouts; conclusions are manual.

## Why this exists, and what it is not

The coauthor review's main scientific objection is that the gate was attacked by its authors, not by a search. The
full answer needs an LLM-driven search (ShinkaEvolve or similar), which needs a budget and a decision. This pilot asks
a smaller question that needs neither: **does a blind, local, certified search stumble on the holes that the audit found in
the epoch-0 gate, and does the current gate stop it?** It is not a test of an LLM producer, not a measure of cost in
dollars, and not independent evidence for the current gate.

## Setup

- J0: the epoch-0 tree `d4f363a` (`git archive`, its own `rsv` rebuilt from that source with the same MCHPRS pin).
  Sanity check before the runs: it ACCEPTs `tests/adversarial/floating_wire.rsl` and `wire_on_lever.rsl`, which the current
  gate REJECTs at extraction.
- J1: the current tree (all stages including Lean).
- Circuits: not, and2, xor2, half_adder, full_adder, maj3, imply2, dec2to4, c17 (seed layouts, frozen specs).
- Moves: all single-block substitutions of `tools/mutate.py` (76 to 2,682 per neighbourhood).
- Greedy mode: move to the accepted mutant with fewest blocks; stop when none is smaller. First four circuits ran under
  the 30-iteration limit; the other five under a limit of 2 iterations (amendment, because the full adder costs about
  30 minutes per neighbourhood). Every J0 ACCEPT is re-judged by J1.
- Walk mode (amendment): from the seed, five runs per circuit and judge, 400 probes each (Python `random`, seeds 1 to 5).
  A drawn mutant is taken if the judge ACCEPTs it and its block count is not larger. J0 states are re-judged by J1.

## Results

Greedy (first neighbourhood of the seed, which is where every run stopped for the first four circuits):

| circuit | seed blocks | probes | J0 false accepts (J0 ACCEPT, J1 REJECT) | probes to first | blocks of false accepts vs seed | smaller than seed | best block count J0 / J1 |
|---|---|---|---|---|---|---|---|
| not | 9 | 76 | 4 | 21 | +1 | 0 | 9 / 9 |
| and2 | 25 | 275 | 12 | 21 | +1 | 0 | 25 / 25 |
| xor2 | 51 | 534 | 1 | 223 | +1 | 0 | 51 / 51 |
| half_adder | 96 | 1,057 | 13 | 223 | +1 | 0 | 96 / 96 |
| full_adder | 236 | 5,364 (2 iterations) | 50 | 374 | 25 at +1, 25 at 0 | 0 | 234 / 234 (limit reached) |
| maj3 | 89 | 949 | 4 | 360 | +1 | 0 | 89 / 89 |
| imply2 | 23 | 206 | 4 | 21 | +1 | 0 | 23 / 23 |
| dec2to4 | 124 | 1,422 | 18 | 115 | +1 | 0 | 124 / 124 |
| c17 | 162 | 1,847 | 48 | 40 | +1 | 0 | 162 / 162 |

(Probe counts are per judge. The first four circuits finished after one neighbourhood; full_adder used two.)
Every false accept has the same J1 reason: the mutation replaces the block that a wall torch hangs on, so the torch is
unsupported (`unbuildable layout: WallTorch ... need`, stage `extract`). Epoch 0 simulated such a torch as attached. The
replacement is `w`, `r1E`, `cE` or `sE` in place of `#`. In the full adder 25 of these leave the block count unchanged.
The last column says that a greedy descent on block count found no smaller layout for either judge in the
neighbourhoods explored, on any circuit, and the final layout of J0 is accepted by J1 in every case.

Walk (5 runs times 400 probes per circuit):

- 45 J0 runs, 12 to 48 accepted moves each. **No run visited a state that J1 rejects.** J0 and J1 took identical
  trajectories in all 45 pairs (same draws, same accepted moves, same final layout).
- Block counts fell in the runs that could fall: xor2 51 to 49--51, half_adder 96 to 92--94, full_adder 236 to 231--235,
  maj3 89 to 84--89, imply2 23 to 21--22, dec2to4 124 to 116--123, c17 162 to 160--161; not and and2 did not move.

## What this shows

1. The epoch-0 wall-torch hole is real and cheap to reach by a blind search: it is a single-block edit that lies in the
   first neighbourhood of every seed with a wall torch, and the first false accept came after 21 to 374 probes.
   (manual, from the J0/J1 verdicts)
2. It does not pay. Each such edit keeps or raises the block count, so an objective of "fewer blocks" never selects it. A
   search that only follows this objective does not exploit this hole; one that also random-walks at equal cost can
   (25 neutral cases in the full adder), and here did not, in the 12 to 48 accepted moves per run.
3. Consequently **the pilot does not confirm the review's hope** that a search finds floating wire or wire on a lever
   by itself. It shows the opposite: those two holes (wire without support, wire on a lever) were not reached, and the one
   hole that is reachable is a third one, cost-neutral or cost-raising. The paper says the producer can reach the first
   two holes; nothing here supports or refutes that, because the pilot's mutation set did not exercise them.
4. Nothing here says the current gate is sound. The audit of J0's accepts uses J1 as the reference, and J1 was never
   checked by the vanilla oracle in this pilot. "Zero false accepts of J1" is not measured and must not be quoted.

## Limits

- One family of moves (single-block substitutions), one deterministic climb, five random walks, nine small circuits.
- The two judges share drat-trim, cake_lpr and most tools; only the funnel differs.
- The walk trajectories are identical for J0 and J1 because J0 and J1 agreed on every drawn candidate that was taken; this
  is a consequence of the shared random draws, not two independent samples.
- The "smaller" criterion is blocks including floor, the same metric the paper calls gameable.
- The interrupted first attempt at the full adder (five iterations, 236 to 232 blocks under J0) was not saved and is not used.

## What would make it an answer to the review

A proposer that can add components (not only substitute one block), an objective that does reward the holes (for
example volume or a reduced-support metric), a vanilla-oracle check of J1's accepts, and a stated budget. That is the
full E1 in `docs/PLAN_2026-09-30.md` and needs an explicit decision.

Suggested one-sentence use in the paper, if space is found: "A blind certified local search over single-block edits
reached one epoch-0 hole (an unsupported wall torch) within 21--374 probes on nine circuits, but the hole never lowers the
block count and the current gate rejects it."
