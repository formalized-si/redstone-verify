#!/usr/bin/env python3
"""Sequential layouts (seq/*.rsl) under the exact tick model: co-simulation cases, an engine check
of the spec, and Lean certificates (lean/Redstone/Seq.lean, lean/Redstone/SeqSpecs.lean).

  lean_seq.py cases  [--n 200] [--seed 1] [--out results/tick/seq/cases.jsonl]
      random input sequences for every layout of MACHINES: vectors held T..T+3 rt (the settle
      assumption), plus the same number with holds of 1..T-1 rt (assumption violated, to test
      the model outside it). Run them with `tools/tick_exact.py --cases …`.
  lean_seq.py spec   [--cases results/tick/seq/cases.jsonl] [--json out]
      on both engines (`rsv trace`), for every settle-respecting case: at the end of every hold,
      nothing is pending (vanilla-port queue empty) and the lamps equal the machine's output.
  lean_seq.py prove  seq/rs_latch.rsl [...] [--json out]
      probe (smallest T for which the inductive-invariant check passes, per forward table and
      machine; a shortest failing input sequence at T - 1), then lean/GeneratedSeq/<name>.lean:
        <machine>_impl       ∀ table ∈ rpTables, Implements … T <machine>   (native_decide)
        <machine>_tight      a table and an input sequence where T - 1 rt are not enough
        vanilla_<machine>_impl  the same with vanilla-port's update order (if logged)
"""
import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEAN = os.path.join(ROOT, "lean")
OUT = os.path.join(LEAN, "GeneratedSeq")
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
VT = os.path.join(ROOT, "results", "tick", "seq", "vanilla_tables.json")


# Python mirrors of lean/Redstone/SeqSpecs.lean (used only for the engine-level spec check).
def rs_delta(m, v):
    return 0 if v == 1 else 1 if v == 2 else m


def rs_full_delta(m, v):
    return (1 if m == 2 else m) if v == 0 else 0 if v == 1 else 1 if v == 2 else 2


def tff_delta(m, v):
    q, t = m // 2, m % 2
    return 2 * ((1 - q) if (v == 1 and t == 0) else q) + v


def cnt_delta(m, v):
    """2-bit ripple counter: state = 4 * count + t; count += 1 on every rising edge of t."""
    c, t = m // 2, m % 2
    return 2 * (((c + 1) % 4) if (v == 1 and t == 0) else c) + v


