#!/usr/bin/env python3
"""Generate hex seven-segment decoders: circuits/sevenseg/ and circuits/sevenseg2/ (seed.rsl, mutants/).

  gen_sevenseg.py            -> both circuits (their spec.v files are hand-written and frozen)
  gen_sevenseg.py --dir D    -> the same under another directory

The decoder works on signal strength.  The digit d = {d3, d2, d1, d0} becomes one strength
  V = 15 - (4 d0 + 1 d1 + 8 d2 + 2 d3)                      (a bijection 0..15 -> 15..0)
made by a chain of four subtract comparators that starts at a torch (15); each lever reaches its
comparator's side through 16 - w wire blocks, so it arrives with strength exactly w (w = 8, 4, 2, 1).
A segment is lit on a union of intervals of V.  V is carried without loss along a spine of
comparators (a comparator copies the strength of the comparator or the block behind it) to four
hubs; from each hub two comparators lead to a "ladder", a straight wire whose k-th block carries
V - k + 1, so a repeater reading it outputs T_k = [V >= k].  An interval lo..hi of a segment is one
subtract comparator T_lo - T_(hi+1) (lo = 0: a torch instead of T_0; hi = 15: T_lo alone), with
T_(hi+1) lifted back to 15 by a repeater next to the comparator's side.  Neighbouring intervals
alternate between two rows, so their wires never touch.  The outputs of one segment join one wire
(OR) beside the ladder.  Each ladder serves two segments, one per side.

Display: each OR wire leaves at its end next to the spine, climbs to layer 3 (a block with a wire on
it, then a raised block with a wire on it) and is routed on layer 3 (wires on layer-2 blocks) to its lamp
by a cheapest-path search that keeps different wires apart, prefers straight runs (room for repeaters),
never passes over a torch and makes the last wire run straight into the lamp.  The seven lamps stand
on layer 3 in the shape of a digit (a on top, f/b, g, e/c, d at the bottom; one lamp per segment,
spacing 2) on a 7 x 11 panel of blocks that hides the circuit underneath.  The segment-to-slot order
(ORDER) is chosen so that the routes nest without crossing.

Layout of one decoder (x east, z south; the V source is north of the spine at z = 0):
  V source  x = -9 .. 0, z = -19 .. -3 (levers at the top of the four side columns)
  spine     z = 0, x = -18 .. 18, hubs at x = 0, +-6, +-18; ladders go south from +-6, +-18
  modules   z = 2 .. ~18, five columns on each side of a ladder (the ladder at 18 uses one side)
  display   lamps on layer 3 around (0, -6), above the V source
sevenseg2 puts two decoders side by side (high digit x7..x4 west, low digit x3..x0 east) and each
display at the inner edge of its decoder, so the two digits stand next to each other in the middle.

Mutants (low digit for sevenseg2): the second neck comparator of b's ladder replaced by wire (all
thresholds on that ladder move by one), the repeater lifting f's widest side input replaced by wire
(side < back: a leak), a's prefix torch removed, the repeater on g's OR wire replaced by wire, a wire
of the weight-1 column replaced by a repeater (d1 arrives with 9 instead of 1), a spine comparator
replaced by a repeater (V digitised to 0/15 for the outer ladder).  All are rejected by the proof and by
the exhaustive co-simulation; the Lean route fails on each of them too.
"""
import collections
import itertools
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

GLYPH = {0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg", 5: "acdfg", 6: "acdefg", 7: "abc",
         8: "abcdefg", 9: "abcdfg", 10: "abcefg", 11: "cdefg", 12: "adef", 13: "bcdeg", 14: "adefg", 15: "aefg"}
