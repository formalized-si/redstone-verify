# E3: do the best layouts beat the community? (records comparison and gaming check)

Answers reviewer-2 objection 3 (experiment E3). Status: analysis of archived data and of the reference list in
`docs/REFERENCE_SIZES.md`; no new gate run, no new search, nothing frozen touched (rule 3), nothing posted anywhere (rule 1).
Support labels follow rule 6: (proof/certificate/cosim) = the gate's verdict on a layout, taken from
`results/bench.json` and not re-run here; (manual) = our reading of files or our transcription; (stated) = number printed by a
third-party source, S/D marks as in `docs/REFERENCE_SIZES.md`, not re-checked by us.

Reproduce: `python3 tools/e3_records.py [--md FILE]` (stdlib only). It writes `results/e3_records.json` (all numbers below, the
reference table with URLs, the detector hits and the SHA-256 of its inputs) and prints the tables of this page.

## Question

The paper reports that its best layouts are 23-78 % smaller than the seeds (`paper/tab_bench.tex`) and shows, for example, an
XOR with 31 blocks and a full adder with 71 blocks (`paper/main.tex`, Fig. `shots`). It never compares them with what the
community has built. And 8 of the 13 best layouts use moves that the paper's own Metric limitation calls objective gaming.

## The metric mismatch, stated first

- The paper's headline number is **blocks**: every block including levers, lamps and the auto-generated sandstone floor
  (`rsv/src/main.rs`, `stats_json`: cells + one floor block under each wire, torch, repeater, comparator and lever on layer 1).
- The wiki (and the forum claims) give a **bounding-box size A x B x C**, in a few cases a component count. They never say whether
  levers, lamps or a base layer are inside the box (`docs/REFERENCE_SIZES.md`, "How to read the tables"). The wiki's XOR table is the
  only one that labels axes.
- These are different quantities. **Blocks are never compared with volumes here.** Volume is compared with volume, and delay
  (redstone ticks) with delay. Where a third party gives only a block count it is listed in a separate context table, without a ratio.
- Our volume is reported two ways because the wiki convention is unknown: `vol reported` = `volume` in `results/bench.json`
  (grid incl. padding, levers, lamps and the y=0 floor layer; this script re-derives it from the `.rsl` file and asserts equality for all
  13 layouts); `tight` = box of the non-air tokens only, no floor layer (most favourable to us).
- Our delay is the model's critical path (`tools/graph2v.py`: torch and comparator 1 rt, repeater its setting, wire and lamp 0), i.e.
  gate delay to the lamp input. The wiki delays are the pages' own statements (S) and sometimes disagree with the page text.
- References are restricted to designs made of the components RSL can express (torch, dust, repeater, comparator, solid block).
  Piston, slab and hopper designs are listed separately. A reference is used only when it computes the same function; the wiki
  half adder has an inverted carry and is flagged.

## Result 1: volume and delay against the wiki

### Volume and delay against reference designs (like with like)

Ours = the paper's best layout by block count. `vol` is bounding-box volume: reported = rsv `volume` (includes floor layer, padding, levers, lamps); tight = non-air tokens only, no floor layer. Delay = critical path in redstone ticks (model, lamp 0). Reference = smallest stated volume among wiki designs that fit our component subset (no pistons, slabs, hoppers); S/D marks as in docs/REFERENCE_SIZES.md.

