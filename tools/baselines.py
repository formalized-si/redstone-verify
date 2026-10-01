#!/usr/bin/env python3
"""Testing baselines against the funnel's proof: which detection methods find which bugs, and at
what cost.

  baselines.py layout L --spec S --top T [--repeat 5] [--methods ...] [--json out.json]
  baselines.py killrate [--jobs 3] [--small 15] [--part i/N] [--methods ...] [--state DIR] [--out killrate.json]
                        [--no-records] [--no-shipped] [--fresh add15:60 eq16:60 [--fresh-seed 1]]
  baselines.py merge part*.json [--extra later_pass.json] [--out results/baselines/killrate.json]
  baselines.py timing   [--only or17 ...] [--repeat 5] [--mutants 1] [--no-seed] [--out timing_x.json]
  baselines.py construct [--dir results/baselines/constructed]
  baselines.py summary  [--dir results/baselines]            -> results/baselines/tables.md

Environment: BASELINES_VERIFY = funnel script to use (default tools/verify.py), BASELINES_EXH_MAX =
largest n for exhaustive engine runs (default 17), BASELINES_FRONTEND_COSIM=1 = let the front end
run the funnel's own co-simulation too (default: off, see below), BASELINES_BITSIM_TIMEOUT = seconds
after which a bit-parallel enumeration gives up (default 1200).

Mutant sets of `killrate`:
  records  refuted ("killed") single-block mutants from results/mutants/*.json (mutate.py): all of
           the wide bus seeds, a sample of --small per small layout (random.Random(1))
  shipped  every circuits/*/mutants/*.rsl
  fresh    --fresh C:K: single-block mutants of circuits/C/seed.rsl in the order tools/mutate.py
           samples them (mutate.mutants, shuffled by random.Random(--fresh-seed)); each goes through
           the front end, and the first K refuted ones in that order get every method (the others
           are kept with their class: invalid / equivalent)
Every record carries `family` (bus, adder, eq, mul, gates) and `n_inputs`; wide = n_inputs > 16.

Methods (verdict = "detect" if the method shows engine/model != spec, "pass" otherwise):
  random     engine (MCHPRS vanilla-port backend), `rsv cosim --random-only`: the 4096 xorshift
             vectors that the funnel's co-simulation sampled alone up to epoch 0.1 (all vectors up to
             16 inputs), compared with the spec simulated by Icarus (tools/verify.py:simulate)
  struct1    engine, 2n+2 structured vectors: all-zero, all-one, walking one, walking zero
  struct2    struct1 plus all 2-hot and all 2-cold vectors (2n+2+n(n-1) vectors)
  cosim      engine, the funnel's co-simulation vector set (`rsv cosim`): all vectors up to 16
             inputs, else struct1's vectors followed by random's, each once
  exh_engine engine, all 2^n vectors (`rsv cosim --exhaustive`, only where affordable)
  bitsim     exhaustive bit-parallel simulation (numpy, 64 vectors per machine word) of the miter
             AIG that verify.py builds for the certificate (miter.aag: spec vs extracted model),
             structurally hashed and cut down to the output cone, all 2^k vectors of its k cone
             inputs in binary counting order; stops at the first counterexample
  bitsim_full the same without stopping (n <= 24): exact number of failing vectors, hence the exact
             probability that 4096 uniform random vectors would detect the bug
  abc_dcec   ABC `dcec -m` on the same (hashed, cone) miter AIG (unverified: no certificate)
  abc_cec    ABC `&cec -m` on the same miter AIG (unverified)
  proof      Yosys `sat -prove` on the miter (the funnel's stage 4), re-run from verify.py --keep
  cert       the funnel's stage 5 (verify.certify): AIGER without optimisation, aig2cnf Tseitin CNF,
             CaDiCaL LRAT, rup_check + lrat-check + cake_lpr; for a refuted miter CaDiCaL answers SAT

The model-based methods (bitsim, abc_*, proof, cert) need the front end: verify.py --keep, i.e. rsv
graph, graph2v, ports, miter, prove and certify. By default the front end runs a copy of verify.py
without its co-simulation stage, because co-simulation is measured separately (`cosim`, `random`),
and on the 31-input adder the funnel's two co-simulation runs cost more than all other methods
together. Its time is reported as `funnel.verify_py_s`. Bit k of a vector is the k-th lever in
name-sorted order (graph.json "inputs"), as in `rsv cosim --vectors`.
"""
import argparse
import collections
import concurrent.futures as cf
import glob
import hashlib
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import importlib.util  # noqa: E402
import aig2cnf  # noqa: E402  (parser of the certificate's ASCII AIGER)
import mutate  # noqa: E402  (parse/render of .rsl, mutant enumeration)

# The funnel script whose miter/proof/certificate we measure. Default tools/verify.py. The epoch-0.1
# results in results/baselines/epoch01/ used the version committed at e4a1f89 (ABC write_cnf + DRAT):
# BASELINES_VERIFY=<copy of that file>; this version of baselines.py needs the LRAT verify.py.
VERIFY_PY = os.environ.get("BASELINES_VERIFY", os.path.join(ROOT, "tools", "verify.py"))
_spec = importlib.util.spec_from_file_location("verify_funnel", VERIFY_PY)
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)

RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
OUT = os.path.join(ROOT, "results", "baselines")
WIDE = ["or17", "or24", "or32", "and24", "and32"]
FAMILY = {**{c: "bus" for c in WIDE}, **{c: "adder" for c in ("add4", "add8", "add12", "add15")},
          **{c: "eq" for c in ("eq8", "eq12", "eq16")}, **{c: "mul" for c in ("mul2", "mul3")}}
EXH_ENGINE_MAX = int(os.environ.get("BASELINES_EXH_MAX", 17))  # rsv allows 26; 2^24 engine runs take ~45 min
BITSIM_MAX = 32
FULLCOUNT_MAX = 24         # bitsim_full: count every failing vector (exact random-detection odds)
BITSIM_TIMEOUT = float(os.environ.get("BASELINES_BITSIM_TIMEOUT", 1200))


def family(circ):
    """bus, adder, eq, mul; everything else is one of the <= 5-input gate-level circuits."""
    return FAMILY.get(circ, "gates")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def load():
    return [round(x, 2) for x in os.getloadavg()]


def top_of(spec):
    return re.search(r"module\s+(\w+)", open(spec).read()).group(1)


def frontend_script():
    """verify.py, or a copy of it without stage 6 (co-simulation) unless BASELINES_FRONTEND_COSIM=1.
    The copy differs in exactly two lines: ROOT is fixed (it lives in the temp dir) and the loop over
    the co-simulation backends is empty. It is regenerated whenever verify.py changes."""
    if os.environ.get("BASELINES_FRONTEND_COSIM") == "1":
        return VERIFY_PY
    src = open(VERIFY_PY).read()
    for old, new in (('ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))', f"ROOT = {ROOT!r}"),
                     ('for be in ("redstone", "redpiler"):',
                      'for be in ():  # baselines.py front end: co-simulation is measured as separate methods')):
        if src.count(old) != 1:
            raise RuntimeError(f"cannot derive the front end from {VERIFY_PY}: {old!r}")
        src = src.replace(old, new)
    p = os.path.join(tempfile.gettempdir(), f"bl_verify_nocosim_{hashlib.sha256(src.encode()).hexdigest()[:12]}.py")
    if not os.path.exists(p):
        tmp = f"{p}.{os.getpid()}"
        open(tmp, "w").write(src)
        os.replace(tmp, p)
    return p


