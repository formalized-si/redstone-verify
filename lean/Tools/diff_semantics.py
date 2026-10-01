#!/usr/bin/env python3
"""Differential test of the two statements of the semantics: the Lean evaluator
(`Redstone.topoEval`, via tools/graph2lean.py --eval) against tools/graph2v.py (Verilog, Icarus),
and, on real layouts, against the MCHPRS engine.

  python3 lean/Tools/diff_semantics.py --synthetic 300 --layouts 300 --seed 1

synthetic: random acyclic graphs in the `rsv graph` JSON format, including corners that physical
  layouts rarely produce (several side inputs, comparators without base or side inputs, torches
  and lamps with side-flagged links, constants, distance 15, wire nodes, ids not in topological
  order, duplicate links).
layouts: random buildable .rsl layouts from tools/pbt.py's generator; graphs inside the subset
  are compared Lean vs graph2v and Lean vs the MCHPRS vanilla-port engine (`rsv cosim`, lamps).
Lean vs graph2v compares the exact 4-bit strength of every non-wire node (the Verilog wire
`dut.n<id>` against `topoEval x <id>`), not only the lamps. All comparisons are exhaustive over
the lever assignments. Exit 1 on any mismatch.
"""
import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LEAN = os.path.join(ROOT, "lean")
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import pbt  # noqa: E402


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def synth_graph(rng):
    n_in = rng.randint(1, 4)
    n_nodes = rng.randint(2, 12)
    nodes, live = [], []
    for k in range(n_in):
        nodes.append({"type": "lever", "name": f"i{k}", "inputs": [], "params": {}, "state": {"output_strength": 0}})
    for _ in range(n_nodes):
        t = rng.choice(["torch", "torch", "repeater", "comparator", "comparator", "constant", "lamp", "wire"])
        n = {"type": t, "name": None, "inputs": [], "params": {}, "state": {"output_strength": 0}}
        srcs = [i for i, m in enumerate(nodes) if m["type"] not in ("wire",)]
        if t == "constant":
            n["state"]["output_strength"] = rng.randint(0, 15)
        else:
            for _ in range(rng.choice([0, 1, 1, 2, 2, 3, 4])):
                if not srcs:
                    break
                side = rng.random() < 0.4 and t != "repeater"
                n["inputs"].append({"src": rng.choice(srcs), "ss": rng.choice([0, 0, 1, 2, 5, 13, 14, 15]),
                                    "side": side})
        if t == "comparator":
            n["params"] = {"mode": rng.choice(["compare", "subtract"]), "far_input": None}
        if t == "repeater":
            n["params"] = {"delay": 1}
        nodes.append(n)
    return nodes, n_in


def make_synthetic(rng):
    nodes, n_in = synth_graph(rng)
    # indices -> ids
    ids = list(range(len(nodes)))
    rng.shuffle(ids)
    out = []
    for idx, n in enumerate(nodes):
        m = dict(n)
        m["id"] = ids[idx]
        m["pos"] = [[idx, 0, 0]]
        m["inputs"] = [{"src": ids[e["src"]], "ss": e["ss"], "side": e["side"]} for e in n["inputs"]]
        out.append(m)
    lamps = [m for m in out if m["type"] == "lamp"]
    for k, m in enumerate(lamps):
        m["name"] = f"o{k}"
    g = {"nodes": sorted(out, key=lambda m: m["id"]), "inputs": [f"i{k}" for k in range(n_in)],
         "outputs": sorted(m["name"] for m in lamps)}
    return g


def graph2v(gpath, work):
    r = run([sys.executable, os.path.join(ROOT, "tools", "graph2v.py"), gpath, "rs_impl"])
    if r.returncode:
        return None, r.returncode
    v = os.path.join(work, "impl.v")
    open(v, "w").write(r.stdout)
    return v, 0


def verilog_nodes(vpath, g, work):
    """Simulate the graph2v module; return {vector: {node id: strength}} for every non-wire node."""
    ids = sorted(n["id"] for n in g["nodes"] if n["type"] != "wire")
    ins, outs = g["inputs"], g["outputs"]
    nv = 2 ** len(ins)
    tb = os.path.join(work, "tb_nodes.v")
    with open(tb, "w") as f:
        f.write("module tb; integer v;\n")
        for o in outs:
            f.write(f"  wire {o};\n")
        f.write(f"  reg [{max(len(ins), 1) - 1}:0] x;\n")
        conn = ", ".join([f".{p}(x[{k}])" for k, p in enumerate(ins)] + [f".{o}({o})" for o in outs])
        f.write(f"  rs_impl dut({conn});\n")
        fmt = " ".join(["%0d"] * len(ids))
        args = ", ".join(f"dut.n{i}" for i in ids)
        f.write(f"  initial for (v = 0; v < {nv}; v = v + 1) begin x = v; #1 $display(\"%0d {fmt}\", v, {args}); end\n")
        f.write("endmodule\n")
    exe = os.path.join(work, "tb_nodes")
    r = run(["iverilog", "-g2012", "-o", exe, tb, vpath])
    if r.returncode:
        raise RuntimeError("iverilog: " + r.stderr[-400:])
    r = run(["vvp", "-n", exe])
    tab = {}
    for line in r.stdout.splitlines():
        xs = line.split()
        if len(xs) == len(ids) + 1 and xs[0].isdigit():
            tab[int(xs[0])] = {i: (int(s) if s.isdigit() else None) for i, s in zip(ids, xs[1:])}
    return tab


