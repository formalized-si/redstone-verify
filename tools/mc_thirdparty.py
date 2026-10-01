#!/usr/bin/env python3
"""Vanilla-Minecraft oracle for third-party layouts (findings F1 and F3, results/thirdparty/summary.md).

  mc_thirdparty.py [--out DIR] [--tick-rate R] ENTRY_DIR...
  -> DIR/script.txt (for the rsshots mod, tools/mcshots) and DIR/manifest.json (for tools/mc_thirdparty_check.py)

ENTRY_DIR is a directory of circuits_thirdparty/ with layout.rsi and io.json. Unlike tools/mc_script.py
(which places the MCHPRS-settled world from `rsv blocks`), the blocks here are the raw states of the
third-party structure file plus the test bench of io.json, placed as they are: nothing is repaired, unsupported
dust included. rsv cannot build such a world (it does not settle, or a component has no support).

The script freezes the server (/tick freeze), places the blocks, and reads them back before any tick
(blk0), after 40 ticks (blk1) and after the last vector (blk2), so a block that vanilla removes shows up as air. Layouts marked as
oscillating are then sampled tick by tick (osc). Every input vector is reached by real lever uses;
outputs are probed after the settle time of the comparison engine and again 40 ticks later (vec).
"""
import argparse
import base64
import gzip
import json
import math
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from mc_script import Y0, camera, camera_fit_box, rank  # noqa: E402

RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
BASE = (3000, 3000)
COMPONENTS = ("redstone_wire", "redstone_torch", "redstone_wall_torch", "repeater", "comparator",
              "redstone_lamp", "lever")


def read_nbt(data):
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    pos = [0]

    def take(n):
        b = data[pos[0]:pos[0] + n]
        pos[0] += n
        return b

    def string():
        return take(struct.unpack(">H", take(2))[0]).decode("utf-8", "replace")

    def payload(t):
        if t == 1:
            return struct.unpack(">b", take(1))[0]
        if t == 2:
            return struct.unpack(">h", take(2))[0]
        if t == 3:
            return struct.unpack(">i", take(4))[0]
        if t == 4:
            return struct.unpack(">q", take(8))[0]
        if t == 5:
            return struct.unpack(">f", take(4))[0]
        if t == 6:
            return struct.unpack(">d", take(8))[0]
        if t == 7:
            return list(take(struct.unpack(">i", take(4))[0]))
        if t == 8:
            return string()
        if t == 9:
            et, n = struct.unpack(">bi", take(5))
            return [payload(et) for _ in range(n)]
        if t == 10:
            m = {}
            while True:
                tt = take(1)[0]
                if tt == 0:
                    return m
                k = string()
                m[k] = payload(tt)
        if t == 11:
            n = struct.unpack(">i", take(4))[0]
            return list(struct.unpack(">%di" % n, take(4 * n)))
        if t == 12:
            n = struct.unpack(">i", take(4))[0]
            return list(struct.unpack(">%dq" % n, take(8 * n)))
        raise ValueError(f"NBT tag {t}")

    assert take(1)[0] == 10
    string()
    return payload(10)


def state_str(name, props):
    if not props:
        return name
    return name + "[" + ",".join(f"{k}={v}" for k, v in sorted(props.items())) + "]"


def parse_state(s):
    name, _, rest = s.partition("[")
    if ":" not in name:
        name = "minecraft:" + name
    props = {}
    for kv in filter(None, rest.rstrip("]").split(",")):
        k, v = kv.split("=")
        props[k] = v
    return name, props


def is_air(n):
    return n in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air")


def palette_entry(e):
    return e["Name"], dict(e.get("Properties", {}))


def read_structure(data):
    """(pos, name, props) for every non-air block, in the structure's own coordinates (as rsv/import.rs)."""
    root = read_nbt(data)
    out = []
    if "Regions" in root:
        for reg in root["Regions"].values():
            pos = [reg["Position"][k] for k in "xyz"]
            size = [reg["Size"][k] for k in "xyz"]
            origin = [pos[k] + size[k] + 1 if size[k] < 0 else pos[k] for k in range(3)]
            sx, sy, sz = (abs(v) for v in size)
            pal = [palette_entry(e) for e in reg["BlockStatePalette"]]
            longs = [v & (2**64 - 1) for v in reg["BlockStates"]]
            bits = max(2, (max(len(pal), 2) - 1).bit_length())
            mask = (1 << bits) - 1
            for i in range(sx * sy * sz):
                bit = i * bits
                li, off = divmod(bit, 64)
                v = longs[li] >> off
                if off + bits > 64:
                    v |= longs[li + 1] << (64 - off)
                name, props = pal[v & mask]
                if is_air(name):
                    continue
                y, rem = divmod(i, sx * sz)
                z, x = divmod(rem, sx)
                out.append(((origin[0] + x, origin[1] + y, origin[2] + z), name, props))
        return "litematic", out
    if "blocks" in root:
        pal = [palette_entry(e) for e in (root["palette"] if "palette" in root else root["palettes"][0])]
        for b in root["blocks"]:
            if "nbt" in b:
                raise ValueError("block entity data is not supported")
            name, props = pal[b["state"]]
            if not is_air(name):
                out.append((tuple(b["pos"]), name, props))
        return "structure", out
    raise ValueError("unknown structure format")


