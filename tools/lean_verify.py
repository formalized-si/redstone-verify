#!/usr/bin/env python3
"""Lean certificate for one layout: rsv graph -> graph2lean.py -> Lean (decide + bv_decide).

  lean_verify.py circuits/and2/cand_comparator.rsl        # prints PROVED/FAILED and the time
  lean_verify.py --all [--json lean/results.json]          # all seeds, candidates and mutants

The spec is `Redstone.Specs.<module>` where <module> is the module of the layout's
circuits/<c>/spec.v (the Makefile's rule). The certificate is written to
lean/Generated/<circuit>__<layout>.lean and checked with `lake env lean` (the Redstone library is
built first). A failed proof prints bv_decide's counterexample as lever values and replays it on
the Lean evaluator, on the Verilog spec (Icarus) and on the MCHPRS engine (`rsv cosim`).
--all also rewrites lean/Generated.lean, which imports every certificate that was PROVED, so
`lake build Generated` re-checks them all.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEAN = os.path.join(ROOT, "lean")
GEN = os.path.join(LEAN, "Generated")
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
SLOW_S = 60.0


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def layout_name(path):
    rel = os.path.relpath(os.path.abspath(path), os.path.join(ROOT, "circuits"))
    if rel.startswith(".."):
        rel = os.path.basename(path)
    name = os.path.splitext(rel)[0].replace(os.sep, "__")
    name = re.sub(r"[^A-Za-z0-9_]", "_", name)
    return name if re.match(r"[A-Za-z]", name) else "L_" + name


def spec_of(path):
    d = os.path.dirname(os.path.abspath(path))
    if os.path.basename(d) == "mutants":
        d = os.path.dirname(d)
    m = re.search(r"^\s*module\s+([A-Za-z_][A-Za-z0-9_]*)", open(os.path.join(d, "spec.v")).read(), re.M)
    return m.group(1), os.path.join(d, "spec.v")


_built = []


def build_lib():
    if not _built:
        r = run(["lake", "build", "Redstone"], cwd=LEAN)
        if r.returncode:
            sys.exit("lake build Redstone failed:\n" + (r.stdout + r.stderr)[-2000:])
        _built.append(True)


def lean_eval(gpath, spec, name, vectors, work):
    """Evaluate the Lean model (topoEval) and the Lean spec on some vectors."""
    out = os.path.join(work, f"eval_{name}.lean")
    r = run([sys.executable, os.path.join(ROOT, "tools", "graph2lean.py"), gpath, "--spec", spec,
             "--name", name + "_eval", "--eval", ",".join(map(str, vectors)), "-o", out])
    if r.returncode:
        return {}
    r = run(["lake", "env", "lean", out], cwd=LEAN)
    res = {}
    for m in re.finditer(r"^EVAL (\d+) model ([01 ]*) spec ([01 ]*)$", r.stdout, re.M):
        res[int(m.group(1))] = ([int(b) for b in m.group(2).split()], [int(b) for b in m.group(3).split()])
    return res


def verify(layout, timeout=600, replay=True):
    work = tempfile.mkdtemp(prefix="leanv_")
    try:
        return _verify(layout, timeout, replay, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _verify(layout, timeout, replay, work):
    build_lib()
    name = layout_name(layout)
    spec, spec_v = spec_of(layout)
    rep = {"layout": os.path.relpath(os.path.abspath(layout), ROOT), "name": name, "spec": spec}
    gpath = os.path.join(work, "graph.json")
    t0 = time.perf_counter()
    r = run([RSV, "graph", layout])
    if r.returncode:
        rep.update(verdict="FAILED", reason="extract: " + r.stderr.strip()[-300:])
        return rep
    open(gpath, "w").write(r.stdout)
    graph = json.loads(r.stdout)
    rep["extract_s"] = round(time.perf_counter() - t0, 3)
    os.makedirs(GEN, exist_ok=True)
    lpath = os.path.join(GEN, name + ".lean")
    r = run([sys.executable, os.path.join(ROOT, "tools", "graph2lean.py"), gpath, "--spec", spec,
             "--name", name, "--source", rep["layout"], "-o", lpath])
    if r.returncode:
        rep.update(verdict="FAILED", reason=f"graph2lean exit {r.returncode}: {r.stderr.strip()[-300:]}")
        return rep
    rep["nodes"] = sum(1 for n in graph["nodes"] if n["type"] != "wire")
    rep["links"] = sum(len(n["inputs"]) for n in graph["nodes"] if n["type"] != "wire")
    t0 = time.perf_counter()
    try:
        r = run(["lake", "env", "lean", "-Dprofiler=true", os.path.relpath(lpath, LEAN)],
                cwd=LEAN, timeout=timeout)
        out, rc = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired:
        out, rc = f"timeout after {timeout} s", -1
    rep["lean_s"] = round(time.perf_counter() - t0, 3)
    # cumulative profile (-Dprofiler=true, low overhead): simp = unfolding the layout into
    # bit-vector equations, tactic = bv_decide (bit-blasting, SAT, LRAT check) and decide,
    # type checking = Lean kernel (includes the whole kernel route when it is emitted)
    for key, cat in (("simp_s", "simp"), ("tactic_s", "tactic execution"), ("kernel_s", "type checking")):
        m = re.search(r"^\s*" + cat + r" ([0-9.]+)(ms|s)$", out, re.M)
        if m:
            rep[key] = round(float(m.group(1)) / (1000 if m.group(2) == "ms" else 1), 3)
    rep["kernel_route"] = "theorem implements_kernel" in open(lpath).read()
    errors = [l for l in out.splitlines() if ": error" in l or l.startswith("error")]
    if rc == 0 and not errors and "sorry" not in out:
        rep["verdict"] = "PROVED"
        return rep
    rep["verdict"] = "FAILED"
    rep["reason"] = (errors[0] if errors else out.strip().splitlines()[-1] if out.strip() else f"rc={rc}")[:300]
    cex = {int(k): v == "true" for k, v in re.findall(r"^x (\d+) = (true|false)$", out, re.M)}
    if "counterexample" in out:
        ins, outs = graph["inputs"], graph["outputs"]
        vec = sum(1 << k for k, v in cex.items() if v and k < len(ins))
        rep["counterexample"] = {p: int(cex.get(k, False)) for k, p in enumerate(ins)}
        rep["counterexample_vector"] = vec
        if replay:
            ev = lean_eval(gpath, spec, name, [vec], work)
            if vec in ev:
                rep["replay_lean"] = {"model": dict(zip(outs, ev[vec][0])), "spec": dict(zip(outs, ev[vec][1]))}
            rr = run([RSV, "cosim", layout, "--vectors", str(vec)])
            if rr.returncode == 0:
                rep["replay_engine"] = json.loads(rr.stdout)["rows"][0]["out"]
            try:
                sys.path.insert(0, os.path.join(ROOT, "tools"))
                from verify import simulate
                rep["replay_spec_verilog"] = simulate([spec_v], spec, ins, outs, work, [vec])[vec]
            except Exception as e:  # noqa: BLE001 - replay is informative only
                rep["replay_spec_verilog"] = f"error: {e}"
    return rep


def line(rep):
    s = f"{rep['verdict']:7s} {rep['layout']:48s}"
    if "lean_s" in rep:
        s += f" {rep['lean_s']:6.2f} s  ({rep.get('nodes')} nodes, {rep.get('links')} links"
        if "simp_s" in rep:
            s += f"; simp {rep['simp_s']:.2f} tactic {rep.get('tactic_s', 0):.2f} kernel {rep.get('kernel_s', 0):.2f} s"
        s += "; +kernel route" if rep.get("kernel_route") else ""
        s += ")"
    if rep["verdict"] != "PROVED":
        if "counterexample" in rep:
            on = [p for p, v in rep["counterexample"].items() if v]
            s += "\n        counterexample: " + (", ".join(f"{p}=1" for p in on) or "all inputs 0") + \
                 " (others 0)"
            if "replay_lean" in rep:
                s += f"\n        lean model {rep['replay_lean']['model']}, lean spec {rep['replay_lean']['spec']}"
            if "replay_spec_verilog" in rep:
                s += f", spec.v {rep['replay_spec_verilog']}"
            if "replay_engine" in rep:
                s += f", MCHPRS engine {rep['replay_engine']}"
        else:
            s += "\n        " + rep.get("reason", "")
    if rep.get("lean_s", 0) > SLOW_S:
        s += f"\n        SLOW (> {SLOW_S:.0f} s)"
    return s


def lean_specs():
    build_lib()
    r = run(["lake", "env", "lean", "--run", "Tools/SpecTable.lean"], cwd=LEAN)
    return next(l for l in r.stdout.splitlines() if l.startswith("SPECS ")).split()[1:]


def all_layouts():
    """Seeds/candidates and mutants of every circuit whose spec has a Lean counterpart."""
    c = os.path.join(ROOT, "circuits")
    known = set(lean_specs())
    good = sorted(glob.glob(os.path.join(c, "*", "seed.rsl")) + glob.glob(os.path.join(c, "*", "cand_*.rsl")))
    bad = sorted(glob.glob(os.path.join(c, "*", "mutants", "*.rsl")))
    skipped = sorted({spec_of(l)[0] for l in good + bad} - known)
    keep = lambda ls: [l for l in ls if spec_of(l)[0] in known]
    return keep(good), keep(bad), skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("layout", nargs="?")
    ap.add_argument("--all", action="store_true", help="all seeds/candidates (must PROVE) and mutants (must FAIL)")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--no-replay", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    if not a.all:
        if not a.layout:
            ap.error("layout or --all")
        rep = verify(a.layout, a.timeout, not a.no_replay)
        print(line(rep))
        if a.json:
            json.dump(rep, open(a.json, "w"), indent=2)
        sys.exit(0 if rep["verdict"] == "PROVED" else 1)

    good, bad, skipped = all_layouts()
    if skipped:
        r = run(["lake", "env", "lean", "--run", "Tools/SpecTableHard.lean"], cwd=LEAN)
        hard = set(next((l for l in r.stdout.splitlines() if l.startswith("SPECS ")), "SPECS").split()[1:])
        hs = [s for s in skipped if s in hard]
        if hs:   # Specs.hard: hard miters, measured with capped time by tools/hardmiters.py (results/hardmiters)
            print(f"hard-miter specs, skipped here (tools/hardmiters.py): {' '.join(hs)}")
        if len(hs) < len(skipped):
            print(f"no Lean spec, skipped: {' '.join(s for s in skipped if s not in hard)}")
    reps, wrong = [], []
    for kind, layouts in (("accepted", good), ("mutant", bad)):
        for l in layouts:
            rep = verify(l, a.timeout, not a.no_replay)
            rep["expected"] = "PROVED" if kind == "accepted" else "FAILED"
            reps.append(rep)
            print(line(rep), flush=True)
            if rep["verdict"] != rep["expected"]:
                wrong.append(rep["layout"])
    proved = [r["name"] for r in reps if r["verdict"] == "PROVED" and r["expected"] == "PROVED"]
    with open(os.path.join(LEAN, "Generated.lean"), "w") as f:
        f.write("-- generated by tools/lean_verify.py --all: every certificate that was PROVED\n")
        f.write("".join(f"import Generated.{n}\n" for n in proved))
    n_ok = sum(r["verdict"] == "PROVED" for r in reps if r["expected"] == "PROVED")
    n_rej = sum(r["verdict"] == "FAILED" for r in reps if r["expected"] == "FAILED")
    print(f"\n{n_ok}/{len(good)} accepted layouts PROVED, {n_rej}/{len(bad)} mutants FAILED to prove"
          + ("" if not wrong else f"; UNEXPECTED: {wrong}"))
    if a.json:
        json.dump(reps, open(a.json, "w"), indent=2)
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
