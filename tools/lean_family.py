#!/usr/bin/env python3
"""Lean generator families vs. the extracted graphs, and kernel-only certificates from the
parametric theorems.

  lean_family.py                 # compare + write/check lean/Families/*.lean (committed layouts)
  lean_family.py --extra 20      # also compare fresh gen_wide/gen_adder/gen_eq.py output for n = 1..20
  lean_family.py --no-lean-check # compare only

lean/Redstone/FamilyBus.lean, FamilyAdder.lean and FamilyEq.lean define, as Lean functions of n,
the graphs of tools/gen_wide.py (OR-n, AND-n buses), tools/gen_adder.py (n-bit ripple-carry adder)
and tools/gen_eq.py (n-bit equality comparator) and prove for every n that they implement OR /
AND / addition with carry / equality (kernel only). This script checks that those Lean functions
produce exactly the graphs `rsv graph` extracts:

 1. node for node against `rsv graph` (JSON; wire nodes dropped as in graph2lean.py): the same
    ids, kinds, lever indices, comparator modes, repeater delays, facing-diode flags and links
    (source, distance, side) in the same order; the same port lists and lamp ids. Committed
    layouts: or24, or32, and24, and32 (gen_wide.py), add4, add8, add12, add15 (gen_adder.py) and
    eq8, eq12, eq16 (gen_eq.py). With --extra N, also generator output for n = 1 … N written to a scratch
    directory (not committed; this is evidence that the Lean family is gen_*.py's family).
 2. for each committed layout, lean/Families/<circuit>__seed.lean proves
      `Implements Generated.<circuit>__seed.layout Specs.<spec>`
    from the family theorem: the kernel checks (`decide +kernel`) that the generated nodes and the
    certificate's transcription of `rsv graph` are the same set (both inclusions), that ports and
    lamp ids agree and that the lever numbering is a permutation. `#print axioms` must show no
    `bv_decide` / native axiom.

or17/seed.rsl is hand-drawn (a single row of levers), not gen_wide.py output, so it is not an
instance of the OR family; the check reports that rather than hiding it.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEAN = os.path.join(ROOT, "lean")
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
FAM_DIR = os.path.join(LEAN, "Families")

# (family, n, circuit, Lean spec, theorem that instantiates the family)
COMMITTED = [("or", 24, "or24", "or24"), ("or", 32, "or32", "or32"),
             ("and", 24, "and24", "and24"), ("and", 32, "and32", "and32"),
             ("add", 4, "add4", "add4"), ("add", 8, "add8", "add8"),
             ("add", 12, "add12", "add12"), ("add", 15, "add15", "add15"),
             ("eq", 8, "eq8", "eq8"), ("eq", 12, "eq12", "eq12"), ("eq", 16, "eq16", "eq16")]


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def transcribe(g):
    """rsv graph JSON -> the comparison form (what graph2lean.py writes into a Layout)."""
    ins, outs = g["inputs"], g["outputs"]
    nodes = {}
    lamps = {}
    for n in g["nodes"]:
        t = n["type"]
        if t == "wire":
            continue
        if t == "lever":
            kind = f"lever {ins.index(n['name'])}"
        elif t == "constant":
            kind = f"const {n['state']['output_strength']}"
        elif t == "comparator":
            kind = f"comparator {n['params']['mode']}"
        else:
            kind = t
        if t == "lamp":
            lamps[n["name"]] = n["id"]
        nodes[n["id"]] = {
            "kind": kind,
            "delay": n["params"]["delay"] if t == "repeater" else 1,
            "fdiode": bool(n["params"].get("facing_diode")) if t in ("repeater", "comparator") else False,
            "inputs": [[e["src"], e["ss"], e["side"]] for e in n["inputs"]],
        }
    return {"inputs": ins, "outputs": outs, "outIds": [lamps.get(o) for o in outs], "nodes": nodes}


def compare(lean, ext):
    """-> list of differences (empty = identical)."""
    diffs = []
    for k in ("inputs", "outputs", "outIds"):
        if lean[k] != ext[k]:
            diffs.append(f"{k}: lean {lean[k]} vs rsv {ext[k]}")
    ln = {m["id"]: {k: m[k] for k in ("kind", "delay", "fdiode", "inputs")} for m in lean["nodes"]}
    if len(ln) != len(lean["nodes"]):
        diffs.append("duplicate ids in the Lean layout")
    for i in sorted(set(ln) | set(ext["nodes"])):
        a, b = ln.get(i), ext["nodes"].get(i)
        if a != b:
            diffs.append(f"node {i}: lean {a} vs rsv {b}")
    return diffs


def gen_layout(fam, n, d):
    """Write gen_wide.py / gen_adder.py output for size n under d; return the seed.rsl path."""
    gen = {"or": "gen_wide.py", "and": "gen_wide.py", "add": "gen_adder.py", "eq": "gen_eq.py"}[fam]
    r = run([sys.executable, os.path.join(ROOT, "tools", gen), "--dir", d, str(n)])
    if not os.path.exists(os.path.join(d, f"{fam}{n}", "seed.rsl")):   # gen_eq.py 1 fails on a mutant, after seed.rsl
        raise SystemExit(f"generator failed for {fam}{n}: {r.stderr}")
    return os.path.join(d, f"{fam}{n}", "seed.rsl")


def lean_dump(reqs):
    r = run(["lake", "build", "Redstone.FamilyAdder", "Redstone.FamilyEq"], cwd=LEAN)
    if r.returncode:
        raise SystemExit("lake build failed:\n" + (r.stdout + r.stderr)[-2000:])
    args = [a for f, n in reqs for a in (f, str(n))]
    r = run(["lake", "env", "lean", "--run", "Tools/FamilyDump.lean"] + args, cwd=LEAN)
    if r.returncode:
        raise SystemExit("FamilyDump failed:\n" + (r.stdout + r.stderr)[-2000:])
    out = {}
    for line in r.stdout.splitlines():
        j = json.loads(line)
        out[(j["family"], j["n"])] = j["layout"]
    return out


INSTANCE = """-- generated by tools/lean_family.py -- do not edit
-- Kernel-only certificate for {circuit}/seed.rsl from the parametric theorem {thm}.
import Generated.{name}
import Redstone.{module}{v2l_import}
open Redstone Redstone.Family

