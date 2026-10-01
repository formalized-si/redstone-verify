#!/usr/bin/env python3
"""Run the independent Tseitin encoder on real miters and compare it with what the funnel shipped.

    python3 tools/indep_enc/run_all.py --group NAME:DIR [--group NAME:DIR ...]
                 [--out results/exp_enc/run_all.json] [--jobs 6] [--cert-limit N] [--reps 3]
                 [--cake third_party/cake_lpr/cake_lpr] [--cadical cadical] [--skip-timing]

Every subdirectory of DIR that holds miter.aag and miter.cnf is a case (a certificate bundle, or the
directory that tools/indep_enc/make_refuted.py keeps for a rejected mutant).  For each case:

  1. encode miter.aag with the independent Rust encoder (default layout: V = M, constants substituted
     away) and, with --const-var, in the layout that mirrors the shipped file's convention;
  2. compare the independent CNF with the shipped miter.cnf using cnf_equal at all levels: exact,
     multiset, dedup_set, and "normalized" (the shipped file's constant variable M+1 eliminated by unit
     propagation, then equal as sets of clauses); and check whether --const-var output is
     byte-identical to the shipped file;
  3. run the shipped tools/aig2cnf.py on the same miter.aag (only RUN, never read here) and record
     whether it reproduces the shipped miter.cnf byte for byte, plus its CNF size;
  4. feed the INDEPENDENT CNF to CaDiCaL with LRAT output.  UNSAT: the proof is checked by cake_lpr and
     the verdict is the exact stdout line "s VERIFIED UNSAT" (cake_lpr exits 0 even when it rejects);
     as a negative control the same LRAT against the CNF minus its goal unit clause must be rejected.
     SAT (a refuted miter): the model is evaluated on the AIG by a small evaluator written for this
     test: the output must be 1 and every AND variable must equal the value the evaluator computes;
     the shipped CNF must be SAT too;
  5. (after the parallel phase, sequentially) time both encoders, best of --reps runs.

--cert-limit N runs step 4 only for the first N cases of each group (default: all).
Everything is recorded in --out (JSON); summarize.py turns it into results/exp_enc/summary.*.
"""
import argparse
import filecmp
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import REPO, ensure_binary, parse_dimacs, run_rust, write_dimacs  # noqa: E402
import cnf_equal  # noqa: E402

SHIPPED_ENC = REPO / "tools" / "aig2cnf.py"
NICE = ["nice", "-n", "10"]


# ------------------------------------------------------------------- a small AIG evaluator (test)

def read_aag(path):
    """Canonical ASCII AIGER as Yosys writes it: returns (M, inputs, output_lit, {var: (r0, r1)}).
    Written for this test only (the encoder has its own, stricter parser)."""
    lines = Path(path).read_text().split("\n")
    h = lines[0].split()
    assert h[0] == "aag", h
    m, i, l, o, a = map(int, h[1:6])
    assert l == 0 and o == 1, h
    inputs = [int(lines[1 + k]) >> 1 for k in range(i)]
    out = int(lines[1 + i])
    ands = {}
    for k in range(a):
        lhs, r0, r1 = map(int, lines[2 + i + k].split())
        ands[lhs >> 1] = (r0, r1)
    return m, inputs, out, ands


def evaluate(aag, input_values):
    """Value of every variable given {input var: bool}; iterative (deep circuits)."""
    m, inputs, out, ands = aag
    val = {0: False, **input_values}
    for root in ands:
        if root in val:
            continue
        stack = [root]
        while stack:
            v = stack[-1]
            if v in val:
                stack.pop()
                continue
            r0, r1 = ands[v]
            todo = [x >> 1 for x in (r0, r1) if (x >> 1) not in val]
            if todo:
                stack.extend(todo)
                continue
            val[v] = (val[r0 >> 1] ^ bool(r0 & 1)) and (val[r1 >> 1] ^ bool(r1 & 1))
            stack.pop()
    return val


def lit_value(val, lit):
    return val[lit >> 1] ^ bool(lit & 1)


# ------------------------------------------------------------------------------------- helpers

def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cnf_stats(path):
    nv, nc, cl = parse_dimacs(path)
    return {"bytes": os.path.getsize(path), "vars": nv, "clauses": len(cl), "declared": nc}


def solve(cadical, cnf, lrat=None):
    """Run CaDiCaL (with LRAT output if given).  Returns (rc, seconds, model or None)."""
    cmd = NICE + [cadical]
    if lrat:
        cmd += ["--lrat", "--no-binary"]
    cmd += ["-q", str(cnf)] + ([str(lrat)] if lrat else [])
    t0 = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True, text=True)
    dt = time.perf_counter() - t0
    model = None
    if p.returncode == 10:
        model = {}
        for line in p.stdout.splitlines():
            if line.startswith("v"):
                for tok in line.split()[1:]:
                    x = int(tok)
                    if x:
                        model[abs(x)] = x > 0
    return p.returncode, dt, model


