#!/usr/bin/env python3
"""Random layouts in the real game: PBT layouts (tools/pbt.py, seed stream of campaign 2) run through vanilla Minecraft 1.21.1.

  pbt_vanilla.py gen   [--n 200] [--scan 800] [--seed 11] [--out results/pbt_vanilla]
  pbt_vanilla.py mutants [--per-layout 1] [--max 100] [--out results/pbt_vanilla]
  pbt_vanilla.py check [--out results/pbt_vanilla]

gen   scans the first --scan seeds of the campaign (seed * 1_000_003 + i), keeps the layouts that are inside the supported subset, have
      a non-constant output and at least one torch, repeater or comparator, takes the first --n of them and writes layouts/pbt_<seed>.rsl.
      Build the client script with `tools/mc_script.py --no-shots --out OUT OUT/layouts/*.rsl`, run the mod (tools/mcshots) and put
      its probe file at OUT/probe.txt.
mutants  positive control for the harness: for the layouts of `gen`, single-block mutants (tools/mutate.py) that are buildable, inside the
      subset, settle, keep the ports and change the engine's lamp states on at least one lever assignment. They go to OUT/mutants/ with
      index.json (parent, vectors where the mutant differs from its parent). Run them through the game like the originals (OUT = a
      separate directory with its own manifest.json/probe.txt); `check --parent-index` then also counts the differences vanilla shows
      against the parent's model, which must be exactly the predicted ones.
check compares, for every probed lever assignment, the lamps read back from vanilla with the MCHPRS vanilla-port engine (manifest.json)
      and with the formal model (graph2v Verilog, Icarus). Writes OUT/summary.json.
"""
import argparse
import json
import multiprocessing as mp
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import pbt  # noqa: E402
from verify import simulate  # noqa: E402


def candidate(args):
    seed = args
    layers = pbt.gen_layout(random.Random(seed), False)
    src = pbt.render(layers, f"pbt_{seed}")
    with tempfile.TemporaryDirectory(prefix="pbtv_") as work:
        st, det = pbt.check(src, work)
    if st == "ok" and det["live"] and det["components"]:
        return seed, src, det
    return seed, None, st


def model_table(src, work):
    lay = os.path.join(work, "l.rsl")
    open(lay, "w").write(src)
    g = subprocess.run([pbt.RSV, "graph", lay], capture_output=True, text=True, check=True).stdout
    open(os.path.join(work, "g.json"), "w").write(g)
    v = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "graph2v.py"), os.path.join(work, "g.json"), "rs_impl",
                        os.path.join(work, "m.json")], capture_output=True, text=True, check=True).stdout
    open(os.path.join(work, "impl.v"), "w").write(v)
    graph = json.loads(g)
    ins, outs = graph["inputs"], graph["outputs"]
    return simulate([os.path.join(work, "impl.v")], "rs_impl", ins, outs, work, list(range(1 << len(ins))))


def gen(a):
    out = os.path.join(ROOT, a.out)
    os.makedirs(os.path.join(out, "layouts"), exist_ok=True)
    seeds = [a.seed * 1_000_003 + i for i in range(a.scan)]
    chosen = []
    with mp.Pool() as pool:
        for seed, src, det in pool.imap(candidate, seeds, chunksize=4):
            if src and len(chosen) < a.n:
                chosen.append({"seed": seed, "nodes": det["nodes"], "components": det["components"]})
                open(os.path.join(out, "layouts", f"pbt_{seed}.rsl"), "w").write(src)
    json.dump({"seed": a.seed, "scan": a.scan, "selected": chosen}, open(os.path.join(out, "selection.json"), "w"), indent=1)
    print(f"{len(chosen)} layouts of the first {a.scan} seeds -> {out}/layouts")


def mutants(a):
    import mutate
    out = os.path.join(ROOT, a.out)
    md = os.path.join(out, "mutants")
    os.makedirs(md, exist_ok=True)
    sel = json.load(open(os.path.join(out, "selection.json")))["selected"]
    index = []
    for ent in sel:
        if len(index) >= a.max:
            break
        seed = ent["seed"]
        src = open(os.path.join(out, "layouts", f"pbt_{seed}.rsl")).read()
        with tempfile.TemporaryDirectory(prefix="pbtm_") as w:
            ptab = model_table(src, w)
        lay = os.path.join(w, "x") if False else None
        head, layers = mutate.parse(os.path.join(out, "layouts", f"pbt_{seed}.rsl"))
        cand = list(mutate.mutants(layers))
        random.Random(seed).shuffle(cand)
        got = 0
        for li, z, x, alt in cand:
            if got >= a.per_layout:
                break
            ml = [[list(r) for r in L] for L in layers]
            ml[li][z][x] = alt
            msrc = mutate.render([f"name: pbtm_{seed}_{li}_{z}_{x}"], ml)
            with tempfile.TemporaryDirectory(prefix="pbtm_") as w:
                st, det = pbt.check(msrc, w)
                if st != "ok":
                    continue
                try:
                    mtab = model_table(msrc, w)
                except Exception:
                    continue
            if set(mtab) != set(ptab):
                continue
            diff = sorted(v for v in ptab if mtab[v] != ptab[v])
            if not diff:
                continue
            name = f"pbtm_{seed}_{li}_{z}_{x}"
            open(os.path.join(md, name + ".rsl"), "w").write(msrc)
            index.append({"layout": f"results/pbt_vanilla/mutants/{name}.rsl", "parent": f"results/pbt_vanilla/layouts/pbt_{seed}.rsl",
                          "cell": [li, z, x], "to": alt, "differs_on": diff})
            got += 1
    json.dump(index, open(os.path.join(md, "index.json"), "w"), indent=1)
    print(f"{len(index)} mutants -> {md}")