# ----------------------------------------------------------------------------- engine methods

def structured(n, tier):
    full = (1 << n) - 1
    fam = {"zero": [0], "ones": [full], "walk1": [1 << k for k in range(n)],
           "walk0": [full ^ (1 << k) for k in range(n)]}
    if tier >= 2:
        pairs = [(1 << j) | (1 << k) for j in range(n) for k in range(j + 1, n)]
        fam["hot2"] = pairs
        fam["cold2"] = [full ^ p for p in pairs]
    return fam


_SPEC_CACHE = {}


def spec_table(spec, top, ins, outs, vectors, work):
    key = (spec, top, tuple(ins), len(vectors), hash(tuple(vectors)))
    if key not in _SPEC_CACHE:
        t = time.perf_counter()
        tab = verify.simulate([spec], top, ins, outs, work, sorted(set(vectors)))
        _SPEC_CACHE[key] = (tab, time.perf_counter() - t)
    return _SPEC_CACHE[key]


def engine_check(layout, spec, top, work, vectors=None, exhaustive=False, families=None, random_only=False):
    """Run the engine on a vector set and compare with the spec. Returns a record."""
    cmd = [RSV, "cosim", layout, "--backend", "redstone"]
    if exhaustive:
        cmd.append("--exhaustive")
    if random_only:
        cmd.append("--random-only")
    if vectors is not None:
        cmd += ["--vectors", ",".join(map(str, vectors))]
    t = time.perf_counter()
    r = run(cmd)
    t_eng = time.perf_counter() - t
    if r.returncode:
        return {"verdict": "error", "msg": r.stderr.strip()[-300:], "engine_s": t_eng, "time_s": t_eng}, None
    c = json.loads(r.stdout)
    ins, outs = c["inputs"], c["outputs"]
    vecs = [row["in"] for row in c["rows"]]
    tab, t_spec = spec_table(spec, top, ins, outs, vecs, work)
    bad = [row["in"] for row in c["rows"] if row["out"] != tab[row["in"]]]
    unsettled = sum(1 for row in c["rows"] if not row["quiet"])
    rec = {"verdict": "detect" if bad else "pass", "vectors": len(vecs), "failing": len(bad),
           "first_cex": bad[0] if bad else None, "unsettled": unsettled,
           "engine_s": round(t_eng, 4), "spec_s": round(t_spec, 4), "time_s": round(t_eng + t_spec, 4),
           "exhaustive_flag": c.get("exhaustive")}
    if c.get("structured"):
        sv = set(vecs[:c["structured"]])
        k = sum(1 for v in bad if v in sv)
        rec.update(structured=c["structured"], random=c.get("random"),
                   failing_by_part={"structured": k, "random": len(bad) - k})
    if families:
        bs = set(bad)
        rec["families"] = {f: any(v in bs for v in vs) for f, vs in families.items()}
    return rec, ins


# ----------------------------------------------------------------------------- AIG + bit-parallel sim

def strash(I, outs, ands):
    """Constant folding + structural hashing (the same reduction ABC's strash does)."""
    sub = {0: 0, 1: 1}
    for v in range(1, I + 1):
        sub[2 * v], sub[2 * v + 1] = 2 * v, 2 * v + 1
    table, new, nxt = {}, [], I + 1
    for lhs, r0, r1 in ands:
        a, b = sub[r0], sub[r1]
        if a > b:
            a, b = b, a
        if a == 0 or a == (b ^ 1):
            res = 0
        elif a == 1 or a == b:
            res = b
        elif (a, b) in table:
            res = table[(a, b)]
        else:
            res = 2 * nxt
            nxt += 1
            table[(a, b)] = res
            new.append((res, a, b))
        sub[lhs], sub[lhs ^ 1] = res, res ^ 1
    return I, [sub[o] for o in outs], new


def cone(I, outs, ands):
    """Keep only the output cone; renumber its inputs 1..k (in AIGER order) and its gates after them.
    -> (old variable numbers of the kept inputs, k, outs, ands)."""
    gate = {lhs >> 1: (a >> 1, b >> 1) for lhs, a, b in ands}
    seen, todo = set(), [o >> 1 for o in outs]
    while todo:
        v = todo.pop()
        if v not in seen:
            seen.add(v)
            todo += gate.get(v, ())
    kept = sorted(v for v in seen if 1 <= v <= I)
    ren = {0: 0, **{v: k for k, v in enumerate(kept, 1)}}
    lit = lambda x: 2 * ren[x >> 1] | (x & 1)
    new = []
    for lhs, a, b in ands:
        if lhs >> 1 in seen:
            ren[lhs >> 1] = len(kept) + len(new) + 1
            new.append((lit(lhs), lit(a), lit(b)))
    return kept, len(kept), [lit(o) for o in outs], new


def write_aig(path, I, outs, ands):
    """Binary AIGER (what ABC reads; its ASCII reader silently drops the AND gates of an .aag)."""
    buf = bytearray(f"aig {I + len(ands)} {I} 0 {len(outs)} {len(ands)}\n".encode())
    for o in outs:
        buf += f"{o}\n".encode()
    for lhs, a, b in ands:
        if a < b:
            a, b = b, a
        for d in (lhs - a, a - b):
            while d >= 0x80:
                buf.append(d & 0x7F | 0x80)
                d >>= 7
            buf.append(d)
    open(path, "wb").write(bytes(buf))


_AIG_CACHE = {}


def miter_aig(work):
    """The certificate's miter (work/miter.aag, written by verify.py's certify stage), hashed and cut
    to the output cone; also written as work/bl_miter.aig for ABC. Returns a dict with the cone input
    names (None = a free input that stands for an x/undriven value), I, outs, ands, raw AND count."""
    p = os.path.join(work, "miter.aag")
    key = (p, os.path.getmtime(p), os.path.getsize(p))
    if key not in _AIG_CACHE:
        t = time.perf_counter()
        M, I, ands, out, sym = aig2cnf.parse(open(p, encoding="ascii").read())
        _, outs, hashed = strash(I, [out], ands)
        kept, k, outs, hashed = cone(I, outs, hashed)
        write_aig(os.path.join(work, "bl_miter.aig"), k, outs, hashed)
        _AIG_CACHE.clear()
        _AIG_CACHE[key] = {"names": [sym.get(f"i{v - 1}") for v in kept], "I": k, "outs": outs, "ands": hashed,
                           "ands_raw": len(ands), "inputs_raw": I, "build_s": round(time.perf_counter() - t, 4)}
    return _AIG_CACHE[key]


