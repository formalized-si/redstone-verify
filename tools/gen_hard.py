#!/usr/bin/env python3
"""Hard miters (reviewers' item 2): specs whose architecture differs from the layout they are checked
against.  The layouts are the existing ones: the ripple-carry adders of tools/gen_adder.py and the
array multipliers of tools/gen_mul.py.

  gen_hard.py specs              -> write every missing spec.v below (never overwrites a spec)
  gen_hard.py layouts            -> seed.rsl + mutants/ of add<N>_cla/_ks (the add<N> ripple layout) and of
                                    mul<N>_wallace/_array (the mul<N> array layout, where circuits/mul<N> has it)
  gen_hard.py check [SPEC...]    -> every spec above against reference arithmetic, exhaustively (Icarus up to
                                    16 inputs, bit-parallel simulation of the miter AIG above)
  gen_hard.py lean               -> the Lean definitions of these specs (appended to lean/Redstone/Specs.lean)
  gen_hard.py --dir D ...        -> the same under another circuits directory

Specs (ports exactly as add<N>/mul<N>; no `+` and no `*` anywhere):
  add<N>_cla     carry lookahead: g = a & b, p = a ^ b per bit; 4-bit groups with group generate/propagate
                 written as flattened sums of products; a second-level lookahead unit computes the group
                 carries from cin; the carries inside a group are flattened lookahead from the group carry.
  add<N>_ks      Kogge-Stone parallel prefix: cin folded into bit 0's generate, ceil(log2 N) levels of
                 (G, P) = (G | P & G', P & P') at distance 1, 2, 4, 8; carry i = prefix generate of bits < i.
  mul<N>_wallace Wallace tree: N partial-product words (A << j) & {2N{b_j}}, reduced three at a time by
                 word-level 3:2 carry-save compressors (s = x ^ y ^ z, c = maj(x, y, z) << 1) until two words
                 are left, then a word-level Kogge-Stone adder (2N bits).
  mul<N>_array   the same architecture as the gen_mul.py layout (control): rows j = 1..N-1 of ripple full
                 adders, tile (i, j) adds a = a_i & b_j, b = the sum of tile (i+1, j-1) (row 1: a_{i+1} & b_0;
                 the top tile of a row gets the previous row's carry out), in the tile's own gate form
                 x = a ^ b, s = x ^ c, cout = x ? c : a.
The Lean definitions mirror the Verilog wire by wire (same names, same operators, lets for wires), so
bv_decide sees the same architecture as Yosys; tools/check_lean_specs.py checks that they agree.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ADD_N = (4, 8, 12, 15)
MUL_N = tuple(range(3, 17))          # mul16: 32 levers, the most rsv cosim takes
LEAN_MUL_N = (3, 4, 5, 6, 7, 8)     # mul9..mul16 have no Lean spec (the Lean route had broken below them)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)


# ----------------------------------------------------------------------------- bit-level netlists
# A netlist is a list of (name, op, args): op in and/or/xor/not; args are names or the constants
# "0"/"1".  It is printed as Verilog wires or as Lean lets, so the two texts have the same shape.

V_OP = {"and": " & ", "or": " | ", "xor": " ^ "}
L_OP = {"and": " && ", "or": " || ", "xor": " ^^ "}


def v_expr(op, args):
    if op == "not":
        return f"~{args[0]}"
    a = [{"0": "1'b0", "1": "1'b1"}.get(x, x) for x in args]
    return a[0] if len(a) == 1 else V_OP[op].join(a)


def l_expr(op, args):
    if op == "not":
        return f"!{args[0]}"
    a = [{"0": "false", "1": "true"}.get(x, x) for x in args]
    return a[0] if len(a) == 1 else L_OP[op].join(a)


class Net:
    def __init__(self):
        self.gates = []           # (name, op, args, comment-or-None)

    def add(self, name, op, args, note=None):
        self.gates.append((name, op, list(args), note))
        return name

    def sop(self, name, terms, note=None):
        """OR of AND terms (each term a list of names), with parentheses as a sum of products."""
        self.gates.append((name, "sop", [list(t) for t in terms], note))
        return name


def v_gate(name, op, args):
    if op == "sop":
        return " | ".join(("(" + " & ".join(t) + ")") if len(t) > 1 else t[0] for t in args)
    return v_expr(op, args)


def l_gate(name, op, args):
    if op == "sop":
        return " || ".join(("(" + " && ".join(t) + ")") if len(t) > 1 else t[0] for t in args)
    return l_expr(op, args)


def verilog(module, ins, outs, net, assigns, header):
    s = "".join(f"// {h}\n" for h in header)
    s += f"module {module}({', '.join([f'input {p}' for p in ins] + [f'output {o}' for o in outs])});\n"
    for name, op, args, note in net.gates:
        if note:
            s += f"  // {note}\n"
        s += f"  wire {name} = {v_gate(name, op, args)};\n"
    for o, e in assigns:
        s += f"  assign {o} = {e};\n"
    return s + "endmodule\n"


def lean(module, ins, outs, net, assigns, doc):
    """Lean `Spec`: inputs/outputs sorted as strings (the rsv graph order), one let per wire."""
    si, so = sorted(ins), sorted(outs)
    a = dict(assigns)
    L = [f"/-- {doc} -/", f"def {module} : Spec where", f"  name := \"{module}\"",
         f"  inputs := {lean_list(si)}", f"  outputs := {lean_list(so)}", "  eval x :="]
    L += [f"    let {p} := x {k}" for k, p in enumerate(si)]
    for name, op, args, _ in net.gates:
        L.append(f"    let {name} := {l_gate(name, op, args)}")
    L.append("    [" + ", ".join(a[o] for o in so) + "]")
    return "\n".join(L) + "\n"


def lean_list(xs, width=96):
    out, line = [], "["
    for k, x in enumerate(xs):
        tok = f"\"{x}\"" + (", " if k + 1 < len(xs) else "]")
        if len(line) + len(tok) > width:
            out.append(line.rstrip())
            line = "    "
        line += tok
    out.append(line)
    return "\n".join(out)


# ----------------------------------------------------------------------------- adders

def adder_ports(n):
    return ([f"a{i}" for i in range(n)] + [f"b{i}" for i in range(n)] + ["cin"],
            [f"s{i}" for i in range(n)] + ["cout"])


def cla(n):
    net = Net()
    for i in range(n):
        net.add(f"g{i}", "and", [f"a{i}", f"b{i}"], "bit generate / propagate" if i == 0 else None)
        net.add(f"p{i}", "xor", [f"a{i}", f"b{i}"])
    groups = [list(range(lo, min(lo + 4, n))) for lo in range(0, n, 4)]
    K = len(groups)
    for k, bits in enumerate(groups):
        net.sop(f"GG{k}", [[f"g{j}"] + [f"p{m}" for m in bits if m > j] for j in bits],
                f"group {k} (bits {bits[0]}..{bits[-1]}): generate and propagate")
        net.add(f"PG{k}", "and", [f"p{m}" for m in bits])
    # second-level lookahead unit: group carries CG0 = cin, CG(k+1) from the group G/P and cin
    for k in range(1, K + 1):
        terms = [[f"GG{j}"] + [f"PG{m}" for m in range(j + 1, k)] for j in range(k)]
        terms.append([f"PG{m}" for m in range(k)] + ["cin"])
        net.sop(f"CG{k}", terms, f"lookahead unit: carry into group {k}" if k < K else
                "lookahead unit: carry out of the last group (cout)")
    # first-level lookahead inside each group, from the group carry
    for k, bits in enumerate(groups):
        cg = "cin" if k == 0 else f"CG{k}"
        for i in bits[1:]:
            lo = bits[0]
            terms = [[f"g{j}"] + [f"p{m}" for m in range(j + 1, i)] for j in range(lo, i)]
            terms.append([f"p{m}" for m in range(lo, i)] + [cg])
            net.sop(f"c{i}", terms, f"carries inside group {k}, from its group carry {cg}" if i == bits[1] else None)
    carry = lambda i: "cin" if i == 0 else (f"CG{i // 4}" if i % 4 == 0 else f"c{i}")
    assigns = [(f"s{i}", f"p{i} ^ {carry(i)}") for i in range(n)] + [("cout", f"CG{K}")]
    return net, assigns


def ks(n):
    net = Net()
    for i in range(n):
        net.add(f"g{i}", "and", [f"a{i}", f"b{i}"], "bit generate / propagate" if i == 0 else None)
        net.add(f"p{i}", "xor", [f"a{i}", f"b{i}"])
    net.add("gc0", "and", ["p0", "cin"], "cin folded into bit 0: G0_0 = g0 | p0 & cin")
    net.add("G0_0", "or", ["g0", "gc0"])
    G = {i: (f"g{i}" if i else "G0_0") for i in range(n)}   # latest generate name per position
    P = {i: f"p{i}" for i in range(n)}
    levels = (n - 1).bit_length()
    for l in range(levels):
        d = 1 << l
        first = True
        newG, newP = dict(G), dict(P)
        for i in range(d, n):
            t = net.add(f"t{l + 1}_{i}", "and", [P[i], G[i - d]],
                        f"Kogge-Stone level {l + 1}, distance {d}" if first else None)
            first = False
            newG[i] = net.add(f"G{l + 1}_{i}", "or", [G[i], t])
            if l + 1 < levels and i >= 2 * d:
                newP[i] = net.add(f"P{l + 1}_{i}", "and", [P[i], P[i - d]])
        G, P = newG, newP
    carry = lambda i: "cin" if i == 0 else G[i - 1]
    assigns = [(f"s{i}", f"p{i} ^ {carry(i)}") for i in range(n)] + [("cout", G[n - 1])]
    return net, assigns


def add_spec(n, kind):
    ins, outs = adder_ports(n)
    net, assigns = cla(n) if kind == "cla" else ks(n)
    what = {"cla": f"{n}-bit carry-lookahead adder (4-bit groups, two-level lookahead), explicit gates",
            "ks": f"{n}-bit Kogge-Stone parallel-prefix adder, explicit gates"}[kind]
    hdr = [f"generated by tools/gen_hard.py: {what}.",
           f"Same function and ports as add{n} ({{cout, s}} = a + b + cin), different architecture."]
    v = verilog(f"add{n}_{kind}", ins, outs, net, assigns, hdr)
    le = lean(f"add{n}_{kind}", ins, outs, net, [(o, e.replace(" ^ ", " ^^ ")) for o, e in assigns],
              f"`{{cout, s}} = a + b + cin` as a {what} (tools/gen_hard.py; mirrors `circuits/add{n}_{kind}/spec.v`).")
    return v, le


# ----------------------------------------------------------------------------- multipliers

def mul_ports(n):
    return [f"a{i}" for i in range(n)] + [f"b{i}" for i in range(n)], [f"p{k}" for k in range(2 * n)]


def wallace(n):
    """Word-level Wallace tree + Kogge-Stone.  Returns (verilog body lines, lean body lines, result word)."""
    W = 2 * n
    V, L = [], []
    V.append(f"  // partial-product words r_j = (A << j) & {{{W}{{b_j}}}}")
    V.append(f"  wire [{W - 1}:0] A = {{{W - n}'b0, " + ", ".join(f"a{i}" for i in reversed(range(n))) + "};")
    L.append(f"    let A : BitVec {W} := (" + " ++ ".join(
        [f"BitVec.ofBool a{i}" for i in reversed(range(n))]) + f").zeroExtend {W}")

    def vshl(w, d):
        return w if d == 0 else f"{{{w}[{W - 1 - d}:0], {d}'b0}}"

    rows = []
    for j in range(n):
        V.append(f"  wire [{W - 1}:0] r{j} = {vshl('A', j)} & {{{W}{{b{j}}}}};")
        L.append(f"    let r{j} : BitVec {W} := (A <<< {j}) &&& (BitVec.ofBool b{j}).signExtend {W}")
        rows.append(f"r{j}")
    level, k = 0, 0
    while len(rows) > 2:
        level += 1
        V.append(f"  // Wallace level {level}: 3:2 carry-save compressors on words")
        nxt = []
        for t in range(0, len(rows) - len(rows) % 3, 3):
            x, y, z = rows[t:t + 3]
            V.append(f"  wire [{W - 1}:0] s{k} = {x} ^ {y} ^ {z};")
            V.append(f"  wire [{W - 1}:0] m{k} = ({x} & {y}) | ({x} & {z}) | ({y} & {z});")
            V.append(f"  wire [{W - 1}:0] c{k} = {vshl(f'm{k}', 1)};")
            L.append(f"    let s{k} : BitVec {W} := {x} ^^^ {y} ^^^ {z}")
            L.append(f"    let m{k} : BitVec {W} := ({x} &&& {y}) ||| ({x} &&& {z}) ||| ({y} &&& {z})")
            L.append(f"    let c{k} : BitVec {W} := m{k} <<< 1")
            nxt += [f"s{k}", f"c{k}"]
            k += 1
        nxt += rows[len(rows) - len(rows) % 3:]
        rows = nxt
    x, y = rows
    V.append(f"  // final adder: Kogge-Stone parallel prefix on {W}-bit words")
    V.append(f"  wire [{W - 1}:0] G0 = {x} & {y};")
    V.append(f"  wire [{W - 1}:0] T0 = {x} ^ {y};")
    L.append(f"    let G0 : BitVec {W} := {x} &&& {y}")
    L.append(f"    let T0 : BitVec {W} := {x} ^^^ {y}")
    levels = (W - 1).bit_length()
    for l in range(levels):
        d = 1 << l
        V.append(f"  wire [{W - 1}:0] G{l + 1} = G{l} | (T{l} & {vshl(f'G{l}', d)});")
        L.append(f"    let G{l + 1} : BitVec {W} := G{l} ||| (T{l} &&& (G{l} <<< {d}))")
        if l + 1 < levels:
            V.append(f"  wire [{W - 1}:0] T{l + 1} = T{l} & {vshl(f'T{l}', d)};")
            L.append(f"    let T{l + 1} : BitVec {W} := T{l} &&& (T{l} <<< {d})")
    V.append(f"  wire [{W - 1}:0] P = T0 ^ {vshl(f'G{levels}', 1)};")
    L.append(f"    let P : BitVec {W} := T0 ^^^ (G{levels} <<< 1)")
    return V, L


def array(n):
    """Bit-level array multiplier with the layout's structure. Returns (net, assigns)."""
    net = Net()
    for j in range(n):
        for i in range(n):
            net.add(f"pp{i}_{j}", "and", [f"a{i}", f"b{j}"], "partial products pp<i>_<j> = a<i> & b<j>"
                    if (i, j) == (0, 0) else None)
    S, cout = {}, None
    for j in range(1, n):
        c = "0"
        for i in range(n):
            a = f"pp{i}_{j}"
            if j == 1:
                b = f"pp{i + 1}_0" if i < n - 1 else "0"
            else:
                b = S[(i + 1, j - 1)] if i < n - 1 else cout
            note = f"row {j}: tile i adds a = pp<i>_{j}, b = " + (
                "pp<i+1>_0" if j == 1 else f"sum of tile (i+1, {j - 1}) (top tile: carry out of row {j - 1})") \
                + "; x = a ^ b, s = x ^ c, cout = x ? c : a" if i == 0 else None
            x = net.add(f"x{i}_{j}", "xor", [a, b] if b != "0" else [a], note)
            S[(i, j)] = net.add(f"s{i}_{j}", "xor", [x, c] if c != "0" else [x])
            if c == "0":
                # cout = x ? 0 : a = ~x & a
                nx = net.add(f"nx{i}_{j}", "not", [x])
                c = net.add(f"k{i}_{j}", "and", [nx, a])
            else:
                nx = net.add(f"nx{i}_{j}", "not", [x])
                c = net.sop(f"k{i}_{j}", [[x, c], [nx, a]])
        cout = c
    assigns = [("p0", "pp0_0")] + [(f"p{j}", S[(0, j)]) for j in range(1, n)] + \
              [(f"p{n - 1 + k}", S[(k, n - 1)]) for k in range(1, n)] + [(f"p{2 * n - 1}", cout)]
    return net, assigns