| circuit | ours: blocks (not compared) | ours: vol reported / tight | ours: delay rt | reference design | ref vol | ref delay | vol ratio (reported / tight) | delay vs that design | fastest wiki delay | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| not | 4 | 9 / 6 | 1 | Horizontal Torch Inverter (1x2x1, S) | 2 | 1 (S) | 4.5 / 3.0 | equal | 1 (Horizontal Torch Inverter) | ours larger under every reading |
| and2 | 16 | 40 / 20 | 2 | AND basic (A) (2x2x3, S) | 12 | 2 (S) | 3.33 / 1.67 | equal | 1-2 (AND subtraction (I)) | ours larger under every reading |
| nand2 | 7 | 15 / 10 | 1 | NAND B (2x1x2, S) | 4 | 1 (S) | 3.75 / 2.5 | equal | 1 (NAND A) | ours larger under every reading |
| xor2 | 31 | 60 / 25 | 2 | Basic subtraction XOR (3x4x2, S) | 24 | 1 (S) | 2.5 / 1.04 | ours slower by 1 | 1 (Basic subtraction XOR) | ours larger under every reading |
| xnor2 | 32 | 105 / 60 | 3 | XNOR B (levers) (3x6x2, S) | 36 | 2 (S) | 2.92 / 1.67 | ours slower by 1 | 2 (XNOR B (levers)) | ours larger under every reading |
| imply2 | 5 | 9 / 6 | 1 | IMPLY A (2x2x2, S) | 8 | 1 (S) | 1.12 / 0.75 | equal | 1 (IMPLY A) | inconclusive: larger as reported, not larger with floor layer and padding excluded |
| mux2 | 18 | 45 / 30 | 3 | MUX AND-gate (3x5x3, S) | 45 | 2 (S) | 1.0 / 0.67 | ours slower by 1 | 2 (MUX AND-gate) | equal as reported |
| maj3 | 29 | 75 / 50 | 3 | no reference | - | - | - | no reference | - | no reference |
| half_adder | 34 | 75 / 50 | 4 | Half adder version 2 (5x4x4, S) | 80 | not stated | 0.94 / 0.62 | no reference | - | ours smaller as reported (reference output inverted) |
| full_adder | 71 | 196 / 147 | 7 | Full adder version 3 (5x6x3, S) | 90 | not stated | 2.18 / 1.63 | no reference | - | ours larger under every reading |
| dec2to4 | 27 | 48 / 24 | 3 | no reference | - | - | - | no reference | - | no reference |
| c17 | 41 | 105 / 70 | 4 | no reference | - | - | - | no reference | - | no reference |
| or17 | 56 | 72 / 36 | 0 | no reference | - | - | - | no reference | - | no reference |

Smaller designs that use components outside our subset, or forum claims (not verified by us):

| circuit | smallest verified stated volume of any kind | kind | vol | ratio (reported / tight) |
|---|---|---|---|---|
| and2 | AND vertical piston (G) (1x3x3) | wiki, comp=no | 9 | 4.44 / 2.22 |
| xnor2 | XNOR I (piston) (7x3x1) | wiki, comp=no | 21 | 5.0 / 2.86 |
| mux2 | MUX vertical piston (1x4x6) | wiki, comp=no | 24 | 1.88 / 1.25 |
| half_adder | TheWatchMaker 'smallest half-adder' (4x5x1) | forum, comp=no | 20 | 3.75 / 2.5 |
| full_adder | Grizdale (quoted by jxu, Apr 2012) (1x9x4) | forum, comp=no | 36 | 5.44 / 4.08 |

Reading the table:

- Nine of the 13 best layouts have a stated reference volume; for MAJ3, the 2-to-4 decoder, c17 and OR-17 there is none
  (OR-17: the wiki sizes n-input ORs only by formula and for isolated inputs, a different spec). For the 1-bit comparator and NIMPLY the
  wiki has no design at all; our eq8/12/16 comparators and NIMPLY are not among the 13 best layouts anyway (eq has no candidates).
- **Larger under every reading:** NOT (3.0-4.5x), AND (1.7-3.3x), NAND (2.5-3.8x), XOR (1.04-2.5x), XNOR (1.7-2.9x), full adder
  (1.6-2.2x). The XOR is the closest: our 5 x 5 x 1 box against 24 for the wiki's two-comparator "basic subtraction XOR", which is also
  faster (1 rt against our 2).
