#!/usr/bin/env python3
"""Replay every input vector of an imported layout on Redstone-Compiler's own simulator (rc_sim) and
on MCHPRS (rsv cosim / rsv osc), side by side with the spec.

  rc_replay.py ENTRY_DIR SPEC TOP        (ENTRY_DIR has io.json, layout.rsi and the tool's .nbt)"""
import glob, json, os, subprocess, sys
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
sys.path.insert(0, W + "/tools")
from verify import simulate  # noqa: E402


def main(d, spec, top):
    io = json.load(open(f"{d}/io.json"))
    nbt = [f for f in glob.glob(f"{d}/*.nbt")][0]
    ins = sorted(io["inputs"])
    outs = sorted(io["outputs"])
    vecs = list(range(1 << len(ins)))
    bench = {"inputs": [io["inputs"][n] for n in ins], "outputs": io["outputs"],
             "add_blocks": io.get("add_blocks", []), "vectors": vecs}
    bp = f"{d}/.bench.json"
    json.dump(bench, open(bp, "w"))
    r = subprocess.run([f"{S}/redstone-compiler/target/release/rc_sim", nbt, bp], capture_output=True, text=True)
    os.remove(bp)
    rc = {row["in"]: row for row in json.loads(r.stdout)["rows"]} if r.returncode == 0 else {}
    sp = simulate([spec], top, ins, outs, f"{S}/t2", vecs)
    eng = {}
    for v in vecs:
        o = subprocess.run([f"{S}/rsvbin", "osc", f"{d}/layout.rsi", "--vector", str(v), "--ticks", "400"],
                           capture_output=True, text=True)
        eng[v] = json.loads(o.stdout) if o.returncode == 0 else {"error": o.stderr.strip()}
    rows = []
    for v in vecs:
        e = eng[v]
        rows.append({"in": {n: v >> i & 1 for i, n in enumerate(ins)},
                     "spec": sp[v],
                     "rc_simulator": rc.get(v, {}).get("out") or rc.get(v, {}).get("error") or r.stderr[-200:],
                     "mchprs_settled": e.get("settled"),
                     "mchprs_oscillating": [(x["type"], x["pos"]) for x in e.get("oscillating", [])]})
    return rows


if __name__ == "__main__":
    for row in main(*sys.argv[1:4]):
        print(json.dumps(row))
