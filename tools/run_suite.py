#!/usr/bin/env python3
"""Run the verification funnel on every circuit and check the expected verdicts.

  circuits/<c>/spec.v            frozen spec (first module = top)
  circuits/<c>/seed.rsl          must ACCEPT
  circuits/<c>/cand_*.rsl        must ACCEPT and use fewer blocks than the seed
  circuits/<c>/mutants/*.rsl     must REJECT (negative controls: if one is accepted, the gate is broken)
"""
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
rows, bad = [], 0
for spec in sorted(glob.glob(os.path.join(ROOT, "circuits", "*", "spec.v"))):
    d = os.path.dirname(spec)
    top = re.search(r"module\s+(\w+)", open(spec).read()).group(1)
    seed = os.path.join(d, "seed.rsl")
    if not os.path.exists(seed):
        rows.append((os.path.relpath(d, ROOT) + "/", "-", "-", "skipped", "no seed.rsl yet"))
        continue
    jobs = [(seed, "ACCEPT", None)]
    jobs += [(c, "ACCEPT", seed) for c in sorted(glob.glob(os.path.join(d, "cand_*.rsl")))]
    jobs += [(m, "REJECT", None) for m in sorted(glob.glob(os.path.join(d, "mutants", "*.rsl")))]
    for lay, want, s in jobs:
        rel = os.path.relpath(lay, ROOT)
        out = os.path.join(ROOT, "results", rel.replace("/", "__") + ".json")
        cmd = [sys.executable, os.path.join(ROOT, "tools", "verify.py"), lay, "--spec", spec, "--top", top, "--json", out]
        if s:
            cmd += ["--seed", s]
        if os.path.exists(out):
            os.remove(out)  # never read a verdict left over from an earlier run
        r = subprocess.run(cmd, capture_output=True, text=True)
        rep = json.load(open(out)) if os.path.exists(out) else None
        if rep is None or r.returncode != (0 if rep["verdict"] == "ACCEPT" else 1):
            bad += 1
            rows.append((rel, want, "ERROR", "UNEXPECTED", (r.stderr.strip().splitlines() or ["no report"])[-1][:80]))
            continue
        got = rep["verdict"]
        note = ""
        if got == "ACCEPT" and s:
            vs = rep["vs_seed"]["blocks"]
            if vs[1] >= vs[0]:
                got, note = "NO-GAIN", f"blocks {vs[0]}->{vs[1]}"
            else:
                note = f"blocks {vs[0]}->{vs[1]}"
        if want == "REJECT":
            st = rep["stages"]
            tests = [st[k].get("tests_vs_spec_pass") for k in ("cosim_redstone",) if k in st]
            cex = st.get("prove", {}).get("counterexample")
            note = ("tests PASS, proof FAILS" if tests and tests[0] else "tests fail too") + \
                   (f"; cex {','.join(k + '=' + str(v) for k, v in cex.items() if v) or 'all 0'}" if cex is not None else "")
        ok = got == want
        bad += not ok
        rows.append((rel, want, got, "ok" if ok else "UNEXPECTED", note))
w = max(len(r[0]) for r in rows)
for r in rows:
    print(f"{r[0]:<{w}}  want {r[1]:<6}  got {r[2]:<7}  {r[3]:<10}  {r[4]}")
n = sum(1 for r in rows if r[3] != "skipped")
print(f"\n{n - bad}/{n} as expected")
sys.exit(1 if bad else 0)