class BitSim:
    """Exhaustive bit-parallel evaluation of a combinational AIG with numpy.

    64 input vectors per uint64 word, W words per chunk. The AIG (already structurally hashed) is
    compiled to a straight-line list of in-place numpy ops; buffer rows are reused as soon as a
    node is dead (register allocation), so the working set stays in cache.
    """

    def __init__(self, I, outs, ands, words=1 << 14):
        self.I, self.outs, self.nands = I, outs, len(ands)
        level = {v: 0 for v in range(I + 1)}
        for lhs, a, b in ands:
            level[lhs >> 1] = 1 + max(level[a >> 1], level[b >> 1])
        self.depth = max(level.values())
        self.W = max(1, min(words, (1 << max(I - 6, 0))))
        # liveness
        last = {}
        for k, (lhs, a, b) in enumerate(ands):
            last[a >> 1] = k
            last[b >> 1] = k
        for o in outs:
            last[o >> 1] = len(ands)
        slot = {0: 0}  # row 0 = constant 0
        for v in range(1, I + 1):
            slot[v] = v
        free, nrows = [], I + 1
        prog = []
        for k, (lhs, a, b) in enumerate(ands):
            if free:
                d = free.pop()
            else:
                d, nrows = nrows, nrows + 1
            slot[lhs >> 1] = d
            prog.append((a & 1, b & 1, slot[a >> 1], slot[b >> 1], d))
            for v in {a >> 1, b >> 1}:
                if last.get(v) == k and v > I:
                    free.append(slot[v])
        self.rows = nrows
        self.prog = prog
        self.out_slots = [(o & 1, slot[o >> 1]) for o in outs]

    def run(self, stop_first=True, timeout=None):
        """Enumerate all 2^I vectors in binary counting order (AIG input k = bit k).
        Returns (first counterexample or None, #failing vectors seen, #vectors enumerated, timed out)."""
        I, W = self.I, self.W
        t0 = time.perf_counter()
        logw = W.bit_length() - 1
        ones = np.uint64(0xFFFFFFFFFFFFFFFF)
        buf = np.zeros((self.rows, W), dtype=np.uint64)
        R = [buf[i] for i in range(self.rows)]
        low = [0xAAAAAAAAAAAAAAAA, 0xCCCCCCCCCCCCCCCC, 0xF0F0F0F0F0F0F0F0,
               0xFF00FF00FF00FF00, 0xFFFF0000FFFF0000, 0xFFFFFFFF00000000]
        widx = np.arange(W, dtype=np.int64)
        for j in range(min(I, 6)):
            R[1 + j][:] = np.uint64(low[j])
        for j in range(6, min(I, 6 + logw)):
            R[1 + j][:] = np.where((widx >> (j - 6)) & 1, ones, np.uint64(0))
        prog = [(na, nb, R[a], R[b], R[d]) for na, nb, a, b, d in self.prog]
        outs = [(n, R[s]) for n, s in self.out_slots]
        band, bor, bxor = np.bitwise_and, np.bitwise_or, np.bitwise_xor
        nvec = 1 << I
        valid = np.uint64((1 << nvec) - 1) if I < 6 else None
        per_chunk = W * 64
        nchunks = max(1, nvec // per_chunk)
        bad = np.empty(W, dtype=np.uint64)
        first, count = None, 0
        for ch in range(nchunks):
            if timeout is not None and time.perf_counter() - t0 > timeout:
                return first, count, ch * per_chunk, True
            for j in range(6 + logw, I):
                R[1 + j].fill(ones if (ch >> (j - 6 - logw)) & 1 else 0)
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
                if n:
                    bor(bad, O ^ ones, out=bad)
                else:
                    bor(bad, O, out=bad)
            if valid is not None:
                bad &= valid
            if bad.any():
                nz = np.flatnonzero(bad)
                w = int(nz[0])
                word = int(bad[w])
                bit = (word & -word).bit_length() - 1
                if first is None:
                    first = ch * per_chunk + w * 64 + bit
                count += sum(bin(int(z)).count("1") for z in bad[nz])
                if stop_first:
                    return first, count, (ch + 1) * per_chunk, False
        return first, count, (nchunks * per_chunk if I >= 6 else nvec), False


def m_bitsim(work, stop_first=True, words=1 << 14, timeout=BITSIM_TIMEOUT):
    t = time.perf_counter()
    g = miter_aig(work)
    if g["I"] > BITSIM_MAX:
        return {"verdict": "skipped", "inputs": g["I"], "time_s": round(time.perf_counter() - t, 4)}
    sim = BitSim(g["I"], g["outs"], g["ands"], words)
    t_build = time.perf_counter() - t
    first, count, seen, timed_out = sim.run(stop_first, timeout)
    dt = time.perf_counter() - t
    v = "detect" if first is not None else ("timeout" if timed_out else "pass")
    return {"verdict": v, "first_cex_aig": first,
            "first_cex_inputs_on": None if first is None else [g["names"][k] for k in range(g["I"]) if first >> k & 1],
            "vectors_enumerated": seen, "failing_seen": count, "inputs": sim.I,
            "free_inputs_in_cone": sum(1 for x in g["names"] if x is None),
            "ands_certificate_aig": g["ands_raw"], "ands_strashed_cone": sim.nands, "depth": sim.depth,
            "rows": sim.rows, "aig_build_s": g["build_s"], "build_s": round(t_build, 4), "time_s": round(dt, 4)}


def m_abc(work, which):
    cmd = {"abc_dcec": "dcec -m", "abc_cec": "&get; &cec -m"}[which]
    miter_aig(work)
    aig = os.path.join(work, "bl_miter.aig")
    t = time.perf_counter()
    r = run(["yosys-abc", "-c", f"read_aiger {aig}; {cmd}"])
    dt = time.perf_counter() - t
    out = r.stdout + r.stderr
    if "NOT EQUIVALENT" in out:
        v = "detect"
    elif "are equivalent" in out or "is proved" in out.lower():
        v = "pass"
    else:
        v = "undecided"
    return {"verdict": v, "time_s": round(dt, 4)}


def m_proof(work):
    t = time.perf_counter()
    r = run(["yosys", "-q", "-e", verify.FATAL_WARNINGS, "-l", os.path.join(work, "bl_yosys.log"),
             os.path.join(work, "equiv.ys")], cwd=ROOT)
    dt = time.perf_counter() - t
    log = open(os.path.join(work, "bl_yosys.log")).read()
    v = "pass" if r.returncode == 0 and "SUCCESS!" in log else ("detect" if "FAIL!" in log else "error")
    return {"verdict": v, "time_s": round(dt, 4)}


def spec_io(work, top):
    """Spec inputs and outputs in the order verify.py uses (its ports.json, written by Yosys)."""
    ports = json.load(open(os.path.join(work, "ports.json")))["modules"][top]["ports"]
    return ([p for p, v in ports.items() if v["direction"] == "input"],
            [p for p, v in ports.items() if v["direction"] == "output"])


def m_cert(work, top):
    """Stage 5 of the funnel, re-run by calling verify.certify on the front end's work dir:
    unoptimised AIGER, aig2cnf, CaDiCaL LRAT, proof checkers. A refuted miter gives SAT (detect)."""
    ins, outs = spec_io(work, top)
    h = {f: verify.sha256(os.path.join(work, f)) for f in (verify.LAYOUT_COPY, verify.SPEC_COPY)}
    t = time.perf_counter()
    ok, msg, info, _ = verify.certify(work, top, ins, outs, h)
    dt = time.perf_counter() - t
    rec = {"verdict": "pass" if ok else ("detect" if msg.startswith("CNF is SAT") else "error"),
           "msg": msg[:160], "cnf_vars_clauses": info.get("cnf"), "aig_ands": info.get("aig_ands"),
           "step_time_s": info.get("step_time_s")}
    if ok:
        rec.update(proof_bytes=info.get("proof_bytes"), lrat_lemmas=info.get("lrat_lemmas"),
                   checkers=sorted(info.get("checkers", {})))
    rec["time_s"] = round(dt, 4)
    return rec


def frontend(layout, spec, top, work):
    """verify.py --keep (without co-simulation, see frontend_script): the same miter, AIG, proof and
    certificate the funnel uses. Returns (report, time)."""
    os.makedirs(work, exist_ok=True)
    jp = os.path.join(work, "verify.json")
    t = time.perf_counter()
    run([sys.executable, frontend_script(), layout, "--spec", spec, "--top", top, "--keep", work, "--json", jp],
        env={**os.environ, "RSV": RSV, "PYTHONPATH": os.path.join(ROOT, "tools")})
    dt = time.perf_counter() - t
    rep = json.load(open(jp)) if os.path.exists(jp) else None
    return rep, dt


def frontend_only(layout, work):
    """Front-end cost of the model-based methods: rsv graph + graph2v + AIGER export of the miter."""
    t = time.perf_counter()
    g = run([RSV, "graph", layout])
    gp = os.path.join(work, "bl_graph.json")
    open(gp, "w").write(g.stdout)
    run([sys.executable, os.path.join(ROOT, "tools", "graph2v.py"), gp, "rs_impl", os.path.join(work, "bl_meta.json")])
    t1 = time.perf_counter()
    run(["yosys", "-q", "aiger.ys"], cwd=work)
    t2 = time.perf_counter()
    return {"extract_s": round(t1 - t, 4), "aiger_s": round(t2 - t1, 4), "time_s": round(t2 - t, 4)}


def classify(rep):
    """mutate.py's classes: invalid / equivalent / proved_but_rejected / killed."""
    st = rep["stages"]
    first = next((k for k, v in st.items() if not v["ok"]), None)
    if first in ("extract", "subset", "ports"):
        return "invalid"
    if rep["verdict"] == "ACCEPT":
        return "equivalent"
    if st.get("prove", {}).get("ok"):
        return "proved_but_rejected"
    return "killed"


# ----------------------------------------------------------------------------- one layout, all methods

def all_methods(layout, spec, top, work, methods, refuted_only=False):
    """Single run of every method on one layout. Returns {method: record}. With `refuted_only`, a
    layout the front end does not classify as killed gets no further method."""
    res = {"load_start": load()}
    rep, t_fe = frontend(layout, spec, top, work)
    if rep is None or "prove" not in rep["stages"]:
        res["frontend"] = {"verdict": "error", "stages": rep and {k: v["ok"] for k, v in rep["stages"].items()}}
        res["class"] = "invalid" if rep else "crash"
        if rep:
            res["first_fail"] = next((k for k, v in rep["stages"].items() if not v["ok"]), None)
        return res
    st = rep["stages"]
    res["class"] = classify(rep)
    res["funnel"] = {"verdict": rep["verdict"], "prove_ok": st["prove"]["ok"],
                     "counterexample": st["prove"].get("counterexample"),
                     "stage_times": {k: v["time_s"] for k, v in st.items()},
                     # the funnel's own co-simulation verdict when the front end ran it
                     # (BASELINES_FRONTEND_COSIM=1), else None; see the `cosim` method
                     "random_tests_pass": st.get("cosim_redstone", {}).get("tests_vs_spec_pass"),
                     "verify_py_s": round(t_fe, 3), "frontend_cosim": "cosim_redstone" in st}
    n = len(json.load(open(os.path.join(work, "graph.json")))["inputs"])
    res["n_inputs"] = n
    if refuted_only and res["class"] != "killed":
        res["load_end"] = load()
        return res
    if "random" in methods:
        res["random"], ins = engine_check(layout, spec, top, work, random_only=True)
    if "struct1" in methods:
        fam = structured(n, 1)
        vecs = sorted(set(v for vs in fam.values() for v in vs))
        res["struct1"], _ = engine_check(layout, spec, top, work, vectors=vecs, families=fam)
    if "struct2" in methods:
        fam = structured(n, 2)
        vecs = sorted(set(v for vs in fam.values() for v in vs))
        res["struct2"], _ = engine_check(layout, spec, top, work, vectors=vecs, families=fam)
    if "cosim" in methods:
        res["cosim"], _ = engine_check(layout, spec, top, work)
    if "exh_engine" in methods and n <= EXH_ENGINE_MAX:
        res["exh_engine"], _ = engine_check(layout, spec, top, work, exhaustive=n > 16)
    if "bitsim" in methods and n <= BITSIM_MAX:
        res["bitsim"] = m_bitsim(work)
    if "bitsim_full" in methods and n <= FULLCOUNT_MAX:
        # exact number of failing vectors -> probability that k uniform random vectors detect the bug
        r = m_bitsim(work, stop_first=False)
        if r["verdict"] in ("detect", "pass"):
            r["p_detect_random4096"] = 1 - (1 - r["failing_seen"] / 2 ** r["inputs"]) ** 4096
        res["bitsim_full"] = r
    for m in ("abc_dcec", "abc_cec"):
        if m in methods:
            res[m] = m_abc(work, m)
    if "proof" in methods:
        res["proof"] = m_proof(work)
    if "cert" in methods:
        res["cert"] = m_cert(work, top)
    res["load_end"] = load()
    return res


ALL = ["random", "struct1", "struct2", "cosim", "exh_engine", "bitsim", "bitsim_full", "abc_dcec", "abc_cec",
       "proof", "cert"]


# ----------------------------------------------------------------------------- kill-rate study

def job_key(j):
    tag = j["tag"].replace("/", "__")
    if j.get("rec"):
        li, z, x = j["rec"]["cell"]
        return f"{j['kind']}__{tag}__{li}_{z}_{x}__{j['rec']['to']}"
    return f"{j['kind']}__{tag}"


def run_job(j):
    """One mutant, every method; the record is written to the state dir (resumable runs)."""
    work = tempfile.mkdtemp(dir=j["scratch"], prefix="m_")
    rec = j.get("rec")
    try:
        if rec:
            head, layers = mutate.parse(j["base"])
            li, z, x = rec["cell"]
            assert layers[li][z][x] == rec["from"], (j["base"], rec)
            layers[li][z][x] = rec["to"]
            lay = os.path.join(work, "m.rsl")
            open(lay, "w").write(mutate.render(head, layers))
        else:
            lay = j["base"]
        r = all_methods(lay, j["spec"], j["top"], os.path.join(work, "k"), j["methods"],
                        refuted_only=j["kind"] == "fresh")
    except Exception as e:  # keep going; record the failure
        r = {"error": repr(e)}
    circ = os.path.basename(os.path.dirname(j["spec"]))
    r.update({"layout": j["tag"], "circuit": circ, "family": family(circ), "sample": j["kind"]})
    if rec:
        r.update({"cell": rec["cell"], "from": rec["from"], "to": rec["to"],
                  "record_tests_pass": rec.get("tests_pass")})
    if "order" in j:
        r["order"] = j["order"]
    if "n_inputs" in r:
        r["wide"] = r["n_inputs"] > 16
    shutil.rmtree(work, ignore_errors=True)
    p = os.path.join(j["state"], job_key(j) + ".json")
    json.dump(r, open(p + ".tmp", "w"), indent=1)
    os.replace(p + ".tmp", p)
    return job_key(j)


def fresh_candidates(circ, seed):
    """Single-block mutants of circuits/<circ>/seed.rsl in tools/mutate.py's sampling order."""
    base = os.path.join(ROOT, "circuits", circ, "seed.rsl")
    _, layers = mutate.parse(base)
    ms = list(mutate.mutants(layers))
    random.Random(seed).shuffle(ms)
    return base, len(ms), [{"cell": [li, z, x], "from": layers[li][z][x], "to": alt} for li, z, x, alt in ms]


def cmd_killrate(a):
    scratch = a.scratch or tempfile.mkdtemp(prefix="bl_")
    os.makedirs(scratch, exist_ok=True)
    state = a.state or os.path.join(scratch, "state")
    os.makedirs(state, exist_ok=True)
    methods = a.methods or ALL
    common = {"scratch": scratch, "state": state, "methods": methods}
    jobs = []
    if not a.no_records:
        for f in sorted(glob.glob(os.path.join(ROOT, "results", "mutants", "*.json"))):
            d = json.load(open(f))
            lay = os.path.join(ROOT, d["summary"]["layout"])
            circ = os.path.basename(os.path.dirname(lay))
            spec = os.path.join(os.path.dirname(lay), "spec.v")
            killed = [r for r in d["records"] if r["class"] == "killed"]
            if circ not in WIDE:
                if not a.small:
                    continue
                killed = random.Random(1).sample(killed, min(a.small, len(killed)))
            if a.only and circ not in a.only:
                continue
            for r in killed:
                jobs.append({"kind": "record", "base": lay, "spec": spec, "top": top_of(spec), "rec": r,
                             "tag": d["summary"]["layout"], **common})
    ship = []
    if not a.no_shipped:
        for m in sorted(glob.glob(os.path.join(ROOT, "circuits", "*", "mutants", "*.rsl"))):
            circ = m.split(os.sep)[-3]
            if a.only and circ not in a.only:
                continue
            spec = os.path.join(ROOT, "circuits", circ, "spec.v")
            ship.append({"kind": "shipped", "base": m, "spec": spec, "top": top_of(spec),
                         "tag": os.path.relpath(m, ROOT), **common})
    if a.part:
        i, n = map(int, a.part.split("/"))
        jobs, ship = jobs[i::n], (ship if i == 0 else [])
    fresh = {}
    for spec_k in a.fresh or []:
        circ, k = spec_k.split(":")
        base, total, cands = fresh_candidates(circ, a.fresh_seed)
        spec = os.path.join(ROOT, "circuits", circ, "spec.v")
        fresh[circ] = {"want": int(k), "total": total,
                       "jobs": [{"kind": "fresh", "base": base, "spec": spec, "top": top_of(spec), "rec": c,
                                 "tag": os.path.relpath(base, ROOT), "order": o, **common}
                                for o, c in enumerate(cands)]}
    static = [j for j in jobs + ship if not os.path.exists(os.path.join(state, job_key(j) + ".json"))]
    print(f"{len(jobs)} mutants from records, {len(ship)} shipped ({len(static)} still to run), fresh "
          f"{ {c: f['want'] for c, f in fresh.items()} }, jobs={a.jobs}, state={state}, load={load()}", flush=True)
    t0 = time.time()
    out = {"load_start": load(), "started": time.strftime("%Y-%m-%d %H:%M:%S"), "jobs": a.jobs,
           "verify_py": os.path.relpath(VERIFY_PY, ROOT) if VERIFY_PY.startswith(ROOT) else VERIFY_PY,
           "verify_py_sha256": verify.sha256(VERIFY_PY), "rsv_sha256": verify.sha256(RSV),
           "frontend_cosim": os.environ.get("BASELINES_FRONTEND_COSIM") == "1",
           "machine": run(["sysctl", "-n", "machdep.cpu.brand_string"]).stdout.strip(), "ncpu": os.cpu_count()}

    def done(j):
        p = os.path.join(state, job_key(j) + ".json")
        return json.load(open(p)) if os.path.exists(p) else None

    def fresh_next(f):
        """Next fresh job to submit, or None once the first `want` killed ones in order are known."""
        killed = 0
        for j in f["jobs"]:
            r = done(j)
            if r is None:
                break
            killed += r.get("class") == "killed"
        if killed >= f["want"]:
            return None
        for j in f["jobs"]:
            if not j.get("_sub") and done(j) is None:
                return j
        return None

    ndone, turn, fl = 0, 0, list(fresh.values())
    with cf.ProcessPoolExecutor(a.jobs) as ex:
        pending = set()
        queue = list(static)
        while True:
            while len(pending) < a.jobs:
                j = None
                for k in range(len(fl)):   # fresh samples first, taking turns
                    j = fresh_next(fl[(turn + k) % len(fl)])
                    if j:
                        turn += k + 1
                        break
                j = j or (queue.pop(0) if queue else None)
                if j is None:
                    break
                j["_sub"] = True
                pending.add(ex.submit(run_job, {k: v for k, v in j.items() if k != "_sub"}))
            if not pending:
                break
            fin, pending = cf.wait(pending, return_when=cf.FIRST_COMPLETED)
            for fu in fin:
                ndone += 1
                key = fu.result()
                if ndone % 10 == 0 or key.startswith("fresh"):
                    print(f"  {ndone} done ({key})  {time.time()-t0:.0f}s load={load()}", flush=True)
    recs = [r for r in (done(j) for j in jobs) if r]
    shipped = [r for r in (done(j) for j in ship) if r]
    fresh_meta, fresh_other = {}, []
    for circ, f in fresh.items():
        rs = [(j, done(j)) for j in f["jobs"]]
        sel, prefix = [], []
        for j, r in rs:
            if r is None or len(sel) >= f["want"]:
                break
            prefix.append(r)
            (sel if r.get("class") == "killed" else fresh_other).append(r)
        recs += sel
        fresh_meta[circ] = {"layout": f"circuits/{circ}/seed.rsl", "mutants_total": f["total"], "seed": a.fresh_seed,
                            "wanted_killed": f["want"], "selected_killed": len(sel), "candidates_in_prefix": len(prefix),
                            "classes_in_prefix": dict(collections.Counter(r.get("class") for r in prefix)),
                            "run_beyond_prefix": sum(1 for j, r in rs[len(prefix):] if r)}
    out.update({"load_end": load(), "wall_s": round(time.time() - t0, 1), "records": recs, "shipped": shipped,
                "fresh": fresh_meta, "fresh_other": fresh_other})
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=1)
    print(f"wrote {a.out} ({len(recs)} records, {len(shipped)} shipped, fresh {fresh_meta}) in {time.time()-t0:.0f}s")


