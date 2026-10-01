#!/usr/bin/env python3
"""Run the funnel on every imported third-party layout (circuits_thirdparty/**/entry.json).

  run_thirdparty.py [--jobs N] [--max-ticks T] [--tag TAG] [--shard K/N] [--resume] [--summary-only] [--lean-long] [FILTER ...]
                                                    FILTER: substrings of the entry path

Each entry directory holds layout.rsi (tools/import_pack.py), io.json and entry.json
({"tool", "kind", "spec", "top", ...}). For every entry this runs tools/verify.py and `rsv stats`
and writes results/thirdparty/runs/<entry>.json; then results/thirdparty/summary.json (one row per
entry, all runs so far) and results/thirdparty/table.md. Nothing under circuits/ is touched, so
`make suite` is unaffected. WARNING: a plain run deletes and rewrites every runs/<entry>.json it runs; use --tag for a separate copy.
--shard K/N runs one of N size-balanced parts (several machines; copy the runs/ directories together, then --summary-only);
--resume skips finished entries; --lean-long lifts Lean's resource limits (see verify.py; combine with --tag leanlong and merge with
tools/merge_leanlong.py). --max-ticks T (verify.py's settle budget, default 200) writes to
runs_maxticks<T>/ and summary_maxticks<T>.json instead, so a rerun never replaces the default run.
"""
import argparse
import concurrent.futures as cf
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
OUT = os.path.join(ROOT, "results", "thirdparty")


def entry_id(d):
    return os.path.relpath(d, os.path.join(ROOT, "circuits_thirdparty")).replace(os.sep, "__")


def classify(rep, stats_err):
    st = rep.get("stages", {})
    first = next((k for k, v in st.items() if not v["ok"]), None)
    msg = st[first].get("msg", "") if first else ""
    if first == "extract":
        if "outside the subset" in msg:
            return "outside subset", msg
        if "does not settle" in msg:
            return "oscillates (all inputs off)", msg
        return "unbuildable/bad import", msg
    if first == "subset":
        return ("feedback loop (sequential)" if "SEQUENTIAL" in msg else "unsupported component"), msg
    if first == "ports":
        return "port mismatch", msg
    if first:
        return "in subset", msg
    return "in subset", ""


RUNS, SUMMARY, MAX_TICKS, LEAN_LONG = "runs", "summary.json", None, False


def run_one(d, keep_root):
    e = json.load(open(os.path.join(d, "entry.json")))
    eid = entry_id(d)
    lay = os.path.join(d, "layout.rsi")
    spec = os.path.join(ROOT, e["spec"])
    work = os.path.join(keep_root, eid)
    jp = os.path.join(OUT, RUNS, eid + ".json")
    if os.path.exists(jp):
        os.remove(jp)
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "verify.py"), lay, "--spec", spec, "--top", e["top"],
                        "--json", jp, "--keep", work] + (["--max-ticks", str(MAX_TICKS)] if MAX_TICKS else [])
                       + (["--lean-long"] if LEAN_LONG else []),
                       capture_output=True, text=True)
    dt = time.time() - t0
    rep = json.load(open(jp)) if os.path.exists(jp) else {"verdict": "ERROR", "stages": {},
                                                           "error": (r.stdout + r.stderr)[-500:]}
    s = subprocess.run([RSV, "stats", lay], capture_output=True, text=True)
    stats = json.loads(s.stdout) if s.returncode == 0 else None
    rep["import_stats"] = stats
    rep["entry"] = e
    rep["wall_s"] = round(dt, 2)
    json.dump(rep, open(jp, "w"), indent=1)
    shutil.rmtree(work, ignore_errors=True)
    return eid, rep


