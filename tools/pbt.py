#!/usr/bin/env python3
"""Differential property-based test: formal model (graph2v) vs MCHPRS engine.

  pbt.py --n 2000 --seed 1 --jobs 8 --out results/pbt

Generates random small .rsl layouts, and for every layout that is inside the
supported subset checks, exhaustively over all lever assignments:

  model (tools/graph2v.py Verilog, simulated by iverilog)
    == MCHPRS vanilla-port engine (rsv cosim --backend redstone)
    == MCHPRS redpiler           (rsv cosim --backend redpiler)

Any disagreement is a bug in the semantics (graph2v.py), in the extractor
(redpiler frontend), or a divergence between the two MCHPRS backends. Failing
layouts are shrunk (tokens replaced by air while the failure persists) and
written to <out>/fail_*.rsl.

--epoch1 (docs/DECISIONS.md, epoch 1) also puts observer outputs (`tok@name`: output = strength of
that wire/torch/repeater/comparator > 0) on random components and turns some levers into wall
levers (`L<D>:name`). Without the flag the generated layouts are exactly those of epoch 0.1.
"""
import argparse
import collections
import json
import multiprocessing as mp
import os
import random
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from verify import simulate  # noqa: E402

DIRS = "NSEW"


def rand_token(rng, layer):
    r = rng.random()
    if layer > 0 and r < 0.45:
        return "."
    table = [(0.22, lambda: "."), (0.14, lambda: "#"), (0.30, lambda: "w"), (0.04, lambda: "t"),
             (0.08, lambda: "t" + rng.choice(DIRS)), (0.10, lambda: f"r{rng.randint(1, 4)}{rng.choice(DIRS)}"),
             (0.06, lambda: "c" + rng.choice(DIRS)), (0.06, lambda: "s" + rng.choice(DIRS))]
    x = rng.random() * sum(p for p, _ in table)
    for p, f in table:
        x -= p
        if x <= 0:
            return f()
    return "."


def gen_layout(rng, epoch1=False):
    w, h = rng.randint(3, 7), rng.randint(2, 6)
    nl = 1 if rng.random() < 0.6 else 2
    layers = [[[rand_token(rng, li) for _ in range(w)] for _ in range(h)] for li in range(nl)]
    cells = [(0, z, x) for z in range(h) for x in range(w)]
    rng.shuffle(cells)
    n_in, n_out = rng.randint(1, 4), rng.randint(1, 2)
    if epoch1:
        n_out = rng.randint(0, 2)
    for k in range(n_in):
        li, z, x = cells.pop()
        layers[li][z][x] = f"L{rng.choice(DIRS)}:i{k}" if epoch1 and rng.random() < 0.4 else f"L:i{k}"
    for k in range(n_out):
        li, z, x = cells.pop()
        layers[li][z][x] = f"O:o{k}"
    layers = legalize(layers, rng)
    if epoch1:  # observer outputs on random components (after legalize: supports are in place)
        comps = [(li, z, x) for li, layer in enumerate(layers) for z, row in enumerate(layer)
                 for x, tok in enumerate(row) if re.fullmatch(r"w|t|t[NSEW]|r[1-4][NSEW]|[cs][NSEW]", tok)]
        rng.shuffle(comps)
        for k, (li, z, x) in enumerate(comps[:rng.randint(1, 3)]):
            layers[li][z][x] += f"@o{n_out + k}"
    return layers


SOLID = ("#",)
NEEDS_FLOOR = ("w", "t", "r", "c", "s", "L:")
OPP = {"N": (0, 1), "S": (0, -1), "E": (-1, 0), "W": (1, 0)}  # wall torch lights D, hangs on -D


WALL_LEVER = re.compile(r"L([NSEW]):")


