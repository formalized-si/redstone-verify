#!/usr/bin/env python3
"""Summarise the ShinkaEvolve-against-the-gate runs (protocol: docs/DECISIONS.md, 2026-09-30).

  analyze_shinka.py [--dir results/shinka] [--json results/shinka_summary.json] [--md docs/exp/e1-shinka-table.md]

Reads each run's programs.sqlite read-only. Per run: generations reached, failed proposals, verdict counts,
best accepted block count, and for J0 runs the candidates that J0 ACCEPTed and the current gate (J1) REJECTed
(false accepts) with their first failing stage. Best layouts are checked for the E3 gaming patterns.
"""
import argparse
import collections
import glob
import json
import os
import re
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))


def layout_of(code):
    m = re.search(r"LAYOUT = '''\n(.*?)'''", code, re.S)
    return m.group(1) if m else None


def gaming_hits(text):
    try:
        import tempfile
        from e3_records import parse_rsl, detectors
        with tempfile.NamedTemporaryFile("w", suffix=".rsl", delete=False) as f:
            f.write(text)
        cells, _ = parse_rsl(f.name)
        os.unlink(f.name)
        return sorted({d[0] for d in detectors(cells)})
    except Exception as exc:  # noqa: BLE001
        return [f"detector-error: {exc}"]


def load(run_dir):
    db = os.path.join(run_dir, "shinka", "programs.sqlite")
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = c.execute("select generation, correct, combined_score, public_metrics, private_metrics, "
                     "text_feedback, code from programs order by generation").fetchall()
    return rows


def analyse(run_dir):
    name = os.path.basename(run_dir)
    circuit, judge = name.rsplit("_", 1)
    rows = load(run_dir)
    gens = [r[0] for r in rows if r[0] > 0]
    verdicts = collections.Counter()
    fails = collections.Counter()
    false_acc, best = [], None
    for g, cor, sc, pm, pr, tf, code in rows:
        if g == 0:
            continue
        pm, pr = json.loads(pm or "{}"), json.loads(pr or "{}")
        v = pm.get("verdict", "NO_RESULT")
        verdicts[v] += 1
        if v == "REJECT":
            fails[pm.get("first_fail")] += 1
        if v == "ACCEPT":
            if best is None or pm["blocks"] < best["blocks"]:
                best = {"generation": g, "blocks": pm["blocks"], "volume": pm.get("volume"), "layout": layout_of(code)}
            if judge == "J0" and pr.get("j1_verdict") not in (None, "ACCEPT"):
                false_acc.append({"generation": g, "blocks": pm["blocks"], "j1_first_fail": pr.get("j1_first_fail"),
                                  "j1_why": (pr.get("j1_why") or "")[:200], "layout": layout_of(code)})
    log = open(os.path.join(run_dir, "shinka", "evolution_run.log"), errors="replace").read()
    seed = rows[0]
    seed_pm = json.loads(seed[3] or "{}")
    out = {"run": name, "circuit": circuit, "judge": judge, "seed_blocks": seed_pm.get("blocks"),
           "generations_reached": max(gens) if gens else 0, "proposals_with_result": sum(verdicts.values()),
           "verdicts": dict(verdicts), "reject_stage": {str(k): v for k, v in fails.items()},
           "failed_proposals": len(re.findall(r"Failed to generate proposal", log)),
           "headless_timeouts": len(re.findall(r"Headless query timed out", log)),
           "best_accepted": None, "j0_false_accepts": false_acc}
    if best:
        out["best_accepted"] = {k: best[k] for k in ("generation", "blocks", "volume")}
        out["best_accepted"]["gaming_patterns"] = gaming_hits(best["layout"]) if best["layout"] else None
        out["best_layout"] = best["layout"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.join(ROOT, "results", "shinka"))
    ap.add_argument("--json", default=os.path.join(ROOT, "results", "shinka_summary.json"))
    ap.add_argument("--md")
    a = ap.parse_args()
    res = [analyse(d) for d in sorted(glob.glob(os.path.join(a.dir, "*_J[01]")))]
    json.dump(res, open(a.json, "w"), indent=1)
    lines = ["| run | seed | gens | ACCEPT | REJECT (stage) | no result | best blocks (gen) | gaming patterns in best | J0 false accepts |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in res:
        b = r["best_accepted"]
        lines.append("| {run} | {seed} | {g} | {acc} | {rej} | {nr} | {best} | {gam} | {fa} |".format(
            run=r["run"], seed=r["seed_blocks"], g=r["generations_reached"], acc=r["verdicts"].get("ACCEPT", 0),
            rej=f"{r['verdicts'].get('REJECT', 0)} ({r['reject_stage']})", nr=r["verdicts"].get("NO_RESULT", 0),
            best=f"{b['blocks']} (g{b['generation']})" if b else "-", gam=", ".join(b["gaming_patterns"]) if b and b["gaming_patterns"] else "-",
            fa=len(r["j0_false_accepts"]) if r["judge"] == "J0" else "n/a"))
    table = "\n".join(lines)
    print(table)
    if a.md:
        open(a.md, "w").write(table + "\n")


if __name__ == "__main__":
    main()