def mul_spec(n, kind):
    ins, outs = mul_ports(n)
    mod = f"mul{n}_{kind}"
    if kind == "array":
        net, assigns = array(n)
        what = (f"{n}x{n} array multiplier with the structure of the gen_mul.py layout (rows of ripple "
                "full adders in the tile's gate form), explicit gates")
        hdr = [f"generated by tools/gen_hard.py: {what}.",
               f"Same function and ports as mul{n} ({{p}} = a * b); same architecture as the layout (control)."]
        v = verilog(mod, ins, outs, net, assigns, hdr)
        le = lean(mod, ins, outs, net, assigns, f"`p = a * b` as a {what} (tools/gen_hard.py; mirrors "
                  f"`circuits/{mod}/spec.v`).")
        return v, le
    W = 2 * n
    V, L = wallace(n)
    what = (f"{n}x{n} Wallace-tree multiplier: word-level 3:2 carry-save compressors, Kogge-Stone final adder, "
            "no * and no +")
    s = f"// generated by tools/gen_hard.py: {what}.\n"
    s += f"// Same function and ports as mul{n} ({{p}} = a * b), different architecture from the array layout.\n"
    s += f"module {mod}({', '.join([f'input {p}' for p in ins] + [f'output {o}' for o in outs])});\n"
    s += "\n".join(V) + "\n"
    s += f"  assign {{{', '.join(f'p{k}' for k in reversed(range(W)))}}} = P;\nendmodule\n"
    si, so = sorted(ins), sorted(outs)
    le = [f"/-- `p = a * b` as a {what} (tools/gen_hard.py; mirrors `circuits/{mod}/spec.v`). -/",
          f"def {mod} : Spec where", f"  name := \"{mod}\"", f"  inputs := {lean_list(si)}",
          f"  outputs := {lean_list(so)}", "  eval x :="]
    le += [f"    let {p} := x {k}" for k, p in enumerate(si)]
    le += L
    le.append("    [" + ", ".join(f"P.getLsbD {o[1:]}" for o in so) + "]")
    return s, "\n".join(le) + "\n"


