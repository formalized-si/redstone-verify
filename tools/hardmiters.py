#!/usr/bin/env python3
"""Hard-miter measurements: one layout against one spec, every checking method, each step capped.

  hardmiters.py run L --spec S --top T [--cap 600] [--methods prove,certify,abc,lean,lean_long,funnel]
                [--json out.json] [--work DIR]
  hardmiters.py summary [--dir results/hardmiters]       -> curve.json (inputs vs time per method) and table.md
  hardmiters.py batch sat|lean|mut add|mul N...          -> the campaign of results/hardmiters (see cmd_batch)

Every method works on the miter the funnel builds (tools/verify.py: rsv graph -> graph2v.py -> miter_text,
the same Yosys scripts), and every step is killed after --cap seconds (default 600) and then reported as
"timeout":
  prove      Yosys `sat -verify -prove _rsv_bad 0` after prep/opt: verify.py stage 4, same script
  certify    verify.py stage 5 step by step: Yosys AIGER export (aiger.ys, no optimisation), aig2cnf.py
             (Tseitin), CaDiCaL --lrat, then the checkers rup_check (tools/check_cert.py, Python),
             lrat-check (drat-trim) and cake_lpr (verified); CNF and LRAT sizes
  abc        ABC `&cec -m` on the same AIG (unverified baseline, as tools/baselines.py runs it; the ASCII
             miter.aag is converted to binary AIGER for ABC, gate for gate)
  lean       the Lean certificate exactly as tools/lean_verify.py writes and checks it (graph2lean.py:
             `bv_decide` with its default 10 s SAT limit, plus the kernel route for <= 8 inputs)
  lean_long  the same certificate with every Lean-side limit lifted (bv_decide SAT timeout = cap,
             maxHeartbeats 0, simp maxSteps 10^9) and without the kernel route: only the CPU cap applies
  funnel     tools/verify.py end to end (prove, certify, cosim on both engines): the verdict; run only if
             prove and CaDiCaL finished within the cap
Load averages are recorded before and after; the machine is shared, so times are wall-clock under load.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
import aig2cnf  # noqa: E402
import verify  # noqa: E402

LEAN = os.path.join(ROOT, "lean")
RSV = verify.RSV
OUT = os.path.join(ROOT, "results", "hardmiters")
RUP_MAX_BYTES = 16 << 30         # rup_check reads the proof into memory (~6x its size); above this it is not run


WALL_FACTOR = 8          # wall-clock safety net = WALL_FACTOR x the CPU cap (the machine may be shared)


def _cpu_limit(cap):
    def f():
        resource.setrlimit(resource.RLIMIT_CPU, (cap, cap + 5))
    return f


def run(cmd, cap, cwd=None, env=None):
    """-> {"rc", "s" (wall), "cpu" (user+sys of the process tree), "timeout", "out"}.
    The cap is CPU time: every process of the command gets RLIMIT_CPU = cap (SIGXCPU, then SIGKILL), so a
    loaded machine does not turn slowness into a timeout; the process group is also killed after
    WALL_FACTOR x cap seconds of wall-clock time."""
    t0 = time.perf_counter()
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         start_new_session=True, preexec_fn=_cpu_limit(cap))
    wall_out = False
    try:
        out, _ = p.communicate(timeout=WALL_FACTOR * cap)
    except subprocess.TimeoutExpired:
        wall_out = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, _ = p.communicate()
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = round((r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime), 3)
    # RLIMIT_CPU kills the process that used up the cap; when that is a child (lean under lake), the parent
    # just fails, so a failure at (nearly) the cap counts as a timeout as well
    killed = p.returncode in (-signal.SIGXCPU, -signal.SIGKILL) or wall_out or (p.returncode != 0 and cpu >= 0.97 * cap)
    return {"rc": None if killed else p.returncode, "s": round(time.perf_counter() - t0, 3), "cpu": cpu,
            "timeout": killed, "wall_timeout": wall_out, "out": out or ""}


def load():
    return [round(x, 1) for x in os.getloadavg()]


def sha256(p):
    return verify.sha256(p)


# ----------------------------------------------------------------------------- the funnel's miter

def prepare(layout, spec, top, work):
    """input copies, graph, model, spec ports and miter.v exactly as verify.py writes them."""
    rec = {}
    shutil.copyfile(layout, os.path.join(work, verify.LAYOUT_COPY))
    shutil.copyfile(spec, os.path.join(work, verify.SPEC_COPY))
    t0 = time.perf_counter()
    r = subprocess.run([RSV, "graph", verify.LAYOUT_COPY], cwd=work, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("rsv graph: " + r.stderr[-300:])
    open(os.path.join(work, "graph.json"), "w").write(r.stdout)
    g = json.loads(r.stdout)
    r = subprocess.run([sys.executable, os.path.join(TOOLS, "graph2v.py"), "graph.json", "rs_impl", "meta.json"],
                       cwd=work, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("graph2v: " + r.stderr[-300:])
    open(os.path.join(work, "impl.v"), "w").write(r.stdout)
    rec["extract_s"] = round(time.perf_counter() - t0, 3)
    st = json.loads(subprocess.run([RSV, "stats", verify.LAYOUT_COPY], cwd=work, capture_output=True,
                                   text=True).stdout)
    meta = json.load(open(os.path.join(work, "meta.json")))
    sp, seq = verify.spec_ports(os.path.join(work, verify.SPEC_COPY), top, work)
    ins = [p for p, (d, _) in sp.items() if d == "input"]
    outs = [p for p, (d, _) in sp.items() if d == "output"]
    if sorted(ins) != sorted(g["inputs"]) or sorted(outs) != sorted(g["outputs"]) or seq:
        raise RuntimeError(f"ports differ: spec {ins}->{outs}, layout {g['inputs']}->{g['outputs']} {seq or ''}")
    open(os.path.join(work, "miter.v"), "w").write(verify.miter_text(top, ins, outs))
    rec.update(blocks=st["blocks"], volume=st["volume"], bbox=st["bbox"], inputs=len(ins), outputs=len(outs),
               graph_nodes=len(g["nodes"]), components=meta["components"],
               nodes_non_wire=sum(1 for n in g["nodes"] if n["type"] != "wire"),
               critical_path_rt=max(meta["critical_path_rt"].values()),
               layout_sha256=sha256(layout), spec_sha256=sha256(spec))
    return rec, g


def m_prove(work, cap):
    ys = os.path.join(work, "equiv.ys")
    open(ys, "w").write(f"""read_verilog -sv {verify.SPEC_COPY}
