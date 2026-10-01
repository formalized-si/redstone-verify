#!/usr/bin/env python3
"""Experiment 5 (exp-weak): weak carry-chain faults that tests miss and the proof catches.

  exp_weak.py run   [--widths 12 13 14] [--jobs 4] [--repeat 3] [--seeds 5] [--only SUBSTR ...] [--redo]
                    [--state results/exp_weak/runs] [--scratch DIR]
  exp_weak.py table [--state results/exp_weak/runs] [--out results/exp_weak] [--title TEXT]
  EXP_WEAK_DIR=<dir> selects another experiment directory (layouts/, specs/, runs/), e.g. results/exp_weak/wide.

Layouts: results/exp_weak/layouts/skip<N>_<fault>.rsl from tools/gen_adder_skip.py (N-bit ripple adder with a
redundant whole-word carry-skip; six fault-free ones, `ok1`/`ok2`, and one-edit faults in the skip network).
Specs: circuits/add<N>/spec.v where it exists, else results/exp_weak/specs/add<N>/spec.v (same generator).

`run` sends every layout through the same sequence (records in <state>/<layout>.json, resumable):
  gate     the full funnel, tools/verify.py --keep (8 stages incl. its own co-simulation), timed
  cosim    the gate's co-simulation vector set (2n+2 structured + 4096 xorshift random) on the engine, vs the spec
  s1, s2   structured suites (baselines.structured tiers 1 and 2), engine vs spec
  s3       extra, adder-aware structured suite: all-propagate patterns (a = ~b) with one bit flipped, cin 0/1
  random   10^5, 10^6, 10^7 uniform random vectors on the miter AIG (numpy, 64 vectors per word), `--seeds`
           independent seeds per budget; seed 0 is the sample the tables use
  enum     exhaustive bit-parallel enumeration of the miter cone: time to the first counterexample and the full
           run (exact number of failing vectors -> exact activation probability p)
  abc      ABC `&cec -m` (and `dcec -m`) on the same miter AIG
  yosys    Yosys `sat -prove` (the funnel's stage 4, re-run alone)
  cert     the funnel's stage 5 on the refuted miter (AIGER export, Tseitin CNF, CaDiCaL: SAT)
  replay   every counterexample found by a model-based method is replayed on the engine (engine != spec)
`table` reads the records and writes summary.json, faults.json, gate_fault_free.json and table.md.

`rsv cosim` takes at most 32 inputs, so above 15 bits (33 inputs) the gate cannot issue ACCEPT and the engine-based
methods (cosim, s1-s3, replay) do not exist; the record then has "engine": false. Enumeration stops at 32 cone inputs.

Bit k of a vector is the k-th input in name-sorted order (graph.json "inputs"), as in `rsv cosim --vectors`.
Random and enumeration methods work on the certificate's miter (extracted model vs spec), like baselines.py.
"""
import argparse
import concurrent.futures as cf
import glob
import hashlib
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import baselines as bl  # noqa: E402

ROOT = bl.ROOT
OUT = os.environ.get("EXP_WEAK_DIR", os.path.join(ROOT, "results", "exp_weak"))
LAYOUTS = os.path.join(OUT, "layouts")
BUDGETS = [10 ** 5, 10 ** 6, 10 ** 7]
NAME_RE = re.compile(r"skip(\d+)_(ok\d|no_notx|no_rep|cut|rev_rep|no_cin)(?:_(\d+))?")
ABC_TIMEOUT = 900
ENGINE_MAX_INPUTS = 32


# ----------------------------------------------------------------------------- catalogue

def spec_of(n):
    frozen = os.path.join(ROOT, "circuits", f"add{n}", "spec.v")
    return frozen if os.path.exists(frozen) else os.path.join(OUT, "specs", f"add{n}", "spec.v")


def predict_log2p(n, fam, j):
    """Analytic activation probability 2^-k (derivation in docs/exp/exp-weak.md); None for fault-free."""
    if fam.startswith("ok"):
        return None
    return {"no_notx": n + 2, "no_rep": n - (j or 0), "rev_rep": n - (j or 0),
            "cut": n - (j or 0) + 1, "no_cin": n + 1}[fam]


def catalog(widths=None, only=None):
    jobs = []
    for p in sorted(glob.glob(os.path.join(LAYOUTS, "skip*.rsl"))):
        stem = os.path.basename(p)[:-4]
        m = NAME_RE.fullmatch(stem)
        if not m:
            continue
        n, fam, j = int(m[1]), m[2], (int(m[3]) if m[3] else None)
        if widths and n not in widths:
            continue
        if only and not any(s in stem for s in only):
            continue
        jobs.append({"stem": stem, "layout": p, "n": n, "family": fam, "j": j, "spec": spec_of(n), "top": f"add{n}",
                     "kind": "ok" if fam.startswith("ok") else "faulty", "pred_log2p": predict_log2p(n, fam, j)})
    jobs.sort(key=lambda j: (j["kind"] != "ok", j["n"], j["family"], j["j"] or 0))
    return jobs


# ----------------------------------------------------------------------------- helpers

def med(xs):
    return round(statistics.median(xs), 4) if xs else None


