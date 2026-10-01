#!/usr/bin/env python3
"""Experiment 1 (docs/exp/exp-mul.md): does certified proof time grow with 2^n? Multiplier miters,
full enumeration vs CaDiCaL vs the three LRAT checkers, three CaDiCaL seeds, pinned single-core lanes.

  exp_mul.py env                                 -> results/exp_mul/env.json
  exp_mul.py prep  FAM N                         -> miter.aag / miter.cnf of layout mulN vs spec FAM (star, wallace, array)
  exp_mul.py enum  FAM N [--repeat 3]            -> full bit-parallel enumeration of the miter, min-of-repeat
  exp_mul.py sat   FAM N --seed S [--solve-only] -> CaDiCaL LRAT, then rup_check, lrat-check, cake_lpr
  exp_mul.py abc   FAM N                         -> ABC &cec on the same miter (unverified reference)
  exp_mul.py lane  --cpu K [--plan quick|full]   -> one lane: pinned to core K, takes jobs from the shared plan
  exp_mul.py summary                             -> results/exp_mul/table.md, fits.json, fits.md

Spec families: star = frozen circuits/mul<N> (a * b), wallace = mul<N>_wallace, array = mul<N>_array
(the layout's own architecture, control). Layout: circuits/mul<N>/seed.rsl or tools/gen_mul.py output.
Every job writes one JSON under results/exp_mul/ and is skipped if it already exists (resumable).
Times are CPU seconds (user+sys of the process tree; `s` = wall clock); the load average is sampled every
10 s during each step. Nothing here touches the frozen files; the miter is the funnel's own
(hardmiters.prepare: rsv graph -> graph2v.py -> verify.miter_text -> verify.AIGER_SCRIPT -> aig2cnf.py).
"""
import argparse
import glob
import hashlib
import json
import math
import os
import platform
import re
import resource
import shutil
import signal
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
import aig2cnf  # noqa: E402
import hardmiters  # noqa: E402
import verify  # noqa: E402

OUT = os.path.join(ROOT, "results", "exp_mul")
WORK = os.environ.get("EXP_MUL_WORK", os.path.join(ROOT, "build", "exp_mul"))
LAYOUTS = os.path.join(ROOT, "build", "hardmiters_layouts")
SFX = {"star": "", "wallace": "_wallace", "array": "_array"}
CAP_SAT = 3600          # CPU cap per step (CaDiCaL and each checker), s
CAP_ABC = int(os.environ.get("EXP_MUL_CAP_ABC", 1200))
ABC_MAX_N = int(os.environ.get("EXP_MUL_ABC_MAX_N", 10))   # the n=11 ABC runs were made with 3600 s
RUP_MAX_BYTES = 5 << 30  # rup_check reads the proof into memory (about 6x its size)
MEM_LIMIT = int(os.environ.get("EXP_MUL_MEM_GB", 90)) << 30            # RLIMIT_AS of the checkers
CADICAL_MEM = int(os.environ.get("EXP_MUL_CADICAL_MEM_GB", 16)) << 30  # RLIMIT_AS of CaDiCaL (its RSS stays under 1 GB: the proof streams to disk)
BIG_PROOF = 1 << 30      # proofs above this are checked one at a time (memory), see BigLock
SEEDS = (0, 1, 2)
ENUM_WORDS = int(os.environ.get("EXP_MUL_ENUM_WORDS", 1 << 14))   # 64-bit words per chunk of the bit-parallel sim


def top_of(fam, n):
    return f"mul{n}{SFX[fam]}"


def jpath(kind, name):
    d = os.path.join(OUT, kind)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name + ".json")


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def sha256(p):
    return verify.sha256(p)


# ----------------------------------------------------------------------------- measured subprocesses

def concurrent():
    """Number of exp_mul.py driver processes running (each is one pinned run, this one included); Linux only."""
    n = 0
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                a = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
            except OSError:
                continue
            if len(a) > 2 and os.path.basename(a[0]).startswith(b"python") and a[1].endswith(b"exp_mul.py") and a[2] != b"summary":
                n += 1
    return n


class LoadSampler(threading.Thread):
    """1-minute load average, the number of runnable threads (minus this process's own) and the number of concurrent
    exp_mul.py runs, every 10 s."""

    def __init__(self, period=10.0):
        super().__init__(daemon=True)
        self.period, self.stop_, self.la, self.run_, self.conc = period, threading.Event(), [], [], []

    def sample(self):
        try:
            f = open("/proc/loadavg").read().split()
            self.la.append(float(f[0]))
            self.run_.append(int(f[3].split("/")[0]) - 1)
            self.conc.append(concurrent())
        except OSError:
            self.la.append(os.getloadavg()[0])

    def run(self):
        self.sample()
        while not self.stop_.wait(self.period):
            self.sample()

    def finish(self):
        self.stop_.set()
        self.join()
        self.sample()
        r = {"load1_start": self.la[0], "load1_end": self.la[-1], "load1_max": max(self.la),
             "load1_mean": round(sum(self.la) / len(self.la), 2)}
        if self.run_:
            r["other_runnable_max"] = max(self.run_)
            r["other_runnable_mean"] = round(sum(self.run_) / len(self.run_), 2)
        if self.conc:
            r["concurrent_runs_max"] = max(self.conc)
            r["concurrent_runs_mean"] = round(sum(self.conc) / len(self.conc), 2)
        return r


def _limits(cap, mem):
    def f():
        resource.setrlimit(resource.RLIMIT_CPU, (cap, cap + 5))
        if mem:
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
    return f


