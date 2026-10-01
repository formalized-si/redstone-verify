#!/usr/bin/env python3
"""Co-simulation of the exact tick model (lean/Redstone/TickExact.lean) against both MCHPRS
backends, on the recorded campaigns of tools/tick_diff.py (results/tick/*/cases.jsonl).

  tick_exact.py results/tick/bench [--jobs 6] [--limit N] [--out results/tick/exact]
  tick_exact.py --all --out results/tick/exact

For every recorded case (layout + input sequence, one vector per rt, as tick_diff.py ran it):
  1. `rsv trace --backend redpiler --log` in a scratch directory: the trace, and the forward
     table the backend used in this run (redpiler orders a node's consumers by id, grouped by
     type in a per-run random order; see TickExact.lean);
  2. `rsv trace --backend redstone --log`: the vanilla-port trace and its tick log;
  3. the Lean evaluator (lean/Tools/TickExactRun.lean, i.e. `Redstone.Exact.setLevers` /
     `tick`) from the settled initial state of graph.json, with that forward table.
Compared after every input change and every tick: the output strength of every node (lamps
included); on redpiler comparators as on/off (its comparator block entities are not flushed).
A run agrees only if every snapshot agrees.

Writes <out>/<campaign>.jsonl (one line per case: agreement, first difference per backend) and
<out>/summary.json; with --dump DIR also every run's engine data and vanilla tick log, which
tools/tick_vanilla.py uses to explain the disagreements with vanilla-port.
"""
import argparse
import collections
import json
import multiprocessing as mp
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
LEAN = os.path.join(ROOT, "lean")
CAMPAIGNS = ["bench", "bench_single", "pairs", "pairs_single", "random", "random_single"]


EXTRA = {}  # campaign name -> case file (--cases)


def campaign_file(c):
    if c in EXTRA:
        return EXTRA[c]
    if c == "random":
        return os.path.join(ROOT, "results", "tick", "cases.jsonl")
    return os.path.join(ROOT, "results", "tick", c, "cases.jsonl")


def lean_nodes(g):
    """graph.json -> evaluator nodes (non-wire, graph order = by id) and the initial strengths."""
    nodes, init = [], []
    for n in g["nodes"]:
        t = n["type"]
        if t == "wire":
            continue
        d = {"id": n["id"], "inputs": [[e["src"], e["ss"], e["side"]] for e in n["inputs"]]}
        if t == "lever":
            d.update(kind="lever", idx=g["inputs"].index(n["name"]))
        elif t == "constant":
            d.update(kind="const", strength=n["state"]["output_strength"])
        elif t == "torch":
            d.update(kind="torch")
        elif t == "repeater":
            if any(e["side"] for e in n["inputs"]):
                raise ValueError("locking repeater")
            d.update(kind="repeater", delay=n["params"]["delay"], fdiode=bool(n["params"]["facing_diode"]))
        elif t == "comparator":
            if n["params"].get("far_input") is not None:
                raise ValueError("comparator far_input")
            d.update(kind="comparator", mode=n["params"]["mode"], fdiode=bool(n["params"]["facing_diode"]))
        elif t == "lamp":
            d.update(kind="lamp")
        else:
            raise ValueError(f"unsupported {t}")
        if t in ("torch", "lamp") and any(e["side"] for e in n["inputs"]):
            raise ValueError(f"side link into {t}")
        nodes.append(d)
        init.append(15 if t == "lamp" and n["state"]["powered"] else
                    (0 if t == "lamp" else n["state"]["output_strength"]))
    return nodes, init


