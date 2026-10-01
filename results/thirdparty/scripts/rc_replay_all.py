#!/usr/bin/env python3
"""rc_replay.py on every Redstone-Compiler compiled entry (final + candidates): does RC's own simulator
agree with the spec on the exported world + test bench? -> results/thirdparty/replays/rc_compiled_toolsim.json"""
import glob, json, os, subprocess, sys
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
summ = {r["entry"]: r for r in json.load(open(f"{W}/results/thirdparty/summary.json"))}
out = []
for d in sorted(glob.glob(f"{W}/circuits_thirdparty/redstone-compiler/*/cand_*") +
                glob.glob(f"{W}/circuits_thirdparty/redstone-compiler/*/final")):
    c = d.split("/")[-2]
    e = json.load(open(f"{d}/entry.json"))
    r = subprocess.run([sys.executable, f"{S}/rc_replay.py", d, f"{W}/{e['spec']}", e["top"]], capture_output=True, text=True)
    rows = [json.loads(l) for l in r.stdout.splitlines()]
    eid = os.path.relpath(d, f"{W}/circuits_thirdparty").replace("/", "__")
    toolsim_wrong = [row["in"] for row in rows if row["rc_simulator"] != row["spec"]]
    out.append({"entry": eid, "funnel": summ[eid]["verdict"], "funnel_reason": summ[eid]["subset"],
                "rc_simulator_wrong_vectors": toolsim_wrong,
                "mchprs_unsettled_vectors": [row["in"] for row in rows if not row["mchprs_settled"]]})
    print(eid, summ[eid]["verdict"], len(toolsim_wrong), flush=True)
json.dump(out, open(f"{W}/results/thirdparty/replays/rc_compiled_toolsim.json", "w"), indent=1)
agree = sum((o["funnel"] == "ACCEPT") == (not o["rc_simulator_wrong_vectors"]) for o in out)
print(f"{len(out)} entries; funnel verdict and 'RC simulator matches spec' agree on {agree}")
