#!/usr/bin/env python3
"""E3: compare the benchmark's best layouts with community reference sizes, like with like.

Reads (repo data only, no network):
  results/bench.json          blocks, rsv bounding-box volume, critical path (rt, model) per layout
  results/hillclimb/*.json    step logs of the certified local search (which cell changed how)
  circuits/*/cand_*.rsl       the layouts themselves (parsed here for a tight bounding box and move detectors)
  paper/gen.py                the filename rule that the paper uses to count "objective gaming" layouts
and the reference table REFS below, transcribed from docs/REFERENCE_SIZES.md (collected 2026-09-28).
Nothing is fetched. Nothing in the repo is modified. Writes results/e3_records.json and prints Markdown.

Metric rule (the point of this script): only volumes are compared with volumes, and delays (redstone ticks)
with delays. The paper's headline "blocks" (levers + lamps + floor included) is never compared with a
volume. Block counts of other tools are listed in a separate context table and never turned into ratios.

Volume definitions for our layouts
  vol_rsv        `volume` in bench.json: (W)x(layers+1)xD of the RSL grid, always including the floor layer
                 y=0, all '.' padding inside the grid, the levers and the lamps.
  vol_tight      bounding box of the non-air tokens only, no floor layer (tightest reading in our favour).
  vol_tight_fl   as vol_tight plus one layer when the layout has auto-floor blocks (floor: auto, default).
The wiki never says whether its A x B x C includes input/output devices or a base layer (REFERENCE_SIZES.md,
"How to read the tables"), so a range [vol_tight, vol_rsv] is reported instead of one number.

Usage: python3 tools/e3_records.py [--md FILE]      (run from anywhere)
"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ------------------------------------------------------------------------------------------------
# Reference table. Transcribed from docs/REFERENCE_SIZES.md; nothing added from memory.
#   dims     "AxBxC" as printed (the wiki does not say which axis is which; the product is what we use)
#   sm / dm  S = stated by the source, D = derived (by the collecting sub-agent)
#   delay    redstone ticks: int, (lo, hi) or None (not stated)
#   comp     'subset'  = built from torch / dust / repeater / comparator / solid block, i.e. inside our RSL subset
#            'no'      = needs pistons, slabs, hoppers or observers (not expressible in RSL)
#            'unclear' = the source contradicts itself or does not say
#   func     'yes' same function; 'inverted' same up to an inverted output; 'no' different function
#   kind     wiki / forum / compiler
# ------------------------------------------------------------------------------------------------
W = "https://minecraft.wiki/w/Redstone_circuits/Logic/"
TUT = "https://minecraft.wiki/w/Tutorial:Arithmetic_logic"
MHDL = "https://github.com/itsfrank/MinecraftHDL/blob/c66690ae2f1ee2b04aae214a694eb6fe0e03d326/src/main/java/minecrafthdl/synthesis/LogicGates.java"
RC = "https://github.com/Redstone-Compiler/redstone-compiler/blob/cc997732b82d957a8b5cc80d14c07b375562dd9d/test/"
MCF = "https://www.minecraftforum.net/forums/minecraft-java-edition/redstone-discussion-and/"


def R(circuit, kind, design, dims, sm, delay, dm, comp, src, note="", func="yes", unverified=False):
    vol = None
    if dims:
        vol = 1
        for p in dims.split("x"):
            vol *= int(p)
    return dict(circuit=circuit, kind=kind, design=design, dims=dims, vol=vol, size_mark=sm if dims else None,
                delay=delay, delay_mark=dm if delay is not None else None, comp=comp, src=src, note=note,
                func=func, unverified=unverified)


REFS = [
    # ---- NOT
    R("not", "wiki", "Horizontal Torch Inverter", "1x2x1", "S", 1, "S", "subset", W + "NOT", "components D: 1 torch"),
    R("not", "wiki", "Vertical Torch Inverter", "1x1x3", "S", 1, "S", "subset", W + "NOT"),
    R("not", "compiler", "MinecraftHDL NOT cell", "1x1x3", "S", 1, "D", "subset", MHDL + "#L88"),
    R("not", "compiler", "REDA NOR1 cell", "2x1x3", "S", 1, "S", "subset",
      "https://github.com/Pr0gCat/REDA/blob/d8f3af049f2396f29023a4d62cdb15583d3e8035/src/compile/topology.rs#L1386"),
    # ---- AND (2-input)
    R("and2", "wiki", "AND basic (A)", "2x2x3", "S", 2, "S", "subset", W + "AND"),
    R("and2", "wiki", "AND adjacent-input (B)", "3x2x2", "S", 2, "S", "unclear", W + "AND",
      "table row (0 torch, 1 piston) contradicts the schematic (3 torch)"),
    R("and2", "wiki", "AND piston + repeater (C)", "2x3x2", "S", (1, 1), "S", "no", W + "AND",
      "delay 1 on Bedrock; Java 1, or instant when the top input turns off"),
    R("and2", "wiki", "AND vertical (D)", "1x4x4", "S", 2, "S", "subset", W + "AND"),
    R("and2", "wiki", "AND vertical + repeater (E)", "1x5x3", "S", 2, "S", "subset", W + "AND"),
    R("and2", "wiki", "AND piston (F)", "2x3x3", "S", (0, 1), "S", "no", W + "AND",
      "caption 2x3x3 (18), table says 12; delay 1 turning off, instant turning on"),
    R("and2", "wiki", "AND vertical piston (G)", "1x3x3", "S", (1, 2), "S", "no", W + "AND"),
    R("and2", "wiki", "AND subtraction (I)", "3x3x2", "S", (1, 2), "S", "subset", W + "AND",
      "1 torch + 1 comparator; bottom input 1 rt, other 2 rt"),
    R("and2", "compiler", "MinecraftHDL AND(2)", "3x2x4", "S", 2, "D", "subset", MHDL + "#L104"),
    R("and2", "compiler", "Redstone-Compiler and test circuit", "5x2x3", "D", None, None, "subset",
      RC + "xor-gate-shortest.nbt", "counts include input levers (12 blocks, D)"),
    # ---- NAND
    R("nand2", "wiki", "NAND A", "1x2x3", "S", 1, "S", "subset", W + "NAND"),
    R("nand2", "wiki", "NAND B", "2x1x2", "S", 1, "S", "subset", W + "NAND"),
    R("nand2", "wiki", "NAND C", "3x3x1", "S", 1, "S", "subset", W + "NAND"),
    # ---- XOR
    R("xor2", "wiki", "XOR for two levers (D)", "3x3x3", "S", 2, "S", "subset", W + "XOR", "needs levers; 'tiny'"),
    R("xor2", "wiki", "XOR common (F)", "3x3x4", "S", 3, "S", "subset", W + "XOR",
      "an older hidden version of the table says 3x3x3"),
    R("xor2", "wiki", "XOR repeaters + piston (H)", "3x4x2", "S", (0, 2), "S", "no", W + "XOR"),
    R("xor2", "wiki", "XOR input repeaters (I)", "3x4x3", "S", (2, 3), "S", "subset", W + "XOR"),
    R("xor2", "wiki", "XOR transparency-based (J)", "3x4x4", "S", None, None, "subset", W + "XOR",
      "delay printed as '2-1', not a usable number"),
    R("xor2", "wiki", "Basic subtraction XOR", "3x4x2", "S", 1, "S", "subset",
      "https://minecraft.wiki/w/Redstone_circuits/Logic/subtraction_xor_gate", "components D: 2 comparators"),
    R("xor2", "compiler", "MinecraftHDL XOR", "3x2x7", "S", 4, "D", "subset", MHDL + "#L162"),
    R("xor2", "compiler", "Redstone-Compiler xor-gate-shortest", "3x4x4", "D", 3, "D", "subset",
      RC + "xor-gate-shortest.nbt", "19 blocks incl. input levers (D); delay about 3 torch levels"),
    R("xor2", "forum", "metamilo 'smallest one-wide tileable XOR'", "1x4x7", "S", None, None, "no",
      MCF + "redstone-creations/2943682-very-small-fast-and-tileable-xor-gate-1x4x7",
      "sticky pistons, hopper loop, observer; poster later says it is an XNOR", func="no"),
    # ---- XNOR
    R("xnor2", "wiki", "XNOR A", "3x8x2", "S", 3, "S", "subset", W + "XNOR", "8 torches"),
    R("xnor2", "wiki", "XNOR B (levers)", "3x6x2", "S", 2, "S", "subset", W + "XNOR", "4 torches"),
    R("xnor2", "wiki", "XNOR F", "5x5x2", "S", 2, "S", "subset", W + "XNOR", "output points backward"),
    R("xnor2", "wiki", "XNOR I (piston)", "7x3x1", "S", (1, 2), "S", "no", W + "XNOR"),
    # ---- IMPLY
    R("imply2", "wiki", "IMPLY A", "2x2x2", "S", 1, "S", "subset", W + "IMPLIES"),
    R("imply2", "wiki", "IMPLY B", "2x3x3", "S", 1, "S", "subset", W + "IMPLIES"),
    R("imply2", "wiki", "IMPLY C", "2x3x3", "S", (1, 2), "S", "subset", W + "IMPLIES",
      "isolates both inputs and the output; 2 rt when output is 1, 1 when 0"),
    R("imply2", "wiki", "IMPLY D", "1x3x3", "S", 1, "S", "subset", W + "IMPLIES"),
    # ---- 2:1 MUX
    R("mux2", "wiki", "MUX AND-gate", "3x5x3", "S", 2, "S", "subset",
      "https://minecraft.wiki/w/Redstone_circuits/Miscellaneous#Multiplexer", "components D: 5 torch + 1 repeater"),
    R("mux2", "wiki", "MUX dust-cut", "3x3x3", "S", (0, 1.5), "S", "no",
      "https://minecraft.wiki/w/Redstone_circuits/Miscellaneous#Multiplexer", "piston + slab; 0 rt, 1.5 on high-to-low"),
    R("mux2", "wiki", "MUX piston", "4x4x2", "S", 1, "S", "no",
      "https://minecraft.wiki/w/Redstone_circuits/Miscellaneous#Multiplexer"),
    R("mux2", "wiki", "MUX vertical piston", "1x4x6", "S", 1, "S", "no",
      "https://minecraft.wiki/w/Redstone_circuits/Miscellaneous#Multiplexer"),
    R("mux2", "compiler", "MinecraftHDL MUX 2:1", "5x2x6", "S", 3, "D", "subset", MHDL + "#L228",
      "3 rt on data paths, 4 on the select path"),
    # ---- half adder
    R("half_adder", "wiki", "Half adder version 2", "5x4x4", "S", None, None, "subset",
      "https://minecraft.wiki/w/Tutorial:Arithmetic_logic/Half_adder", "carry output is inverted", func="inverted"),
    R("half_adder", "forum", "TheWatchMaker 'smallest half-adder'", "4x5x1", "S", None, None, "no",
      MCF + "336177-full-adder-most-compact", "piston design, Jan 2012, poster's claim"),
    R("half_adder", "compiler", "Redstone-Compiler half-adder.nbt", "5x5x5", "D", None, None, "subset",
      RC + "full-adder.nbt", "the file is really a 3-input sum circuit (D)", func="no"),
    # ---- full adder
    R("full_adder", "wiki", "Full adder version 3", "5x6x3", "S", None, None, "subset",
      "https://minecraft.wiki/w/Tutorial:Arithmetic_logic/Full_adder_3", "components D: 20 torches"),
    R("full_adder", "wiki", "Full adder version 2", "6x12x5", "S", None, None, "subset",
      "https://minecraft.wiki/w/Tutorial:Arithmetic_logic/Full_adder_2", "size includes I/O; carry in/out inverted",
      func="inverted"),
    R("full_adder", "forum", "Grizdale (quoted by jxu, Apr 2012)", "1x9x4", "S", None, None, "no",
      MCF + "339217-flat-adder", "second-hand quote; design type not stated"),
    R("full_adder", "forum", "howlingmonkey (quoted by zhyrek, 2011)", "5x6x3", "S", None, None, "no",
      MCF + "348661-smallest-full-adder-how-to-do-redstone-efficiently",
      "may be the same design as wiki version 3 (not confirmed)"),
    R("full_adder", "forum", "Exasperation, 7 torches", "2x10x8", "S", None, None, "no",
      MCF + "348661-smallest-full-adder-how-to-do-redstone-efficiently", "ripple takes 3n+4 torch delays"),
    R("full_adder", "forum", "TheWatchMaker 'smallest adder'", "9x4x1", "S", None, None, "no",
      MCF + "336177-full-adder-most-compact", "piston; 'adder', 1-bit width not stated"),
    R("full_adder", "forum", "embizone 'most compact binary adder' (per bit)", "8x4x2", "S", None, None, "no",
      "https://forum.openredstone.org/thread-10253.html", "the post states '64 blocks per bit' = the 8x4x2 volume"),
    R("full_adder", "forum", "jxu '4-tick adder, 2-wide tileable'", "12x2x5", "S", (4, 5), "S", "no",
      MCF + "346910-4-tick-adder-2-wide-tileable-instacarry", "a later reply says it is really 5 ticks"),
    R("full_adder", "forum", "konsumlamm 'first pistonless 2 tick full adder'", None, None, 2, "S", "subset",
      "https://forum.openredstone.org/printthread.php?tid=12167", "no size given; not built for compactness"),
    R("full_adder", "forum", "minecraft-schematics #30956 'Ultra compact V1.2'", "5x8x2", "S", None, None, "no",
      "https://www.minecraft-schematics.com/schematic/30956/", "UNVERIFIED: 403, numbers from a search snippet",
      unverified=True),
    R("full_adder", "compiler", "Redstone-Compiler full-adder.nbt", "5x5x7", "D", None, None, "subset",
      RC + "full-adder.nbt", "59 blocks incl. input levers (D)"),
    R("full_adder", "compiler", "REDA full adder benchmark", "35x5x107", "S", 23, "S", "subset",
      "https://github.com/Pr0gCat/REDA/blob/d8f3af049f2396f29023a4d62cdb15583d3e8035/README.md#L47",
      "1,065 blocks, 22 NOR"),
]

# Circuits among the 13 for which docs/REFERENCE_SIZES.md has nothing (the file says so explicitly for
# comparators and NIMPLY; nothing at all for MAJ3, 2-to-4 decoder, ISCAS c17 or a 17-input OR).
NO_REF_NOTES = {
    "maj3": "no majority gate on the wiki or in REFERENCE_SIZES.md",
    "dec2to4": "the wiki decoders are 3-to-8 and 4-to-16 lines, sized per output line (5x3x2 to 5x5x3; 3x3x2 to 3x5x2); "
               "no 2-to-4 decoder",
    "c17": "ISCAS-85 c17 is a benchmark netlist, not a community design",
    "or17": "the wiki OR gate is sized for n isolated inputs by formula only (repeater-isolated 2xnx3, slab-isolated "
            "3xnx3); a 17-input un-isolated OR has no stated size, and the isolation requirement is a different spec",
}

# Block-count context (NOT volumes). Conventions differ: none of these say whether floor, levers and lamps are
# counted the way rsv counts them. Kept only to show the size of the gap; no ratio is computed.
BLOCK_CONTEXT = [
    ("xor2", "Redstone-Compiler xor-gate-shortest.nbt", 19, "D", "counts include input levers"),
    ("xor2", "MinecraftHDL XOR", 23, "D", "7 torch, 1 repeater, rest wool/dust"),
    ("xor2", "REDA XOR cell with routing and I/O", 414, "S", "compiler output, not a hand design"),
    ("and2", "Redstone-Compiler and test circuit", 12, "D", "counts include input levers"),
    ("and2", "MinecraftHDL AND(2)", 12, "D", "the paper of that tool says 'a minimum of ten blocks' (S)"),
    ("and2", "REDA AND cell with routing and I/O", 164, "S", "compiler output"),
    ("not", "REDA NOT cell with routing and I/O", 38, "S", "compiler output"),
    ("xnor2", "REDA XNOR cell with routing and I/O", 374, "S", "compiler output"),
    ("mux2", "MinecraftHDL MUX 2:1", 22, "D", ""),
    ("mux2", "REDA MUX cell with routing and I/O", 494, "S", "compiler output"),
    ("full_adder", "Redstone-Compiler full-adder.nbt", 59, "D", "counts include input levers"),
    ("full_adder", "lolo_2345, minecraftforum, Jun 2024", 45, "S", "'contains 45 blocks in total'; what is counted "
     "(floor? I/O?) is not stated"),
    ("full_adder", "REDA full adder benchmark", 1065, "S", "compiler output"),
]

# ------------------------------------------------------------------------------------------------
# Hand-recorded reading of the 13 best layouts (based on the .rsl files, the hill-climb logs and the
# paper's Metric limitation). Detector output below is used to check the claims made here.
#   verdict: 'gaming' (whole reduction is an I/O-placement or floor trick), 'mixed' (a genuine core plus at
#   least one gaming move), 'undecided' (no named gaming pattern found, but genuineness not shown).
# ------------------------------------------------------------------------------------------------
HILLCLIMB_LOG = {
    "and2": "and2_from_cand_comparator.json", "xor2": "xor2_from_cand.json", "xnor2": "xnor2_from_cand.json",
    "maj3": "maj3_from_cand.json", "or17": "or17_from_cand_folded.json",
}
PARENT = {  # layout the hill climber started from
    "and2": "cand_comparator", "xor2": "cand_comparators", "xnor2": "cand_comparators",
    "maj3": "cand_comparators", "or17": "cand_folded",
}

CLASSIFICATION = {
    "not": dict(verdict="gaming", genuine="none beyond the textbook 1-torch inverter",
                gaming="b1: lever stands on the block the torch hangs on; lamp is adjacent to the torch; the 5 wire/floor "
                       "blocks of the seed disappear because I/O sits against the gate",
                missing="none for the classification; the physical circuit equals the wiki's torch inverter plus I/O"),
    "and2": dict(verdict="mixed", genuine="a: torch AND replaced by one subtract comparator + 1 torch (25 -> 17 blocks)",
                 gaming="b2: hill-climb step 17 -> 16 replaces one wire by a sandstone block, which needs no floor block",
                 missing="none"),
    "nand2": dict(verdict="gaming", genuine="none beyond the wiki's 2-torch NAND",
                  gaming="b1: both levers stand on their torch blocks, both torches face the lamp; wire and floor of "
                         "the seed disappear (21 -> 7)",
                  missing="none for the classification"),
    "xor2": dict(verdict="mixed", genuine="a: two subtract comparators into one lamp (51 -> 33 blocks, 3 -> 4 components)",
                 gaming="b2: two hill-climb steps 33 -> 31, each replaces a wire by a block (saves floor); the "
                        "comparator layout itself has levers directly against the comparators (I/O adjacency, "
                        "not quantified)",
                 missing="cost of the same design with I/O at a fixed distance from the gate"),
    "xnor2": dict(verdict="mixed", genuine="a: comparator XOR with a torch-inverted input (53 -> 34)",
                  gaming="b1: lever b stands on the block its inverting torch hangs on (the layout's own comment says so); "
                         "b2: two hill-climb steps 34 -> 32 (wire -> block). Note the paper's filename filter counts "
                         "cand_comparators as 'clean'",
                  missing="cost of the inverted-input variant with lever b behind a wire lead"),
    "imply2": dict(verdict="gaming", genuine="none beyond the wiki's 1-torch IMPLY",
                   gaming="b1: lever b stands on the lamp itself, lever a on the torch block, torch faces the lamp "
                          "(23 -> 5)",
                   missing="none for the classification"),
    "mux2": dict(verdict="mixed", genuine="a: two subtract comparators into one lamp, wire 14 -> 1, torches 4 -> 1 "
                                          "(43 -> 18)",
                 gaming="b1: lever s stands on block S with the inverting torch on S (layout comment); other levers "
                        "sit against the comparators. Not flagged by the paper's filename filter",
                 missing="how many of the 25 saved blocks are I/O routing: re-cost with I/O at a fixed distance"),
    "maj3": dict(verdict="mixed", genuine="a: three subtract comparators into one lamp (89 -> 30)",
                 gaming="b1: all three levers stand on torch/comparator back blocks (layout comment); b2: one "
                        "hill-climb step 30 -> 29 (wire -> block)",
                 missing="re-cost with I/O at a fixed distance"),
    "half_adder": dict(verdict="undecided", genuine="a likely: comparator XOR shared by sum and carry (96 -> 34); "
                                                    "6 -> 7 components",
                       gaming="no named pattern found: no lever on a torch block or lamp, no hill-climb step "
                              "(0 accepted). 7 solid blocks are used as 'via' hops (layout comment); whether any is "
                              "a wire in disguise is not shown",
                       missing="per-block ablation (replace each solid by wire or air, re-run the gate) or a run of "
                               "the same design with fixed I/O placement"),
    "full_adder": dict(verdict="undecided", genuine="a likely: comparator XOR reused for two half adders (236 -> 71)",
                       gaming="no named pattern found: two levers stand on solid blocks (not torch blocks); 0 accepted "
                              "hill-climb steps; 27 solid blocks, purpose per block not established",
                       missing="per-block ablation of the 27 solid blocks; I/O-placement re-cost"),
    "dec2to4": dict(verdict="undecided", genuine="a likely: subtract comparators replace the AND-decoder (124 -> 27)",
                    gaming="output lamps are reused as internal conductors (comment: torch hung on lamp y1; lamp y2 "
                           "conducts to the y3 comparator). That is I/O reuse of the kind the paper warns about, but "
                           "it is not on the paper's list of moves and its share of the saving is not measured",
                    missing="re-cost with lamps replaced by plain blocks plus an observer output, or with outputs "
                            "isolated"),
    "c17": dict(verdict="mixed", genuine="a: NAND network mapped to subtract comparators (162 -> 41)",
                gaming="b1: lever N3 stands on the block the torch hangs on (detector); not flagged by the filename "
                       "filter",
                missing="re-cost with I/O at a fixed distance"),
    "or17": dict(verdict="mixed", genuine="a: fold the 17 levers to both sides of an 11-block bus, no repeater needed "
                                          "(73 -> 57); genuine only if the spec allows levers on both sides",
                 gaming="b2: hill-climb step 57 -> 56 (wire -> block). The fold itself puts every lever within 10 "
                        "blocks of the lamp, i.e. it exploits free lever placement",
                 missing="whether the paper's spec fixes lever placement; if it does not, the fold is fair"),
}

# ------------------------------------------------------------------------------------------------
DIRS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}


def parse_rsl(path):
    """Grid of tokens -> {(x, y, z): token}, y = layer number starting at 1 (as rsv), plus the floor flag."""
    layers, floor = [], True
    for raw in open(path, encoding="utf-8"):
        line = raw.split("%")[0].strip()
        if not line:
            continue
        if line.startswith("name:"):
            continue
        if line.startswith("floor:"):
            floor = line.split(":", 1)[1].strip() != "none"
        elif line == "layer":
            layers.append([])
        else:
            layers[-1].append(line.split())
    cells = {}
    for li, layer in enumerate(layers):
        for z, row in enumerate(layer):
            for x, tok in enumerate(row):
                cells[(x, li + 1, z)] = tok.split("@")[0]
    return cells, floor


def needs_support(tok):  # mirrors rsv/src/main.rs needs_support (wire, floor torch, repeater, comparator, floor lever)
    return bool(tok == "w" or tok == "t" or re.fullmatch(r"r\d[NSEW]", tok) or re.fullmatch(r"[cs][NSEW]", tok)
                or tok.startswith("L:"))


def volumes(cells, floor):
    mx, my, mz = (max(p[i] for p in cells) for i in range(3))
    vol_rsv = (mx + 1) * (my + 1) * (mz + 1)  # what rsv reports: grid incl. padding and the y=0 floor layer
    occ = [p for p, t in cells.items() if t != "."]
    ext = [max(p[i] for p in occ) - min(p[i] for p in occ) + 1 for i in range(3)]
    has_floor = floor and any(p[1] == 1 and needs_support(t) for p, t in cells.items())
    tight = ext[0] * ext[1] * ext[2]
    tight_fl = ext[0] * (ext[1] + (1 if has_floor and min(p[1] for p in occ) == 1 else 0)) * ext[2]
    return vol_rsv, tight, tight_fl, ext


def detectors(cells):
    """Moves that the paper's Metric limitation names, found structurally. Evidence, not a verdict."""
    found = []
    for p, t in cells.items():
        if t.startswith("L:"):
            below = cells.get((p[0], p[1] - 1, p[2]), ".")
            if below == "#":
                found.append(("lever_on_block", t, p))
                for dx, dz in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                    q = (p[0] + dx, p[1] - 1, p[2] + dz)
                    tq = cells.get(q, ".")
                    if re.fullmatch(r"t[NSEW]", tq):  # wall torch tX shines toward X, hangs on the opposite block
                        vx, vz = DIRS[tq[1]]
                        if (q[0] - vx, q[2] - vz) == (p[0], p[2]):
                            found.append(("lever_on_torch_block", t, p))
            if below.startswith("O:"):
                found.append(("lever_on_lamp", t, p))
        if re.fullmatch(r"t[NSEW]", t):
            vx, vz = DIRS[t[1]]
            if cells.get((p[0] - vx, p[1], p[2] - vz), ".").startswith("O:"):
                found.append(("torch_hung_on_lamp", t, p))
    return sorted(set(found))


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def fmt_delay(d):
    if d is None:
        return "not stated"
    if isinstance(d, tuple):
        return f"{d[0]:g}" if d[0] == d[1] else f"{d[0]:g}-{d[1]:g}"
    return f"{d:g}"


