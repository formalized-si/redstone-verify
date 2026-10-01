#!/usr/bin/env python3
"""run.py tt|verify <design> <role> <file> <note> [seed]  -- run the tool and append a line to attempts.jsonl"""
import json, os, re, subprocess, sys
G = os.path.dirname(os.path.abspath(__file__))
PCE = "<repo>"
EXPR = {"mux2": "y=b if s else a", "xnor2": "y=not(a^b)", "nand2": "y=not(a and b)",
        "imply2": "y=(not a) or b", "maj3": "y=(a and b) or (a and c) or (b and c)", "xor2": "y=a^b"}
tool, design, role, f, note = sys.argv[1:6]
seed = sys.argv[6] if len(sys.argv) > 6 else None
f = os.path.abspath(f)
log = os.path.join(G, "attempts.jsonl")
n = 1
if os.path.exists(log):
    for line in open(log):
        d = json.loads(line)
        if d["design"] == design and d["role"] == role:
            n += 1
rec = {"design": design, "role": role, "attempt": n, "file": f, "tool": tool}
if tool == "tt":
    r = subprocess.run(["python3", os.path.join(G, "..", "tt.py"), f, EXPR[design]], capture_output=True, text=True)
    out = r.stdout + r.stderr
    print(out)
    m = re.search(r"blocks=(\d+).*mismatches=(\d+)", out)
    if r.returncode or not m:
        rec.update(result="extract_error", failed_stage="extract", blocks=None)
    else:
        rec.update(result="ok" if m.group(2) == "0" else "mismatch", failed_stage=None, blocks=int(m.group(1)))
else:
    base = os.path.splitext(os.path.basename(f))[0]
    js = os.path.join(G, f"k_{base}.json")
    cmd = ["python3", "tools/verify.py", f, "--spec", f"circuits/{design}/spec.v", "--top", design,
           "--keep", os.path.join(G, f"k_{base}"), "--json", js]
    if seed:
        cmd += ["--seed", os.path.abspath(seed)]
    r = subprocess.run(cmd, cwd=PCE, capture_output=True, text=True)
    out = r.stdout + r.stderr
    print(out)
    acc = "== ACCEPT" in out
    failed = None
    for line in out.splitlines():
        mm = re.match(r"\s*\[(FAIL|fail|FAILED|no|x|!!)\]\s+(\w+)", line)
        if mm:
            failed = mm.group(2); break
    if not acc and failed is None:
        for line in out.splitlines():
            mm = re.match(r"\s*\[(\S+)\]\s+(\w+)", line)
            if mm and mm.group(1) != "ok":
                failed = mm.group(2); break
    mb = re.search(r"blocks=(\d+)", out)
    rec.update(result="ACCEPT" if acc else "REJECT", failed_stage=None if acc else (failed or "unknown"),
               blocks=int(mb.group(1)) if mb else None)
rec["note"] = note
open(log, "a").write(json.dumps(rec) + "\n")
print("LOGGED", json.dumps(rec))