read_verilog -sv impl.v
read_verilog -sv miter.v
prep -top _rsv_miter -flatten
setundef -undriven -anyseq
opt -fast
sat -verify -prove _rsv_bad 0 -show-inputs _rsv_miter
""")
    r = run(["yosys", "-q", "-e", verify.FATAL_WARNINGS, "-l", "yosys.log", "equiv.ys"], cap, cwd=work)
    log = open(os.path.join(work, "yosys.log")).read() if os.path.exists(os.path.join(work, "yosys.log")) else ""
    v = "timeout" if r["timeout"] else ("proved" if r["rc"] == 0 and "SUCCESS!" in log else
                                        "refuted" if "model found: FAIL!" in log else "error")
    return {"verdict": v, "s": r["s"], "cpu": r["cpu"], **({"wall_timeout": True} if r["wall_timeout"] else {})}


def to_binary_aiger(aag, aig):
    """Canonical ASCII AIGER (as aig2cnf.py accepts it) -> binary AIGER, gate for gate."""
    M, I, ands, out, symbols = aig2cnf.parse(open(aag, encoding="ascii").read())
    b = bytearray(f"aig {M} {I} 0 1 {len(ands)}\n{out}\n".encode())

    def leb(x):
        while x >= 0x80:
            b.append(x & 0x7F | 0x80)
            x >>= 7
        b.append(x)
    for lhs, r0, r1 in ands:
        r0, r1 = max(r0, r1), min(r0, r1)
        leb(lhs - r0)
        leb(r0 - r1)
    for k, v in sorted(symbols.items()):
        b += f"{k} {v}\n".encode()
    open(aig, "wb").write(bytes(b))


def m_certify(work, cap):
    rec, t, tc = {}, {}, {}
    open(os.path.join(work, "aiger.ys"), "w").write(verify.AIGER_SCRIPT)
    open(os.path.join(work, "divzero_map.v"), "w").write(verify.DIVZERO_MAP)
    r = run(["yosys", "-q", "-e", verify.FATAL_WARNINGS, "-l", "aiger.log", "aiger.ys"], cap, cwd=work)
    t["yosys_aiger"], tc["yosys_aiger"] = r["s"], r["cpu"]
    if r["timeout"] or r["rc"] or not os.path.exists(os.path.join(work, "miter.aag")):
        return dict(rec, verdict="timeout" if r["timeout"] else "error", step="yosys_aiger", step_s=t, step_cpu=tc)
    r = run([sys.executable, os.path.join(TOOLS, "aig2cnf.py"), "miter.aag", "miter.cnf"], cap, cwd=work)
    t["aig2cnf"], tc["aig2cnf"] = r["s"], r["cpu"]
    if r["timeout"] or r["rc"]:
        return dict(rec, verdict="timeout" if r["timeout"] else "error", step="aig2cnf", step_s=t, step_cpu=tc)
    enc = json.loads(r["out"].strip().splitlines()[-1])
    rec.update(aig_inputs=enc["inputs"], aig_ands=enc["ands"], cnf_vars=enc["vars"], cnf_clauses=enc["clauses"],
               cnf_bytes=os.path.getsize(os.path.join(work, "miter.cnf")))
    lrat = os.path.join(work, "miter.lrat")
    r = run([verify.CADICAL, "--lrat", "--no-binary", "-q", "miter.cnf", "miter.lrat"], cap, cwd=work)
    t["cadical"], tc["cadical"] = r["s"], r["cpu"]
    if r["timeout"]:
        size = os.path.getsize(lrat) if os.path.exists(lrat) else 0
        if os.path.exists(lrat):
            os.remove(lrat)
        return dict(rec, verdict="timeout", step="cadical", step_s=t, step_cpu=tc, lrat_bytes_at_timeout=size,
                    **({"wall_timeout": True} if r["wall_timeout"] else {}))
    if r["rc"] == 10:
        return dict(rec, verdict="refuted", step="cadical", step_s=t, step_cpu=tc)
    if r["rc"] != 20:
        return dict(rec, verdict="error", step="cadical", step_s=t, step_cpu=tc, rc=r["rc"])
    rec["lrat_bytes"] = os.path.getsize(lrat)
    lem = 0
    with open(lrat) as f:
        for line in f:
            tok = line.split(None, 2)
            lem += len(tok) > 1 and tok[1] != "d"
    rec["lrat_lemmas"] = lem
    checks = {}
    if rec["lrat_bytes"] > RUP_MAX_BYTES:
        checks["rup_check"] = f"not run: proof > {RUP_MAX_BYTES >> 30} GB (it is read into memory)"
    else:
        code = ("import sys; sys.path.insert(0, %r); import check_cert; ok, msg = check_cert.rup_check("
                "open('miter.cnf').read(), open('miter.lrat').read()); print('RUP', ok, msg)" % TOOLS)
        r = run([sys.executable, "-c", code], cap, cwd=work)
        t["rup_check"], tc["rup_check"] = r["s"], r["cpu"]
        checks["rup_check"] = "timeout" if r["timeout"] else ("VERIFIED" if "RUP True" in r["out"] else
                                                              "rejected: " + r["out"][-200:])
    for name, cmd, want in (("lrat-check", [verify.LRAT_CHECK, "miter.cnf", "miter.lrat"], "c VERIFIED"),
                            ("cake_lpr", [verify.CAKE_LPR, "miter.cnf", "miter.lrat"], "s VERIFIED UNSAT")):
        if not os.path.isfile(cmd[0]):
            checks[name] = "not installed"
            continue
        r = run(cmd, cap, cwd=work)
        t[name], tc[name] = r["s"], r["cpu"]
        checks[name] = "timeout" if r["timeout"] else ("VERIFIED" if r["rc"] == 0 and want in r["out"].splitlines()
                                                       else "rejected: " + r["out"][-200:])
    rec["checkers"] = checks
    ok = checks.get("rup_check") == "VERIFIED" and checks.get("cake_lpr") == "VERIFIED"
    rec["verdict"] = "proved" if ok else ("timeout" if "timeout" in checks.values() else "unchecked")
    rec["step_s"], rec["step_cpu"] = t, tc
    rec["total_s"], rec["total_cpu"] = round(sum(t.values()), 3), round(sum(tc.values()), 3)
    return rec


def m_abc(work, cap):
    aig = os.path.join(work, "miter_bin.aig")
    if not os.path.exists(aig):
        to_binary_aiger(os.path.join(work, "miter.aag"), aig)
    r = run(["yosys-abc", "-c", "read_aiger miter_bin.aig; &get; &cec -m"], cap, cwd=work)
    out = r["out"]
    if r["timeout"]:
        v = "timeout"
    elif "NOT EQUIVALENT" in out:
        v = "refuted"
    elif "are equivalent" in out or "is proved" in out.lower():
        v = "proved"
    elif "UNDECIDED" in out.upper():
        v = "undecided"
    else:
        v = "error"
    m = re.search(r"Time =\s*([0-9.]+) sec", out)
    return {"verdict": v, "s": r["s"], "cpu": r["cpu"], **({"wall_timeout": True} if r["wall_timeout"] else {}),
            "abc_reported_s": float(m.group(1)) if m else None,
            "message": next((l.strip() for l in out.splitlines() if "equivalent" in l.lower() or "undecided" in l.lower()),
                            out.strip()[-160:])}


def lean_file(work, top, name, long_cap=None):
    """graph2lean.py certificate; with long_cap: bv_decide SAT limit raised, kernel route dropped."""
    path = os.path.join(work, f"{name}.lean")
    r = subprocess.run([sys.executable, os.path.join(TOOLS, "graph2lean.py"), "graph.json", "--spec", top,
                        "--name", name, "--source", "input.rsl", "-o", path], cwd=work, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("graph2lean: " + r.stderr[-300:])
    if long_cap:
        text = open(path).read()
        assert text.count("\n  bv_decide\n") == 1 and text.count("set_option maxHeartbeats 4000000\n") == 1
        text = text.replace("\n  bv_decide\n", f"\n  bv_decide (config := {{ timeout := {long_cap} }})\n")
        text = text.replace("set_option maxHeartbeats 4000000\n", "set_option maxHeartbeats 0\n")   # CPU cap only
        assert text.count("  simp only [rs_simp, layout,") == 1
        text = text.replace("  simp only [rs_simp, layout,", "  simp (config := { maxSteps := 1000000000 }) only [rs_simp, layout,")
        text = re.sub(r"\n/-- The same statement without `bv_decide`.*?\(by decide \+kernel\)\n", "\n", text, flags=re.S)
        open(path, "w").write(text)
    return path


def lean_failure(out):
    """Why a Lean certificate failed: bv_decide's SAT time limit, Lean's heartbeat limit, or other."""
    if "The SAT solver timed out" in out:
        return "sat_timeout"
    if "maximum number of heartbeats" in out or "deterministic) timeout" in out:
        return "heartbeat_limit"
    if "maximum recursion depth" in out:
        return "recursion_limit"
    if "maximum number of steps exceeded" in out:
        return "simp_step_limit"
    return "error"


def m_lean(work, top, cap, long=False):
    name = "H_" + re.sub(r"\W", "_", top) + ("_long" if long else "")
    path = lean_file(work, top, name, cap if long else None)
    r = run(["lake", "env", "lean", "-Dprofiler=true", path], cap + 60, cwd=LEAN)
    out = r["out"]
    rec = {"s": r["s"], "cpu": r["cpu"], "kernel_route": "theorem implements_kernel" in open(path).read(),
           **({"wall_timeout": True} if r["wall_timeout"] else {})}
    for key, cat in (("simp_s", "simp"), ("tactic_s", "tactic execution"), ("kernel_s", "type checking")):
        m = re.search(r"^\s*" + cat + r" ([0-9.]+)(ms|s)$", out, re.M)
        if m:
            rec[key] = round(float(m.group(1)) / (1000 if m.group(2) == "ms" else 1), 3)
    errors = [l for l in out.splitlines() if ": error" in l or l.startswith("error")]
    if r["timeout"]:
        rec["verdict"] = "timeout"
    elif r["rc"] == 0 and not errors and "sorry" not in out:
        rec["verdict"] = "proved"
    elif "counterexample" in out:
        rec["verdict"] = "refuted"
    else:
        rec["verdict"] = lean_failure(out)
    if rec["verdict"] != "proved":
        rec["message"] = (errors[0] if errors else out.strip()[-200:])[:300]
        m = re.search(r"(The SAT solver timed out[^\n]*)", out)
        if m:
            rec["message"] = m.group(1)
    return rec


def m_funnel(layout, spec, top, cap):
    work = tempfile.mkdtemp(prefix="hm_funnel_")
    jp = os.path.join(work, "report.json")
    r = run([sys.executable, os.path.join(TOOLS, "verify.py"), layout, "--spec", spec, "--top", top,
             "--keep", os.path.join(work, "k"), "--json", jp, "--max-ticks", "400"], cap)
    rec = {"s": r["s"], "cpu": r["cpu"]}
    if r["timeout"] or not os.path.exists(jp):
        rec["verdict"] = "timeout" if r["timeout"] else "error"
    else:
        rep = json.load(open(jp))
        rec["verdict"] = rep["verdict"]
        rec["stages"] = {k: {"ok": v["ok"], "s": v["time_s"], **({"msg": v["msg"]} if v.get("msg") else {})}
                         for k, v in rep["stages"].items()}
        rec["metrics"] = {k: v for k, v in rep.get("metrics", {}).items() if k != "by_type"}
    shutil.rmtree(work, ignore_errors=True)
    return rec


def cmd_run(a):
    methods = a.methods.split(",")
    work = a.work or tempfile.mkdtemp(prefix="hm_")
    os.makedirs(work, exist_ok=True)
    rec = {"layout": os.path.relpath(os.path.abspath(a.layout), ROOT), "spec": os.path.relpath(os.path.abspath(a.spec), ROOT),
           "top": a.top, "cap_s": a.cap, "load_start": load(), "date": time.strftime("%Y-%m-%d %H:%M")}
    info, g = prepare(a.layout, a.spec, a.top, work)
    rec.update(info)
    print(f"== {rec['layout']} vs {a.top}: {info['blocks']} blocks, {info['inputs']} inputs, "
          f"{info['nodes_non_wire']} non-wire nodes", flush=True)

    def done(key, r):
        rec[key] = r
        print(f"  {key:9s} {r.get('verdict', '?'):9s} " + json.dumps({k: v for k, v in r.items() if k != 'verdict'})[:300],
              flush=True)
        if a.json:
            json.dump(rec, open(a.json, "w"), indent=1)
    if "prove" in methods:
        done("prove", m_prove(work, a.cap))
    if "certify" in methods:
        done("certify", m_certify(work, a.cap))
    if "abc" in methods:
        if not os.path.exists(os.path.join(work, "miter.aag")):
            open(os.path.join(work, "aiger.ys"), "w").write(verify.AIGER_SCRIPT)
            open(os.path.join(work, "divzero_map.v"), "w").write(verify.DIVZERO_MAP)
            run(["yosys", "-q", "-e", verify.FATAL_WARNINGS, "-l", "aiger.log", "aiger.ys"], a.cap, cwd=work)
        done("abc", m_abc(work, a.cap))
    if "lean" in methods:
        done("lean", m_lean(work, a.top, a.cap))
    if "lean_long" in methods:
        done("lean_long", m_lean(work, a.top, a.cap, long=True))
    if "funnel" in methods:
        slow = [k for k in ("prove", "certify") if rec.get(k, {}).get("verdict") == "timeout"]
        if slow:
            done("funnel", {"verdict": "not run", "why": f"{', '.join(slow)} timed out"})
        else:
            done("funnel", m_funnel(a.layout, a.spec, a.top, a.funnel_cap))
    rec["load_end"] = load()
    if a.json:
        json.dump(rec, open(a.json, "w"), indent=1)
    if not a.work:
        shutil.rmtree(work, ignore_errors=True)
    else:
        for f in ("miter.lrat", "miter.cnf", "miter_bin.aig"):
            if os.path.exists(os.path.join(work, f)):
                os.remove(os.path.join(work, f))


# ----------------------------------------------------------------------------- summary

FAMILY = {"": "ripple spec (+)", "_cla": "carry-lookahead spec", "_ks": "Kogge-Stone spec"}
MFAMILY = {"": "a*b spec (Yosys: CSA tree + Brent-Kung)", "_array": "array spec (same architecture)",
           "_wallace": "Wallace-tree + Kogge-Stone spec"}
METHODS = ("prove", "cadical", "certify", "abc", "lean", "lean_long")


def relabel(m):
    """Verdict of a Lean record; records written before lean_failure() existed called every limit sat_timeout."""
    if not m:
        return None
    if m.get("verdict") in ("sat_timeout", "error") and m.get("message"):
        return lean_failure(m["message"])
    return m.get("verdict")


def point(r):
    """One run -> flat record of CPU seconds (user+sys of the process tree; the raw JSON also has wall-clock
    seconds): a number for a finished step, ">cap" for a timeout, "skip" if the method had already timed out
    on a smaller instance of the family, None if not run."""
    cap = f">{r['cap_s']}"
    c = r.get("certify", {})
    st, ck = c.get("step_cpu", c.get("step_s", {})), c.get("checkers", {})
    sk = r.get("skipped") or {}

    def step(k):
        if c.get("step") == k and c.get("verdict") == "timeout":
            return cap
        return st.get(k)

    def meth(k):
        m = r.get(k)
        if not m:
            return "skip" if k in sk else None
        if m["verdict"] == "timeout" and m.get("wall_timeout"):
            return f"wall-killed at cpu {m['cpu']:.0f}"
        if m["verdict"] == "timeout":
            return cap
        if m["verdict"] in ("proved", "refuted"):
            return m.get("cpu", m.get("s"))
        if k.startswith("lean") and m.get("cpu", 0) >= 0.97 * (r["cap_s"] + 60):   # killed at the CPU cap
            return cap
        return f"{relabel(m)} at {m['cpu']:.0f}" if k.startswith("lean") and "cpu" in m else m["verdict"]

    def chk(k):
        return cap if ck.get(k) == "timeout" else step(k)
    cert = c.get("verdict")
    return {"layout": r["layout"], "spec": r["top"], "inputs": r["inputs"], "blocks": r["blocks"],
            "nodes": r["nodes_non_wire"], "critical_path_rt": r.get("critical_path_rt"),
            "cnf_vars": c.get("cnf_vars"), "cnf_clauses": c.get("cnf_clauses"), "lrat_bytes": c.get("lrat_bytes"),
            "prove_cpu": meth("prove"), "prove": r.get("prove", {}).get("verdict"),
            "aiger_cpu": step("yosys_aiger"), "aig2cnf_cpu": step("aig2cnf"), "cadical_cpu": step("cadical"),
            "rup_check_cpu": chk("rup_check"), "lrat_check_cpu": chk("lrat-check"), "cake_lpr_cpu": chk("cake_lpr"),
            "certify_cpu": c.get("total_cpu", c.get("total_s")) if cert == "proved" else (
                cap if cert == "timeout" else ("skip" if "certify" in sk else cert)),
            "certify": cert, "abc_cpu": meth("abc"), "abc": r.get("abc", {}).get("verdict"),
            "lean_cpu": meth("lean"), "lean": relabel(r.get("lean")),
            "lean_msg": r.get("lean", {}).get("message"),
            "lean_long_cpu": meth("lean_long"), "lean_long": relabel(r.get("lean_long")),
            "funnel": r.get("funnel", {}).get("verdict"), "funnel_wall_s": r.get("funnel", {}).get("s"),
            "load": [r.get("load_start"), r.get("load_end")], "skipped": sk or None}


def cmd_summary(a):
    """Records of one (layout, spec) may be split over files (e.g. x__seed.json for prove/certify/abc/funnel and
    x__seed__lean.json for the Lean routes, run in parallel); they are merged here."""
    merged = {}
    for p in sorted(glob.glob(os.path.join(a.dir, "*.json"))):
        try:
            r = json.load(open(p))
        except ValueError:
            continue
        if isinstance(r, dict) and "layout" in r and "top" in r and "inputs" in r:
            k = (os.path.basename(os.path.dirname(r["layout"])) + "/" + os.path.basename(r["layout"])
                 if "/mutants/" not in r["layout"] else r["layout"], r["top"])
            base = merged.setdefault(k, {})
            skipped = dict(base.get("skipped") or {}, **(r.get("skipped") or {}))
            base.update({kk: v for kk, v in r.items() if v is not None})
            base["skipped"] = skipped
    rows = list(merged.values())
    curve = {"cap_s": sorted({r["cap_s"] for r in rows}), "seeds": {}, "mutants": []}
    for r in rows:
        m = re.fullmatch(r"(add|mul)(\d+)(_\w+)?", r["top"])
        kind, n, sfx = m.group(1), int(m.group(2)), m.group(3) or ""
        pt = dict(point(r), n=n)
        if "/mutants/" in r["layout"]:
            curve["mutants"].append(pt)
            continue
        fam = f"{kind}: " + (FAMILY if kind == "add" else MFAMILY)[sfx]
        curve["seeds"].setdefault(fam, []).append(pt)
    for v in curve["seeds"].values():
        v.sort(key=lambda p: p["n"])
    curve["mutants"].sort(key=lambda p: (p["spec"], p["layout"]))
    json.dump(curve, open(os.path.join(a.dir, "curve.json"), "w"), indent=1)

    def f(x):
        if x is None:
            return "—"
        if isinstance(x, (int, float)):
            return f"{x:.1f}" if x < 100 else f"{x:.0f}"
        return str(x)
    L = ["CPU seconds (user + sys) per step; `>600` = killed at the 600 s CPU cap; `skip` = not run because the "
         "method had timed out on a smaller instance of the family; funnel = tools/verify.py verdict (wall-clock s).", "",
         "| spec family | n | in | blocks | nodes | CNF vars / clauses | prove | AIGER | aig2cnf | CaDiCaL | LRAT MB | "
         "rup_check | lrat-check | cake_lpr | certify total | ABC &cec | Lean (stock) | Lean (long SAT) | funnel |",
         "|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|"]
    for fam, pts in sorted(curve["seeds"].items()):
        for p in pts:
            lean = f(p["lean_cpu"]) if p["lean"] in ("proved", None) else f"{p['lean']}"
            L.append(f"| {fam} | {p['n']} | {p['inputs']} | {p['blocks']} | {p['nodes']} | "
                     f"{f(p['cnf_vars'])} / {f(p['cnf_clauses'])} | {f(p['prove_cpu'])} | {f(p['aiger_cpu'])} | "
                     f"{f(p['aig2cnf_cpu'])} | {f(p['cadical_cpu'])} | "
                     f"{f(p['lrat_bytes'] / 1e6) if p['lrat_bytes'] else '—'} | {f(p['rup_check_cpu'])} | "
                     f"{f(p['lrat_check_cpu'])} | {f(p['cake_lpr_cpu'])} | {f(p['certify_cpu'])} | {f(p['abc_cpu'])} | "
                     f"{lean} | {f(p['lean_long_cpu'])} | {p['funnel'] or '—'}"
                     + (f" ({p['funnel_wall_s']:.0f} s)" if p.get("funnel_wall_s") else "") + " |")
    L += ["", "Mutants (must be refuted):", "",
          "| mutant | spec | prove | CaDiCaL | ABC | Lean (stock) | funnel |", "|---|---|--:|--:|--:|--:|---|"]
    for p in curve["mutants"]:
        L.append(f"| {p['layout']} | {p['spec']} | {p['prove']} {f(p['prove_cpu'])} | {p['certify']} "
                 f"{f(p['cadical_cpu'])} | {p['abc']} {f(p['abc_cpu'])} | {p['lean'] or ''} {f(p['lean_cpu'])} | "
                 f"{p['funnel'] or '—'} |")
    text = "\n".join(L) + "\n"
    open(os.path.join(a.dir, "table.md"), "w").write(text)
    if not a.brief:
        print(text)
        return
    keys = ["prove_cpu", "cadical_cpu", "rup_check_cpu", "cake_lpr_cpu", "certify_cpu", "abc_cpu", "lean_cpu",
            "lean_long_cpu"]
    short = lambda x: "-" if x is None else (f"{x:.1f}" if isinstance(x, (int, float)) else str(x)[:10])
    print(f"{'family':24s} {'n':>2} {'in':>3} {'nodes':>5} {'cnfvars':>8} " + " ".join(f"{k[:-4]:>10s}" for k in keys)
          + "  funnel")
    for fam, pts in sorted(curve["seeds"].items()):
        for p in pts:
            print(f"{fam[:24]:24s} {p['n']:>2} {p['inputs']:>3} {p['nodes']:>5} {short(p['cnf_vars']):>8} "
                  + " ".join(f"{short(p[k]):>10s}" for k in keys) + f"  {p['funnel'] or '-'}")
    for p in curve["mutants"]:
        print(f"MUT {p['layout'][-38:]:38s} {p['spec']:13s} prove={p['prove']} cert={p['certify']} abc={p['abc']} "
              f"lean={p['lean']}")


def cmd_batch(a):
    """The measurement campaign of results/hardmiters, one lane per call (lanes can run in parallel):
      sat   prove, certify, abc on the seeds, plus the funnel where its exhaustive cosim is affordable
      lean  the stock Lean route; lean_long only if the stock route did not prove
      mut   the mutants: prove, certify, abc (+ the stock Lean route for adders and mul3/mul4)
    Sizes go up; once a method times out at size N of a spec family, larger N of that family skip it.
    Finished records are not recomputed.  Layouts: circuits/<spec>/seed.rsl (mutants/), or, for a mul<N>
    without a layout in circuits/, tools/gen_mul.py N written into --layouts."""
    fams = ["", "_cla", "_ks"] if a.kind == "add" else ["", "_array", "_wallace"]
    if a.fams is not None:          # e.g. --fams _array: one lane per family
        fams = [f for f in fams if f in a.fams.split(",")]
    os.makedirs(a.dir, exist_ok=True)
    state = os.path.join(a.dir, f".batch_{a.lane}_{a.kind}{''.join(fams) if a.fams is not None else ''}.json")
    dead = json.load(open(state)) if os.path.exists(state) else {f: {} for f in fams}
    work = a.work or tempfile.mkdtemp(prefix="hm_batch_")

    def layout(n, f):
        if a.kind == "add":
            return os.path.join(ROOT, "circuits", f"add{n}{f}", "seed.rsl")
        p = os.path.join(ROOT, "circuits", f"mul{n}", "seed.rsl")
        if os.path.exists(p):
            return p
        subprocess.run([sys.executable, os.path.join(TOOLS, "gen_mul.py"), "--dir", a.layouts, str(n)], check=True)
        return os.path.join(a.layouts, f"mul{n}", "seed.rsl")

    def go(lay, top, methods, out, tag):
        print(time.strftime("%H:%M:%S"), top, os.path.relpath(lay, ROOT), methods, flush=True)
        subprocess.run([sys.executable, os.path.abspath(__file__), "run", lay, "--spec",
                        os.path.join(ROOT, "circuits", top, "spec.v"), "--top", top, "--json", out, "--cap", str(a.cap),
                        "--methods", ",".join(methods), "--funnel-cap", "7200", "--work", os.path.join(work, tag)])
        return json.load(open(out)) if os.path.exists(out) else None

    for n in a.sizes:
        for f in fams:
            top = f"{a.kind}{n}{f}"
            lay = layout(n, f)
            if a.lane == "mut":
                if a.kind == "add" and f == "":
                    continue            # the frozen add<N> mutants are covered by results/bench.json
                for m in sorted(glob.glob(os.path.join(os.path.dirname(lay), "mutants", "*.rsl"))):
                    b = os.path.splitext(os.path.basename(m))[0]
                    out = os.path.join(a.dir, f"{top}__mutants__{b}.json")
                    if not os.path.exists(out):
                        go(m, top, ["prove", "certify", "abc"] + (["lean"] if a.kind == "add" or n <= 4 else []),
                           out, f"{top}_{b}")
                continue
            if a.lane == "sat":
                out = os.path.join(a.dir, f"{top}__seed.json")
                if os.path.exists(out) and all(k in json.load(open(out)) for k in ("prove", "certify", "abc")):
                    continue
                methods = [m for m in ("prove", "certify", "abc") if m not in dead[f]]
                # mul7/mul8: the funnel's exhaustive cosim (2^14, 2^16 vectors on two engines) would take hours
                funnel_ok = a.kind == "add" or (f == "" and n <= 6) or n <= 4
                if funnel_ok and not os.path.exists(os.path.join(a.dir, f"{top}__seed__funnel.json")) \
                        and not ({"prove", "certify"} & set(dead[f])):
                    methods.append("funnel")
                if not methods:
                    continue
                rec = go(lay, top, methods, out, f"{top}_sat")
            else:
                out = os.path.join(a.dir, f"{top}__seed__lean.json")
                if os.path.exists(out) and "lean" in json.load(open(out)):
                    continue
                rec = go(lay, top, ["lean"], out, f"{top}_lean") if "lean" not in dead[f] else None
                if (rec is None or rec.get("lean", {}).get("verdict") != "proved") and "lean_long" not in dead[f]:
                    r2 = go(lay, top, ["lean_long"], out + ".long.json", f"{top}_leanlong")
                    if r2:
                        rec = rec or r2
                        rec["lean_long"] = r2.get("lean_long")
                        os.remove(out + ".long.json")
            if rec is None:
                continue
            rec["skipped"] = {m: f"timed out at {a.kind}{s}{f}" for m, s in dead[f].items()}
            json.dump(rec, open(out, "w"), indent=1)
            for m in ("prove", "certify", "abc", "lean", "lean_long"):
                if rec.get(m, {}).get("verdict") == "timeout" and m not in dead[f]:
                    dead[f][m] = n
            json.dump(dead, open(state, "w"))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("batch", help="the campaign of results/hardmiters, one lane (see cmd_batch)")
    b.add_argument("lane", choices=["sat", "lean", "mut"])
    b.add_argument("kind", choices=["add", "mul"])
    b.add_argument("sizes", type=int, nargs="+")
    b.add_argument("--cap", type=int, default=600)
    b.add_argument("--dir", default=OUT)
    b.add_argument("--layouts", default=os.path.join(ROOT, "build", "hardmiters_layouts"))
    b.add_argument("--work")
    b.add_argument("--fams", help="comma-separated spec families to run ('' = the + / * spec), default all")
    r = sub.add_parser("run")
    r.add_argument("layout")
    r.add_argument("--spec", required=True)
    r.add_argument("--top", required=True)
    r.add_argument("--cap", type=int, default=600)
    r.add_argument("--funnel-cap", type=int, default=3600)
    r.add_argument("--methods", default="prove,certify,abc,lean,lean_long,funnel")
    r.add_argument("--json")
    r.add_argument("--work")
    s = sub.add_parser("summary", help="results/hardmiters/*.json -> curve.json and table.md in the same directory")
    s.add_argument("--dir", default=OUT)
    s.add_argument("--brief", action="store_true", help="print a compact table instead of table.md")
    a = ap.parse_args()
    {"run": cmd_run, "summary": cmd_summary, "batch": cmd_batch}[a.cmd](a)


if __name__ == "__main__":
    main()
