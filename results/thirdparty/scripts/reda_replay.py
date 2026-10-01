#!/usr/bin/env python3
"""Replay all input vectors of a REDA entry on REDA's own simulator (reda_sim), as delivered and with
the given blocks removed (dust that vanilla drops), next to the spec and MCHPRS.

  reda_replay.py ENTRY_DIR SPEC TOP [X,Y,Z ...]"""
import glob, json, os, subprocess, sys
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
sys.path.insert(0, W + "/tools")
from verify import simulate  # noqa: E402

d, spec, top = sys.argv[1:4]
args = sys.argv[4:]
only = None
if args and args[0].startswith("--only="):  # --only=name1+name2,name3 : vectors with exactly these inputs on
    only = [set(g.split("+")) for g in args[0][7:].split(",")]
    args = args[1:]
remove = [[int(v) for v in a.split(",")] for a in args]
io = json.load(open(f"{d}/io.json"))
lit = glob.glob(f"{d}/*.litematic")[0]
ins, outs = sorted(io["inputs"]), sorted(io["outputs"])
vecs = list(range(1 << len(ins))) if only is None else \
    [sum(1 << i for i, n in enumerate(ins) if n in g) for g in only]
sp = simulate([spec], top, ins, outs, f"{S}/t2", vecs)
res = {}
for label, rem in (("as_delivered", []), ("dust_removed", remove)):
    bp = f"{S}/t2/bench_{os.getpid()}.json"
    json.dump({"inputs": [io["inputs"][n] for n in ins], "outputs": io["outputs"], "remove": rem, "vectors": vecs},
              open(bp, "w"))
    r = subprocess.run([f"{S}/REDA/target/release/reda_sim", lit, bp], capture_output=True, text=True)
    res[label] = {row["in"]: row for row in json.loads(r.stdout)["rows"]}
diag = f"{d}/diag_dust_dropped/layout.rsi"
eng = {}
if os.path.exists(diag):
    c = json.loads(subprocess.run([f"{S}/rsvbin", "cosim", diag, "--vectors", ",".join(map(str, vecs))],
                                  capture_output=True, text=True).stdout)
    eng = {row["in"]: row["out"] for row in c["rows"]}
for v in vecs:
    print(json.dumps({"in": {n: v >> i & 1 for i, n in enumerate(ins)}, "spec": sp[v],
                      "reda_sim_as_delivered": res["as_delivered"][v]["out"],
                      "reda_sim_dust_removed": res["dust_removed"][v]["out"],
                      "mchprs_dust_removed": eng.get(v)}))