# ----------------------------------------------------------------------------- repeated timing

def stats(xs):
    xs = sorted(xs)
    if len(xs) >= 2:
        q = statistics.quantiles(xs, n=4, method="inclusive")
        q1, q3 = q[0], q[2]
    else:
        q1 = q3 = xs[0]
    return {"median": round(statistics.median(xs), 4), "q1": round(q1, 4), "q3": round(q3, 4),
            "iqr": round(q3 - q1, 4), "min": round(xs[0], 4), "max": round(xs[-1], 4), "n": len(xs)}


def time_layout(layout, spec, top, work, repeat, methods):
    """Every method `repeat` times on one layout (interleaved rounds). Returns per-method samples.
    bitsim enumerates all 2^n vectors on an accepted layout and stops at the first counterexample
    on a refuted one."""
    rep, _ = frontend(layout, spec, top, work)
    full_bitsim = rep["verdict"] == "ACCEPT"
    n = len(json.load(open(os.path.join(work, "graph.json")))["inputs"])
    out = {"layout": os.path.relpath(layout, ROOT) if layout.startswith(ROOT) else layout, "n_inputs": n,
           "funnel_verdict": rep["verdict"], "samples": {}, "verdicts": {}, "loads": []}

    def add(m, rec):
        out["samples"].setdefault(m, []).append(rec["time_s"])
        out["verdicts"].setdefault(m, set()).add(rec["verdict"])
        out.setdefault("last", {})[m] = rec

    for i in range(repeat):
        out["loads"].append(load())
        _SPEC_CACHE.clear()  # the spec evaluation is part of each engine-method run
        _AIG_CACHE.clear()   # and hashing the certificate AIG is part of each bit-parallel run
        add("frontend", {**frontend_only(layout, work), "verdict": "-"})
        if "random" in methods:
            add("random", engine_check(layout, spec, top, work, random_only=True)[0])
        for tier in (1, 2):
            if f"struct{tier}" in methods:
                fam = structured(n, tier)
                vecs = sorted(set(v for vs in fam.values() for v in vs))
                add(f"struct{tier}", engine_check(layout, spec, top, work, vectors=vecs, families=fam)[0])
        if "cosim" in methods:
            add("cosim", engine_check(layout, spec, top, work)[0])
        if "exh_engine" in methods and n <= EXH_ENGINE_MAX:
            add("exh_engine", engine_check(layout, spec, top, work, exhaustive=n > 16)[0])
        if "bitsim" in methods:
            add("bitsim", m_bitsim(work, stop_first=not full_bitsim))
        for m in ("abc_dcec", "abc_cec"):
            if m in methods:
                add(m, m_abc(work, m))
        if "proof" in methods:
            add("proof", m_proof(work))
        if "cert" in methods:
            add("cert", m_cert(work, top))
        print(f"    round {i+1}/{repeat} {out['layout']} load={load()}", flush=True)
    out["loads"].append(load())
    out["stats"] = {m: stats(v) for m, v in out["samples"].items()}
    out["verdicts"] = {m: sorted(v) for m, v in out["verdicts"].items()}
    return out