WEIGHT = {0: 4, 1: 1, 2: 8, 3: 2}  # V = 15 - sum WEIGHT[i] * d_i
# module slots (ladder x, side), west to east; the ladder at x = 18 uses one side only
SLOTS = [(-18, -1), (-18, 1), (-6, -1), (-6, 1), (6, -1), (6, 1), (18, -1)]
# segment per slot: display in the middle of the exits (sevenseg), display east of all exits (left digit of
# sevenseg2), display west of all exits (right digit).  The orders make the display routes nest.
ORDER = {"mid": "fgedcba", "east": "cbafged", "west": "dcgbafe"}
# lamps of one digit around its centre: a on top, f/b, g, e/c, d at the bottom (spacing 2)
LAMP = {"a": (0, -4), "f": (-2, -2), "b": (2, -2), "g": (0, 0), "e": (-2, 2), "c": (2, 2), "d": (0, 4)}
DIR = {(1, 0): "E", (-1, 0): "W", (0, 1): "S", (0, -1): "N"}
# entry side of each lamp (lamp -> entry cell) for the two digits of sevenseg2, whose routes all come from
# one side: from the west for the left digit (b from the north, c around the east), mirrored for the right one
W_, E_, N_, S_ = (-1, 0), (1, 0), (0, -1), (0, 1)
ENTRY = {"east": {"a": W_, "f": W_, "g": W_, "e": W_, "d": W_, "b": N_, "c": E_},
         "west": {"a": E_, "b": E_, "g": E_, "c": E_, "d": E_, "f": N_, "e": W_}}


def vval(n):
    return 15 - sum(w * ((n >> i) & 1) for i, w in WEIGHT.items())


def intervals(seg):
    """On-set of a segment as sorted runs [lo, hi] of V."""
    on = [False] * 16
    for n in range(16):
        on[vval(n)] = seg in GLYPH[n]
    out = []
    for v in range(16):
        if on[v] and (v == 0 or not on[v - 1]):
            out.append([v, v])
        elif on[v]:
            out[-1][1] = v
    return out


class Grid:
    """Tokens by (layer, z, x); `net` labels the wires (and climbs) of each display route."""
    def __init__(self):
        self.g = {}
        self.net = {}
        self.keep = {}              # display panel cell -> digit suffix ("" for sevenseg, "0"/"1")

    def put(self, x, z, t, l=1):
        k = (l, z, x)
        assert k not in self.g or self.g[k] == t, (k, self.g.get(k), t)
        self.g[k] = t

    def get(self, x, z, l=1):
        return self.g.get((l, z, x))


def v_source(G, ox, name):
    zc = -3
    G.put(ox - 9, zc, "t")          # constant 15: back of the first chain comparator
    order = [(2, 8), (0, 4), (3, 2), (1, 1)]  # (input bit, weight) along the chain
    for j, (bit, w) in enumerate(order):
        x = ox - 8 + 2 * j
        G.put(x, zc, "sE")          # chain comparator: V -= w * d_bit
        G.put(x + 1, zc, "sE")      # copy (keeps the side columns two apart)
        L = 16 - w                  # wire blocks from the lever: the last one carries w
        for k in range(L):
            G.put(x, zc - 1 - k, "w")
        G.put(x, zc - 1 - L, "L:" + name(f"d{bit}"))
    G.put(ox, zc, "#")              # hub
    for z in range(zc + 1, 0):
        G.put(ox, z, "sS")
    G.put(ox, 0, "#")               # centre hub
    for sgn in (-1, 1):
        for x in range(1, 19):
            G.put(ox + sgn * x, 0, "#" if x in (6, 18) else "s" + ("E" if sgn > 0 else "W"))


