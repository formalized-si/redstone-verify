#!/usr/bin/env python3
"""Differential and semantic test of the Tseitin encoders on random small AIGs.

For every random AIG (3..12 inputs, 0..60 ANDs, random polarities, constants, shared fanins,
degenerate gates x&x and x&-x, symbol table / comment section present or absent) the test runs the
independent Rust encoder (and, with --shipped, the shipped Python encoder) and checks each CNF three
ways, none of which looks at how the encoder works:

  (i)   Tseitin correctness by brute force over ALL 2^n input vectors, bit-parallel: with every AIG
        variable set to its evaluated value, the CNF is satisfied exactly on the input vectors on
        which the output evaluates to 1.  V must be M, or M+1 for the constant-false-variable
        layouts (shipped, and the Rust --const-var mode), where variable M+1 evaluates to False.
  (ii)  with CaDiCaL: the CNF is satisfiable iff some input makes the output 1; if it is, the model
        restricted to the AIG variables is the evaluation of its own input vector.
  (iii) per-input checks with CaDiCaL on up to 3 vectors with output 1 and 3 with output 0: CNF plus
        the input as unit clauses is SAT iff the output is 1; when SAT, the AIG variables are
        forced (CNF + inputs + "some AIG variable differs from its evaluation" is UNSAT).  This is
        the check that a weakened encoding (a dropped clause) cannot pass.
  (iv)  with --shipped: Rust default layout vs the shipped CNF must be "normalized" (constant
        variable eliminated) and Rust --const-var vs the shipped CNF must be byte-identical.

    python3 tools/indep_enc/test_random.py [--n 2000] [--seed 1] [--jobs 4]
                                           [--shipped tools/aig2cnf.py] [--json OUT.json]
"""
import argparse
import json
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (REPO, AIG, ensure_binary, parse_dimacs, random_aig, run_rust,  # noqa: E402
                    solve_cadical, write_dimacs)
import cnf_equal  # noqa: E402


def check_cnf(aig, cnf, label, tmp, rng, cadical, const_var=False):
    """All three checks on one CNF file.  Returns (failures, stats).

    const_var=True: the encoding may use variable M+1 as a constant-false variable (the shipped
    layout and the Rust --const-var layout); its evaluated value is False.  Otherwise the CNF must
    have exactly M variables."""
    fails = []
    st = {"tt_checked": 0, "solver_calls": 0}
    nv, nc, cl = parse_dimacs(cnf)
    m, ni = aig.m, aig.ni
    if nc != len(cl):
        fails.append(f"{label}: header declares {nc} clauses, file has {len(cl)}")
    if nv != m and not (const_var and nv == m + 1):
        fails.append(f"{label}: header has {nv} variables, AIG has {m}")
    if any(abs(l) > nv or l == 0 for c in cl for l in c):
        fails.append(f"{label}: literal outside 1..{nv}")

    tt, mask, lit = aig.truth_tables()
    out_tt = lit(aig.output)
    if nv == m + 1:
        tt = tt + [0]  # the constant-false variable

    # (i) brute force over all inputs, bit-parallel
    if not fails:
        st["tt_checked"] = 1
        cnf_tt = mask
        for c in cl:
            ct = 0
            for l in c:
                v = tt[abs(l)]
                ct |= (v ^ mask) if l < 0 else v
            cnf_tt &= ct
        if cnf_tt != out_tt:
            bad = cnf_tt ^ out_tt
            x = (bad & -bad).bit_length() - 1
            fails.append(f"{label}: (i) CNF under the evaluated assignment is "
                         f"{'satisfied' if (cnf_tt >> x) & 1 else 'falsified'} on input vector "
                         f"{x} but the output is {(out_tt >> x) & 1}")

    # (ii) satisfiability
    sat_expected = out_tt != 0
    sat, model = solve_cadical(cnf, cadical)
    st["solver_calls"] += 1
    if sat != sat_expected:
        fails.append(f"{label}: (ii) solver says {'SAT' if sat else 'UNSAT'}, "
                     f"expected {'SAT' if sat_expected else 'UNSAT'}")
    elif sat:
        x = sum((1 << i) for i in range(ni) if model.get(i + 1, False))
        val, _ = aig.eval_vector(x)
        if not aig.out_value(x):
            fails.append(f"{label}: (ii) SAT model's input vector {x} does not make the output 1")
        bad = [v for v in range(1, m + 1) if model.get(v, False) != val[v]]
        if bad:
            fails.append(f"{label}: (ii) SAT model disagrees with the evaluation on variables "
                         f"{bad[:5]}")

    # (iii) per-input checks
    size = 1 << ni
    ones = [x for x in range(size) if (out_tt >> x) & 1]
    zeros = [x for x in range(size) if not (out_tt >> x) & 1]
    sample = rng.sample(ones, min(3, len(ones))) + rng.sample(zeros, min(3, len(zeros)))
    f = Path(tmp) / f"q_{label}.cnf"
    for x in sample:
        val, _ = aig.eval_vector(x)
        units = [(i + 1) if val[i + 1] else -(i + 1) for i in range(ni)]
        write_dimacs(f, nv, cl + [(u,) for u in units])
        s, _ = solve_cadical(f, cadical)
        st["solver_calls"] += 1
        want = aig.out_value(x)
        if s != want:
            fails.append(f"{label}: (iii) input {x}: CNF+inputs is "
                         f"{'SAT' if s else 'UNSAT'}, output is {int(want)}")
            continue
        if s and m > ni:
            differs = tuple((-v if val[v] else v) for v in range(ni + 1, m + 1))
            write_dimacs(f, nv, cl + [(u,) for u in units] + [differs])
            s2, _ = solve_cadical(f, cadical)
            st["solver_calls"] += 1
            if s2:
                fails.append(f"{label}: (iii) input {x}: some AIG variable is not forced by the "
                             f"inputs (CNF has a spurious model)")
    return fails, st