def check(a):
    out = os.path.join(ROOT, a.out)
    manifest = json.load(open(os.path.join(out, "manifest.json")))
    probes = {}
    for line in open(os.path.join(out, "probe.txt")):
        if line.startswith("#") or "\t" not in line:
            continue
        label, state = line.rstrip("\n").split("\t")
        lay, vec, lamp = label.split("|")
        probes.setdefault(lay, {}).setdefault(int(vec), {})[lamp] = int("lit=true" in state)
    pidx = {}
    if a.parent_index:
        pidx = {e["layout"]: e for e in json.load(open(os.path.join(ROOT, a.parent_index)))}
    rows, tot, bad_engine, bad_model = [], 0, 0, 0
    det_pred, det_seen, det_missed = 0, 0, 0
    for m in manifest:
        lay = m["layout"]
        got = probes.get(lay, {})
        with tempfile.TemporaryDirectory() as w:
            tab = model_table(open(os.path.join(ROOT, lay)).read(), w)
        vs_model = sorted(v for v in got if got[v] != tab[v])
        vs_engine = sorted(v for v in got if str(v) in m["engine"] and got[v] != m["engine"][str(v)])
        tot += len(got)
        bad_engine += len(vs_engine)
        bad_model += len(vs_model)
        if lay in pidx:
            with tempfile.TemporaryDirectory() as w:
                ptab = model_table(open(os.path.join(ROOT, pidx[lay]["parent"])).read(), w)
            seen = sorted(v for v in got if got[v] != ptab[v])
            pred = sorted(set(pidx[lay]["differs_on"]) & set(got))
            det_pred += len(pred)
            det_seen += len(seen)
            det_missed += len(set(pred) - set(seen))
            row_extra = {"predicted_differences": pred, "observed_differences_from_parent": seen}
        else:
            row_extra = {}
        rows.append({**row_extra, "layout": lay, "inputs": len(m["inputs"]), "outputs": len(m["outputs"]), "vectors": len(got),
                     "exhaustive": len(got) == 2 ** len(m["inputs"]), "vanilla_vs_model": vs_model, "vanilla_vs_engine": vs_engine})
    summ = {"layouts": len(rows), "vectors": tot, "layouts_without_probes": sum(r["vectors"] == 0 for r in rows),
            "exhaustive_layouts": sum(r["exhaustive"] for r in rows), "vanilla_vs_model_mismatch_vectors": bad_model,
            "vanilla_vs_engine_mismatch_vectors": bad_engine,
            "layouts_with_mismatch": [r["layout"] for r in rows if r["vanilla_vs_model"] or r["vanilla_vs_engine"]]}
    if pidx:
        summ.update(mutants_with_observed_difference=sum(bool(r["observed_differences_from_parent"]) for r in rows),
                    predicted_difference_vectors=det_pred, observed_difference_vectors=det_seen, predicted_but_not_observed=det_missed)
    json.dump({"summary": summ, "rows": rows}, open(os.path.join(out, "summary.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))
    sys.exit(1 if bad_model or bad_engine or summ["layouts_without_probes"] else 0)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    g = sp.add_parser("gen")
    g.add_argument("--n", type=int, default=200)
    g.add_argument("--scan", type=int, default=800)
    g.add_argument("--seed", type=int, default=11)
    g.add_argument("--out", default="results/pbt_vanilla")
    mu = sp.add_parser("mutants")
    mu.add_argument("--per-layout", type=int, default=1)
    mu.add_argument("--max", type=int, default=100)
    mu.add_argument("--out", default="results/pbt_vanilla")
    c = sp.add_parser("check")
    c.add_argument("--out", default="results/pbt_vanilla")
    c.add_argument("--parent-index", default=None, help="mutants/index.json: also count differences from the parent layout")
    a = ap.parse_args()
    {"gen": gen, "mutants": mutants, "check": check}[a.cmd](a)


if __name__ == "__main__":
    main()
