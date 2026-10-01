#!/usr/bin/env python3
"""Tables for results/thirdparty/: results/thirdparty/summary.json (tools/run_thirdparty.py) and our
own layouts (results/bench.json) -> results/thirdparty/table.md and results/thirdparty/table.json."""
import base64
import collections
import gzip
import json
import os
import re
import statistics
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results", "thirdparty")


def _nbt(data):
    """Minimal NBT reader (reporting only; rsv/src/import.rs is what the funnel uses)."""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    pos = [0]

    def u(fmt):
        v = struct.unpack_from(">" + fmt, data, pos[0])[0]
        pos[0] += struct.calcsize(fmt)
        return v

    def s():
        n = u("H")
        pos[0] += n
        return data[pos[0] - n:pos[0]].decode("utf-8", "replace")

    def p(t):
        if t in (1, 2, 3, 4, 5, 6):
            return u("bhiqfd"[t - 1])
        if t == 7:
            n = u("i")
            pos[0] += n
            return None
        if t == 8:
            return s()
        if t == 9:
            et, n = u("b"), u("i")
            return [p(et) for _ in range(n)]
        if t == 10:
            d = {}
            while (tt := u("b")) != 0:
                k = s()
                d[k] = p(tt)
            return d
        if t in (11, 12):
            n = u("i")
            return [u("i" if t == 11 else "q") for _ in range(n)]
        raise ValueError(t)
    t = u("b")
    s()
    return p(t)


def source_blocks(rsi_path):
    """Non-air blocks of the embedded structure + test bench, by block name (for layouts rsv cannot
    build: not settling, unbuildable, outside the subset)."""
    m = json.load(open(rsi_path))
    root = _nbt(base64.b64decode(m["data_base64"]))
    cnt = collections.Counter()
    if "Regions" in root:
        for reg in root["Regions"].values():
            pal = [e["Name"] for e in reg["BlockStatePalette"]]
            sx, sy, sz = (abs(reg["Size"][k]) for k in "xyz")
            bits = max(2, (len(pal) - 1).bit_length())
            longs = [v & (2 ** 64 - 1) for v in reg["BlockStates"]]
            for i in range(sx * sy * sz):
                b = i * bits
                v = longs[b >> 6] >> (b & 63)
                if (b & 63) + bits > 64:
                    v |= longs[(b >> 6) + 1] << (64 - (b & 63))
                cnt[pal[v & ((1 << bits) - 1)]] += 1
    else:
        pal = root.get("palette") or root["palettes"][0]
        for b in root["blocks"]:
            cnt[pal[b["state"]]["Name"]] += 1
    for a in m.get("add_blocks", []):
        cnt[a[3].split("[")[0]] += 1
    for air in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air"):
        cnt.pop(air, None)
    return sum(cnt.values()), dict(cnt)


RERUNS = {}  # entry -> (max_ticks, row) from summary_maxticks<T>.json
LEANLONG = {}  # entry -> row from summary_leanlong.json (tools/run_thirdparty.py --lean-long; "max_ticks" added when merged)


def verdict_cell(r):
    if r["verdict"] == "ACCEPT":
        return "ACCEPT"
    if r["first_fail"] in ("cosim_redstone", "cosim_redpiler") and "not settled" in r["reason"]:
        t, rr = RERUNS.get(r["entry"], (None, None))
        tail = f"; {rr['verdict']} with --max-ticks {t}" if rr else ""
        return f"REJECT (not settled within --max-ticks 200 on {r['first_fail'][6:]}{tail})"
    why = {"outside subset": "outside subset", "oscillates (all inputs off)": "oscillates",
           "feedback loop (sequential)": "feedback loop", "unbuildable/bad import": "unbuildable"}.get(r["subset"])
    if why:
        return f"REJECT ({why})"
    if r["first_fail"] == "lean" and r.get("counterexample") is None:
        # the SAT proof and the LRAT certificate passed; only the Lean re-proof did not finish
        lim = "resource limit" if ("maximum number of steps" in r["reason"] or "timeout" in r["reason"]) else "not proved"
        ll = LEANLONG.get(r["entry"])
        tail = ""
        if ll:
            tk = f", --max-ticks {ll['max_ticks']}" if ll.get("max_ticks") else ""
            tail = f"; {ll['verdict']} with Lean limits lifted{tk}"
        return f"REJECT (Lean: {lim}; SAT and LRAT pass{tail})"
    cex = r.get("counterexample")
    if cex is not None:
        on = ",".join(k for k, v in cex.items() if v) or "all 0"
        return f"REJECT (cex {on})"
    return f"REJECT ({r['first_fail']})"