def mul_arith_lean(n):
    """Lean `Arith` spec of mul<n> (`{p} = a * b`), in the style of Specs.mul3A."""
    ins, outs = mul_ports(n)
    si, so = sorted(ins), sorted(outs)
    return (f"/-- `p = a * b`, {n}-bit words, {2 * n}-bit product. -/\n"
            f"@[rs_simp] def mul{n}A : Arith where\n  name := \"mul{n}\"\n  inputs := {lean_list(si)}\n"
            f"  outputs := {lean_list(so)}\n  op := .mul\n  n := {n}\n"
            f"  aPos := [{', '.join(str(si.index(f'a{i}')) for i in range(n))}]\n"
            f"  bPos := [{', '.join(str(si.index(f'b{i}')) for i in range(n))}]\n"
            f"  outBits := [{', '.join(o[1:] for o in so)}]\n\n"
            f"def mul{n} : Spec := mul{n}A.toSpec\ntheorem mul{n}A_ports : mul{n}A.portsOK = true := by decide\n")


# ----------------------------------------------------------------------------- driver

def all_specs():
    """[(circuit dir name, verilog text, lean text)] for every spec of this file."""
    out = []
    for n in ADD_N:
        for kind in ("cla", "ks"):
            v, le = add_spec(n, kind)
            out.append((f"add{n}_{kind}", v, le))
    for n in MUL_N:
        for kind in ("wallace", "array"):
            v, le = mul_spec(n, kind)
            out.append((f"mul{n}_{kind}", v, le))
    return out