def run2(cmd, cap, cwd=None, mem=None):
    """-> {rc, s (wall), cpu (user+sys), timeout, out, load...}; RLIMIT_CPU = cap on every process of the command."""
    sm = LoadSampler()
    sm.start()
    t0 = time.perf_counter()
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         errors="replace", start_new_session=True, preexec_fn=_limits(cap, mem))
    wall_out = False
    try:
        out, _ = p.communicate(timeout=hardmiters.WALL_FACTOR * cap)
    except subprocess.TimeoutExpired:
        wall_out = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, _ = p.communicate()
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = round((r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime), 3)
    wall = round(time.perf_counter() - t0, 3)
    killed = p.returncode == -signal.SIGXCPU or wall_out or (p.returncode != 0 and cpu >= 0.97 * cap)
    oom = p.returncode == -signal.SIGKILL and not killed
    rec = {"rc": None if (killed or oom) else p.returncode, "s": wall, "cpu": cpu, "cpu_over_wall": round(cpu / wall, 3) if wall else None,
           "timeout": killed, "killed_other": oom, "out": out or ""}
    rec.update(sm.finish())
    return rec


class BigLock:
    """Serialises the checkers of big proofs: they read the whole proof into memory (several times its size)."""

    def __init__(self, on):
        self.on, self.path, self.waited = on, os.path.join(WORK, ".bigcheck"), 0.0

    def __enter__(self):
        t0 = time.time()
        while self.on:
            try:
                os.mkdir(self.path)
                break
            except FileExistsError:
                time.sleep(20)
        self.waited = round(time.time() - t0, 1)
        return self

    def __exit__(self, *a):
        if self.on:
            shutil.rmtree(self.path, ignore_errors=True)


def brief(r):
    return {k: v for k, v in r.items() if k != "out"}


# ----------------------------------------------------------------------------- env

def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return f"error: {e}"


def cmd_env(a):
    env = {"date": now(), "host_arch": platform.machine(), "kernel": platform.release(), "python": platform.python_version(),
           "cpu_model": sh("lscpu | sed -n 's/^Model name: *//p'"), "vcpus": os.cpu_count(),
           "threads_per_core": sh("lscpu | sed -n 's/^Thread(s) per core: *//p'"),
           "mem_gb": round(int(sh("awk '/MemTotal/{print $2}' /proc/meminfo") or 0) / 1e6, 1),
           "sibling_of_cpu0": sh("cat /sys/devices/system/cpu/cpu0/topology/thread_siblings_list"),
           "cadical": sh("cadical --version"), "yosys": sh("yosys -V"),
           "abc": sh("yosys-abc -h 2>&1 | head -1"),
           "numpy": sh("python3 -c 'import numpy; print(numpy.__version__)'"),
           "lrat_check": sh(f"cd {os.path.dirname(verify.LRAT_CHECK)} && git rev-parse --short HEAD 2>/dev/null"),
           "cake_lpr_sha256": sh(f"sha256sum {verify.CAKE_LPR} | cut -c1-16"),
           "caps": {"cadical_and_checkers_cpu_s": CAP_SAT, "abc_cpu_s": CAP_ABC, "rup_check_max_proof_gb": RUP_MAX_BYTES >> 30,
                    "checker_address_space_gb": MEM_LIMIT >> 30, "cadical_address_space_gb": CADICAL_MEM >> 30},
           "enum_words_per_chunk": ENUM_WORDS, "seeds": list(SEEDS),
           "git_rev": os.environ.get("EXP_GIT_REV", ""),
           "pinning": "each lane runs on one dedicated core (os.sched_setaffinity), cores 0, 2, 4 of the 0-5 range "
                      "reserved for this experiment; SMT siblings of cpu k are cpu k+16",
           "load_at_start": [round(x, 2) for x in os.getloadavg()]}
    os.makedirs(OUT, exist_ok=True)
    json.dump(env, open(os.path.join(OUT, "env.json"), "w"), indent=1)
    print(json.dumps(env, indent=1))


# ----------------------------------------------------------------------------- prep

def layout_for(n):
    p = os.path.join(ROOT, "circuits", f"mul{n}", "seed.rsl")
    if os.path.exists(p):
        return p
    q = os.path.join(LAYOUTS, f"mul{n}", "seed.rsl")
    if not os.path.exists(q):
        subprocess.run([sys.executable, os.path.join(TOOLS, "gen_mul.py"), "--dir", LAYOUTS, str(n)], check=True,
                       stdout=subprocess.DEVNULL)
    return q


def workdir(top):
    d = os.path.join(WORK, top)
    os.makedirs(d, exist_ok=True)
    return d


def lock_wait(path, ready):
    """One lane does the work, the others wait for `ready()`; the lock is a directory."""
    while True:
        if ready():
            return False
        try:
            os.mkdir(path)
            return True
        except FileExistsError:
            time.sleep(15)


def ensure_prep(fam, n):
    top = top_of(fam, n)
    d = workdir(top)
    pj = jpath("prep", top)
    ready = lambda: os.path.exists(pj) and os.path.exists(os.path.join(d, "miter.cnf"))   # noqa: E731
    if ready():
        return d, json.load(open(pj))
    if not lock_wait(d + ".preplock", ready):
        return d, json.load(open(pj))
    try:
        rec = do_prep(fam, n, d)
        json.dump(rec, open(pj, "w"), indent=1)
    finally:
        shutil.rmtree(d + ".preplock", ignore_errors=True)
    return d, rec


