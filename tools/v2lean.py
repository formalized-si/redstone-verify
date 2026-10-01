#!/usr/bin/env python3
"""Verilog spec -> Lean `Spec`, mechanically (trusted; meant to be read in full).

  v2lean.py spec.v --top T [-o spec.lean] [--ns V2L.«T»] [--no-header] [--work DIR]

The spec is elaborated by Yosys with the script of the certify stage of tools/verify.py, applied to
the spec alone (read_verilog -sv, hierarchy -check, proc -noopt, flatten, the divide-by-zero rule,
setundef, techmap, aigmap, check -assert, write_aiger): the same reading of Verilog that the
LRAT certificate rests on, and no optimisation pass. The resulting AND-inverter graph becomes

  namespace <ns>
  @[rs_simp] def f (x0 x1 … : Bool) : List Bool := let v3 := x0 && !x1; … ; [out0, out1, …]
  @[rs_simp] def spec : Spec := { name, inputs, outputs, eval := fun x => f (x 0) (x 1) … }
  theorem spec_local : spec.Local      -- only if the spec has no undefined values

Conventions (those of lean/Redstone/Specs.lean and `rsv graph`): `inputs`/`outputs` are the
port names sorted as strings, input k is `x k`, `eval` lists the outputs in that order. Undefined
values (x constants, undriven nets, out-of-range selects, x / 0) become AIG inputs without a port
name (setundef -anyseq); they are read from `x (n + j)` beyond the n ports, so a statement
"for all x" quantifies over them as well: an x is never a don't-care, exactly as in the
certificate. Every port must be 1 bit wide.

The AIGER reader accepts only what Yosys writes for a combinational module: `aag M I 0 O A`,
inputs 2, 4, …, 2I, AND gate k defining 2(I+1+k) from smaller literals (so the graph is acyclic
and the let-chain is in dependency order), symbols i<k>/o<k>. Anything else is an error.
Exit codes: 0 ok, 1 usage, 2 Yosys rejects the spec, 3 unsupported AIG/ports.
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from verify import DIVZERO_MAP, FATAL_WARNINGS  # noqa: E402  (the certify stage's rule and warnings)

SCRIPT = """read_verilog -sv spec.v
hierarchy -check -top {top}
proc -noopt
flatten
techmap -map divzero_map.v
chtype -map $__rsv_div $div
chtype -map $__rsv_mod $mod
chtype -map $__rsv_divfloor $divfloor
chtype -map $__rsv_modfloor $modfloor
setundef -undriven -anyseq
techmap
setundef -anyseq
aigmap
check -assert
write_aiger -ascii -symbols spec.aag
"""
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def die(code, msg):
    print(msg, file=sys.stderr)
    sys.exit(code)


def elaborate(spec_path, top, work):
    """Run Yosys on a copy of the spec in `work`; return the text of spec.aag."""
    with open(spec_path, "rb") as f:
        data = f.read()
    open(os.path.join(work, "spec.v"), "wb").write(data)
    open(os.path.join(work, "divzero_map.v"), "w").write(DIVZERO_MAP)
    open(os.path.join(work, "v2lean.ys"), "w").write(SCRIPT.format(top=top))
    aag = os.path.join(work, "spec.aag")
    if os.path.exists(aag):
        os.remove(aag)
    r = subprocess.run(["yosys", "-q", "-e", FATAL_WARNINGS, "-l", "v2lean.log", "v2lean.ys"],
                       cwd=work, capture_output=True, text=True)
    if r.returncode or not os.path.exists(aag):
        log = open(os.path.join(work, "v2lean.log")).read() if os.path.exists(os.path.join(work, "v2lean.log")) else ""
        err = next((l.strip() for l in (log + r.stderr).splitlines() if "ERROR" in l), f"yosys rc={r.returncode}")
        die(2, "yosys: " + err)
    return open(aag, encoding="ascii").read(), hashlib.sha256(data).hexdigest()


def parse(text):
    """Canonical combinational ASCII AIGER -> (I, outs, ands, in_names, out_names)."""
    if "\r" in text:
        die(3, "AIGER: CR characters")
    lines = text.split("\n")
    h = lines[0].split()
    if len(h) != 6 or h[0] != "aag" or not all(t.isdigit() for t in h[1:]):
        die(3, f"AIGER: bad header {lines[0]!r}")
    M, I, L, O, A = map(int, h[1:])
    if L != 0 or M != I + A:
        die(3, f"AIGER: need L = 0 and M = I + A, got {lines[0]!r}")
    body = lines[1:1 + I + O + A]
    if len(body) != I + O + A:
        die(3, "AIGER: truncated")
    for k in range(I):
        if body[k].split() != [str(2 * (k + 1))]:
            die(3, f"AIGER: input {k} is {body[k]!r}, expected {2 * (k + 1)}")
    outs = []
    for k in range(O):
        t = body[I + k].split()
        if len(t) != 1 or not t[0].isdigit() or int(t[0]) > 2 * M + 1:
            die(3, f"AIGER: bad output line {body[I + k]!r}")
        outs.append(int(t[0]))
    ands = []
    for k in range(A):
        t = body[I + O + k].split()
        lhs = 2 * (I + 1 + k)
        if len(t) != 3 or not all(x.isdigit() for x in t) or int(t[0]) != lhs \
                or not (int(t[1]) < lhs and int(t[2]) < lhs):
            die(3, f"AIGER: AND gate {k} is {body[I + O + k]!r}, expected lhs {lhs} over smaller literals")
        ands.append((lhs, int(t[1]), int(t[2])))
    in_names, out_names = {}, {}
    for line in lines[1 + I + O + A:]:
        if line == "c":
            break
        m = re.fullmatch(r"([io])(\d+) (\S+)", line)
        if not m:
            if line:
                die(3, f"AIGER: unexpected symbol line {line!r}")
            continue
        k, name = int(m.group(2)), m.group(3)
        if not NAME.fullmatch(name):
            die(3, f"port {name!r} is not a 1-bit port with a plain name")
        table, bound = (in_names, I) if m.group(1) == "i" else (out_names, O)
        if k >= bound or k in table:
            die(3, f"AIGER: bad symbol {line!r}")
        table[k] = name
    if len(out_names) != O or len(set(out_names.values())) != O or len(set(in_names.values())) != len(in_names):
        die(3, "AIGER: every output needs one distinct name, input names must be distinct")
    return I, outs, ands, in_names, out_names


def lean(ns, top, src, sha, I, outs, ands, in_names, out_names):
    ports = sorted(in_names.values())
    free = [k for k in range(I) if k not in in_names]
    # AIGER input k (variable k + 1) -> function argument x<pos>: ports by sorted name, then free inputs
    pos = {k: ports.index(n) for k, n in in_names.items()}
    pos.update({k: len(ports) + j for j, k in enumerate(free)})
    lit = lambda l: ("true" if l == 1 else "false") if l < 2 else ("!" if l & 1 else "") + f"v{l // 2}"
    order = sorted(range(len(outs)), key=lambda k: out_names[k])
    nargs = I
    L = [f"-- generated by tools/v2lean.py from {src} (module {top}) -- do not edit",
         f"-- spec sha256 {sha}; AIG: {len(ports)} port inputs, {len(free)} free inputs, {len(ands)} AND gates",
         "-- long let-chains (large specs need more than the default 512)",
         "set_option maxRecDepth 100000", "set_option maxHeartbeats 4000000", "",
         f"namespace {ns}", "",
         f"/-- `{top}` as Yosys elaborates it (AND-inverter graph; `x{len(ports)}` … are undefined values). -/",
         "@[rs_simp] def f " + (" ".join(f"(x{j} : Bool)" for j in range(nargs)) if nargs else "") + " : List Bool :="]
    for k in range(I):
        L.append(f"  let v{k + 1} := x{pos[k]}" + (f"  -- {in_names[k]}" if k in in_names else "  -- undefined value"))
    for lhs, a, b in ands:
        L.append(f"  let v{lhs // 2} := {lit(a)} && {lit(b)}")
    L.append("  [" + ", ".join(lit(outs[k]) for k in order) + "]")
    q = lambda xs: "[" + ", ".join(f'"{x}"' for x in xs) + "]"
    L += ["", "@[rs_simp] def spec : Spec where",
          f'  name := "{top}"',
          f"  inputs := {q(ports)}",
          f"  outputs := {q(out_names[k] for k in order)}",
          "  eval x := f" + "".join(f" (x {j})" for j in range(nargs))]
    if not free:
        L += ["", "theorem spec_local : spec.Local := by",
              "  intro x y h",
              "  show f" + "".join(f" (x {j})" for j in range(nargs)) + " = f" + "".join(f" (y {j})" for j in range(nargs))]
        if nargs:
            L.append("  rw [" + ", ".join(f"h {j} (by decide)" for j in range(nargs)) + "]")
    L += ["", f"end {ns}", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--top", required=True)
    ap.add_argument("--ns", help="Lean namespace (default V2L.«<top>»)")
    ap.add_argument("-o", "--out")
    ap.add_argument("--no-header", action="store_true", help="omit the import/open lines (to embed the output)")
    ap.add_argument("--work", help="directory for the Yosys files (default: a fresh temporary one)")
    ap.add_argument("--source", help="name of the spec for the header (default: the path given)")
    a = ap.parse_args()
    if not NAME.fullmatch(a.top):
        die(1, f"bad --top {a.top!r}")
    ns = a.ns or f"V2L.«{a.top}»"
    if not re.fullmatch(r"(?:[A-Za-z_][A-Za-z0-9_]*|«[A-Za-z_][A-Za-z0-9_]*»)(\.(?:[A-Za-z_][A-Za-z0-9_]*|«[A-Za-z_][A-Za-z0-9_]*»))*", ns):
        die(1, f"bad --ns {ns!r}")
    work = a.work or tempfile.mkdtemp(prefix="v2lean_")
    os.makedirs(work, exist_ok=True)
    text, sha = elaborate(a.spec, a.top, work)
    I, outs, ands, in_names, out_names = parse(text)
    body = lean(ns, a.top, (a.source or a.spec).replace("\n", " "), sha, I, outs, ands, in_names, out_names)
    if not a.no_header:
        body = "import Redstone\nopen Redstone\n\n" + body
    if a.out:
        open(a.out, "w").write(body)
    else:
        sys.stdout.write(body)


if __name__ == "__main__":
    main()