set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace Families.{name}

/-- The Lean generator at n = {n} and the certificate's transcription of `rsv graph` have the
same nodes (ids, kinds, links in order), in both directions. -/
theorem same_nodes : (∀ m ∈ {gen}.nodes, m ∈ Generated.{name}.layout.nodes) ∧
    (∀ m ∈ Generated.{name}.layout.nodes, m ∈ {gen}.nodes) := by decide +kernel

theorem same_ports : Generated.{name}.layout.inputs = {gen}.inputs ∧
    Generated.{name}.layout.outputs = {gen}.outputs ∧
    Generated.{name}.layout.outIds = {gen}.outIds := by decide +kernel

/-- `Implements` for the committed layout, without `bv_decide`: from the family theorem. -/
theorem implements_family : Implements Generated.{name}.layout Specs.{spec} :=
{proof}

{v2l_thm}end Families.{name}

/-- info: 'Families.{name}.implements_family' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Families.{name}.implements_family
{v2l_axioms}"""

# OR/AND: the mechanical spec (tools/v2lean.py, lean/V2L) equals the hand-written one kernel-only
# (De Morgan + AC normalisation), so the certificate against the spec derived from spec.v is too.
V2L_THM = """/-- The same against the spec derived mechanically from `circuits/{circuit}/spec.v`
(tools/v2lean.py; `V2L.{spec}.eq_hand` is kernel-only for OR/AND). -/
theorem implements_v2l : Implements Generated.{name}.layout V2L.{spec}.spec :=
  have h := implements_family
  have e := V2L.{spec}.eq_hand
  ⟨h.1.trans e.1.symm, h.2.1.trans e.2.1.symm, h.2.2.1, h.2.2.2.1,
    fun x s hs => (h.2.2.2.2 x s hs).trans (e.2.2 x).symm⟩

