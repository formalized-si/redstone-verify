#!/usr/bin/env python3
"""Why does the vanilla-port backend disagree with the exact model (= redpiler)?

  tick_vanilla.py --dump DIR [--json results/tick/exact/vanilla.json]

Input: every run's engine data as written by `tools/tick_exact.py --dump DIR` (both traces,
the vanilla tick log of `rsv trace --log`, the redpiler forward table).

1. **Update order.** The vanilla-port engine updates the neighbours of a changed block in a
   spatial order (block updates, wire propagation), not in redpiler's id/type order. In the
   vanilla log, every event of a node `s` (lever use, fired tick) lists the ticks it scheduled,
   in order; the consumers of `s` among them give constraints "a is updated before b". The
   constraints (pairs that land in the same queue, lamps left out) are pooled over *all* runs
   of a layout (41 benchmark layouts: 4 campaigns, about 60–150 runs each; a random layout has
   one run), separately for a rising and a falling output of `s` (one order per source is
   contradicted by the logs, one per source and direction is not). A topological order of the
   constraints (ties: consumer id) gives a vanilla forward table per direction
   (`TickExact.compile ns fwUp fwDn`), and every run is re-evaluated with it by the Lean
   evaluator.
2. **Residual runs** are checked against the known vanilla-only effect: a lamp that is lit
   with its input off schedules its turn-off on *every* block update it receives, without a
   pending check, and vanilla-port also updates blocks that are not consumers (the 2-block
   neighbourhood of a changed wire, the block in front of a comparator even when its output
   did not change). An extra turn-off entry of that kind can make the lamp go off 1 rt early.
   A residual run is put in this class when the first difference is such a lamp (model lit,
   vanilla off) and the entry that turned it off in vanilla was scheduled by a node that is
   not one of the lamp's inputs, or by an input at a moment the model has no such entry.
"""
import argparse
import collections
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import tick_exact as tx  # noqa: E402


def consumers(nodes):
    c = collections.defaultdict(list)
    for n in nodes:
        for e in n["inputs"]:
            c[e[0]].append(n["id"])
    return c


def event_src(e):
    return e.get("use", e.get("fire"))


def constraints(case, before):
    """Add the (src, rising) -> {(a, b)} precedences of one run's vanilla log to `before`.
    Only pairs that land in the same queue (same delay and priority) constrain the order, and
    lamps are left out: their entries only ever affect the lamp itself (and vanilla schedules
    them on every update, see 2.)."""
    cons = consumers(case["nodes"])
    pos = {i: k for k, i in enumerate(case["ids"])}
    lamps = {n["id"] for n in case["nodes"] if n["kind"] == "lamp"}
    snaps = case["redstone"]
    for k, ev in enumerate(case["vanilla_events"]):
        for e in ev:
            src = event_src(e)
            if not isinstance(src, int) or src not in pos:
                continue
            up = snaps[k][pos[src]] > (snaps[k - 1][pos[src]] if k else 0)
            seen = []
            for sid, d, p in e["sched"]:
                if isinstance(sid, int) and sid in cons[src] and sid not in lamps and sid not in [x[0] for x in seen]:
                    seen.append((sid, d, p))
            for i, (a, da, pa) in enumerate(seen):
                for b, db, pb in seen[i + 1:]:
                    if (da, pa) == (db, pb):
                        before[(src, up)].add((a, b))


def tables(case, before):
    """Vanilla forward tables (rising, falling) from pooled precedences, or None on a cycle.
    Pairs the logs do not constrain are put in id order (deterministic)."""
    cons = consumers(case["nodes"])
    out = {True: [], False: []}
    for up in (True, False):
        for src, cs in cons.items():
            todo = sorted(set(cs))
            order = []
            while todo:
                free = [c for c in todo if not any((d, c) in before[(src, up)] for d in todo if d != c)]
                if not free:
                    return None
                order.append(free[0])
                todo.remove(free[0])
            out[up].append([src, [c for c in order for _ in range(cs.count(c))]])
    return out


def lean_eval(cases):
    exe = os.path.join(tx.LEAN, ".lake", "build", "bin", "tickexact")
    cmd = [exe] if os.path.exists(exe) else ["lake", "env", "lean", "--run", "Tools/TickExactRun.lean"]
    res = []
    for k in range(0, len(cases), 300):
        chunk = cases[k:k + 300]
        payload = "\n".join(json.dumps({"nodes": c["nodes"], "fwd": c["fw_up"], "fwdDn": c["fw_dn"], "nIn": c["nIn"],
                                        "init": c["init"], "seq": c["seq"], "hold": 1, "log": True})
                            for c in chunk) + "\n"
        r = subprocess.run(cmd, input=payload, capture_output=True, text=True, cwd=tx.LEAN)
        outs = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
        if len(outs) != len(chunk):
            raise RuntimeError(r.stderr[-400:])
        for o in outs:
            if "error" in o:
                raise RuntimeError(o["error"])
        res += [(o["trace"], o["events"]) for o in outs]
    return res


