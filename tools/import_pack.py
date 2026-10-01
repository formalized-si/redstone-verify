#!/usr/bin/env python3
"""Pack a third-party structure file and its I/O map into a self-contained `.rsi` layout (epoch 1).

  import_pack.py STRUCTURE --io IO.json -o OUT.rsi     STRUCTURE: vanilla structure .nbt,
                                                        Sponge .schem (v2/v3) or .litematic
  import_pack.py --check OUT.rsi [STRUCTURE]           the embedded bytes match the recorded sha256
                                                        (and STRUCTURE, if given)

IO.json: {"name": ..., "inputs": {port: [x, y, z]}, "outputs": {port: [x, y, z]},
          "add_blocks": [[x, y, z, "minecraft:state[...]"], ...], "notes": "..."}
Coordinates are the structure's own. `inputs` are levers; `outputs` are lamps (lamp outputs) or
wires/torches/repeaters/comparators (observer outputs: strength > 0, docs/DECISIONS.md epoch 1).
`add_blocks` (optional) is a test bench, e.g. a lever and its support next to an input wire; rsv
places those blocks only into air.

The .rsi is what `rsv` and `tools/verify.py` read: the certificate binds its sha256, and with it the
compiler's bytes. rsv decodes the structure itself (rsv/src/import.rs); this script only bundles.
"""
import argparse
import base64
import hashlib
import json
import os
import sys


def pack(structure, io):
    data = open(structure, "rb").read()
    m = json.load(open(io))
    unknown = set(m) - {"name", "inputs", "outputs", "add_blocks", "notes"}
    if unknown:
        sys.exit(f"{io}: unknown keys {sorted(unknown)}")
    out = {"format": "rsv-import/1", "name": m.get("name", os.path.splitext(os.path.basename(structure))[0]),
           "source": {"file": os.path.basename(structure), "sha256": hashlib.sha256(data).hexdigest(),
                      "bytes": len(data)},
           "inputs": m["inputs"], "outputs": m["outputs"]}
    if m.get("add_blocks"):
        out["add_blocks"] = m["add_blocks"]
    if m.get("notes"):
        out["notes"] = m["notes"]
    out["data_base64"] = base64.b64encode(data).decode("ascii")
    return json.dumps(out, indent=1) + "\n"


def check(rsi, structure=None):
    m = json.load(open(rsi))
    data = base64.b64decode(m["data_base64"])
    ok = hashlib.sha256(data).hexdigest() == m["source"]["sha256"] and len(data) == m["source"]["bytes"]
    if structure is not None:
        ok &= open(structure, "rb").read() == data
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("structure", nargs="?")
    ap.add_argument("--io")
    ap.add_argument("-o", "--out")
    ap.add_argument("--check", metavar="RSI")
    a = ap.parse_args()
    if a.check:
        ok = check(a.check, a.structure)
        print("OK" if ok else "MISMATCH")
        sys.exit(0 if ok else 1)
    if not (a.structure and a.io and a.out):
        ap.error("STRUCTURE --io IO.json -o OUT.rsi")
    text = pack(a.structure, a.io)
    open(a.out, "w").write(text)
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
