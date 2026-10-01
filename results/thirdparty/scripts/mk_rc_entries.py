#!/usr/bin/env python3
"""circuits_thirdparty/redstone-compiler/<c>/ from a fresh compile (scratch rc_in/<c>_s<k>.snapshot):
the final world (<c>.nbt) and every retained local-placement candidate, each with an I/O map and a
lever test bench on the input wires (testbench.py), packed as .rsi.

Coordinates: RC's internal Position (a, b, c) is written to NBT as (x, y, z) = (b, c, a)
(src/nbt/mod.rs world3d_to_nbt). Port positions in candidate-*.json are internal coordinates of
the candidate world. interface.json of the final world repeats the candidate coordinates without
the placement offset, so the offset is recovered by matching the final world to its candidate."""
import json, os, shutil, subprocess, sys
S = "<scratch>"
W = "<repo>/.claude/worktrees/agent-af4ec06eebb163abc"
sys.path.insert(0, S)
from nbtdump import rd, structure_blocks  # noqa: E402
from testbench import lever_for, lever_on_block, is_component  # noqa: E402
RC_COMMIT = "cc997732b82d957a8b5cc80d14c07b375562dd9d"


def load(path):
    return structure_blocks(rd(open(path, "rb").read()))[1]


def to_nbt(p):
    return (p[1], p[2], p[0])


def io_for(blocks, ports, shift=(0, 0, 0)):
    """ports: candidate json ports -> (inputs, outputs, add_blocks, notes)"""
    ins, outs, add, notes = {}, {}, [], []
    taken = []
    for p in ports:
        q = to_nbt(p["position"])
        q = (q[0] + shift[0], q[1] + shift[1], q[2] + shift[2])
        st = blocks.get(q, "air")
        if p["direction"] == "input":
            if st.startswith("lever"):
                ins[p["name"]] = list(q)
                continue
            if st.startswith("redstone_wire"):
                tb = lever_for(q, blocks, taken)
                what = "wire"
            elif st != "air" and not is_component(st):
                tb = lever_on_block(q, blocks, taken)
                what = f"block ({st}; the tool expects the driver to power it)"
            else:
                notes.append(f"input {p['name']} at {q} is {st}")
                continue
            if tb is None:
                notes.append(f"input {p['name']}: no free cell for a test-bench lever at the {what} {q}")
                continue
            adds, L = tb
            taken += [tuple(a[:3]) for a in adds]
            add += adds
            ins[p["name"]] = list(L)
            notes.append(f"input {p['name']}: {what} at {list(q)}, test-bench " + ", ".join(
                f"{a[3].replace('minecraft:', '')} at {a[:3]}" for a in adds))
        else:
            outs[p["name"]] = list(q)
            notes.append(f"output {p['name']} at {list(q)}: {st}")
    return ins, outs, add, notes


def pack(d, structure, io, c=None, kind=None, top=None):
    json.dump(io, open(f"{d}/io.json", "w"), indent=1)
    json.dump({"tool": "redstone-compiler", "kind": kind, "spec": f"circuits/{c}/spec.v", "top": top, "circuit": c,
               "tool_input": f"circuits_thirdparty/redstone-compiler/{c}/tool_input.v",
               "io": "tool ports (candidate json) + test-bench levers"}, open(f"{d}/entry.json", "w"), indent=1)
    r = subprocess.run([sys.executable, f"{W}/tools/import_pack.py", structure, "--io", f"{d}/io.json",
                        "-o", f"{d}/layout.rsi"], capture_output=True, text=True)
    if r.returncode:
        print(r.stderr)


def main(c, snap, samples):
    base = f"{W}/circuits_thirdparty/redstone-compiler/{c}"
    os.makedirs(base, exist_ok=True)
    shutil.copy(f"{S}/rc_in/{c}.v", f"{base}/tool_input.v")
    shutil.copy(f"{S}/rc_in/{c}_s{samples}.rcir", f"{base}/tool_input.rcir")
    shutil.copy(f"{S}/rc_in/{c}_s{samples}.log", f"{base}/tool.log")
    idx = json.load(open(f"{snap}/candidates/index.json"))
    cands = idx["candidate_sets"][0]["candidates"]
    final_nbt = [f for f in os.listdir(snap) if f.endswith(".nbt") and f not in ("placement-bboxes.nbt",)][0]
    final = load(f"{snap}/{final_nbt}")
    made = []
    top = open(f"{S}/rc_in/{c}.v").read().split("module")[1].split("(")[0].strip()
    final_done = False
    for k, cd in enumerate(cands):
        meta = json.load(open(f"{snap}/{cd['metadata']}"))
        blocks = load(f"{snap}/{cd['nbt']}")
        d = f"{base}/cand_{k:03d}"
        os.makedirs(d, exist_ok=True)
        shutil.copy(f"{snap}/{cd['nbt']}", f"{d}/candidate-{k:03d}.nbt")
        shutil.copy(f"{snap}/{cd['metadata']}", f"{d}/candidate-{k:03d}.json")
        ins, outs, add, notes = io_for(blocks, meta["ports"])
        pack(d, f"{d}/candidate-{k:03d}.nbt", {
            "name": f"rc__{c}__cand_{k:03d}", "inputs": ins, "outputs": outs, "add_blocks": add,
            "notes": f"Redstone-Compiler {RC_COMMIT}: local-placement candidate {k} of `redstone-compiler "
                     f"tool_input.rcir` (tool_input.v lowered, combinational-samples {samples}). Ports from "
                     f"candidate-{k:03d}.json; inputs are wires (or a block) driven by a test-bench lever "
                     f"(add_blocks). " + "; ".join(notes)}, c, "compiled-candidate", top)
        made.append(d)
        # the final world is one candidate, translated
        mn_f = [min(p[i] for p in final) for i in range(3)]
        mn_c = [min(p[i] for p in blocks) for i in range(3)]
        t = tuple(mn_f[i] - mn_c[i] for i in range(3))
        if not final_done and {(p[0] + t[0], p[1] + t[1], p[2] + t[2]): s for p, s in blocks.items()} == final:
            final_done = True
            d = f"{base}/final"
            os.makedirs(d, exist_ok=True)
            shutil.copy(f"{snap}/{final_nbt}", f"{d}/{c}.nbt")
            shutil.copy(f"{snap}/interface.json", f"{d}/interface.json")
            fins, fouts, fadd, fnotes = io_for(final, meta["ports"], t)
            pack(d, f"{d}/{c}.nbt", {
                "name": f"rc__{c}__final", "inputs": fins, "outputs": fouts, "add_blocks": fadd,
                "notes": f"Redstone-Compiler {RC_COMMIT}: final world of `redstone-compiler tool_input.rcir` "
                         f"(combinational-samples {samples}); it is candidate {k} translated by {list(t)} "
                         f"(NBT coordinates). interface.json lists the candidate's port coordinates without "
                         f"that offset and no outputs; ports here = candidate ports + offset. "
                         + "; ".join(fnotes)}, c, "compiled-final", top)
            made.append(d)
    print(c, len(cands), "candidates,", len(made), "entries")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
