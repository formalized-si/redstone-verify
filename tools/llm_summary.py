#!/usr/bin/env python3
"""Summarise LLM design logs (results/llm_design/*.jsonl, one JSON line per evaluated layout)
into results/llm_design/summary.json: per design and role, the smallest accepted layout,
evaluations until the first ACCEPT, and the total number of evaluations."""
import collections
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "results", "llm_design")
out = []
for path in sorted(glob.glob(os.path.join(D, "*.jsonl"))):
    agent = os.path.splitext(os.path.basename(path))[0]
    rows = collections.defaultdict(list)
    for line in open(path):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        rows[(r.get("design"), r.get("role"))].append(r)
    for (design, role), rs in rows.items():
        if design == "probe":  # mechanics probes, logged separately by the agents
            continue
        acc = [r for r in rs if r.get("result") == "ACCEPT"]
        first = next((i + 1 for i, r in enumerate(rs) if r.get("result") == "ACCEPT"), None)
        out.append({"agent": agent, "design": design, "role": role, "total": len(rs), "to_first_accept": first,
                    "verdict": "ACCEPT" if acc else "none", "blocks": min((r["blocks"] for r in acc if r.get("blocks")), default=None),
                    "results": dict(collections.Counter(r.get("result") for r in rs))})
out.sort(key=lambda r: (r["design"] or "", r["role"] or ""))
json.dump(out, open(os.path.join(D, "summary.json"), "w"), indent=1)
for r in out:
    print(r)