def lrat_lines(path):
    n = 0
    with open(path, "rb") as f:
        for _ in f:
            n += 1
    return n


def cake_check(cake, cnf, lrat):
    t0 = time.perf_counter()
    p = subprocess.run(NICE + [str(cake), str(cnf), str(lrat)], capture_output=True, text=True)
    dt = time.perf_counter() - t0
    verified = p.returncode == 0 and "s VERIFIED UNSAT" in p.stdout.split("\n")
    last = [l for l in (p.stdout + p.stderr).splitlines() if l.strip()]
    return verified, dt, p.returncode, (last[-1] if last else "")


# --------------------------------------------------------------------------------- one case

def run_case(job):
    d, group, do_cert, cadical, cake, rust_bin = job
    d = Path(d)
    r = {"name": d.name, "group": group, "dir": str(d)}
    aag_path, ship = d / "miter.aag", d / "miter.cnf"
    aag = read_aag(aag_path)
    m = aag[0]
    hdr = aag_path.read_text().split("\n")[0].split()
    r.update({"M": int(hdr[1]), "I": int(hdr[2]), "A": int(hdr[5]),
              "aag_bytes": aag_path.stat().st_size})
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        ind, indcv, py = td / "ind.cnf", td / "indcv.cnf", td / "py.cnf"
        p = run_rust(aag_path, ind, rust_bin)
        if p.returncode != 0:
            r["error"] = f"independent encoder rejected miter.aag: {p.stderr.strip()}"
            return r
        p = run_rust(aag_path, indcv, rust_bin, constvar=True)
        if p.returncode != 0:
            r["error"] = f"independent encoder (--const-var) rejected miter.aag: {p.stderr.strip()}"
            return r
        p = subprocess.run([sys.executable, str(SHIPPED_ENC), str(aag_path), str(py)],
                           capture_output=True, text=True)
        r["python_rc"] = p.returncode
        r["python_reproduces_shipped_bytes"] = p.returncode == 0 and filecmp.cmp(py, ship, shallow=False)
        bundled = d / "aig2cnf.py"
        if bundled.exists():
            r["bundle_encoder_sha256_equals_tools"] = sha256(bundled) == sha256(SHIPPED_ENC)
        r["ind"] = cnf_stats(ind)
        r["ship"] = cnf_stats(ship)
        r["constvar_byte_identical_to_shipped"] = filecmp.cmp(indcv, ship, shallow=False)

        rep = cnf_equal.compare(ind, ship, false_var_b=m + 1, show=5)
        r["verdict"] = rep["verdict"]
        r["levels"] = {k: rep[k] for k in ("exact", "multiset", "dedup_set", "normalized")}
        r["kinds"] = {k: v for k, v in rep["kinds"].items() if v}
        r["normalized_diff"] = rep["normalized_diff"]
        rep0 = cnf_equal.compare(ind, ship)
        r["verdict_without_constant_elimination"] = rep0["verdict"]
        rep_cv = cnf_equal.compare(indcv, ship)
        r["constvar_verdict"] = rep_cv["verdict"]
        if rep["verdict"] != "normalized" and rep["verdict"] not in ("exact", "multiset", "dedup_set"):
            r["examples"] = rep["examples"]

        if do_cert:
            lrat = td / "ind.lrat"
            rc, dt, model = solve(cadical, ind, lrat)
            r["cadical_rc"] = rc
            r["cadical_seconds"] = round(dt, 3)
            rs, _, ship_model = solve(cadical, ship)
            r["shipped_cnf_cadical_rc"] = rs
            if rc == 20:
                r["result"] = "UNSAT"
                r["lrat_bytes"] = lrat.stat().st_size
                r["lrat_lines"] = lrat_lines(lrat)
                ship_lrat = d / "miter.lrat"
                if ship_lrat.exists():
                    r["shipped_lrat_bytes"] = ship_lrat.stat().st_size
                    r["shipped_lrat_lines"] = lrat_lines(ship_lrat)
                v, dt, crc, last = cake_check(cake, ind, lrat)
                r["cake_verified_unsat"] = v
                r["cake_seconds"] = round(dt, 3)
                r["cake_last_line"] = last
                # negative control: the same proof against the CNF without its goal unit clause
                # (which the proof must use) has to be REJECTED, so the grep for the verdict line
                # cannot be passing vacuously
                nv, _, cl = parse_dimacs(ind)
                write_dimacs(td / "tampered.cnf", nv, cl[:-1])
                v2, _, _, _ = cake_check(cake, td / "tampered.cnf", lrat)
                r["cake_rejects_cnf_without_goal_unit"] = not v2
            elif rc == 10:
                r["result"] = "SAT"
                val = evaluate(aag, {v: model.get(v, False) for v in aag[1]})
                out_ok = lit_value(val, aag[2])
                bad = [v for v in aag[3] if model.get(v, False) != val[v]]
                r["sat_model_output_is_1"] = bool(out_ok)
                r["sat_model_and_vars_disagreeing"] = len(bad)
                if rs == 10:
                    sval = evaluate(aag, {v: ship_model.get(v, False) for v in aag[1]})
                    r["shipped_sat_model_output_is_1"] = bool(lit_value(sval, aag[2]))
                    r["shipped_sat_model_constant_var_false"] = not ship_model.get(m + 1, True)
            else:
                r["result"] = f"cadical rc {rc}"
    return r


