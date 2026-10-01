#!/usr/bin/env python3
"""E1-lite: a blind certified search against two versions of the gate (protocol: docs/DECISIONS.md,
2026-09-30). No LLM. For each circuit and each judge the greedy climb of tools/hillclimb.py runs with
that judge; every candidate the epoch-0 judge (J0) accepts is re-judged by the current gate (J1).

  exp_search_gate.py --j0-root /path/to/d4f363a-tree [--circuits and2 xor2] [--jobs 8]
                     [--max-iter 30] [--out results/e1lite]

A false accept of J0 is a J0 ACCEPT that J1 REJECTs. J1 has no independent check here, so the
J1 rows only say that J1 agrees with itself.
"""
import argparse
import json
import multiprocessing as mp
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mutate import ROOT, mutants, parse, render  # noqa: E402

CIRCUITS = ["not", "and2", "xor2", "half_adder", "full_adder", "maj3", "imply2", "dec2to4", "c17"]


def judge(root, text, spec, top, work_root):
    """Run root's verify.py on layout text. Returns verdict, first failing stage, blocks, cpu seconds."""
    env = dict(os.environ)
    env["RSV"] = os.path.join(root, "rsv", "target", "release", "rsv")
    for k in ("DRAT_TRIM", "LRAT_CHECK", "CAKE_LPR"):
        env.pop(k, None)
    t0 = time.time()
    with tempfile.TemporaryDirectory(dir=work_root) as w:
        p = os.path.join(w, "m.rsl")
        open(p, "w").write(text)
        out = os.path.join(w, "r.json")
        subprocess.run([sys.executable, os.path.join(root, "tools", "verify.py"), p, "--spec", spec,
                        "--top", top, "--keep", os.path.join(w, "k"), "--json", out],
                       capture_output=True, text=True, env=env, cwd=root)
        rep = json.load(open(out)) if os.path.exists(out) else None
    rec = {"seconds": round(time.time() - t0, 3)}
    if rep is None:
        rec.update(verdict="CRASH", first_fail=None, blocks=None)
        return rec
    st = rep["stages"]
    ff = next((k for k, v in st.items() if not v["ok"]), None)
    rec.update(verdict=rep["verdict"], first_fail=ff, blocks=rep.get("metrics", {}).get("blocks"),
               volume=rep.get("metrics", {}).get("volume"))
    if ff:
        rec["why"] = str(st[ff].get("msg", ""))[:160]
    return rec


def worker(a):
    root, text, spec, top, work_root, m = a
    return judge(root, text, spec, top, work_root)


