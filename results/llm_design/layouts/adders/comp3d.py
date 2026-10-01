"""tiny 3D RSL composer: cells[(x,y,z)] = token; y=1.. layers. write(name, path)."""
DIRS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}
INV = {v: k for k, v in DIRS.items()}
class World:
    def __init__(self): self.c = {}
    def put(self, x, y, z, t):
        k = (x, y, z)
        assert k not in self.c or self.c[k] == t, f"clash at {k}: {self.c.get(k)} vs {t}"
        self.c[k] = t
    def write(self, path, name, comment=""):
        xs = [k[0] for k in self.c]; ys = [k[1] for k in self.c]; zs = [k[2] for k in self.c]
        x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
        out = [f"name: {name}"] + [f"% {l}" for l in comment.split("\n") if l]
        for y in range(1, max(ys) + 1):
            out.append("layer")
            for z in range(z0, z1 + 1):
                out.append(" ".join(f"{self.c.get((x, y, z), '.'):<7}" for x in range(x0, x1 + 1)).rstrip())
        open(path, "w").write("\n".join(out) + "\n")
def xform(tok, M):
    """rotate direction suffix of a token with 2x2 matrix M acting on (dx,dz)."""
    if tok[0] in "rsct" and tok[-1] in DIRS and not tok.startswith(("O:", "L:")):
        dx, dz = DIRS[tok[-1]]
        nd = (M[0][0] * dx + M[0][1] * dz, M[1][0] * dx + M[1][1] * dz)
        return tok[:-1] + INV[nd]
    return tok
def place(W, cell, origin, M, dy=0, skip=(), rename=None):
    """cell: {(lx,ly,lz): tok}; global = origin + M*(lx,lz), y = ly+dy."""
    rename = rename or {}
    for (lx, ly, lz), t in cell.items():
        if (lx, ly, lz) in skip: continue
        t = rename.get((lx, ly, lz), rename.get(t, t))
        if t is None: continue
        gx = origin[0] + M[0][0] * lx + M[0][1] * lz
        gz = origin[1] + M[1][0] * lx + M[1][1] * lz
        W.put(gx, ly + dy, gz, xform(t, M))
def parse(text):
    """RSL layers text (no header) -> {(x,y,z): tok}, z rows from 0."""
    cells = {}; y = 0; z = 0
    for line in text.strip("\n").split("\n"):
        if line.strip() == "layer": y += 1; z = 0; continue
        for x, t in enumerate(line.split()):
            if t != ".": cells[(x, y, z)] = t
        z += 1
    return cells
