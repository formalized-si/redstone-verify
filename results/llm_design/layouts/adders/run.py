#!/usr/bin/env python3
"""run.py design role attempt file tool note [seedfile]  -- run tt or verify, print output, log JSON line."""
import json, os, re, subprocess, sys
D = os.path.dirname(os.path.abspath(__file__))
PROJ = "<repo>"
EXPR = {"half_adder": "s=a^b;c=a&b", "full_adder": "s=a^b^cin;cout=(a&b)|(a&cin)|(b&cin)"}
design, role, attempt, f, tool, note = sys.argv[1:7]
seed = sys.argv[7] if len(sys.argv) > 7 else None
path = os.path.join(D, f)
blocks = None; stage = None
if tool == "tt":
    r = subprocess.run(["python3", os.path.join(D, "..", "tt.py"), path, os.environ.get("EXPR", EXPR[design])], capture_output=True, text=True, cwd=PROJ)
    out = r.stdout + r.stderr
    m = re.search(r"blocks=(\d+).*mismatches=(\d+)", out)
    if m:
        blocks = int(m.group(1)); result = "ok" if m.group(2) == "0" else "mismatch"
    else:
        result = "extract_error"; stage = "extract"
else:
    cmd = ["python3", "tools/verify.py", path, "--spec", f"circuits/{design}/spec.v", "--top", design,
           "--keep", os.path.join(D, "k_" + f.replace(".rsl", ""))]
    if seed:
        cmd += ["--seed", os.path.join(D, seed)]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=PROJ)
    out = r.stdout + r.stderr
    result = "ACCEPT" if "== ACCEPT" in out else "REJECT"
    m = re.search(r"\[FAIL\] (\S+)", out)
    stage = m.group(1) if m else None
    m = re.search(r"blocks=(\d+)", out)
    blocks = int(m.group(1)) if m else None
print(out)
rec = {"design": design, "role": role, "attempt": int(attempt), "file": f, "tool": tool, "result": result,
       "failed_stage": stage, "blocks": blocks, "note": note}
open(os.path.join(D, "attempts.jsonl"), "a").write(json.dumps(rec) + "\n")
print("LOGGED:", json.dumps(rec))