def one(args):
    i, seed, shipped, cadical, binary = args
    rng = random.Random(seed * 1_000_003 + i)
    aig = random_aig(rng)
    res = {"i": i, "ni": aig.ni, "na": len(aig.ands), "fails": [], "stats": {}, "cmp": None}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        aag = tmp / "t.aag"
        aag.write_text(aig.to_aag(symbols=rng.random() < 0.7, comment=rng.random() < 0.5))
        tt, mask, lit = aig.truth_tables()
        res["sat"] = lit(aig.output) != 0
        outs = {}
        p = run_rust(aag, tmp / "rust.cnf", binary)
        if p.returncode != 0:
            res["fails"].append(f"rust: encoder rejected a valid AIG: {p.stderr.strip()}")
        else:
            outs["rust"] = tmp / "rust.cnf"
        p = run_rust(aag, tmp / "rustc.cnf", binary, constvar=True)
        if p.returncode != 0:
            res["fails"].append(f"rust_constvar: encoder rejected a valid AIG: {p.stderr.strip()}")
        else:
            outs["rust_constvar"] = tmp / "rustc.cnf"
        if shipped:
            p = subprocess.run([sys.executable, str(shipped), str(aag), str(tmp / "ship.cnf")],
                               capture_output=True, text=True)
            if p.returncode != 0:
                res["fails"].append(f"shipped: encoder rejected a valid AIG: {p.stderr.strip()}")
            else:
                outs["shipped"] = tmp / "ship.cnf"
        for label, path in outs.items():
            f, st = check_cnf(aig, path, label, tmp, rng, cadical, const_var=(label != "rust"))
            res["fails"] += f
            res["stats"][label] = st
        if "rust" in outs and "shipped" in outs:
            # default layout vs shipped: never exact (different variable count); the constant
            # variable M+1 of the shipped file is eliminated for the "normalized" level
            rep = cnf_equal.compare(outs["rust"], outs["shipped"], false_var_b=aig.m + 1)
            res["cmp"] = rep["verdict"]
            res["cmp_kinds"] = {k: v for k, v in rep["kinds"].items() if v}
            if rep["verdict"] != "normalized":
                res["fails"].append(f"rust vs shipped: verdict {rep['verdict']} (want normalized)")
        if "rust_constvar" in outs and "shipped" in outs:
            rep = cnf_equal.compare(outs["rust_constvar"], outs["shipped"])
            res["cmp_cv"] = rep["verdict"]
            if rep["verdict"] != "exact":
                res["fails"].append(f"rust --const-var vs shipped: verdict {rep['verdict']} "
                                    f"(want exact)")
        if res["fails"]:
            res["aag"] = aag.read_text()
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--shipped", default=None, help="path of the shipped tools/aig2cnf.py")
    ap.add_argument("--cadical", default="cadical")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    binary = ensure_binary()
    t0 = time.time()
    work = [(i, args.seed, args.shipped, args.cadical, str(binary)) for i in range(args.n)]
    results = []
    with ProcessPoolExecutor(max_workers=args.jobs) as ex:
        for k, r in enumerate(ex.map(one, work, chunksize=8)):
            results.append(r)
            if (k + 1) % 250 == 0:
                print(f"  {k + 1}/{args.n} AIGs ({time.time() - t0:.0f}s)", flush=True)
    labels = ["rust", "rust_constvar"] + (["shipped"] if args.shipped else [])
    summary = {
        "aigs": len(results),
        "seed": args.seed,
        "sat_aigs": sum(r["sat"] for r in results),
        "unsat_aigs": sum(not r["sat"] for r in results),
        "inputs_range": [min(r["ni"] for r in results), max(r["ni"] for r in results)],
        "ands_range": [min(r["na"] for r in results), max(r["na"] for r in results)],
        "encoders": {},
        "seconds": round(time.time() - t0, 1),
    }
    for lab in labels:
        rs = [r for r in results if lab in r["stats"]]
        bad = [r for r in results if any(f.startswith(lab + ":") for f in r["fails"])]
        summary["encoders"][lab] = {
            "aigs_checked": len(rs),
            "aigs_failed": len(bad),
            "truth_table_checks": sum(r["stats"][lab]["tt_checked"] for r in rs),
            "solver_calls": sum(r["stats"][lab]["solver_calls"] for r in rs),
        }
    if args.shipped:
        cmp = {}
        kinds = {}
        for r in results:
            if r["cmp"]:
                cmp[r["cmp"]] = cmp.get(r["cmp"], 0) + 1
                for k, v in r.get("cmp_kinds", {}).items():
                    kinds[k] = kinds.get(k, 0) + v
        summary["rust_vs_shipped_verdicts"] = cmp
        summary["rust_vs_shipped_difference_kinds_total"] = kinds
        cv = {}
        for r in results:
            if r.get("cmp_cv"):
                cv[r["cmp_cv"]] = cv.get(r["cmp_cv"], 0) + 1
        summary["rust_constvar_vs_shipped_verdicts"] = cv
    print(json.dumps(summary, indent=1))
    failed = [r for r in results if r["fails"]]
    if args.json:
        Path(args.json).write_text(json.dumps(summary, indent=1))
    if failed:
        print(f"FAIL: {len(failed)} AIG(s) with problems; first ones:")
        for r in failed[:5]:
            print("  AIG", r["i"], r["fails"][:3])
            print("  " + r["aag"].replace("\n", "\n  "))
        return 1
    print(f"PASS: test_random ({len(results)} random AIGs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