def do_prep(fam, n, d):
    top = top_of(fam, n)
    lay = layout_for(n)
    spec = os.path.join(ROOT, "circuits", top, "spec.v")
    print(now(), "prep", top, flush=True)
    info, _ = hardmiters.prepare(lay, spec, top, d)
    rec = {"top": top, "fam": fam, "n": n, "date": now(), **info}
    old = os.path.join(ROOT, "results", "hardmiters", f"mul{n}__seed.json")
    if os.path.exists(old):
        rec["layout_sha256_same_as_hardmiters"] = json.load(open(old)).get("layout_sha256") == info["layout_sha256"]
    open(os.path.join(d, "aiger.ys"), "w").write(verify.AIGER_SCRIPT)
    open(os.path.join(d, "divzero_map.v"), "w").write(verify.DIVZERO_MAP)
    r = run2(["yosys", "-q", "-e", verify.FATAL_WARNINGS, "-l", "aiger.log", "aiger.ys"], CAP_SAT, cwd=d)
    rec["yosys_aiger_cpu"] = r["cpu"]
    if r["timeout"] or r["rc"] or not os.path.exists(os.path.join(d, "miter.aag")):
        raise RuntimeError("yosys aiger failed: " + r["out"][-300:])
    r = run2([sys.executable, os.path.join(TOOLS, "aig2cnf.py"), "miter.aag", "miter.cnf"], CAP_SAT, cwd=d)
    rec["aig2cnf_cpu"] = r["cpu"]
    if r["timeout"] or r["rc"]:
        raise RuntimeError("aig2cnf failed: " + r["out"][-300:])
    enc = json.loads(r["out"].strip().splitlines()[-1])
    rec.update(aig_inputs=enc["inputs"], aig_ands=enc["ands"], cnf_vars=enc["vars"], cnf_clauses=enc["clauses"],
               miter_aag_bytes=os.path.getsize(os.path.join(d, "miter.aag")),
               miter_aag_sha256=sha256(os.path.join(d, "miter.aag")), miter_cnf_sha256=sha256(os.path.join(d, "miter.cnf")))
    return rec


# ----------------------------------------------------------------------------- enumeration

def enum_once(d):
    import baselines  # noqa: E402  (numpy)
    t0, c0 = time.perf_counter(), time.process_time()
    M, I, ands, out, sym = aig2cnf.parse(open(os.path.join(d, "miter.aag"), encoding="ascii").read())
    _, outs, hashed = baselines.strash(I, [out], ands)
    kept, k, outs, hashed = baselines.cone(I, outs, hashed)
    sim = baselines.BitSim(k, outs, hashed, ENUM_WORDS)
    t1, c1 = time.perf_counter(), time.process_time()
    first, count, seen, timed_out = sim.run(stop_first=False, timeout=None)
    t2, c2 = time.perf_counter(), time.process_time()
    ok = first is None and count == 0 and seen == (1 << k) and not timed_out
    return {"ok": ok, "vectors": seen, "cone_inputs": k, "raw_inputs": I, "ands_raw": len(ands), "ands_strashed_cone": len(hashed),
            "depth": sim.depth, "buffer_rows": sim.rows, "failing_seen": count,
            "prep_s": round(t1 - t0, 3), "sim_s": round(t2 - t1, 3), "wall_s": round(t2 - t0, 3),
            "cpu_s": round(c2 - c0, 3), "cpu_sim_s": round(c2 - c1, 3)}


def job_enum(fam, n, repeat=3):
    top = top_of(fam, n)
    d, _ = ensure_prep(fam, n)
    print(now(), "enum", top, flush=True)
    sm = LoadSampler()
    sm.start()
    runs = []
    for _ in range(repeat):
        runs.append(enum_once(d))
        if runs[-1]["wall_s"] > 400:      # long point: one run is enough (the others would cost hours)
            break
    rec = {"top": top, "fam": fam, "n": n, "date": now(), "repeat": len(runs), "runs": runs,
           "min_cpu_s": min(r["cpu_s"] for r in runs), "min_sim_s": min(r["sim_s"] for r in runs), "min_wall_s": min(r["wall_s"] for r in runs),
           "max_wall_s": max(r["wall_s"] for r in runs), "all_ok": all(r["ok"] for r in runs),
           "cpu_affinity": sorted(os.sched_getaffinity(0)), "words_per_chunk": ENUM_WORDS, **sm.finish()}
    json.dump(rec, open(jpath("enum", top), "w"), indent=1)
    print(now(), "  enum", top, rec["cone_inputs"] if "cone_inputs" in rec else runs[0]["cone_inputs"], "inputs, min wall",
          rec["min_wall_s"], "s, ok", rec["all_ok"], flush=True)
    return rec


# ----------------------------------------------------------------------------- SAT + checkers

def classify(r, good):
    if r["timeout"]:
        return "timeout"
    if r["killed_other"] or "MemoryError" in r["out"]:
        return "killed (memory)"
    return "VERIFIED" if good else "rejected: " + r["out"][-200:].replace("\n", " | ")


