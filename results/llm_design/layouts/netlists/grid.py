#!/usr/bin/env python3
"""tiny helper: build an RSL layer from a list of (x, z, token) and horizontal/vertical wire runs"""
def emit(name, cells, comments=(), layers=1, floor=None):
    # cells: dict (layer, x, z) -> token
    xs = [k[1] for k in cells]; zs = [k[2] for k in cells]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    out = [f"name: {name}"] + ([f"floor: {floor}"] if floor else []) + [f"% {c}" for c in comments]
    for L in range(1, layers + 1):
        out.append("layer")
        for z in range(z0, z1 + 1):
            row = [cells.get((L, x, z), ".") for x in range(x0, x1 + 1)]
            w = max(len(t) for t in row)
            out.append(" ".join(t.ljust(5) for t in row).rstrip())
    return "\n".join(out) + "\n"
def hrun(cells, z, xa, xb, L=1, tok="w"):
    for x in range(min(xa, xb), max(xa, xb) + 1): cells[(L, x, z)] = tok
def vrun(cells, x, za, zb, L=1, tok="w"):
    for z in range(min(za, zb), max(za, zb) + 1): cells[(L, x, z)] = tok
