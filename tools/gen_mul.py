#!/usr/bin/env python3
"""Generate small unsigned array multipliers: circuits/mul<N>/ with spec.v, seed.rsl and mutants/.

  gen_mul.py --spec-only 2 3   -> write only circuits/mul<N>/spec.v (never overwrites a spec)
  gen_mul.py 2 3 4             -> spec.v (if missing), seed.rsl, mutants/*.rsl (2 <= N <= 16)
  gen_mul.py --dir /tmp/x 5    -> the same under another directory

mul2 has its own hand-made layout (below); N >= 3 uses the general array layout of `array()`, see the
comment above it (torch AND gates in the gaps between ripple rows of gen_adder tiles, parallelogram).

spec: module mul<N>(input a0..a{N-1}, input b0..b{N-1}, output p0..p{2N-1});
      assign {p{2N-1}, ..., p0} = {a{N-1}, ..., a0} * {b{N-1}, ..., b0};

mul2 layout (3 layers): four AND gates pp_ij = a_i & b_j = a_i - NOT b_j (subtract comparators; a_i levers
stand between the backs of their two comparators, NOT b_j is a wall torch under the b_j lever, lifted to
side strength 15 by repeaters), then two full-adder tiles of tools/gen_adder.py with their levers replaced
by signal ports: tile 0 = FA(pp10, pp01, 0) -> p1, tile 1 = FA(pp11, 0, carry) -> p2, cout -> p3; p0 = pp00.
Tile 0's b input lies inside the tile's a-loop, so pp01 enters over that loop through a 3-layer crossing
(wire on layer 3 over a block above the a-loop wire).  NOT b1 reaches pp01 around the top of the gate row
(one repeater), which keeps the AND ring planar.
Mutants: the crossing's landing replaced by a block (tile 0 loses b = pp01), the side repeater of pp11
dropped (NOT b1 arrives at 3 after its long route, so pp01 = a0), the carry repeater of tile 0 dropped, pp10 in compare mode.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_adder  # noqa: E402

TZ, TX = 12, 1  # tile 0 origin (z, x); the AND row sits above the tiles


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


def spec(n):
    ports = [f"input a{i}" for i in range(n)] + [f"input b{i}" for i in range(n)] + [f"output p{i}" for i in range(2 * n)]
    cat = lambda p, k: "{" + ", ".join(f"{p}{i}" for i in reversed(range(k))) + "}"
    return f"module mul{n}({', '.join(ports)});\n  assign {cat('p', 2 * n)} = {cat('a', n)} * {cat('b', n)};\nendmodule\n"


def mul2(mutation=None):
    g = {}  # (layer, z, x) -> token, x/z relative to tile 0's origin

    def put(l, z, x, t):
        g[(l, z, x)] = t

    tile = gen_adder.tile()
    for k in range(2):
        for z, row in enumerate(tile):
            for x, t in enumerate(row):
                if t == "L:a":
                    t = "w"  # a arrives through the port repeater at (6, -1)
                elif t == "L:b":
                    t = "w" if k == 0 else "."  # tile 1 has b = 0
                elif t == "O:s":
                    t = f"O:p{k + 1}"
                if t != ".":
                    put(1, z, 13 * k + x, t)
    put(1, 14, 13 + 11, "O:p3")  # last carry repeater drives the p3 lamp
    del g[(1, 14, 13 + 12)]
    # ports: a of tile k through a repeater at (13k+6, -1); b of tile 0 over the a-loop at x = 4
    put(1, -1, 6, "r1S"); put(1, -2, 6, "w")
    put(1, -1, 19, "r1S"); put(1, -2, 19, "w")
    put(1, -3, 4, "r1S"); put(1, -2, 4, "w")
    put(1, -1, 4, "#"); put(2, -1, 4, "w")   # climb
    put(2, 0, 4, "#"); put(3, 0, 4, "w")     # over tile 0's a-loop wire at (4, 0)
    put(1, 1, 4, "#"); put(2, 1, 4, "w")     # descend onto the former b lever cell (4, 2)
    # AND row at z = zc: comparators facing south
    zc = -8
    for x, t in ((3, "r1E"), (4, "sS"), (6, "sS"), (7, "r1W"), (8, "w"), (9, "r1E"), (10, "sS"),
                 (12, "sS"), (13, "r1W"), (14, "w"), (15, "w"), (16, "w")):
        put(1, zc, x, t)
    for x, t in ((4, "w"), (5, "L:a0"), (6, "w"), (8, "tS"), (10, "w"), (11, "L:a1"), (12, "w"), (14, "tS")):
        put(1, zc - 1, x, t)
    for x, name in ((8, "L:b0"), (14, "L:b1")):  # b levers stand on blocks; the wall torch below inverts
        put(1, zc - 2, x, "#"); put(2, zc - 2, x, name)
    # NOT b1 around the top: up x=16, west along z = zc-4 (repeater at x=8), down x=1, into (2, zc)
    for z in range(zc - 4, zc):
        put(1, z, 16, "w"); put(1, z, 1, "w")
    for x in range(1, 17):
        put(1, zc - 4, x, "r1W" if x == 8 else "w")
    put(1, zc, 1, "w"); put(1, zc, 2, "w")
    # outputs: pp01 down to tile 0's b port; pp00 lamp; pp10 to tile 0's a port; pp11 to tile 1's a port
    for z in range(zc + 1, -3):
        put(1, z, 4, "w")
    put(1, zc + 1, 6, "O:p0")
    for z in (zc + 1, zc + 2, zc + 3):
        put(1, z, 10, "w")
    for x in range(6, 10):
        put(1, zc + 3, x, "w")
    for z in range(zc + 4, -2):
        put(1, z, 6, "w")
    for z in range(zc + 1, -2):
        put(1, z, 12, "w")
    for x in range(13, 20):
        put(1, -3, x, "w")

    if mutation == "no_crossing_landing":
        assert g[(1, 2, 4)] == "w"; g[(1, 2, 4)] = "#"
    elif mutation == "no_and_side_repeater":
        assert g[(1, zc, 3)] == "r1E"; g[(1, zc, 3)] = "w"
    elif mutation == "no_carry_repeater":
        assert g[(1, 14, 10)] == "r1E"; g[(1, 14, 10)] = "w"
    elif mutation == "and_compare_mode":
        assert g[(1, zc, 10)] == "sS"; g[(1, zc, 10)] = "cS"
    elif mutation:
        raise ValueError(mutation)
    return g


MUTATIONS = {
    "no_crossing_landing": "the crossing's landing wire (tile 0, 4,2) replaced by a block: tile 0 never sees b = pp01",
    "no_and_side_repeater": "repeater lifting NOT b1 into pp01's side replaced by wire: after its long route NOT b1 arrives with 3 < 15, so pp01 = a0",
    "no_carry_repeater": "carry repeater of tile 0 replaced by wire: the carry into tile 1 is lost",
    "and_compare_mode": "pp10 comparator in compare mode: a1 - NOT b0 becomes a1 when both are 15",
}


# ----------------------------------------------------------------------------- N x N array multipliers, N >= 3
#
# Floorplan (a parallelogram): full-adder tile (i, j) of tools/gen_adder.py, row j = 1..N-1, sits in column
# c = i + j; columns are 16 wide (13-wide tile + a 3-wide spacer that carries a repeater of the row's carry
# chain and a NOT a line down), rows are 15 high with a GAP_H-high gap above each one.  Tile (i, j) adds
# a = a_i & b_j (its a port, from the AND gate in the gap above) and b = the sum of tile (i+1, j-1) (row 1:
# a_{i+1} & b_0; the top tile of a row: the carry out of the row above), which comes straight down the column.
# "Row 0" is a row of empty tiles in which the AND outputs of gap 0 climb to layer 3 like the sums of real
# tiles; "row -1" holds the a levers.  Layers: tiles, AND gates and the lines of the gaps are on layer 1;
# lines that must cross go up to layer 3 over layer-2 blocks (the crossing of tools/gen_mul.py's mul2).
#   gap j (rows 0..GAP_H-1 above tile row j):
#     row 1   NOT b_j: lever b_j on a block in column j-1, wall torch below it, a line east along row 1
#             (repeaters at x = 1, 10 of every column)
#     row 2   a spur of NOT b_j at x = 6 pointing into the AND block; a block above it on layer 2
#     row 3   NOT a_i (i = c - j): lands from the spacer west of the column (it came over the carry and
#             over NOT b_j on layer 3), runs east, crosses the AND block on layer 2 (dust on top of it
#             powers it) and, if another row follows, leaves down the spacer east of the column (x = 14)
#     row 4   the AND: a wall torch on the south face of the block at (6, 3) = NOR(NOT a_i, NOT b_j)
#     rows 5+ the AND output down to the a-port repeater of the tile below (x = 6)
#     layer 3 the b input: the sum of the tile above on layer 3 at x = 3, then x = 4, a repeater at the
#             bottom, then over the tile's a-loop into its old b lever cell (as in mul2)
#   tile: levers become wires; a non-output tile's sum lamp becomes a block that the two sum comparators
#     power, and the sum goes up onto layer 2 on top of it, over the carry row on layer 3 (repeater at
#     z = 13) into the gap below; output tiles (i = 0, or the last row) keep their lamp.
PITCH_X, TILE_H, GAP_H = 16, 15, 7
# Not a mutant here: C1 in compare mode (gen_adder's xor_compare_mode).  Behind the a-port repeater C1's back is
# 13 < 15 = its side, so compare mode gives 0 exactly when subtract does: the funnel proves that layout equivalent.

ARRAY_MUTATIONS = {
    "no_and_spur": "the NOT b spur of one AND gate removed: that partial product becomes a_i (b ignored)",
    "c4_rotated": "C4 of one middle tile rotated (faces south into air): the sum loses its c - x half",
    "no_generate_repeater": "the repeater on a's route to C5 of one middle tile replaced by wire: its generate (a & b) "
                            "never reaches the carry out",
}


def array(n, mutation=None):
    H = GAP_H
    g = {}

    def put(l, z, x, t):
        k = (l, z, x)
        if g.get(k, t) != t:
            raise ValueError(f"cell {k} is {g[k]}, not {t}")
        g[k] = t

    X = lambda c: (c + 1) * PITCH_X
    Z = lambda r: (r + 1) * (TILE_H + H)
    tile = gen_adder.tile()
    mid_j = max(1, n // 2)
    mid_i = n // 2

    def descent(c, r, lever=None):
        """NOT a down the spacer east of column c through row r (x = 14), onto layer 3 over the carry row."""
        x, z0 = X(c) + 14, Z(r)
        start = 0
        if lever:
            put(1, z0, x, "#"); put(2, z0, x, f"L:{lever}"); put(1, z0 + 1, x, "tS")
            start = 2
        for z in range(start, 13):
            put(1, z0 + z, x, "r1S" if z in (1, 11) else "w")
        put(1, z0 + 13, x, "#"); put(2, z0 + 13, x, "w")
        put(2, z0 + 14, x, "#"); put(3, z0 + 14, x, "w")

    def extraction(x0, z0):
        """The sum on layer 2 on top of the block at (3, 9), over the carry row on layer 3, out at z = 14."""
        put(2, z0 + 9, x0 + 3, "w")
        for z in (10, 11):
            put(1, z0 + z, x0 + 3, "#"); put(2, z0 + z, x0 + 3, "w")
        for z, t in ((12, "w"), (13, "r1S"), (14, "w")):
            put(2, z0 + z, x0 + 3, "#"); put(3, z0 + z, x0 + 3, t)

    def place_tile(i, j, lamp, b_feed, cout_lamp=None):
        x0, z0 = X(i + j), Z(j)
        for z, row in enumerate(tile):
            for x, t in enumerate(row):
                if t == "L:a":
                    t = "w"
                elif t == "L:b":
                    t = "w" if b_feed else "."
                elif t == "O:s":
                    t = f"O:{lamp}" if lamp else "#"
                if cout_lamp and (x, z) == (11, 14):
                    t = f"O:{cout_lamp}"
                if cout_lamp and (x, z) == (12, 14):
                    t = "."
                if (i, j) == (mid_i, mid_j):
                    if mutation == "c4_rotated" and (x, z) == (2, 9):
                        assert t == "sE"; t = "sS"
                    if mutation == "no_generate_repeater" and (x, z) == (11, 5):
                        assert t == "r1S"; t = "w"
                if t != ".":
                    put(1, z0 + z, x0 + x, t)
        if b_feed:          # b arrives on layer 3 over the a-loop and lands on the old b lever cell
            put(1, z0 + 1, x0 + 4, "#"); put(2, z0 + 1, x0 + 4, "w")
            put(2, z0, x0 + 4, "#"); put(3, z0, x0 + 4, "w")
        if not lamp:
            extraction(x0, z0)
            put(2, z0 + 11, x0 + 4, "#")    # keeps the layer-2 sum from linking down to the wire at (4, 11)

    def spacer_carry(c, j):
        x, z = X(c) + 13, Z(j) + 14
        put(1, z, x, "r1E"); put(1, z, x + 1, "w"); put(1, z, x + 2, "w")

    def b_line(j):
        z0 = Z(j) - H
        xl = X(j - 1) + 4
        put(1, z0, xl, "#"); put(2, z0, xl, f"L:b{j}"); put(1, z0 + 1, xl, "tS")
        for x in range(xl + 1, X(j + n - 1) + 8):
            put(1, z0 + 1, x, "r1E" if x % PITCH_X in (1, 10) else "w")

    def and_cell(c, j, exit_down):
        x, z0 = X(c), Z(j) - H
        for gz in range(3):                           # NOT a lands from the descent above
            put(2, z0 + gz, x - 2, "#"); put(3, z0 + gz, x - 2, "w")
        put(1, z0 + 3, x - 2, "#"); put(2, z0 + 3, x - 2, "w")
        put(1, z0 + 3, x - 1, "w"); put(1, z0 + 3, x, "r1E")
        for dx in range(1, 5):
            put(1, z0 + 3, x + dx, "w")
        for dx in (5, 6, 7):                          # over the AND block on layer 2
            put(1, z0 + 3, x + dx, "#"); put(2, z0 + 3, x + dx, "w")
        if not (mutation == "no_and_spur" and (c, j) == (mid_i + mid_j, mid_j)):
            put(1, z0 + 2, x + 6, "w")                # NOT b_j into the AND block
        put(2, z0 + 2, x + 6, "#")
        put(1, z0 + 4, x + 6, "tS")                   # AND = NOR(NOT a, NOT b)
        for gz in range(5, H - 1):
            put(1, z0 + gz, x + 6, "w")
        put(1, z0 + H - 1, x + 6, "r1S")              # a port of the tile below
        if exit_down:                                 # NOT a on to the spacer east of the column
            put(1, z0 + 3, x + 8, "w"); put(1, z0 + 3, x + 9, "w"); put(1, z0 + 3, x + 10, "r1E")
            for dx, gz in ((11, 3), (12, 3), (12, 4), (12, 5), (13, 5), (14, 5)):
                put(1, z0 + gz, x + dx, "w")
            for gz in range(6, H):
                put(1, z0 + gz, x + 14, "w")

    def sum_line(c, j):
        """b input of the tile in column c of row j: on layer 3 down the gap, repeater at the bottom."""
        x, z0 = X(c), Z(j) - H
        for gz in range(5):
            put(2, z0 + gz, x + 3, "#"); put(3, z0 + gz, x + 3, "w")
        for gz in range(4, H):
            put(2, z0 + gz, x + 4, "#"); put(3, z0 + gz, x + 4, "r1S" if gz == H - 1 else "w")

    # row -1: a levers; NOT a_i goes down the spacer west of column i into gap 0
    for i in range(n):
        descent(i - 1, -1, lever=f"a{i}")
    # gaps
    for j in range(n):
        b_line(j)
        for i in range(n):
            and_cell(i + j, j, exit_down=j < n - 1)
        if j == 1:
            for c in range(1, n):
                sum_line(c, j)
        elif j >= 2:
            for c in range(j, j + n):
                sum_line(c, j)
    # row 0: the AND outputs of gap 0 (pp_c0) climb to layer 3 like tile sums; pp_00 is p0
    put(1, Z(0), X(0) + 6, "O:p0")
    for c in range(1, n):
        x0, z0 = X(c), Z(0)
        for z in range(10):
            put(1, z0 + z, x0 + 6, "r1S" if z == 5 else "w")
        put(1, z0 + 9, x0 + 5, "w"); put(1, z0 + 9, x0 + 4, "w")
        put(1, z0 + 9, x0 + 3, "#")
        extraction(x0, z0)
    for c in range(n):
        descent(c, 0)
    # tile rows
    for j in range(1, n):
        for i in range(n):
            c = i + j
            last = i == n - 1
            lamp = f"p{j}" if i == 0 else (f"p{n - 1 + i}" if j == n - 1 else None)
            b_feed = j >= 2 or i < n - 1
            place_tile(i, j, lamp, b_feed, cout_lamp=f"p{2 * n - 1}" if last and j == n - 1 else None)
            if last and j == n - 1:
                continue
            spacer_carry(c, j)
            if j < n - 1:
                descent(c, j)
            if last:                                  # carry out of the row -> b of the next row's top tile
                x0, z = X(c + 1), Z(j) + 14
                put(1, z, x0, "w"); put(1, z, x0 + 1, "w")
                put(1, z, x0 + 2, "#"); put(2, z, x0 + 2, "w")
                put(2, z, x0 + 3, "#"); put(3, z, x0 + 3, "w")
    if mutation and mutation not in ARRAY_MUTATIONS:
        raise ValueError(mutation)
    return g


def has_layout(n):
    return 2 <= n <= 16          # 2n levers: rsv cosim takes at most 32 inputs


def files(n):
    """(seed.rsl text, {mutant name: text}) of mul<n>."""
    if n == 2:
        seed = render("mul2_array", mul2(),
                      "generated by tools/gen_mul.py: 4 comparator ANDs + 2 full-adder tiles of tools/gen_adder.py with "
                      "signal ports; pp01 enters tile 0 over a 3-layer crossing")
        return seed, {name: render(f"mul2_{name}", mul2(name), f"MUTANT: {note}") for name, note in MUTATIONS.items()}
    seed = render(f"mul{n}_array", array(n),
                  f"generated by tools/gen_mul.py: {n}x{n} array multiplier, {n * n} torch AND gates (NOR of NOT a, NOT b) "
                  f"and {n * (n - 1)} full-adder tiles of tools/gen_adder.py in {n - 1} ripple rows (parallelogram)")
    return seed, {name: render(f"mul{n}_{name}", array(n, name), f"MUTANT: {note}")
                  for name, note in ARRAY_MUTATIONS.items()}


def render(name, g, note):
    xs = [k[2] for k in g]; zs = [k[1] for k in g]
    x0, z0, x1, z1 = min(xs + [0]) - TX, min(zs), max(xs), max(zs)
    out = [f"name: {name}", f"% {note}"]
    for l in range(1, max(k[0] for k in g) + 1):
        out.append("layer")
        for z in range(z0, z1 + 1):
            out.append(" ".join(f"{g.get((l, z, x), '.'):5}" for x in range(x0, x1 + 1)).rstrip())
    return "\n".join(out) + "\n"


def main():
    args = sys.argv[1:]
    base = os.path.join(ROOT, "circuits")
    if args[:1] == ["--dir"]:
        base, args = args[1], args[2:]
    spec_only = "--spec-only" in args
    args = [a for a in args if a != "--spec-only"]
    for n in map(int, args):
        d = os.path.join(base, f"mul{n}")
        if not os.path.exists(os.path.join(d, "spec.v")):
            write(os.path.join(d, "spec.v"), spec(n))
        if spec_only:
            continue
        if not has_layout(n):
            raise SystemExit(f"no layout generator for mul{n}")
        seed, mutants = files(n)
        write(os.path.join(d, "seed.rsl"), seed)
        for name, text in mutants.items():
            write(os.path.join(d, "mutants", f"{name}.rsl"), text)


if __name__ == "__main__":
    main()