def job_sat(fam, n, seed, solve_only=False, tag=None):
    top = top_of(fam, n)
    name = f"{top}__s{seed}" + (f"__{tag}" if tag else "")
    d0, prep = ensure_prep(fam, n)
    d = os.path.join(d0, f"run_s{seed}" + (f"_{tag}" if tag else ""))
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    os.symlink(os.path.join(d0, "miter.cnf"), os.path.join(d, "miter.cnf"))
    print(now(), "sat", name, flush=True)
    rec = {"top": top, "fam": fam, "n": n, "inputs": prep["inputs"], "seed": seed, "tag": tag, "date": now(),
           "cnf_vars": prep["cnf_vars"], "cnf_clauses": prep["cnf_clauses"], "miter_cnf_sha256": prep["miter_cnf_sha256"],
           "cpu_affinity": sorted(os.sched_getaffinity(0)), "load_start": [round(x, 2) for x in os.getloadavg()]}
    cpu, steps, ck = {}, {}, {}
    lrat = os.path.join(d, "miter.lrat")
    r = run2([verify.CADICAL, "--lrat", "--no-binary", "-q", f"--seed={seed}", "miter.cnf", "miter.lrat"], CAP_SAT, cwd=d, mem=CADICAL_MEM)
    steps["cadical"] = brief(r)
    cpu["cadical"] = r["cpu"]
    if r["timeout"]:
        rec.update(verdict="timeout", step="cadical", steps=steps, lrat_bytes_at_timeout=os.path.getsize(lrat) if os.path.exists(lrat) else 0)
    elif r["rc"] != 20:
        rec.update(verdict="error", step="cadical", steps=steps, cadical_rc=r["rc"], cadical_tail=r["out"][-200:])
    else:
        rec["lrat_bytes"] = os.path.getsize(lrat)
        rec["lrat_lines"] = int(sh(f"wc -l < {lrat}") or 0)
        if not solve_only:
            with BigLock(rec["lrat_bytes"] > BIG_PROOF) as bl:
                rec["bigcheck_wait_s"] = bl.waited
                if rec["lrat_bytes"] > RUP_MAX_BYTES:
                    ck["rup_check"] = f"not run: proof > {RUP_MAX_BYTES >> 30} GB (read into memory)"
                else:
                    code = ("import sys; sys.path.insert(0, %r); import check_cert; ok, msg = check_cert.rup_check("
                            "open('miter.cnf').read(), open('miter.lrat').read()); print('RUP', ok, msg)" % TOOLS)
                    r = run2([sys.executable, "-c", code], CAP_SAT, cwd=d, mem=MEM_LIMIT)
                    steps["rup_check"], cpu["rup_check"] = brief(r), r["cpu"]
                    ck["rup_check"] = classify(r, "RUP True" in r["out"])
                for nm, cmd, want in (("lrat-check", [verify.LRAT_CHECK, "miter.cnf", "miter.lrat"], "c VERIFIED"),
                                      ("cake_lpr", [verify.CAKE_LPR, "miter.cnf", "miter.lrat"], "s VERIFIED UNSAT")):
                    r = run2(cmd, CAP_SAT, cwd=d, mem=MEM_LIMIT)
                    steps[nm], cpu[nm] = brief(r), r["cpu"]
                    ck[nm] = classify(r, r["rc"] == 0 and want in r["out"].splitlines())
            rec["checkers"] = ck
        rec.update(verdict="unsat", step="done", steps=steps)
    rec["cpu"] = cpu
    rec["load_end"] = [round(x, 2) for x in os.getloadavg()]
    json.dump(rec, open(jpath("sat", name), "w"), indent=1)
    if os.path.exists(lrat):
        os.remove(lrat)
    shutil.rmtree(d, ignore_errors=True)
    print(now(), "  sat", name, rec["verdict"], "cadical cpu", cpu.get("cadical"), "lrat MB",
          round(rec.get("lrat_bytes", 0) / 1e6), {k: v for k, v in ck.items()}, {k: v for k, v in cpu.items() if k != "cadical"}, flush=True)
    return rec


def job_abc(fam, n):
    top = top_of(fam, n)
    d, _ = ensure_prep(fam, n)
    print(now(), "abc", top, flush=True)
    sm = LoadSampler()
    sm.start()
    rec = hardmiters.m_abc(d, CAP_ABC)
    rec.update(top=top, fam=fam, n=n, cap_cpu_s=CAP_ABC, date=now(), cpu_affinity=sorted(os.sched_getaffinity(0)), **sm.finish())
    json.dump(rec, open(jpath("abc", top), "w"), indent=1)
    print(now(), "  abc", top, rec["verdict"], rec["cpu"], flush=True)
    return rec


# ----------------------------------------------------------------------------- plan and lanes

STAR_N = (5, 6, 7, 8, 9, 10, 11)
ARRAY_N = (5, 6, 7, 8, 9, 10, 11, 12, 14, 16)
ENUM_N = {"star": (5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16), "wallace": (5, 6, 7, 8, 9, 10, 11, 12, 13, 14),
          "array": (5, 6, 7, 8, 9, 10, 11, 12, 13, 14)}


def est_cost(fam, n, kind):
    """Rough seconds, only to order the queue (cheap first, the big proofs last)."""
    if kind == "enum":
        return 0.02 * 2 ** (2 * n - 10) + 5
    if kind == "abc":
        return 5 * 2.6 ** (n - 8) if fam != "array" else 10
    return {"star": 3.5, "wallace": 2.8, "array": 1.0}[fam] ** (n - 5) * 20 if fam != "array" else 25 * n


def plan(which):
    jobs = []
    for fam, ns in (("star", STAR_N), ("wallace", STAR_N), ("array", ARRAY_N)):
        for n in ns:
            for s in SEEDS:
                jobs.append((est_cost(fam, n, "sat"), f"sat:{fam}:{n}:{s}"))
            if n in (8, 9) and fam != "array":            # timing noise of one seed: two more identical runs, solver only
                for k in (1, 2):
                    jobs.append((est_cost(fam, n, "sat") / 2, f"rep:{fam}:{n}:{k}"))
            if (fam != "array" and 7 <= n <= ABC_MAX_N) or (fam == "array" and n in (8, 10, 12)):
                jobs.append((est_cost(fam, n, "abc"), f"abc:{fam}:{n}"))
    for fam, ns in ENUM_N.items():
        for n in ns:
            jobs.append((est_cost(fam, n, "enum"), f"enum:{fam}:{n}"))
    if which == "quick":
        jobs = [j for j in jobs if int(j[1].split(":")[2]) <= 6]
    jobs.sort(key=lambda j: j[0])
    return [j[1] for j in jobs]


