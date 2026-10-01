#!/usr/bin/env python3
"""Summarise the Lean stage of the gate from the suite's reports (results/circuits__*.rsl.json).

Writes results/lean_gate.json: per layout the route (kernel / bv_decide), the Lean time and the verdict,
plus the Lean stage's share of the suite's total stage time. Run it right after `make suite`.
"""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows, lean_s, total_s = [], 0.0, 0.0
for p in sorted(glob.glob(os.path.join(ROOT, "results", "circuits__*.rsl.json"))):
    rep = json.load(open(p))
    st = rep["stages"]
    total_s += sum(s.get("time_s", 0) for s in st.values())
    if "lean" not in st:
        continue
    le = st["lean"]
    lean_s += le.get("time_s", 0)
    layout = rep["layout"]
    if "/circuits/" in layout:
        layout = "circuits/" + layout.split("/circuits/", 1)[1]
    rows.append({"layout": layout, "circuit": layout.split("/")[1],
                 "mutant": "/mutants/" in layout, "accepted": rep["verdict"] == "ACCEPT",
                 "route": le.get("route"), "seconds": le.get("lean_s"), "proved": le["ok"],
                 "axioms": le.get("axioms")})
out = {"layouts": rows, "lean_seconds": round(lean_s, 1), "total_seconds": round(total_s, 1)}
json.dump(out, open(os.path.join(ROOT, "results", "lean_gate.json"), "w"), indent=1)
print(f"{len(rows)} reports with a lean stage; lean {lean_s:.0f} s of {total_s:.0f} s")
