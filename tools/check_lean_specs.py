#!/usr/bin/env python3
"""Cross-check the Lean specs (lean/Redstone/Specs.lean) against the frozen Verilog specs.

  check_lean_specs.py [--random N] [--exhaustive-max 18]

For every circuits/*/spec.v whose module has a Lean spec (`Specs.all`; others are listed as skipped):
  1. ports: the Verilog ports (read by Yosys, as tools/verify.py does) sorted by name as strings
     must equal the Lean spec's `inputs` / `outputs` lists;
  2. values: the Lean spec (evaluated by `lake env lean --run lean/Tools/SpecTable.lean`) and the
     Verilog module (simulated by Icarus through tools/verify.py's `simulate`) must agree
       - on every input vector when the spec has <= 18 inputs (exhaustive), otherwise
       - on a sample: all-0, all-1, every one-hot and every one-cold vector, plus N random
         vectors (Python random, seed 1). For those wide specs (or17/or24/or32/and24/and32) the
         sample is backed by a structural check: the Verilog is a single `assign y = a | b | ...`
         (or `&`) that uses every input exactly once, and the Lean spec is `anyN n` / `allN n`
         over all n positions (`Specs.anyN_iff`, `Specs.allN_iff`, `Specs.wide_ports`).
         For the wide arithmetic specs (add8/add12/add15, eq12/eq16) the Verilog must be exactly
         `{cout, s..} = {a..} + {b..} + cin`, `eq = ({a..} == {b..})` or `{p..} = {a..} * {b..}`
         over the named bits, the Lean spec is the same BitVec expression (`Specs.Arith`) whose
         position lists are tied to the port names by `Arith.portsOK` (proved by `decide`), and
         the sample adds word-level vectors: random operands, a = b, a = b but one bit, carry chains.
  3. hard-miter specs (`Specs.hard`, tools/gen_hard.py: add<N>_cla/_ks, mul<N>_wallace/_array, mul4..mul8):
     their truth tables come from lean/Tools/SpecTableHard.lean. The generated ones must also be
     mirrors: spec.v byte-identical to what tools/gen_hard.py writes today, and the Lean definition
     it prints present verbatim in Specs.lean, so both come from one netlist. Above 18 inputs
     (add12/15 _cla/_ks) the values are sampled as for the wide adders (random operands, carry
     chains, one-hot/one-cold); tools/gen_hard.py check proves the Verilog equal to `a + b + cin`.
Exit status 0 iff every spec agrees.
"""
import argparse
import glob
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEAN = os.path.join(ROOT, "lean")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from verify import simulate, spec_ports  # noqa: E402


def lean_table(spec, src, table="Tools/SpecTable.lean"):
    r = subprocess.run(["lake", "env", "lean", "--run", table, spec, src],
                       cwd=LEAN, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"Lean SpecTable {spec}: {(r.stdout + r.stderr).strip()[-300:]}")
    lines = r.stdout.splitlines()
    ports = next(l for l in lines if l.startswith("PORTS "))
    ins, outs = ports[len("PORTS "):].split(" -> ")
    table = {}
    for l in lines:
        xs = l.split()
        if xs and xs[0].isdigit():
            table[int(xs[0])] = [int(b) for b in xs[1:]]
    return ins.split(), outs.split(), table


