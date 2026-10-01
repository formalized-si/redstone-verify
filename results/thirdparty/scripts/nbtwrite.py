"""Minimal vanilla structure .nbt writer (for diagnostic variants only)."""
import gzip, struct


def _s(x):
    b = x.encode()
    return struct.pack(">H", len(b)) + b


def _payload(v):
    if isinstance(v, bool):
        raise TypeError
    if isinstance(v, int):
        return 3, struct.pack(">i", v)
    if isinstance(v, str):
        return 8, _s(v)
    if isinstance(v, dict):
        out = b""
        for k, x in v.items():
            t, p = _payload(x)
            out += bytes([t]) + _s(k) + p
        return 10, out + b"\x00"
    if isinstance(v, list):
        if not v:
            return 9, bytes([0]) + struct.pack(">i", 0)
        ts = [_payload(x) for x in v]
        return 9, bytes([ts[0][0]]) + struct.pack(">i", len(v)) + b"".join(p for _, p in ts)
    raise TypeError(type(v))


def write_structure(path, blocks):
    """blocks: {(x, y, z): 'name[props]'} with non-negative coordinates."""
    states = sorted(set(blocks.values()))
    pal = []
    for s in states:
        name, _, props = s.partition("[")
        e = {"Name": name if ":" in name else "minecraft:" + name}
        if props:
            e["Properties"] = dict(kv.split("=") for kv in props.rstrip("]").split(","))
        pal.append(e)
    idx = {s: i for i, s in enumerate(states)}
    size = [max(p[k] for p in blocks) + 1 for k in range(3)]
    root = {"DataVersion": 3955, "size": size, "palette": pal,
            "blocks": [{"pos": list(p), "state": idx[s]} for p, s in sorted(blocks.items())], "entities": []}
    t, p = _payload(root)
    open(path, "wb").write(gzip.compress(bytes([10]) + _s("") + p[:]))