MACHINES = {
    # layout: (T used for the cases, [(machine name, n inputs, delta, out, allowed, init)])
    "seq/rs_latch.rsl": (3, [("rsLatch", 2, rs_delta, lambda m: [m == 1, m == 0], lambda v: v != 3, 0),
                             ("rsLatchFull", 2, rs_full_delta, lambda m: [m == 1, m == 0], lambda v: True, 0)]),
    "seq/tff.rsl": (5, [("tff", 1, tff_delta, lambda m: [m // 2 == 1, m // 2 == 0], lambda v: True, 0)]),
    "seq/counter2.rsl": (11, [("counter2", 1, cnt_delta,
                               lambda m: [(m // 2) % 2 == 1, (m // 2) // 2 == 1], lambda v: True, 4)]),
}


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def graph(layout):
    return json.loads(run([RSV, "graph", os.path.join(ROOT, layout)], check=True).stdout)


# ---------------------------------------------------------------- cases / spec check

def cmd_cases(a):
    rng = random.Random(a.seed)
    out = []
    for lay, (T, machines) in MACHINES.items():
        if not os.path.exists(os.path.join(ROOT, lay)):
            continue
        n_in, allowed0 = machines[0][1], machines[0][4]
        for k in range(2 * a.n):
            settle = k < a.n
            restrict = k % 2 == 1  # half of the runs only use the first machine's allowed inputs
            seq, v = [], 0
            while len(seq) < 60:
                w = v
                while w == v or (restrict and not allowed0(w)):
                    w = rng.getrandbits(n_in) if rng.random() < 0.5 else v ^ (1 << rng.randrange(n_in))
                    if n_in == 1:
                        w = 1 - v
                v = w
                hold = rng.randint(T, T + 3) if settle else rng.randint(1, max(1, T - 1))
                seq += [v] * hold
            seq += [seq[-1]] * T
            out.append({"seed": k, "status": "ok", "layout": lay, "seq": seq, "settle_assumption": settle,
                        "hold_min": T if settle else 1})
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w") as f:
        for r in out:
            f.write(json.dumps(r) + "\n")
    print(f"{len(out)} cases -> {a.out}")


def cmd_spec(a):
    """Engine-level check of the machines (no Lean involved)."""
    res = {}
    cases = [json.loads(l) for l in open(a.cases)]
    for c in cases:
        if not c.get("settle_assumption"):
            continue
        lay = c["layout"]
        for be in ("redstone", "redpiler"):
            with tempfile.TemporaryDirectory() as work:
                r = run([RSV, "trace", os.path.join(ROOT, lay), "--seq", ",".join(map(str, [0] + c["seq"])),
                         "--hold", "1", "--backend", be], cwd=work)
            tr = json.loads(r.stdout)
            segs = tr["segments"][1:]
            for name, n_in, delta, out, allowed, init in MACHINES[lay][1]:
                key = f"{lay} {name} {be}"
                st = res.setdefault(key, {"runs": 0, "ok": 0, "checked_holds": 0, "first_bad": None})
                vs = c["seq"]
                if not all(allowed(v) for v in vs):
                    continue
                st["runs"] += 1
                m, good = init, True
                # end of a hold = the last rt before the input changes (or the end)
                for i, v in enumerate(vs):
                    if i == 0 or vs[i - 1] != v:
                        m = delta(m, v)
                    if i + 1 == len(vs) or vs[i + 1] != v:
                        st["checked_holds"] += 1
                        lamps = segs[i]["ticks"][1]["lamps"]
                        pend = segs[i].get("pending_after")
                        if [bool(x) for x in lamps] != out(m) or (pend not in (None, 0)):
                            good = False
                            if st["first_bad"] is None:
                                st["first_bad"] = {"case": c["seed"], "at": i, "lamps": lamps, "want": out(m),
                                                   "pending": pend}
                            break
                st["ok"] += good
    for k, v in res.items():
        print(k, v)
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)


# ---------------------------------------------------------------- Lean

def lean_node(n, inputs):
    t = n["type"]
    if t == "lever":
        kind = f".lever {inputs.index(n['name'])}"
    elif t == "constant":
        kind = f".const {n['state']['output_strength']}"
    elif t == "comparator":
        kind = f".comparator .{n['params']['mode']}"
    elif t in ("torch", "repeater", "lamp"):
        kind = f".{t}"
    else:
        raise ValueError(f"unsupported {t}")
    ed = ", ".join(f"⟨{e['src']}, {e['ss']}, {'true' if e['side'] else 'false'}⟩" for e in n["inputs"])
    extra = ""
    if t == "repeater":
        if any(e["side"] for e in n["inputs"]):
            raise ValueError("locking repeater")
        extra += f", delay := {n['params']['delay']}"
    if t in ("repeater", "comparator") and n["params"].get("facing_diode"):
        extra += ", fdiode := true"
    if t == "comparator" and n["params"].get("far_input") is not None:
        raise ValueError("comparator far_input")
    tag = f"{t}{' ' + n['name'] if n.get('name') else ''} @{tuple(n['pos'][0])}"
    return f"{{ id := {n['id']}, kind := {kind}, inputs := [{ed}]{extra} }}", tag


def fwd_lean(t):
    return "[" + ", ".join(f"({s}, [{', '.join(map(str, cs))}])" for s, cs in sorted(t)) + "]"


def header(name, g, vt, suffix=""):
    nodes = [n for n in g["nodes"] if n["type"] != "wire"]
    nodes.sort(key=lambda n: n["id"])
    pos = {n["id"]: k for k, n in enumerate(nodes)}
    lamp = {n["name"]: n["id"] for n in nodes if n["type"] == "lamp"}
    outs = [pos[lamp[o]] for o in g["outputs"]]
    init = [(n["id"], (15 if n["state"]["powered"] else 0) if n["type"] == "lamp" else n["state"]["output_strength"])
            for n in nodes]
    L = ["import Redstone", "open Redstone Redstone.Exact Redstone.Seq", "",
         "set_option maxRecDepth 100000", "set_option maxHeartbeats 40000000", "",
         f"namespace GeneratedSeq.{name}{suffix}", "",
         f"/-- Non-wire nodes of the redpiler graph of seq/{name}.rsl, ids ascending (engine order).",
         "The graph has feedback loops; the exact model does not need a topological order. -/",
         "def nodesE : List Node := ["]
    for k, n in enumerate(nodes):
        lit, tag = lean_node(n, g["inputs"])
        L.append(f"    {lit}{',' if k + 1 < len(nodes) else ''}  -- {tag}")
    L += ["  ]", "",
          f"/-- Inputs {g['inputs']} (bit k = input k), lamps {g['outputs']} at these node positions. -/",
          f"def outs : List Nat := {outs}", "",
          "/-- Strength of every node in the world `rsv` builds (settled, all levers off). -/",
          f"def init : List (Nat × Nat) := {[list(p) for p in init]}".replace("[[", "[(").replace("]]", ")]")
          .replace("], [", "), ("), ""]
    if vt:
        L += ["/-- vanilla-port's update order (tools/tick_vanilla.py over the logged seq campaign). -/",
              f"def fwUp : Fwd := {fwd_lean(vt['up'])}", f"def fwDn : Fwd := {fwd_lean(vt['dn'])}", ""]
    return "\n".join(L) + "\n"


def probe(name, g, vt, machines):
    """For every representative of redpiler's tables (distinct `canonX`, lean/Redstone/TickExactOrder.lean)
    and for vanilla's order: the smallest T whose invariant check passes, |R|, and a shortest input
    sequence that fails at T - 1. Also the index of a table with each representative."""
    ms = ", ".join(f"(\"{m}\", Specs.{m})" for m in machines)
    van = "[(\"vanilla\", compile nodesE fwUp fwDn)]" if vt else "[]"
    src = header(name, g, vt, "_probe") + f"""
def probeAll : IO Unit := do
  let tbs := rpTables nodesE
  let reps := canonReps nodesE
  IO.println s!"TABLES {{tbs.length}} REPS {{reps.length}}"
  let tagged := reps.zipIdx.map fun (X, r) =>
    (toString r, X, (tbs.findIdx fun fw => canonX (compile nodesE fw fw) == X))
  for (tag, X, k) in tagged ++ ({van}.map fun (t, X) => (t, X, 0)) do
    for (mn, M) in [{ms}] do
      let s0 := startOf X init
      let mut found : Option (Nat × Nat) := none
      for T in [1:41] do
        if found.isNone then
          let R := exploreM X T M s0 60 [(s0, M.init)]
          if invCheck X s0 outs T M R then found := some (T, R.length)
      match found with
      | some (T, n) =>
        IO.println s!"OK {{tag}} {{mn}} {{T}} {{n}} {{k}}"
        match findBad X outs (T - 1) M s0 16 [(s0, M.init, [])] [(s0, M.init)] with
        | some vs => IO.println s!"BAD {{tag}} {{mn}} {{vs}}"
        | none => IO.println s!"NOBAD {{tag}} {{mn}}"
      | none => IO.println s!"FAIL {{tag}} {{mn}}"

#eval probeAll
end GeneratedSeq.{name}_probe
"""
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"_probe_{name}.lean")
    open(path, "w").write(src)
    r = run(["lake", "env", "lean", os.path.relpath(path, LEAN)], cwd=LEAN, timeout=7200)
    os.remove(path)
    out = r.stdout + r.stderr
    if "error" in out:
        raise RuntimeError(out[-2000:])
    res = {"tables": None, "reps": None, "ok": {}, "bad": {}, "fail": []}
    for line in out.splitlines():
        f = line.split(maxsplit=3)
        if not f:
            continue
        if f[0] == "TABLES":
            res["tables"], res["reps"] = int(f[1]), int(line.split()[3])
        elif f[0] == "OK":
            T, n, k = map(int, f[3].split())
            res["ok"].setdefault(f[2], {})[f[1]] = {"T": T, "R": n, "table": k}
        elif f[0] == "BAD":
            res["bad"].setdefault(f[2], {})[f[1]] = json.loads(f[3])
        elif f[0] == "FAIL":
            res["fail"].append((f[1], f[2]))
    return res


def certificate(name, g, vt, machines, pr, kernel=False):
    suffix = "__kernel" if kernel else ""
    L = [f"-- generated by tools/lean_seq.py from seq/{name}.rsl -- do not edit", header(name, g, vt, suffix)]
    dec = "decide +kernel" if kernel else "native_decide"
    for m in machines:
        oks = pr["ok"][m]
        rp = [k for k in oks if k != "vanilla"]
        T = max(oks[k]["T"] for k in rp)
        R = max(oks[k]["R"] for k in rp)
        L.append(f"""/-- `{m}` under the settle assumption {T} rt, for every forward order redpiler can pick
({pr['tables']} tables, {pr['reps']} distinct up to commuting link steps: `canonReps`). For each
representative the reachable (circuit, machine) pairs ({R} or fewer) form an inductive invariant
(`Redstone.Seq.implements_all_tables`). -/
theorem {m}_impl : ∀ fw ∈ rpTables nodesE,
    Implements (compile nodesE fw fw) (startOf (compile nodesE fw fw) init) outs {T} Specs.{m} :=
  implements_all_tables nodesE init outs {T} Specs.{m} 60 (by {dec}) (by {dec})
""")
        tk = max(rp, key=lambda k: oks[k]["T"])
        bad = pr["bad"].get(m, {}).get(tk)
        k = oks[tk]["table"]
        if bad is not None:
            L.append(f"""/-- {T - 1} rt are not enough (redpiler table {k}, inputs {bad}). -/
theorem {m}_tight : ¬ Implements (compile nodesE ((rpTables nodesE).getD {k} []) ((rpTables nodesE).getD {k} []))
    (startOf (compile nodesE ((rpTables nodesE).getD {k} []) ((rpTables nodesE).getD {k} [])) init) outs {T - 1} Specs.{m} :=
  fun h => absurd (h {bad} (by decide)) (by {dec})
""")
        if vt and "vanilla" in oks:
            Tv = oks["vanilla"]["T"]
            L.append(f"""/-- `{m}` with vanilla-port's update order, settle assumption {Tv} rt. -/
theorem vanilla_{m}_impl : Implements (compile nodesE fwUp fwDn) (startOf (compile nodesE fwUp fwDn) init) outs {Tv} Specs.{m} :=
  implements_of_inv (R := exploreM (compile nodesE fwUp fwDn) {Tv} Specs.{m} (startOf (compile nodesE fwUp fwDn) init) 60
    [(startOf (compile nodesE fwUp fwDn) init, Specs.{m}.init)]) (by {dec})
""")
    L.append(f"end GeneratedSeq.{name}{suffix}\n")
    return "\n".join(L)


def cmd_prove(a):
    vts = json.load(open(VT)) if os.path.exists(VT) else {}
    report = json.load(open(a.json)) if a.json and os.path.exists(a.json) else {}
    for lay in a.layouts:
        rel = os.path.relpath(os.path.abspath(lay), ROOT)
        name = os.path.splitext(os.path.basename(lay))[0]
        machines = [m[0] for m in MACHINES[rel][1]]
        g = graph(rel)
        vt = vts.get(rel)
        t0 = time.perf_counter()
        pr = probe(name, g, vt, machines)
        tp = round(time.perf_counter() - t0, 1)
        if pr["fail"]:
            print(f"{rel}: no T ≤ 40 works for {pr['fail']}")
            report[rel] = {"probe": pr, "proved": False}
            continue
        path = os.path.join(OUT, f"{name}{'__kernel' if a.kernel else ''}.lean")
        open(path, "w").write(certificate(name, g, vt, machines, pr, a.kernel))
        t0 = time.perf_counter()
        r = run(["lake", "env", "lean", os.path.relpath(path, LEAN)], cwd=LEAN, timeout=7200)
        secs = round(time.perf_counter() - t0, 1)
        out = r.stdout + r.stderr + ("" if r.returncode == 0 else f"\nerror: lean exited with {r.returncode}")
        ok = "error" not in out
        report[rel + ("__kernel" if a.kernel else "")] = {"layout": rel, "tables": pr["tables"], "representatives": pr["reps"],
                       "route": "kernel" if a.kernel else "native_decide",
                       "machines": pr["ok"], "tight_witness": pr["bad"],
                       "nodes": sum(1 for n in g["nodes"] if n["type"] != "wire"), "probe_s": tp,
                       "check_s": secs, "proved": ok, **({} if ok else {"error": out[-1500:]})}
        print(f"{rel}: tables {pr['tables']} ({pr['reps']} distinct); " + "; ".join(
            f"{m}: T {max(v['T'] for k, v in pr['ok'][m].items() if k != 'vanilla')}"
            f" (vanilla {pr['ok'][m].get('vanilla', {}).get('T')}), |R| ≤ {max(v['R'] for v in pr['ok'][m].values())}"
            for m in machines) + f"; {'PROVED' if ok else 'FAILED'} in {secs} s (probe {tp} s)", flush=True)
        if not ok:
            print(out[-1500:])
        if a.json:
            json.dump(report, open(a.json, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cases")
    c.add_argument("--n", type=int, default=200)
    c.add_argument("--seed", type=int, default=1)
    c.add_argument("--out", default=os.path.join(ROOT, "results", "tick", "seq", "cases.jsonl"))
    s = sub.add_parser("spec")
    s.add_argument("--cases", default=os.path.join(ROOT, "results", "tick", "seq", "cases.jsonl"))
    s.add_argument("--json")
    p = sub.add_parser("prove")
    p.add_argument("layouts", nargs="+")
    p.add_argument("--json")
    p.add_argument("--kernel", action="store_true", help="decide +kernel instead of native_decide")
    a = ap.parse_args()
    {"cases": cmd_cases, "spec": cmd_spec, "prove": cmd_prove}[a.cmd](a)


if __name__ == "__main__":
    main()
