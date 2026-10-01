#!/usr/bin/env python3
"""Generate n-bit ALUs: circuits/alu<N>/ with spec.v, seed.rsl and mutants/.

  gen_alu.py --spec-only 4 8   -> write only circuits/alu<N>/spec.v (never overwrites a spec)
  gen_alu.py 4 8               -> spec.v (if missing), seed.rsl, mutants/*.rsl
  gen_alu.py --dir /tmp/x 4    -> the same under another directory
  gen_alu.py --no-mirror 4     -> bit 0 in the west (default: mirrored, bit 0 in the east, so that a
                                  camera looking north reads cout y3 y2 y1 y0 from left to right)

spec: module alu<N>(input a0..a{N-1}, input b0..b{N-1}, input op0, input op1, output y0..y{N-1}, output cout);
      op = {op1, op0}: 00 add {cout, y} = a + b; 01 subtract {cout, y} = a + ~b + 1 (cout = no borrow);
      10 AND y = a & b, cout = 0; 11 XOR y = a ^ b, cout = 0.

Logic.  Every bit slice is the comparator full adder of tools/gen_adder.py (x = a XOR B, y = x XOR c,
carry = x ? c : a) with three changes, driven by three buses from a decoder at the west end:
  INV = op0 XOR op1 (subtract and AND)  B = b XOR INV, so subtract adds ~b;
  SA  = op1 AND NOT op0 (AND)           OR-ed into the side of C2 = B - a, which then stays dark:
                                         x = C1 = a - B = a - ~b = a AND b;
  K   = op1 (AND, XOR)                   kills the carry into every slice (c' = c - K) and cout.
The carry into bit 0 is op0 (after the kill: 1 only for subtract).  So add/subtract are the adder
with b or ~b and carry-in 0 or 1; XOR is x with no carries; AND is x = a AND b with no carries.
The output lamp y_i is the adder's sum lamp; there is no output multiplexer.

Layout (described unmirrored: bit 0 in the west; the files are mirrored east-west, see --no-mirror).
Single tile = 13 columns, rows -11 .. 16, layers 1-3:
  row -11       INV bus (repeater at x=5)
  rows -10..-6  B = b XOR INV: G1 = b - INV (sS at 2,-8, lever b right behind it), G2 = INV - b
                (sS at 6,-8); side repeaters at (1,-8) and (5,-8); outputs merge on row -6
  rows -5..1    B (repeater at 4,-5) climbs to layer 3 and crosses the SA bus and the adder's a-loop
                (the crossing of tools/gen_mul.py, one cell longer), landing on the old b lever cell (4,2)
  row -2        SA bus (repeater at x=8); the repeater at (1,-1) injects SA into the a-loop, which
                only feeds C2's side
  rows 0..14    the gen_adder cell (lever a at 6,2; lamp y at 3,9); the carry now enters through the
                kill comparator (sN at 0,13) whose side repeater (1,13) reads a block (2,13) that the K
                bus powers from below through the pocket under the carry row (2,14..15)
  row 16        K bus (repeater at x=6)
West of bit 0 (x = -7 .. -1): levers op0 (at -1,14, next to bit 0's carry input) and op1 (at -1,16,
at the start of the K bus); Q = op1 - op0 (sE at -2,-2) drives the SA bus and, through a repeater,
the INV bus; P = op0 - op1 (sN at -7,-8) drives the INV bus.  op0 reaches P over op1's line
(a layer-3 crossing at row 6).  East of the last slice: the final kill (sE) and the cout lamp.
Mutants (tile k = N//2 unless noted): SA injection repeater removed (AND mode gives a XNOR b),
K's block removed (carry not killed in slice k), carry repeater replaced by wire, C1 in compare mode,
G1 in compare mode (B = b OR INV), the repeater on Q's side replaced by wire (SA leaks), final kill
comparator replaced by wire.  Two first candidates were provably harmless and are not used: Q in
compare mode (its side, 15, always beats its back, 12, so compare = subtract) and G2's side repeater
as wire (the leak of strength 1 dies on B's wire before B's repeater); verify.py ACCEPTed both.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_adder  # noqa: E402

W = 13  # tile width (the gen_adder cell)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


def spec(n):
    ports = ([f"input a{i}" for i in range(n)] + [f"input b{i}" for i in range(n)] + ["input op0", "input op1"] +
             [f"output y{i}" for i in range(n)] + ["output cout"])
    cat = lambda p: "{" + ", ".join(f"{p}{i}" for i in reversed(range(n))) + "}"
    return (f"// {n}-bit ALU (tools/gen_alu.py).  op = {{op1, op0}}:\n"
            f"//   00  add       {{cout, y}} = a + b\n"
            f"//   01  subtract  {{cout, y}} = a + ~b + 1   (y = a - b mod 2^{n}; cout = 1 iff a >= b: no borrow)\n"
            f"//   10  AND       y = a & b, cout = 0\n"
            f"//   11  XOR       y = a ^ b, cout = 0\n"
            f"module alu{n}({', '.join(ports)});\n"
            f"  wire [{n - 1}:0] a = {cat('a')};\n"
            f"  wire [{n - 1}:0] b = {cat('b')};\n"
            f"  wire [{n}:0] sum = {{1'b0, a}} + {{1'b0, b}};\n"
            f"  wire [{n}:0] dif = {{1'b0, a}} + {{1'b0, ~b}} + {n + 1}'d1;\n"
            f"  wire [{n}:0] r = op1 ? {{1'b0, op0 ? (a ^ b) : (a & b)}} : (op0 ? dif : sum);\n"
            f"  assign {{cout, {', '.join(f'y{i}' for i in reversed(range(n)))}}} = r;\n"
            f"endmodule\n")


def reference(n, a, b, op):
    """{cout, y} as an integer, straight from the definition above (for tests)."""
    m = (1 << n) - 1
    if op == 0:
        return a + b
    if op == 1:
        return a + (~b & m) + 1
    return (a & b) if op == 2 else (a ^ b)


def tile(i):
    """Tokens of bit slice i: {(layer, z, x): token}, x relative to the tile origin."""
    g = {}
    cell = gen_adder.tile()
    for z, row in enumerate(cell):
        for x, t in enumerate(row):
            t = {"L:a": f"L:a{i}", "L:b": "w", "O:s": f"O:y{i}"}.get(t, t)
            if t != ".":
                g[(1, z, x)] = t
    # carry kill at the tile entry: c' = c - K
    assert g[(1, 13, 0)] == "w"
    g[(1, 13, 0)] = "sN"
    g[(1, 13, 1)] = "r1W"
    g[(1, 13, 2)] = "#"
    g[(1, 14, 2)] = "w"
    g[(1, 15, 2)] = "w"
    # buses
    for x in range(W):
        g[(1, -11, x)] = "w"  # INV
        g[(1, -2, x)] = "w"   # SA
        g[(1, 16, x)] = "w"   # K
    g[(1, -11, 5)] = "r1E"
    g[(1, -2, 8)] = "r1E"
    g[(1, 16, 6)] = "r1E"
    g[(1, -1, 1)] = "r1S"     # SA -> a-loop -> C2's side
    # B = b XOR INV
    for z in (-10, -9, -8):
        g[(1, z, 0)] = "w"
    g[(1, -10, 6)] = "w"
    g[(1, -9, 6)] = "w"
    g[(1, -9, 2)] = f"L:b{i}"
    g[(1, -9, 3)] = "w"
    g[(1, -9, 4)] = "w"
    g[(1, -8, 1)] = "r1E"
    g[(1, -8, 2)] = "sS"      # G1 = b - INV
    g[(1, -8, 4)] = "w"
    g[(1, -8, 5)] = "r1E"
    g[(1, -8, 6)] = "sS"      # G2 = INV - b
    g[(1, -7, 2)] = "w"
    g[(1, -7, 6)] = "w"
    for x in range(2, 7):
        g[(1, -6, x)] = "w"
    # B into the adder cell over the SA bus and the a-loop
    g[(1, -5, 4)] = "r1S"
    g[(1, -4, 4)] = "w"
    g[(1, -3, 4)] = "#"; g[(2, -3, 4)] = "w"
    for z in (-2, -1, 0):
        g[(2, z, 4)] = "#"; g[(3, z, 4)] = "w"
    g[(1, 1, 4)] = "#"; g[(2, 1, 4)] = "w"
    return g


def decoder():
    """West end (x < 0): op levers, P = op0 - op1, Q = op1 - op0, bus sources."""
    g = {}
    put = lambda l, z, x, t: g.__setitem__((l, z, x), t)
    put(1, 14, -1, "L:op0")
    put(1, 16, -1, "L:op1")
    # op1: row 16 west, column -5 up to row -8; branch east on row -2 into Q's back
    for x in range(-5, -1):
        put(1, 16, x, "w")
    for z in range(-8, 16):
        put(1, z, -5, "w")
    put(1, 12, -5, "r1N")
    put(1, 0, -5, "r1N")
    put(1, -2, -4, "w")
    put(1, -2, -3, "w")
    # op0: row 14 west, column -3 up to row 0, east into Q's side repeater
    put(1, 14, -2, "w")
    for z in range(0, 15):
        put(1, z, -3, "w")
    put(1, 8, -3, "r1N")
    put(1, 0, -2, "w")
    put(1, -1, -2, "r1N")
    put(1, -2, -2, "sE")      # Q = op1 - op0 = SA
    put(1, -2, -1, "w")       # SA bus start
    put(1, -3, -1, "r1N")     # Q -> INV (diode)
    for z in range(-11, -3):
        put(1, z, -1, "w")
    # op0 over op1's column (row 6) to column -7, up to P
    put(1, 6, -4, "#"); put(2, 6, -4, "w")
    put(2, 6, -5, "#"); put(3, 6, -5, "w")
    put(1, 6, -6, "#"); put(2, 6, -6, "w")
    for z in range(-7, 7):
        put(1, z, -7, "w")
    put(1, 1, -7, "r1N")
    put(1, -8, -7, "sN")      # P = op0 - op1
    put(1, -8, -6, "r1W")     # op1 into P's side
    put(1, -9, -7, "w")
    put(1, -10, -7, "w")
    for x in range(-7, -1):
        put(1, -11, x, "w")
    put(1, -11, -4, "r1E")
    return g


def layout(n, mutation=None, k=None):
    g = decoder()
    for i in range(n):
        for (l, z, x), t in tile(i).items():
            g[(l, z, W * i + x)] = t
    e = W * n  # east end: final kill and cout
    g[(1, 14, e)] = "sE"
    g[(1, 15, e)] = "r1N"
    g[(1, 16, e)] = "w"
    g[(1, 14, e + 1)] = "O:cout"
    if mutation:
        (l, z, x), old, new = MUTATIONS[mutation][0]
        if x is not None and mutation != "no_q_side_repeater":
            x += W * k
        if mutation == "no_final_kill":
            x = e
        assert g.get((l, z, x)) == old, (mutation, g.get((l, z, x)))
        if new == ".":
            del g[(l, z, x)]
        else:
            g[(l, z, x)] = new
    return g


# name -> ((layer, z, x in tile k or absolute), old token, new token), note
MUTATIONS = {
    "no_sa_injection": (((1, -1, 1), "r1S", "."),
                        "SA injection repeater removed: in AND mode C2 = ~b - a stays lit, x = a XNOR b"),
    "no_kill_block": (((1, 13, 2), "#", "."),
                      "block under the K tap removed: the carry into this slice is not killed in AND/XOR mode"),
    "no_carry_repeater": (((1, 14, 10), "r1E", "w"),
                          "carry repeater replaced by wire: the carry out of this slice arrives too weak"),
    "xor_compare_mode": (((1, 3, 6), "sS", "cS"),
                         "C1 in compare mode: a - B becomes a, so x = a OR B"),
    "binv_compare_mode": (((1, -8, 2), "sS", "cS"),
                          "G1 in compare mode: b - INV becomes b, so B = b OR INV (b = 1 is not inverted)"),
    "no_q_side_repeater": (((1, -1, -2), "r1N", "w"),
                           "repeater lifting op0 into Q's side replaced by wire: side 6 < back 12, SA leaks in XOR mode"),
    "no_final_kill": (((1, 14, None), "sE", "w"),
                      "final kill comparator replaced by wire: cout shows the AND/XOR-mode carry of the top slice"),
}


def render(name, g, note, mirror=False):
    if mirror:
        swap = {"E": "W", "W": "E"}
        def flip(t):
            if t[0] in "rcs" and t[-1] in "EW" and not t.startswith(("L:", "O:")):
                return t[:-1] + swap[t[-1]]
            if t in ("tE", "tW"):
                return "t" + swap[t[1]]
            return t
        g = {(l, z, -x): flip(t) for (l, z, x), t in g.items()}
    xs = [k[2] for k in g]; zs = [k[1] for k in g]
    x0, z0, x1, z1 = min(xs), min(zs), max(xs), max(zs)
    out = [f"name: {name}", f"% {note}"]
    for l in range(1, max(k[0] for k in g) + 1):
        out.append("layer")
        for z in range(z0, z1 + 1):
            out.append(" ".join(f"{g.get((l, z, x), '.'):6}" for x in range(x0, x1 + 1)).rstrip())
    return "\n".join(out) + "\n"


def main():
    args = sys.argv[1:]
    base = os.path.join(ROOT, "circuits")
    if args[:1] == ["--dir"]:
        base, args = args[1], args[2:]
    spec_only = "--spec-only" in args
    mirror = "--no-mirror" not in args
    args = [a for a in args if a not in ("--spec-only", "--no-mirror")]
    for n in map(int, args):
        d = os.path.join(base, f"alu{n}")
        if not os.path.exists(os.path.join(d, "spec.v")):
            write(os.path.join(d, "spec.v"), spec(n))
        if spec_only:
            continue
        write(os.path.join(d, "seed.rsl"), render(
            f"alu{n}_ripple", layout(n),
            f"generated by tools/gen_alu.py: {n}-bit ALU (add, sub, AND, XOR), {n} gen_adder cells with "
            f"B = b XOR INV on top, an SA-killed C2 and a K-killed carry input; decoder in the west", mirror))
        k = n // 2
        for name, (_, note) in MUTATIONS.items():
            kk = None if name in ("no_q_side_repeater", "no_final_kill") else k
            tag = name if kk is None else f"{name}_{kk}"
            write(os.path.join(d, "mutants", f"{tag}.rsl"), render(
                f"alu{n}_{tag}", layout(n, name, kk), f"MUTANT{'' if kk is None else f' (tile {kk})'}: {note}",
                mirror))


if __name__ == "__main__":
    main()