def dlo(d):
    return d[0] if isinstance(d, tuple) else d


def vol_verdict(rsv, tight, ref, note=""):
    if ref is None:
        return "no reference"
    if tight > ref:
        v = "ours larger under every reading"
    elif rsv > ref:
        v = "inconclusive: larger as reported, not larger with floor layer and padding excluded"
    elif rsv == ref:
        v = "equal as reported"
    else:
        v = "ours smaller as reported"
    return v + note


def main():
    md_out = sys.argv[sys.argv.index("--md") + 1] if "--md" in sys.argv else None
    bench_path = os.path.join(ROOT, "results", "bench.json")
    bench = json.load(open(bench_path))
    by_circ = {}
    for r in bench:
        by_circ.setdefault(r["circuit"], []).append(r)

    # the paper's rule (paper/gen.py, GAMING tuple) re-derived, so the 8-of-13 claim is checked here
    gen_src = open(os.path.join(ROOT, "paper", "gen.py"), encoding="utf-8").read()
    m = re.search(r"GAMING = \(([^)]*)\)", gen_src)
    gaming_names = tuple(re.findall(r'"([^"]+)"', m.group(1)))

    rows, best_count, filt_count = [], 0, 0
    for cn, rs in by_circ.items():
        seed = next((r for r in rs if r["role"] == "seed" and r["verdict"] == "ACCEPT"), None)
        cands = [r for r in rs if r["role"] == "cand" and r["verdict"] == "ACCEPT"]
        if not (seed and cands):
            continue
        best = min(cands, key=lambda r: r["blocks"])
        best_count += 1
        by_name = any(g in best["layout"] for g in gaming_names)
        filt_count += by_name
        cells, floor = parse_rsl(os.path.join(ROOT, best["layout"]))
        vrsv, vt, vtf, ext = volumes(cells, floor)
        assert vrsv == best["volume"], (cn, vrsv, best["volume"])  # our parse reproduces rsv's volume
        det = detectors(cells)
        accepted = [r for r in rs if r["role"] in ("seed", "cand") and r["verdict"] == "ACCEPT"]
        minvol = min(accepted, key=lambda r: r["volume"])
        delay = max((best.get("critical_path_rt") or {"": 0}).values())

        refs = [x for x in REFS if x["circuit"] == cn]
        usable = [x for x in refs if x["vol"] and x["func"] in ("yes", "inverted") and not x["unverified"]]
        wiki_sub = [x for x in usable if x["kind"] == "wiki" and x["comp"] == "subset"]
        anyref = min(usable, key=lambda x: x["vol"], default=None)
        wsmall = min(wiki_sub, key=lambda x: x["vol"], default=None)
        # fastest stated delay among wiki designs that fit our component subset
        wd = [x for x in refs if x["kind"] == "wiki" and x["comp"] == "subset" and x["delay"] is not None]
        wfast = min(wd, key=lambda x: dlo(x["delay"]), default=None)

        hc = None
        if cn in HILLCLIMB_LOG:
            h = json.load(open(os.path.join(ROOT, "results", "hillclimb", HILLCLIMB_LOG[cn])))
            par = next(r for r in rs if r["layout"].endswith("/" + PARENT[cn] + ".rsl"))
            hc = dict(log=HILLCLIMB_LOG[cn], parent=par["layout"], parent_blocks=par["blocks"],
                      parent_volume=par["volume"], best_blocks=best["blocks"], best_volume=best["volume"],
                      steps=[dict(cell_layer_row_col=s["cell"], **{"from": s["from"], "to": s["to"]}) for s in h["steps"]],
                      all_steps_wire_to_block=all(s["from"] == "w" and s["to"] == "#" for s in h["steps"]),
                      volume_changed=par["volume"] != best["volume"])
            assert hc["all_steps_wire_to_block"] and not hc["volume_changed"], cn
        cl = CLASSIFICATION[cn]
        row = dict(
            circuit=cn, best_layout=best["layout"], seed_blocks=seed["blocks"], best_blocks=best["blocks"],
            vol_rsv=vrsv, vol_tight=vt, vol_tight_with_floor=vtf, tight_extent_xyz=ext,
            min_volume_accepted=dict(layout=minvol["layout"], volume=minvol["volume"]),
            delay_rt_model=delay, paper_filename_rule_gaming=by_name, detectors=[list(map(str, d)) for d in det],
            hillclimb=hc, classification=cl,
            ref_smallest_wiki_subset=None if not wsmall else {k: wsmall[k] for k in
                                                              ("design", "dims", "vol", "size_mark", "delay", "delay_mark", "src", "note", "func")},
            ref_smallest_any_verified=None if not anyref else {k: anyref[k] for k in
                                                               ("kind", "design", "dims", "vol", "size_mark", "delay", "comp", "src", "note", "func")},
            ref_fastest_wiki_subset=None if not wfast else {k: wfast[k] for k in ("design", "delay", "delay_mark", "src")},
            no_reference_note=NO_REF_NOTES.get(cn) if not usable else None,
        )
        ref_v = wsmall["vol"] if wsmall else None
        note = " (reference output inverted)" if wsmall and wsmall["func"] == "inverted" else ""
        row["volume_verdict_vs_wiki_subset"] = vol_verdict(vrsv, vt, ref_v, note)
        row["ratio_vs_wiki_subset"] = None if not ref_v else dict(
            as_reported=round(vrsv / ref_v, 2), tight_no_floor=round(vt / ref_v, 2))
        row["ratio_vs_any_verified"] = None if not anyref else dict(
            as_reported=round(vrsv / anyref["vol"], 2), tight_no_floor=round(vt / anyref["vol"], 2))
        if wsmall and wsmall["delay"] is not None:
            d = dlo(wsmall["delay"])
            row["delay_vs_smallest_wiki"] = "equal" if delay == d else (f"ours slower by {delay - d:g}" if delay > d else f"ours faster by {d - delay:g}")
        else:
            row["delay_vs_smallest_wiki"] = "no reference"
        if wfast:
            d = dlo(wfast["delay"])
            row["delay_vs_fastest_wiki"] = "equal" if delay == d else (f"ours slower by {delay - d:g}" if delay > d else f"ours faster by {d - delay:g}")
        else:
            row["delay_vs_fastest_wiki"] = "no reference"
        rows.append(row)

    # "excluding gaming layouts, N circuits still improve": the paper counts by file name (paper/gen.py). Recount
    # by content: a candidate is unclean if it has a lever on a torch block or on the lamp (detector) or is a
    # hill-climb output (every hill-climb step is wire -> block, asserted above).
    NAMED = ("lever_on_torch_block", "lever_on_lamp")
    clean_content, clean_name = [], []
    for cn, rs in by_circ.items():
        seed = next((r for r in rs if r["role"] == "seed" and r["verdict"] == "ACCEPT"), None)
        cands = [r for r in rs if r["role"] == "cand" and r["verdict"] == "ACCEPT"]
        if not (seed and cands):
            continue
        ok_name = [r for r in cands if not any(g in r["layout"] for g in gaming_names)]
        ok_cont = []
        for r in cands:
            cells_, _ = parse_rsl(os.path.join(ROOT, r["layout"]))
            if "cand_hillclimb" in r["layout"] or any(d[0] in NAMED for d in detectors(cells_)):
                continue
            ok_cont.append(r)
        if ok_name:
            b = min(ok_name, key=lambda r: r["blocks"])
            clean_name.append(dict(circuit=cn, seed=seed["blocks"], clean_best=b["blocks"], layout=b["layout"]))
        if ok_cont:
            b = min(ok_cont, key=lambda r: r["blocks"])
            clean_content.append(dict(circuit=cn, seed=seed["blocks"], clean_best=b["blocks"], layout=b["layout"],
                                      reduction_pct=round(100 * (seed["blocks"] - b["blocks"]) / seed["blocks"])))
    verdicts = [r["classification"]["verdict"] for r in rows]
    content_flag = [r["circuit"] for r in rows if any(d[0] in ("lever_on_torch_block", "lever_on_lamp") for d in r["detectors"])
                    or r["hillclimb"]]
    summary = dict(
        n_best_layouts=len(rows),
        paper_filename_rule_gaming=filt_count,
        content_check=dict(
            with_named_gaming_move=len(content_flag), circuits=content_flag,
            note="lever on torch block / lever on lamp (structural detector) or a wire->block hill-climb step"),
        clean_by_filename_rule=dict(n=len(clean_name), circuits=[c["circuit"] for c in clean_name]),
        clean_by_content=dict(n=len(clean_content), rows=clean_content,
                              note="no lever on a torch block / on the lamp, not a hill-climb output; hand-marked "
                                   "'undecided' circuits are counted here because no named move was found in them"),
        verdict_counts={v: verdicts.count(v) for v in ("gaming", "mixed", "undecided")},
        with_volume_reference=sum(1 for r in rows if r["ref_smallest_wiki_subset"]),
        volume_verdicts={r["circuit"]: r["volume_verdict_vs_wiki_subset"] for r in rows},
    )
    out = dict(
        experiment="E3 records comparison", generated_by="tools/e3_records.py",
        inputs={"results/bench.json": sha256(bench_path),
                "docs/REFERENCE_SIZES.md": sha256(os.path.join(ROOT, "docs", "REFERENCE_SIZES.md")),
                "paper/gen.py": sha256(os.path.join(ROOT, "paper", "gen.py"))},
        metric_note=("Volumes are compared with volumes and delays with delays only. 'blocks' (levers, lamps and floor "
                     "included) is never compared with a volume. vol_rsv includes the y=0 floor layer, grid padding, "
                     "levers and lamps; the wiki does not state its convention for I/O and base layers."),
        marks="S = stated by the source, D = derived (from docs/REFERENCE_SIZES.md); support labels: manual, cosim, proof",
        summary=summary, best_layouts=rows,
        block_count_context=[dict(circuit=c, source=s, blocks=b, mark=m_, note=n) for c, s, b, m_, n in BLOCK_CONTEXT],
        reference_table=REFS, no_reference_notes=NO_REF_NOTES,
    )
    with open(os.path.join(ROOT, "results", "e3_records.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write("\n")

    # ------------------------------------------------------------ Markdown
    L = []
    L.append("### Volume and delay against reference designs (like with like)\n")
    L.append("Ours = the paper's best layout by block count. `vol` is bounding-box volume: reported = rsv `volume` "
             "(includes floor layer, padding, levers, lamps); tight = non-air tokens only, no floor layer. Delay = "
             "critical path in redstone ticks (model, lamp 0). Reference = smallest stated volume among wiki designs "
             "that fit our component subset (no pistons, slabs, hoppers); S/D marks as in docs/REFERENCE_SIZES.md.\n")
    L.append("| circuit | ours: blocks (not compared) | ours: vol reported / tight | ours: delay rt | reference design | ref vol | ref delay | "
             "vol ratio (reported / tight) | delay vs that design | fastest wiki delay | verdict |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        w = r["ref_smallest_wiki_subset"]
        if w:
            ref = f"{w['design']} ({w['dims']}, {w['size_mark']})"
            rv = w["vol"]
            rd = f"{fmt_delay(w['delay'])} ({w['delay_mark']})" if w["delay"] is not None else "not stated"
            ra = r["ratio_vs_wiki_subset"]
            ratio = f"{ra['as_reported']} / {ra['tight_no_floor']}"
        else:
            ref, rv, rd, ratio = "no reference", "-", "-", "-"
        fw = r["ref_fastest_wiki_subset"]
        fast = f"{fmt_delay(fw['delay'])} ({fw['design']})" if fw else "-"
        v = r["volume_verdict_vs_wiki_subset"] if w else "no reference"
        L.append(f"| {r['circuit']} | {r['best_blocks']} | {r['vol_rsv']} / {r['vol_tight']} | {r['delay_rt_model']} | "
                 f"{ref} | {rv} | {rd} | {ratio} | {r['delay_vs_smallest_wiki']} | {fast} | {v} |")
    L.append("")
    L.append("Smaller designs that use components outside our subset, or forum claims (not verified by us):\n")
    L.append("| circuit | smallest verified stated volume of any kind | kind | vol | ratio (reported / tight) |")
    L.append("|---|---|---|---|---|")
    for r in rows:
        a = r["ref_smallest_any_verified"]
        w = r["ref_smallest_wiki_subset"]
        if a and (not w or a["vol"] < w["vol"]):
            ra = r["ratio_vs_any_verified"]
            L.append(f"| {r['circuit']} | {a['design']} ({a['dims']}) | {a['kind']}, comp={a['comp']} | {a['vol']} | "
                     f"{ra['as_reported']} / {ra['tight_no_floor']} |")
    L.append("")
    L.append("### Moves used by each best layout\n")
    L.append("Labels: a = genuine compaction, b1 = I/O placement (lever on the gate's torch block or on the lamp), "
             "b2 = wire replaced by a sandstone block (saves the floor block below). Support: manual reading of the "
             ".rsl files, the hill-climb logs (`results/hillclimb`) and a structural detector in this script; the "
             "layouts themselves are accepted by the gate (proof/certificate/cosim), which says nothing about "
             "genuineness.\n")
    L.append("| circuit | best | paper filename rule | detector hits | verdict | genuine part (a) | gaming part (b) | missing evidence |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in rows:
        cl = r["classification"]
        det = ", ".join(sorted({d[0] for d in r["detectors"]} | ({"wire->block step"} if r["hillclimb"] else set()))) or "none"
        L.append(f"| {r['circuit']} | {r['best_blocks']} ({os.path.basename(r['best_layout'])}) | "
                 f"{'gaming' if r['paper_filename_rule_gaming'] else 'clean'} | {det} | **{cl['verdict']}** | "
                 f"{cl['genuine']} | {cl['gaming']} | {cl['missing']} |")
    L.append("")
    L.append("### Block counts of other designs (context only; blocks, not volumes; conventions differ)\n")
    L.append("| circuit | source | blocks | mark | note | ours (blocks) |")
    L.append("|---|---|---|---|---|---|")
    bb = {r["circuit"]: r["best_blocks"] for r in rows}
    for c, s, b, m_, n in BLOCK_CONTEXT:
        L.append(f"| {c} | {s} | {b} | {m_} | {n} | {bb.get(c, '-')} |")
    L.append("")
    text = "\n".join(L)
    if md_out:
        with open(md_out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    print("\nsummary:", json.dumps(summary, indent=1), file=sys.stderr)


if __name__ == "__main__":
    main()
