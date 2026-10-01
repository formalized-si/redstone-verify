#!/usr/bin/env python3
"""Generate n-bit ripple adders with a redundant whole-word carry-skip on layers 2 and 3 (experiment exp-weak).

  gen_adder_skip.py --spec-only 13 14      -> spec.v under <dir>/specs/add<N>/ (never overwrites)
  gen_adder_skip.py 12 13 14               -> fault-free and faulty layouts under <dir>/layouts/
  gen_adder_skip.py --dir /tmp/x 12        -> the same under another directory (default results/exp_weak)
  gen_adder_skip.py --plan wide --dir results/exp_weak/wide 18 20 22 24
                                           -> one fault-free layout and four faults per width (p down to 2^-26)

Layer 1 is the ripple adder of tools/gen_adder.py (tiles shifted two columns east).  The skip network adds
    cout = ripple_cout OR (cin AND x_0 AND ... AND x_{n-1}),   x_i = a_i XOR b_i,
which equals the ripple carry (when every bit propagates, the ripple carry out is cin), so the layout still
implements add<N> and the skip path is redundant.  Every fault lives in the skip network and only shows when a
long product of propagate signals is true, so its activation probability under uniform inputs is about 2^-(n+1).

  NOT x_i      floor torch on layer 2 above the block (7,9) of tile i, which the tile's x wire already powers.
  bus          wired OR of the NOT signals: one dust row (z=8) on layer 3, on floating blocks of layer 2,
               one repeater per tile (x=11) restoring the signal, running west -> east.
  NOT cin      repeater + block + floor torch west of the adder; feeds the bus start (dust column x=0, repeater
               at x=1).
  east end     the bus powers a block, a wall torch on it gives Q = cin AND x_0 AND ... AND x_{n-1}; dust
               staircase layer 3 -> 1 leads Q into the cout lamp, which the last carry repeater also drives.

Faults (one edit each, positions relative to tile j at column OX(j)):
  no_notx   the NOT x_j torch removed (x_j counts as 1 in the product)
  no_rep    the bus repeater of tile j replaced by dust (the signal of tiles <= j and cin dies out)
  cut       a bus dust block just west of tile j's tap removed (tiles < j and cin lost)
  rev_rep   the bus repeater of tile j reversed (tiles <= j and cin lost)
  no_cin    the NOT cin torch removed (cin missing in the product)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_adder  # noqa: E402

ROOT = os.path.dirname(HERE)
SHIFT = 2          # columns west of the lever
BUS_Z = 8
TAP_X = 7          # NOT x tap column inside a tile
REP_X = 11         # bus repeater column inside a tile
H = 15


def ox(i):
    return 1 + SHIFT + 13 * i


def spec(n):
    return gen_adder.spec(n)


def base_layers(n, delay=1):
    """Three grids [layer][z][x] of tokens."""
    lay1 = gen_adder.layout(n)
    W = 13 * n + SHIFT + 4
    g = [[["."] * W for _ in range(H)] for _ in range(3)]
    for z in range(H):
        for x, tok in enumerate(lay1[z]):
            g[0][z][x + SHIFT] = tok
    last = ox(n - 1)
    g[0][14][last + 12] = "."
    L1, L2, L3 = g
    # bus row: supports on layer 2, dust and repeaters on layer 3
    east = last + 12
    for x in range(0, east + 1):
        L2[BUS_Z][x] = "#"
        L3[BUS_Z][x] = "w"
    for z in range(BUS_Z + 1, 14):
        L2[z][0] = "#"
        L3[z][0] = "w"
    L1[14][SHIFT] = "L:cin"
    # NOT cin: cin lever -> repeater west -> block -> floor torch -> block -> dust column -> bus
    L1[14][1] = "r1W"
    L1[14][0] = "#"
    L2[14][0] = "t"
    L3[14][0] = "#"
    L3[BUS_Z][1] = f"r{delay}E"
    # per tile: NOT x_i torch and its top block, one bus repeater
    for i in range(n):
        o = ox(i)
        L2[9][o + TAP_X] = "t"
        L3[9][o + TAP_X] = "#"
        L3[BUS_Z][o + REP_X] = f"r{delay}E"
    # east end: bus -> block -> wall torch (Q) -> staircase -> cout lamp
    e = last + 13
    L3[BUS_Z][e] = "#"
    L3[BUS_Z + 1][e] = "tS"
    L3[BUS_Z + 2][e] = "w"
    L2[BUS_Z + 2][e] = "#"
    L2[BUS_Z + 3][e] = "w"
    L1[BUS_Z + 3][e] = "#"
    for z in (12, 13, 14):
        L1[z][e] = "w"
    L1[14][last + 12] = "w"
    return g


FAULTS = {
    # name -> (layer index, (dx from tile column 0, z), expected token, replacement, note)
    "no_notx": (1, (TAP_X, 9), "t", ".", "NOT x_j torch removed: x_j counts as 1 in the all-propagate product"),
    "no_rep": (2, (REP_X, BUS_Z), "r1E", "w",
               "bus repeater of tile j replaced by dust: the signal of tiles <= j and of cin dies out"),
    "cut": (2, (TAP_X - 1, BUS_Z), "w", ".",
            "bus dust west of tile j's tap removed: tiles < j and cin no longer reach the end"),
    "rev_rep": (2, (REP_X, BUS_Z), "r1E", "r1W",
                "bus repeater of tile j reversed: tiles <= j and cin no longer reach the end"),
}


def layers(n, fault=None, delay=1):
    """fault = (name, j) or ('no_cin', None)."""
    g = base_layers(n, delay)
    if fault:
        name, j = fault
        if name == "no_cin":
            assert g[1][14][0] == "t"
            g[1][14][0] = "."
        else:
            li, (dx, z), old, new, _ = FAULTS[name]
            old = old.replace("1", str(delay)) if old.startswith("r") else old
            assert g[li][z][ox(j) + dx] == old, (name, j, g[li][z][ox(j) + dx])
            g[li][z][ox(j) + dx] = new
    return g


def render(name, g, note):
    out = [f"name: {name}", f"% {note}"]
    for grid in g:
        out.append("layer")
        out += [" ".join(f"{t:5}" for t in row).rstrip() for row in grid]
    return "\n".join(out) + "\n"


# faults per width: (family, tile index); positions chosen so that p(activation) lies in [2^-18, 2^-10]
def plan(n):
    p = []
    ks = sorted({0, n // 4, n // 2, n - 1})
    p += [("no_notx", j) for j in ks]
    p += [("no_rep", j) for j in range(0, n - 9)]
    p += [("cut", j) for j in range(1, n - 8)]
    p += [("rev_rep", j) for j in range(0, min(2, n - 9))]
    p += [("no_cin", None)]
    return p


def plan_wide(n):
    return [("no_notx", n // 2), ("no_rep", 0), ("cut", 1), ("no_cin", None)]


def note_of(fault):
    name, j = fault
    if name == "no_cin":
        return "MUTANT: NOT cin torch removed: cin missing from the skip product"
    return f"MUTANT (tile {j}): {FAULTS[name][4]}"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


def main():
    args = sys.argv[1:]
    base = os.path.join(ROOT, "results", "exp_weak")
    if args[:1] == ["--dir"]:
        base, args = args[1], args[2:]
    wide = False
    if args[:2] == ["--plan", "wide"]:
        wide, args = True, args[2:]
    if args[:1] == ["--dir"]:
        base, args = args[1], args[2:]
    spec_only = "--spec-only" in args
    args = [a for a in args if a != "--spec-only"]
    for n in map(int, args):
        frozen = os.path.join(ROOT, "circuits", f"add{n}", "spec.v")
        if os.path.exists(frozen):
            assert open(frozen).read() == spec(n), frozen
            sp = frozen
        else:
            sp = os.path.join(base, "specs", f"add{n}", "spec.v")
            if not os.path.exists(sp):
                write(sp, spec(n))
        if spec_only:
            continue
        d = os.path.join(base, "layouts")
        arch = (f"generated by tools/gen_adder_skip.py: {n}-bit ripple adder with a redundant "
                f"carry-skip (cout = ripple OR cin AND all-propagate) on layers 2-3")
        write(os.path.join(d, f"skip{n}_ok1.rsl"), render(f"skip{n}_ok1", layers(n), arch))
        if not wide:
            write(os.path.join(d, f"skip{n}_ok2.rsl"),
                  render(f"skip{n}_ok2", layers(n, delay=2), arch + "; bus repeaters with delay 2"))
        for f in (plan_wide(n) if wide else plan(n)):
            tag = f"{f[0]}_{f[1]}" if f[1] is not None else f[0]
            write(os.path.join(d, f"skip{n}_{tag}.rsl"),
                  render(f"skip{n}_{tag}", layers(n, f), note_of(f)))


if __name__ == "__main__":
    main()