def cmd_timing(a):
    scratch = a.scratch or tempfile.mkdtemp(prefix="blt_")
    targets = []
    for c in (a.only or WIDE):
        d = os.path.join(ROOT, "circuits", c)
        if not os.path.isdir(d):
            d = os.path.join(OUT, "constructed", c)
        spec = os.path.join(d, "spec.v")
        lays = ([] if a.no_seed else [os.path.join(d, "seed.rsl")]) + \
            sorted(glob.glob(os.path.join(d, "mutants", "*.rsl")))[:a.mutants]
        targets += [(lay, spec, top_of(spec)) for lay in lays]
    res = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "uptime_start": run(["uptime"]).stdout.strip(),
           "machine": run(["sysctl", "-n", "machdep.cpu.brand_string"]).stdout.strip(),
           "ncpu": os.cpu_count(), "repeat": a.repeat, "layouts": []}
    for lay, spec, top in targets:
        print(f"== {os.path.relpath(lay, ROOT)}", flush=True)
        w = os.path.join(scratch, os.path.relpath(lay, ROOT).replace("/", "__"))
        r = time_layout(lay, spec, top, w, a.repeat, a.methods or ALL)
        r.pop("last", None)
        res["layouts"].append(r)
        json.dump(res, open(a.out, "w"), indent=1)
    res["uptime_end"] = run(["uptime"]).stdout.strip()
    json.dump(res, open(a.out, "w"), indent=1)
    print(f"wrote {a.out}")


