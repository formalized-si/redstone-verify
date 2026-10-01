#!/usr/bin/env python3
"""Compare lamp states read back from vanilla Minecraft (rsshots probe file) with the spec
(Icarus Verilog) and with the MCHPRS vanilla-port engine.

  mc_check.py DIR      (DIR has manifest.json from mc_script.py and probe.txt from the mod)
  -> DIR/summary.json, one line per layout
"""
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from verify import simulate  # noqa: E402

d = sys.argv[1]
manifest = json.load(open(os.path.join(d, "manifest.json")))
probes = {}
for line in open(os.path.join(d, "probe.txt")):
    if line.startswith("#") or "\t" not in line:
        continue
    label, state = line.rstrip("\n").split("\t")
    lay, vec, lamp = label.split("|")
    probes.setdefault(lay, {}).setdefault(int(vec), {})[lamp] = int("lit=true" in state)

rows = []
for m in manifest:
    lay = m["layout"]
    circ = os.path.join(ROOT, os.path.dirname(lay).replace("/mutants", ""))
    spec = os.path.join(circ, "spec.v")
    top = re.search(r"module\s+(\w+)", open(spec).read()).group(1)
    got = probes.get(lay, {})
    with tempfile.TemporaryDirectory() as w:
        tab = simulate([spec], top, m["inputs"], m["outputs"], w, sorted(got)) if got else {}
    vs_spec = [v for v in got if got[v] != tab[v]]
    vs_engine = [v for v in got if str(v) in m["engine"] and got[v] != m["engine"][str(v)]]
    rows.append({"layout": lay, "vectors": len(got), "exhaustive": len(got) == 2 ** len(m["inputs"]),
                 "vanilla_vs_spec_mismatch": sorted(vs_spec), "vanilla_vs_mchprs_mismatch": sorted(vs_engine),
                 "missing": sorted(set(m["vectors"]) - set(got))})
    r = rows[-1]
    print(f"{lay:<48} {r['vectors']:>3} vectors{' (all)' if r['exhaustive'] else '      '}  "
          f"vs spec: {len(vs_spec)} differ  vs MCHPRS: {len(vs_engine)} differ"
          + (f"  missing {r['missing']}" if r["missing"] else ""))
json.dump(rows, open(os.path.join(d, "summary.json"), "w"), indent=1)
