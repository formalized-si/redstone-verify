#!/usr/bin/env python3
"""Differential test of the tick-level models (tools/tickmodel.py) against the MCHPRS engine.

  tick_diff.py --n 400 --seed 1 --jobs 6 --out results/tick

For random buildable layouts (tools/pbt.py's generator; feedback loops allowed) and random input
sequences (holds of 1..6 rt, so 1-tick pulses and fast toggles occur), every model is run next to
`rsv trace` (vanilla-port backend and redpiler) and compared tick by tick: lamps and the output
strength of every component, after each input change and after each tick. Comparator strengths
are compared as on/off on redpiler (its comparator block entities are not flushed).

Writes <out>/summary.json and <out>/cases.jsonl (one line per layout with the first mismatch of
every model/backend pair).
"""
import argparse
import collections
import json
import multiprocessing as mp
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import pbt  # noqa: E402
import tickmodel as tm  # noqa: E402

MODELS = ("sync", "staged", "event")
BACKENDS = ("redstone", "redpiler")


SINGLE = False  # --single: consecutive input vectors differ in one lever


def rand_seq(rng, n_in, length):
    seq, v = [], 0
    while len(seq) < length:
        if SINGLE:
            v = v ^ (1 << rng.randrange(n_in)) if n_in else 0
        else:
            v = rng.getrandbits(n_in) if n_in else 0
        seq += [v] * rng.choice([1, 1, 2, 2, 3, 4, 6])
    return seq[:length] + ([v] * 8 if SINGLE else [0] * 8)  # end with a quiet tail


def check(args):
    seed, length = args[:2]
    rng = random.Random(seed)
    src = open(args[2]).read() if len(args) > 2 else pbt.render(pbt.gen_layout(rng))
    with tempfile.TemporaryDirectory(prefix="tickd_") as work:
        lay = os.path.join(work, "l.rsl")
        open(lay, "w").write(src)
        r = subprocess.run([tm.RSV, "graph", lay], capture_output=True, text=True)
        if r.returncode:
            return {"seed": seed, "status": "extract"}
        g = json.loads(r.stdout)
        try:
            tm.Graph(g)
        except (ValueError, KeyError) as e:
            return {"seed": seed, "status": "unsupported", "why": str(e)[:80]}
        if not g["outputs"]:
            return {"seed": seed, "status": "no_outputs"}
        if len(args) > 3:  # --pairs: settle on x', then switch to x (the scenario of the Lean theorems)
            vo, vn = args[3]
            T = tm.settle_bound(g)
            seq = [vo] * (T + 4) + [vn] * (T + 4)
        else:
            seq = rand_seq(rng, len(g["inputs"]), length)
        rec = {"seed": seed, "status": "ok", "layout": args[2] if len(args) > 2 else src, "seq": seq,
               "pair": args[3] if len(args) > 3 else None,
               "nodes": sum(1 for n in g["nodes"] if n["type"] != "wire"),
               "types": sorted({n["type"] for n in g["nodes"] if n["type"] != "wire"}),
               "cyclic": cyclic(g), "result": {}}
        for be in BACKENDS:
            for m in MODELS:
                try:
                    d = tm.compare(lay, g, seq, be, m)
                except RuntimeError as e:
                    rec["status"] = "trace_error"
                    rec["why"] = str(e)[:200]
                    return rec
                rec["result"][f"{m}/{be}"] = d[0] if d else None
        return rec


def _init(single):
    global SINGLE
    SINGLE = single


def cyclic(g):
    nodes = {n["id"]: n for n in g["nodes"] if n["type"] != "wire"}
    state = {}

    def visit(i):
        if state.get(i) == 1:
            return True
        if state.get(i) == 2:
            return False
        state[i] = 1
        if any(visit(e["src"]) for e in nodes[i]["inputs"] if e["src"] in nodes):
            return True
        state[i] = 2
        return False
    return any(visit(i) for i in nodes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--len", type=int, default=40)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "tick"))
    ap.add_argument("--layouts", nargs="*", help="fixed layouts instead of random ones (--n sequences each)")
    ap.add_argument("--single", action="store_true", help="change one lever at a time")
    ap.add_argument("--pairs", action="store_true",
                    help="with --layouts: every (old, new) input pair, settle then switch once")
    a = ap.parse_args()
    global SINGLE
    SINGLE = a.single
    os.makedirs(a.out, exist_ok=True)
    if a.layouts and a.pairs:
        jobs = []
        for l in a.layouts:
            g = json.loads(subprocess.run([tm.RSV, "graph", l], capture_output=True, text=True).stdout)
            n = len(g["inputs"])
            jobs += [(0, 0, l, (vo, vn)) for vo in range(2 ** n) for vn in range(2 ** n) if vo != vn
                     and (not a.single or bin(vo ^ vn).count("1") == 1)]
    elif a.layouts:
        jobs = [(a.seed * 1_000_003 + k, a.len, l) for l in a.layouts for k in range(a.n)]
    else:
        jobs = [(a.seed * 1_000_003 + k, a.len) for k in range(a.n)]
    with mp.Pool(a.jobs, initializer=_init, initargs=(a.single,)) as pool:
        recs = pool.map(check, jobs, chunksize=4)
    ok = [r for r in recs if r["status"] == "ok"]
    status = collections.Counter(r["status"] for r in recs)
    agree = {k: sum(1 for r in ok if r["result"][k] is None) for k in (f"{m}/{b}" for b in BACKENDS for m in MODELS)}
    summary = {"single_lever_changes": a.single, "layouts_generated": len(recs), "status": dict(status), "compared": len(ok),
               "cyclic": sum(r["cyclic"] for r in ok), "ticks_per_layout": a.len + 8,
               "agreement": {k: f"{v}/{len(ok)}" for k, v in agree.items()},
               "agreement_pct": {k: round(100 * v / max(len(ok), 1), 1) for k, v in agree.items()}}
    with open(os.path.join(a.out, "cases.jsonl"), "w") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
