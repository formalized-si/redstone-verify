#!/usr/bin/env python3
"""Scaling experiment: proof + certificate time vs exhaustive engine simulation time, N-input OR/AND.

  scaling.py <dir-from-gen_wide> [--exhaustive-max 22] -> <dir>/scaling.json
"""
import glob
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
base = sys.argv[1]
exmax = int(sys.argv[sys.argv.index("--exhaustive-max") + 1]) if "--exhaustive-max" in sys.argv else 22
repeat = int(sys.argv[sys.argv.index("--repeat") + 1]) if "--repeat" in sys.argv else 1


def median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if len(xs) % 2 else (xs[len(xs) // 2 - 1] + xs[len(xs) // 2]) / 2
rows = []
for d in sorted(glob.glob(os.path.join(base, "*")), key=lambda p: (re.sub(r"\d", "", os.path.basename(p)), int(re.sub(r"\D", "", os.path.basename(p)) or 0))):
    if not os.path.isdir(d):
        continue
    name = os.path.basename(d)
    n = int(re.sub(r"\D", "", name))
    out = os.path.join(d, "verify.json")
    runs = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "verify.py"), os.path.join(d, "seed.rsl"), "--spec",
                        os.path.join(d, "spec.v"), "--top", name, "--json", out], capture_output=True, text=True)
        runs.append((time.perf_counter() - t0, json.load(open(out))))
    rep = runs[-1][1]
    st = rep["stages"]
    row = {"circuit": name, "n": n, "verdict": rep["verdict"], "blocks": rep["metrics"]["blocks"],
           "prove_s": median([r["stages"]["prove"]["time_s"] for _, r in runs]),
           "certify_s": median([r["stages"]["certify"]["time_s"] for _, r in runs]),
           "prove_certify_s_all": [round(r["stages"]["prove"]["time_s"] + r["stages"]["certify"]["time_s"], 4) for _, r in runs],
           "cnf": st["certify"].get("cnf"), "proof_bytes": st["certify"].get("proof_bytes"),
           "verify_total_s": round(median([t for t, _ in runs]), 3), "load": os.getloadavg()}
    for mpath in sorted(glob.glob(os.path.join(d, "mutants", "*.rsl")))[:1]:
        mo = os.path.join(d, "mutant.json")
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "verify.py"), mpath, "--spec",
                        os.path.join(d, "spec.v"), "--top", name, "--json", mo], capture_output=True, text=True)
        m = json.load(open(mo))
        row["mutant_prove_s"] = m["stages"]["prove"]["time_s"]
        row["mutant_verdict"] = m["verdict"]
        row["mutant_tests_pass"] = m["stages"].get("cosim_redstone", {}).get("tests_vs_spec_pass")
    if n <= exmax:
        t0 = time.perf_counter()
        r = subprocess.run([RSV, "cosim", os.path.join(d, "seed.rsl"), "--backend", "redstone", "--exhaustive"],
                           capture_output=True, text=True)
        row["exhaustive_sim_s"] = round(time.perf_counter() - t0, 3)
        row["exhaustive_vectors"] = len(json.loads(r.stdout)["rows"]) if r.returncode == 0 else None
    rows.append(row)
    print(json.dumps(row), flush=True)
json.dump(rows, open(os.path.join(base, "scaling.json"), "w"), indent=1)