def fwd_table(tr_fwd, nodes):
    """Forward table of a redpiler run, restricted to graph nodes (wire consumers dropped).
    Also checks the claim of TickExact.compile: the k-th occurrence of consumer c in the list
    of source s is c's k-th link from s (same distance and side)."""
    ids = {n["id"] for n in nodes}
    by = {n["id"]: n for n in nodes}
    fw, bad = [], 0
    for src, links in tr_fwd:
        if src not in ids:
            continue
        cs = [l for l in links if isinstance(l[0], int) and l[0] in ids]
        fw.append([src, [l[0] for l in cs]])
        for c in {l[0] for l in cs}:
            got = [(l[1], l[2]) for l in cs if l[0] == c]
            want = [(e[1], e[2]) for e in by[c]["inputs"] if e[0] == src]
            bad += got != want
    return fw, bad


def rsv_trace(layout, seq, backend, cwd):
    r = subprocess.run([RSV, "trace", layout, "--seq", ",".join(map(str, seq)), "--hold", "1",
                        "--backend", backend, "--log"], capture_output=True, text=True, cwd=cwd)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-300:])
    return json.loads(r.stdout)


def snapshots(tr):
    return [t["ss"] for seg in tr["segments"] for t in seg["ticks"]]


def prepare(case):
    """Engine side of one case (runs in a worker)."""
    key, rec = case
    with tempfile.TemporaryDirectory(prefix="tickx_") as work:
        lay = rec["layout"]
        if not lay.endswith(".rsl"):
            path = os.path.join(work, "l.rsl")
            open(path, "w").write(lay)
            lay = path
        else:
            lay = os.path.join(ROOT, lay)
        g = json.loads(subprocess.run([RSV, "graph", lay], capture_output=True, text=True, check=True).stdout)
        nodes, init = lean_nodes(g)
        seq = [0] + list(rec["seq"])
        rp = rsv_trace(lay, seq, "redpiler", work)
        vp = rsv_trace(lay, seq, "redstone", work)
    fw, bad = fwd_table(rp["fwd"], nodes)
    types = [n["kind"] for n in nodes]
    return {"key": key, "nodes": nodes, "init": init, "seq": seq, "nIn": len(g["inputs"]), "fwd": fw,
            "fwd_link_order_mismatch": bad, "types": types,
            "redpiler": snapshots(rp), "redstone": snapshots(vp),
            "vanilla_events": [ev for seg in vp["segments"] for ev in seg.get("events", [])],
            "ids": [n["id"] for n in nodes]}


def lean_eval(cases, fwd_key="fwd"):
    """Run the Lean evaluator on many cases at once; returns traces (list of snapshots)."""
    exe = os.path.join(LEAN, ".lake", "build", "bin", "tickexact")
    cmd = [exe] if os.path.exists(exe) else ["lake", "env", "lean", "--run", "Tools/TickExactRun.lean"]
    payload = "\n".join(json.dumps({"nodes": c["nodes"], "fwd": c.get(fwd_key), "nIn": c["nIn"], "init": c["init"],
                                    "seq": c["seq"], "hold": 1}) for c in cases) + "\n"
    r = subprocess.run(cmd, input=payload, capture_output=True, text=True, cwd=LEAN)
    if r.returncode:
        raise RuntimeError(r.stderr[-500:])
    outs = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
    if len(outs) != len(cases):
        raise RuntimeError(f"evaluator returned {len(outs)} results for {len(cases)} cases: {r.stderr[-300:]}")
    for o in outs:
        if "error" in o:
            raise RuntimeError(o["error"])
    return [o["trace"] for o in outs]


def first_diff(model, engine, types, onoff_cmp):
    """(snapshot index, node position, model value, engine value) of the first difference."""
    for k, (m, e) in enumerate(zip(model, engine)):
        for i, (a, b) in enumerate(zip(m, e)):
            if onoff_cmp and types[i] == "comparator":
                a, b = a > 0, b > 0
            if a != b:
                return [k, i, m[i], e[i]]
    if len(model) != len(engine):
        return [min(len(model), len(engine)), -1, None, None]
    return None


def load_cases(campaign, limit=None):
    out = []
    for line in open(campaign_file(campaign)):
        r = json.loads(line)
        if r.get("status") != "ok":
            continue
        out.append(((campaign, len(out)), r))
        if limit and len(out) >= limit:
            break
    return out