def structural(spec_v, ins):
    """Recognise the two shapes of wide spec.v used in the benchmark.
      gate: a single `assign <out> = i0 op i1 op ...;` (op | or &) using every input exactly once;
      word: a single `assign {..} = {a(n-1), ..., a0} OP {b(n-1), ..., b0} [+ cin];` (OP + or *)
            or `assign eq = ({a..} == {b..});`, with the result bits in order.
    Returns (kind, detail) or (None, why)."""
    body = re.sub(r"//.*", "", open(spec_v).read())
    m = re.findall(r"assign\s+([^=]+?)\s*=\s*([^;]*);", body)
    if len(m) != 1:
        return None, "not a single assign"
    lhs, rhs = m[0][0].strip(), m[0][1].strip()
    names = re.findall(r"[A-Za-z_]\w*", rhs)
    ops = set(re.findall(r"[|&^~!+\-*?:<>]|==", rhs))
    if re.fullmatch(r"\w+", lhs) and ops in ({"|"}, {"&"}):
        if sorted(names) != sorted(ins) or len(names) != len(set(names)):
            return None, "operands are not exactly the inputs, once each"
        return ("or" if ops == {"|"} else "and"), "ok"
    na = sum(1 for i in ins if re.fullmatch(r"a\d+", i))
    word = lambda p, k: "{" + ", ".join(f"{p}{i}" for i in reversed(range(k))) + "}"
    flat = lambda s: re.sub(r"\s+", " ", s.replace("(", "").replace(")", "")).strip()
    rhs_f = flat(rhs)
    if rhs_f == f"{word('a', na)} + {word('b', na)} + cin" and flat(lhs) == "{cout, " + word("s", na)[1:]:
        return f"add{na}", "ok"
    if rhs_f == f"{word('a', na)} == {word('b', na)}" and lhs == "eq":
        return f"eq{na}", "ok"
    if rhs_f == f"{word('a', na)} * {word('b', na)}" and flat(lhs) == word("p", 2 * na):
        return f"mul{na}", "ok"
    return None, f"unrecognised assign {lhs} = {rhs[:60]}"


def word_vectors(kind, ins, rnd, count):
    """Vectors chosen on the words a, b (and cin): random operands, a == b, a == b but one bit,
    and full carry chains; mapped to input positions by name."""
    na = sum(1 for i in ins if re.fullmatch(r"a\d+", i))
    full = (1 << na) - 1

    def vec(a, b, cin=0):
        bits = {f"a{i}": a >> i & 1 for i in range(na)} | {f"b{i}": b >> i & 1 for i in range(na)}
        bits["cin"] = cin
        return sum(bits[p] << k for k, p in enumerate(ins))
    vs = {vec(full, 0, 1), vec(full, 1, 0), vec(full, full, 1), vec(0, 0, 0), vec(full, full, 0)}
    for _ in range(count):
        a, b = rnd.getrandbits(na), rnd.getrandbits(na)
        vs |= {vec(a, b, rnd.getrandbits(1)), vec(a, a), vec(a, a ^ (1 << rnd.randrange(na)))}
    return vs


def _gen_hard():
    import gen_hard
    return gen_hard


HARD_GENERATED = {name for name, _, _ in _gen_hard().all_specs()}


