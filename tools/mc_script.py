#!/usr/bin/env python3
"""Build a script for the rsshots client mod (tools/mcshots): place layouts in a vanilla 1.21.1
world, run them through every input vector with real lever uses (vanilla oracle), then set a
showcase vector and take a screenshot of each layout.

  mc_script.py [--out DIR] [--oracle-max-inputs 5] LAYOUT...
  -> DIR/script.txt (for the mod) and DIR/manifest.json (for tools/mc_check.py)

Block states come from `rsv blocks` (MCHPRS world, all levers off, settled). Layouts are laid out
on a smooth-stone platform in a flat world (grass top at y=-61); layout y=0 is world y=-60.
"""
import argparse
import json
import math
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
Y0 = -60
ORDER = ["sandstone", "redstone_lamp", "lever", "redstone_torch", "redstone_wall_torch", "repeater",
         "comparator", "redstone_wire"]


def rank(state):
    name = state.split("[")[0].split(":")[1]
    return ORDER.index(name) if name in ORDER else 0


def showcase(layout, n_in):
    """Input vector with the most lit lamps on the engine (ties: fewer levers on)."""
    r = subprocess.run([RSV, "cosim", layout], capture_output=True, text=True, check=True)
    rows = json.loads(r.stdout)["rows"]
    return max(rows, key=lambda row: (sum(row["out"].values()), -bin(row["in"]).count("1")))["in"], rows


def camera(x0, z0, w, h, d, yaw=160.0, pitch=55.0, zoom=1.0):
    """Spectator position that frames the bounding box (vertical FOV 50, aspect 1.6)."""
    tx, ty, tz = x0 + w / 2, Y0 + h / 2, z0 + d / 2
    tan_v, tan_h = math.tan(math.radians(25)), 1.6 * math.tan(math.radians(25))
    p = math.radians(pitch)
    need_h = (w / 2 + 0.8) / (tan_h * 1.2)       # the window is wider than 1.6:1 on this display
    need_v = ((d * math.sin(p) + h * math.cos(p)) / 2 + 0.8) / tan_v
    dist = (max(need_h, need_v, 4.0) + h * 0.5) * zoom
    yr = math.radians(yaw)
    dx, dy, dz = -math.sin(yr) * math.cos(p), -math.sin(p), math.cos(yr) * math.cos(p)
    return tx - dx * dist, ty - dy * dist, tz - dz * dist, yaw, pitch


