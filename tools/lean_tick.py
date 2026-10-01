#!/usr/bin/env python3
"""Tick-level Lean certificates (lean/Redstone/Tick.lean) for one layout.

  lean_tick.py circuits/c17/seed.rsl [--T N] [--tight] [--glitch] [--json out.json]

1. settle: `SettlesWithin layout.nodes T` — from the settled state of any old input, T redstone
   ticks after the levers change to any new input, every node holds the new steady state (G1's
   unique steady state; with G1's certificate the lamps show the spec). T defaults to the
   critical path (torch/comparator 1, repeater its delay, lamp 2 for turning off).
   --tight also tries T-1; a failure there comes with bv_decide's slowest transition.
2. --glitch: `GlitchFree layout.nodes lamp T` for every lamp: after any input change from any
   settled state the lamp changes at most once. When bv_decide finds a glitch, the witness
   (old/new input) is re-proved as a theorem by kernel evaluation of the functional model
   (`monotone (lampTraceRun x' x ...) = false := by decide +kernel`) and replayed on the MCHPRS
   engine (`rsv trace`, vanilla-port backend).
Files: lean/GeneratedTick/<name>.lean (and <name>__witness.lean).
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEAN = os.path.join(ROOT, "lean")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import lean_verify as lv  # noqa: E402
import tickmodel as tm  # noqa: E402

GT = os.path.join(LEAN, "GeneratedTick")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def lean_check(path, timeout):
    t0 = time.perf_counter()
    try:
        r = run(["lake", "env", "lean", os.path.relpath(path, LEAN)], cwd=LEAN, timeout=timeout)
        out = r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        out = "error: timeout"
    return out, round(time.perf_counter() - t0, 2)


def failed_theorems(path, out):
    """Map error line numbers to the theorem that contains them."""
    lines = open(path).read().splitlines()
    starts = [(k + 1, m.group(1)) for k, l in enumerate(lines) if (m := re.match(r"theorem (\w+)", l))]
    bad = {}
    for m in re.finditer(r":(\d+):\d+: error: (.*)", out):
        ln = int(m.group(1))
        name = max((s for s in starts if s[0] <= ln), default=(0, "?"))[1]
        bad.setdefault(name, m.group(2)[:120])
    return bad


def cex_blocks(out):
    """bv_decide counterexamples in order: [{"x'": {k: b}, "x": {k: b}}]."""
    res = []
    for block in out.split("error: The prover found")[1:]:
        xs = {int(k): v == "true" for k, v in re.findall(r"^x (\d+) = (true|false)$", block, re.M)}
        xo = {int(k): v == "true" for k, v in re.findall(r"^x' (\d+) = (true|false)$", block, re.M)}
        res.append({"x'": xo, "x": xs})
    return res


def lean_bits(d, n):
    return "[" + ", ".join("true" if d.get(k, False) else "false" for k in range(n)) + "]"


def prune_unprovable(path, lamps, name):
    """Drop the `glitchFree_<lamp>` theorems that bv_decide refuted from the shipped file.

    emit() writes one such theorem per lamp to find out which ones hold. The refuted ones cannot be
    proved (the layout glitches, `<name>__witness_<lamp>.lean` proves `not GlitchFree`), and a file
    that contains them does not compile, so `lake build GeneratedTick` (and the axiom audit,
    tools/lean_axioms.py) would fail on it. What stays is exactly what is proved."""
    text = open(path).read()
    for o in lamps:
        pat = re.compile(r"/-- Lamp `%s` changes at most once after any input change\. -/\n"
                         r"theorem glitchFree_%s : .*?\n  bv_decide[^\n]*\n" % (re.escape(o), re.escape(o)), re.S)
        note = (f"-- Lamp `{o}` glitches, so `glitchFree_{o}` is not provable: `not GlitchFree` is proved in\n"
                f"-- GeneratedTick/{name}__witness_{o}.lean.\n")
        text = pat.sub(lambda _m: note, text)
    open(path, "w").write(text)


def prune_existing():
    """Apply prune_unprovable to the committed files, using the recorded results (results/tick/lean)."""
    tick = os.path.join(ROOT, "results", "tick")
    for jp in sorted(glob.glob(os.path.join(tick, "lean", "*.json")) + glob.glob(os.path.join(tick, "lean_*.json"))):
        rep = json.load(open(jp))
        lamps = [o for o, i in rep.get("glitch", {}).items() if not i.get("glitch_free")]
        path = os.path.join(GT, rep["name"] + ".lean")
        if lamps and os.path.exists(path):
            prune_unprovable(path, lamps, rep["name"])
            print(f"{rep['name']}: dropped glitchFree for {lamps}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("layout", nargs="?")
    ap.add_argument("--prune-existing", action="store_true",
                    help="drop the refuted glitchFree_* theorems from the committed files and exit")
    ap.add_argument("--T", type=int)
    ap.add_argument("--tight", action="store_true")
    ap.add_argument("--glitch", action="store_true")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.prune_existing:
        return prune_existing()
    if not a.layout:
        ap.error("layout required")

    # G1 certificate first (the tick certificate reuses its layout data and theorem)
    g1 = lv.verify(a.layout)
    if g1["verdict"] != "PROVED":
        sys.exit(f"G1 certificate not proved: {g1.get('reason')}")
    name, spec = g1["name"], g1["spec"]
    r = run(["lake", "build", f"Generated.{name}"], cwd=LEAN)
    if r.returncode:
        sys.exit("lake build of the G1 certificate failed")
    g = json.loads(run([tm.RSV, "graph", a.layout], check=True).stdout)
    T = a.T or tm.settle_bound(g)
    G = tm.Graph(g)
    rep = {"layout": g1["layout"], "name": name, "nodes": g1["nodes"], "T_bound": T}
    work = tempfile.mkdtemp(prefix="leantick_")
    gpath = os.path.join(work, "graph.json")
    open(gpath, "w").write(json.dumps(g))
    os.makedirs(GT, exist_ok=True)

    def emit(T, path, glitch):
        r = run([sys.executable, os.path.join(ROOT, "tools", "graph2lean.py"), gpath, "--spec", spec,
                 "--name", name, "--source", rep["layout"], "--tick", str(T), "-o", path])
        if r.returncode:
            sys.exit(r.stderr)
        if glitch:
            text = open(path).read().rstrip().rsplit("\n", 1)[0]  # drop `end ...`
            for o, lamp in zip(g["outputs"], G.outs):
                text += (f"\n\n/-- Lamp `{o}` changes at most once after any input change. -/\n"
                         f"theorem glitchFree_{o} : GlitchFree layout.nodes {lamp} {T} := by\n"
                         f"  intro x' x sOld ss mm hOld h0 hrun\n"
                         f"  simp (config := {{ maxSteps := 100000000 }}) only [tick_simp, rs_simp, layout, "
                         f"Generated.{name}.layout] at hOld h0 hrun ⊢\n"
                         f"  bv_decide (config := {{ timeout := 600, embeddedConstraintSubst := false }})\n")
            text += f"\nend GeneratedTick.{name}\n"
            open(path, "w").write(text)

    path = os.path.join(GT, name + ".lean")
    emit(T, path, a.glitch)
    out, secs = lean_check(path, a.timeout)
    bad = failed_theorems(path, out)
    cexs = cex_blocks(out)
    rep["settle"] = {"T": T, "proved": "settle" not in bad, "seconds": secs}
    print(f"{rep['layout']}: settle within {T} rt: {'PROVED' if 'settle' not in bad else 'FAILED ' + bad['settle']}"
          f"  ({secs} s for the file)")
    if a.glitch:
        rep["glitch"] = {}
        glitch_names = [f"glitchFree_{o}" for o in g["outputs"]]
        failed = [n for n in glitch_names if n in bad]
        # counterexample blocks appear in file order; settle's (if any) comes first
        blocks = cexs[1:] if "settle" in bad else cexs
        for o, lamp, nm in zip(g["outputs"], G.outs, glitch_names):
            if nm not in bad:
                rep["glitch"][o] = {"glitch_free": True}
                print(f"  lamp {o}: glitch-free within {T} rt: PROVED")
                continue
            cx = blocks[failed.index(nm)] if failed.index(nm) < len(blocks) else None
            info = {"glitch_free": False, "error": bad[nm]}
            if cx:
                n_in = len(g["inputs"])
                vo = sum(1 << k for k, b in cx["x'"].items() if b and k < n_in)
                vn = sum(1 << k for k, b in cx["x"].items() if b and k < n_in)
                info.update(old=vo, new=vn)
                # witness theorem: every run from settled x' switching to x glitches (bv_decide
                # on the relational form with concrete inputs), hence ¬ GlitchFree (not_glitchFree)
                wpath = os.path.join(GT, f"{name}__witness_{o}.lean")
                xo_l, xn_l = lean_bits(cx["x'"], n_in), lean_bits(cx["x"], n_in)
                open(wpath, "w").write(
                    f"import Generated.{name}\nimport Redstone.Tick\nopen Redstone Redstone.Tick\n"
                    f"set_option maxRecDepth 100000\nset_option maxHeartbeats 4000000\n\n"
                    f"namespace GeneratedTick.{name}.witness_{o}\n\n"
                    f"/-- Glitch on lamp `{o}`: levers {vo} -> {vn} (bit k = input k). -/\n"
                    f"theorem glitches : GlitchesOn Generated.{name}.layout.nodes {lamp} {T}\n"
                    f"    (fun k => {xo_l}.getD k false) (fun k => {xn_l}.getD k false) := by\n"
                    f"  intro sOld ss mm hOld h0 hrun\n"
                    f"  simp (config := {{ maxSteps := 100000000 }}) only [tick_simp, rs_simp, "
                    f"Generated.{name}.layout] at hOld h0 hrun ⊢\n"
                    f"  bv_decide (config := {{ timeout := 600, embeddedConstraintSubst := false }})\n\n"
                    f"theorem not_glitch_free : ¬ GlitchFree Generated.{name}.layout.nodes {lamp} {T} :=\n"
                    f"  not_glitchFree (topoCheck_sound (by decide)) glitches\n\n"
                    f"end GeneratedTick.{name}.witness_{o}\n")
                wout, wsecs = lean_check(wpath, a.timeout)
                info["witness_theorem"] = ": error" not in wout
                info["witness_seconds"] = wsecs
                # the model's lamp trace for the witness (Python mirror of the Lean model)
                m = tm.SyncModel(G, tm.init_state(G, tm.engine_trace(a.layout, [0], "redstone")))
                m.set_inputs(vo, sequential=False)
                for _ in range(30):
                    m.tick()
                pre = m.lamps()[g["outputs"].index(o)]
                m.set_inputs(vn, sequential=False)
                mt = [pre, m.lamps()[g["outputs"].index(o)]]
                for _ in range(T):
                    m.tick()
                    mt.append(m.lamps()[g["outputs"].index(o)])
                info["lean_trace"] = mt
                # replay on the engine: settle on the old input, then switch
                seq = [vo] * 30 + [vn] * (T + 2)
                tr = tm.engine_trace(a.layout, seq, "redstone")
                k = g["outputs"].index(o)
                segs = tr["segments"][30:]
                eng = [tr["segments"][29]["ticks"][1]["lamps"][k], segs[0]["ticks"][0]["lamps"][k]] + \
                      [s["ticks"][1]["lamps"][k] for s in segs[:T]]
                info["engine_trace"] = eng
            rep["glitch"][o] = info
            print(f"  lamp {o}: GLITCH x'={info.get('old')} -> x={info.get('new')}: lean {info.get('lean_trace')}"
                  f" (theorem {'proved' if info.get('witness_theorem') else 'FAILED'}), engine {info.get('engine_trace')}")
        prune_unprovable(path, [o for o, nm in zip(g["outputs"], glitch_names) if nm in bad], name)
    if a.tight and T > 0:
        tpath = os.path.join(work, "tight.lean")
        emit(T - 1, tpath, False)
        tout, tsecs = lean_check(tpath, a.timeout)
        tbad = failed_theorems(tpath, tout)
        rep["tight"] = {"T-1": T - 1, "fails": "settle" in tbad, "seconds": tsecs}
        print(f"  settle within {T - 1} rt: {'fails (bound is tight)' if 'settle' in tbad else 'PROVED (bound not tight)'}")
    if a.json:
        json.dump(rep, open(a.json, "w"), indent=2)


if __name__ == "__main__":
    main()