"""
V2L_AXIOMS = """
/-- info: 'Families.{name}.implements_v2l' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms Families.{name}.implements_v2l
"""

PROOF_BUS = """  Implements.of_family ({ns}.implements {n} (portIdx {n}) (portNames "i" {n}) (portIdx_perm {n})
      (portNames_length "i" {n}))
    same_nodes.1 same_ports.2.2 rfl rfl (by decide +kernel) (topoCheck_sound (by decide +kernel))
    (fun _ => rfl)"""

PROOF_EQ = """  Implements.of_family (EqCmp.implements_layout {n} (by decide))
    same_nodes.1 same_ports.2.2 rfl rfl (by decide +kernel) (topoCheck_sound (by decide +kernel))
    (EqCmp.spec_eq_{spec})"""

PROOF_ADD = """  Implements.of_family (Adder.implements_layout {n} (by decide))
    same_nodes.1 same_ports.2.2 rfl rfl (by decide +kernel) (topoCheck_sound (by decide +kernel))
    (Adder.spec_eq_{spec})"""


def write_instance(fam, n, circuit, spec):
    name = f"{circuit}__seed"
    if fam == "add":
        gen, module, thm, proof = f"(Adder.layout {n})", "FamilyAdder", "Adder.implements", PROOF_ADD.format(n=n, spec=spec)
    elif fam == "eq":
        gen, module, thm, proof = f"(EqCmp.layout {n})", "FamilyEq", "EqCmp.implements", PROOF_EQ.format(n=n, spec=spec)
    else:
        ns = {"or": "OrBus", "and": "AndBus"}[fam]
        gen, module, thm, proof = f"({ns}.layout {n})", "FamilyBus", f"{ns}.implements", \
            PROOF_BUS.format(ns=ns, n=n)
    v2l = fam in ("or", "and")
    text = INSTANCE.format(circuit=circuit, name=name, module=module, n=n, gen=gen, spec=spec, thm=thm, proof=proof,
                           v2l_import=f"\nimport V2L.{spec}" if v2l else "",
                           v2l_thm=V2L_THM.format(circuit=circuit, name=name, spec=spec) if v2l else "",
                           v2l_axioms=V2L_AXIOMS.format(name=name) if v2l else "")
    os.makedirs(FAM_DIR, exist_ok=True)
    path = os.path.join(FAM_DIR, name + ".lean")
    open(path, "w").write(text)
    return name, path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra", type=int, default=0, help="also compare gen_*.py output for n = 1..EXTRA")
    ap.add_argument("--no-lean-check", action="store_true")
    ap.add_argument("--json", help="write the results here")
    a = ap.parse_args()

    jobs = [(f, n, os.path.join(ROOT, "circuits", c, "seed.rsl"), c) for f, n, c, _ in COMMITTED]
    tmp = tempfile.mkdtemp(prefix="leanfam_")
    for f in ("or", "and", "add", "eq"):
        for n in range(1, a.extra + 1):
            jobs.append((f, n, gen_layout(f, n, tmp), None))
    dumps = lean_dump(sorted({(f, n) for f, n, _, _ in jobs}))
    results, bad = [], 0
    for f, n, rsl, circuit in jobs:
        r = run([RSV, "graph", rsl])
        if r.returncode:
            raise SystemExit(f"rsv graph {rsl}: {r.stderr}")
        ext = transcribe(json.loads(r.stdout))
        diffs = compare(dumps[(f, n)], ext)
        links = sum(len(v["inputs"]) for v in ext["nodes"].values())
        tag = f"circuits/{circuit}/seed.rsl" if circuit else f"gen {f}{n} (scratch)"
        print(f"{'IDENTICAL' if not diffs else 'DIFFERENT':9s} {f:3s} n={n:<3d} {tag:32s} "
              f"{len(ext['nodes'])} nodes, {links} links")
        for d in diffs[:6]:
            print("          " + d)
        bad += bool(diffs)
        results.append({"family": f, "n": n, "layout": tag, "nodes": len(ext["nodes"]), "links": links,
                        "identical": not diffs, "diffs": diffs[:20]})
    # or17/seed.rsl is not gen_wide.py output: say so
    r = run([RSV, "graph", os.path.join(ROOT, "circuits", "or17", "seed.rsl")])
    d17 = compare(lean_dump([("or", 17)])[("or", 17)], transcribe(json.loads(r.stdout)))
    print(f"(circuits/or17/seed.rsl is hand-drawn, not gen_wide.py output: "
          f"{'identical?!' if not d17 else f'{len(d17)} differences, as expected'})")

    if not a.no_lean_check:
        names = []
        for f, n, c, spec in COMMITTED:
            # the certificate data must be the current transcription of `rsv graph`
            name = f"{c}__seed"
            rsl = os.path.join("circuits", c, "seed.rsl")
            gj = os.path.join(tmp, name + ".json")
            open(gj, "w").write(run([RSV, "graph", os.path.join(ROOT, rsl)]).stdout)
            fresh = os.path.join(tmp, name + ".lean")
            r = run([sys.executable, os.path.join(ROOT, "tools", "graph2lean.py"), gj, "--spec", spec,
                     "--name", name, "--source", rsl, "-o", fresh])
            committed = os.path.join(LEAN, "Generated", name + ".lean")
            if r.returncode or not os.path.exists(committed) or open(fresh).read() != open(committed).read():
                print(f"STALE     lean/Generated/{name}.lean is not graph2lean.py's transcription of {rsl}")
                bad += 1
                continue
            r = run(["lake", "build", f"Generated.{name}"] + ([f"V2L.{spec}"] if f in ("or", "and") else []), cwd=LEAN)
            if r.returncode:
                print(f"FAILED    lake build Generated.{name}\n" + (r.stdout + r.stderr)[-1500:])
                bad += 1
                continue
            name, path = write_instance(f, n, c, spec)
            names.append(name)
            r = run(["lake", "env", "lean", os.path.relpath(path, LEAN)], cwd=LEAN)
            out = r.stdout + r.stderr
            ok = r.returncode == 0 and "error" not in out and "sorry" not in out
            print(f"{'PROVED' if ok else 'FAILED':9s} lean/Families/{name}.lean  (kernel only)")
            if not ok:
                print("          " + "\n          ".join(out.strip().splitlines()[-12:]))
                bad += 1
            results.append({"certificate": f"lean/Families/{name}.lean", "proved": ok})
        with open(os.path.join(LEAN, "Families.lean"), "w") as fh:
            fh.write("-- generated by tools/lean_family.py: kernel-only certificates from the family theorems\n")
            fh.write("".join(f"import Families.{nm}\n" for nm in names))
    if a.json:
        json.dump(results, open(a.json, "w"), indent=1)
    n_cmp = sum(1 for r in results if "identical" in r)
    n_id = sum(1 for r in results if r.get("identical"))
    print(f"\n{n_id}/{n_cmp} graphs identical" + ("" if not bad else f"; {bad} FAILURES"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