def job_done(j):
    k, fam, n = j.split(":")[:3]
    n = int(n)
    top = top_of(fam, n)
    if k == "sat":
        return os.path.exists(jpath("sat", f"{top}__s{j.split(':')[3]}"))
    if k == "rep":
        return os.path.exists(jpath("sat", f"{top}__s0__rep{j.split(':')[3]}"))
    return os.path.exists(jpath(k, top))


def run_job(j):
    p = j.split(":")
    fam, n = p[1], int(p[2])
    if p[0] == "sat":
        job_sat(fam, n, int(p[3]))
    elif p[0] == "rep":
        job_sat(fam, n, 0, solve_only=True, tag=f"rep{p[3]}")
    elif p[0] == "abc":
        job_abc(fam, n)
    elif p[0] == "enum":
        job_enum(fam, n, 3 if n <= 13 else 1)


def cmd_lane(a):
    os.sched_setaffinity(0, {a.cpu})
    claims = os.path.join(WORK, ".claims")
    os.makedirs(claims, exist_ok=True)
    print(now(), "lane on cpu", a.cpu, "affinity", sorted(os.sched_getaffinity(0)), flush=True)
    for j in plan(a.plan):
        if a.only and not re.search(a.only, j):
            continue
        if job_done(j):
            continue
        try:
            os.mkdir(os.path.join(claims, j.replace(":", "_")))
        except FileExistsError:
            continue
        try:
            run_job(j)
        except Exception as e:  # noqa: BLE001
            print(now(), "JOB FAILED", j, repr(e), flush=True)
            open(os.path.join(claims, j.replace(":", "_") + ".failed"), "w").write(repr(e))
    print(now(), "lane done", flush=True)


# ----------------------------------------------------------------------------- summary and fits

T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
       12: 2.179, 15: 2.131, 20: 2.086}


def tq(df):
    for k in sorted(T95):
        if df <= k:
            return T95[k]
    return 1.96


def ols(xs, ys):
    """-> slope, its 95% half-width (t), intercept, R^2, n. Needs >= 2 points; half-width None below 3."""
    n = len(xs)
    if n < 2:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    c = my - b * mx
    ss_res = sum((y - (c + b * x)) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - my) ** 2 for y in ys)
    hw = tq(n - 2) * math.sqrt(ss_res / (n - 2) / sxx) if n > 2 else None
    return {"slope": b, "half_width_95": hw, "intercept": c, "r2": (1 - ss_res / ss_tot) if ss_tot else 1.0, "points": n}


def med(v):
    v = sorted(v)
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def load_all():
    def rd(kind):
        out = {}
        for p in sorted(glob.glob(os.path.join(OUT, kind, "*.json"))):
            r = json.load(open(p))
            out.setdefault(r["top"], []).append(r)
        return out
    return rd("prep"), rd("enum"), rd("sat"), rd("abc")


def fmt(x, nd=1):
    if x is None:
        return "-"
    if isinstance(x, str):
        return x
    return f"{x:.{nd}f}" if x < 100 else f"{x:.0f}"


def cell(vals, cap=None, censored=0):
    """min / median / max of the finished seeds, plus a note for censored ones."""
    if not vals and not censored:
        return "-"
    s = "-"
    if vals:
        s = f"{fmt(med(vals))} [{fmt(min(vals))}-{fmt(max(vals))}]" if len(vals) > 1 else fmt(vals[0])
    if censored:
        s += f" +{censored}x >{cap}"
    return s


def collect(prep, enum, sat, abc):
    rows = []
    for top, ps in sorted(prep.items(), key=lambda kv: (kv[1][0]["fam"], kv[1][0]["n"])):
        p = ps[0]
        row = {"top": top, "fam": p["fam"], "n": p["n"], "inputs": p["inputs"], "aig_ands": p["aig_ands"],
               "cnf_vars": p["cnf_vars"], "cnf_clauses": p["cnf_clauses"], "blocks": p["blocks"]}
        e = enum.get(top)
        if e:
            e = e[0]
            row["enum"] = {"min_sim": e["min_sim_s"], "min_wall": e["min_wall_s"], "max_wall": e["max_wall_s"], "min_cpu": e["min_cpu_s"], "repeat": e["repeat"],
                           "cone_inputs": e["runs"][0]["cone_inputs"], "ands_strashed": e["runs"][0]["ands_strashed_cone"],
                           "ok": e["all_ok"], "load1_max": e.get("load1_max")}
        ss = [r for r in sat.get(top, []) if not r.get("tag")]
        reps = [r for r in sat.get(top, []) if str(r.get("tag") or "").startswith("rep")]
        row["sat_seeds"] = len(ss)
        cad = [r["cpu"]["cadical"] for r in ss if r["verdict"] == "unsat"]
        row["cadical"] = {"cpu": cad, "censored": sum(1 for r in ss if r["verdict"] == "timeout"),
                          "errors": sum(1 for r in ss if r["verdict"] == "error"),
                          "wall": [r["steps"]["cadical"]["s"] for r in ss if r["verdict"] == "unsat"],
                          "load1_max": [r["steps"]["cadical"].get("load1_max") for r in ss],
                          "cpu_over_wall_min": min((r["steps"]["cadical"].get("cpu_over_wall") or 1) for r in ss) if ss else None}
        row["lrat_mb"] = [r["lrat_bytes"] / 1e6 for r in ss if "lrat_bytes" in r]
        for k in ("rup_check", "lrat-check", "cake_lpr"):
            vals, cens, skipped, other = [], 0, 0, 0
            for r in ss:
                if r["verdict"] != "unsat" or "checkers" not in r:
                    continue
                c = r["checkers"].get(k, "")
                if c == "VERIFIED":
                    vals.append(r["cpu"][k])
                elif c == "timeout":
                    cens += 1
                elif c.startswith("not run"):
                    skipped += 1
                else:
                    other += 1
            row[k] = {"cpu": vals, "censored": cens, "not_run": skipped, "other": other}
        row["rep_cadical_seed0"] = [r["cpu"]["cadical"] for r in reps if r["verdict"] == "unsat"] + \
                                   [r["cpu"]["cadical"] for r in ss if r["seed"] == 0 and r["verdict"] == "unsat"]
        a = abc.get(top)
        if a:
            row["abc"] = {"verdict": a[0]["verdict"], "cpu": a[0]["cpu"], "cap": a[0].get("cap_cpu_s")}
        rows.append(row)
    return rows