def main():
    args = sys.argv[1:]
    base = os.path.join(ROOT, "circuits")
    if args[:1] == ["--dir"]:
        base, args = args[1], args[2:]
    what = args[0] if args else "specs"
    if what == "specs":
        import gen_mul
        for n in MUL_N:
            p = os.path.join(base, f"mul{n}", "spec.v")
            if not os.path.exists(p):
                write(p, gen_mul.spec(n))
                print("wrote", os.path.relpath(p, ROOT))
        for name, v, _ in all_specs():
            p = os.path.join(base, name, "spec.v")
            if not os.path.exists(p):
                write(p, v)
                print("wrote", os.path.relpath(p, ROOT))
    elif what == "lean":
        print(LEAN_HEADER)
        mods = []
        for n in LEAN_MUL_N:
            if n > 3:
                print(mul_arith_lean(n))
                mods.append(f"mul{n}")
        for name, _, le in all_specs():
            if name.startswith("mul") and int(name[3:].split("_")[0]) not in LEAN_MUL_N:
                continue
            print(le)
            mods.append(name)
        print("/-- The specs of tools/gen_hard.py (hard miters); `Tools/SpecTableHard.lean` prints them. -/")
        print("def hard : List Spec :=\n  " + lean_list_ids(mods) + "\n")
        print("/-! Locality, needed by the kernel-only route of layouts with at most 8 inputs. -/\n")
        for m in mods:
            ins = 2 * int(m[3:].split("_")[0]) + (1 if m.startswith("add") else 0)
            if ins <= 8:
                print(f"theorem {m}_local : {m}.Local := by spec_local {m}")
        print("\nend Specs\nend Redstone")
    elif what == "layouts":
        layouts(base)
    elif what == "check":
        sys.exit(check(base, only=set(args[1:]) or None))
    else:
        raise SystemExit(__doc__)


