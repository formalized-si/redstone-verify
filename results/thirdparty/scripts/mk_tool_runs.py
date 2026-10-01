#!/usr/bin/env python3
"""results/thirdparty/tool_runs.json: every compiler invocation (tool, circuit, input, settings, exit,
time, peak memory, error) from the scratch logs."""
import glob, json, os, re
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
runs = []
MAC = "Mac (Apple M4, 16 GB, shared)"
BOX = "build-host (32 vCPU, 123 GB)"
# Redstone-Compiler: first attempt through the CLI's Verilog path (default search), then .rcir with a sampling limit
runs.append({"tool": "redstone-compiler", "circuit": "and2", "machine": MAC,
             "command": "redstone-compiler and2.v and2.nbt (default config)",
             "exit": 137, "seconds": 300, "status": "killed by the OS at ~4 GB RSS (memory pressure), twice (282 s, 253 s)"})
for machine, pat in ((MAC, f"{S}/rc_in/*_s*.log"), (BOX, f"{S}/box_rc_logs/*.log")):
    for log in sorted(glob.glob(pat)):
        m = re.match(r".*/(\w+?)_(s\d+|default)\.log$", log)
        c, k = m.group(1), m.group(2)
        txt = open(log).read()
        t = re.search(r"exit=(\d+) seconds=(\d+) peak_rss_kb=(\d+)", txt)
        if not t:
            continue  # stopped by us before it finished (no result)
        err = re.search(r"Error: ([^\n]*)", txt)
        killed = re.search(r"KILLED (\S+)", txt)
        ok = t.group(1) == "0"
        cmd = (f"redstone-compiler {c}.v {c}_default.nbt (default config)" if k == "default" else
               f"redstone-compiler {c}_{k}.rcir (rc_lower {c}.v, combinational-samples {k[1:]})")
        status = "layout" if ok else ("killed: " + killed.group(1) if killed else (err.group(1) if err else "failed"))
        if killed and killed.group(1).startswith("rss="):
            status = f"killed by us above the memory cap (peak {int(t.group(3)) // 1024 // 1024} GB)"
        runs.append({"tool": "redstone-compiler", "circuit": c, "machine": machine, "command": cmd,
                     "exit": int(t.group(1)), "seconds": int(t.group(2)), "peak_rss_mb": int(t.group(3)) // 1024,
                     "status": status})
for d in sorted(glob.glob(f"{S}/reda_out/*")):
    c = os.path.basename(d)
    txt = open(f"{d}/build.log").read()
    t = re.search(r"exit=(\d+) seconds=(\d+) top=(\w+)", txt)
    nb = re.search(r"non-air blocks: (\d+)", txt)
    runs.append({"tool": "reda", "circuit": c, "machine": MAC, "command": f"build_circuit verilog {c}.v {t.group(3)}",
                 "exit": int(t.group(1)), "seconds": int(t.group(2)), "status": "layout" if t.group(1) == "0" else "failed",
                 "tool_reported_blocks": int(nb.group(1)) if nb else None})
for d in sorted(glob.glob(f"{S}/rtl2mc_out/*")):
    c = os.path.basename(d)
    if os.path.exists(f"{d}/{c}.nbt"):
        runs.append({"tool": "rtl2mc", "circuit": c, "machine": MAC, "command": "redstone_pdk.rtl.synthesize + redstone_pdk.router.route",
                     "exit": 0, "status": "layout"})
os.makedirs(f"{W}/results/thirdparty", exist_ok=True)
json.dump(runs, open(f"{W}/results/thirdparty/tool_runs.json", "w"), indent=1)
for r in runs:
    if r["tool"] == "redstone-compiler":
        print(r["circuit"], r["command"][-30:], r["status"], r.get("seconds"), r.get("peak_rss_mb"))