# ----------------------------------------------------------------------------- constructed circuits

def sop_layout(far, near, name, drop=False):
    """y = AND(far inputs) | OR over near terms AND(term inputs), as torch AND gates on one OR bus.

    Each AND term: levers -> wire -> block -> wall torch (NOT) -> local wire (OR of NOTs, repeater
    after 13 blocks) -> block -> wall torch (NOT) = AND, which feeds the OR bus (row 6) through one
    wire. The far term sits west; one repeater on the bus just before the first near feeder carries
    its signal to the lamp. `drop`: that repeater becomes wire (the far term dies in the bus).
    Near terms sit in pairs above and below the bus.
    """
    H = 13
    cells = {}
    names = []

    def term(a, m, top, prefix):
        ins = [f"{prefix}{i}" for i in range(m)]
        rows = (0, 1, 2, 3, 4, 5) if top else (12, 11, 10, 9, 8, 7)
        rl, rw, rb, rt, rloc, rf = rows
        for i, nm in enumerate(ins):
            x = a + 2 * i
            cells[(rl, x)] = f"L:{nm}"
            cells[(rw, x)] = "w"
            cells[(rb, x)] = "#"
            cells[(rt, x)] = "tS" if top else "tN"
        end = a + 2 * m - 1
        for x in range(a, end + 1):
            cells[(rloc, x)] = "r1E" if (x - a) == 13 else "w"
        if end - a >= 27:
            raise SystemExit("term too wide for one repeater")
        cells[(rloc, end + 1)] = "#"
        cells[(rloc, end + 2)] = "tE"
        cells[(rf, end + 2)] = "w"
        return ins, end + 2  # feeder column

    far_ins, f_far = term(0, far, True, "a")
    names += far_ins
    feeders = [f_far]
    x = f_far + 2
    terms_sv = ["(" + " & ".join(far_ins) + ")"]
    for p in range(0, len(near), 2):
        m = near[p]
        ins, f = term(x, m, True, f"b{p}_")
        terms_sv.append("(" + " & ".join(ins) + ")")
        names += ins
        feeders.append(f)
        if p + 1 < len(near):
            ins, f2 = term(x, near[p + 1], False, f"b{p+1}_")
            assert f2 == f and near[p + 1] == m
            terms_sv.append("(" + " & ".join(ins) + ")")
            names += ins
        x = f + 2
    last = feeders[-1] + 1
    lamp = last + 1
    rep_x = feeders[1] - 1
    for bx in range(f_far, last + 1):
        cells[(6, bx)] = "w"
    cells[(6, rep_x)] = "w" if drop else "r1E"
    cells[(6, lamp)] = "O:y"
    # the bus from the near feeders must reach the lamp without further repeaters
    assert last - feeders[1] <= 13 and rep_x - f_far <= 14, (feeders, last)
    width = lamp + 1
    rows = [" ".join(cells.get((z, x_), ".") for x_ in range(width)) for z in range(H)]
    kind = f"far AND{far} + " + " + ".join(f"AND{m}" for m in near)
    note = (f"MUTANT: bus repeater at x={rep_x} replaced by wire; the far term cannot reach the lamp alone"
            if drop else f"constructed by tools/baselines.py: OR of {kind}; bus repeater at x={rep_x}")
    lay = f"name: {name}\n% {note}\nlayer\n" + "\n".join(rows) + "\n"
    spec = (f"module {name.split('_drop')[0]}(" + ", ".join(f"input {n_}" for n_ in names) +
            ", output y);\n  assign y = " + " | ".join(terms_sv) + ";\nendmodule\n")
    return lay, spec


CONSTRUCTED = {"sop3x4": (3, [3, 3, 3]), "match12or3": (12, [2, 2, 2])}


def cmd_construct(a):
    base = a.dir
    for name, (far, near) in CONSTRUCTED.items():
        d = os.path.join(base, name)
        os.makedirs(os.path.join(d, "mutants"), exist_ok=True)
        lay, spec = sop_layout(far, near, name)
        open(os.path.join(d, "seed.rsl"), "w").write(lay)
        open(os.path.join(d, "spec.v"), "w").write(spec)
        lay, _ = sop_layout(far, near, name + "_drop", drop=True)
        open(os.path.join(d, "mutants", "drop_bus_repeater.rsl"), "w").write(lay)
        print(f"wrote {d}")


def _key(r):
    return (r["layout"], tuple(r.get("cell", ())), r.get("from"), r.get("to"))