def reference(module, n, kind):
    """Reference module with the ports of `module` written with + or * (the add<N>/mul<N> expression)."""
    if kind == "add":
        ins, outs = adder_ports(n)
        cat = lambda p: "{" + ", ".join(f"{p}{i}" for i in reversed(range(n))) + "}"
        body = f"  assign {{cout, {', '.join(f's{i}' for i in reversed(range(n)))}}} = {cat('a')} + {cat('b')} + cin;\n"
    else:
        ins, outs = mul_ports(n)
        cat = lambda p, k: "{" + ", ".join(f"{p}{i}" for i in reversed(range(k))) + "}"
        body = f"  assign {cat('p', 2 * n)} = {cat('a', n)} * {cat('b', n)};\n"
    return (f"module {module}_ref({', '.join([f'input {p}' for p in ins] + [f'output {o}' for o in outs])});\n"
            + body + "endmodule\n"), ins, outs


def check(base, icarus_max=16, only=None):
    """Every spec of this file against its reference (+ or *), exhaustively: Icarus simulation of all 2^n
    vectors up to `icarus_max` inputs; above that, bit-parallel simulation (tools/baselines.py BitSim, 64
    vectors per machine word) of all 2^n vectors of the miter spec-vs-reference that the funnel's own AIGER
    script builds (tools/verify.py miter_text, AIGER_SCRIPT), whose output must be 0 everywhere.
    Returns the number of failures."""
    import subprocess
    import tempfile
    bad = 0
    work = tempfile.mkdtemp(prefix="genhard_")
    names = [(f"add{n}_{k}", n, "add") for n in ADD_N for k in ("cla", "ks")] + \
            [(f"mul{n}_{k}", n, "mul") for n in MUL_N for k in ("wallace", "array")] + \
            [(f"mul{n}", n, "mul") for n in MUL_N]
    for mod, n, kind in names:
        if only and mod not in only:
            continue
        spec = os.path.join(base, mod, "spec.v")
        ref, ins, outs = reference(mod, n, kind)
        rp = os.path.join(work, f"{mod}_ref.v")
        open(rp, "w").write(ref)
        if len(ins) <= icarus_max:
            tb = os.path.join(work, f"tb_{mod}.v")
            conn = lambda sfx: ", ".join([f".{p}(v[{k}])" for k, p in enumerate(ins)] +
                                         [f".{o}(o{sfx}[{k}])" for k, o in enumerate(outs)])
            open(tb, "w").write(
                f"module tb; reg [{len(ins) - 1}:0] v; wire [{len(outs) - 1}:0] o1, o2; integer i, bad;\n"
                f"  {mod} dut({conn('1')});\n  {mod}_ref gold({conn('2')});\n"
                f"  initial begin bad = 0; for (i = 0; i < {1 << len(ins)}; i = i + 1) begin v = i; #1\n"
                f"    if (o1 !== o2) bad = bad + 1; end $display(\"MISMATCHES %0d\", bad); end\nendmodule\n")
            exe = os.path.join(work, f"sim_{mod}")
            r = subprocess.run(["iverilog", "-g2012", "-o", exe, tb, spec, rp], capture_output=True, text=True)
            out = subprocess.run(["vvp", "-n", exe], capture_output=True, text=True).stdout if not r.returncode else r.stderr
            ok = "MISMATCHES 0" in out
            how = f"exhaustive Icarus, {1 << len(ins)} vectors"
        else:
            import baselines   # numpy
            import hardmiters
            import verify
            w = os.path.join(work, mod)
            os.makedirs(w)
            open(os.path.join(w, "input_spec.v"), "w").write(open(spec).read())
            open(os.path.join(w, "impl.v"), "w").write(ref.replace(f"module {mod}_ref(", "module rs_impl("))
            open(os.path.join(w, "miter.v"), "w").write(verify.miter_text(mod, ins, outs))
            open(os.path.join(w, "aiger.ys"), "w").write(verify.AIGER_SCRIPT)
            open(os.path.join(w, "divzero_map.v"), "w").write(verify.DIVZERO_MAP)
            subprocess.run(["yosys", "-q", "-l", "aiger.log", "aiger.ys"], cwd=w, capture_output=True)
            hardmiters.to_binary_aiger(os.path.join(w, "miter.aag"), os.path.join(w, "miter.aig"))
            sim = baselines.BitSim(os.path.join(w, "miter.aig"))
            first, count, seen = sim.run(stop_first=True)
            ok = first is None and seen == 1 << sim.I and sim.I == len(ins)
            how = f"exhaustive bit-parallel simulation of the miter AIG, {seen} vectors"
        bad += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {mod:14s} {len(ins):2d} inputs  {how}", flush=True)
    return bad


