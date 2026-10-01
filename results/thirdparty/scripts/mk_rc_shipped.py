#!/usr/bin/env python3
"""circuits_thirdparty/redstone-compiler/shipped/...: Redstone-Compiler's own generated test worlds
(repo test/*.nbt at cc997732), with an I/O map each.

- explicit I/O: half-adder-generated-from-verilog.nbt (+ .outputs.json), xor-generated.nbt (switch
  and output positions from its unit test unittest_simulator_xor_generated_truth_table).
- I/O by probe search (the file records no outputs): full-adder.nbt, half-adder-generated.nbt,
  and-gate.nbt (a hand-written mock world in the nbt unit test, not placer output), and every tile of
  the sampled local-placement files xor-gate-shortest/-simple/-complex.nbt and half-adder.nbt (100
  tiles each; World3D::concat_tiled puts sample i at internal offset ((i % 11) * 10, (i // 11) * 10),
  i.e. NBT x = (i // 11) * 10, z = (i % 11) * 10; tiles are cut out unchanged).
Input names: the levers sorted by RC's internal Position (z, x, y), as its tests do; every function
here is symmetric in its inputs, so the assignment does not matter."""
import json, os, shutil, subprocess, sys
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
T = f"{S}/redstone-compiler/test"
sys.path.insert(0, S)
from nbtdump import rd, structure_blocks  # noqa: E402
from nbtwrite import write_structure  # noqa: E402
from testbench import is_component  # noqa: E402
RC = "Redstone-Compiler cc997732b82d957a8b5cc80d14c07b375562dd9d"
BASE = f"{W}/circuits_thirdparty/redstone-compiler/shipped"
SPEC3 = f"{W}/circuits_thirdparty/redstone-compiler/shipped/xor3_spec.v"


def load(p):
    return structure_blocks(rd(open(p, "rb").read()))[1]


def levers(blocks, names):
    ls = sorted((p for p, s in blocks.items() if s.startswith("lever")), key=lambda p: (p[2], p[0], p[1]))
    assert len(ls) == len(names), (len(ls), names)
    return {n: list(p) for n, p in zip(names, ls)}


def supports(blocks):
    """Floor components with nothing below (a mock world drawn at y = 0): a sandstone block under
    each, only where no other component touches that new block."""
    add = []
    for (x, y, z), s in blocks.items():
        k = s.split("[")[0]
        floor = k in ("redstone_wire", "redstone_torch", "repeater", "comparator") or \
            (k == "lever" and "face=floor" in s)
        b = (x, y - 1, z)
        if floor and b not in blocks:
            nb = [(b[0] + dx, b[1] + dy, b[2] + dz) for dx, dy, dz in
                  ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, -1, 0))]
            if any(is_component(blocks.get(q)) for q in nb):
                raise SystemExit(f"cannot support {s} at {(x, y, z)}")
            add.append([*b, "minecraft:sandstone"])
    return add


def entry(d, structure, io, spec, top, kind, src_file, probe=False):
    os.makedirs(d, exist_ok=True)
    if os.path.abspath(structure) != os.path.abspath(f"{d}/{os.path.basename(structure)}"):
        shutil.copy(structure, d)
    st = f"{d}/{os.path.basename(structure)}"
    if probe:
        json.dump(io, open(f"{d}/io_partial.json", "w"), indent=1)
        r = subprocess.run([sys.executable, f"{S}/probe_search.py", st, f"{d}/io_partial.json", spec, top,
                            f"{d}/io.json"], capture_output=True, text=True)
        os.remove(f"{d}/io_partial.json")
        if r.returncode:
            print("probe failed", d, r.stderr[-300:])
            return None
        msg = r.stdout.strip()
    else:
        json.dump(io, open(f"{d}/io.json", "w"), indent=1)
        msg = "explicit I/O"
    subprocess.run([sys.executable, f"{W}/tools/import_pack.py", st, "--io", f"{d}/io.json", "-o", f"{d}/layout.rsi"],
                   check=True, capture_output=True)
    json.dump({"tool": "redstone-compiler", "kind": kind, "spec": os.path.relpath(spec, W), "top": top,
               "source_file": src_file, "io": "probe search" if probe else "explicit"},
              open(f"{d}/entry.json", "w"), indent=1)
    return msg