def timed(fn, repeat):
    """Run fn() `repeat` times; the first record with `times` (all runs) and `time_s` (median)."""
    recs = [fn()]
    while len(recs) < repeat and recs[0]["verdict"] != "timeout" and recs[0]["time_s"] < 120:
        recs.append(fn())
    r = dict(recs[0])
    r["times"] = [x["time_s"] for x in recs]
    r["time_s"] = med(r["times"])
    r["verdicts"] = sorted({x["verdict"] for x in recs})
    return r


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def abc_run(work, which, timeout=ABC_TIMEOUT):
    """baselines.m_abc with a timeout."""
    cmd = {"abc_dcec": "dcec -m", "abc_cec": "&get; &cec -m"}[which]
    bl.miter_aig(work)
    aig = os.path.join(work, "bl_miter.aig")
    t = time.perf_counter()
    try:
        r = bl.run(["yosys-abc", "-c", f"read_aiger {aig}; {cmd}"], timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"verdict": "timeout", "time_s": round(time.perf_counter() - t, 4)}
    dt = time.perf_counter() - t
    out = r.stdout + r.stderr
    if "NOT EQUIVALENT" in out:
        v = "detect"
    elif "are equivalent" in out or "is proved" in out.lower():
        v = "pass"
    else:
        v = "undecided"
    return {"verdict": v, "time_s": round(dt, 4)}