METHODS = ("enumeration, total", "enumeration, simulation only", "CaDiCaL", "rup_check", "lrat-check", "cake_lpr", "LRAT size (MB)")
RANGES = (("18-22 inputs", 18, 22), ("10-22 inputs", 10, 22), ("all inputs", 0, 99))


def series(r):
    e = r.get("enum")
    return {"enumeration, total": [e["min_cpu"]] if e else [], "enumeration, simulation only": [e["min_sim"]] if e else [],
            "CaDiCaL": r["cadical"]["cpu"], "rup_check": r["rup_check"]["cpu"], "lrat-check": r["lrat-check"]["cpu"],
            "cake_lpr": r["cake_lpr"]["cpu"], "LRAT size (MB)": r["lrat_mb"]}


def fits(rows):
    """log2(value) against the number of miter inputs over every finished observation (every seed is a point),
    per family and method, for three input ranges. slope = doublings per added input."""
    out = {}
    for fam in SFX:
        fr = [r for r in rows if r["fam"] == fam]
        for name in METHODS:
            pts = [(r["inputs"], v) for r in fr for v in series(r)[name] if v > 0.05]
            for rk, lo, hi in RANGES:
                sel = [(x, y) for x, y in pts if lo <= x <= hi]
                xs = sorted({x for x, _ in sel})
                if len(xs) >= 2 and len(sel) >= 3:
                    fit = ols([x for x, _ in sel], [math.log2(y) for _, y in sel])
                    if len(xs) < 3:
                        fit["half_width_95"] = None
                    fit["range_inputs"] = [xs[0], xs[-1]]
                    fit["sizes"] = len(xs)
                    out.setdefault(fam, {}).setdefault(name, {})[rk] = fit
    return out


def size_fits(rows):
    """checker CPU time against LRAT size (log-log) over all (family, n, seed) points, and s per GB."""
    pts = {k: [] for k in ("rup_check", "lrat-check", "cake_lpr")}
    for p in glob.glob(os.path.join(OUT, "sat", "*.json")):
        r = json.load(open(p))
        if r.get("tag") or r["verdict"] != "unsat" or "checkers" not in r:
            continue
        for k in pts:
            if r["checkers"].get(k) == "VERIFIED" and r["cpu"][k] > 0.2:
                pts[k].append((r["lrat_bytes"] / 1e9, r["cpu"][k]))
    res = {}
    for k, v in pts.items():
        if len(v) >= 3:
            fit = ols([math.log2(x) for x, _ in v], [math.log2(y) for _, y in v])
            fit["s_per_gb_median"] = med([y / x for x, y in v])
            fit["s_per_gb_min_max"] = [min(y / x for x, y in v), max(y / x for x, y in v)]
            big = [y / x for x, y in v if x > 1]
            fit["s_per_gb_median_over_1gb"] = med(big) if big else None
            fit["size_gb_range"] = [min(x for x, _ in v), max(x for x, _ in v)]
            res[k] = fit
    return res


def noise(rows):
    """What the shared machine did to the timings: cpu/wall of every measured step, load average, identical-seed repeats."""
    cw, load, spread = {}, [], []
    for p in glob.glob(os.path.join(OUT, "sat", "*.json")):
        r = json.load(open(p))
        for k, st in r.get("steps", {}).items():
            if st.get("cpu", 0) > 5 and st.get("cpu_over_wall"):
                cw.setdefault(k, []).append(st["cpu_over_wall"])
                if k == "cadical" and "load1_max" in st:
                    load.append((st["load1_mean"], st["load1_max"], st.get("other_runnable_max")))
    for p in glob.glob(os.path.join(OUT, "enum", "*.json")):
        r = json.load(open(p))
        cw.setdefault("enumeration", []).append(min(x["cpu_s"] / x["wall_s"] for x in r["runs"]))
    for r in rows:
        v = r["rep_cadical_seed0"]
        if len(v) >= 3:
            spread.append((r["top"], v))
    return {"cpu_over_wall": {k: [round(min(v), 3), round(med(v), 3), len(v)] for k, v in cw.items()},
            "cadical_load1_mean": [round(min(l[0] for l in load), 1), round(med([l[0] for l in load]), 1), round(max(l[0] for l in load), 1)] if load else None,
            "cadical_load1_max": max(l[1] for l in load) if load else None,
            "cadical_other_runnable_max": max((l[2] or 0) for l in load) if load else None,
            "identical_seed_repeats": {t: {"cpu_s": v, "spread_over_median": round((max(v) - min(v)) / med(v), 3)} for t, v in spread}}