def lean_batch(cases, work):
    """cases: list of (tag, gpath, graph). Returns {tag: {vector: ({node id: strength}, [lamp bits])}}."""
    chunks = []
    for tag, gpath, g in cases:
        r = run([sys.executable, os.path.join(ROOT, "tools", "graph2lean.py"), gpath, "--spec", "none",
                 "--name", tag, "--eval", ""])
        if r.returncode:
            raise RuntimeError(f"graph2lean {tag}: {r.stderr}")
        body = r.stdout.replace("import Redstone\n", "").replace("open Redstone\n", "")
        ids = sorted(n["id"] for n in g["nodes"] if n["type"] != "wire")
        nv = 2 ** len(g["inputs"])
        ev = (f"#eval for v in List.range {nv} do\n"
              f"  let s := topoEval (bits v) layout.nodes\n"
              f"  IO.println s!\"NODES {tag} {{v}} {{\" \".intercalate ({ids}.map fun i => toString (s i).toNat)}}"
              f" LAMPS {{show01 (layout.read s)}}\"\n")
        body = body.replace(f"end Generated.{tag}", ev + f"end Generated.{tag}")
        chunks.append(body)
    path = os.path.join(work, "batch.lean")
    open(path, "w").write("import Redstone\nopen Redstone\n" + "\n".join(chunks))
    r = run(["lake", "env", "lean", path], cwd=LEAN)
    if r.returncode:
        raise RuntimeError("lean batch failed: " + (r.stdout + r.stderr)[-1000:])
    res = {}
    by_tag = {tag: g for tag, _, g in cases}
    for m in re.finditer(r"^NODES (\w+) (\d+) ([0-9 ]*) LAMPS ([01 ]*)$", r.stdout, re.M):
        g = by_tag[m.group(1)]
        ids = sorted(n["id"] for n in g["nodes"] if n["type"] != "wire")
        vals = dict(zip(ids, map(int, m.group(3).split())))
        res.setdefault(m.group(1), {})[int(m.group(2))] = (vals, [int(b) for b in m.group(4).split()])
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", type=int, default=200)
    ap.add_argument("--layouts", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--batch", type=int, default=50)
    a = ap.parse_args()
    if run(["lake", "build", "Redstone"], cwd=LEAN).returncode:
        sys.exit("lake build Redstone failed")
    rng = random.Random(a.seed)
    work = tempfile.mkdtemp(prefix="diffsem_")
    stats = {"synthetic_graphs": 0, "layouts_tried": 0, "layouts_in_subset": 0, "vectors": 0,
             "node_values_compared": 0, "engine_lamps_compared": 0,
             "lean_vs_graph2v_mismatch": 0, "lean_vs_engine_mismatch": 0}
    pending = []  # (tag, gpath, graph, verilog node table, engine table or None)

    def flush():
        if not pending:
            return
        res = lean_batch([(tag, gp, g) for tag, gp, g, _, _ in pending], work)
        for tag, gp, g, vtab, etab in pending:
            lt = res.get(tag, {})
            for v in range(2 ** len(g["inputs"])):
                stats["vectors"] += 1
                lvals, lamps = lt.get(v, ({}, []))
                stats["node_values_compared"] += len(vtab[v])
                if lvals != vtab[v]:
                    stats["lean_vs_graph2v_mismatch"] += 1
                    bad = {i: (lvals.get(i), vtab[v][i]) for i in vtab[v] if lvals.get(i) != vtab[v][i]}
                    print(f"MISMATCH lean/graph2v {tag} v={v}: node: (lean, graph2v) {bad} ({gp})")
                if etab is not None:
                    stats["engine_lamps_compared"] += len(g["outputs"])
                    if dict(zip(g["outputs"], lamps)) != etab[v]:
                        stats["lean_vs_engine_mismatch"] += 1
                        print(f"MISMATCH lean/engine {tag} v={v}: lean {lamps} engine {etab[v]} ({gp})")
        pending.clear()

    def add(tag, g, etab):
        gp = os.path.join(work, f"{tag}.json")
        json.dump(g, open(gp, "w"))
        vpath, rc = graph2v(gp, work)
        if vpath is None:
            return False
        pending.append((tag, gp, g, verilog_nodes(vpath, g, work), etab))
        if len(pending) >= a.batch:
            flush()
        return True

    for k in range(a.synthetic):
        if add(f"s{k}", make_synthetic(rng), None):
            stats["synthetic_graphs"] += 1
        else:
            print(f"graph2v rejected synthetic graph {k}")
    for k in range(a.layouts):
        stats["layouts_tried"] += 1
        lay = os.path.join(work, f"l{k}.rsl")
        open(lay, "w").write(pbt.render(pbt.gen_layout(rng)))
        r = run([RSV, "graph", lay])
        if r.returncode:
            continue
        g = json.loads(r.stdout)
        if not g["outputs"]:
            continue
        gp = os.path.join(work, f"l{k}.probe.json")
        json.dump(g, open(gp, "w"))
        if graph2v(gp, work)[0] is None:  # outside the subset (or sequential)
            continue
        r = run([RSV, "cosim", lay, "--backend", "redstone", "--max-ticks", "200"])
        if r.returncode:
            continue
        rows = json.loads(r.stdout)["rows"]
        if not all(row["quiet"] for row in rows):
            continue
        if add(f"l{k}", g, {row["in"]: row["out"] for row in rows}):
            stats["layouts_in_subset"] += 1
    flush()
    print(json.dumps(stats, indent=2))
    sys.exit(1 if stats["lean_vs_graph2v_mismatch"] or stats["lean_vs_engine_mismatch"] else 0)


if __name__ == "__main__":
    main()
