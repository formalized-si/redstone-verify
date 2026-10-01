#!/usr/bin/env python3
"""Read the vanilla probe file of tools/mc_thirdparty.py and compare it with the spec (Icarus) and with
the MCHPRS vanilla-port engine on a buildable sibling layout.

  mc_thirdparty_check.py DIR      (DIR has manifest.json and probe.txt)
  -> DIR/summary.json and DIR/summary.md
"""
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from verify import simulate  # noqa: E402


def name_of(state):
    return state.split("[")[0].split(":")[-1]


def value(state):
    """1/0 for lit lamp/torch, powered repeater, wire with power > 0; None for air or unreadable."""
    if state is None or name_of(state) == "air":
        return None
    for key in ("lit", "powered"):
        m = re.search(rf"\b{key}=(true|false)", state)
        if m:
            return int(m.group(1) == "true")
    m = re.search(r"\bpower=(\d+)", state)
    return int(int(m.group(1)) > 0) if m else None


d = sys.argv[1]
manifest = json.load(open(os.path.join(d, "manifest.json")))
blk0, blk1, blk2, vec, snap = {}, {}, {}, {}, {}
osc = {"osc": {}, "osc2": {}}
for line in open(os.path.join(d, "probe.txt")):
    if line.startswith("#") or "\t" not in line:
        continue
    label, state = line.rstrip("\n").split("\t")
    state = re.sub(r"^Block\{([^}]*)\}", r"\1", state)
    parts = label.split("|")
    kind, lay = parts[0], parts[1]
    if kind in ("blk0", "blk1", "blk2"):
        {"blk0": blk0, "blk1": blk1, "blk2": blk2}[kind].setdefault(lay, {})[parts[2]] = state
    elif kind == "snap":
        snap.setdefault(lay, {}).setdefault(int(parts[2]), {})[parts[3]] = state
    elif kind in osc:
        osc[kind].setdefault(lay, {}).setdefault(parts[3], {})[int(parts[2])] = state
    elif kind == "vec":
        runs = vec.setdefault(lay, [])
        if int(parts[4]) == 0 and parts[3] in (runs[-1][1] if runs else {}) or not runs:
            runs.append((int(parts[2]), {}))
        runs[-1][1].setdefault(parts[3], {})[int(parts[4])] = state

traces = {"ring": {}, "free": {}}
for kind in traces:
    tfile = os.path.join(d, kind, "probe.txt")
    if os.path.exists(tfile):
        for line in open(tfile):
            if line.startswith(kind + "|") and "\t" in line:
                label, state = line.rstrip("\n").split("\t")
                _, lay, t, pos = label.split("|")
                traces[kind].setdefault(lay, {}).setdefault(pos, {})[int(t)] = re.sub(r"^Block\{([^}]*)\}", r"\1", state)


def rle(vals):
    out, i = [], 0
    while i < len(vals):
        j = i
        while j < len(vals) and vals[j] == vals[i]:
            j += 1
        out.append(f"{vals[i]}x{j - i}")
        i = j
    return " ".join(out)


