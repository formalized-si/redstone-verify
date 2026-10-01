#!/usr/bin/env python3
"""Combine the --lean-long reruns of the third-party study into results/thirdparty/summary_leanlong.json.

  merge_leanlong.py

Reads results/thirdparty/runs_*leanlong*/ (one directory per settle limit and Lean time budget, written by
`tools/run_thirdparty.py --lean-long [--max-ticks T] --tag leanlong[<budget>]`). Per entry the row of the attempt with the
largest Lean time budget wins (the stage records `timeout_s`; older runs: a directory name ending in a number N is a budget of N seconds, no number means the default 1800 s; on a tie an ACCEPT wins).
The row gets "max_ticks" (the settle limit of that attempt, None for the default 200) and "lean_budget_s".
tools/thirdparty_report.py reads the file for the table cells; nothing here changes a verdict of the default run.
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_thirdparty import OUT, row  # noqa: E402


def main():
    best = {}
    for d in sorted(glob.glob(os.path.join(OUT, "runs_*leanlong*"))):
        name = os.path.basename(d)
        m = re.fullmatch(r"runs(?:_maxticks(\d+))?_leanlong(\d*)", name)
        if not m:
            continue
        ticks, dir_budget = (int(m.group(1)) if m.group(1) else None), (int(m.group(2)) if m.group(2) else 1800)
        for jp in sorted(glob.glob(os.path.join(d, "*.json"))):
            eid = os.path.basename(jp)[:-5]
            rep = json.load(open(jp))
            lean = rep["stages"].get("lean") or {}
            budget = lean.get("timeout_s", dir_budget)      # the report records its budget; older runs are read from the directory name
            key = (budget, rep["verdict"] == "ACCEPT")      # larger budget wins; on a tie an ACCEPT wins
            if eid not in best or key >= best[eid][0]:
                r = row(eid, rep)
                r.update(max_ticks=ticks, lean_budget_s=budget, lean=lean.get("msg") or "(no Lean stage)")
                best[eid] = (key, r)
    rows = [best[k][1] for k in sorted(best)]
    json.dump(rows, open(os.path.join(OUT, "summary_leanlong.json"), "w"), indent=1)
    for r in rows:
        print(f"{r['entry']:<14} {r['verdict']:<7} max_ticks={r['max_ticks']} lean budget {r['lean_budget_s']} s  {r['lean'][:70]}")


if __name__ == "__main__":
    main()
