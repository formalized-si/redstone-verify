#!/usr/bin/env python3
"""Certified greedy local search: a baseline for the evolutionary loop, without an LLM.

  hillclimb.py circuits/xor2/seed.rsl [--jobs 8] [--max-iter 50] [--out circuits/xor2/cand_hillclimb.rsl]

Each iteration evaluates every single-block mutant of the current layout (tools/mutate.py) with the
full funnel and moves to the ACCEPTed mutant with the fewest blocks (ties: smaller volume, then
fewer components). Every step is therefore proved and certified; the search stops when no
accepted mutant is smaller. The log (JSON) records every step.
"""
import argparse
import json
import multiprocessing as mp
import os
import re
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mutate import ROOT, job, mutants, parse, render  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("layout")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--max-iter", type=int, default=50)
    ap.add_argument("--out")
    ap.add_argument("--log")
    a = ap.parse_args()
    d = os.path.dirname(os.path.abspath(a.layout))
    spec = os.path.join(d, "spec.v")
    top = re.search(r"module\s+(\w+)", open(spec).read()).group(1)
    head, layers = parse(a.layout)
    base = os.path.splitext(os.path.basename(a.layout))[0]
    out = a.out or os.path.join(d, f"cand_hillclimb_{base}.rsl")
    log = {"start": os.path.relpath(a.layout, ROOT), "steps": [], "evaluated": 0}
    work_root = tempfile.mkdtemp(prefix="hc_")
    cur = os.path.join(work_root, "cur.rsl")
    t0 = time.time()
    blocks = None
    with mp.Pool(a.jobs) as pool:
        for it in range(a.max_iter):
            open(cur, "w").write(render(head, layers))
            ms = list(mutants(layers))
            recs = pool.map(job, [(cur, spec, top, work_root, m) for m in ms], chunksize=2)
            log["evaluated"] += len(recs)
            eq = [r for r in recs if r["class"] == "equivalent"]
            if blocks is None:  # blocks of the start layout: the smallest mutant that changes nothing is not available,
                # so ask the funnel once
                r0 = job((cur, spec, top, work_root, (0, 0, 0, layers[0][0][0])))
                blocks = r0.get("blocks")
                log["start_blocks"] = blocks
            better = [r for r in eq if r["blocks"] < blocks]
            log.setdefault("iters", []).append({"mutants": len(recs), "accepted": len(eq), "smaller": len(better)})
            print(f"iter {it}: {len(recs)} mutants, {len(eq)} accepted, {len(better)} smaller (current {blocks})", flush=True)
            if not better:
                break
            best = min(better, key=lambda r: (r["blocks"], r["cell"], r["to"]))
            li, z, x = best["cell"]
            layers[li][z][x] = best["to"]
            blocks = best["blocks"]
            log["steps"].append({"iter": it, "cell": best["cell"], "from": best["from"], "to": best["to"],
                                 "blocks": blocks, "accepted_mutants": len(eq)})
    shutil.rmtree(work_root, ignore_errors=True)
    name = f"{head[0].split(':', 1)[1].strip() if head and head[0].startswith('name:') else base}_hillclimb"
    body = render([f"name: {name}", f"% certified greedy local search from {os.path.relpath(a.layout, ROOT)}: "
                   f"{log['start_blocks']} -> {blocks} blocks in {len(log['steps'])} steps "
                   f"({log['evaluated']} funnel runs)"] + [h for h in head if not h.startswith("name:")], layers)
    open(out, "w").write(body)
    rel = os.path.relpath(out, ROOT)
    log.update({"end_blocks": blocks, "out": rel if not rel.startswith("..") else os.path.basename(out),
                "seconds": round(time.time() - t0, 1)})
    json.dump(log, open(a.log or os.path.splitext(out)[0] + ".log.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in log.items() if k != "steps"}))


if __name__ == "__main__":
    main()