def rand_eval(sim, nvec, seed_seq, keep=8, words_cap=1 << 14):
    """nvec independent uniform random vectors through the miter cone (64 per word). Returns the number of failing
    vectors, the stream index of the first one and up to `keep` failing vectors (AIG input k = bit k)."""
    I = sim.I
    W = max(1, min(words_cap, -(-nvec // 64)))
    bg = np.random.PCG64(seed_seq)
    buf = np.zeros((sim.rows, W), dtype=np.uint64)
    R = [buf[i] for i in range(sim.rows)]
    prog = [(na, nb, R[a], R[b], R[d]) for na, nb, a, b, d in sim.prog]
    outs = [(n, R[s]) for n, s in sim.out_slots]
    ones = np.uint64(0xFFFFFFFFFFFFFFFF)
    band, bor, bxor = np.bitwise_and, np.bitwise_or, np.bitwise_xor
    bad = np.empty(W, dtype=np.uint64)
    done = hits = 0
    first, hv = None, []
    t0 = time.perf_counter()
    while done < nvec:
        take = min(W * 64, nvec - done)
        for j in range(I):
            R[1 + j][:] = bg.random_raw(W)
        for na, nb, A, B, D in prog:
            if na and nb:
                bor(A, B, out=D)
                bxor(D, ones, out=D)
            elif na:
                bxor(A, ones, out=D)
                band(D, B, out=D)
            elif nb:
                bxor(B, ones, out=D)
                band(D, A, out=D)
            else:
                band(A, B, out=D)
        bad.fill(0)
        for n, O in outs:
            bor(bad, O ^ ones if n else O, out=bad)
        if take < W * 64:
            full, rem = divmod(take, 64)
            if rem:
                bad[full] &= np.uint64((1 << rem) - 1)
                full += 1
            bad[full:] = 0
        for w in np.flatnonzero(bad):
            word = int(bad[w])
            hits += bin(word).count("1")
            while word:
                b = (word & -word).bit_length() - 1
                word &= word - 1
                if first is None:
                    first = done + int(w) * 64 + b
                if len(hv) < keep:
                    hv.append(sum(((int(R[1 + j][w]) >> b) & 1) << j for j in range(I)))
        done += take
    return {"vectors": nvec, "hits": hits, "first_hit_index": first, "hit_vectors": hv,
            "time_s": round(time.perf_counter() - t0, 4)}


def s3_vectors(names, n):
    """Adder-aware structured suite: all-propagate operand pairs (a = ~b) and the same with one bit of a flipped
    (that position no longer propagates), for cin = 0 and 1."""
    pos = {nm: i for i, nm in enumerate(names)}
    full = (1 << n) - 1
    alt = int("01" * n, 2) & full

    def vec(a, b, c):
        v = c << pos["cin"]
        for i in range(n):
            v |= ((a >> i) & 1) << pos[f"a{i}"]
            v |= ((b >> i) & 1) << pos[f"b{i}"]
        return v

    vs = set()
    for c in (0, 1):
        for a, b in ((full, 0), (0, full), (alt, full ^ alt), (full ^ alt, alt)):
            vs.add(vec(a, b, c))
            vs.update(vec(a ^ (1 << j), b, c) for j in range(n))
    return sorted(vs)


def gate_run(layout, spec, top, keep):
    """The funnel itself (tools/verify.py, all stages), work dir kept for the model-based methods."""
    os.makedirs(keep, exist_ok=True)
    jp = os.path.join(keep, "verify.json")
    t = time.perf_counter()
    r = bl.run([sys.executable, bl.VERIFY_PY, layout, "--spec", spec, "--top", top, "--keep", keep, "--json", jp],
               env={**os.environ, "RSV": bl.RSV, "PYTHONPATH": os.path.join(ROOT, "tools")})
    dt = time.perf_counter() - t
    if not os.path.exists(jp):
        return {"verdict": "error", "wall_s": round(dt, 3), "stderr": r.stderr[-400:]}
    rep = json.load(open(jp))
    st = rep["stages"]
    g = {"verdict": rep["verdict"], "wall_s": round(dt, 3), "stage_ok": {k: v["ok"] for k, v in st.items()},
         "stage_time_s": {k: v["time_s"] for k, v in st.items()},
         "first_fail": next((k for k, v in st.items() if not v["ok"]), None)}
    p = st.get("prove", {})
    g["prove"] = {"ok": p.get("ok"), "msg": (p.get("msg") or "")[:240], "counterexample": p.get("counterexample"),
                  "replay": p.get("replay")}
    c = st.get("certify", {})
    g["certify"] = {"ok": c.get("ok"), "msg": (c.get("msg") or "")[:200], "step_time_s": c.get("step_time_s"),
                    "cnf": c.get("cnf"), "aig_ands": c.get("aig_ands"), "proof_bytes": c.get("proof_bytes"),
                    "checkers": sorted(c.get("checkers", {}))}
    ln = st.get("lean", {})
    g["lean"] = {"ok": ln.get("ok"), "msg": (ln.get("msg") or "")[:200]}
    g["cosim"] = {be: {"ok": st[f"cosim_{be}"]["ok"], "tests_vs_spec_pass": st[f"cosim_{be}"].get("tests_vs_spec_pass"),
                       "vectors": st[f"cosim_{be}"].get("vectors"), "msg": st[f"cosim_{be}"].get("msg", "")[:200]}
                  for be in ("redstone", "redpiler") if f"cosim_{be}" in st}
    if "metrics" in rep:
        m = rep["metrics"]
        g["metrics"] = {k: m.get(k) for k in ("blocks", "volume", "components", "max_settle_ticks", "glitches")}
    return g


# ----------------------------------------------------------------------------- one layout

def run_layout(job):
    stem, n = job["stem"], job["n"]
    rec = {"layout": stem, "n": n, "family": job["family"], "j": job["j"], "kind": job["kind"],
           "pred_log2p": job["pred_log2p"], "load_start": bl.load(), "host": platform.node(),
           "layout_sha256": sha(job["layout"]), "spec": os.path.relpath(job["spec"], ROOT),
           "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    work = tempfile.mkdtemp(dir=job["scratch"], prefix=stem + "_")
    keep = os.path.join(work, "k")
    sim_dir = os.path.join(work, "sim")
    os.makedirs(sim_dir)
    layout, spec, top = job["layout"], job["spec"], job["top"]
    rep = job["repeat"]
    try:
        rec["gate"] = g = gate_run(layout, spec, top, keep)
        if "prove" not in g["stage_ok"]:
            rec["error"] = "gate did not reach the prove stage"
            return finish(job, rec, work)
        names = json.load(open(os.path.join(keep, "graph.json")))["inputs"]
        pos = {nm: i for i, nm in enumerate(names)}
        rec["n_inputs"] = len(names)
        st = g["stage_time_s"]
        rec["frontend_s"] = round(sum(st.get(k, 0) for k in ("extract", "subset", "ports")), 4)

        # engine-based methods (rsv cosim takes at most 32 inputs, so none of them exist above 15 bits)
        rec["engine"] = len(names) <= ENGINE_MAX_INPUTS
        if rec["engine"]:
            rec["cosim"], _ = bl.engine_check(layout, spec, top, sim_dir)
            for tag, tier in (("s1", 1), ("s2", 2)):
                fam = bl.structured(len(names), tier)
                vecs = sorted({v for vs in fam.values() for v in vs})
                rec[tag], _ = bl.engine_check(layout, spec, top, sim_dir, vectors=vecs, families=fam)
            rec["s3"], _ = bl.engine_check(layout, spec, top, sim_dir, vectors=s3_vectors(names, n))
            gc = g["cosim"].get("redstone", {}).get("tests_vs_spec_pass")
            rec["cosim_agrees_with_gate"] = (gc == (rec["cosim"]["verdict"] == "pass"))

        # model-based methods on the certificate's miter
        m = bl.miter_aig(keep)
        rec["aig"] = {"inputs": m["I"], "ands_cone": len(m["ands"]), "ands_raw": m["ands_raw"],
                      "free_inputs": sum(1 for x in m["names"] if x is None), "build_s": m["build_s"],
                      "yosys_aiger_s": (g["certify"]["step_time_s"] or {}).get("yosys")}
        t = time.perf_counter()
        sim = bl.BitSim(m["I"], m["outs"], m["ands"])
        rec["aig"]["compile_s"] = round(time.perf_counter() - t, 4)
        tr = [pos.get(x) if x is not None else None for x in m["names"]]

        def to_engine(v):
            return None if None in tr else sum(((v >> k) & 1) << tr[k] for k in range(m["I"]))

        crc = zlib.crc32(stem.encode())
        rec["random"] = {}
        hit_pool = []
        for B in BUDGETS:
            runs = []
            for s in range(job["seeds"]):
                r = rand_eval(sim, B, np.random.SeedSequence([s, B, crc]))
                runs.append(r)
            rec["random"][str(B)] = {"seeds": [{k: v for k, v in r.items() if k != "hit_vectors"} for r in runs],
                                     "time_s": med([r["time_s"] for r in runs]), "hits_seed0": runs[0]["hits"],
                                     "detect_seed0": runs[0]["hits"] > 0}
            hit_pool += runs[0]["hit_vectors"]

        rec["enum_first"] = bl.m_bitsim(keep, stop_first=True)
        rec["enum_full"] = full = bl.m_bitsim(keep, stop_first=False)
        if full["verdict"] in ("detect", "pass") and not full["free_inputs_in_cone"]:
            rec["p_exact"] = full["failing_seen"] / 2 ** full["inputs"]
            rec["failing_vectors"] = full["failing_seen"]
        rec["abc_cec"] = timed(lambda: abc_run(keep, "abc_cec"), rep)
        rec["abc_dcec"] = timed(lambda: abc_run(keep, "abc_dcec"), rep)
        rec["yosys_sat"] = timed(lambda: bl.m_proof(keep), rep)
        if job["kind"] == "faulty":
            rec["cert"] = timed(lambda: bl.m_cert(keep, top), min(rep, 2))

        # counterexample replay on the engine
        cex = g["prove"]["counterexample"]
        vecs = {}
        if cex is not None:
            vecs["prove"] = sum(int(cex.get(nm, 0)) << i for i, nm in enumerate(names))
        if rec["enum_first"].get("first_cex_aig") is not None:
            v = to_engine(rec["enum_first"]["first_cex_aig"])
            if v is not None:
                vecs["enum_first"] = v
        for i, hv in enumerate(hit_pool[:8]):
            v = to_engine(hv)
            if v is not None:
                vecs[f"random_hit{i}"] = v
        if vecs and rec["engine"]:
            r, _ = bl.engine_check(layout, spec, top, sim_dir, vectors=sorted(set(vecs.values())))
            rec["replay"] = {"vectors": r.get("vectors"), "engine_neq_spec": r.get("failing"),
                             "sources": sorted(vecs),
                             "all_confirmed": r.get("verdict") != "error" and r.get("failing") == r.get("vectors")}
        # sanity for fault-free layouts: random vectors must agree
        rec["load_end"] = bl.load()
    except Exception as e:  # keep going, record the failure
        rec["error"] = repr(e)
    return finish(job, rec, work)


def finish(job, rec, work):
    rec["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    shutil.rmtree(work, ignore_errors=True)
    p = os.path.join(job["state"], job["stem"] + ".json")
    json.dump(rec, open(p + ".tmp", "w"), indent=1)
    os.replace(p + ".tmp", p)
    return job["stem"], rec.get("error")


def cmd_run(a):
    scratch = a.scratch or tempfile.mkdtemp(prefix="expweak_")
    os.makedirs(scratch, exist_ok=True)
    os.makedirs(a.state, exist_ok=True)
    jobs = []
    for j in catalog(a.widths, a.only):
        if not a.redo and os.path.exists(os.path.join(a.state, j["stem"] + ".json")):
            continue
        jobs.append({**j, "scratch": scratch, "state": a.state, "repeat": a.repeat, "seeds": a.seeds})
    print(f"{len(jobs)} layouts, jobs={a.jobs}, repeat={a.repeat}, seeds={a.seeds}, load={bl.load()}", flush=True)
    t0 = time.time()
    with cf.ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for stem, err in ex.map(run_layout, jobs):
            print(f"[{time.time() - t0:7.0f}s] {stem}" + (f"  ERROR {err}" if err else ""), flush=True)
    env = {"host": platform.node(), "platform": platform.platform(), "python": sys.version.split()[0],
           "numpy": np.__version__, "cpu": next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo")
                                                   if l.startswith("model name")), None)
           if os.path.exists("/proc/cpuinfo") else None,
           "yosys": bl.run(["yosys", "-V"]).stdout.strip(), "verify_py_sha256": sha(bl.VERIFY_PY),
           "baselines_py_sha256": sha(os.path.join(HERE, "baselines.py")), "exp_weak_py_sha256": sha(__file__),
           "gen_adder_skip_py_sha256": sha(os.path.join(HERE, "gen_adder_skip.py")),
           "rsv_sha256": sha(bl.RSV), "jobs": a.jobs, "repeat": a.repeat, "seeds": a.seeds, "budgets": BUDGETS,
           "load_end": bl.load(), "wall_s": round(time.time() - t0, 1)}
    json.dump(env, open(os.path.join(a.state, "_env.json"), "w"), indent=1)


# ----------------------------------------------------------------------------- statistics

def _bisect(f, lo, hi):
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def binom_cdf(k, n, p):
    """P(X <= k)."""
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_pearson(k, n, alpha=0.05):
    lo = 0.0 if k == 0 else _bisect(lambda p: (1 - binom_cdf(k - 1, n, p)) - alpha / 2, 0.0, 1.0)
    hi = 1.0 if k == n else _bisect(lambda p: alpha / 2 - binom_cdf(k, n, p), 0.0, 1.0)
    return lo, hi


def pct(k, n):
    lo, hi = clopper_pearson(k, n)
    return f"{k}/{n}", f"{100 * k / n:.0f}%", f"[{100 * lo:.0f}, {100 * hi:.0f}]%"


def pv(r):
    """activation probability: exact (full enumeration) when available, else the analytic value."""
    return r.get("p_exact") or 2.0 ** -r["pred_log2p"]


def fmt_t(x):
    if x is None:
        return "-"
    if x < 0.01:
        return f"{x * 1000:.1f} ms"
    if x < 100:
        return f"{x:.2f} s"
    return f"{x:.0f} s"


# ----------------------------------------------------------------------------- table

METHODS = [  # key, label, extra
    ("gate_cosim", "gate co-simulation (2n+2 structured + 4096 random)", False),
    ("s1", "S1: zero, ones, walking 1, walking 0", False),
    ("s2", "S2: S1 + all 2-hot and 2-cold", False),
    ("s3", "S3 (extra): all-propagate patterns, one bit flipped", True),
    ("r1e5", "random 10^5 (bit-parallel)", False),
    ("r1e6", "random 10^6 (bit-parallel)", False),
    ("r1e7", "random 10^7 (bit-parallel)", False),
    ("enum_first", "enumeration, stop at first counterexample", False),
    ("enum_full", "full enumeration 2^n (bit-parallel)", False),
    ("abc_cec", "ABC &cec", False),
    ("abc_dcec", "ABC dcec (extra)", True),
    ("yosys_sat", "Yosys sat -prove", False),
    ("cert", "CaDiCaL SAT on the certificate CNF", False),
    ("funnel", "funnel (verify.py): REJECT with counterexample", False),
]
ENGINE_ONLY = {"gate_cosim", "s1", "s2", "s3"}


def flags(rec):
    """detect flag and method time for one record. Times exclude the front end (see `shared`)."""
    g = rec["gate"]
    f, t = {}, {}
    for key, k in (("gate_cosim", "cosim"), ("s1", "s1"), ("s2", "s2"), ("s3", "s3")):
        if rec.get("engine", True):
            f[key] = rec[k]["verdict"] == "detect"
            t[key] = rec[k].get("time_s")
    for B, key in ((10 ** 5, "r1e5"), (10 ** 6, "r1e6"), (10 ** 7, "r1e7")):
        r = rec["random"][str(B)]
        f[key], t[key] = r["detect_seed0"], r["time_s"]
    for key in ("enum_first", "enum_full", "abc_cec", "abc_dcec", "yosys_sat", "cert"):
        if key in rec and rec[key]["verdict"] != "skipped":
            f[key], t[key] = rec[key]["verdict"] == "detect", rec[key]["time_s"]
    st = g["stage_time_s"]
    f["funnel"] = (not g["prove"]["ok"]) and g["prove"]["counterexample"] is not None
    t["funnel"] = round(sum(st.get(k, 0) for k in ("extract", "subset", "ports", "prove")), 4)
    return f, t


def shared_s(rec, key):
    """time of the front end the method needs on top of its own time."""
    if key in ENGINE_ONLY or key == "funnel":
        return 0.0
    fe = rec["frontend_s"]
    if key in ("yosys_sat", "cert"):
        return fe
    a = rec["aig"]
    return fe + (a.get("yosys_aiger_s") or 0) + a["build_s"] + a.get("compile_s", 0)


def cmd_table(a):
    recs = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(a.state, "skip*.json")))]
    bad = [r["layout"] for r in recs if "error" in r]
    faulty = [r for r in recs if r["kind"] == "faulty" and "error" not in r]
    ok = [r for r in recs if r["kind"] == "ok" and "error" not in r]
    L = []
    P = L.append
    P(f"# {a.title}\n")
    P(f"Every number below comes from `{os.path.relpath(a.state, ROOT)}/*.json` (written by `tools/exp_weak.py run`). "
      "Marks: (proof) Yosys/CaDiCaL/funnel verdicts, (cosim) engine runs, (enum) exhaustive enumeration of the "
      "miter, (manual) analytic derivations. Intervals are exact Clopper-Pearson 95%; the sampling unit is a "
      "faulty layout.\n")
    if bad:
        P(f"**Layouts with errors (excluded): {', '.join(bad)}**\n")
    widths = sorted({r["n"] for r in faulty})
    ps = [pv(r) for r in faulty]
    fams = {}
    for r in faulty:
        fams[r["family"]] = fams.get(r["family"], 0) + 1
    P(f"Faulty layouts: {len(faulty)} at widths {widths} ({', '.join(f'{k} {v}' for k, v in sorted(fams.items()))}). "
      f"Fault-free layouts of the same architecture: {len(ok)}. "
      + (f"Activation probability p: 2^{math.log2(min(ps)):.0f} to 2^{math.log2(max(ps)):.0f} "
         f"(exact from full enumeration where the miter has at most 32 inputs, else the analytic value). " if ps else "")
      + f"Model check: exact p equals the analytic value for "
        f"{sum(1 for r in faulty if r.get('p_exact') and abs(math.log2(r['p_exact']) + r['pred_log2p']) < 1e-9)}"
        f"/{sum(1 for r in faulty if r.get('p_exact'))} faults with an enumeration.\n")

    # 1. fault-free
    P("## 1. Fault-free layouts (the architecture must be ACCEPTed)\n")
    P("| layout | gate | prove | certify | lean | gate co-sim | any method flags a bug | gate wall |")
    P("|---|---|---|---|---|---|---|---|")
    engine_ok = lambda r: r.get("engine", True)
    free_flags = {}
    for r in ok:
        f, t = flags(r)
        free_flags[r["layout"]] = sorted(k for k, v in f.items() if v)
        g = r["gate"]
        P(f"| {r['layout']} | {g['verdict']} | {fmt_t(g['stage_time_s']['prove'])} | "
          f"{fmt_t(g['stage_time_s']['certify'])} | {fmt_t(g['stage_time_s']['lean'])} | "
          f"{('agree' if all(v['tests_vs_spec_pass'] for v in g['cosim'].values()) else 'DIFFER') if engine_ok(r) else 'n/a (' + str(r['n_inputs']) + ' inputs)'} | "
          f"{', '.join(free_flags[r['layout']]) or 'none'} | {fmt_t(g['wall_s'])} |")
    eng_ok = [r for r in ok if engine_ok(r)]
    usable = bool(eng_ok) and all(r["gate"]["verdict"] == "ACCEPT" for r in eng_ok)
    proof_side = sum(1 for r in ok if not engine_ok(r) and all(r["gate"]["stage_ok"].get(k) for k in ("prove", "certify", "lean")))
    P(f"\nArchitecture usable: **{'yes, all ' + str(len(eng_ok)) + ' fault-free layouts that the engine can simulate get ACCEPT' if usable else 'NO'}**.")
    if len(eng_ok) < len(ok):
        P(f"The other {len(ok) - len(eng_ok)} have more than {ENGINE_MAX_INPUTS} inputs: `rsv cosim` cannot run them, so "
          f"the gate cannot issue ACCEPT. Their prove, certify and Lean stages pass for {proof_side}/{len(ok) - len(eng_ok)} "
          f"(proof + certificate).")
    P("")

    # 2. detection by method
    P("## 2. Detection by method (faulty layouts)\n")
    P("Time = median over faulty layouts of the method's own time. `+ front end` adds what the method needs "
      "before it can start (graph extraction, ports, AIGER export, AIG hashing); engine runs need none. "
      "False alarms = fault-free layouts flagged.\n")
    P("| method | detected | rate | 95% CI | median time | + front end | false alarms |")
    P("|---|---|---|---|---|---|---|")
    F, T = {}, {}
    for r in faulty:
        F[r["layout"]], T[r["layout"]] = flags(r)
    summary = {"n_faulty": len(faulty), "n_ok": len(ok), "methods": {}}
    for key, label, extra in METHODS:
        rs = [r for r in faulty if key in F[r["layout"]]]
        if not rs:
            continue
        k = sum(F[r["layout"]][key] for r in rs)
        c, rate, ci = pct(k, len(rs))
        tm = med([T[r["layout"]][key] for r in rs if T[r["layout"]].get(key) is not None])
        tf = med([T[r["layout"]][key] + shared_s(r, key) for r in rs if T[r["layout"]].get(key) is not None])
        fa = sum(1 for r in ok if key in flags(r)[0] and flags(r)[0][key])
        P(f"| {label} | {c} | {rate} | {ci} | {fmt_t(tm)} | {fmt_t(tf)} | {fa}/{len(ok)} |")
        summary["methods"][key] = {"label": label, "detected": k, "n": len(rs), "ci95": clopper_pearson(k, len(rs)),
                                   "median_time_s": tm, "median_time_with_frontend_s": tf, "false_alarms": fa,
                                   "extra": extra}
    P("")

    # 3. headline
    P("## 3. Faults that pass the tests and are still refuted by the proof\n")
    P("A fault passes a tier when none of its members detects it. `refuted` = the funnel's prove stage fails with a "
      "counterexample that, replayed on the engine, gives engine != spec (proof + cosim). Layouts above 32 inputs "
      "have no engine, so only the R tiers (random vectors alone) cover them and their counterexamples are not "
      "replayed (proof only).\n")
    tiers = [("T0", "gate co-sim + S1 + S2", ["gate_cosim", "s1", "s2"]),
             ("T1", "T0 + random 10^5", ["gate_cosim", "s1", "s2", "r1e5"]),
             ("T2", "T0 + random 10^6", ["gate_cosim", "s1", "s2", "r1e6"]),
             ("T3", "T0 + random 10^7", ["gate_cosim", "s1", "s2", "r1e7"]),
             ("T4", "T0 + random 10^5, 10^6, 10^7", ["gate_cosim", "s1", "s2", "r1e5", "r1e6", "r1e7"]),
             ("R5", "random 10^5 alone", ["r1e5"]),
             ("R6", "random 10^6 alone", ["r1e6"]),
             ("R7", "random 10^7 alone", ["r1e7"])]

    def confirmed(r):
        """funnel refutes with a counterexample and, where the engine can run it, the engine confirms it."""
        rp = r.get("replay") or {}
        return F[r["layout"]]["funnel"] and (bool(rp.get("all_confirmed")) or not engine_ok(r))

    P("| tier | passes | refuted by the proof with an engine-confirmed counterexample | full enumeration finds | "
      "ABC &cec finds | Yosys sat finds | median proof time | median full enumeration | median ABC |")
    P("|---|---|---|---|---|---|---|---|---|")
    summary["tiers"] = {}
    for tid, label, members in tiers:
        pop = [r for r in faulty if all(m in F[r["layout"]] for m in members)]
        if not pop:
            continue
        pas = [r for r in pop if not any(F[r["layout"]][m] for m in members)]
        n_ = len(pas)
        row = {"members": members, "population": len(pop), "passes": n_,
               "refuted_confirmed": sum(confirmed(r) for r in pas),
               "enum_full": sum(F[r["layout"]]["enum_full"] for r in pas if "enum_full" in F[r["layout"]]),
               "enum_full_n": sum(1 for r in pas if "enum_full" in F[r["layout"]]),
               "abc_cec": sum(F[r["layout"]]["abc_cec"] for r in pas),
               "yosys_sat": sum(F[r["layout"]]["yosys_sat"] for r in pas)}
        tm = lambda key: med([T[r["layout"]][key] for r in pas if key in T[r["layout"]]])
        row.update(median_funnel_s=tm("funnel") if pas else None, median_enum_full_s=tm("enum_full") if pas else None,
                   median_abc_s=tm("abc_cec") if pas else None)
        summary["tiers"][tid] = row
        P(f"| {tid}: {label} | {n_}/{len(pop)} | {row['refuted_confirmed']}/{n_} | "
          f"{str(row['enum_full']) + '/' + str(row['enum_full_n']) if row['enum_full_n'] or not n_ else 'n/a (> 32 inputs)'} | "
          f"{row['abc_cec']}/{n_} | {row['yosys_sat']}/{n_} | {fmt_t(row['median_funnel_s'])} | "
          f"{fmt_t(row['median_enum_full_s'])} | {fmt_t(row['median_abc_s'])} |")
    P("")

    # 4. by probability
    P("## 4. Detection against the exact activation probability p\n")
    P("`exp` = mean of 1-(1-p)^k over the group (analytic, k = vectors); it is what an ideal uniform sampler would "
      "detect. The gate's own vector set is fixed, so its column is one deterministic trial per layout.\n")
    P("| p | faults | gate co-sim (exp) | S1 / S2 / S3 | random 10^5 (exp) | 10^6 (exp) | 10^7 (exp) | enum | ABC | proof |")
    P("|---|---|---|---|---|---|---|---|---|---|")
    groups = {}
    for r in faulty:
        groups.setdefault(round(-math.log2(pv(r))), []).append(r)
    summary["by_p"] = {}
    for e in sorted(groups):
        rs = groups[e]
        n_ = len(rs)

        def cnt(key):
            have = [r for r in rs if key in F[r["layout"]]]
            return sum(F[r["layout"]][key] for r in have) if have else "n/a"

        def ex(k):
            return sum(1 - (1 - pv(r)) ** k for r in rs)

        summary["by_p"][f"2^-{e}"] = {"n": n_, "gate_cosim": cnt("gate_cosim"), "exp_gate_cosim": ex(4096),
                                      "s1": cnt("s1"), "s2": cnt("s2"), "s3": cnt("s3"), "r1e5": cnt("r1e5"),
                                      "exp_r1e5": ex(10 ** 5), "r1e6": cnt("r1e6"), "exp_r1e6": ex(10 ** 6),
                                      "r1e7": cnt("r1e7"), "exp_r1e7": ex(10 ** 7), "enum_full": cnt("enum_full"),
                                      "abc_cec": cnt("abc_cec"), "funnel": cnt("funnel")}
        P(f"| 2^-{e} | {n_} | {cnt('gate_cosim')} ({ex(4096):.1f}) | {cnt('s1')} / {cnt('s2')} / {cnt('s3')} | "
          f"{cnt('r1e5')} ({ex(1e5):.1f}) | {cnt('r1e6')} ({ex(1e6):.1f}) | {cnt('r1e7')} ({ex(1e7):.1f}) | "
          f"{cnt('enum_full')} | {cnt('abc_cec')} | {cnt('funnel')} |")
    P("")
    allseeds = {}
    for B in BUDGETS:
        tot = miss = 0
        for r in faulty:
            for s in r["random"][str(B)]["seeds"]:
                tot += 1
                miss += s["hits"] == 0
        allseeds[str(B)] = [tot - miss, tot]
    summary["random_all_seeds"] = allseeds
    P("Random budgets over all seeds (independent runs; layouts are not independent of each other's p): "
      + "; ".join(f"10^{int(math.log10(int(B)))}: {v[0]}/{v[1]} runs detect" for B, v in allseeds.items()) + ".\n")

    # 5. time vs width
    P("## 5. Median time by width\n")
    keys = ["gate_cosim", "r1e7", "enum_full", "abc_cec", "yosys_sat", "cert", "funnel"]
    P("| width | inputs | " + " | ".join(dict((k, l) for k, l, _ in METHODS)[k].split(" (")[0] for k in keys) + " |")
    P("|---|---|" + "---|" * len(keys))
    summary["by_width"] = {}
    for n in widths:
        rs = [r for r in faulty if r["n"] == n]
        row = {k: med([T[r["layout"]][k] for r in rs if k in T[r["layout"]]]) for k in keys}
        summary["by_width"][str(n)] = row
        P(f"| {n} | {2 * n + 1} | " + " | ".join(fmt_t(row[k]) for k in keys) + " |")
    if ok:
        P("\nFault-free layouts (nothing to find): full enumeration vs the certified ACCEPT route.\n")
        P("| layout | full enumeration | ABC &cec | Yosys sat | prove + certify (funnel) | gate wall |")
        P("|---|---|---|---|---|---|")
        for r in ok:
            g = r["gate"]["stage_time_s"]
            P(f"| {r['layout']} | {fmt_t(r['enum_full']['time_s']) if r['enum_full']['verdict'] != 'skipped' else 'n/a'} | {fmt_t(r['abc_cec']['time_s'])} | "
              f"{fmt_t(r['yosys_sat']['time_s'])} | {fmt_t(g['prove'] + g['certify'])} | {fmt_t(r['gate']['wall_s'])} |")
    P("")

    # 6. checks
    ef = [r for r in faulty if engine_ok(r)]
    P("## 6. Checks\n")
    P(f"- Counterexamples confirmed on the engine (engine != spec on the prove counterexample, the first enumeration "
      f"counterexample and up to 8 random hits): {sum(confirmed(r) for r in ef)}/{len(ef)} faulty layouts the "
      f"engine can run ({len(faulty) - len(ef)} layouts have more than {ENGINE_MAX_INPUTS} inputs).")
    P(f"- Engine co-simulation agrees with the gate's own co-simulation verdict on "
      f"{sum(1 for r in faulty + ok if r.get('cosim_agrees_with_gate'))}/{len([r for r in faulty + ok if engine_ok(r)])} layouts.")
    P(f"- Every method agrees on the verdict for all layouts where it decided: "
      + ("yes" if all(F[r["layout"]].get("enum_full", F[r["layout"]]["yosys_sat"]) == F[r["layout"]]["yosys_sat"]
                      == F[r["layout"]]["funnel"] == F[r["layout"]]["abc_cec"] for r in faulty) else "NO (see faults.json)") + ".")
    zs = []
    for r in faulty:
        seeds = r["random"][str(BUDGETS[-1])]["seeds"]
        mu = BUDGETS[-1] * len(seeds) * pv(r)
        zs.append((sum(x["hits"] for x in seeds) - mu) / math.sqrt(mu))
    summary["random_hits_z"] = {"max_abs": max(abs(z) for z in zs), "n": len(zs)}
    P(f"- Random hits of the 10^7 budget over all seeds against N*p: max |z| = {max(abs(z) for z in zs):.1f} over "
      f"{len(zs)} faulty layouts (Poisson z-score; validates p where no enumeration exists).")
    fe = med([r["frontend_s"] for r in recs if "frontend_s" in r])
    P(f"- Median front end (graph extraction, subset, ports): {fmt_t(fe)}; the cone of the miter has "
      f"{med([r['aig']['inputs'] for r in faulty])} inputs and {med([r['aig']['ands_cone'] for r in faulty])} "
      f"AND gates (median).")
    hosts = sorted({r["host"] for r in recs})
    loads = [r["load_start"][0] for r in recs if "load_start" in r]
    P(f"- Hosts: {', '.join(hosts)}; 1-minute load average at layout start: median {med(loads)}, max "
      f"{max(loads) if loads else '-'}. Timings are wall clock on a shared box: read ratios, not absolute values.")
    open(os.path.join(a.out, "table.md"), "w").write("\n".join(L) + "\n")

    flat = []
    for r in recs:
        if "error" in r:
            continue
        f, t = flags(r)
        flat.append({"layout": r["layout"], "kind": r["kind"], "n": r["n"], "family": r["family"], "j": r["j"],
                     "p_exact": r.get("p_exact"), "p_log2_analytic": None if r["pred_log2p"] is None else -r["pred_log2p"],
                     "failing_vectors": r.get("failing_vectors"), "detect": f, "time_s": t,
                     "front_end_s": {k: shared_s(r, k) for k in f}, "gate_verdict": r["gate"]["verdict"],
                     "gate_first_fail": r["gate"]["first_fail"], "counterexample": r["gate"]["prove"]["counterexample"],
                     "replay": r.get("replay")})
    json.dump(flat, open(os.path.join(a.out, "faults.json"), "w"), indent=1)
    json.dump({"layouts": [{"layout": r["layout"], "gate": r["gate"], "flags": free_flags[r["layout"]],
                            "times_s": {k: v for k, v in flags(r)[1].items()}} for r in ok]},
              open(os.path.join(a.out, "gate_fault_free.json"), "w"), indent=1)
    summary["architecture_usable"] = usable
    summary["layouts_with_errors"] = bad
    envp = os.path.join(a.state, "_env.json")
    if os.path.exists(envp):
        summary["env"] = json.load(open(envp))
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print("\n".join(L))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--widths", type=int, nargs="*")
    r.add_argument("--only", nargs="*")
    r.add_argument("--jobs", type=int, default=4)
    r.add_argument("--repeat", type=int, default=3)
    r.add_argument("--seeds", type=int, default=5)
    r.add_argument("--redo", action="store_true")
    r.add_argument("--state", default=os.path.join(OUT, "runs"))
    r.add_argument("--scratch")
    t = sub.add_parser("table")
    t.add_argument("--state", default=os.path.join(OUT, "runs"))
    t.add_argument("--out", default=OUT)
    t.add_argument("--title", default="Experiment 5: weak carry-chain faults (exp-weak)")
    a = ap.parse_args()
    {"run": cmd_run, "table": cmd_table}[a.cmd](a)


if __name__ == "__main__":
    main()