def row(eid, rep):
    e = rep["entry"]
    st = rep.get("stages", {})
    subset, why = classify(rep, None)
    cert = rep.get("certificate") or {}
    m = rep.get("metrics", {})
    stats = rep.get("import_stats") or {}
    prove = st.get("prove", {})
    cos = {b: st.get(f"cosim_{b}", {}) for b in ("redstone", "redpiler")}
    return {
        "entry": eid, "tool": e["tool"], "kind": e["kind"], "spec": e["spec"], "top": e["top"],
        "verdict": rep["verdict"], "subset": subset,
        "first_fail": next((k for k, v in st.items() if not v["ok"]), None), "reason": why[:300],
        "blocks": m.get("blocks", stats.get("blocks")), "by_type": m.get("by_type", stats.get("by_type")),
        "bbox": m.get("bbox", stats.get("bbox")), "components": m.get("components"),
        "critical_path_rt": m.get("critical_path_rt"), "max_settle_ticks": m.get("max_settle_ticks"),
        "glitches": m.get("glitches"),
        "counterexample": prove.get("counterexample"), "replay": prove.get("replay"),
        "cosim": {b: {"ok": c.get("ok"), "vectors": c.get("vectors"), "exhaustive": c.get("exhaustive"),
                      "spec_mismatches": c.get("spec_mismatches"), "mismatches": c.get("mismatches")}
                  for b, c in cos.items() if c},
        "cert": {"lrat_bytes": cert.get("lrat", {}).get("bytes"), "lemmas": cert.get("lrat", {}).get("lemmas"),
                 "cnf": cert.get("cnf"), "aig_ands": cert.get("aig", {}).get("ands")} if cert else None,
        "wire_shapes": (stats.get("import") or {}).get("wire_shapes"),
        "mapped_to_sandstone": (stats.get("import") or {}).get("mapped_to_sandstone"),
        "added_blocks": (stats.get("import") or {}).get("added_blocks"),
        "wall_s": rep.get("wall_s"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("filters", nargs="*")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--max-ticks", type=int, default=None)
    ap.add_argument("--shard", default=None, metavar="K/N", help="run only shard K of N (0-based; entries are split by layout size so the shards take about equally long)")
    ap.add_argument("--resume", action="store_true", help="skip entries that already have a run file without verdict ERROR")
    ap.add_argument("--summary-only", action="store_true", help="only rebuild the summary from the run files (use after merging shards)")
    ap.add_argument("--lean-long", action="store_true", help="pass --lean-long to verify.py (Lean's resource limits lifted)")
    ap.add_argument("--tag", default="", help="write to runs_<tag>/ and summary_<tag>.json (e.g. full8 for a run with all eight stages)")
    a = ap.parse_args()
    global RUNS, SUMMARY, MAX_TICKS, LEAN_LONG
    LEAN_LONG = a.lean_long
    if a.max_ticks is not None:
        MAX_TICKS = a.max_ticks
        RUNS, SUMMARY = f"runs_maxticks{a.max_ticks}", f"summary_maxticks{a.max_ticks}.json"
    if a.tag:
        RUNS, SUMMARY = f"{RUNS}_{a.tag}" if RUNS != "runs" else f"runs_{a.tag}", (SUMMARY[:-5] + f"_{a.tag}.json") if SUMMARY != "summary.json" else f"summary_{a.tag}.json"
    os.makedirs(os.path.join(OUT, RUNS), exist_ok=True)
    dirs = sorted(os.path.dirname(p) for p in glob.glob(os.path.join(ROOT, "circuits_thirdparty", "**", "entry.json"),
                                                        recursive=True))
    dirs = [d for d in dirs if not a.filters or any(f in os.path.relpath(d, ROOT) for f in a.filters)]
    if a.shard:
        k, n = map(int, a.shard.split("/"))
        load, mine = [0] * n, []
        for d in sorted(dirs, key=lambda d: -os.path.getsize(os.path.join(d, "layout.rsi"))):   # longest first, to the lightest shard
            i = load.index(min(load))
            load[i] += os.path.getsize(os.path.join(d, "layout.rsi")) + 20000
            if i == k:
                mine.append(d)
        dirs = mine
    else:
        dirs.sort(key=lambda d: -os.path.getsize(os.path.join(d, "layout.rsi")))
    if a.resume:
        def finished(d):
            jp = os.path.join(OUT, RUNS, entry_id(d) + ".json")
            return os.path.exists(jp) and json.load(open(jp)).get("verdict") != "ERROR"
        dirs = [d for d in dirs if not finished(d)]
    if a.summary_only:
        dirs = []
    keep_root = tempfile.mkdtemp(prefix="thirdparty_")
    print(f"{len(dirs)} entries")
    done = 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for eid, rep in ex.map(lambda d: run_one(d, keep_root), dirs):
            done += 1
            r = row(eid, rep)
            print(f"[{done}/{len(dirs)}] {eid:<60} {r['verdict']:<7} {r['subset']:<28} {r['first_fail'] or ''} "
                  f"blocks={r['blocks']} {r['reason'][:80]}", flush=True)
    shutil.rmtree(keep_root, ignore_errors=True)
    rows = []
    for jp in sorted(glob.glob(os.path.join(OUT, RUNS, "*.json"))):
        rows.append(row(os.path.basename(jp)[:-5], json.load(open(jp))))
    json.dump(rows, open(os.path.join(OUT, SUMMARY), "w"), indent=1)
    print(f"summary: {len(rows)} entries in results/thirdparty/{SUMMARY}")


if __name__ == "__main__":
    main()
