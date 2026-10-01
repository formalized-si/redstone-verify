#!/usr/bin/env python3
"""Per-tick trace of raw third-party layouts, starting at placement.

  mc_thirdparty_ring.py GEN_DIR OUT_DIR [--ticks N | --free SAMPLES]

GEN_DIR holds script.txt and manifest.json written by tools/mc_thirdparty.py. The new script keeps its
preamble and the placement of every oscillating layout (Redstone-Compiler "final"), then steps one tick
at a time and probes every component (ring|LAYOUT|tick|x,y,z). This shows whether the ring starts, how
long it runs and whether the torch burns out. The result is OUT_DIR/ring_script.txt.

With --free the server runs at normal speed instead (no /tick freeze, no stepping) and the components are
read every 10 client ticks (free|LAYOUT|sample|x,y,z). This checks that stepping does not change burnout.
"""
import argparse
import json
import os

ap = argparse.ArgumentParser()
ap.add_argument("gen_dir")
ap.add_argument("out_dir")
ap.add_argument("--ticks", type=int, default=240)
ap.add_argument("--free", type=int, default=0)
a = ap.parse_args()

script = open(os.path.join(a.gen_dir, "script.txt")).read().split("\n")
manifest = {m["layout"]: m for m in json.load(open(os.path.join(a.gen_dir, "manifest.json")))}
first = next(i for i, l in enumerate(script) if l.startswith("mark layout "))
out = script[:first]
i = first
while i < len(script):
    if not script[i].startswith("mark layout "):
        i += 1
        continue
    lay = script[i][len("mark layout "):]
    j = i
    while not script[j].startswith("cmd tick step 40"):
        j += 1
    m = manifest[lay]
    if m["oscillation_sampled"]:
        out += script[i:j]
        ox, oy, oz = m["offset"]
        cells = [p for p, st in m["components"] if not st.startswith("minecraft:lever")]
        if a.free:
            out += ["cmd tick unfreeze", f"mark free {lay}"]
            for t in range(a.free):
                out.append("wait 10")
                out += ["probe free|%s|%d|%d,%d,%d %d %d %d" % ((lay, t) + tuple(p) + (ox + p[0], oy + p[1], oz + p[2]))
                        for p in cells]
            out.append("cmd tick freeze")
            i = j
            continue
        out.append(f"mark ring {lay}")
        for t in range(a.ticks):
            out += ["cmd tick step 1", "wait 3"]
            out += ["probe ring|%s|%d|%d,%d,%d %d %d %d" % ((lay, t) + tuple(p) + (ox + p[0], oy + p[1], oz + p[2]))
                    for p in cells]
    i = j
out += ["cmd tick unfreeze", "quit"]
os.makedirs(a.out_dir, exist_ok=True)
open(os.path.join(a.out_dir, "ring_script.txt"), "w").write("\n".join(out) + "\n")
print(f"{len(out)} lines -> {a.out_dir}/ring_script.txt")