# ------------------------------------------------------------------------------------ timing

def best_of(cmd, reps):
    best = None
    for _ in range(reps):
        t0 = time.perf_counter()
        p = subprocess.run(cmd, capture_output=True)
        dt = time.perf_counter() - t0
        if p.returncode != 0:
            return None
        best = dt if best is None else min(best, dt)
    return best


def time_case(r, rust_bin, reps):
    d = Path(r["dir"])
    with tempfile.TemporaryDirectory() as td:
        o = Path(td) / "o.cnf"
        tr = best_of([str(rust_bin), str(d / "miter.aag"), str(o)], reps)
        tp = best_of([sys.executable, str(SHIPPED_ENC), str(d / "miter.aag"), str(o)], reps)
    r["time_rust_s"] = round(tr, 4) if tr is not None else None
    r["time_python_s"] = round(tp, 4) if tp is not None else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--group", action="append", required=True, metavar="NAME:DIR")
    ap.add_argument("--out", default=str(REPO / "results" / "exp_enc" / "run_all.json"))
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--cert-limit", type=int, default=None)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--cake", default=str(REPO / "third_party" / "cake_lpr" / "cake_lpr"))
    ap.add_argument("--cadical", default="cadical")
    ap.add_argument("--skip-timing", action="store_true")
    args = ap.parse_args()
    rust_bin = str(ensure_binary())
    jobs = []
    for g in args.group:
        name, _, dirname = g.partition(":")
        cases = sorted(x for x in Path(dirname).iterdir()
                       if (x / "miter.aag").is_file() and (x / "miter.cnf").is_file())
        for k, c in enumerate(cases):
            do_cert = args.cert_limit is None or k < args.cert_limit
            jobs.append((str(c), name, do_cert, args.cadical, args.cake, rust_bin))
        print(f"group {name}: {len(cases)} cases from {dirname}", flush=True)
    t0 = time.time()
    results = []
    with ProcessPoolExecutor(max_workers=args.jobs) as ex:
        for k, r in enumerate(ex.map(run_case, jobs)):
            results.append(r)
            print(f"  [{k + 1}/{len(jobs)}] {r['group']}/{r['name']}: "
                  f"{r.get('error') or r.get('verdict')} "
                  f"{r.get('result', '')} "
                  f"{'cake-ok' if r.get('cake_verified_unsat') else ''}", flush=True)
    load = os.getloadavg()
    if not args.skip_timing:
        print("timing phase (sequential)", flush=True)
        for r in results:
            if "error" not in r:
                time_case(r, rust_bin, args.reps)
    doc = {"tool_versions": {}, "seconds_parallel_phase": round(time.time() - t0, 1),
           "loadavg_after_parallel_phase": [round(x, 2) for x in load],
           "timing_reps": args.reps, "cases": results}
    for name, cmd in (("cadical", [args.cadical, "--version"]), ("rustc", ["rustc", "--version"]),
                      ("python", [sys.executable, "--version"])):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True)
            doc["tool_versions"][name] = (p.stdout + p.stderr).strip().splitlines()[0]
        except OSError:
            doc["tool_versions"][name] = "unavailable"
    doc["shipped_encoder_sha256"] = sha256(SHIPPED_ENC)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(doc, indent=1))
    bad = [r for r in results if "error" in r or r.get("verdict") not in
           ("exact", "multiset", "dedup_set", "normalized")]
    badcert = [r for r in results if "result" in r and (
        (r["result"] == "UNSAT" and not (r.get("cake_verified_unsat") and
                                         r.get("cake_rejects_cnf_without_goal_unit"))) or
        (r["result"] == "SAT" and not (r.get("sat_model_output_is_1") and
                                       r.get("sat_model_and_vars_disagreeing") == 0)) or
        r["result"] not in ("SAT", "UNSAT"))]
    print(f"{len(results)} cases; {len(bad)} with an encoding difference or error; "
          f"{len(badcert)} with a certificate/model problem")
    for r in bad + badcert:
        print("  ATTENTION", r["group"], r["name"], r.get("error") or r.get("verdict"),
              r.get("cake_last_line", ""))
    return 1 if bad or badcert else 0


if __name__ == "__main__":
    sys.exit(main())
