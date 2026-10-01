<!-- collected 2026-09-28 by a research sub-agent from minecraft.wiki, MinecraftHDL, rtl2mc, REDA, Redstone-Compiler and forums; S = stated by the source, D = derived -->
I collected all three sections. The main finding: the wiki gives stated footprints and delays for every basic gate, but the full adders have no stated delay and two of them have no stated size. For 1-bit comparators and NIMPLY there are no designs on minecraft.wiki at all.

**How to read the tables**
- **S** means the number is printed on the page, in the repo, or in the paper. **D** means I derived it, either by counting sprites in the wiki's schematic source (`{{Schematic}}` wikitext) or by reading source code.
- Delays are in redstone ticks (rt). 1 rt = 2 game ticks = 0.1 s.
- The wiki never says which axis is which in "A×B×C". Only the XOR table labels its sizes (X×Z×Y). Sizes are copied exactly as printed.
- Components: T = torch, R = repeater, C = comparator, P = sticky piston, rd = dust. My D counts are T/R/C/P only. My dust counts would include the input and output leads, so I left them out.

## 1. Minecraft Wiki reference designs (all sizes and delays are S unless marked D)

| Gate | Design (page label) | Size (volume) | Delay | Components | Properties | Src |
|---|---|---|---|---|---|---|
| NOT | Torch Inverter (text) | not stated | 1 | — | 1-wide, flat (horizontal only), silent, tileable; burns out faster than a 3-clock | [Logic#NOT](https://minecraft.wiki/w/Redstone_circuits/Logic#NOT_gate) |
| NOT | Horizontal Torch Inverter | 1×2×1 (2) | 1 | D: 1T | 1-wide, 1-high, silent, tileable | [Logic/NOT](https://minecraft.wiki/w/Redstone_circuits/Logic/NOT) |
| NOT | Vertical Torch Inverter | 1×1×3 (3) | 1 | D: 1T | 1-wide, silent, tileable | same |
| NOT | In-line / Corner Subtraction Inverter | 2×2×2 (8) each | 2 (the Logic page text says 1) | D: 1C, 1R, 1 lever | flat, silent | same |
| NOT | Ground Instant Inverter | 2×4×3 (24) | 0, cooldown 2 | D: 2P, 1R, redstone block | instant | same |
| NOT | 1-Wide Instant Inverter | 1×4×4 (16) | 0, cooldown 2 | D: 1P, 1R, 1C, hopper | 1-wide; text says "2-tileable" | same |
| OR | Minimal (A) | 1×1×2 (2) | 0 | S: 1 rd, 0T; 3 inputs | flat, instant; inputs not isolated | [Logic/OR](https://minecraft.wiki/w/Redstone_circuits/Logic/OR) |
| OR | Torch-isolated (B) | 1×3×2 (6) | 2 | S: 1T, 1 rd (the schematic shows 2T; text calls it NOR+NOT) | flat, silent, isolated | same |
| OR | Repeater-isolated (C) | 2×n×3 (12+); table says 6n | 1 | S: n R, n rd; up to 60 inputs | flat, silent, isolated | same |
| OR | Vertical (D) | 1×4×4 (16) | 2 | S: 2T, 1R, 4 rd | 1-wide | same |
| OR | Slab-isolated (E) | 3×n×3 (12+); table says 9n | 0 | S: 2n rd; about 30 inputs max | instant | same |
| NOR | Basic (A) | 2×1×1 (2) | 1 | S: 1T, 0 rd; 3 isolated inputs | — | [Logic/NOR](https://minecraft.wiki/w/Redstone_circuits/Logic/NOR) |
| NOR | 4-input (B) | 2×3×3 (18) | 1 | S: 1T, 5 rd | two levels | same |
| AND | Basic (A) | 2×2×3 (12) | 2 | S: 3T, 1 rd | silent, tileable | [Logic/AND](https://minecraft.wiki/w/Redstone_circuits/Logic/AND) |
| AND | Adjacent-input (B) | 3×2×2 (12) | 2 | S table: 0T, 1R, 1 piston; D schematic: 3T and no piston (the table row looks shifted) | silent | same |
| AND | Piston + repeater (C) | 2×3×2 (12) | 1 on Bedrock; on Java 1, or instant when the top input turns off | S: 1R, 1P | flat | same |
| AND | Vertical (D) | 1×4×4 (16) | 2 | S: 3T, 4 rd | 1-wide, silent | same |
| AND | Vertical + repeater (E) | 1×5×3 (15) | 2 | S: 3T, 1R | 1-wide | same |
| AND | Piston (F) | 2×3×3 (18); table says 12 | 1 turning off, instant turning on | S: 1P, 3 rd | — | same |
| AND | Vertical Piston (G) | 1×3×3 (9) | Bedrock: 2 top / 1 bottom; Java: 1, or 2 when the top input activates | S: 1T, 1R, 1P | 1-wide | same |
| AND | 3-input (H) | 1×3×3 (9); table says 18 | 2 | S: 4T | silent | same |
| AND | Subtraction (I) | 3×3×2 (18) | 2 (bottom input 1) | S: 1T, 1C | flat, silent | same |
| AND | 3-in Subtraction + repeater (J) | 2×5×2 (20) | 3 | S: 2T, 3R, 3C | flat | same |
| AND | Multi-input | 3×2×(N+1) | "2-tick" | D (4-input drawing): 5T, 4R | — | same |
| NAND | A / B / C | 1×2×3 (6) / 2×1×2 (4) / 3×3×1 (9) | 1 each | S: 2T each; 1 / 3 / 3 rd | inputs isolated | [Logic/NAND](https://minecraft.wiki/w/Redstone_circuits/Logic/NAND) |
| XOR | For two levers (D) | 3×3×3 (27) | 2 | S: 3T, 3 rd; needs levers | "tiny" | [Logic/XOR](https://minecraft.wiki/w/Redstone_circuits/Logic/XOR) |
| XOR | Common (F) | 3×3×4 (36); an older, hidden version of the table says 3×3×3 | 3 | S: 5T, 4 rd (the schematic shows 7 torches) | "most widely used" torch-only XOR | same |
| XOR | Repeaters + piston (H) | 3×4×2 (24) | 0–2 | S: 1T, 2R, 1P, 2 rd | "faster and more compact" | same |
| XOR | Input repeaters (I) | 3×4×3 (36) | 2–3 | S: 3T, 2R, 6 rd | — | same |
| XOR | Transparency-based (J) | 3×4×4 (48) | "2-1" | S: 3T, 9 rd, 3 transparent blocks | two levels | same |
| XOR | T-flip-flop XOR | not stated | not stated | D: 2 observers, 1P, redstone block | inputs must not change at the same time | same |
| XOR | Basic / Repeated / Inverted Subtraction XOR | 3×4×2 (24) / 4×4×2 (32) / 4×4×2 (32) | 1 / 2 / 2 | D: 2C / 2C+2R / 2C+2T | flat, silent | [subtraction xor](https://minecraft.wiki/w/Redstone_circuits/Logic/subtraction_xor_gate) |
| XNOR | A / B (levers) / F / I (piston) | 3×8×2 (48) / 3×6×2 (36) / 5×5×2 (60) / 7×3×1 (21) | 3 / 2 / 2 / 1–2 | S: 8T / 4T / 4T / 1T+3R+1P | F's output points backward | [Logic/XNOR](https://minecraft.wiki/w/Redstone_circuits/Logic/XNOR) |
| IMPLY | A / B / C / D | 2×2×2 (8) / 2×3×3 (18) / 2×3×3 (18) / 1×3×3 (9) | 1 / 1 / 2 / 1 | S: 1T / 1T / 3T / 1T | only C isolates both inputs and the output; for C, 2 rt when output is 1 and 1 when 0; the others are instant when output is 1 | [Logic/IMPLIES](https://minecraft.wiki/w/Redstone_circuits/Logic/IMPLIES) |
| NIMPLY | — | no design on the wiki; only a one-line mention | — | — | — | [Logic](https://minecraft.wiki/w/Redstone_circuits/Logic) |
| Piston gates | NOT / OR / AND / IMPLIES / XOR / XNOR | only OR has sizes, in captions: "6\*3\*5", smaller "6\*1\*5" | not stated | D: XOR 2T+2R+1P; XNOR 1T+3R+1P | XOR/XNOR "smaller and faster than redstone-only" | [Piston](https://minecraft.wiki/w/Redstone_circuits/Piston) |
| Half adder | Version 1 (text only) | not stated | not stated | — | first full adder minus its second XOR | [Arithmetic logic](https://minecraft.wiki/w/Tutorial:Arithmetic_logic) |
| Half adder | Version 2 | 5×4×4 | not stated | S gates: XNOR, IMPLIES; D: 7T | carry output inverted | [Half adder](https://minecraft.wiki/w/Tutorial:Arithmetic_logic/Half_adder) |
| Full adder | Version 1 | not stated (screenshot file name says "4-wide") | not stated | S gates: 2 XOR, 2 AND, 1 OR; D: 4 levels, 8×4 footprint without I/O cells, 12T | tiles by carry | [Full adder 1](https://minecraft.wiki/w/Tutorial:Arithmetic_logic/Full_adder_1) |
| Full adder | In-line, two wide | not stated | not stated | D: 5 layers, 3×12 without I/O, 16T, 1R | "two wide", tileable | [Two wide](https://minecraft.wiki/w/Tutorial:Arithmetic_logic/Two_wide_full_adder) |
| Full adder | Version 2 | 6×12×5 including I/O | not stated | S gates: 2 XNOR, IMPLIES, NOT, OR, AND; D: 16T | carry in and out inverted | [Full adder 2](https://minecraft.wiki/w/Tutorial:Arithmetic_logic/Full_adder_2) |
| Full adder | Version 3 | 5×6×3 | not stated | D: 20T | carry in and out aligned | [Full adder 3](https://minecraft.wiki/w/Tutorial:Arithmetic_logic/Full_adder_3) |
| 4-bit adder | Ripple | 23×12×5 | text: "Each AND gate takes 2 ticks", so 8 rt of carry for 4 bits | S gates: 7 XNOR, 4 IMPLIES, 4 NOT, 3 OR, 3 AND | — | [Arithmetic logic](https://minecraft.wiki/w/Tutorial:Arithmetic_logic) |
| 2:1 MUX | AND-Gate / Dust-Cut / Piston / Vertical Piston | 3×5×3 (45) / 3×3×3 (27) / 4×4×2 (32) / 1×4×6 (24) | 2 / 0 (1.5 on high-to-low) / 1 / 1 | D: 5T+1R / 1P+slab / 1P+2R / 1P+2R | silent / — / flat / 1-wide | [Misc#Multiplexer](https://minecraft.wiki/w/Redstone_circuits/Miscellaneous#Multiplexer) |
| Decoder | 3-bit to 1-of-8, per output line | 5×3×2 to 5×5×3 ("5×5×3 at the largest") | not stated | S: 1–4T, 7–12 rd per line | separating diodes not counted | [Adv. circuits](https://minecraft.wiki/w/Tutorial:Advanced_redstone_circuits#Binary_to_1-of-8) |
| Decoder | 4-bit to 1-of-16, per output line | 3×3×2 to 3×5×2 | not stated | S: 1–5T, 2 rd per line | — | same |
| 1-bit comparator | — | no design found on the wiki (searched); XNOR works as 1-bit equality | — | — | — | — |

## 2. HDL-to-redstone compilers

| Tool | Cell or feature | Footprint | Delay | Built from, and notes | Src |
|---|---|---|---|---|---|
| MinecraftHDL | NOT | S: 1×1×3 (X×Y×Z) | D: 1 | wool block, wall torch, dust | [LogicGates.java#L88](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/LogicGates.java#L88) |
| MinecraftHDL | RELAY | S: 1×1×3 | D: 1 | dust, repeater, dust; inserted on every layer an edge skips | [#L96](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/LogicGates.java#L96) |
| MinecraftHDL | AND(n) | S: (2n−1)×2×4 | D: 2 (+1 when n≥9) | D: NOR of torch-inverted inputs; the 2-input version is 3T, 5 wool, 4 rd = 12 blocks. Paper (S): a 2-input AND needs "a minimum of ten blocks" | [#L104](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/LogicGates.java#L104) |
| MinecraftHDL | OR(n) | S: (2n−1)×2×4, but only y=0 is used | D: 1 | D: one repeater per input into a dust merge; the 2-input version is 8 blocks | [#L137](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/LogicGates.java#L137) |
| MinecraftHDL | XOR (2 inputs) | S: 3×2×7 | D: 4 (3 torch levels + output repeater) | D: 7T, 1R, 23 blocks. A sticky-piston XOR is commented out at L198 | [#L162](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/LogicGates.java#L162) |
| MinecraftHDL | MUX 2:1 | S: 5×2×6 | D: 4 on the select path, 3 on the data paths | D: 5T, 3R, 22 blocks; pins A at x=0, S at x=2, B at x=4 ([MuxPins.java#L30](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/routing/pins/MuxPins.java#L30)) | [#L228](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/LogicGates.java#L228) |
| MinecraftHDL | I/O, HIGH/LOW, D_LATCH | 1×2×1; 1×1×1; 3×1×4 | — | the README says sequential circuits are not supported | same file, L28–65, L262–289 |
| MinecraftHDL | Placement and routing | pins on even X (2-block pitch); 1-block gap between gates in a layer; channel length 2+3×tracks, height 3 | — | Layers by logic depth along Z. Left-edge channel routing with a vertical-constraint graph. Crossings are vertical columns of dust at y=0 under tracks of wool+dust at y=1–2, so two routing levels. Paper says repeaters "at least every 15 blocks"; the code puts them every 10 on columns and every 14 on tracks longer than 19. Stone floor under everything | [IntermediateCircuit.java#L239](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/IntermediateCircuit.java#L239), [Channel.java#L59](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/routing/Channel.java#L59), [paper](https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/markdown/minecrafthdl-digital-synthesis.pdf) |
| MinecraftHDL | Results | 7-segment driver: S 83 wide × 442 long | — | Paper Table 1 (gate counts only): 1-bit adder 5 gates, 2:1 mux 4, 4:1 mux 7 after optimisation. No adder or mux sizes, only screenshots | paper §6 |
| rtl2mc | RMAP_NOR2 / RMAP_INV | S: 17×1×6 (Liberty area 102) | S: 8 game ticks = 4 rt | No torches: a subtract-mode comparator with a redstone block behind it, plus 5R and 23 rd | [logic_cells.py#L18](https://github.com/NTP17/rtl2mc/blob/cbe416ddf9f0dcb54b3f58e0dba7d4b569c45797/redstone_pdk/logic_cells.py#L18), [mapping.lib#L27](https://github.com/NTP17/rtl2mc/blob/cbe416ddf9f0dcb54b3f58e0dba7d4b569c45797/views/rtl-mapping/mapping.lib#L27) |
| rtl2mc | RMAP_DFF | S: 17×1×13 (area 221) | S: clock-to-Q 14 game ticks | locked repeaters | [logic_cells.py#L33](https://github.com/NTP17/rtl2mc/blob/cbe416ddf9f0dcb54b3f58e0dba7d4b569c45797/redstone_pdk/logic_cells.py#L33) |
| rtl2mc | Placement and routing | S: X pitch 24, one net per bus track at Z pitch 8 | — | Logic at y=84, buses at y=80, so crossings are vertical. A repeater every 8 blocks. Synthesised with `abc -g NOR` | [router.py#L47](https://github.com/NTP17/rtl2mc/blob/cbe416ddf9f0dcb54b3f58e0dba7d4b569c45797/redstone_pdk/router.py#L47) |
| rtl2mc | Results | full adder: S 12 cells, 12,164 blocks; D 389×7×190, about 298 rt. mux2: S 3,760 blocks; D 173×7×126, 128 rt | — | D (re-run by the rtl2mc sub-agent): xor2 3,932 blocks; half adder 4,232 | [validation-summary.json#L203](https://github.com/NTP17/rtl2mc/blob/cbe416ddf9f0dcb54b3f58e0dba7d4b569c45797/docs/validation-summary.json#L203) |
| REDA | NOR1/2/3 cells; OR as a dust merge | S: 2×1×3 / 3×1×3 / 3×1×4 | 1 torch = 1 rt | stone block + wall torch; AND, XOR, MUX are built from NOR recipes | [topology.rs#L1386](https://github.com/Pr0gCat/REDA/blob/d8f3af049f2396f29023a4d62cdb15583d3e8035/src/compile/topology.rs#L1386) |
| REDA | Single cells, compiled alone with routing and I/O | S blocks: NOT 38, AND 164, OR 124, XOR 414, XNOR 374, MUX 494 | S settle, in game ticks: 8 / 11 / 14 / 28 / 22 / 30 | table in the repo's cell-cost doc | [cell-type-costs.md#L87](https://github.com/Pr0gCat/REDA/blob/d8f3af049f2396f29023a4d62cdb15583d3e8035/docs/superpowers/specs/2026-08-08-cell-type-costs.md#L87) |
| REDA | Placement and routing | S: slot pitch 14, track spacing 5, band height 2 | — | rows by logic level with channels; tracks and columns on different Y layers; left-edge assignment | [mod.rs#L1009](https://github.com/Pr0gCat/REDA/blob/d8f3af049f2396f29023a4d62cdb15583d3e8035/src/compile/mod.rs#L1009) |
| REDA | Full adder benchmark | S: 35×5×107, 1,065 blocks, 22 NOR | S: 46 game ticks = 23 rt | — | [README#L47](https://github.com/Pr0gCat/REDA/blob/d8f3af049f2396f29023a4d62cdb15583d3e8035/README.md#L47) |
| Redstone-Compiler | No fixed cells | — | none stated | NOT = torch, OR = dust; placement by search in a 3D box, then A* routing | [local_placer/mod.rs#L82](https://github.com/Redstone-Compiler/redstone-compiler/blob/cc997732b82d957a8b5cc80d14c07b375562dd9d/src/transform/place_and_route/local_placer/mod.rs#L82) |
| Redstone-Compiler | Generated test circuits (counts include input levers) | D: XOR 3×4×4 (19 blocks, 5T); AND 5×2×3 (12, 3T); half adder 5×5×5 (36, 5T); full adder 5×5×7 (59, 10T) | D: XOR about 3 torch levels | parsed from the repo's .nbt files. `test/half-adder.nbt` is actually a 3-input sum circuit | [xor-gate-shortest.nbt](https://github.com/Redstone-Compiler/redstone-compiler/blob/cc997732b82d957a8b5cc80d14c07b375562dd9d/test/xor-gate-shortest.nbt), [full-adder.nbt](https://github.com/Redstone-Compiler/redstone-compiler/blob/cc997732b82d957a8b5cc80d14c07b375562dd9d/test/full-adder.nbt) |

## 3. Published "smallest" or "fastest" claims

None of these are maintained records. They are forum claims, and all numbers are as the poster stated them.

| Circuit | Claim | Who / when | Src |
|---|---|---|---|
| XOR | 1×4×7, "smallest one wide tileable XOR gate that I know of" with both inputs on the same side. Uses sticky pistons, hopper loops and an observer. The poster later says it is technically an XNOR | metamilo, Jan 2019 | [minecraftforum](https://www.minecraftforum.net/forums/minecraft-java-edition/redstone-discussion-and/redstone-creations/2943682-very-small-fast-and-tileable-xor-gate-1x4x7) |
| XOR | 1-tick comparator XOR, "2-wide (3-wide if using side-by-side)" | UminekoRox, Aug 2013 | [minecraftforum](https://www.minecraftforum.net/forums/minecraft-java-edition/redstone-discussion-and/redstone-creations/354971-1-tick-comparator-based-xor) |
| XOR / AND | comparator XOR "5x6"; "tiny 2x3 AND gate" | SuperSpasm, Jan 2013 | [minecraftforum](https://www.minecraftforum.net/forums/minecraft-java-edition/redstone-discussion-and/351012-comparator-xor-extremely-compact-and-logic-gates) |
| XOR | "5 torch XOR … all you really need is 3 torches"; disputed in the thread | PNWMan, Open Redstone Engineers (ORE) forum, Jul 2015 | [ORE forum](https://forum.openredstone.org/thread-7163-post-41765.html) |
| Full adder | "Grizdale made a 1x9x4 one", in reply to a 9x9x5 design called one of the smallest | jxu, Apr 2012 | [minecraftforum](https://www.minecraftforum.net/forums/minecraft-java-edition/redstone-discussion-and/339217-flat-adder) |
| Full adder | "Smallest i've seen … (5x6x3) by howlingmonkey". The wiki's Version 3 full adder is also stated as 5×6×3; I did not confirm they are the same design | zhyrek, Mar 2011 | [minecraftforum](https://www.minecraftforum.net/forums/minecraft-java-edition/redstone-discussion-and/348661-smallest-full-adder-how-to-do-redstone-efficiently) |
| Full adder | 2x10x8 with 7 torches; n-bit ripple takes "3n+4 torch delays" | Exasperation, 2011 (same thread) | same |
| Adder and half adder (piston) | "smallest adder (that I know of) is 9x4x1 … at most 4x10x1"; "smallest half-adder … 4x5x1" | TheWatchMaker, Jan 2012 | [minecraftforum](https://www.minecraftforum.net/forums/minecraft-java-edition/redstone-discussion-and/336177-full-adder-most-compact) |
| Adder per bit | "most compact binary adder": 8×4×2 = 64 blocks per bit, tileable version 9×4×2; a reply claims a vertical 72 blocks per bit | embizone and slugdude, ORE forum, Jul 2016 | [ORE forum](https://forum.openredstone.org/thread-10253.html) |
| Adder (fast) | 4-tick, 2-wide tileable, 12×2×5, instant carry. A later reply says it is really 5 ticks | jxu, Apr 2012 | [minecraftforum](https://www.minecraftforum.net/forums/minecraft-java-edition/redstone-discussion-and/346910-4-tick-adder-2-wide-tileable-instacarry) |
| Full adder (fast) | "first pistonless 2 tick full adder"; poster says it was not built for compactness | konsumlamm, ORE forum, Apr 2017 | [ORE forum](https://forum.openredstone.org/printthread.php?tid=12167) |
| Full adder | "contains 45 blocks in total" | lolo_2345, Jun 2024 | [minecraftforum](https://www.minecraftforum.net/forums/minecraft-java-edition/redstone-discussion-and/redstone-creations/3201348-compact-redstone-full-adder-maybe-one-of-the) |
| Full adder | "Ultra compact full adder V1.2": 5×8×2, 80-block bounding box. **Unverified**: the page returned 403 and these numbers come only from a search snippet | minecraft-schematics #30956 | [link](https://www.minecraft-schematics.com/schematic/30956/) |

## Things to watch before using these numbers

- **The wiki contradicts itself in places.**
  - AND: the table row for B (0 torches, 1 piston) does not match its schematic (3 torches, no piston). F's volume is 18 in the caption but 12 in the table; H's is 9 in the caption but 18 in the table.
  - OR B: the table says 1 torch, but the schematic has 2.
  - XOR F: the table says 5 torches, but the schematic shows 7. The visible table gives F as 3×3×4, while an older version hidden in the page source says 3×3×3.
  - NOT: the Logic page text says the subtraction inverter takes 1 tick; the gallery captions say 2.
- **No maintained record list exists.** The old wiki.openredstone.org does not resolve. The unofficial ORE wiki (ore.miraheze.org) has 11 pages and no size numbers.

Everything is in `refsizes/` (a local scratch directory of the collecting agent): the raw wiki pages (`*.wiki`), the schematic counter `parse_schem.py`, the four cloned repos under `repos/`, and the two sub-agents' scripts in `rtl2mc_scratch/` and `reda_scratch/`. Nothing was posted anywhere.
