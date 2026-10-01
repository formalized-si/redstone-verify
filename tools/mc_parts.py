#!/usr/bin/env python3
"""Script for the rsshots client mod: photographs of the computer parts in vanilla Minecraft.

  mc_parts.py build [--out DIR]   -> DIR/script.txt, DIR/manifest.json
  mc_parts.py check DIR           -> lamp states read from the game after every step (DIR/probe.txt)

Parts: ALU4 and ALU8 (one addition), the two-digit seven-segment display (byte 0x42), the RS latch
(set, then release: the bit is kept) and the 2-bit counter (three rising edges). Every layout stands
far from the others, so no neighbour is in the picture. Each step is a lever vector applied by real
lever uses; the lamps are probed after it and one screenshot per requested view is taken.
"""
import json
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from mc_script import RSV, Y0, camera, rank  # noqa: E402

GAP = 200
Z0 = 2000          # far from everything that earlier oracle runs placed in the world
WAIT = 160         # client ticks after each lever change (8 s; the slowest settle is about 4 s)

def whole(zoom, step=None):
    return dict(kind="whole", zoom=zoom, step=step)


def close(target, yaw, pitch, dist, step=None):
    return dict(kind="close", target=target, yaw=yaw, pitch=pitch, dist=dist, step=step)


# name, layout, lever vectors applied in turn (bit k = k-th input in sorted order), shots (after the
# given step, default the last; close-up targets are in layout coordinates)
PARTS = [
    dict(name="alu4", layout="circuits/alu4/seed.rsl", steps=[107], shots=[whole(1.25), whole(1.6)]),
    dict(name="alu8", layout="circuits/alu8/seed.rsl", steps=[14180], shots=[whole(1.25), whole(1.6)]),
    dict(name="sevenseg2", layout="circuits/sevenseg2/seed.rsl", steps=[66],
         shots=[whole(1.25), close((47, 3, 13), 180, 62, 16)]),
    dict(name="rs_latch", layout="seq/rs_latch.rsl", steps=[2, 0], shots=[whole(1.0, 0), whole(1.0, 1)]),
    dict(name="counter2", layout="seq/counter2.rsl", steps=[1, 0, 1, 0, 1], shots=[whole(1.0), whole(1.3)]),
]


def blocks(layout):
    return json.loads(subprocess.run([RSV, "blocks", os.path.join(ROOT, layout)], capture_output=True,
                                     text=True, check=True).stdout)


def close_camera(x0, z0, target, yaw, pitch, dist):
    tx, ty, tz = x0 + target[0], Y0 + target[1], z0 + target[2]
    p, yr = math.radians(pitch), math.radians(yaw)
    dx, dy, dz = -math.sin(yr) * math.cos(p), -math.sin(p), math.cos(yr) * math.cos(p)
    return tx - dx * dist, ty - dy * dist, tz - dz * dist, yaw, pitch


