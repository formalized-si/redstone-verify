#!/usr/bin/env python3
# compact summary of the rsv graph: non-wire nodes with their inputs
import json, subprocess, sys
g = json.loads(subprocess.run(["<repo>/rsv/target/release/rsv", "graph", sys.argv[1]], capture_output=True, text=True).stdout)
nodes = {n["id"]: n for n in g["nodes"]}
def lab(n):
    p = n["pos"][0]
    return f'{n["type"]}{"("+n["name"]+")" if n["name"] else ""}@x{p[0]}y{p[1]}z{p[2]}'
for n in g["nodes"]:
    if n["type"] == "wire": continue
    ins = ", ".join(f'{"S:" if e["side"] else ""}{lab(nodes[e["src"]])}-{e["ss"]}' for e in n["inputs"])
    print(f'{n["id"]:3} {lab(n):28} {n["params"] if n["params"] else ""} <- {ins}')