def calibration(sat):
    """Same miter and seed 0 in three settings: the main plan (3 lanes plus other jobs), alone (`solo`), and with the
    other pinned runs (`par`, not all logical CPUs saturated). Steps in CPU seconds."""
    out = []
    for top, rs in sorted(sat.items()):
        solo = [r for r in rs if r.get("tag") == "solo"]
        if not solo:
            continue
        for label, sel in (("main plan, seed 0", [r for r in rs if not r.get("tag") and r["seed"] == 0]),
                           ("solo", solo), ("parallel", [r for r in rs if r.get("tag") == "par"])):
            for r in sel:
                cad = r.get("steps", {}).get("cadical", {})
                out.append({"top": top, "setting": label, "cpu": r.get("cpu", {}), "verdict": r["verdict"],
                            "concurrent_runs_mean": cad.get("concurrent_runs_mean"), "concurrent_runs_max": cad.get("concurrent_runs_max"),
                            "load1_mean": cad.get("load1_mean")})
    return out


def local_slopes(rows):
    """Slope of log2(median) between consecutive multiplier sizes (2 inputs apart): does the growth rate itself grow?"""
    out = {}
    for fam in SFX:
        fr = sorted((r for r in rows if r["fam"] == fam), key=lambda r: r["n"])
        for name in ("enumeration, simulation only", "CaDiCaL", "cake_lpr"):
            pts = [(r["inputs"], med(series(r)[name])) for r in fr if series(r)[name]]
            pts = [(x, y) for x, y in pts if y > 0.05]
            out.setdefault(fam, {})[name] = [[a[0], b[0], math.log2(b[1] / a[1]) / (b[0] - a[0])]
                                            for a, b in zip(pts, pts[1:]) if b[0] - a[0] == 2]
    return out


