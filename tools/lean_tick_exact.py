#!/usr/bin/env python3
"""Settle and glitch certificates under the exact tick model (lean/Redstone/TickExact.lean).

  lean_tick_exact.py circuits/c17/seed.rsl [...] [--json out.json] [--kernel]

For each layout (it needs its G1 certificate lean/Generated/<name>.lean):
1. The node list in engine order (graph ids ascending) is taken from the G1 certificate's data
   and re-sorted; Lean checks it is a permutation of the G1 layout (`engineOrder`).
2. A probe file (#eval) finds, for every forward table redpiler can produce (`rpTables`) and for
   vanilla-port's update order (results/tick/exact/vanilla_tables.json, from tools/tick_vanilla.py),
   the settle bound T (largest settle time over all (old, new) input pairs) and, per lamp, the
   first glitching pair.
3. The certificate lean/GeneratedTickExact/<name>.lean states and proves:
   - `settle`: ∀ table ∈ rpTables, `Settles` (T rt after any change from any settled state:
     nothing scheduled, every node at the new steady state; `Settles.stable`: forever);
   - `settle_spec`: the lamps then show the spec (with G1's `implements`);
   - `settle_tight`: some table and some pair are not settled at T − 1;
   - per lamp `glitchFree_<o>` (∀ tables) or `glitch_<o>` (a table and a pair where the lamp
     changes twice: `¬ GlitchFreeX`);
   - the same for vanilla's order: `vanilla_settle`, `vanilla_settle_spec`, `vanilla_glitchFree_<o>` /
     `vanilla_glitch_<o>`.
   Finite checks are decided by `native_decide` (compiled evaluation; axiom `…native_decide.ax…`),
   or with --kernel by `decide +kernel` (kernel only, and G1's `implements_kernel` for the spec:
   axioms propext and Quot.sound only).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEAN = os.path.join(ROOT, "lean")
OUT = os.path.join(LEAN, "GeneratedTickExact")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import lean_verify as lv  # noqa: E402

VT = os.path.join(ROOT, "results", "tick", "exact", "vanilla_tables.json")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def g1_nodes(name):
    """Node literals of the G1 certificate, re-sorted by id."""
    text = open(os.path.join(LEAN, "Generated", name + ".lean")).read()
    body = text.split("  nodes := [", 1)[1].split("\n  ]", 1)[0]
    nodes = []
    for line in body.strip().splitlines():
        m = re.match(r"\s*(\{ id := (\d+),.*\})\s*,?\s*(--.*)?$", line)
        if not m:
            raise ValueError(f"cannot parse node line: {line}")
        nodes.append((int(m.group(2)), m.group(1), (m.group(3) or "").strip()))
    outputs = re.search(r"outputs := \[(.*)\]", text).group(1)
    out_ids = re.search(r"outIds := \[(.*)\]", text).group(1)
    n_in = len(re.search(r"inputs := \[(.*)\]\n", text).group(1).split(","))
    outs = [o.strip().strip('"') for o in outputs.split(",")]
    oids = [int(i) for i in out_ids.split(",")]
    return sorted(nodes), outs, oids, n_in


def fwd_lean(t):
    return "[" + ", ".join(f"({s}, [{', '.join(map(str, cs))}])" for s, cs in sorted(t)) + "]"


def header(name, extra=""):
    return (f"import Redstone\nimport Generated.{name}\nopen Redstone Redstone.Exact\n\n"
            "set_option maxRecDepth 100000\nset_option maxHeartbeats 40000000\n\n"
            f"namespace GeneratedTickExact.{name}{extra}\n\n"
            f"abbrev L1 : Layout := Generated.{name}.layout\n\n")


def nodes_def(nodes):
    lines = ["/-- The G1 layout's nodes in the engine's order (ids ascending). -/",
             "def nodesE : List Node := ["]
    for k, (_, lit, com) in enumerate(nodes):
        lines.append(f"    {lit}{',' if k + 1 < len(nodes) else ''}  {com}".rstrip())
    lines.append("  ]\n")
    return "\n".join(lines) + "\n"


def probe(name, nodes, outs, oids, n_in, vt, maxT=60):
    """Run the search helpers; returns per table (index or 'vanilla'): T, argmax pair, glitch witnesses."""
    src = header(name, "_probe") + nodes_def(nodes)
    if vt:
        src += f"def fwUp : Fwd := {fwd_lean(vt['up'])}\ndef fwDn : Fwd := {fwd_lean(vt['dn'])}\n\n"
    pos = {i: k for k, (i, _, _) in enumerate(nodes)}
    lamps = ", ".join(f"({pos[i]}, \"{o}\")" for o, i in zip(outs, oids))
    tables = "((rpTables nodesE).zipIdx.map fun (fw, k) => (toString k, compile nodesE fw fw))" + (
        " ++ [(\"vanilla\", compile nodesE fwUp fwDn)]" if vt else "")
    src += f"""