def run_campaign(campaign, jobs, limit=None):
    cases = load_cases(campaign, limit)
    with mp.Pool(jobs) as pool:
        prepared = pool.map(prepare, cases, chunksize=8)
    traces, canon = [], []
    chunk = 400
    for k in range(0, len(prepared), chunk):
        traces += lean_eval(prepared[k:k + chunk])
        # the same model with one fixed table (consumers by id, types not grouped), to measure
        # how much the per-run forward order matters
        canon += lean_eval(prepared[k:k + chunk], fwd_key="no_table")
    rows = []
    for (key, rec), c, tr, trc in zip(cases, prepared, traces, canon):
        d_rp = first_diff(tr, c["redpiler"], c["types"], True)
        d_vp = first_diff(tr, c["redstone"], c["types"], False)
        rows.append({"campaign": campaign, "case": key[1], "layout": rec["layout"] if rec["layout"].endswith(".rsl") else None,
                     "seed": rec.get("seed"), "nodes": len(c["nodes"]), "cyclic": rec.get("cyclic"),
                     "fwd_link_order_mismatch": c["fwd_link_order_mismatch"],
                     "exact/redpiler": d_rp, "exact/redstone": d_vp,
                     "id_order/redpiler": first_diff(trc, c["redpiler"], c["types"], True),
                     "backends_agree": first_diff(c["redstone"], c["redpiler"], c["types"], True)})
    return rows, prepared


def summarize(rows):
    n = len(rows)
    rp = sum(r["exact/redpiler"] is None for r in rows)
    vp = sum(r["exact/redstone"] is None for r in rows)
    be = sum(r["backends_agree"] is None for r in rows)
    io = sum(r["id_order/redpiler"] is None for r in rows)
    return {"runs": n, "exact/redpiler": f"{rp}/{n}", "exact/redstone": f"{vp}/{n}",
            "exact with a fixed id-order table/redpiler": f"{io}/{n}",
            "redpiler/redstone (engines vs each other)": f"{be}/{n}",
            "pct": {"exact/redpiler": round(100 * rp / max(n, 1), 2), "exact/redstone": round(100 * vp / max(n, 1), 2),
                    "redpiler/redstone": round(100 * be / max(n, 1), 2)},
            "fwd_link_order_mismatches": sum(r["fwd_link_order_mismatch"] for r in rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("campaigns", nargs="*", help=f"campaign names ({', '.join(CAMPAIGNS)})")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "tick", "exact"))
    ap.add_argument("--dump", help="also write every run's engine data (for tools/tick_vanilla.py) to this directory")
    ap.add_argument("--cases", nargs="*", help="extra case files (JSONL: layout, seq); campaign = file name")
    a = ap.parse_args()
    camps = CAMPAIGNS if a.all else [os.path.basename(c.rstrip("/")) if c not in CAMPAIGNS else c for c in a.campaigns]
    camps = ["random" if c == "tick" else c for c in camps]
    for f in a.cases or []:
        name = os.path.splitext(os.path.basename(f))[0]
        EXTRA[name] = os.path.abspath(f)
        camps.append(name)
    os.makedirs(a.out, exist_ok=True)
    summary_path = os.path.join(a.out, "summary.json")
    summary = json.load(open(summary_path)) if os.path.exists(summary_path) else {}
    for c in camps:
        rows, prepared = run_campaign(c, a.jobs, a.limit)
        with open(os.path.join(a.out, f"{c}.jsonl"), "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        if a.dump:
            os.makedirs(a.dump, exist_ok=True)
            with open(os.path.join(a.dump, f"{c}.all.jsonl"), "w") as f:
                for r, p in zip(rows, prepared):
                    f.write(json.dumps({**p, "row": r}) + "\n")
        s = summarize(rows)
        summary[c] = s
        print(c, json.dumps(s))
    json.dump(summary, open(summary_path, "w"), indent=2)


if __name__ == "__main__":
    main()