rows = []
for m in manifest:
    lay = m["layout"]
    r = {"layout": lay, "tool": m["tool"], "structure_blocks": m["structure_blocks"], "placed_blocks": m["placed_blocks"]}
    # 1. blocks that vanilla removed or replaced
    gone0, gone1, gone2, renamed = [], [], [], []
    for p, st in m["components"]:
        key = "%d,%d,%d" % tuple(p)
        s0, s1, s2 = (t.get(lay, {}).get(key) for t in (blk0, blk1, blk2))
        if s0 is None:
            r.setdefault("unprobed", []).append(key)
        elif name_of(s0) == "air" and name_of(st) != "air":
            gone0.append({"pos": p, "file": st, "vanilla": s0})
        elif s1 is not None and name_of(s1) == "air":
            gone1.append({"pos": p, "file": st, "vanilla": s1})
        elif s2 is not None and name_of(s2) == "air":
            gone2.append({"pos": p, "file": st, "vanilla": s2})
        elif any(t is not None and name_of(t) != name_of(st) for t in (s1, s2)):
            renamed.append({"pos": p, "file": st, "vanilla": s2 or s1})
    r["removed_after_last_vector"] = gone2
    r["removed_at_placement"] = gone0
    r["removed_within_40_ticks"] = gone1
    r["replaced"] = renamed
    # 2. outputs per vector, in the order the levers were driven (vector 0 occurs twice)
    runs = vec.get(lay, [])
    r["vectors_probed"] = len(runs)
    r["missing_vectors"] = m["vectors"][len(runs):]
    with tempfile.TemporaryDirectory() as w:
        spec = os.path.join(ROOT, m["spec"])
        tab = simulate([spec], m["top"], m["inputs"], m["outputs"], w, sorted({v for v, _ in runs})) if runs else {}
    settled, vs_spec, vs_engine, table = True, [], [], []
    for k, (v, outs) in enumerate(runs):
        vals = {o: [value(samples[i]) for i in sorted(samples)] for o, samples in outs.items()}
        row = {"step": k, "vector": v, "vanilla": vals, "spec": tab.get(v), "engine": (m["engine"] or {}).get(str(v))}
        if not m["oscillation_sampled"] and any(len(set(x)) > 1 or None in x for x in vals.values()):
            settled = False
        first = {o: x[0] for o, x in vals.items()}
        row["differs_spec"] = any(first[o] != tab[v][o] for o in first) if tab else None
        row["differs_engine"] = (any(first[o] != row["engine"][o] for o in first) if row["engine"] else None)
        row["output_changes_within_window"] = any(len(set(x)) > 1 for x in vals.values())
        if row["differs_spec"]:
            vs_spec.append([k, v])
        if row["differs_engine"]:
            vs_engine.append([k, v])
        table.append(row)
    r["outputs_stable_over_40_ticks"] = settled
    r["vanilla_vs_spec_differ"] = vs_spec
    r["vanilla_vs_engine_differ"] = vs_engine
    r["engine_variant"] = m["engine_variant"]
    r["table"] = table
    # 3. oscillation
    if m["oscillation_sampled"]:
        for kind in ("osc", "osc2"):
            cells = {}
            for key, series in osc[kind].get(lay, {}).items():
                vals = [value(series[i]) for i in sorted(series)]
                fine, coarse = vals[:60], vals[60:]
                cells[key] = {"kind": name_of(series[min(series)]),
                              "fine_60_ticks": "".join("-" if x is None else str(x) for x in fine),
                              "coarse_600_ticks_every_10": "".join("-" if x is None else str(x) for x in coarse),
                              "toggles_fine": sum(a != b for a, b in zip(fine, fine[1:])),
                              "toggles_coarse": sum(a != b for a, b in zip(coarse, coarse[1:]))}
            if cells:
                r[{"osc": "oscillation_cold", "osc2": "oscillation_after_levers"}[kind]] = cells
        if snap.get(lay):
            r["snapshots"] = {str(k): {pos: [name_of(st), value(st)] for pos, st in cells.items()}
                              for k, cells in sorted(snap[lay].items())}
        for kind, key in (("ring", "ring_from_placement"), ("free", "free_running")):
            if traces[kind].get(lay):
                cells = {}
                for pos, series in traces[kind][lay].items():
                    vals = [value(series[i]) for i in sorted(series)]
                    ch = [i + 1 for i, (x, y) in enumerate(zip(vals, vals[1:])) if x != y]
                    cells[pos] = {"kind": name_of(series[min(series)]), "samples": len(vals), "changes": len(ch),
                                  "first_change": ch[0] if ch else None, "last_change": ch[-1] if ch else None,
                                  "runs": rle(vals)}
                r[key] = cells
        r["osc_reference_engine"] = [(c["pos"], c["type"]) for c in (m["osc_ref"] or {}).get("oscillating", [])]
    rows.append(r)