def camera_fit(x0, z0, w, h, d, yaw=145.0, pitch=48.0, fov_v=70.0, aspect=1.918, margin=1.18, pad=0.6):
    """Spectator position from which the whole bounding box (plus `pad` blocks) projects inside the frame with
    `margin` to spare on the tighter axis: exact pinhole projection of the eight corners, not a heuristic.
    `aspect` is that of the client window used for the published screenshots (3200 x 1668). fov_v=70 is the client's default:
    its `fov` option did not take effect, and the field of view measured on the screenshots is wider than this fit assumes,
    so the published figures are centred by this camera and then cropped around the aim point."""
    tx, ty, tz = x0 + w / 2, Y0 + h / 2, z0 + d / 2
    tan_v = math.tan(math.radians(fov_v / 2)); tan_h = aspect * tan_v
    yr, p = math.radians(yaw), math.radians(pitch)
    f = (-math.sin(yr) * math.cos(p), -math.sin(p), math.cos(yr) * math.cos(p))          # look direction
    r = (-math.cos(yr), 0.0, -math.sin(yr))                                                # screen right
    u = (r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0])  # screen up
    corners = [(tx + sx * (w / 2 + pad), ty + sy * (h / 2 + pad), tz + sz * (d / 2 + pad)) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    def fits(dist):
        cam = (tx - f[0] * dist, ty - f[1] * dist, tz - f[2] * dist)
        for c in corners:
            v = (c[0] - cam[0], c[1] - cam[1], c[2] - cam[2])
            zc = v[0] * f[0] + v[1] * f[1] + v[2] * f[2]
            if zc <= 0.5:
                return False
            xc, yc = v[0] * r[0] + v[1] * r[1] + v[2] * r[2], v[0] * u[0] + v[1] * u[1] + v[2] * u[2]
            if abs(xc) * margin > zc * tan_h or abs(yc) * margin > zc * tan_v:
                return False
        return True
    lo, hi = 1.0, 4000.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if fits(mid):
            hi = mid
        else:
            lo = mid
    return tx - f[0] * hi, ty - f[1] * hi, tz - f[2] * hi, yaw, pitch


def camera_fit_cmd(x0, z0, w, h, d, yaw=145.0, pitch=48.0, **kw):
    """`tp` command for the fitted camera of a box that starts at (x0, Y0, z0) with size w x h x d."""
    return camera_fit_box((x0, Y0, z0), (x0 + w, Y0 + h, z0 + d), yaw=yaw, pitch=pitch, **kw)


def camera_fit_box(lo, hi, yaw=145.0, pitch=48.0, **kw):
    """`tp` command for a box given by its absolute corners lo=(x,y,z) and hi (exclusive). The yaw/pitch that aim at the box
    centre are computed here from the eye position (the feet are 1.62 blocks below the eye), so the aim is exact even
    when the blocks fill only part of a nominal bounding box."""
    w, h, d = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    # camera_fit works on x0/z0/Y0; shift so that its target is this box's centre
    tx, ty, tz = lo[0] + w / 2, lo[1] + h / 2, lo[2] + d / 2
    cx, cy, cz, _, _ = camera_fit(lo[0], lo[2], w, h, d, yaw=yaw, pitch=pitch, **kw)
    cy += (ty - (Y0 + h / 2))                       # camera_fit centres vertically on Y0 + h/2; move to the real centre
    dx, dy, dz = tx - cx, ty - cy, tz - cz
    n = math.sqrt(dx * dx + dy * dy + dz * dz)
    yw = math.degrees(math.atan2(-dx, dz)); pt = math.degrees(-math.asin(dy / n))
    return f"cmd tp @s {cx:.3f} {cy - 1.62:.3f} {cz:.3f} {yw:.2f} {pt:.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("layouts", nargs="+")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "vanilla"))
    ap.add_argument("--oracle-max-inputs", type=int, default=5)
    ap.add_argument("--wait", type=int, default=30, help="minimum client ticks after each lever change")
    ap.add_argument("--tick-rate", type=int, default=20,
                    help="server ticks per second (/tick rate); waits in client ticks are scaled by 20/rate")
    ap.add_argument("--random-vectors", type=int, default=24,
                    help="for layouts above --oracle-max-inputs: structured vectors plus this many random ones")
    ap.add_argument("--extra-vectors", default="", help="layout=v1,v2;... extra vectors to probe for wide layouts")
    ap.add_argument("--no-shots", action="store_true", help="no camera move and no screenshots (large batches)")
    ap.add_argument("--zoom", type=float, default=1.0, help="camera distance factor")
    ap.add_argument("--show", default="", help="layout=v;... input vector for the screenshot instead of the default")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    extra, forced = {}, {}
    for part in filter(None, a.show.split(";")):
        k, v = part.split("=")
        forced[k] = int(v)
    for part in filter(None, a.extra_vectors.split(";")):
        k, v = part.split("=")
        extra[k] = [int(x) for x in v.split(",")]

    items, x, z, row_d = [], 0, 0, 0
    for lay in a.layouts:
        b = json.loads(subprocess.run([RSV, "blocks", lay], capture_output=True, text=True, check=True).stdout)
        w, h, d = b["bbox"]
        if x + w > 300:
            x, z, row_d = 0, z + row_d + 24, 0
        items.append({"layout": os.path.relpath(lay, ROOT), "x0": x, "z0": z, "bbox": [w, h, d], "blocks": b["blocks"],
                      "levers": b["levers"], "lamps": b["lamps"]})
        x += w + 24
        row_d = max(row_d, d)
    xmax = max(i["x0"] + i["bbox"][0] for i in items) + 6
    zmax = max(i["z0"] + i["bbox"][2] for i in items) + 6

    S = ["hud off", "fov 50", "cmd gamemode spectator", "cmd time set 6000", "cmd gamerule doDaylightCycle false",
         "cmd weather clear", "cmd gamerule doWeatherCycle false", "cmd gamerule doMobSpawning false",
         "cmd kill @e[type=!player]", f"cmd tick rate {a.tick_rate}"]
    for it in items:  # one forceload per layout: a single command may cover at most 256 chunks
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
    # setblock gives a comparator a fresh block entity with output 0 and schedules nothing; using it
    # twice (compare -> subtract -> compare) makes vanilla recompute the output from its inputs.
    for it in items:
        for bx, by, bz, st in it["blocks"]:
            if st.startswith("minecraft:comparator"):
                S += [f"use {it['x0'] + bx} {Y0 + by} {it['z0'] + bz}"] * 2
    S.append("wait 60")

    manifest = []
    for it in items:
        lay = os.path.join(ROOT, it["layout"])
        names = sorted(it["levers"])
        n = len(names)
        x0, z0 = it["x0"], it["z0"]
        world = lambda p: (x0 + p[0], Y0 + p[1], z0 + p[2])
        show, rows = showcase(lay, n)
        show = forced.get(it["layout"], show)
        # every probed vector is reached by real lever uses in vanilla; the placed (MCHPRS-settled)
        # all-off state itself is never probed, vector 0 is revisited at the end
        if n <= a.oracle_max_inputs:
            seq = [i ^ (i >> 1) for i in range(1 << n)]
        else:  # all-zero, all-one, walking one, walking zero, a few random vectors, and the extras
            full = (1 << n) - 1
            rng = __import__("random").Random(n)
            seq = ([0, full] + [1 << k for k in range(n)] + [full ^ (1 << k) for k in range(n)]
                   + [rng.getrandbits(n) for _ in range(a.random_vectors)] + extra.get(it["layout"], []))
        # wait long enough for the slowest settle the engine saw (redstone ticks -> game ticks), plus margin
        settle = max((r["settle_ticks"] for r in rows), default=0)
        wait = max(a.wait, 2 * settle + 20)                  # game ticks
        wait = max(8, -(-wait * 20 // a.tick_rate))            # client ticks (20/s) at the server's rate
        seq += [0, show]
        cur = 0
        S.append(f"mark layout {it['layout']}")
        for k, vec in enumerate(seq):
            for bit in range(n):
                if (cur ^ vec) >> bit & 1:
                    S.append("use %d %d %d" % world(it["levers"][names[bit]]))
            cur = vec
            if k:
                S.append(f"wait {wait}")
            if k:
                for lamp, p in sorted(it["lamps"].items()):
                    S.append("probe %s|%d|%s %d %d %d" % ((it["layout"], vec, lamp) + world(p)))
        w, h, d = it["bbox"]
        cx, cy, cz, yaw, pitch = camera(x0, z0, w, h, d, zoom=a.zoom)
        shot = it["layout"].replace("circuits/", "").replace("/", "__").replace(".rsl", "")
        if not a.no_shots:
            S += [f"cmd tp @s {cx:.2f} {cy:.2f} {cz:.2f} {yaw} {pitch}", "wait 40", f"shot {shot}"]
        manifest_wait = wait
        # MCHPRS reference values for exactly the probed vectors (the default cosim samples wide layouts)
        probed = sorted(set(seq))
        ref = json.loads(subprocess.run([RSV, "cosim", lay, "--vectors", ",".join(map(str, probed))],
                                        capture_output=True, text=True, check=True).stdout)["rows"]
        manifest.append({"layout": it["layout"], "offset": [x0, Y0, z0], "bbox": it["bbox"], "inputs": names,
                         "outputs": sorted(it["lamps"]), "vectors": probed, "showcase": show, "shot": shot,
                         "engine": {str(r["in"]): r["out"] for r in ref}})
    S.append("quit")
    open(os.path.join(a.out, "script.txt"), "w").write("\n".join(S) + "\n")
    json.dump(manifest, open(os.path.join(a.out, "manifest.json"), "w"), indent=1)
    print(f"{len(items)} layouts, {len(S)} script lines, "
          f"{sum(len(m['vectors']) for m in manifest)} probed vectors -> {a.out}")


if __name__ == "__main__":
    main()