def main():
    os.makedirs(BASE, exist_ok=True)
    open(SPEC3, "w").write("// s of Redstone-Compiler's buffered_half_adder_graph (src/graph/logic.rs): three-input XOR\n"
                           "module xor3(input a, input b, input cin, output s);\n  assign s = a ^ b ^ cin;\nendmodule\n")
    spec = lambda c: f"{W}/circuits/{c}/spec.v"
    # explicit I/O
    b = load(f"{T}/half-adder-generated-from-verilog.nbt")
    oj = json.load(open(f"{T}/half-adder-generated-from-verilog.outputs.json"))
    outs = {o["name"]: [o["position"][1], o["position"][2], o["position"][0]] for o in oj["outputs"]}
    d = f"{BASE}/half_adder_generated_from_verilog"
    os.makedirs(d, exist_ok=True)
    shutil.copy(f"{T}/half-adder-generated-from-verilog.outputs.json", d)
    print("ha_v", entry(d, f"{T}/half-adder-generated-from-verilog.nbt", {
        "name": "rc__shipped__half_adder_generated_from_verilog", "inputs": levers(b, ["a", "b"]), "outputs": outs,
        "notes": f"{RC} test/half-adder-generated-from-verilog.nbt; outputs from its .outputs.json (RC internal "
                 f"(a,b,c) -> NBT (b,c,a)); levers sorted by RC Position as in its unit test"},
        spec("half_adder"), "half_adder", "shipped-verilog", "test/half-adder-generated-from-verilog.nbt"))
    b = load(f"{T}/xor-generated.nbt")
    print("xor_gen", entry(f"{BASE}/xor_generated", f"{T}/xor-generated.nbt", {
        "name": "rc__shipped__xor_generated", "inputs": {"a": [6, 0, 0], "b": [6, 3, 0]}, "outputs": {"y": [7, 2, 4]},
        "notes": f"{RC} test/xor-generated.nbt; switches Position(0,6,0), Position(0,6,3) and output Position(4,7,2) "
                 f"from unittest_simulator_xor_generated_truth_table, in NBT coordinates"},
        spec("xor2"), "xor2", "shipped-placer", "test/xor-generated.nbt"))
    # probe search, whole files
    b = load(f"{T}/full-adder.nbt")
    print("fa", entry(f"{BASE}/full_adder", f"{T}/full-adder.nbt", {
        "name": "rc__shipped__full_adder", "inputs": levers(b, ["a", "b", "cin"]), "outputs": {},
        "notes": f"{RC} test/full-adder.nbt (test_generate_component_full_adder: best of the candidates that match "
                 f"the full-adder truth table in RC's simulator)."}, spec("full_adder"), "full_adder",
        "shipped-placer", "test/full-adder.nbt", probe=True))
    b = load(f"{T}/half-adder-generated.nbt")
    print("ha_gen", entry(f"{BASE}/half_adder_generated", f"{T}/half-adder-generated.nbt", {
        "name": "rc__shipped__half_adder_generated", "inputs": levers(b, ["a", "b", "cin"]), "outputs": {},
        "notes": f"{RC} test/half-adder-generated.nbt (3 levers: RC's buffered_half_adder_graph, s = a^b^cin)."},
        SPEC3, "xor3", "shipped-placer", "test/half-adder-generated.nbt", probe=True))
    b = load(f"{T}/and-gate.nbt")
    print("and", entry(f"{BASE}/and_gate", f"{T}/and-gate.nbt", {
        "name": "rc__shipped__and_gate", "inputs": levers(b, ["a", "b"]), "outputs": {}, "add_blocks": supports(b),
        "notes": f"{RC} test/and-gate.nbt: a hand-written mock world from the nbt unit test (not placer output), "
                 f"drawn at y = 0; add_blocks = a sandstone block under each floor component with nothing below."},
        spec("and2"), "and2", "shipped-handwritten", "test/and-gate.nbt", probe=True))
    # tiles
    for fname, sp, top, nin, kind in (("xor-gate-shortest.nbt", spec("xor2"), "xor2", ["a", "b"], "shipped-tile-validated"),
                                      ("xor-gate-simple.nbt", spec("xor2"), "xor2", ["a", "b"], "shipped-tile"),
                                      ("xor-gate-complex.nbt", spec("xor2"), "xor2", ["a", "b"], "shipped-tile"),
                                      ("half-adder.nbt", SPEC3, "xor3", ["a", "b", "cin"], "shipped-tile")):
        allb = load(f"{T}/{fname}")
        stem = fname[:-4].replace("-", "_")
        for i in range(100):
            x0, z0 = (i // 11) * 10, (i % 11) * 10
            tile = {(x - x0, y, z - z0): s for (x, y, z), s in allb.items() if x0 <= x < x0 + 10 and z0 <= z < z0 + 10}
            if not tile:
                continue
            d = f"{BASE}/{stem}/tile_{i:03d}"
            os.makedirs(d, exist_ok=True)
            write_structure(f"{d}/tile.nbt", tile)
            try:
                ins = levers(tile, nin)
            except AssertionError as e:
                print(stem, i, "lever count", e)
                continue
            msg = entry(d, f"{d}/tile.nbt", {
                "name": f"rc__shipped__{stem}__tile_{i:03d}", "inputs": ins, "outputs": {},
                "notes": f"{RC} test/{fname}, sample {i} (NBT x {x0}..{x0 + 9}, z {z0}..{z0 + 9}), cut out unchanged."},
                sp, top, kind, f"test/{fname}#{i}", probe=True)
            if i < 3 or (msg and "0 matching" in msg):
                print(stem, i, msg)


if __name__ == "__main__":
    main()
