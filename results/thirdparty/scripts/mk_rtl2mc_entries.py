#!/usr/bin/env python3
"""circuits_thirdparty/rtl2mc/<c>/ from rtl2mc_export.py output: the routed world as a structure .nbt,
inputs = a test-bench floor lever at rtl2mc's own source position (where its world exporter drives
the input), outputs = rtl2mc's output positions (observer outputs)."""
import json, os, shutil, subprocess, sys
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
sys.path.insert(0, S)
from nbtdump import rd, structure_blocks  # noqa: E402
RTL2MC = "rtl2mc cbe416ddf9f0dcb54b3f58e0dba7d4b569c45797 (redstone_pdk.rtl.synthesize + redstone_pdk.router.route)"

for c in sys.argv[1:]:
    src = f"{S}/rtl2mc_out/{c}"
    ports = json.load(open(f"{src}/ports.json"))
    blocks = structure_blocks(rd(open(f"{src}/{c}.nbt", "rb").read()))[1]
    d = f"{W}/circuits_thirdparty/rtl2mc/{c}"
    os.makedirs(d, exist_ok=True)
    shutil.copy(f"{src}/{c}.nbt", d)
    shutil.copy(f"{src}/ports.json", d)
    shutil.copy(f"{src}/{c}.sv", f"{d}/tool_input.v")
    ins, add = {}, []
    for s in ports["sources"]:
        p = tuple(s["position"])
        below = (p[0], p[1] - 1, p[2])
        if below not in blocks:
            add.append([*below, "minecraft:sandstone"])
        add.append([*p, "minecraft:lever[face=floor,facing=north,powered=false]"])
        ins[s["port"] if s["bit_index"] == 0 else f"{s['port']}{s['bit_index']}"] = list(p)
    outs = {o["port"]: o["position"] for o in ports["outputs"]}
    io = {"name": f"rtl2mc__{c}", "inputs": ins, "outputs": outs, "add_blocks": add,
          "notes": f"{RTL2MC}; routed blocks shifted by -{ports['offset']}; inputs: a floor lever at rtl2mc's source "
                   f"position; outputs: rtl2mc's output positions (observer outputs)."}
    json.dump(io, open(f"{d}/io.json", "w"), indent=1)
    top = open(f"{src}/{c}.sv").read().split("module")[1].split("(")[0].strip()
    json.dump({"tool": "rtl2mc", "kind": "compiled", "spec": f"circuits/{c}/spec.v", "top": top, "circuit": c,
               "tool_input": f"circuits_thirdparty/rtl2mc/{c}/tool_input.v", "io": "tool source/output positions"},
              open(f"{d}/entry.json", "w"), indent=1)
    subprocess.run([sys.executable, f"{W}/tools/import_pack.py", f"{d}/{c}.nbt", "--io", f"{d}/io.json", "-o",
                    f"{d}/layout.rsi"], check=True)