- **At parity only under the most favourable reading:** IMPLY (1.12 reported, 0.75 tight against 8), 2:1 MUX (1.0 / 0.67 against 45, but 3 rt
  against 2), half adder (0.94 / 0.62 against 80, but the wiki's carry is inverted and it states no delay). None is clearly smaller.
- **Never faster.** Equal delay for NOT, AND, NAND, IMPLY; 1 rt slower for XOR, XNOR and MUX. The wiki states no delay for any adder; the forum
  claims a 2-tick pistonless full adder and a 4-5 tick tileable adder, our full adder has 7 rt (cout) / 6 rt (s).
- With pistons or unverified forum claims the gaps widen (second table): the piston half adder 4x5x1 (2012, poster's claim) is 2.5-3.8x smaller
  than ours, the quoted 1x9x4 full adder is 4.1-5.4x smaller.
- Our seeds are far from community level: the XOR seed has volume 108 against 24-27 on the wiki, the full-adder seed 720 against 90
  (bench.json). The 23-78 % "reduction" is measured against these textbook seeds, not against anything a player would build.
- Block counts of other tools (third table) point the same way where the counting is similar: Redstone-Compiler XOR 19, AND 12, full adder
  59 (all D, input levers included) against our 31, 16, 71; a forum full adder with 45 blocks (S, counting rule unknown). Compiler cell
  benchmarks of REDA (hundreds of blocks) are not community records and do not bear on the question.

## Result 2: how many best layouts rely on gaming

The paper's "8 of 13" comes from a file-name rule (`paper/gen.py`, `GAMING = (cand_hillclimb, cand_levers_on_blocks, cand_lever_on_block)`),
not from the layouts' content. This page classifies from the content. Definitions: **a** genuine compaction (fewer or simpler
components, folded buses, shared logic); **b1** I/O placement (lever on the block the torch hangs on, lever on the lamp, lamp against
the torch), which removes routing between I/O and gate; **b2** wire replaced by a sandstone block, which saves the floor block below the wire.

Evidence: (i) all 7 accepted hill-climb steps behind the five hill-climb best layouts (`results/hillclimb/`: and2 1, xor2 2, xnor2 2, maj3 1,
or17 1) are `w` -> `#` (asserted by the script), and in all five best hill-climb layouts the bounding-box volume equals the parent's
(b2 saves blocks, never space); (ii) a structural detector finds levers standing on a torch block or on a lamp; (iii) the layouts' own
comments.

### Moves used by each best layout

Labels: a = genuine compaction, b1 = I/O placement (lever on the gate's torch block or on the lamp), b2 = wire replaced by a sandstone block (saves the floor block below). Support: manual reading of the .rsl files, the hill-climb logs (`results/hillclimb`) and a structural detector in this script; the layouts themselves are accepted by the gate (proof/certificate/cosim), which says nothing about genuineness.

| circuit | best | paper filename rule | detector hits | verdict | genuine part (a) | gaming part (b) | missing evidence |
|---|---|---|---|---|---|---|---|
| not | 4 (cand_lever_on_block.rsl) | gaming | lever_on_block, lever_on_torch_block | **gaming** | none beyond the textbook 1-torch inverter | b1: lever stands on the block the torch hangs on; lamp is adjacent to the torch; the 5 wire/floor blocks of the seed disappear because I/O sits against the gate | none for the classification; the physical circuit equals the wiki's torch inverter plus I/O |
| and2 | 16 (cand_hillclimb.rsl) | gaming | wire->block step | **mixed** | a: torch AND replaced by one subtract comparator + 1 torch (25 -> 17 blocks) | b2: hill-climb step 17 -> 16 replaces one wire by a sandstone block, which needs no floor block | none |
| nand2 | 7 (cand_levers_on_blocks.rsl) | gaming | lever_on_block, lever_on_torch_block | **gaming** | none beyond the wiki's 2-torch NAND | b1: both levers stand on their torch blocks, both torches face the lamp; wire and floor of the seed disappear (21 -> 7) | none for the classification |
| xor2 | 31 (cand_hillclimb.rsl) | gaming | wire->block step | **mixed** | a: two subtract comparators into one lamp (51 -> 33 blocks, 3 -> 4 components) | b2: two hill-climb steps 33 -> 31, each replaces a wire by a block (saves floor); the comparator layout itself has levers directly against the comparators (I/O adjacency, not quantified) | cost of the same design with I/O at a fixed distance from the gate |
| xnor2 | 32 (cand_hillclimb.rsl) | gaming | lever_on_block, lever_on_torch_block, wire->block step | **mixed** | a: comparator XOR with a torch-inverted input (53 -> 34) | b1: lever b stands on the block its inverting torch hangs on (the layout's own comment says so); b2: two hill-climb steps 34 -> 32 (wire -> block). Note the paper's filename filter counts cand_comparators as 'clean' | cost of the inverted-input variant with lever b behind a wire lead |
| imply2 | 5 (cand_levers_on_blocks.rsl) | gaming | lever_on_block, lever_on_lamp, lever_on_torch_block | **gaming** | none beyond the wiki's 1-torch IMPLY | b1: lever b stands on the lamp itself, lever a on the torch block, torch faces the lamp (23 -> 5) | none for the classification |
| mux2 | 18 (cand_comparators.rsl) | clean | lever_on_block, lever_on_torch_block | **mixed** | a: two subtract comparators into one lamp, wire 14 -> 1, torches 4 -> 1 (43 -> 18) | b1: lever s stands on block S with the inverting torch on S (layout comment); other levers sit against the comparators. Not flagged by the paper's filename filter | how many of the 25 saved blocks are I/O routing: re-cost with I/O at a fixed distance |
| maj3 | 29 (cand_hillclimb.rsl) | gaming | lever_on_block, lever_on_torch_block, wire->block step | **mixed** | a: three subtract comparators into one lamp (89 -> 30) | b1: all three levers stand on torch/comparator back blocks (layout comment); b2: one hill-climb step 30 -> 29 (wire -> block) | re-cost with I/O at a fixed distance |
| half_adder | 34 (cand_comparators.rsl) | clean | lever_on_block | **undecided** | a likely: comparator XOR shared by sum and carry (96 -> 34); 6 -> 7 components | no named pattern found: no lever on a torch block or lamp, no hill-climb step (0 accepted). 7 solid blocks are used as 'via' hops (layout comment); whether any is a wire in disguise is not shown | per-block ablation (replace each solid by wire or air, re-run the gate) or a run of the same design with fixed I/O placement |
| full_adder | 71 (cand_comparators.rsl) | clean | lever_on_block | **undecided** | a likely: comparator XOR reused for two half adders (236 -> 71) | no named pattern found: two levers stand on solid blocks (not torch blocks); 0 accepted hill-climb steps; 27 solid blocks, purpose per block not established | per-block ablation of the 27 solid blocks; I/O-placement re-cost |
| dec2to4 | 27 (cand_comparators.rsl) | clean | torch_hung_on_lamp | **undecided** | a likely: subtract comparators replace the AND-decoder (124 -> 27) | output lamps are reused as internal conductors (comment: torch hung on lamp y1; lamp y2 conducts to the y3 comparator). That is I/O reuse of the kind the paper warns about, but it is not on the paper's list of moves and its share of the saving is not measured | re-cost with lamps replaced by plain blocks plus an observer output, or with outputs isolated |
| c17 | 41 (cand_comparators.rsl) | clean | lever_on_block, lever_on_torch_block | **mixed** | a: NAND network mapped to subtract comparators (162 -> 41) | b1: lever N3 stands on the block the torch hangs on (detector); not flagged by the filename filter | re-cost with I/O at a fixed distance |
| or17 | 56 (cand_hillclimb.rsl) | gaming | wire->block step | **mixed** | a: fold the 17 levers to both sides of an 11-block bus, no repeater needed (73 -> 57); genuine only if the spec allows levers on both sides | b2: hill-climb step 57 -> 56 (wire -> block). The fold itself puts every lever within 10 blocks of the lamp, i.e. it exploits free lever placement | whether the paper's spec fixes lever placement; if it does not, the fold is fair |

Counts (manual + detector; not a proof of anything):

- **Pure gaming (b):** 3 of 13 (NOT, NAND, IMPLY): the whole reduction over the seed is I/O placement. The resulting circuits are the
  wiki's own 1-torch inverter, 2-torch NAND and 1-torch IMPLY with levers and a lamp attached.
- **Genuine core plus at least one gaming move (mixed):** 7 of 13 (AND, XOR, XNOR, MUX, MAJ3, c17, OR-17). For AND, XOR, XNOR, MAJ3 and OR-17
  the last 1-2 blocks are b2. MUX and c17 carry the lever-on-torch-block pattern that the paper lists as gaming but that its file-name rule
  does not catch.
- **Undecided:** 3 of 13 (half adder, full adder, 2-to-4 decoder). No named move is present. Half and full adder use 7 and 27 solid blocks that may be
  necessary supports and vertical hops or wire in disguise; the decoder reuses its output lamps as internal conductors. Missing evidence for
  all three: a per-block ablation (replace each solid by wire/air, re-run the gate) and a re-costing with a fixed I/O convention.
- So the paper's 8 is confirmed by content (3 pure + 5 with a b2 step), and a content check finds 10 of 13 with a named gaming move
  (adds MUX and c17). Volume shows the same thing from the other side: b2 does not change it at all.
- "Excluding such layouts, 10 circuits still have a smaller certified layout" (`paper/bench_sentence.tex`) is a file-name count. By content
  only 6 circuits have an accepted candidate without a named gaming move (AND 25 -> 17, XOR 51 -> 33, OR-17 73 -> 57, and the undecided half adder
  96 -> 34, full adder 236 -> 71, decoder 124 -> 27). XNOR, MUX, MAJ3 and c17 drop out because their "clean" candidates put a lever on a torch block.

### Block counts of other designs (context only; blocks, not volumes; conventions differ)

| circuit | source | blocks | mark | note | ours (blocks) |
|---|---|---|---|---|---|
| xor2 | Redstone-Compiler xor-gate-shortest.nbt | 19 | D | counts include input levers | 31 |
| xor2 | MinecraftHDL XOR | 23 | D | 7 torch, 1 repeater, rest wool/dust | 31 |
| xor2 | REDA XOR cell with routing and I/O | 414 | S | compiler output, not a hand design | 31 |
| and2 | Redstone-Compiler and test circuit | 12 | D | counts include input levers | 16 |
| and2 | MinecraftHDL AND(2) | 12 | D | the paper of that tool says 'a minimum of ten blocks' (S) | 16 |
| and2 | REDA AND cell with routing and I/O | 164 | S | compiler output | 16 |
| not | REDA NOT cell with routing and I/O | 38 | S | compiler output | 4 |
| xnor2 | REDA XNOR cell with routing and I/O | 374 | S | compiler output | 32 |
| mux2 | MinecraftHDL MUX 2:1 | 22 | D |  | 18 |
| mux2 | REDA MUX cell with routing and I/O | 494 | S | compiler output | 18 |
| full_adder | Redstone-Compiler full-adder.nbt | 59 | D | counts include input levers | 71 |
| full_adder | lolo_2345, minecraftforum, Jun 2024 | 45 | S | 'contains 45 blocks in total'; what is counted (floor? I/O?) is not stated | 71 |
| full_adder | REDA full adder benchmark | 1065 | S | compiler output | 71 |

## What this does and does not show

Shows (manual, from repo data):

- Measured as bounding-box volume against stated wiki designs of the same function and component kinds, none of the 13 best layouts is
  demonstrably smaller; six are larger under every reading of the unstated wiki conventions, three are at parity at best. None is faster.
- The block-count gains are relative to our own wire-heavy textbook seeds and are partly I/O placement and floor accounting. b2 moves
  change the block count without changing the volume.
- The paper's file-name rule for gaming undercounts: by content 10 of 13 best layouts contain a named gaming move, and only 6 circuits keep a
  smaller certified layout once such candidates are excluded.

Does not show:

- That the layouts are bad designs. All 13 best layouts are accepted by the gate (proof, LRAT certificate and cosim on both backends, as recorded
  in `results/bench.json`; not re-run for this page). The point is only that the search results are not shown to beat human work and that the
  metric rewards some moves that a player would not count as compaction.
- That the wiki designs are correct, minimal or comparable in convention. The wiki contradicts itself in places (`docs/REFERENCE_SIZES.md`, "Things
  to watch"); which axis is which, and whether I/O and a base layer are inside the box, are not stated. Reference numbers are transcribed
  from that file by manual reading; the S/D marks are the collector's, and neither the wiki nor the forum numbers were re-checked in the game.
- Anything about the forum "smallest ever" claims beyond what the posters wrote; they use pistons, hoppers and observers that RSL cannot
  express, and one number is unverified (search snippet only, excluded from the ratios).
- That the gaming labels are exact. The b1 detector is structural (a lever on a block with a wall torch hung on it, a lever on a lamp). Whether a
  given lever placement would survive a fixed I/O convention was not tested; that needs a re-costing under such a convention (the paper's own
  suggestion: "I/O conventions and timing in the objective"). Layouts marked undecided were not ablated.
- Anything about larger circuits. The adders, comparators and multiplier have no candidates, so no compaction claim exists for them.

## Where the paper looks overstated

1. `bench_sentence.tex`: "8 of the 13 best layouts use moves ..." understates by content (10 of 13 with a named move); the count is by file name.
2. `bench_sentence.tex`: "excluding such layouts, 10 circuits still have a smaller certified layout, by 22-78 %": by content 6 (3 of them undecided),
   and the percentages are against our own seeds, not against community designs.
3. Fig. `shots` and Table `bench` report the XOR (31) and full adder (71) by block count. Those counts include lever, lamp and floor
   and cannot be set beside wiki sizes; by volume the two are 1.04-2.5x and 1.6-2.2x larger than the wiki designs, and slower.
4. The introduction's aim ("one that makes them compact and fast") is not supported as a result against community baselines, and the table caption
   already says compact layouts are usually slower; the text should not imply the search found something a player could not.

## Recommended wording for the paper (not inserted anywhere)

> Block counts in \cref{tab:bench} are relative to our own textbook seeds and include levers, lamps and floor; they are not comparable
> to the bounding-box sizes on the Minecraft Wiki. Measured by volume, our best NOT, AND, NAND, XOR, XNOR and full-adder layouts are between
> 1.0 and 4.5 times larger than the smallest wiki design of the same function, and none is faster; IMPLY, the 2:1 multiplexer and the half adder
> are at parity under the most favourable reading of the wiki's unstated conventions. Ten of the thirteen best layouts use levers placed on torch blocks or lamps or wire replaced by a block,
> so we claim certified compaction relative to our seeds, not records.