def module(G, X, s, ivs):
    """One side (s = +1 east, -1 west) of the ladder at column X (going south from the hub at (X, 0)).
    Local (u, v): u along the ladder (u = 0 at the second neck comparator), v away from it.
    Returns the layer-3 exit cell of the OR wire and its distance from the last full-strength point."""
    def xy(u, v):
        return X + s * v, 2 + u
    pv = "E" if s > 0 else "W"
    marks = {}

    def put(u, v, t):
        G.put(*xy(u, v), t)

    outs = []
    for j, (lo, hi) in enumerate(ivs):
        assert not (lo == 0 and hi == 15)
        taps = ([] if lo == 0 else [lo]) + ([] if hi == 15 else [hi + 1])
        for k in taps:
            put(k, 1, "r1" + pv)
            marks.setdefault("tap", xy(k, 1))
        if hi == 15:                              # suffix: T_lo straight to the OR wire
            for v in (2, 3, 4):
                put(lo, v, "r1" + pv)
            outs.append(lo)
            continue
        row = 2 + (j % 2)                         # alternate rows so that neighbouring intervals do not touch
        if lo == 0:
            assert row == 2
            put(0, 1, "t")                        # constant 15 as the back input
            marks["torch"] = xy(0, 1)
        if row == 3:                              # carry both taps down to row 3
            if lo > 0:
                put(lo, 2, "r1" + pv)
            put(hi + 1, 2, "r1" + pv)
        put(lo, row, "s" + pv)                    # T_lo - T_(hi+1)
        for u in range(lo + 1, hi + 2):           # side feed from T_(hi+1)
            put(u, row, "w")
        if hi > lo:                               # lift the side back to 15 next to the comparator
            x, z = xy(lo + 1, row)
            G.g[(1, z, x)] = "r1N"
            marks.setdefault("lift", (x, z))
        for v in range(row + 1, 5):
            put(lo, v, "r1" + pv)
        outs.append(lo)
    # OR wire at v = 5 from the last output back to the first; it leaves at its north end
    u0, u1 = min(outs), max(outs)
    last = u1              # strength 15 here (an output) or right after a repeater
    for u in range(u1, u0 - 1, -1):
        if last - u >= 10 and u not in outs:   # every output downstream must still arrive, not only the nearest
            put(u, 5, "r1N")
            marks.setdefault("or_repeater", xy(u, 5))
            last = u - 1
        else:
            put(u, 5, "w")
    # climb to layer 3 over the gap row: a block with a wire on it, then a raised block with a wire on it
    x, z = xy(u0 - 1, 5)
    G.put(x, z, "#"); G.put(x, z, "w", 2)
    climb = (x, z)
    x, z = xy(u0 - 2, 5)
    G.put(x, z, "#", 2); G.put(x, z, "w", 3)
    dist = last - u0 + 2
    assert dist <= 13, dist
    return (x, z), dist, climb, marks


def ladder(G, X, m):
    G.put(X, 1, "sS")
    G.put(X, 2, "sS")
    for u in range(1, m + 1):
        G.put(X, 2 + u, "w")


def core(G, ox, name, order="mid"):
    """One decoder without display; returns {segment: (exit, dist, climb)} and mutation sites."""
    v_source(G, ox, name)
    exits, sites = {}, {}
    sides = [(x, s, seg) for (x, s), seg in zip(SLOTS, ORDER[order])]
    for X in (-18, -6, 6, 18):
        m = 0
        for (x, s, seg) in sides:
            if x != X:
                continue
            ivs = intervals(seg)
            m = max(m, max(max(lo, hi + 1 if hi < 15 else 0) for lo, hi in ivs))
            ex, dist, climb, marks = module(G, ox + X, s, ivs)
            exits[seg] = (ex, dist, climb)
            sites[seg] = marks
        ladder(G, ox + X, m)
    return exits, sites


ROT = {"N": "S", "S": "N", "E": "W", "W": "E"}


def place_core(G, ox, oz, name, order, rot=False):
    """A core built at the origin, copied to (ox, oz), optionally turned by 180 degrees."""
    L = Grid()
    exits, sites = core(L, 0, name, order)
    T = (lambda x, z: (ox - x, oz - z)) if rot else (lambda x, z: (ox + x, oz + z))
    for (l, z, x), t in L.g.items():
        if rot and t[0] in "rsc" and t[-1] in ROT and not t.startswith(("L:", "O:")):
            t = t[:-1] + ROT[t[-1]]
        G.put(*T(x, z), t, l)
    exits = {sg: (T(*e), d, T(*c)) for sg, (e, d, c) in exits.items()}
    sites = {sg: {k: T(*v) for k, v in m.items()} for sg, m in sites.items()}
    return exits, sites, T, order