def cmd_summary(a):
    prep, enum, sat, abc = load_all()
    rows = collect(prep, enum, sat, abc)
    F, S, N, LS, CAL = fits(rows), size_fits(rows), noise(rows), local_slopes(rows), calibration(sat)
    json.dump({"rows": rows, "fits": F, "size_fits": S, "noise": N, "local_slopes": LS, "concurrency_calibration": CAL},
              open(os.path.join(OUT, "fits.json"), "w"), indent=1)
    env = json.load(open(os.path.join(OUT, "env.json"))) if os.path.exists(os.path.join(OUT, "env.json")) else {}
    L = [f"Multiplier miters, layout mulN against three specs (star = `a * b`, wallace, array = the layout's own architecture). "
         f"CPU seconds (user+sys), one dedicated core per run on {env.get('cpu_model', '?')}. CaDiCaL and checkers: median "
         f"[min-max] over {len(SEEDS)} CaDiCaL seeds; `+kx >cap` = k seeds hit the {CAP_SAT} s CPU cap; `-` = not run. "
         "Enumeration = full bit-parallel simulation of all 2^inputs vectors of the strashed miter cone, min of 3 runs up to "
         "26 inputs and one run above: `total` includes AIG parsing and hashing, `sim` is the 2^n part alone; it is not a "
         "certificate. ABC = `&cec -m` on the raw miter AIG (unverified), one run; `>k` = CPU cap k s; `undecided after t` = ABC returned UNDECIDED on its own after t s.", "",
         "| spec | n | in | AIG ANDs (cert.) / strashed cone | enum total / sim | CaDiCaL | LRAT MB | rup_check | lrat-check | cake_lpr | CaDiCaL + cake_lpr | ABC &cec |",
         "|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|"]
    for r in sorted(rows, key=lambda r: (r["fam"], r["n"])):
        e = r.get("enum")
        cad = r["cadical"]
        lr = r["lrat_mb"]
        lrs = "-" if not lr else (fmt(med(lr)) + (f" [{fmt(min(lr))}-{fmt(max(lr))}]" if len(lr) > 1 else ""))
        ck = {k: cell(r[k]["cpu"], CAP_SAT, r[k]["censored"]) + (f" ({r[k]['not_run']} not run)" if r[k]["not_run"] else "")
              + (f" ({r[k]['other']} failed)" if r[k]["other"] else "") for k in ("rup_check", "lrat-check", "cake_lpr")}
        ab = r.get("abc")
        abs_ = "-"
        if ab:
            abs_ = {"timeout": ">" + str(ab.get("cap") or CAP_ABC), "proved": fmt(ab["cpu"])}.get(ab["verdict"], f"{ab['verdict']} after {fmt(ab['cpu'])}")
        vc = fmt(med(cad["cpu"]) + med(r["cake_lpr"]["cpu"])) if cad["cpu"] and r["cake_lpr"]["cpu"] and not cad["censored"] else "-"
        L.append(f"| {r['fam']} | {r['n']} | {r['inputs']} | {r['aig_ands']} / {e['ands_strashed'] if e else '-'} | "
                 f"{(fmt(e['min_cpu']) + ' / ' + fmt(e['min_sim'], 2)) if e else '-'} | {cell(cad['cpu'], CAP_SAT, cad['censored'])} | {lrs} | "
                 f"{ck['rup_check']} | {ck['lrat-check']} | {ck['cake_lpr']} | {vc} | {abs_} |")
    open(os.path.join(OUT, "table.md"), "w").write("\n".join(L) + "\n")
    M = ["Growth: OLS fit of log2(value) against the number of miter inputs over every finished observation (each CaDiCaL "
         "seed is a point; enumeration is one min-of-3 point per size). slope = doublings per added input, i.e. the value grows "
         "by 2^slope per input; +- is the 95% half-width (t distribution), blank when the range has only 2 sizes. Points below "
         "0.05 s are dropped. LRAT size is in MB.", "",
         "| spec | method | requested range | data range | sizes / points | slope | R^2 |", "|---|---|---|---|--:|--:|--:|"]
    for fam, ms in F.items():
        for name in METHODS:
            for rk, f in ms.get(name, {}).items():
                hw = f"+-{f['half_width_95']:.2f}" if f["half_width_95"] is not None else ""
                M.append(f"| {fam} | {name} | {rk} | {f['range_inputs'][0]}-{f['range_inputs'][1]} | {f['sizes']} / {f['points']} | "
                         f"{f['slope']:.2f} {hw} | {f['r2']:.2f} |")
    M += ["", "Local growth: slope of log2(median) between consecutive sizes (`a-b` = from a to b inputs), doublings per input. "
          "A fitted slope over a wide range hides that the local slope moves.", "", "| spec | method | local slopes |", "|---|---|---|"]
    for fam, ms in LS.items():
        for name, v in ms.items():
            if v:
                M.append(f"| {fam} | {name} | " + ", ".join(f"{x}-{y}: {s:.2f}" for x, y, s in v) + " |")
    M += ["", "Checker time against proof size (log-log over every finished check; slope 1 = linear):", "",
          "| checker | points | log-log slope | R^2 | s per GB, median [min-max] | s per GB, proofs > 1 GB | proof GB range |",
          "|---|--:|--:|--:|--:|--:|--:|"]
    for k, f in S.items():
        hw = f"+-{f['half_width_95']:.2f}" if f["half_width_95"] is not None else ""
        big = f"{f['s_per_gb_median_over_1gb']:.0f}" if f["s_per_gb_median_over_1gb"] else "-"
        M.append(f"| {k} | {f['points']} | {f['slope']:.2f} {hw} | {f['r2']:.2f} | {f['s_per_gb_median']:.0f} "
                 f"[{f['s_per_gb_min_max'][0]:.0f}-{f['s_per_gb_min_max'][1]:.0f}] | {big} | "
                 f"{f['size_gb_range'][0]:.2f}-{f['size_gb_range'][1]:.2f} |")
    M += ["", "Noise on the shared machine (steps over 5 s of CPU):", "",
          "| step | min / median cpu-over-wall | steps |", "|---|--:|--:|"]
    for k, (mn, md, c) in N["cpu_over_wall"].items():
        M.append(f"| {k} | {mn} / {md} | {c} |")
    M += ["", f"1-minute load average during CaDiCaL runs: mean over a run min / median / max = {N['cadical_load1_mean']}, "
          f"highest sample {N['cadical_load1_max']}; most runnable threads besides the run itself in any sample: "
          f"{N['cadical_other_runnable_max']} (includes the other runs of this experiment and other users' jobs).", "",
          "Identical-seed repeats (seed 0, same CNF, same core; CaDiCaL CPU s):", "", "| miter | runs | (max-min)/median |", "|---|---|--:|"]
    for t, v in N["identical_seed_repeats"].items():
        M.append(f"| {t} | {', '.join(str(x) for x in v['cpu_s'])} | {v['spread_over_median']} |")
    if CAL:
        M += ["", "Concurrency calibration: CaDiCaL CPU s, seed 0, same CNF, same pinned core. `main plan` = 3 lanes plus other jobs on the box, "
              "`solo` = the only heavy process on the box, `parallel` = other pinned runs of this experiment (up to 13 driver processes, not all 32 logical CPUs). "
              "`conc` = driver processes of this experiment running during the step (mean / max).", "",
              "| miter | setting | CaDiCaL CPU s | conc | load1 mean | verdict |", "|---|---|--:|--:|--:|---|"]
        for c in CAL:
            cs = c["cpu"].get("cadical")
            M.append(f"| {c['top']} | {c['setting']} | {fmt(cs) if cs else '-'} | "
                     f"{fmt(c['concurrent_runs_mean'], 1) if c['concurrent_runs_mean'] is not None else '-'} / "
                     f"{c['concurrent_runs_max'] if c['concurrent_runs_max'] is not None else '-'} | "
                     f"{fmt(c['load1_mean'], 1) if c['load1_mean'] is not None else '-'} | {c['verdict']} |")
    open(os.path.join(OUT, "fits.md"), "w").write("\n".join(M) + "\n")
    print("\n".join(L))
    print()
    print("\n".join(M))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("env")
    for nm in ("prep", "enum", "sat", "abc"):
        p = sub.add_parser(nm)
        p.add_argument("fam", choices=list(SFX))
        p.add_argument("n", type=int)
        if nm == "enum":
            p.add_argument("--repeat", type=int, default=3)
        if nm == "sat":
            p.add_argument("--seed", type=int, default=0)
            p.add_argument("--solve-only", action="store_true")
            p.add_argument("--tag")
    ln = sub.add_parser("lane")
    ln.add_argument("--cpu", type=int, required=True)
    ln.add_argument("--plan", choices=["quick", "full"], default="full")
    ln.add_argument("--only", help="regexp on job ids, e.g. 'sat:star:1[01]'")
    sub.add_parser("summary")
    a = ap.parse_args()
    if a.cmd == "env":
        cmd_env(a)
    elif a.cmd == "prep":
        ensure_prep(a.fam, a.n)
    elif a.cmd == "enum":
        job_enum(a.fam, a.n, a.repeat)
    elif a.cmd == "sat":
        job_sat(a.fam, a.n, a.seed, a.solve_only, a.tag)
    elif a.cmd == "abc":
        job_abc(a.fam, a.n)
    elif a.cmd == "lane":
        cmd_lane(a)
    elif a.cmd == "summary":
        cmd_summary(a)


if __name__ == "__main__":
    main()
