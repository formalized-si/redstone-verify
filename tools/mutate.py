#!/usr/bin/env python3
"""Mutation analysis: how many single-block mutants of an accepted layout do tests catch, and how
many does the proof catch?

  mutate.py circuits/xor2/cand_comparators.rsl [--max 300] [--seed 1] [--jobs 8] [--out results/mutants]

A mutant replaces one non-port cell by another block (or fills an air cell next to the circuit).
Each mutant goes through tools/verify.py and is classified:
  invalid     : not buildable, oscillates, outside the subset, or ports changed (extract/subset/ports)
  equivalent  : ACCEPT (proof + certificate) -- a correct variant, sometimes smaller
  killed      : proof fails; `tests_pass` records whether the engine run (all vectors up to 16
                inputs, else 2n+2 structured + 4096 sampled; 4096 sampled only up to epoch 0.1, which
                produced results/mutants/) still agreed with the spec, i.e. the bug escapes testing
Sanity counters that must stay 0: model != engine, proof ok but engine != spec.
"""
import argparse
import collections
import json
import multiprocessing as mp
import os
import random
import shutil
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALT = [".", "#", "w", "t", "tN", "tS", "tE", "tW", "r1N", "r1S", "r1E", "r1W",
       "cN", "cS", "cE", "cW", "sN", "sS", "sE", "sW"]


def parse(path):
    head, layers = [], []
    for raw in open(path):
        line = raw.split("%")[0].rstrip()
        if not line.strip():
            continue
        if line.strip() == "layer":
            layers.append([])
        elif layers:
            layers[-1].append(line.split())
        else:
            head.append(line.strip())
    return head, layers


def render(head, layers):
    out = list(head)
    for layer in layers:
        out.append("layer")
        out += [" ".join(r) for r in layer]
    return "\n".join(out) + "\n"


def mutants(layers):
    cells = [(li, z, x) for li, L in enumerate(layers) for z, row in enumerate(L) for x in range(len(row))]
    occ = {c for c in cells if layers[c[0]][c[1]][c[2]] != "."}
    near = set()
    for li, z, x in occ:
        for dz, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            near.add((li, z + dz, x + dx))
    for li, z, x in cells:
        tok = layers[li][z][x]
        if tok.startswith(("L:", "O:")):
            continue
        if tok == ".":
            if (li, z, x) in near:
                for alt in ("#", "w"):
                    yield (li, z, x, alt)
            continue
        for alt in ALT:
            if alt != tok:
                yield (li, z, x, alt)


def job(args):
    lay, spec, top, work_root, m = args
    head, layers = parse(lay)
    li, z, x, alt = m
    old = layers[li][z][x]
    layers[li][z][x] = alt
    with tempfile.TemporaryDirectory(dir=work_root) as w:
        p = os.path.join(w, "m.rsl")
        open(p, "w").write(render(head, layers))
        out = os.path.join(w, "r.json")
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "verify.py"), p, "--spec", spec,
                        "--top", top, "--keep", os.path.join(w, "k"), "--json", out],
                       capture_output=True, text=True)
        rep = json.load(open(out)) if os.path.exists(out) else None
        blocks = rep.get("metrics", {}).get("blocks") if rep else None
    rec = {"cell": [li, z, x], "from": old, "to": alt}
    if rep is None:
        rec["class"] = "crash"
        return rec
    st = rep["stages"]
    first = next((k for k, v in st.items() if not v["ok"]), None)
    rec["first_fail"] = first
    cos = st.get("cosim_redstone", {})
    rec["tests_pass"] = cos.get("tests_vs_spec_pass")
    rec["exhaustive"] = cos.get("exhaustive")
    rec["model_engine_mismatch"] = any(st.get(f"cosim_{b}", {}).get("mismatches") for b in ("redstone", "redpiler"))
    if first in ("extract", "subset", "ports"):
        rec["class"] = "invalid"
    elif rep["verdict"] == "ACCEPT":
        rec["class"] = "equivalent"
        rec["blocks"] = blocks
    elif st.get("prove", {}).get("ok"):
        rec["class"] = "proved_but_rejected"  # e.g. engine disagrees or does not settle
    else:
        rec["class"] = "killed"
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("layout")
    ap.add_argument("--max", type=int, default=300)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "mutants"))
    a = ap.parse_args()
    d = os.path.dirname(os.path.abspath(a.layout))
    spec = os.path.join(d, "spec.v")
    top = re.search(r"module\s+(\w+)", open(spec).read()).group(1)
    _, layers = parse(a.layout)
    ms = list(mutants(layers))
    total = len(ms)
    random.Random(a.seed).shuffle(ms)
    ms = ms[:a.max]
    os.makedirs(a.out, exist_ok=True)
    work_root = tempfile.mkdtemp(prefix="mut_")
    with mp.Pool(a.jobs) as pool:
        recs = pool.map(job, [(a.layout, spec, top, work_root, m) for m in ms], chunksize=2)
    shutil.rmtree(work_root, ignore_errors=True)
    cls = collections.Counter(r["class"] for r in recs)
    killed = [r for r in recs if r["class"] == "killed"]
    summary = {
        "layout": os.path.relpath(a.layout, ROOT), "mutants_total": total, "sampled": len(ms),
        "classes": dict(cls),
        "killed_tests_pass": sum(1 for r in killed if r["tests_pass"]),
        "killed_tests_fail": sum(1 for r in killed if r["tests_pass"] is False),
        "exhaustive_tests": next((r["exhaustive"] for r in recs if r.get("exhaustive") is not None), None),
        "model_engine_mismatch": sum(1 for r in recs if r.get("model_engine_mismatch")),
        "proved_but_engine_differs": sum(1 for r in recs if r["class"] == "equivalent" and r.get("tests_pass") is False),
        "smaller_equivalent": sorted({r["blocks"] for r in recs if r["class"] == "equivalent" and r.get("blocks")}),
    }
    name = os.path.relpath(a.layout, ROOT).replace("/", "__")
    json.dump({"summary": summary, "records": recs}, open(os.path.join(a.out, name + ".json"), "w"), indent=1)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