def load_entry(d):
    rsi = json.load(open(os.path.join(d, "layout.rsi")))
    io = json.load(open(os.path.join(d, "io.json")))
    fmt, raw = read_structure(base64.b64decode(rsi["data_base64"]))
    blocks = [(p, n, pr) for p, n, pr in raw]
    for x, y, z, st in io.get("add_blocks", []):
        n, pr = parse_state(st)
        blocks.append(((x, y, z), n, pr))
    shift = [-min(0, min(p[k] for p, _, _ in blocks)) for k in range(3)]
    blocks = [((p[0] + shift[0], p[1] + shift[1], p[2] + shift[2]), n, pr) for p, n, pr in blocks]
    sh = lambda p: (p[0] + shift[0], p[1] + shift[1], p[2] + shift[2])
    return {"format": fmt, "structure_blocks": len(raw), "blocks": blocks,
            "inputs": {k: sh(v) for k, v in io["inputs"].items()},
            "outputs": {k: sh(v) for k, v in io["outputs"].items()}}


def fills(x1, y1, z1, x2, y2, z2, block, limit=30000):
    """`fill` commands covering the box in slabs of at most `limit` blocks (vanilla caps one command at 32768)."""
    per_z = (x2 - x1 + 1) * (y2 - y1 + 1)
    step = max(1, limit // per_z)
    out = []
    for z in range(z1, z2 + 1, step):
        out.append(f"cmd fill {x1} {y1} {z} {x2} {y2} {min(z + step - 1, z2)} {block}")
    return out


def engine_rows(variant, vectors):
    r = subprocess.run([RSV, "cosim", variant, "--vectors", ",".join(map(str, vectors))],
                       capture_output=True, text=True)
    if r.returncode:
        return None, None
    rows = json.loads(r.stdout)["rows"]
    return {str(x["in"]): x["out"] for x in rows}, max((x["settle_ticks"] for x in rows), default=0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entries", nargs="+")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "vanilla_thirdparty"))
    ap.add_argument("--tick-rate", type=int, default=20)
    ap.add_argument("--camera", choices=["fit", "legacy"], default="fit", help="fit: exact framing of the bounding box; legacy: the heuristic of the archived run")
    ap.add_argument("--base", type=int, nargs=2, default=None, metavar=("X", "Z"), help="world position of the first layout (default 3000 3000); use a fresh spot to avoid platforms left by earlier runs")
    ap.add_argument("--random-vectors", type=int, default=8)
    ap.add_argument("--osc-after", action="store_true",
                    help="oscillating layouts: snapshot all components after each vector (snap) and sample "
                         "them again after the lever sequence (osc2)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rate = a.tick_rate

    def cticks(gt):
        return max(4, math.ceil(gt * 20 / rate) + 6)

    bx, bz = a.base or BASE
    items, x, z, row_d = [], bx, bz, 0
    for d in a.entries:
        d = os.path.relpath(os.path.abspath(d), ROOT)
        e = load_entry(os.path.join(ROOT, d))
        ent = json.load(open(os.path.join(ROOT, d, "entry.json")))
        lo = [min(p[i] for p, _, _ in e["blocks"]) for i in range(3)]
        w = max(p[0] for p, _, _ in e["blocks"]) + 1
        h = max(p[1] for p, _, _ in e["blocks"]) + 1
        dd = max(p[2] for p, _, _ in e["blocks"]) + 1
        if x + w > bx + 420:
            x, z, row_d = bx, z + row_d + 24, 0
        e.update(dir=d, x0=x, z0=z, bbox=[w, h, dd], lo=lo, entry=ent)
        items.append(e)
        x += w + 64
        row_d = max(row_d, dd)

    S = ["hud off", "cmd gamemode spectator", "cmd time set 6000", "cmd gamerule doDaylightCycle false",
         "cmd weather clear", "cmd gamerule doWeatherCycle false", "cmd gamerule doMobSpawning false",
         "cmd kill @e[type=!player]", "cmd tick unfreeze", "cmd forceload remove all"]
    for it in items:
        w, h, d = it["bbox"]
        S.append(f"cmd forceload add {it['x0'] - 8} {it['z0'] - 8} {it['x0'] + w + 8} {it['z0'] + d + 8}")
    S += ["wait 200", f"cmd tick rate {rate}", "cmd tick freeze", "wait 10"]
    for it in items:
        w, h, d = it["bbox"]
        x0, z0 = it["x0"], it["z0"]
        # restore the flat-world grass where an earlier run (other extents, same place) left a platform
        S += fills(x0 - 3, Y0 - 1, z0 - 3, x0 + w + 2, Y0 - 1, z0 + d + 2, "minecraft:grass_block")
        S += fills(x0 + it["lo"][0] - 3, Y0 - 1, z0 + it["lo"][2] - 3, x0 + w + 2, Y0 - 1, z0 + d + 2, "minecraft:smooth_stone")
        S += fills(x0 + it["lo"][0] - 3, Y0, z0 + it["lo"][2] - 3, x0 + w + 2, Y0 + h + 2, z0 + d + 2, "minecraft:air")
    S.append("wait 20")

    manifest = []
    for it in items:
        x0, z0 = it["x0"], it["z0"]
        world = lambda p, x0=x0, z0=z0: (x0 + p[0], Y0 + p[1], z0 + p[2])
        comps = [(p, state_str(n, pr)) for p, n, pr in it["blocks"] if n.split(":")[1] in COMPONENTS]
        S.append(f"mark layout {it['dir']}")
        for p, n, pr in sorted(it["blocks"], key=lambda b: (b[0][1], rank(state_str(b[1], b[2])))):
            S.append("cmd setblock %d %d %d %s" % (*world(p), state_str(n, pr)))
        for p, _ in comps:
            S.append("probe blk0|%s|%d,%d,%d %d %d %d" % ((it["dir"],) + p + world(p)))
        for p, st in comps:
            if st.startswith("minecraft:comparator"):
                S += ["use %d %d %d" % world(p)] * 2
        S += ["cmd tick step 40", f"wait {cticks(40) + 20}"]
        for p, _ in comps:
            S.append("probe blk1|%s|%d,%d,%d %d %d %d" % ((it["dir"],) + p + world(p)))
        w, h, d = it["bbox"]
        shot = "thirdparty__" + it["dir"].replace("circuits_thirdparty/", "").replace("/", "__")
        if a.camera == "fit":
            ps = [world(p) for p, _, _ in it["blocks"]]
            tp = camera_fit_box((min(q[0] for q in ps), min(q[1] for q in ps), min(q[2] for q in ps)),
                                (max(q[0] for q in ps) + 1, max(q[1] for q in ps) + 1, max(q[2] for q in ps) + 1), margin=1.05, fov_v=70.0)
        else:
            cx, cy, cz, yaw, pitch = camera(x0, z0, w, h, d, zoom=0.8)
            tp = f"cmd tp @s {cx:.2f} {cy:.2f} {cz:.2f} {yaw} {pitch}"
        S += [tp, "wait 80", f"shot {shot}"]

        names = sorted(it["inputs"])
        n = len(names)
        st_at = {p: st for p, st in comps}
        cur = sum(1 << k for k, nm in enumerate(names) if "powered=true" in st_at.get(it["inputs"][nm], ""))
        cur0 = cur
        full = (1 << n) - 1
        if n <= 5:
            seq = [i ^ (i >> 1) for i in range(1 << n)]
        else:
            rng = __import__("random").Random(n)
            seq = ([0, full] + [1 << k for k in range(n)] + [full ^ (1 << k) for k in range(n)]
                   + [rng.getrandbits(n) for _ in range(a.random_vectors)])
        seq += [0]
        seen, order = set(), []
        for v in seq:
            if v not in seen or v == 0 and order[-1:] != [0]:
                order.append(v)
                seen.add(v)
        seq = order

        # expected values of the comparison engine (MCHPRS vanilla-port), on a buildable sibling of the layout
        ent_dir = os.path.join(ROOT, it["dir"])
        sib = {"final": "diag_levers_at_ports"}.get(os.path.basename(it["dir"]))
        if it["entry"]["tool"] == "reda" and os.path.basename(it["dir"]) != "diag_dust_dropped":
            sib = "diag_dust_dropped"
        variant = os.path.join(ent_dir, sib, "layout.rsi") if sib else os.path.join(ent_dir, "layout.rsi")
        engine, settle = engine_rows(variant, sorted(set(seq)))
        oscillating = "diag_levers_at_ports" not in it["dir"] and it["entry"]["tool"] == "redstone-compiler"
        gt = 40 if oscillating else max(30, 2 * (settle or 60) + 20)
        outs = sorted(it["outputs"])

        watched = [p for p, st in comps if not st.startswith("minecraft:lever")]
        if oscillating:
            S.append("cmd tick rate 20")
            rate_saved, rate = rate, 20
            S.append("mark osc-start")
            for i in range(60):
                S += ["cmd tick step 1", "wait 3"]
                S += ["probe osc|%s|%d|%d,%d,%d %d %d %d" % ((it["dir"], i) + p + world(p)) for p in watched]
            for i in range(60, 120):
                S += ["cmd tick step 10", "wait 14"]
                S += ["probe osc|%s|%d|%d,%d,%d %d %d %d" % ((it["dir"], i) + p + world(p)) for p in watched]
            rate = rate_saved
            S.append(f"cmd tick rate {rate}")
        for k, vec in enumerate(seq):
            for bit in range(n):
                if (cur ^ vec) >> bit & 1:
                    S.append("use %d %d %d" % world(it["inputs"][names[bit]]))
            cur = vec
            S += [f"cmd tick step {gt}", f"wait {cticks(gt)}"]
            if oscillating:
                for s in range(10):
                    S += ["cmd tick step 1", "wait 3"]
                    S += ["probe vec|%s|%d|%s|%d %d %d %d" % ((it["dir"], vec, o, s) + world(it["outputs"][o]))
                          for o in outs]
                if a.osc_after:
                    S += ["probe snap|%s|%d|%d,%d,%d %d %d %d" % ((it["dir"], k) + p + world(p)) for p in watched]
            else:
                for s in range(2):
                    if s:
                        S += ["cmd tick step 40", f"wait {cticks(40)}"]
                    S += ["probe vec|%s|%d|%s|%d %d %d %d" % ((it["dir"], vec, o, s) + world(it["outputs"][o]))
                          for o in outs]
        S += ["probe blk2|%s|%d,%d,%d %d %d %d" % ((it["dir"],) + p + world(p)) for p, _ in comps]
        if oscillating and a.osc_after:
            S += ["cmd tick rate 20", "mark osc2-start"]
            for i in range(60):
                S += ["cmd tick step 1", "wait 3"]
                S += ["probe osc2|%s|%d|%d,%d,%d %d %d %d" % ((it["dir"], i) + p + world(p)) for p in watched]
            for i in range(60, 120):
                S += ["cmd tick step 10", "wait 14"]
                S += ["probe osc2|%s|%d|%d,%d,%d %d %d %d" % ((it["dir"], i) + p + world(p)) for p in watched]
            S.append(f"cmd tick rate {rate}")
        out_kind = {o: state_str(*next((n_, pr) for p, n_, pr in it["blocks"] if p == it["outputs"][o]))
                    for o in outs}
        osc_ref = None
        if oscillating and it["dir"].endswith("/final"):
            r = subprocess.run([RSV, "osc", os.path.join(ent_dir, "layout.rsi"), "--vector", "0"],
                               capture_output=True, text=True)
            osc_ref = json.loads(r.stdout) if r.returncode == 0 else None
        manifest.append({
            "layout": it["dir"], "tool": it["entry"]["tool"], "spec": it["entry"]["spec"], "top": it["entry"]["top"],
            "format": it["format"], "structure_blocks": it["structure_blocks"], "placed_blocks": len(it["blocks"]),
            "offset": [x0, Y0, z0], "bbox": it["bbox"], "inputs": names, "outputs": outs, "output_blocks": out_kind,
            "vectors": seq, "initial_vector": cur0, "oscillation_sampled": oscillating, "engine_variant":
            os.path.relpath(variant, ROOT), "engine": engine, "engine_settle": settle, "osc_ref": osc_ref,
            "shot": shot, "components": [[list(p), st] for p, st in comps],
            "input_cells": {k: list(v) for k, v in it["inputs"].items()},
            "output_cells": {k: list(v) for k, v in it["outputs"].items()}})
    S += ["cmd tick unfreeze", "quit"]
    open(os.path.join(a.out, "script.txt"), "w").write("\n".join(S) + "\n")
    json.dump(manifest, open(os.path.join(a.out, "manifest.json"), "w"), indent=1)
    print(f"{len(items)} layouts, {len(S)} script lines, "
          f"{sum(len(m['vectors']) for m in manifest)} vectors -> {a.out}")


if __name__ == "__main__":
    main()