LEAN_HEADER = """
/-! ## Hard-miter specs (appended; generated by `tools/gen_hard.py lean`)

Specs whose architecture differs from the layouts they are checked against (carry-lookahead and
Kogge-Stone adders against the ripple layouts, Wallace-tree multipliers against the array layouts),
the `*` specs mul4..mul8 in the `Arith` form of `mul3`, and the array-structured control specs. Each
non-`Arith` definition mirrors its `circuits/<name>/spec.v` wire by wire (one `let` per Verilog wire,
same operators), so that `bv_decide` faces the same architecture as the Yosys path.
`tools/check_lean_specs.py` compares them with the Verilog (exhaustive up to 16 inputs, sampled above).
-/

namespace Redstone
namespace Specs
"""


def lean_list_ids(xs, width=96):
    out, line = [], "["
    for k, x in enumerate(xs):
        tok = x + (", " if k + 1 < len(xs) else "]")
        if len(line) + len(tok) > width:
            out.append(line.rstrip())
            line = "    "
        line += tok
    out.append(line)
    return "\n".join(out)


ADD_MUTANTS = ("no_carry_repeater", "no_side_repeater", "xor_compare_mode")


def layouts(base):
    """add<N>_cla/_ks: the ripple layout of add<N> byte for byte (tools/gen_adder.py) and three of its
    mutants; mul<N>_wallace/_array: the mul<N> array layout of tools/gen_mul.py and its mutants."""
    import gen_adder
    for n in ADD_N:
        seed = gen_adder.render(
            f"add{n}_ripple", gen_adder.layout(n),
            f"generated by tools/gen_adder.py: {n}-bit ripple-carry adder, {n} abutting 13x15 full-adder tiles "
            f"(comparator XORs, carry mux, one carry repeater per tile)")
        ref = os.path.join(ROOT, "circuits", f"add{n}", "seed.rsl")
        assert seed == open(ref).read(), f"gen_adder no longer reproduces {ref}"
        k = n // 2
        for kind in ("cla", "ks"):
            d = os.path.join(base, f"add{n}_{kind}")
            write(os.path.join(d, "seed.rsl"), seed)
            for name in ADD_MUTANTS:
                note = gen_adder.MUTATIONS[name][3]
                write(os.path.join(d, "mutants", f"{name}_{k}.rsl"), gen_adder.render(
                    f"add{n}_{name}_{k}", gen_adder.layout(n, (k, name)), f"MUTANT (tile {k}): {note}"))
    import gen_mul
    for n in MUL_N:     # only where circuits/mul<n> has its layout (tools/gen_mul.py n): the specs share it
        if not gen_mul.has_layout(n) or not os.path.exists(os.path.join(base, f"mul{n}", "seed.rsl")):
            continue
        seed, mutants = gen_mul.files(n)
        assert seed == open(os.path.join(base, f"mul{n}", "seed.rsl")).read(), f"mul{n}: gen_mul.py changed"
        for kind in ("wallace", "array"):
            d = os.path.join(base, f"mul{n}_{kind}")
            write(os.path.join(d, "seed.rsl"), seed)
            for name, text in mutants.items():
                write(os.path.join(d, "mutants", f"{name}.rsl"), text)


if __name__ == "__main__":
    main()
