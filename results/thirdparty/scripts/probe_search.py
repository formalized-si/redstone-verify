#!/usr/bin/env python3
"""Output discovery for tool outputs that do not record their output positions.

  probe_search.py STRUCTURE IO_PARTIAL.json SPEC TOP OUT_IO.json

Observes every wire/torch/repeater/comparator of the structure at once (observer outputs), gets the
engine truth table (rsv cosim, vanilla-port, all vectors) and, for every output of the spec, lists
the positions whose truth table equals the spec's (inputs mapped by name). Writes OUT_IO.json with
the chosen position per output (a torch if one matches, else the first wire) and all matches in
`notes`. If an output has no match, it is left out and reported: that alone refutes the layout
under every output choice (for this input assignment)."""
import json, os, subprocess, sys, tempfile
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
sys.path.insert(0, S)
sys.path.insert(0, W + "/tools")
from nbtdump import rd, structure_blocks, litematic_blocks  # noqa: E402
from verify import simulate, spec_ports  # noqa: E402

structure, iop, spec, top, out = sys.argv[1:6]
root = rd(open(structure, "rb").read())
_, blocks = litematic_blocks(root) if "Regions" in root else structure_blocks(root)
io = json.load(open(iop))
probes = {}
for p, s in sorted(blocks.items()):
    k = s.split("[")[0]
    if k in ("redstone_wire", "redstone_torch", "redstone_wall_torch", "repeater", "comparator"):
        probes[f"p_{p[0]}_{p[1]}_{p[2]}"] = (list(p), k)
tmp = tempfile.mkdtemp(prefix="probe_", dir=S)
pio = dict(io, name="probe_all", outputs={n: v[0] for n, v in probes.items()})
json.dump(pio, open(f"{tmp}/io.json", "w"))
subprocess.run([sys.executable, f"{W}/tools/import_pack.py", structure, "--io", f"{tmp}/io.json", "-o",
                f"{tmp}/l.rsi"], check=True, capture_output=True)
r = subprocess.run([f"{S}/rsvbin", "cosim", f"{tmp}/l.rsi"], capture_output=True, text=True)
if r.returncode:
    sys.exit("rsv cosim: " + r.stderr.strip()[-300:])
c = json.loads(r.stdout)
ins = c["inputs"]
vecs = [row["in"] for row in c["rows"]]
unsettled = [row["in"] for row in c["rows"] if not row["quiet"]]
ports, _ = spec_ports(spec, top, tmp)
spec_outs = [p for p, (d, _) in ports.items() if d == "output"]
sp = simulate([spec], top, ins, spec_outs, tmp, vecs)
res, notes = {}, []
for o in spec_outs:
    want = [sp[v][o] for v in vecs]
    m = [n for n in probes if [row["out"][n] for row in c["rows"]] == want]
    m.sort(key=lambda n: (0 if "torch" in probes[n][1] else 1, n))
    notes.append(f"{o}: {len(m)} matching positions" + (f" (chosen {probes[m[0]][0]} {probes[m[0]][1]}; all: "
                 + ", ".join(str(probes[n][0]) for n in m[:12]) + ("..." if len(m) > 12 else "") + ")" if m else ""))
    if m:
        res[o] = probes[m[0]][0]
json.dump(dict(io, outputs=res, notes=(io.get("notes", "") + " Outputs found by probe search "
                                        "(the tool records none): " + "; ".join(notes)).strip()),
          open(out, "w"), indent=1)
print("; ".join(notes), "| unsettled vectors:", unsettled)
