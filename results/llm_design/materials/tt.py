#!/usr/bin/env python3
"""tt.py layout.rsl [expr]  -- print the engine truth table (vanilla-port backend); with a python
expression over input names per output (e.g. 'y=a^b;c=a&b') also report mismatches."""
import json, subprocess, sys
import os
RSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "rsv", "target", "release", "rsv")
lay = sys.argv[1]
r = subprocess.run([RSV, "cosim", lay], capture_output=True, text=True)
if r.returncode:
    print(r.stderr.strip()); sys.exit(1)
c = json.loads(r.stdout)
ins, outs = c["inputs"], c["outputs"]
want = {}
if len(sys.argv) > 2:
    for part in sys.argv[2].split(";"):
        k, v = part.split("=", 1); want[k.strip()] = v
bad = 0
for row in c["rows"]:
    env = {n: (row["in"] >> k) & 1 for k, n in enumerate(ins)}
    got = row["out"]
    exp = {o: int(bool(eval(want[o], {}, env))) for o in want}
    miss = [o for o in exp if exp[o] != got[o]]
    bad += bool(miss)
    if len(c["rows"]) <= 32 or miss:
        print(" ".join(f"{n}={env[n]}" for n in ins), "|", " ".join(f"{o}={got[o]}" for o in outs),
              f"settle={row['settle_ticks']}", "MISMATCH " + ",".join(miss) if miss else "")
st = json.loads(subprocess.run([RSV, "stats", lay], capture_output=True, text=True).stdout)
print(f"blocks={st['blocks']} volume={st['volume']} bbox={st['bbox']} {st['by_type']}  mismatches={bad}")
