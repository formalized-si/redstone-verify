#!/usr/bin/env python3
"""circuits_thirdparty/reda/<c>/ from scratch reda_out/<c>/: tool output, tool log, I/O map, packed .rsi."""
import json, os, re, shutil, subprocess, sys
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
S = "<scratch>"
REDA_COMMIT = "d8f3af049f2396f29023a4d62cdb15583d3e8035"

for c in sys.argv[1:]:
    src = f"{S}/reda_out/{c}"
    log = open(f"{src}/build.log").read()
    top = re.search(r"top=(\w+)", log).group(1)
    lit = f"{src}/output/{top}.litematic"
    ins, outs, sec = {}, {}, None
    for line in log.splitlines():
        if "inputs (lever" in line:
            sec = ins
        elif "outputs (lamp" in line:
            sec = outs
        else:
            m = re.match(r"^\s+(\w+)\s+\((\d+), (\d+), (\d+)\)\s*$", line)
            if m and sec is not None:
                sec[m.group(1)] = [int(m.group(k)) for k in (2, 3, 4)]
    d = f"{W}/circuits_thirdparty/reda/{c}"
    os.makedirs(d, exist_ok=True)
    shutil.copy(lit, f"{d}/{top}.litematic")
    shutil.copy(f"{src}/output/{top}.pinout.json", f"{d}/{top}.pinout.json")
    shutil.copy(f"{src}/{c}.v", f"{d}/tool_input.v")
    open(f"{d}/tool.log", "w").write(log)
    io = {"name": f"reda__{c}", "inputs": ins, "outputs": outs,
          "notes": f"REDA {REDA_COMMIT}: `build_circuit verilog tool_input.v {top}` (tool_input.v = circuits/{c}/spec.v, "
                   f"byte-identical); I/O positions from the tool's printed pinout (levers, lamps)."}
    json.dump(io, open(f"{d}/io.json", "w"), indent=1)
    json.dump({"tool": "reda", "kind": "compiled", "spec": f"circuits/{c}/spec.v", "top": top, "circuit": c,
               "tool_input": f"circuits_thirdparty/reda/{c}/tool_input.v", "io": "tool pinout"},
              open(f"{d}/entry.json", "w"), indent=1)
    r = subprocess.run([sys.executable, f"{W}/tools/import_pack.py", f"{d}/{top}.litematic", "--io", f"{d}/io.json",
                        "-o", f"{d}/layout.rsi"], capture_output=True, text=True)
    print(c, top, len(ins), "in", len(outs), "out", r.stdout.strip() or r.stderr.strip())