json.dump(rows, open(os.path.join(d, "summary.json"), "w"), indent=1)
md = ["# Vanilla oracle for the F1/F3 layouts (tools/mc_thirdparty.py, tools/mc_thirdparty_check.py)\n"]
for r in rows:
    md.append(f"## {r['layout']}\n")
    md.append(f"- blocks: {r['structure_blocks']} in the file, {r['placed_blocks']} placed (with test bench); "
              f"vectors probed {r['vectors_probed']}, missing {r['missing_vectors']}")
    md.append(f"- removed by vanilla at placement: {len(r['removed_at_placement'])}, within 40 ticks: "
              f"{len(r['removed_within_40_ticks'])}, after the last vector: {len(r['removed_after_last_vector'])}, replaced: {len(r['replaced'])}")
    for g in r["removed_at_placement"] + r["removed_within_40_ticks"] + r["removed_after_last_vector"]:
        md.append(f"  - {g['pos']} {g['file']} -> {g['vanilla']}")
    md.append(f"- outputs stable over 40 more ticks: {r['outputs_stable_over_40_ticks']}")
    md.append(f"- vanilla vs spec differ at vectors {r['vanilla_vs_spec_differ']}; vs engine ({r['engine_variant']}) "
              f"at {r['vanilla_vs_engine_differ']}")
    if r.get("snapshots"):
        steps = sorted(r["snapshots"], key=int)
        cells = list(r["snapshots"][steps[0]])
        md.append("- state after each vector step (1 = lit torch or powered wire), in step order "
                  f"{[t['vector'] for t in r['table']]}:")
        for c in cells:
            kind = r["snapshots"][steps[0]][c][0].replace("redstone_", "")
            md.append(f"  - {c} {kind}: " + " ".join(str(r["snapshots"][k][c][1]) for k in steps))
    for key, what in (("ring_from_placement", "per-tick trace from placement (1 sample per game tick)"),
                      ("free_running", "real-time trace, unfrozen server (1 sample per ~10 game ticks)")):
        cells = r.get(key)
        if cells:
            md.append(f"- {what}, {max(c['samples'] for c in cells.values())} samples, run-length coded value x samples:")
            for c, v in cells.items():
                if v["changes"] or v["kind"] == "redstone_torch":
                    md.append(f"  - {c} {v['kind'].replace('redstone_', '')}: {v['changes']} changes, first at sample "
                              f"{v['first_change']}, last at {v['last_change']}: `{v['runs']}`")
    for key in ("oscillation_cold", "oscillation_after_levers"):
        cells = r.get(key) or {}
        if cells:
            act = sum(1 for v in cells.values() if v["toggles_fine"] or v["toggles_coarse"])
            md.append(f"- {key}: {act} of {len(cells)} sampled cells change value")
            for c, v in cells.items():
                if v["toggles_fine"] or v["toggles_coarse"]:
                    md.append(f"  - {c} {v['kind']}: fine `{v['fine_60_ticks']}` coarse `{v['coarse_600_ticks_every_10']}`")
    md.append("")
open(os.path.join(d, "summary.md"), "w").write("\n".join(md) + "\n")
for r in rows:
    print(f"{r['layout']:<70} removed {len(r['removed_at_placement'])}+{len(r['removed_within_40_ticks'])}+{len(r['removed_after_last_vector'])}  "
          f"vs spec {r['vanilla_vs_spec_differ']}  vs engine {r['vanilla_vs_engine_differ']}  "
          f"stable {r['outputs_stable_over_40_ticks']}"
          + "".join(f"  {k}: {sum(1 for v in r[k].values() if v['toggles_fine'] or v['toggles_coarse'])}/{len(r[k])} cells change"
                    for k in ("oscillation_cold", "oscillation_after_levers") if r.get(k)))