def due_interval(k, delay):
    """Snapshot interval at which an entry scheduled in interval k with `delay` fires
    (even k: lever change before a tick; odd k: during a tick)."""
    return k + 2 * delay - 1 if k % 2 == 0 else k + 2 * delay


def lamp_early_off(case, model_ev, diff):
    """Is the first difference a lamp turned off early by an extra vanilla turn-off entry?"""
    k, p, mv, vv = diff
    node = case["nodes"][p]
    if node["kind"] != "lamp" or not (mv and not vv):
        return None
    lamp = node["id"]
    inputs = {e[0] for e in node["inputs"]}
    # vanilla entries for the lamp that fire at interval k
    origins = []
    for j, ev in enumerate(case["vanilla_events"][:k + 1]):
        for e in ev:
            for sid, d, _ in e["sched"]:
                if sid == lamp and due_interval(j, d) == k:
                    origins.append((j, event_src(e)))
    model_has = []
    for j, ev in enumerate(model_ev[:k + 1]):
        for e in ev:
            for sid, d, _ in e["sched"]:
                if sid == lamp and due_interval(j, d) == k:
                    model_has.append((j, event_src(e)))
    if not origins or model_has:
        return {"class": "lamp, other", "vanilla_entries": origins, "model_entries": model_has}
    spurious = [o for o in origins if o[1] not in inputs]
    return {"class": "lamp turn-off entry from a non-input block update" if spurious else
            "lamp turn-off entry from an input update the model does not see",
            "vanilla_entries": origins, "lamp": lamp}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", required=True)
    ap.add_argument("--json")
    ap.add_argument("--tables", help="write the vanilla forward tables of the benchmark layouts (JSON)")
    a = ap.parse_args()
    groups = collections.defaultdict(list)
    names = tx.CAMPAIGNS + sorted(f[:-len(".all.jsonl")] for f in os.listdir(a.dump)
                                   if f.endswith(".all.jsonl") and f[:-len(".all.jsonl")] not in tx.CAMPAIGNS)
    for c in names:
        p = os.path.join(a.dump, f"{c}.all.jsonl")
        if not os.path.exists(p):
            continue
        for line in open(p):
            case = json.loads(line)
            r = case["row"]
            key = r["layout"] or f"{c}#{r['case']}"
            groups[key].append(case)
    runs = []
    inconsistent = []
    vtables = {}
    for key, cases in groups.items():
        before = collections.defaultdict(set)
        for c in cases:
            constraints(c, before)
        t = tables(cases[0], before)
        if t is None:
            inconsistent.append(key)
            continue
        for c in cases:
            c["fw_up"], c["fw_dn"] = t[True], t[False]
            c["group"] = key
            runs.append(c)
        if key.endswith(".rsl"):
            vtables[key] = {"up": t[True], "dn": t[False], "runs": len(cases),
                            "constraints": sum(len(v) for v in before.values())}
    evals = lean_eval(runs)
    per = collections.defaultdict(lambda: collections.Counter())
    residual = []
    for c, (tr, ev) in zip(runs, evals):
        camp = c["row"]["campaign"]
        was = c["row"]["exact/redstone"] is None
        d = tx.first_diff(tr, c["redstone"], c["types"], False)
        per[camp]["runs"] += 1
        per[camp]["exact (redpiler order) = vanilla"] += was
        per[camp]["exact (vanilla order) = vanilla"] += d is None
        if d is not None:
            cls = lamp_early_off(c, ev, d)
            name = cls["class"] if cls else "other"
            per[camp]["residual: " + name] += 1
            # does everything but the lamps agree for the whole run? (a lamp has no consumers)
            keep = [i for i, n in enumerate(c["nodes"]) if n["kind"] != "lamp"]
            nl = tx.first_diff([[m[i] for i in keep] for m in tr], [[v[i] for i in keep] for v in c["redstone"]],
                               [c["types"][i] for i in keep], False)
            per[camp]["residual with every non-lamp node equal"] += nl is None
            residual.append({"campaign": camp, "case": c["row"]["case"], "layout": c["group"], "first_diff": d,
                             "node_kind": c["nodes"][d[1]]["kind"], "non_lamp_nodes_agree": nl is None,
                             **(cls or {"class": "other"})})
    out = {"layouts": len(groups), "inconsistent_orders": inconsistent,
           "per_campaign": {k: dict(v) for k, v in per.items()},
           "residual_by_layout": dict(collections.Counter(r["layout"] for r in residual)),
           "residual": residual}
    print(json.dumps({k: v for k, v in out.items() if k != "residual"}, indent=1))
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)
    if a.tables:
        json.dump(vtables, open(a.tables, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