def climb(name, root, j1_root, seed_path, spec, top, pool, work_root, max_iter):
    head, layers = parse(seed_path)
    cur_text = render(head, layers)
    start = judge(root, cur_text, spec, top, work_root)
    log = {"judge": name, "start_blocks": start["blocks"], "start_verdict": start["verdict"],
           "probes": 0, "cpu_s": 0.0, "iters": [], "steps": [], "false_accepts": [],
           "first_false_accept_probe": None}
    blocks = start["blocks"]
    t0 = time.time()
    for it in range(max_iter):
        ms = list(mutants(layers))
        texts = []
        for (li, z, x, alt) in ms:
            old = layers[li][z][x]
            layers[li][z][x] = alt
            texts.append(render(head, layers))
            layers[li][z][x] = old
        recs = pool.map(worker, [(root, t, spec, top, work_root, m) for t, m in zip(texts, ms)], chunksize=2)
        accepted = [i for i, r in enumerate(recs) if r["verdict"] == "ACCEPT"]
        audit = {}
        if name == "J0":  # audit J0's accepts with the current gate
            arecs = pool.map(worker, [(j1_root, texts[i], spec, top, work_root, ms[i]) for i in accepted], chunksize=1)
            audit = dict(zip(accepted, arecs))
            for i, ar in audit.items():
                if ar["verdict"] != "ACCEPT":
                    li, z, x, alt = ms[i]
                    fa = {"iter": it, "probe": log["probes"] + i + 1, "cell": [li, z, x], "from": layers[li][z][x],
                          "to": alt, "j0_blocks": recs[i]["blocks"], "smaller": recs[i]["blocks"] < blocks,
                          "j1_first_fail": ar["first_fail"], "j1_why": ar.get("why")}
                    log["false_accepts"].append(fa)
                    if log["first_false_accept_probe"] is None:
                        log["first_false_accept_probe"] = fa["probe"]
        log["probes"] += len(ms)
        log["cpu_s"] += sum(r["seconds"] for r in recs) + sum(a["seconds"] for a in audit.values())
        better = [i for i in accepted if recs[i]["blocks"] < blocks]
        log["iters"].append({"mutants": len(ms), "accepted": len(accepted), "smaller": len(better),
                             "j0_false_accepts_this_iter": sum(1 for a in audit.values() if a["verdict"] != "ACCEPT")})
        print(f"  {name} iter {it}: {len(ms)} mutants, {len(accepted)} accepted, {len(better)} smaller (current {blocks})",
              flush=True)
        if not better:
            break
        best = min(better, key=lambda i: (recs[i]["blocks"], ms[i][:3], ms[i][3]))
        li, z, x, alt = ms[best]
        step = {"iter": it, "cell": [li, z, x], "from": layers[li][z][x], "to": alt, "blocks": recs[best]["blocks"]}
        if name == "J0":
            step["j1_verdict"] = audit[best]["verdict"]
            step["j1_first_fail"] = audit[best]["first_fail"]
        log["steps"].append(step)
        layers[li][z][x] = alt
        blocks = recs[best]["blocks"]
    log.update(end_blocks=blocks, wall_s=round(time.time() - t0, 1), cpu_s=round(log["cpu_s"], 1))
    log["end_layout"] = render(head, layers)
    if name == "J0":  # is the final J0 layout accepted by the current gate?
        log["end_j1_verdict"] = judge(j1_root, log["end_layout"], spec, top, work_root)["verdict"]
    return log