def hard_mirror(top, spec_v):
    """A tools/gen_hard.py spec: spec.v is exactly what the generator writes, and the Lean definition it
    prints is in Specs.lean verbatim -> (word kind for sampling, "ok") or (None, why)."""
    g = _gen_hard()
    texts = {name: (v, le) for name, v, le in g.all_specs()}
    if top not in texts:
        return None, "not generated by tools/gen_hard.py"
    v, le = texts[top]
    if open(spec_v).read() != v:
        return None, "spec.v differs from tools/gen_hard.py's output"
    if le not in open(os.path.join(LEAN, "Redstone", "Specs.lean")).read():
        return None, "Lean definition differs from tools/gen_hard.py's output"
    n = int(re.match(r"(?:add|mul)(\d+)", top).group(1))
    return (f"add{n}" if top.startswith("add") else f"mul{n}"), "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--random", type=int, default=4096)
    ap.add_argument("--exhaustive-max", type=int, default=18)
    ap.add_argument("--json")
    a = ap.parse_args()
    r = subprocess.run(["lake", "build", "Redstone"], cwd=LEAN, capture_output=True, text=True)
    if r.returncode:
        sys.exit("lake build Redstone failed")
    r = subprocess.run(["lake", "env", "lean", "--run", "Tools/SpecTable.lean"], cwd=LEAN,
                       capture_output=True, text=True)
    known = next(l for l in r.stdout.splitlines() if l.startswith("SPECS ")).split()[1:]
    r = subprocess.run(["lake", "env", "lean", "--run", "Tools/SpecTableHard.lean"], cwd=LEAN,
                       capture_output=True, text=True)
    hard = next(l for l in r.stdout.splitlines() if l.startswith("SPECS ")).split()[1:]
    known += hard
    work = tempfile.mkdtemp(prefix="leanspec_")
    rows, bad, skipped = [], 0, []
    try:
        for spec_v in sorted(glob.glob(os.path.join(ROOT, "circuits", "*", "spec.v"))):
            top = re.search(r"^\s*module\s+(\w+)", open(spec_v).read(), re.M).group(1)
            if top not in known:
                skipped.append(top)
                continue
            ports, seq = spec_ports(spec_v, top, work)
            vins = sorted(p for p, (d, _) in ports.items() if d == "input")
            vouts = sorted(p for p, (d, _) in ports.items() if d == "output")
            n = len(vins)
            row = {"spec": top, "inputs": n, "outputs": len(vouts)}
            if n <= a.exhaustive_max:
                src, vectors, row["method"] = "all", list(range(2 ** n)), "exhaustive"
            else:
                full = (1 << n) - 1
                rnd = random.Random(1)
                kind, why = structural(spec_v, vins)
                if top in hard and kind is None:
                    kind, why = hard_mirror(top, spec_v)
                vs = {0, full} | {1 << k for k in range(n)} | {full ^ (1 << k) for k in range(n)} \
                    | {rnd.getrandbits(n) for _ in range(a.random)}
                if kind and kind.startswith(("add", "eq", "mul")):
                    vs |= word_vectors(kind, vins, rnd, a.random // 2)
                vectors = sorted(vs)
                src = os.path.join(work, f"vec_{top}.txt")
                open(src, "w").write("\n".join(map(str, vectors)) + "\n")
                row["method"] = (f"gen_hard.py mirror ({kind}-word vectors)" if top in HARD_GENERATED and kind
                                 else f"structural ({kind or why})") + f" + {len(vectors)} sampled vectors"
                row["structural"] = kind
                if kind is None:
                    row["error"] = f"structural check failed: {why}"
            lins, louts, ltab = lean_table(top, src, "Tools/SpecTableHard.lean" if top in hard else
                                           "Tools/SpecTable.lean")
            problems = []
            if top in hard and top in HARD_GENERATED:
                ok_m, why_m = hard_mirror(top, spec_v)
                row["mirror"] = ok_m is not None
                if ok_m is None:
                    problems.append(f"not a gen_hard.py mirror: {why_m}")
            if lins != vins or louts != vouts:
                problems.append(f"ports: Lean {lins}->{louts} vs Verilog (sorted) {vins}->{vouts}")
            if seq:
                problems.append(seq)
            if not problems:
                vtab = simulate([spec_v], top, lins, louts, work, vectors)
                diff = [v for v in vectors if [vtab[v][o] for o in louts] != ltab.get(v)]
                row["vectors"] = len(vectors)
                if diff:
                    problems.append(f"{len(diff)} vectors differ, e.g. {diff[0]}: Verilog "
                                    f"{vtab[diff[0]]} Lean {dict(zip(louts, ltab.get(diff[0], [])))}")
            if "error" in row:
                problems.append(row["error"])
            row["ok"] = not problems
            row["problems"] = problems
            bad += bool(problems)
            rows.append(row)
            print(f"{'OK  ' if not problems else 'FAIL'} {top:11s} {n:2d} in {len(vouts)} out  {row['method']}"
                  + ("".join("\n     " + p for p in problems)))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(f"\n{len(rows) - bad}/{len(rows)} Lean specs agree with spec.v"
          + (f"; no Lean spec (not checked): {' '.join(skipped)}" if skipped else ""))
    if a.json:
        json.dump(rows, open(a.json, "w"), indent=2)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