def legalize(layers, rng):
    """Make the layout buildable (see rsv check_placement): give every component on an upper
    layer a sandstone block below it and every wall torch / wall lever a block behind it, or drop
    it (a wall lever is never dropped: it gets its block, possibly replacing a component)."""
    def full(li, z, x):
        return 0 <= z < len(layers[li]) and 0 <= x < len(layers[li][z]) and \
            (layers[li][z][x] in SOLID or layers[li][z][x].startswith("O:"))

    def free(li, z, x):
        return 0 <= z < len(layers[li]) and 0 <= x < len(layers[li][z]) and \
            not layers[li][z][x].startswith(("L:", "O:")) and not WALL_LEVER.match(layers[li][z][x])

    for li in range(len(layers)):
        for z, row in enumerate(layers[li]):
            for x, tok in enumerate(row):
                m = WALL_LEVER.match(tok)
                if m:  # wall lever (epoch 1): needs a full block behind it
                    dx, dz = OPP[m.group(1)]
                    if not full(li, z + dz, x + dx):
                        if free(li, z + dz, x + dx):
                            layers[li][z + dz][x + dx] = "#"
                        else:
                            row[x] = "L:" + tok[3:]  # no room: a floor lever (levers are on layer 1)
                    continue
                if len(tok) == 2 and tok[0] == "t":  # wall torch
                    dx, dz = OPP[tok[1]]
                    if not full(li, z + dz, x + dx):
                        if free(li, z + dz, x + dx) and rng.random() < 0.8:
                            layers[li][z + dz][x + dx] = "#"
                        else:
                            row[x] = "."
                    continue
                if li > 0 and tok.startswith(NEEDS_FLOOR) and not full(li - 1, z, x):
                    if free(li - 1, z, x) and rng.random() < 0.7:
                        layers[li - 1][z][x] = "#"
                    else:
                        row[x] = "."
    return layers


def render(layers, name="pbt"):
    out = [f"name: {name}"]
    for layer in layers:
        out.append("layer")
        out += [" ".join(row) for row in layer]
    return "\n".join(out) + "\n"


def check(src, work):
    """Return (status, detail). status in: ok, extract, unsupported, sequential, noisy, MISMATCH."""
    lay = os.path.join(work, "l.rsl")
    open(lay, "w").write(src)
    r = subprocess.run([RSV, "graph", lay], capture_output=True, text=True)
    if r.returncode:
        return "extract", r.stderr.strip()[-120:]
    g = os.path.join(work, "g.json")
    open(g, "w").write(r.stdout)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "graph2v.py"), g, "rs_impl",
                        os.path.join(work, "m.json")], capture_output=True, text=True)
    if r.returncode == 2:
        return "unsupported", r.stderr.strip()[:120]
    if r.returncode == 3:
        return "sequential", ""
    if r.returncode:
        return "graph2v_crash", r.stderr.strip()[-200:]
    v = os.path.join(work, "impl.v")
    open(v, "w").write(r.stdout)
    graph = json.loads(open(g).read())
    ins, outs = graph["inputs"], graph["outputs"]
    if not outs:
        return "no_outputs", ""
    res = {}
    for be in ("redstone", "redpiler"):
        r = subprocess.run([RSV, "cosim", lay, "--backend", be, "--max-ticks", "200"], capture_output=True, text=True)
        if r.returncode:
            return "cosim_error", f"{be}: {r.stderr.strip()[-120:]}"
        res[be] = json.loads(r.stdout)
    vectors = [row["in"] for row in res["redstone"]["rows"]]
    try:
        model = simulate([v], "rs_impl", ins, outs, work, vectors)
    except (SystemExit, ValueError) as e:
        return "model_sim_error", str(e)[:200]
    diffs = []
    for be in ("redstone", "redpiler"):
        for row in res[be]["rows"]:
            if not row["quiet"]:
                return "noisy", f"{be} does not settle on {row['in']}"
            if row["out"] != model[row["in"]]:
                diffs.append((be, row["in"], row["out"], model[row["in"]]))
    if diffs:
        return "MISMATCH", diffs
    live = any(len({model[x][o] for x in vectors}) > 1 for o in outs)
    comps = sum(1 for n in graph["nodes"] if n["type"] in ("torch", "repeater", "comparator"))
    rec = {"nodes": len(graph["nodes"]), "components": comps, "live": live}
    if graph.get("observers"):  # epoch 1: observed node type, and whether that output toggles
        types = {n["id"]: n["type"] for n in graph["nodes"]}
        rec["observers"] = [[types.get(i), len({model[x][o] for x in vectors}) > 1]
                            for o, i in sorted(graph["observers"].items())]
    return "ok", rec