# ---------------------------------------------------------------- display routing (layer 3)

def route_cells(G, cells, dist, net, start):
    """Wire (layer 3, on layer-2 blocks) along consecutive cells after `start`; a repeater facing the
    direction of travel as soon as the wire gets weak, only on straight stretches (dist = 15 - strength)."""
    prev = start
    for i, (x, z) in enumerate(cells):
        dist += 1
        straight = i < len(cells) - 1 and (cells[i + 1][0] - x, cells[i + 1][1] - z) == (x - prev[0], z - prev[1])
        if dist >= 10 and straight:
            assert dist <= 15, (net, dist)
            G.put(x, z, "r1" + DIR[(cells[i + 1][0] - x, cells[i + 1][1] - z)], 3)
            dist = -1
        else:
            G.put(x, z, "w", 3)
        G.put(x, z, "#", 2)
        G.net[(x, z)] = net
        prev = (x, z)
    assert dist <= 14, (net, dist)


def free_cell(G, x, z, net, lamp_ok=None):
    """May the display route `net` use layer-3 cell (x, z)?"""
    if G.get(x, z, 3) is not None or G.get(x, z, 2) not in (None, "#") or G.get(x, z, 1) == "t":
        return False
    if G.keep.get((x, z), net[1:]) != net[1:]:
        return False                # inside the panel of the other digit
    for dx, dz in DIR:
        nx, nz = x + dx, z + dz
        t3 = G.get(nx, nz, 3)
        if t3 is not None and G.net.get((nx, nz)) != net and (nx, nz) != lamp_ok:
            return False            # another wire or lamp next to it
        if G.get(nx, nz, 2) == "w" and G.net.get((nx, nz, 2)) != net:
            return False            # a climbing wire of another route would connect
    return True


def bfs(G, start, goal, net, lamp, box, turn=4):
    """Cheapest path from start to goal on free cells; a turn costs `turn` extra steps, so the wires get
    long straight stretches (room for repeaters) instead of staircases."""
    import heapq
    x0, x1, z0, z1 = box
    best = {}
    heap = [(0, start, None)]
    prev = {}
    while heap:
        cost, c, d = heapq.heappop(heap)
        if best.get((c, d), 1e9) < cost:
            continue
        if c == goal:
            out, key = [], (c, d)
            while key[0] != start:
                out.append(key[0])
                key = prev[key]
            return out[::-1]
        for nd in DIR:
            n = (c[0] + nd[0], c[1] + nd[1])
            if not (x0 <= n[0] <= x1 and z0 <= n[1] <= z1) or n == start:
                continue
            if not free_cell(G, *n, net, lamp_ok=lamp if n == goal else None):
                continue
            nc = cost + 1 + (turn if d is not None and nd != d else 0)
            if nc < best.get((n, nd), 1e9):
                best[(n, nd)] = nc
                prev[(n, nd)] = (c, d)
                heapq.heappush(heap, (nc, n, nd))
    return None


def place_lamps(G, cx, cz, name):
    """Lamps (layer 3, on layer-2 blocks) in the shape of a digit around (cx, cz); reserves the panel."""
    lamps = {}
    for seg, (dx, dz) in LAMP.items():
        x, z = cx + dx, cz + dz
        G.put(x, z, "#", 2)
        G.put(x, z, "O:" + name(seg), 3)
        G.net[(x, z)] = name(seg)
        lamps[seg] = (x, z)
    suffix = name("a")[1:]
    for x in range(cx - 3, cx + 4):
        for z in range(cz - 5, cz + 6):
            G.keep[(x, z)] = suffix
    return lamps


def panel(G, cx, cz):
    for x in range(cx - 3, cx + 4):
        for z in range(cz - 5, cz + 6):
            if G.get(x, z, 2) is None and G.get(x, z, 1) != "t":
                G.put(x, z, "#", 2)


