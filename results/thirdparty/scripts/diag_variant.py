#!/usr/bin/env python3
"""Diagnostic variants of an imported layout (NOT the tool's output), to locate the cause of a REJECT.

  diag_variant.py ENTRY_DIR NAME OP [OP ...]
    remove:X,Y,Z        delete the block at X,Y,Z (e.g. dust vanilla would drop: no support)
    levers-at-ports     replace every input port wire (the wire next to a test-bench lever) by a
                        floor lever and drop the test bench (the world as Redstone-Compiler validated
                        it, before switchless_candidate_layout turned its switches into wires)
Writes ENTRY_DIR/diag_NAME/{variant.nbt, io.json, layout.rsi, entry.json (kind "diagnostic")}."""
import glob, json, os, subprocess, sys
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
sys.path.insert(0, S)
from nbtdump import rd, structure_blocks, litematic_blocks  # noqa: E402
from nbtwrite import write_structure  # noqa: E402

d, name, ops = sys.argv[1], sys.argv[2], sys.argv[3:]
io = json.load(open(f"{d}/io.json"))
ent = json.load(open(f"{d}/entry.json"))
src = [f for f in glob.glob(f"{d}/*") if f.endswith((".nbt", ".litematic")) and "diag_" not in f][0]
root = rd(open(src, "rb").read())
blocks = (litematic_blocks(root) if "Regions" in root else structure_blocks(root))[1]
ins, add, did = dict(io["inputs"]), list(io.get("add_blocks", [])), []
for op in ops:
    if op.startswith("remove:"):
        p = tuple(int(v) for v in op[7:].split(","))
        did.append(f"removed {blocks.pop(p)} at {list(p)}")
    elif op == "levers-at-ports":
        for n, (x, y, z) in io["inputs"].items():
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (x + dx, y, z + dz)
                if blocks.get(q, "").startswith("redstone_wire"):
                    blocks[q] = "lever[face=floor,facing=north,powered=false]"
                    ins[n] = list(q)
                    did.append(f"input {n}: wire at {list(q)} -> floor lever")
                    break
        add = []
    else:
        sys.exit(f"unknown op {op}")
out = f"{d}/diag_{name}"
os.makedirs(out, exist_ok=True)
mn = [min(min(p[k] for p in blocks), min([a[k] for a in add], default=0)) for k in range(3)]
assert all(v >= 0 for v in mn), "negative coordinates"
write_structure(f"{out}/variant.nbt", blocks)
json.dump({"name": f"{io['name']}__diag_{name}", "inputs": ins, "outputs": io["outputs"], "add_blocks": add,
           "notes": "DIAGNOSTIC VARIANT, not the compiler's output: " + "; ".join(did)},
          open(f"{out}/io.json", "w"), indent=1)
json.dump(dict(ent, kind="diagnostic", diagnostic_of=os.path.relpath(d, W), ops=ops),
          open(f"{out}/entry.json", "w"), indent=1)
subprocess.run([sys.executable, f"{W}/tools/import_pack.py", f"{out}/variant.nbt", "--io", f"{out}/io.json",
                "-o", f"{out}/layout.rsi"], check=True)
print("; ".join(did))