def build(out):
    os.makedirs(out, exist_ok=True)
    items, x = [], 0
    for part in PARTS:
        b = blocks(part["layout"])
        w, h, d = b["bbox"]
        items.append(dict(part, x0=x, z0=Z0, bbox=b["bbox"], blocks=b["blocks"], levers=b["levers"], lamps=b["lamps"]))
        x += w + GAP
    S = ["hud off", "fov 50", "cmd gamemode spectator", "cmd time set 6000", "cmd gamerule doDaylightCycle false",
         "cmd weather clear", "cmd gamerule doWeatherCycle false", "cmd gamerule doMobSpawning false",
         "cmd kill @e[type=!player]", "cmd tick rate 20"]
    for it in items:
        w, h, d = it["bbox"]
        S.append(f"cmd forceload add {it['x0'] - 8} {it['z0'] - 8} {it['x0'] + w + 8} {it['z0'] + d + 8}")
    S.append("wait 40")
    for it in items:
        w, h, d = it["bbox"]
        x0, z0 = it["x0"], it["z0"]
        S.append(f"cmd fill {x0 - 3} {Y0 - 1} {z0 - 3} {x0 + w + 2} {Y0 - 1} {z0 + d + 2} minecraft:smooth_stone")
        S.append(f"cmd fill {x0 - 3} {Y0} {z0 - 3} {x0 + w + 2} {Y0 + h + 2} {z0 + d + 2} minecraft:air")
        for bx, by, bz, st in sorted(it["blocks"], key=lambda blk: (blk[1], rank(blk[3]))):
            S.append(f"cmd setblock {x0 + bx} {Y0 + by} {z0 + bz} {st}")
    S.append("wait 20")
    for it in items:   # a fresh comparator computes nothing until it is used twice
        for bx, by, bz, st in it["blocks"]:
            if st.startswith("minecraft:comparator"):
                S += [f"use {it['x0'] + bx} {Y0 + by} {it['z0'] + bz}"] * 2
    S.append("wait 60")
    manifest = []
    for it in items:
        x0, z0 = it["x0"], it["z0"]
        world = lambda p: (x0 + p[0], Y0 + p[1], z0 + p[2])
        names = sorted(it["levers"])
        w, h, d = it["bbox"]
        S.append(f"mark layout {it['layout']}")
        cur, shots = 0, []
        for k, vec in enumerate(it["steps"]):
            for bit, nm in enumerate(names):
                if (cur ^ vec) >> bit & 1:
                    S.append("use %d %d %d" % world(it["levers"][nm]))
            cur = vec
            S.append(f"wait {WAIT}")
            for lamp, p in sorted(it["lamps"].items()):
                S.append("probe %s|%d|%s %d %d %d" % ((it["layout"], k, lamp) + world(p)))
            for sh in it["shots"]:
                if (len(it["steps"]) - 1 if sh["step"] is None else sh["step"]) != k:
                    continue
                if sh["kind"] == "whole":
                    cam = camera(x0, z0, w, h, d, yaw=180.0, pitch=55.0, zoom=sh["zoom"])
                    tag = f"parts_{it['name']}_z{int(sh['zoom'] * 100)}" + (f"_s{k}" if sh["step"] is not None else "")
                else:
                    cam = close_camera(x0, z0, sh["target"], sh["yaw"], sh["pitch"], sh["dist"])
                    tag = f"parts_{it['name']}_close"
                S += ["cmd tp @s %.2f %.2f %.2f %s %s" % cam, "wait 40", f"shot {tag}"]
                shots.append(tag)
        expected = None
        if it["layout"].startswith("circuits/"):
            r = subprocess.run([RSV, "cosim", os.path.join(ROOT, it["layout"]), "--vectors",
                                ",".join(map(str, it["steps"]))], capture_output=True, text=True, check=True)
            expected = {str(row["in"]): row["out"] for row in json.loads(r.stdout)["rows"]}
        manifest.append({"layout": it["layout"], "name": it["name"], "offset": [x0, Y0, z0], "bbox": it["bbox"],
                         "inputs": names, "outputs": sorted(it["lamps"]), "steps": it["steps"], "shots": shots,
                         "engine": expected})
    S.append("quit")
    open(os.path.join(out, "script.txt"), "w").write("\n".join(S) + "\n")
    json.dump(manifest, open(os.path.join(out, "manifest.json"), "w"), indent=1)
    print(f"{len(items)} layouts, {len(S)} script lines -> {out}")


def check(d):
    manifest = json.load(open(os.path.join(d, "manifest.json")))
    got = {}
    for line in open(os.path.join(d, "probe.txt")):
        if line.startswith("#") or "\t" not in line:
            continue
        label, state = line.rstrip("\n").split("\t")
        lay, k, lamp = label.split("|")
        got.setdefault(lay, {}).setdefault(int(k), {})[lamp] = int("lit=true" in state)
    bad = 0
    for m in manifest:
        g = got.get(m["layout"], {})
        print(m["name"])
        for k, vec in enumerate(m["steps"]):
            row = g.get(k, {})
            lit = " ".join(f"{n}={row[n]}" for n in m["outputs"] if n in row)
            note = ""
            if m["engine"] is not None:
                ref = m["engine"][str(vec)]
                ok = all(row.get(n) == ref[n] for n in ref)
                bad += not ok
                note = "  == MCHPRS" if ok else "  != MCHPRS"
            print(f"  step {k} vector {vec:>6}: {lit}{note}")
    print("mismatches against MCHPRS:", bad)
    return bad


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "build":
        out = os.path.join(ROOT, "results", "computer_parts", "mc")
        if "--out" in sys.argv:
            out = sys.argv[sys.argv.index("--out") + 1]
        build(out)
    elif len(sys.argv) == 3 and sys.argv[1] == "check":
        sys.exit(1 if check(sys.argv[2]) else 0)
    else:
        print(__doc__)
        sys.exit(2)
