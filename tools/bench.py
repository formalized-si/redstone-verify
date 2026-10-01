#!/usr/bin/env python3
"""Benchmark table: run the funnel on every layout of every circuit (sequentially, so stage
timings are not disturbed by other jobs) and write results/bench.json and results/bench.md.

  bench.py [circuit ...]

Per layout: verdict, first failing stage, blocks / volume / components, critical path (redstone
ticks, from the model) and settle ticks (engine), glitches, CNF size, DRAT size, time per stage,
and for rejected mutants whether the engine tests alone would have caught them.
"""
import glob
import json
import os
import platform
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def role(path):
    b = os.path.basename(path)
    if "/mutants/" in path:
        return "mutant"
    return "seed" if b == "seed.rsl" else "cand"


def run_one(lay, spec, top, seed):
    with tempfile.TemporaryDirectory(prefix="bench_") as w:
        out = os.path.join(w, "r.json")
        cmd = [sys.executable, os.path.join(ROOT, "tools", "verify.py"), lay, "--spec", spec, "--top", top,
               "--keep", os.path.join(w, "k"), "--json", out]
        if seed and os.path.abspath(seed) != os.path.abspath(lay):
            cmd += ["--seed", seed]
        subprocess.run(cmd, capture_output=True, text=True)
        return json.load(open(out)) if os.path.exists(out) else None


def main():
    names = sys.argv[1:] or sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(ROOT, "circuits", "*", "spec.v")))
    rows = []
    for c in names:
        d = os.path.join(ROOT, "circuits", c)
        spec = os.path.join(d, "spec.v")
        top = re.search(r"module\s+(\w+)", open(spec).read()).group(1)
        seed = os.path.join(d, "seed.rsl")
        lays = ([seed] if os.path.exists(seed) else []) + sorted(glob.glob(os.path.join(d, "cand_*.rsl"))) + \
            sorted(glob.glob(os.path.join(d, "mutants", "*.rsl")))
        for lay in lays:
            rep = run_one(lay, spec, top, seed if os.path.exists(seed) else None)
            rel = os.path.relpath(lay, ROOT)
            if rep is None:
                rows.append({"circuit": c, "layout": rel, "role": role(rel), "verdict": "CRASH"})
                continue
            st, m = rep["stages"], rep.get("metrics", {})
            first = next((k for k, v in st.items() if not v["ok"]), None)
            cos = st.get("cosim_redstone", {})
            cert = st.get("certify", {})
            rows.append({
                "circuit": c, "layout": rel, "role": role(rel), "verdict": rep["verdict"], "first_fail": first,
                "blocks": m.get("blocks"), "volume": m.get("volume"), "components": m.get("components"),
                "by_type": m.get("by_type"), "critical_path_rt": m.get("critical_path_rt"),
                "max_settle_ticks": m.get("max_settle_ticks"), "glitches": m.get("glitches"),
                "cnf": cert.get("cnf"), "proof_bytes": cert.get("proof_bytes"), "aig_ands": cert.get("aig_ands"),
                "trivial": cert.get("trivial"), "checkers": sorted((cert.get("checkers") or {}).keys()),
                "vectors": cos.get("vectors"), "exhaustive": cos.get("exhaustive"),
                "tests_pass": cos.get("tests_vs_spec_pass"),
                "cex": st.get("prove", {}).get("counterexample"),
                "time_s": {k: v.get("time_s") for k, v in st.items()},
                "load_1min": round(os.getloadavg()[0], 2),
            })
            r = rows[-1]
            print(f"{rel:<48} {r['verdict']:<7} {str(first):<10} blocks={r['blocks']} "
                  f"t_prove={r['time_s'].get('prove')} t_cert={r['time_s'].get('certify')}", flush=True)
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    json.dump(rows, open(os.path.join(ROOT, "results", "bench.json"), "w"), indent=1)
    cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "") \
        if os.path.exists("/proc/cpuinfo") else platform.processor()
    json.dump({"machine": platform.node(), "cpu": cpu, "cores": os.cpu_count(), "load_1min_end": os.getloadavg()[0],
               "max_row_load": max((r.get("load_1min", 0) for r in rows), default=0)},
              open(os.path.join(ROOT, "results", "bench_env.json"), "w"), indent=1)

    # markdown summary: one line per circuit (seed vs best accepted candidate) + mutants
    md = ["| circuit | in/out | seed blocks | best cand blocks | Δ | comps seed→cand | crit. path rt | "
          "prove+cert s | CNF vars/clauses | LRAT B | mutants rejected (tests pass) |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in names:
        rs = [r for r in rows if r["circuit"] == c]
        seed = next((r for r in rs if r["role"] == "seed"), None)
        cands = [r for r in rs if r["role"] == "cand" and r["verdict"] == "ACCEPT"]
        best = min(cands, key=lambda r: r["blocks"]) if cands else None
        muts = [r for r in rs if r["role"] == "mutant"]
        spec = open(os.path.join(ROOT, "circuits", c, "spec.v")).read()
        head = re.search(r"\((.*?)\);", spec, re.S).group(1)
        nin, nout = head.count("input"), head.count("output")
        ref = best or seed
        t = ref["time_s"] if ref else {}
        md.append("| {} | {}/{} | {} | {} | {} | {} | {} | {:.2f} | {} | {} | {} |".format(
            c, nin, nout,
            f"{seed['blocks']} ({seed['verdict']})" if seed else "–",
            best["blocks"] if best else "–",
            f"{100 * (best['blocks'] - seed['blocks']) / seed['blocks']:+.0f}%" if best and seed else "–",
            f"{seed['components']}→{best['components']}" if best and seed else (seed["components"] if seed else "–"),
            ",".join(str(v) for v in (ref["critical_path_rt"] or {}).values()) if ref else "–",
            (t.get("prove") or 0) + (t.get("certify") or 0),
            "/".join(ref["cnf"]) if ref and ref.get("cnf") else "–",
            ref.get("proof_bytes") if ref else "–",
            f"{sum(r['verdict'] == 'REJECT' for r in muts)}/{len(muts)} ({sum(bool(r['tests_pass']) for r in muts)})" if muts else "–"))
    open(os.path.join(ROOT, "results", "bench.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