def route_lamps(G, exits, lamps, name, box, entries=None, inner_first=None):
    """Route every OR exit to its lamp on layer 3; the wire must run straight into the lamp.  Tries the
    nets in order of decreasing distance, then every other order."""
    for seg, ((x, z), _, (clx, clz)) in exits.items():
        G.net[(x, z)] = name(seg)
        G.net[(clx, clz, 2)] = name(seg)
    pts = [e[0] for e in exits.values()] + list(lamps.values())
    box = (max(box[0], min(p[0] for p in pts) - 5), min(box[1], max(p[0] for p in pts) + 5),
           max(box[2], min(p[1] for p in pts) - 5), min(box[3], max(p[1] for p in pts) + 5))
    first = sorted(exits, key=lambda s: -abs(exits[s][0][0] - lamps[s][0]) - abs(exits[s][0][1] - lamps[s][1]))
    tries = itertools.chain([list(inner_first)] if inner_first else [], [first, first[::-1]],
                            itertools.permutations(first))
    for attempt, order in enumerate(tries):
        if attempt > 300:
            break
        saved = (dict(G.g), dict(G.net))
        ok = True
        for seg in order:
            net = name(seg)
            (ex, ez), dist, _ = exits[seg]
            lx, lz = lamps[seg]
            found = None
            dirs = [entries[seg]] if entries else sorted(DIR, key=lambda d: abs(ex - (lx + d[0])) + abs(ez - (lz + d[1])))
            for dx, dz in dirs:
                entry, pre = (lx + dx, lz + dz), (lx + 2 * dx, lz + 2 * dz)
                if not (free_cell(G, *entry, net, lamp_ok=(lx, lz)) and free_cell(G, *pre, net)):
                    continue
                # reserve the entry cell, so that the search does not run beside it (only `pre` may touch it)
                G.g[(3, entry[1], entry[0])] = "w"
                G.net[entry] = "_entry"
                p = bfs(G, (ex, ez), pre, net, entry, box)
                del G.g[(3, entry[1], entry[0])]
                del G.net[entry]
                if p is not None:
                    found = p + [entry]
                    break
            if found is None:
                ok = False
                if attempt == 0 and os.environ.get("RS_DEBUG"):
                    print("first order", "".join(order), "fails at", seg, file=sys.stderr)
                break
            route_cells(G, found, dist, net, (ex, ez))
        if ok:
            return
        G.g, G.net = saved
    raise AssertionError("no routing found")


# ---------------------------------------------------------------- circuits

def bbox(G, margin=2):
    xs = [k[2] for k in G.g]; zs = [k[1] for k in G.g]
    return min(xs) - margin, max(xs) + margin, min(zs) - margin, max(zs) + margin


def sevenseg():
    """One digit: decoder in the middle, display above its V source.  Returns the grid and the mutation
    target (sites, transform, slot order) of its decoder."""
    G = Grid()
    exits, sites, T, order = place_core(G, 0, 0, lambda n: n, "mid")
    lamps = place_lamps(G, 0, -6, lambda n: n)
    route_lamps(G, exits, lamps, lambda n: n, bbox(G))
    panel(G, 0, -6)
    return G, (sites, T, order)


def sevenseg2():
    """High digit (x7..x4 -> a1..g1) on the left, low digit (x3..x0 -> a0..g0) on the right: two decoders
    side by side, each with its display at its inner edge, so that the two digits stand next to each other.
    Mutations go to the low digit."""
    G = Grid()
    hi_name = lambda n: f"x{int(n[1]) + 4}" if n.startswith("d") and len(n) == 2 else n + "1"
    lo_name = lambda n: f"x{n[1]}" if n.startswith("d") and len(n) == 2 else n + "0"
    ex_hi, _, _, _ = place_core(G, -24, 0, hi_name, "east")
    ex_lo, sites_lo, T_lo, order_lo = place_core(G, 24, 0, lo_name, "west")
    box = bbox(G)
    l_hi = place_lamps(G, -6, -6, hi_name)
    l_lo = place_lamps(G, 6, -6, lo_name)
    route_lamps(G, ex_hi, l_hi, hi_name, box, ENTRY["east"])
    route_lamps(G, ex_lo, l_lo, lo_name, box, ENTRY["west"])
    panel(G, -6, -6)
    panel(G, 6, -6)
    return G, (sites_lo, T_lo, order_lo)