def cmd_merge(a):
    parts = [json.load(open(p)) for p in a.parts]
    for e in a.extra or []:  # fold methods of a later pass (e.g. --methods bitsim_full) into the records
        ex = json.load(open(e))
        idx = {_key(r): r for r in ex["records"] + ex["shipped"]}
        for p in parts:
            for r in p["records"] + p["shipped"]:
                x = idx.get(_key(r))
                if x:
                    for m in ALL:
                        if m in x and m not in r:
                            r[m] = x[m]
    out = {"parts": [{k: v for k, v in p.items() if k not in ("records", "shipped", "fresh_other")} for p in parts],
           "records": [r for p in parts for r in p["records"]], "shipped": [r for p in parts for r in p["shipped"]],
           "fresh": {c: m for p in parts for c, m in p.get("fresh", {}).items()},
           "fresh_other": [r for p in parts for r in p.get("fresh_other", [])]}
    json.dump(out, open(a.out, "w"), indent=1)
    print(f"wrote {a.out}: {len(out['records'])} + {len(out['shipped'])} records")


def cmd_layout(a):
    top = a.top or top_of(a.spec)
    work = a.work or tempfile.mkdtemp(prefix="bll_")
    r = all_methods(os.path.abspath(a.layout), os.path.abspath(a.spec), top, work, a.methods or ALL)
    if a.repeat > 1:
        t = time_layout(os.path.abspath(a.layout), os.path.abspath(a.spec), top, work + "_t", a.repeat,
                        a.methods or ALL)
        t.pop("last", None)
        r["timing"] = t
    s = json.dumps(r, indent=1)
    if a.json:
        open(a.json, "w").write(s)
    print(s)


# ----------------------------------------------------------------------------- summary

METHOD_LABEL = {
    "random": "random-4096 (engine; all 2^n vectors at n <= 16)", "struct1": "structured S1: 0, 1, walk-1, walk-0 (engine)",
    "struct2": "structured S2: S1 + 2-hot + 2-cold (engine)",
    "cosim": "funnel co-simulation: S1 + random-4096 (engine; all 2^n at n <= 16)", "exh_engine": "exhaustive (engine)",
    "bitsim": "exhaustive bit-parallel (model miter, numpy), stop at 1st cex",
    "bitsim_full": "same, all 2^n vectors counted (n <= 24)", "abc_dcec": "ABC dcec -m (miter)",
    "abc_cec": "ABC &cec -m (miter)", "proof": "Yosys SAT proof (funnel stage 4)",
    "cert": "certify stage: Tseitin CNF + CaDiCaL LRAT (funnel stage 5)",
}
SHORT = {"random": "random", "struct1": "S1", "struct2": "S2", "cosim": "cosim", "exh_engine": "exh. engine",
         "bitsim": "bit-par.", "bitsim_full": "bit-par. full", "abc_dcec": "dcec", "abc_cec": "&cec",
         "proof": "proof", "cert": "cert"}


def med(xs):
    return statistics.median(xs) if xs else None


def fmt_t(x):
    if x is None:
        return "-"
    return f"{x:.3f}" if x < 10 else f"{x:.1f}"


def _circ(r):
    if r.get("circuit"):
        return r["circuit"]
    lay = r["layout"]
    return lay.split("__")[1] if "__" in lay else lay.split("/")[1]


def _fam(r):
    return r.get("family") or family(_circ(r))


def _wide(r):
    return r.get("n_inputs", 0) > 16


def refuted(rs):
    return [r for r in rs if r.get("funnel", {}).get("prove_ok") is False]


def groups_of(kr):
    """Ordered {label: records}: sampled single-block mutants and shipped mutants, by family and width."""
    g = collections.OrderedDict()
    sampled = refuted(kr["records"])
    for fam in ("bus", "adder", "eq", "mul", "gates"):
        for wide in (True, False):
            rs = [r for r in sampled if _fam(r) == fam and _wide(r) == wide]
            if rs:
                circs = sorted({_circ(r) for r in rs})
                g[f"sampled {fam} {'wide' if wide else 'small'} ({', '.join(circs)})"] = rs
    ship = refuted(kr["shipped"])
    for fam in ("bus", "adder", "eq", "mul", "gates"):
        for wide in (True, False):
            rs = [r for r in ship if _fam(r) == fam and _wide(r) == wide]
            if rs:
                circs = sorted({_circ(r) for r in rs})
                g[f"shipped {fam} {'wide' if wide else 'small'} ({', '.join(circs)})"] = rs
    g["shipped, all"] = ship
    return g


