# Computer parts: certified ALUs and hex seven-segment displays

Four circuits for the paper's "computer parts" figure. Specs were written and hashed before any layout
(docs/DECISIONS.md, section "computer parts" specs, commit e3e0e3d); layouts come from generators.
Every seed ACCEPTs in `tools/verify.py` (SAT proof, LRAT certificate checked by rup_check, lrat-check
and cake_lpr, co-simulation on both MCHPRS backends) and is PROVED by the Lean route
(`tools/lean_verify.py`); every mutant is rejected by all three.

| circuit | spec (sha256 prefix) | generator | function |
|---|---|---|---|
| alu4 | bfd5d46e | tools/gen_alu.py | op = {op1, op0}: 00 a+b, 01 a+~b+1 (a-b; cout = no borrow), 10 AND, 11 XOR (cout 0) |
| alu8 | 466123fe | tools/gen_alu.py | the same, 8 bits (18 inputs) |
| sevenseg | f797901e | tools/gen_sevenseg.py | d3..d0 -> segments a..g, glyphs 0-9 A b C d E F |
| sevenseg2 | bc70bf27 | tools/gen_sevenseg.py | byte x7..x0 -> two digits (a1..g1 high, a0..g0 low) |

## Results (build box, sequential runs; `verify_summary.json` has everything)

| circuit | in/out | blocks | bbox (x,y,z) | graph nodes | prove s | certify s | CNF vars / clauses | LRAT bytes | cosim | crit. path rt | Lean route |
|---|---|---|---|---|---|---|---|---|---|---|---|
| alu4 | 10/5 | 1447 | 61x4x28 | 724 | 0.20 | 2.52 | 28,081 / 79,040 | 2,601,777 | 1024 exhaustive | 24 | PROVED 7.1 s (bv_decide) |
| alu8 | 18/9 | 2711 | 113x4x28 | 1356 | 0.41 | 5.20 | 53,644 / 151,001 | 5,670,640 | 4096 random | 36 | PROVED 18.5 s (bv_decide) |
| sevenseg | 4/7 | 1199 | 42x4x37 | 569 | 0.19 | 2.40 | 28,959 / 82,124 | 2,297,027 | 16 exhaustive | 38 | PROVED 21.4 s (bv_decide + kernel) |
| sevenseg2 | 8/14 | 2764 | 90x4x37 | 1321 | 0.42 | 5.14 | 60,366 / 171,257 | 4,915,176 | 256 exhaustive | 40 | PROVED 194 s (bv_decide + kernel; 147 s kernel) |

Certify time is Yosys AIGER + Tseitin + CaDiCaL + three LRAT checkers (per step in the JSON).
Mutants: 7 per ALU, 6 per decoder, 26 in all; each is REJECTed by the proof (with a counterexample),
differs from the spec on the engine (so tests would catch these too) and FAILS in Lean.