def cert_cell(r):
    c = r.get("cert")
    if not c or not c.get("lrat_bytes"):
        return "-"
    return f"{c['lrat_bytes']:,} B LRAT; CNF {c['cnf']['vars']}v/{c['cnf']['clauses']}c"




def blocks_of(r):
    """(blocks, source) -- from the funnel's metrics, else counted in the embedded structure."""
    if r.get("blocks") is not None:
        return r["blocks"], "rsv"
    path = os.path.join(ROOT, "circuits_thirdparty", r["entry"].replace("__", os.sep), "layout.rsi")
    try:
        return source_blocks(path)[0], "file"
    except (OSError, KeyError, ValueError):
        return None, None


def main():
    rows = json.load(open(os.path.join(OUT, "summary.json")))
    bench = json.load(open(os.path.join(ROOT, "results", "bench.json")))
    tool_runs = json.load(open(os.path.join(OUT, "tool_runs.json")))
    for f in sorted(os.listdir(OUT)):
        m = re.fullmatch(r"summary_maxticks(\d+)\.json", f)   # the archived 7-stage reruns have a suffix and are skipped
        if m:
            for rr in json.load(open(os.path.join(OUT, f))):
                RERUNS[rr["entry"]] = (int(m.group(1)), rr)
    ll = os.path.join(OUT, "summary_leanlong.json")
    if os.path.exists(ll):
        LEANLONG.update({rr["entry"]: rr for rr in json.load(open(ll))})
    ours = {}
    for b in bench:
        if b["verdict"] == "ACCEPT":
            ours.setdefault(b["circuit"], []).append((b["blocks"], b["layout"]))
    best = {c: min(v) for c, v in ours.items()}
    L = ["# Third-party layouts through the funnel (generated by tools/thirdparty_report.py)", "",
         "Blocks: every non-air block of the imported world, test-bench blocks included; `*` = counted in the",
         "structure file because rsv cannot build the world. Ours: best ACCEPTed layout in results/bench.json",
         "(levers, lamps and floor included). Verdict: tools/verify.py (ACCEPT = SAT proof + checked LRAT",
         "certificate + co-simulation on both MCHPRS backends).", ""]
    comp = [r for r in rows if r["kind"] in ("compiled", "compiled-final")]
    cands = collections.defaultdict(list)
    for r in rows:
        if r["kind"] == "compiled-candidate":
            cands[r["entry"].rsplit("__cand_", 1)[0]].append(r)
    L += ["## A. Our specs compiled by the tools", "",
          "| tool | circuit | blocks | in subset? | verdict | certificate (LRAT, CNF) | ours | ratio | RC candidates ACCEPT |",
          "|---|---|---|---|---|---|---|---|---|"]
    table = []
    done = set()
    for r in sorted(comp, key=lambda r: (r["tool"], r["spec"])):
        circ = r["spec"].split("/")[1] if r["spec"].startswith("circuits/") else r["top"]
        done.add((r["tool"], circ))
        ob = best.get(circ)
        cs = cands.get(r["entry"].rsplit("__final", 1)[0], [])
        cc = f"{sum(c['verdict'] == 'ACCEPT' for c in cs)}/{len(cs)}" if cs else "-"
        nb, src = blocks_of(r)
        ratio = f"{nb / ob[0]:.1f}x" if (ob and nb) else "-"
        sub = "yes" if r["subset"] == "in subset" else r["subset"]
        L.append(f"| {r['tool']} | {circ} | {nb if nb is not None else '-'}{'*' if src == 'file' else ''} | {sub} | "
                 f"{verdict_cell(r)} | {cert_cell(r)} | {ob[0] if ob else '-'} | {ratio} | {cc} |")
        table.append({"tool": r["tool"], "circuit": circ, "entry": r["entry"], "blocks": nb, "blocks_from": src,
                      "subset": r["subset"], "verdict": r["verdict"], "cell": verdict_cell(r), "cert": r.get("cert"),
                      "ours_best": ob, "candidates": cc, "reason": r["reason"]})
    failed = collections.defaultdict(list)
    for t in tool_runs:
        if t["status"] != "layout" and (t["tool"], t["circuit"]) not in done:
            failed[(t["tool"], t["circuit"])].append(t)
    for (tool, circ), ts in sorted(failed.items()):
        why = "; ".join(f"{t['command'].split('(')[-1].rstrip(')') if '(' in t['command'] else t['command']}: "
                        f"{t['status']}" for t in ts)
        L.append(f"| {tool} | {circ} | - | - | no layout ({why}) | - | {best.get(circ, ['-'])[0]} | - | - |")
        table.append({"tool": tool, "circuit": circ, "verdict": "NO LAYOUT", "cell": why})
    groups = collections.defaultdict(list)
    for r in rows:
        if r["kind"].startswith("shipped"):
            groups[r["entry"].split("__tile_")[0]].append(r)
    L += ["", "## B. The tools' own shipped/generated test outputs", "",
          "| file | kind | layouts | ACCEPT | REJECT (reasons) | blocks (min / median) | ours | spec |",
          "|---|---|---|---|---|---|---|---|"]
    for g, rs in sorted(groups.items()):
        acc = sum(r["verdict"] == "ACCEPT" for r in rs)
        rej = collections.Counter(verdict_cell(r) for r in rs if r["verdict"] != "ACCEPT")
        bl = [b for b in (blocks_of(r)[0] for r in rs) if b]
        circ = rs[0]["spec"].split("/")[1] if rs[0]["spec"].startswith("circuits/") else "-"
        L.append(f"| {g} | {rs[0]['kind']} | {len(rs)} | {acc} | {', '.join(f'{k} x{v}' for k, v in rej.items()) or '-'} | "
                 f"{min(bl) if bl else '-'} / {statistics.median(bl) if bl else '-'} | {best.get(circ, ['-'])[0]} | "
                 f"{rs[0]['spec']} |")
    diag = [r for r in rows if r["kind"] == "diagnostic"]
    if diag:
        L += ["", "## C. Diagnostic variants (not tool output; they locate the cause of a REJECT)", "",
              "| variant | verdict | blocks |", "|---|---|---|"]
        for r in sorted(diag, key=lambda r: r["entry"]):
            L.append(f"| {r['entry']} | {verdict_cell(r)} | {blocks_of(r)[0]} |")
    if cands:
        L += ["", "## D. Redstone-Compiler: every retained local-placement candidate", "",
              "| compile | candidate | verdict | blocks |", "|---|---|---|---|"]
        for k, cs in sorted(cands.items()):
            for c in sorted(cs, key=lambda c: c["entry"]):
                nb, src = blocks_of(c)
                L.append(f"| {k} | {c['entry'].rsplit('__', 1)[1]} | {verdict_cell(c)} | {nb}{'*' if src == 'file' else ''} |")
    open(os.path.join(OUT, "table.md"), "w").write("\n".join(L) + "\n")
    json.dump(table, open(os.path.join(OUT, "table.json"), "w"), indent=1)
    print("\n".join(L[:70]))


if __name__ == "__main__":
    main()