def probeAll : IO Unit := do
  IO.println s!"TABLES {{(rpTables nodesE).length}}"
  IO.println s!"ORDER {{engineOrder L1 nodesE}}"
  for (tag, X) in {tables} do
    let mut T := 0
    let mut worst := (0, 0)
    for v' in codes {n_in} do
      for v in codes {n_in} do
        match settleTime L1 X (vec v') (vec v) {maxT} with
        | some t => if t > T then T := t; worst := (v', v)
        | none => IO.println s!"NOSETTLE {{tag}} {{v'}} {{v}}"
    IO.println s!"SETTLE {{tag}} {{T}} {{worst.1}} {{worst.2}}"
    for (p, o) in [{lamps}] do
      let mut w : Option (Nat × Nat) := none
      for v' in codes {n_in} do
        for v in codes {n_in} do
          if w.isNone && !(Tick.monotone (lampTraceX L1 X (vec v') (vec v) p T)) then
            w := some (v', v)
      match w with
      | some (a, b) => IO.println s!"GLITCH {{tag}} {{o}} {{p}} {{a}} {{b}} {{String.join ((lampTraceX L1 X (vec a) (vec b) p T).map fun b => if b then "1" else "0")}}"
      | none => IO.println s!"FREE {{tag}} {{o}} {{p}}"

#eval probeAll
end GeneratedTickExact.{name}_probe
"""
    path = os.path.join(OUT, f"_probe_{name}.lean")
    open(path, "w").write(src)
    r = run(["lake", "env", "lean", os.path.relpath(path, LEAN)], cwd=LEAN, timeout=3600)
    os.remove(path)
    out = r.stdout + r.stderr
    if "error" in out:
        raise RuntimeError(out[-2000:])
    res = {"tables": None, "settle": {}, "glitch": {}, "nosettle": []}
    for line in out.splitlines():
        f = line.split()
        if not f:
            continue
        if f[0] == "TABLES":
            res["tables"] = int(f[1])
        elif f[0] == "ORDER":
            res["order_ok"] = f[1] == "true"
        elif f[0] == "SETTLE":
            res["settle"][f[1]] = {"T": int(f[2]), "pair": [int(f[3]), int(f[4])]}
        elif f[0] == "GLITCH":
            res["glitch"].setdefault(f[1], {})[f[2]] = {"pos": int(f[3]), "pair": [int(f[4]), int(f[5])],
                                                        "trace": " ".join(f[6:])}
        elif f[0] == "FREE":
            res["glitch"].setdefault(f[1], {})[f[2]] = {"pos": int(f[3]), "free": True}
        elif f[0] == "NOSETTLE":
            res["nosettle"].append(f[1:])
    return res


def certificate(name, spec, nodes, outs, oids, vt, pr, kernel):
    dec = "decide +kernel" if kernel else "native_decide"
    # kernel route: also take G1's kernel-only certificate (layouts with at most 8 inputs)
    impl = "implements_kernel" if kernel else "implements"
    rp_tags = [k for k in pr["settle"] if k != "vanilla"]
    T = max(pr["settle"][k]["T"] for k in rp_tags)
    src = [f"-- generated by tools/lean_tick_exact.py from circuits/{name.replace('__', '/')}.rsl -- do not edit",
           header(name) + nodes_def(nodes)]
    if vt:
        src.append("/-- vanilla-port's update order (tools/tick_vanilla.py, pooled over all logged runs of this\n"
                   "layout): consumers of a rising (`fwUp`) and falling (`fwDn`) output. -/\n"
                   f"def fwUp : Fwd := {fwd_lean(vt['up'])}\ndef fwDn : Fwd := {fwd_lean(vt['dn'])}\n")
    src.append(f"""theorem engine_order : engineOrder L1 nodesE = true := by decide

/-- Redpiler's possible forward tables for this graph. -/
theorem tables : (rpTables nodesE).length = {pr['tables']} := by decide

/-- Exact model, every order redpiler can pick: {T} rt after any input change from any settled
state nothing is scheduled and every node holds the new steady state. -/
theorem settle : ∀ fw ∈ rpTables nodesE, Settles L1 (compile nodesE fw fw) {T} := by
  have h : (rpTables nodesE).all (fun fw => checkSettle L1 (compile nodesE fw fw) {T}) = true := by
    {dec}
  intro fw hfw
  exact settles_of_check (by decide) (List.all_eq_true.mp h fw hfw)

/-- ... and the lamps show the spec. -/
theorem settle_spec : ∀ fw ∈ rpTables nodesE, ∀ x' x : Inputs,
    readX L1 nodesE (runX L1 (compile nodesE fw fw) x' x {T}) = Specs.{spec}.eval x := by
  have h : (rpTables nodesE).all (fun fw => checkRead L1 nodesE (compile nodesE fw fw) {T}) = true := by
    {dec}
  intro fw hfw x' x
  exact readX_spec Generated.{name}.{impl} (settlesRead_of_check (by decide) (List.all_eq_true.mp h fw hfw)) x' x
""")
    # tightness: a table reaching T, its worst pair
    tk = max(rp_tags, key=lambda k: pr["settle"][k]["T"])
    a, b = pr["settle"][tk]["pair"]
    if T > 0:
        src.append(f"""/-- The bound is tight: with table {tk}, the switch {a} → {b} is not settled after {T - 1} rt. -/
theorem settle_tight : ¬ Settles L1 (compile nodesE ((rpTables nodesE).getD {tk} []) ((rpTables nodesE).getD {tk} [])) {T - 1} :=
  not_settles (vec {a}) (vec {b}) (by {dec})
""")
    for o, i in zip(outs, oids):
        info = {k: pr["glitch"][k][o] for k in rp_tags}
        p = info[rp_tags[0]]["pos"]
        if all(v.get("free") for v in info.values()):
            src.append(f"""/-- Lamp `{o}` changes at most once after any input change, under every redpiler order. -/
theorem glitchFree_{o} : ∀ fw ∈ rpTables nodesE, GlitchFreeX L1 (compile nodesE fw fw) {p} {T} := by
  have h : (rpTables nodesE).all (fun fw => checkGlitchFree L1 (compile nodesE fw fw) {p} {T}) = true := by
    {dec}
  intro fw hfw
  exact glitchFree_of_check (by decide) (List.all_eq_true.mp h fw hfw)
""")
        for k in rp_tags:
            if not info[k].get("free"):
                a, b = info[k]["pair"]
                src.append(f"""/-- Lamp `{o}` glitches under redpiler table {k}: switch {a} → {b} (lamp before, after the levers, after each rt: {info[k]['trace']}). -/
theorem glitch_{o}_table{k} : ¬ GlitchFreeX L1 (compile nodesE ((rpTables nodesE).getD {k} []) ((rpTables nodesE).getD {k} [])) {p} {T} :=
  not_glitchFreeX (vec {a}) (vec {b}) (by {dec})
""")
    if vt:
        Tv = pr["settle"]["vanilla"]["T"]
        a, b = pr["settle"]["vanilla"]["pair"]
        src.append(f"""/-- Exact model with vanilla-port's update order: settle bound {Tv} rt. -/
theorem vanilla_settle : Settles L1 (compile nodesE fwUp fwDn) {Tv} :=
  settles_of_check (by decide) (by {dec})

theorem vanilla_settle_spec (x' x : Inputs) :
    readX L1 nodesE (runX L1 (compile nodesE fwUp fwDn) x' x {Tv}) = Specs.{spec}.eval x :=
  readX_spec Generated.{name}.{impl} (settlesRead_of_check (by decide) (by {dec})) x' x
""")
        if Tv > 0:
            src.append(f"""theorem vanilla_settle_tight : ¬ Settles L1 (compile nodesE fwUp fwDn) {Tv - 1} :=
  not_settles (vec {a}) (vec {b}) (by {dec})
""")
        for o in outs:
            v = pr["glitch"]["vanilla"][o]
            if v.get("free"):
                src.append(f"""theorem vanilla_glitchFree_{o} : GlitchFreeX L1 (compile nodesE fwUp fwDn) {v['pos']} {Tv} :=
  glitchFree_of_check (by decide) (by {dec})
""")
            else:
                a, b = v["pair"]
                src.append(f"""/-- vanilla order: lamp `{o}` glitches on {a} → {b} (lamp before, after the levers, after each rt: {v['trace']}). -/
theorem vanilla_glitch_{o} : ¬ GlitchFreeX L1 (compile nodesE fwUp fwDn) {v['pos']} {Tv} :=
  not_glitchFreeX (vec {a}) (vec {b}) (by {dec})
""")
    src.append(f"end GeneratedTickExact.{name}\n")
    return "\n".join(src), T


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("layouts", nargs="+")
    ap.add_argument("--json")
    ap.add_argument("--kernel", action="store_true", help="decide +kernel instead of native_decide")
    ap.add_argument("--timeout", type=int, default=3600)
    a = ap.parse_args()
    vts = json.load(open(VT)) if os.path.exists(VT) else {}
    os.makedirs(OUT, exist_ok=True)
    report = json.load(open(a.json)) if a.json and os.path.exists(a.json) else {}
    for lay in a.layouts:
        rel = os.path.relpath(os.path.abspath(lay), ROOT)
        name = lv.layout_name(lay)
        spec = lv.spec_of(lay)[0]
        r = run(["lake", "build", f"Generated.{name}"], cwd=LEAN)
        if r.returncode:
            sys.exit(f"lake build Generated.{name} failed")
        nodes, outs, oids, n_in = g1_nodes(name)
        vt = vts.get(rel)
        t0 = time.perf_counter()
        pr = probe(name, nodes, outs, oids, n_in, vt)
        tp = round(time.perf_counter() - t0, 1)
        if pr["nosettle"]:
            print(f"{rel}: does not settle within the search bound: {pr['nosettle'][:3]}")
            continue
        text, T = certificate(name, spec, nodes, outs, oids, vt, pr, a.kernel)
        suffix = "__kernel" if a.kernel else ""
        path = os.path.join(OUT, f"{name}{suffix}.lean")
        open(path, "w").write(text.replace(f"namespace GeneratedTickExact.{name}\n",
                                           f"namespace GeneratedTickExact.{name}{suffix}\n")
                              .replace(f"end GeneratedTickExact.{name}\n", f"end GeneratedTickExact.{name}{suffix}\n"))
        t0 = time.perf_counter()
        try:
            r = run(["lake", "env", "lean", os.path.relpath(path, LEAN)], cwd=LEAN, timeout=a.timeout)
            out = r.stdout + r.stderr + ("" if r.returncode == 0 else f"\nerror: lean exited with {r.returncode}")
        except subprocess.TimeoutExpired:
            out = "error: timeout"
        secs = round(time.perf_counter() - t0, 1)
        ok = "error" not in out
        rec = {"layout": rel, "name": name, "nodes": len(nodes), "inputs": n_in, "tables": pr["tables"],
               "T_exact": T, "settle": pr["settle"], "glitch": pr["glitch"], "probe_s": tp,
               "check_s": secs, "proved": ok, "route": "kernel" if a.kernel else "native_decide"}
        if not ok:
            rec["error"] = out[-1500:]
        report[rel + suffix] = rec
        g = "; ".join(f"{o}: " + ("free" if all(pr['glitch'][k][o].get('free') for k in pr['glitch'] if k != 'vanilla')
                                   else "GLITCH " + str(next(pr['glitch'][k][o]['pair'] for k in pr['glitch']
                                                            if k != 'vanilla' and not pr['glitch'][k][o].get('free'))))
                      for o in outs)
        vs = pr["settle"].get("vanilla", {}).get("T")
        print(f"{rel}: tables {pr['tables']}, T {T} (vanilla {vs}); {g}; "
              f"{'PROVED' if ok else 'FAILED'} in {secs} s ({rec['route']}, probe {tp} s)", flush=True)
        if a.json:
            json.dump(report, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
