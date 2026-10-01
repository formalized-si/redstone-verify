#!/usr/bin/env python3
"""att.py design role tool file note  -- run tt.py or verify.py on file and append a log line.
tool = tt | verify.  For verify on cand, the seed is taken from SEED[design]."""
import json, os, re, subprocess, sys
DIR = os.path.dirname(os.path.abspath(__file__))
PROJ = "<repo>"
TT = os.path.join(DIR, "..", "tt.py")
EXPR = {
    "dec2to4": "y0=(1-a1)&(1-a0);y1=(1-a1)&a0;y2=a1&(1-a0);y3=a1&a0",
    "c17": "N22=1-((1-(N1&N3))&(1-(N2&(1-(N3&N6)))));"
           "N23=1-((1-(N2&(1-(N3&N6))))&(1-((1-(N3&N6))&N7)))",
}
SEED = {"dec2to4": os.path.join(DIR, "dec2to4_seed.rsl"), "c17": os.path.join(DIR, "c17_seed.rsl")}
design, role, tool, f, note = sys.argv[1:6]
if len(sys.argv) > 6: EXPR[design] = sys.argv[6]   # probes: explicit expression
f = os.path.abspath(f)
log = os.path.join(DIR, "attempts.jsonl")
n = 1
if os.path.exists(log):
    for line in open(log):
        d = json.loads(line)
        if d["design"] == design and d["role"] == role:
            n += 1
blocks = None; stage = None
if tool == "tt":
    r = subprocess.run(["python3", TT, f, EXPR[design]], capture_output=True, text=True, cwd=PROJ)
    out = r.stdout + r.stderr
    print(out)
    m = re.search(r"blocks=(\d+).*mismatches=(\d+)", out)
    if r.returncode or not m:
        result = "extract_error"; stage = "extract"
    else:
        blocks = int(m.group(1)); result = "ok" if m.group(2) == "0" else "mismatch"
        if result == "mismatch": stage = "truth_table"
else:
    base = os.path.splitext(os.path.basename(f))[0]
    cmd = ["python3", "tools/verify.py", f, "--spec", f"circuits/{design}/spec.v", "--top", design,
           "--keep", os.path.join(DIR, "k_" + base)]
    if role == "cand" and os.path.exists(SEED[design]):
        cmd += ["--seed", SEED[design]]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=PROJ)
    out = r.stdout + r.stderr
    print(out)
    result = "ACCEPT" if "== ACCEPT" in out else "REJECT"
    fm = re.search(r"\[FAIL\] (\w+)", out)
    stage = fm.group(1) if fm else None
    st = subprocess.run([PROJ + "/rsv/target/release/rsv", "stats", f], capture_output=True, text=True)
    try: blocks = json.loads(st.stdout)["blocks"]
    except Exception: pass
rec = {"design": design, "role": role, "attempt": n, "file": f, "tool": tool, "result": result,
       "failed_stage": stage, "blocks": blocks, "note": note}
open(log, "a").write(json.dumps(rec) + "\n")
print("LOGGED", json.dumps(rec))
