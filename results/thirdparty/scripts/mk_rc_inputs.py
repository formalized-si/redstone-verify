#!/usr/bin/env python3
"""Redstone-Compiler's parser takes only non-ANSI port lists (`module m(a, y); input a; ...`).
Rewrite circuits/<c>/spec.v to that dialect: same ports, same statements; `wire x = e;` becomes
`wire x; assign x = e;`. The function is unchanged (checked afterwards with Yosys equivalence)."""
import re, sys
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
S = "<scratch>"
for c in sys.argv[1:]:
    src = open(f"{W}/circuits/{c}/spec.v").read()
    src = re.sub(r"//[^\n]*\n", "\n", src)
    m = re.search(r"module\s+(\w+)\s*\((.*?)\)\s*;(.*?)endmodule", src, re.S)
    top, ports, body = m.group(1), m.group(2), m.group(3)
    ins = re.findall(r"input\s+(\w+)", ports)
    outs = re.findall(r"output\s+(\w+)", ports)
    lines = [f"module {top}({', '.join(ins + outs)});", f"  input {', '.join(ins)};", f"  output {', '.join(outs)};"]
    for st in [s.strip() for s in body.split(";") if s.strip()]:
        wm = re.fullmatch(r"wire\s+(\w+)\s*=\s*(.*)", st, re.S)
        if wm:
            lines += [f"  wire {wm.group(1)};", f"  assign {wm.group(1)} = {wm.group(2)};"]
        else:
            lines.append(f"  {st};")
    lines.append("endmodule")
    open(f"{S}/rc_in/{c}.v", "w").write("\n".join(lines) + "\n")
    print(c, top)
