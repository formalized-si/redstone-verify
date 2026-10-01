#!/usr/bin/env python3
"""Produce REFUTED miters: run the funnel's certify stage on every mutant in circuits/*/mutants/.

No bundle in results/bundles is refuted (bundles are made from accepted layouts only), so the
encoders would never see a satisfiable miter.  A mutant is rejected at stage 4 (prove) but
tools/verify.py still runs stage 5 (certify) and, with --keep, leaves miter.aag and the shipped
encoder's miter.cnf (SAT) in the kept directory.  This script collects those directories:

    python3 tools/indep_enc/make_refuted.py OUT_DIR [--only GLOB[,GLOB]] [--jobs 4] [--json F]

OUT_DIR/<circuit>__<mutant>/ then holds miter.aag, miter.cnf, miter.v ... (each is a case for
run_all.py --group refuted:sat:OUT_DIR).  Only directories that really contain a nonempty miter.aag
and miter.cnf are kept; the others (rejected before stage 5, e.g. an unbuildable layout) are listed
in the JSON report.  Requires rsv (cargo build --release in rsv/), yosys, cadical, as `make setup`.
Nothing here is part of the trusted base: it only supplies inputs.
"""
import argparse
import fnmatch
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def find_mutants():
    return sorted(REPO.glob("circuits/*/mutants/*.rsl"))


def top_of(spec):
    m = re.search(r"^\s*module\s+([A-Za-z_][A-Za-z0-9_]*)", spec.read_text(), re.M)
    return m.group(1)


def one(job):
    lay, out_root = job
    circuit = lay.parent.parent.name
    name = f"{circuit}__{lay.stem}"
    spec = lay.parent.parent / "spec.v"
    work = out_root / name
    if work.exists():
        shutil.rmtree(work)
    cmd = ["nice", "-n", "10", sys.executable, str(REPO / "tools" / "verify.py"), str(lay),
           "--spec", str(spec), "--top", top_of(spec), "--certify-only", "--keep", str(work)]
    seed = lay.parent.parent / "seed.rsl"
    if seed.exists():
        cmd += ["--seed", str(seed)]
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO)
    # the last line "== VERDICT: layout" (the first "== layout" line is a header)
    verdicts = [l[3:].split(":")[0].strip() for l in p.stdout.splitlines()
                if l.startswith("== ") and ":" in l]
    verdict = verdicts[-1] if verdicts else "no verdict"
    ok = all((work / f).is_file() and (work / f).stat().st_size > 0 for f in ("miter.aag", "miter.cnf"))
    if not ok:
        if work.exists():
            shutil.rmtree(work)
    else:
        # only the inputs and the two files the encoders are compared on are of interest
        for f in list(work.iterdir()):
            if f.name not in ("miter.aag", "miter.cnf", "miter.v", "aiger.ys", "divzero_map.v"):
                if f.is_dir():
                    shutil.rmtree(f)
                else:
                    f.unlink()
    return {"name": name, "verdict": verdict, "kept": ok, "rc": p.returncode}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--only", default=None, help="comma separated globs on '<circuit>__<mutant>'")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    out = Path(args.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    muts = find_mutants()
    if args.only:
        pats = args.only.split(",")
        muts = [m for m in muts
                if any(fnmatch.fnmatch(f"{m.parent.parent.name}__{m.stem}", p) for p in pats)]
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        res = list(ex.map(one, [(m, out) for m in muts]))
    kept = [r for r in res if r["kept"]]
    from collections import Counter
    print(f"{len(muts)} mutants, {len(kept)} miters kept in {out}; verdicts "
          f"{dict(Counter(r['verdict'] for r in res))}")
    for r in res:
        if not r["kept"]:
            print(f"  not kept: {r['name']}: {r['verdict']} rc={r['rc']}")
    if args.json:
        Path(args.json).write_text(json.dumps({"mutants": len(muts), "kept": len(kept),
                                               "results": res}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
