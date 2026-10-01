#!/usr/bin/env python3
"""rtl2mc (NTP17/rtl2mc, scratch copy): synthesize + place/route our specs with its own Python flow
(redstone_pdk.rtl.synthesize, redstone_pdk.router.route: the layout its world exporter writes), and
save the routed blocks as a vanilla structure .nbt plus the tool's source/output positions.

  rtl2mc_export.py OUTDIR circuit..."""
import json, os, shutil, sys
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
R = "<scratch>"
sys.path.insert(0, R)
sys.path.insert(0, S)
from redstone_pdk.rtl import synthesize  # noqa: E402
from redstone_pdk.router import route  # noqa: E402
from nbtwrite import write_structure  # noqa: E402

out = sys.argv[1]
for c in sys.argv[2:]:
    d = f"{out}/{c}"
    os.makedirs(d, exist_ok=True)
    src = open(f"{W}/circuits/{c}/spec.v").read()
    top = src.split("module")[1].split("(")[0].strip()
    open(f"{d}/{c}.sv", "w").write(src)
    cwd = os.getcwd()
    os.chdir(d)
    try:
        g = synthesize([f"{c}.sv"], top, "synth")
        lay = route(g)
    except Exception as e:  # noqa: BLE001
        print(c, "rtl2mc failed:", repr(e)[:300])
        os.chdir(cwd)
        continue
    os.chdir(cwd)
    blocks = {tuple(b["position"]): b["state"] for b in lay["blocks"]}
    mn = [min(p[k] for p in blocks) for k in range(3)]
    rel = {(p[0] - mn[0], p[1] - mn[1], p[2] - mn[2]): (s if ":" in s else "minecraft:" + s) for p, s in blocks.items()}
    write_structure(f"{d}/{c}.nbt", {p: s.replace("minecraft:", "") for p, s in rel.items()})
    shift = lambda p: [p[0] - mn[0], p[1] - mn[1], p[2] - mn[2]]
    json.dump({"offset": mn, "sources": [dict(s, position=shift(s["position"])) for s in lay["sources"]],
               "outputs": [{k: (shift(v) if isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(t, int) for t in v) else v)
                            for k, v in o.items()} for o in lay["outputs"]]},
              open(f"{d}/ports.json", "w"), indent=1, default=str)
    kinds = {}
    for s in rel.values():
        k = s.split("[")[0]
        kinds[k] = kinds.get(k, 0) + 1
    print(c, top, len(rel), "blocks", kinds)