Lean specs: appended to `lean/Redstone/Specs.lean` (`alu`, `alu4`, `alu8`, `hex7`, `sevenseg`,
`sevenseg2`, collected in `Specs.parts`; ports tied to names by `decide`, `hex7_table` spells the 16
glyphs, `*_local` theorems). They are not in `Specs.all` (the file's middle was left to others), so
`tools/check_lean_specs.py` and `lean_verify.py --all` do not see them yet. Cross-check done on a
copy with `def all := allBench ++ parts`: `check_lean_specs.py --exhaustive-max 18` -> 30/30 specs
agree with spec.v, the four new ones exhaustively (alu8 on all 262,144 vectors). To make it permanent,
append `++ parts` to `Specs.all` (one line). Certificates: `lean/Generated/{alu4,alu8,sevenseg,sevenseg2}__*.lean`
(seeds and mutants); `lean/Generated.lean` (imports of --all) was not touched.

## ALU (tools/gen_alu.py)

One slice per bit, tiled; each slice is the comparator full adder of tools/gen_adder.py
(x = a XOR B, y = x XOR c, carry = x ? c : a) plus three buses from a decoder at the end of the row:

- `INV = op0 XOR op1` (subtract, AND) feeds `B = b XOR INV`, a two-comparator XOR above the slice; B
  enters the adder cell over a layer-3 crossing (as in tools/gen_mul.py).
- `SA = op1 AND NOT op0` (AND) is injected into the adder's a-loop, which only feeds C2's side, so C2 =
  B - a stays dark and x = C1 = a - ~b = a AND b.
- `K = op1` (AND, XOR) kills the carry into every slice (a subtract comparator at the slice entry whose
  side repeater reads a block powered from the K bus through the pocket under the carry row) and the
  final cout. The carry into bit 0 is op0.

So add/subtract are the adder with b or ~b and carry-in 0/1; XOR is x with no carries; AND is x = a AND b
with no carries; there is no output multiplexer: y_i is the adder's sum lamp. The decoder (P = op0 - op1,
Q = op1 - op0) needs one layer-3 crossing (the netlist op0/op1 -> P, Q -> INV/SA plus the cin/K
exits is not planar). Tile = 13 x 28 cells, layers 1-3; the files are mirrored east-west so that,
seen from the south, cout y3 y2 y1 y0 read left to right. Two mutation candidates turned out to be
provably harmless (Q in compare mode; G2's side repeater as wire, whose leak of strength 1 dies before
B's repeater) and were replaced; see the generator's docstring.

## Seven-segment decoder (tools/gen_sevenseg.py): an analog design

The digit is converted into one signal strength V = 15 - (4 d0 + d1 + 8 d2 + 2 d3) by a chain of four
subtract comparators starting at a torch; each lever reaches its comparator's side through 16 - w
wire blocks, so it arrives with exactly w. Every segment is lit on a union of intervals of V (3-4
intervals; the weight order was chosen among all 24 as the cheapest). V is carried without loss by a
spine of comparators to four hubs; from each hub two comparators lead to a ladder, a straight wire
whose k-th block carries V - k + 1, so a repeater tapping it gives T_k = [V >= k]. An interval lo..hi
is one subtract comparator T_lo - T_(hi+1) (lo = 0: a torch as back input; hi = 15: T_lo alone), the
side input lifted back to 15 by a repeater; neighbouring intervals alternate between two rows so their
wires never touch; one OR wire per segment. Each ladder serves two segments (one per side).

This design is planar except for the display wiring: only one net (V) has to reach all seven segment
circuits, so no input buses cross. The proof really works on strengths here (4-bit semantics): the
mutants `neck_wire` (one block of wire instead of a comparator shifts every threshold on a ladder by
one) and `weight_repeater` (a weight arrives as 9 instead of 1) are wrong only through analog values.

Display: the OR wires climb to layer 3 and are routed (cheapest-path search with clearance) to seven
lamps on layer 3, one per segment, placed as a digit (a on top, f/b, g, e/c, d; spacing 2) on a
7 x 11 panel of blocks that hides the circuit below (RSL x 20..26, rows 8..18 for sevenseg). One
lamp per segment: RSL lamps are ports, and a second lamp for a segment would need another output.
sevenseg2 puts two decoders side by side, each with its display at its inner edge, so the digits
stand next to each other (high digit left). The decoder is big (1199 blocks, 70 comparators): a
digital decoder would need crossing input buses; this one trades size for planarity and a clean
story (binary -> strength -> thresholds).

## Showcase vectors

`showcase.json`: alu4 11 + 6 = 17 (vector 107), alu8 100 + 55 = 155 (14180), sevenseg the digit 5 (5),
sevenseg2 "42" (66). Lamp states were read from the MCHPRS engine. Use
`python3 tools/mc_script.py --show circuits/sevenseg/seed.rsl=5 ... circuits/sevenseg/seed.rsl`.

## Reproduce

```
python3 tools/gen_alu.py 4 8 && python3 tools/gen_sevenseg.py      # layouts (specs are never overwritten)
python3 tools/verify.py circuits/sevenseg/seed.rsl --spec circuits/sevenseg/spec.v --top sevenseg
python3 tools/lean_verify.py circuits/sevenseg/seed.rsl
make suite                                                          # picks up seeds and mutants
```