# name -> (description); applied to segment SEG of the (low) digit
MUTATIONS = {
    "neck_wire": ("b", "second neck comparator of b's ladder replaced by wire: the ladder starts at V - 1, "
                       "every threshold of the two segments on it moves by one"),
    "no_lift_repeater": ("f", "repeater lifting T_(hi+1) of f's first interval wider than one value replaced by "
                              "wire: side < back, f leaks strength for V just above the interval"),
    "no_prefix_torch": ("a", "torch feeding a's first interval (V = 0) removed: a stays dark for F"),
    "no_or_repeater": ("g", "repeater on g's OR wire replaced by wire: g's far intervals never reach the lamp"),
    "weight_repeater": (None, "a wire block in the middle of the weight-1 column replaced by a repeater: d1 "
                              "arrives with strength 9 instead of 1, V is no longer a bijection"),
    "spine_repeater": (None, "a spine comparator between the hubs at 6 and 18 replaced by a repeater: the ladder "
                             "at 18 sees V as 0 or 15"),
}


def apply_mutation(G, sites, name, T, order):
    seg, _ = MUTATIONS[name]

    def swap(x, z, old, new):
        assert G.g.get((1, z, x)) == old, (name, G.g.get((1, z, x)), old)
        if new is None:
            del G.g[(1, z, x)]
        else:
            G.g[(1, z, x)] = new
    if name == "neck_wire":
        swap(*T(SLOTS[ORDER[order].index(seg)][0], 2), "sS", "w")
    elif name == "no_lift_repeater":
        swap(*sites[seg]["lift"], "r1N", "w")
    elif name == "no_prefix_torch":
        swap(*sites[seg]["torch"], "t", None)
    elif name == "no_or_repeater":
        swap(*sites[seg]["or_repeater"], "r1N", "w")
    elif name == "weight_repeater":
        swap(*T(-2, -3 - 8), "w", "r1S")     # middle of the weight-1 column (d1)
    elif name == "spine_repeater":
        swap(*T(12, 0), "sE", "r1E")
    else:
        raise ValueError(name)


def render(name, g, note):
    xs = [k[2] for k in g]; zs = [k[1] for k in g]
    x0, z0, x1, z1 = min(xs), min(zs), max(xs), max(zs)
    out = [f"name: {name}", f"% {note}"]
    for l in range(1, max(k[0] for k in g) + 1):
        out.append("layer")
        for z in range(z0, z1 + 1):
            out.append(" ".join(f"{g.get((l, z, x), '.'):5}" for x in range(x0, x1 + 1)).rstrip())
    return "\n".join(out) + "\n"


def main():
    args = sys.argv[1:]
    base = os.path.join(ROOT, "circuits")
    if args[:1] == ["--dir"]:
        base, args = args[1], args[2:]
    for circ, fn, desc in (("sevenseg", sevenseg, "one hex digit"), ("sevenseg2", sevenseg2, "two hex digits")):
        G, (sites, T, order) = fn()               # build first: a failed build must not truncate the files
        files = {"seed.rsl": render(
            f"{circ}_analog", G.g,
            f"generated by tools/gen_sevenseg.py: {desc}; digit -> strength V (comparator chain), threshold "
            f"ladders, one subtract comparator per interval of V, lamps on layer 3 in the shape of a digit")}
        for mname, (_, note) in MUTATIONS.items():
            M = Grid()
            M.g = dict(G.g)
            apply_mutation(M, sites, mname, T, order)
            where = "" if circ == "sevenseg" else " (low digit)"
            files[f"mutants/{mname}.rsl"] = render(f"{circ}_{mname}", M.g, f"MUTANT{where}: {note}")
        d = os.path.join(base, circ)
        os.makedirs(os.path.join(d, "mutants"), exist_ok=True)
        for rel, text in files.items():
            open(os.path.join(d, rel), "w").write(text)


if __name__ == "__main__":
    main()
