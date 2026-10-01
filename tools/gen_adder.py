#!/usr/bin/env python3
"""Generate n-bit ripple-carry adders: circuits/add<N>/ with spec.v, seed.rsl and mutants/.

  gen_adder.py --spec-only 4 8 12 15   -> write only circuits/add<N>/spec.v (never overwrites a spec)
  gen_adder.py 4 8 12 15               -> spec.v (if missing), seed.rsl, mutants/*.rsl
  gen_adder.py --dir /tmp/x 4          -> the same under another directory

spec: module add<N>(input a0..a{N-1}, input b0..b{N-1}, input cin, output s0..s{N-1}, output cout);
      assign {cout, s{N-1}, ..., s0} = {a{N-1}, ..., a0} + {b{N-1}, ..., b0} + cin;

Layout: N copies of one 13 x 15 full-adder tile on a single layer, bit 0 in the west; the carry enters
every tile at (x=0, z=14) and leaves it at (x=12, z=14), so tiles abut with no glue.  Per tile
(x = a XOR b, s = x XOR c, cout = x ? c : a):
  XOR1   C2 = b - a (sS at 2,3), C1 = a - b (sS at 6,3); lever a stands behind C1, b between the two;
         a loops over the top into C2's side (repeater 1,3), b feeds C1's side (repeater 5,3).
         Both comparators feed the wire X (row z=5), refreshed by the repeater at (4,6) onto the
         X bus (row z=7).
  XOR2   C4 = c - x (sE at 2,9), C3 = x - c (sW at 4,9) both face the s lamp (3,9); side inputs come
         through repeaters (x at 2,8; c at 4,10) so side >= back.
  MUX    C6 = c - NOT x (sE at 7,12, NOT x = wall torch on the block X drives, 7,9..11);
         C5 = a - x (sW at 9,12, side from repeater 9,11); both face the carry-out wire (8,12).
  carry  c runs west->east on row z=12 (branches up to C4 and C3); the carry-out wire drops to row 14
         and is refreshed once per tile by the repeater at (10,14) -- the only repeater in the chain.
         a reaches C5 around the east side (repeater at 11,5).
Mutants (single-block edits of the middle tile k): the carry repeater dropped, the repeater lifting
C3's side input dropped (side weaker than back), C4 rotated (back and side exchanged), C1 switched to
compare mode (XOR becomes OR), the repeater on a's route to C5 dropped.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# rows = z (north -> south), columns = x (west -> east); a, b, s are renamed per tile
CELL = """
w    w    w    w    w    w    w    .    .    .    .    .    .
w    .    .    .    .    .    w    .    .    .    .    .    .
w    .    w    w    L:b  .    L:a  w    w    w    w    w    .
w    r1E  sS   .    w    r1E  sS   .    .    .    .    w    .
.    .    w    .    .    .    w    .    .    .    .    w    .
.    .    w    w    w    w    w    .    .    .    .    r1S  .
.    .    .    .    r1S  .    .    .    .    .    .    w    .
.    .    w    w    w    w    w    w    w    w    .    w    .
.    .    r1S  .    .    w    .    w    .    w    .    w    .
.    w    sE   O:s  sW   w    .    #    .    w    .    w    .
.    w    .    .    r1N  .    .    tS   .    w    .    w    .
.    w    .    .    w    .    .    w    .    r1S  .    w    .
w    w    w    w    w    w    w    sE   w    sW   w    w    .
w    .    .    .    .    .    .    .    w    .    .    .    .
w    .    .    .    .    .    .    .    w    w    r1E  w    w
"""
CARRY_ROW = 14

# name -> ((x, z) inside the tile, expected token, replacement, note)
MUTATIONS = {
    "no_carry_repeater": ((10, 14), "r1E", "w",
                          "carry repeater replaced by wire: the carry out of this tile arrives too weak"),
    "no_side_repeater": ((4, 10), "r1N", "w",
                         "repeater lifting C3's side input (c) replaced by wire: side < back, s wrong for x=c=1"),
    "c4_rotated": ((2, 9), "sE", "sS",
                   "C4 rotated: x becomes its back input and c its side, C4 no longer reaches the s lamp"),
    "xor_compare_mode": ((6, 3), "sS", "cS",
                         "C1 in compare mode: a - b becomes a, so x = a OR b"),
    "no_generate_repeater": ((11, 5), "r1S", "w",
                             "repeater on a's route to C5 replaced by wire: generate (a & b) never reaches cout"),
}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


def spec(n):
    ports = ([f"input a{i}" for i in range(n)] + [f"input b{i}" for i in range(n)] + ["input cin"] +
             [f"output s{i}" for i in range(n)] + ["output cout"])
    cat = lambda p: "{" + ", ".join(f"{p}{i}" for i in reversed(range(n))) + "}"
    lhs = "{cout, " + ", ".join(f"s{i}" for i in reversed(range(n))) + "}"
    return (f"module add{n}({', '.join(ports)});\n"
            f"  assign {lhs} = {cat('a')} + {cat('b')} + cin;\nendmodule\n")


def tile():
    rows = [r.split() for r in CELL.strip("\n").splitlines()]
    assert all(len(r) == len(rows[0]) for r in rows)
    return rows


def layout(n, mutation=None):
    """Grid of tokens: column 0 holds the cin lever, tile i occupies columns 1+13i .. 13+13i."""
    t = tile()
    H, W = len(t), len(t[0])
    grid = [["."] * (1 + W * n) for _ in range(H)]
    for i in range(n):
        for z in range(H):
            for x in range(W):
                tok = {"L:a": f"L:a{i}", "L:b": f"L:b{i}", "O:s": f"O:s{i}"}.get(t[z][x], t[z][x])
                grid[z][1 + W * i + x] = tok
    grid[CARRY_ROW][0] = "L:cin"
    last = 1 + W * (n - 1)
    grid[CARRY_ROW][last + 11] = "O:cout"  # the last carry repeater drives the cout lamp
    grid[CARRY_ROW][last + 12] = "."
    if mutation:
        k, name = mutation
        (x, z), old, new, _ = MUTATIONS[name]
        assert grid[z][1 + W * k + x] == old, (name, grid[z][1 + W * k + x])
        grid[z][1 + W * k + x] = new
    return grid


def render(name, grid, note):
    body = "\n".join(" ".join(f"{t:6}" for t in r).rstrip() for r in grid)
    return f"name: {name}\n% {note}\nlayer\n{body}\n"


def main():
    args = sys.argv[1:]
    base = os.path.join(ROOT, "circuits")
    if args[:1] == ["--dir"]:
        base, args = args[1], args[2:]
    spec_only = "--spec-only" in args
    args = [a for a in args if a != "--spec-only"]
    for n in map(int, args):
        d = os.path.join(base, f"add{n}")
        if not os.path.exists(os.path.join(d, "spec.v")):
            write(os.path.join(d, "spec.v"), spec(n))
        if spec_only:
            continue
        write(os.path.join(d, "seed.rsl"), render(
            f"add{n}_ripple", layout(n),
            f"generated by tools/gen_adder.py: {n}-bit ripple-carry adder, {n} abutting 13x15 full-adder tiles "
            f"(comparator XORs, carry mux, one carry repeater per tile)"))
        k = n // 2
        for name, (_, _, _, note) in MUTATIONS.items():
            write(os.path.join(d, "mutants", f"{name}_{k}.rsl"), render(
                f"add{n}_{name}_{k}", layout(n, (k, name)), f"MUTANT (tile {k}): {note}"))


if __name__ == "__main__":
    main()