def shrink(layers, work, kind):
    """Replace tokens by air while the same failure kind persists."""
    cur = [[row[:] for row in layer] for layer in layers]
    changed = True
    while changed:
        changed = False
        for li, layer in enumerate(cur):
            for z, row in enumerate(layer):
                for x, tok in enumerate(row):
                    if tok == "." or tok.startswith(("L:", "O:")) or WALL_LEVER.match(tok) or "@" in tok:
                        continue
                    for repl in (".", "#", "w"):
                        if repl == tok:
                            continue
                        row[x] = repl
                        st, _ = check(render(cur), work)
                        if st == kind:
                            tok = repl
                            changed = True
                            break
                        row[x] = tok
    return cur


def job(args):
    seed, out, epoch1 = args
    rng = random.Random(seed)
    layers = gen_layout(rng, epoch1)
    with tempfile.TemporaryDirectory(prefix="pbt_") as work:
        st, det = check(render(layers), work)
        rec = {"seed": seed, "status": st}
        if st in ("MISMATCH", "graph2v_crash", "model_sim_error", "cosim_error"):
            small = shrink(layers, work, st)
            _, det2 = check(render(small), work)
            path = os.path.join(out, f"fail_{st}_{seed}.rsl")
            open(path, "w").write(render(layers, f"pbt_{seed}_orig") + "\n% ---- shrunk ----\n" +
                                  "".join("% " + l + "\n" for l in render(small, f"pbt_{seed}").splitlines()))
            open(os.path.join(out, f"fail_{st}_{seed}.min.rsl"), "w").write(render(small, f"pbt_{seed}_min"))
            rec["detail"] = str(det2)[:600]
        elif st == "ok":
            rec.update(det)
        elif st == "extract":
            rec["detail"] = "oscillates" if "does not settle" in det else det[-120:]
        return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "pbt"))
    ap.add_argument("--epoch1", action="store_true", help="observer outputs and wall levers (epoch 1)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    seeds = [(a.seed * 1_000_003 + i, a.out, a.epoch1) for i in range(a.n)]
    counts = collections.Counter()
    recs = []
    with mp.Pool(a.jobs) as pool:
        for rec in pool.imap_unordered(job, seeds, chunksize=4):
            counts[rec["status"]] += 1
            recs.append(rec)
            if rec["status"] not in ("ok", "extract", "unsupported", "sequential", "no_outputs", "noisy"):
                print(f"  {rec['status']:<16} seed {rec['seed']}: {rec.get('detail', '')[:200]}", flush=True)
    live = [r for r in recs if r.get("live")]
    ok = [r for r in recs if r["status"] == "ok"]
    agg = {"ok_live": len(live), "ok_live_with_components": sum(1 for r in live if r["components"]),
           "max_nodes": max((r["nodes"] for r in ok), default=0),
           "mean_nodes": sum(r["nodes"] for r in ok) / max(len(ok), 1),
           "mismatches": counts["MISMATCH"],
           "extract_reasons": dict(collections.Counter(r.get("detail", "") for r in recs if r["status"] == "extract"))}
    json.dump({"n": a.n, "seed": a.seed, **({"epoch1": True} if a.epoch1 else {}), "counts": counts, **agg,
               "records": sorted(recs, key=lambda r: r["seed"])},
              open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print(json.dumps(dict(counts.most_common())))
    print(f"ok & non-constant outputs: {len(live)}; with >=1 torch/repeater/comparator: "
          f"{sum(1 for r in live if r['components'])}")
    sys.exit(1 if counts["MISMATCH"] else 0)


if __name__ == "__main__":
    main()