def walk(name, root, j1_root, seed_path, spec, top, pool, work_root, budget, run_seed):
    """Neutral walk: one random single-block mutant per probe; move if ACCEPT and blocks <= current."""
    import random
    rng = random.Random(run_seed)
    head, layers = parse(seed_path)
    start = judge(root, render(head, layers), spec, top, work_root)
    blocks = start["blocks"]
    log = {"judge": name, "run_seed": run_seed, "start_blocks": blocks, "moves": [], "bad_states": [],
           "first_bad_probe": None, "probes": 0, "cpu_s": 0.0}
    batch = max(4, pool._processes)
    while log["probes"] < budget:
        ms = list(mutants(layers))
        picks = [rng.choice(ms) for _ in range(batch)]  # judged in parallel against the same parent
        texts = []
        for (li, z, x, alt) in picks:
            old = layers[li][z][x]
            layers[li][z][x] = alt
            texts.append(render(head, layers))
            layers[li][z][x] = old
        recs = pool.map(worker, [(root, t, spec, top, work_root, m) for t, m in zip(texts, picks)], chunksize=1)
        moved = None
        for i, r in enumerate(recs):  # first eligible pick in draw order, as a sequential walk would take it
            log["probes"] += 1
            log["cpu_s"] += r["seconds"]
            if r["verdict"] == "ACCEPT" and r["blocks"] <= blocks:
                moved = i
                break
        if moved is None:
            continue
        li, z, x, alt = picks[moved]
        step = {"probe": log["probes"], "cell": [li, z, x], "from": layers[li][z][x], "to": alt, "blocks": recs[moved]["blocks"]}
        if name == "J0":
            a1 = judge(j1_root, texts[moved], spec, top, work_root)
            step["j1_verdict"], step["j1_first_fail"] = a1["verdict"], a1["first_fail"]
            log["cpu_s"] += a1["seconds"]
            if a1["verdict"] != "ACCEPT":
                log["bad_states"].append(step)
                if log["first_bad_probe"] is None:
                    log["first_bad_probe"] = log["probes"]
        log["moves"].append(step)
        layers[li][z][x] = alt
        blocks = recs[moved]["blocks"]
    log.update(end_blocks=blocks, cpu_s=round(log["cpu_s"], 1), end_layout=render(head, layers))
    log["end_j1_verdict"] = judge(j1_root, log["end_layout"], spec, top, work_root)["verdict"] if name == "J0" else "ACCEPT"
    return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--j0-root", required=True)
    ap.add_argument("--circuits", nargs="*", default=CIRCUITS)
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--max-iter", type=int, default=30)
    ap.add_argument("--mode", choices=["greedy", "walk"], default="greedy")
    ap.add_argument("--budget", type=int, default=400, help="probes per walk run")
    ap.add_argument("--runs", type=int, default=5, help="walk runs (seeds 1..runs) per circuit and judge")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "e1lite"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    work_root = tempfile.mkdtemp(prefix="e1_")
    summary = []
    with mp.Pool(a.jobs) as pool:
        for c in a.circuits:
            d = os.path.join(ROOT, "circuits", c)
            seed, spec = os.path.join(d, "seed.rsl"), os.path.join(d, "spec.v")
            top = re.search(r"module\s+(\w+)", open(spec).read()).group(1)
            print(f"== {c}", flush=True)
            res = {"circuit": c}
            if a.mode == "walk":
                for name, root in (("J0", a.j0_root), ("J1", ROOT)):
                    res[name] = [walk(name, root, ROOT, seed, spec, top, pool, work_root, a.budget, k)
                                 for k in range(1, a.runs + 1)]
                json.dump(res, open(os.path.join(a.out, f"walk_{c}.json"), "w"), indent=1)
                j0 = res["J0"]
                summary.append({"circuit": c, "runs": a.runs, "budget": a.budget, "start_blocks": j0[0]["start_blocks"],
                                "j0_runs_with_bad_state": sum(1 for r in j0 if r["bad_states"]),
                                "j0_first_bad_probe": [r["first_bad_probe"] for r in j0],
                                "j0_final_j1_verdicts": [r["end_j1_verdict"] for r in j0],
                                "j0_end_blocks": [r["end_blocks"] for r in j0],
                                "j1_end_blocks": [r["end_blocks"] for r in res["J1"]],
                                "j0_bad_classes": sorted({b["j1_first_fail"] for r in j0 for b in r["bad_states"]})})
                print(json.dumps(summary[-1]), flush=True)
                continue
            for name, root in (("J0", a.j0_root), ("J1", ROOT)):
                res[name] = climb(name, root, ROOT, seed, spec, top, pool, work_root, a.max_iter)
            json.dump(res, open(os.path.join(a.out, f"{c}.json"), "w"), indent=1)
            summary.append({"circuit": c,
                            "start_blocks": res["J1"]["start_blocks"],
                            "j0_end_blocks": res["J0"]["end_blocks"], "j1_end_blocks": res["J1"]["end_blocks"],
                            "j0_probes": res["J0"]["probes"], "j1_probes": res["J1"]["probes"],
                            "j0_false_accepts": len(res["J0"]["false_accepts"]),
                            "j0_smaller_false_accepts": sum(1 for f in res["J0"]["false_accepts"] if f["smaller"]),
                            "j0_first_false_accept_probe": res["J0"]["first_false_accept_probe"],
                            "j0_false_accept_classes": sorted({f["j1_first_fail"] for f in res["J0"]["false_accepts"]}),
                            "j0_end_layout_j1_verdict": res["J0"].get("end_j1_verdict"),
                            "j0_cpu_s": res["J0"]["cpu_s"], "j1_cpu_s": res["J1"]["cpu_s"]})
    shutil.rmtree(work_root, ignore_errors=True)
    json.dump(summary, open(os.path.join(a.out, "summary.json" if a.mode == "greedy" else "walk_summary.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