def kill_tables(kr):
    """Markdown: method x group detection counts, median times, and per-group details."""
    G = groups_of(kr)
    methods = [m for m in ALL if any(m in r for rs in G.values() for r in rs)]
    lines = ["Detected / run on, among the mutants the proof refutes (a dash: method not run on that group).", "",
             "| group | refuted | " + " | ".join(SHORT[m] for m in methods) + " |",
             "|---|---|" + "---|" * len(methods)]
    for g, rs in G.items():
        cells = []
        for m in methods:
            have = [r for r in rs if m in r]
            cells.append(f"{sum(1 for r in have if r[m]['verdict'] == 'detect')}/{len(have)}" if have else "-")
        lines.append(f"| {g} | {len(rs)} | " + " | ".join(cells) + " |")
    lines += ["", "Median time per mutant [s] (single runs; machine shared, see the load columns below).", "",
              "| group | " + " | ".join(SHORT[m] for m in methods) + " | front end |",
              "|---|" + "---|" * (len(methods) + 1)]
    for g, rs in G.items():
        cells = [fmt_t(med([r[m]["time_s"] for r in rs if m in r])) for m in methods]
        cells.append(fmt_t(med([r["funnel"]["verify_py_s"] for r in rs if "funnel" in r])))
        lines.append(f"| {g} | " + " | ".join(cells) + " |")
    lines.append("")
    for g, rs in G.items():
        lines += [f"**{g}: {len(rs)} mutants refuted by the proof**", "",
                  "| method | detected / run on | median time [s] | max [s] |", "|---|---|---|---|"]
        for m in ALL:
            have = [r for r in rs if m in r]
            if not have:
                continue
            det = sum(1 for r in have if r[m]["verdict"] == "detect")
            other = collections.Counter(r[m]["verdict"] for r in have if r[m]["verdict"] not in ("detect", "pass"))
            ts = [r[m]["time_s"] for r in have]
            lines.append(f"| {METHOD_LABEL[m]} | {det} / {len(have)}"
                         + (f" ({', '.join(f'{v} {k}' for k, v in other.items())})" if other else "")
                         + f" | {fmt_t(med(ts))} | {fmt_t(max(ts))} |")
        fam = {}
        for r in rs:
            for f, v in r.get("struct2", {}).get("families", {}).items():
                fam[f] = fam.get(f, 0) + int(v)
        full = [r for r in rs if r.get("bitsim_full", {}).get("p_detect_random4096") is not None]
        loads = [x for r in rs for x in (r.get("load_start", [None])[0], r.get("load_end", [None])[0]) if x is not None]
        lines.append("")
        if fam:
            lines.append("Structured families that detect (a mutant can be caught by several): " +
                         ", ".join(f"{k} {v}" for k, v in fam.items()) + ".")
        if full:
            exp = sum(1 - r["bitsim_full"]["p_detect_random4096"] for r in full)
            obs = sum(1 for r in full if r["random"]["verdict"] == "pass")
            one = sum(1 for r in full if r["bitsim_full"]["failing_seen"] == 1)
            lines.append(f"Exact failing-vector counts (n <= 24, {len(full)} mutants): expected random-4096 misses "
                         f"over random seeds {exp:.1f}, observed with rsv's fixed seed {obs}; "
                         f"{one} mutants fail on exactly one input vector.")
        esc = [r for r in rs if r.get("random", {}).get("verdict") == "pass"]
        if esc and "cosim" in esc[0]:
            caught = sum(1 for r in esc if r["cosim"]["verdict"] == "detect")
            lines.append(f"Random-4096 escapes: {len(esc)}; the funnel's co-simulation (S1 + random) catches {caught} of them.")
        if loads:
            lines.append(f"1-minute load average at job start/end: median {med(loads):.0f}, range {min(loads):.0f}-{max(loads):.0f} "
                         f"(10-core machine shared with other jobs).")
        lines.append("")
    per = {}
    for r in refuted(kr["records"]):
        c = _circ(r)
        if _wide(r):
            per.setdefault(c, []).append(r)
    lines += ["Per wide circuit (sampled mutants):", "",
              "| circuit | refuted | random-4096 | S1 | S2 | cosim | walk-1 | walk-0 | all-one | all-zero |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for c, rs in per.items():
        cnt = lambda f: sum(1 for r in rs if f(r))
        lines.append(f"| {c} | {len(rs)} | {cnt(lambda r: r['random']['verdict'] == 'detect')} | "
                     f"{cnt(lambda r: r['struct1']['verdict'] == 'detect')} | {cnt(lambda r: r['struct2']['verdict'] == 'detect')} | "
                     f"{cnt(lambda r: r.get('cosim', {}).get('verdict') == 'detect')} | "
                     f"{cnt(lambda r: r['struct2']['families']['walk1'])} | {cnt(lambda r: r['struct2']['families']['walk0'])} | "
                     f"{cnt(lambda r: r['struct2']['families']['ones'])} | {cnt(lambda r: r['struct2']['families']['zero'])} |")
    ship = refuted(kr["shipped"])
    if ship:
        cols = [m for m in ("random", "struct1", "struct2", "cosim", "exh_engine", "bitsim", "abc_cec", "proof", "cert")
                if any(m in r for r in ship)]
        lines += ["", "Shipped mutants, one by one (d = detect, p = pass, - = not run):", "",
                  "| mutant | n | " + " | ".join(SHORT[m] for m in cols) + " | cert s |",
                  "|---|---|" + "---|" * (len(cols) + 1)]
        for r in sorted(ship, key=lambda r: r["layout"]):
            v = lambda m: {"detect": "d", "pass": "p"}.get(r[m]["verdict"], r[m]["verdict"]) if m in r else "-"
            lines.append(f"| {r['layout'].replace('circuits/', '')} | {r.get('n_inputs')} | "
                         + " | ".join(v(m) for m in cols) + f" | {fmt_t(r.get('cert', {}).get('time_s'))} |")
    if kr.get("fresh"):
        lines += ["", "Fresh samples (tools/mutate.py order, first K refuted mutants):", "",
                  "| seed layout | single-block mutants | seed | candidates run | classes | refuted used |",
                  "|---|---|---|---|---|---|"]
        for c, m in kr["fresh"].items():
            lines.append(f"| {m['layout']} | {m['mutants_total']} | {m['seed']} | {m['candidates_in_prefix']} | "
                         f"{', '.join(f'{k} {v}' for k, v in sorted(m['classes_in_prefix'].items()))} | {m['selected_killed']} |")
    return "\n".join(lines) + "\n"


TCOLS = ["random", "struct1", "struct2", "cosim", "exh_engine", "bitsim", "abc_dcec", "abc_cec", "proof", "cert",
         "frontend"]
TLABEL = {"random": "random-4096", "struct1": "S1", "struct2": "S2", "cosim": "cosim", "exh_engine": "exh. engine",
          "bitsim": "bit-par. model", "abc_dcec": "dcec", "abc_cec": "&cec", "proof": "proof", "cert": "certificate",
          "frontend": "front end"}


def timing_table(files):
    lines = ["| file | layout | n | verdict | load (1-min) | " + " | ".join(TLABEL[c] for c in TCOLS) + " |",
             "|---|---|---|---|---|" + "---|" * len(TCOLS)]
    for f in files:
        d = json.load(open(f))
        for L in d["layouts"]:
            loads = [x[0] for x in L["loads"]]
            cells = []
            for c in TCOLS:
                st = L["stats"].get(c)
                cells.append("-" if st is None else f"{fmt_t(st['median'])} ({fmt_t(st['iqr'])})")
            name = L["layout"].replace("circuits/", "").replace("results/baselines/constructed/", "")
            lines.append(f"| {os.path.basename(f)} | {name} | {L['n_inputs']} | {L['funnel_verdict']} | "
                         f"{min(loads):.0f}-{max(loads):.0f} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def cmd_summary(a):
    kr = json.load(open(os.path.join(a.dir, "killrate.json")))
    files = sorted(glob.glob(os.path.join(a.dir, "timing_*.json")))
    txt = ("# Baseline tables (generated by tools/baselines.py summary)\n\n## Kill rate\n\n" + kill_tables(kr) +
           "\n## Timing: median (IQR) in seconds over repeated runs\n\n"
           "`timing_lrat.json` times the current proof and certify stages (LRAT). The other files are from the "
           "epoch-0.1 study (results/baselines/epoch01/summary.md): their certificate column is the old ABC "
           "write_cnf + DRAT path, their bit-parallel column enumerated Yosys' optimised miter AIG.\n\n"
           + timing_table(files))
    out = os.path.join(a.dir, "tables.md")
    open(out, "w").write(txt)
    print(txt)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("layout")
    p.add_argument("layout")
    p.add_argument("--spec", required=True)
    p.add_argument("--top")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--methods", nargs="*")
    p.add_argument("--work")
    p.add_argument("--json")
    p = sp.add_parser("killrate")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--small", type=int, default=15, help="killed mutants sampled per small layout (0: none)")
    p.add_argument("--only", nargs="*")
    p.add_argument("--scratch")
    p.add_argument("--state", help="directory with one finished record per job; a rerun skips those jobs")
    p.add_argument("--methods", nargs="*")
    p.add_argument("--part", help="i/N: run every N-th job starting at i (merge the parts with `merge`)")
    p.add_argument("--no-records", action="store_true", help="skip the mutants from results/mutants")
    p.add_argument("--no-shipped", action="store_true", help="skip circuits/*/mutants")
    p.add_argument("--fresh", nargs="*", help="C:K = the first K refuted single-block mutants of circuits/C/seed.rsl")
    p.add_argument("--fresh-seed", type=int, default=1, help="shuffle seed, as mutate.py --seed")
    p.add_argument("--out", default=os.path.join(OUT, "killrate.json"))
    p = sp.add_parser("merge")
    p.add_argument("parts", nargs="+")
    p.add_argument("--extra", nargs="*", help="later passes whose method records are folded in")
    p.add_argument("--out", default=os.path.join(OUT, "killrate.json"))
    p = sp.add_parser("timing")
    p.add_argument("--repeat", type=int, default=5)
    p.add_argument("--only", nargs="*")
    p.add_argument("--mutants", type=int, default=1, help="shipped mutants per circuit to time")
    p.add_argument("--no-seed", action="store_true")
    p.add_argument("--methods", nargs="*")
    p.add_argument("--scratch")
    p.add_argument("--out", default=os.path.join(OUT, "timing.json"))
    p = sp.add_parser("construct")
    p.add_argument("--dir", default=os.path.join(OUT, "constructed"))
    p = sp.add_parser("summary")
    p.add_argument("--dir", default=OUT)
    a = ap.parse_args()
    {"layout": cmd_layout, "killrate": cmd_killrate, "merge": cmd_merge, "timing": cmd_timing, "construct": cmd_construct,
     "summary": cmd_summary}[a.cmd](a)


if __name__ == "__main__":
    main()
