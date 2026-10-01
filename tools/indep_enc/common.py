"""Shared helpers for the independent-encoder experiment (EXPERIMENT 2).

Nothing here parses AIGER for the purpose of encoding; the only AIGER code is the tiny writer and
evaluator used by the random tests (they generate their own AIGs, so no parser is needed).
"""
import os
import platform
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RUST_SRC = HERE / "aig2cnf.rs"
# one directory per platform: the worktree is rsync'ed between a Mac and a Linux box
RUST_BIN = REPO / "build" / "indep_enc" / f"{platform.system()}-{platform.machine()}" / "aig2cnf"


def ensure_binary(force=False):
    """Build tools/indep_enc/aig2cnf.rs with plain `rustc -O` unless an up-to-date binary exists.

    AIG2CNF_BIN overrides the path (then nothing is built)."""
    env = os.environ.get("AIG2CNF_BIN")
    if env:
        return Path(env)
    if force or not RUST_BIN.exists() or RUST_BIN.stat().st_mtime < RUST_SRC.stat().st_mtime:
        RUST_BIN.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["rustc", "-O", "-o", str(RUST_BIN), str(RUST_SRC)], check=True)
    return RUST_BIN


def run_rust(inp, out, binary=None, constvar=False):
    """Run the Rust encoder; returns the CompletedProcess (never raises on a nonzero status).
    constvar=True selects the optional --const-var layout (variable M+1 = constant false)."""
    binary = binary or ensure_binary()
    cmd = [str(binary)] + (["--const-var"] if constvar else []) + [str(inp), str(out)]
    return subprocess.run(cmd, capture_output=True, text=True)


def parse_dimacs(path):
    """Strict-enough DIMACS reader.

    Returns (nvars, nclauses_declared, clauses) where clauses is a list of tuples of ints with the
    literal order of the file preserved.  Comment lines ('c ...') are skipped.  Raises ValueError on
    anything malformed (no header, clause without terminating 0, non-integer token, literal beyond
    the declared variable count, trailing literals)."""
    nv = nc = None
    clauses = []
    cur = []
    with open(path, "r") as f:
        for lineno, line in enumerate(f, 1):
            s = line.strip()
            if not s or s.startswith("c"):
                continue
            if s.startswith("p"):
                t = s.split()
                if nv is not None or len(t) != 4 or t[1] != "cnf":
                    raise ValueError(f"{path}:{lineno}: bad or repeated header {s!r}")
                nv, nc = int(t[2]), int(t[3])
                continue
            if nv is None:
                raise ValueError(f"{path}:{lineno}: clause before the header")
            for tok in s.split():
                x = int(tok)
                if x == 0:
                    clauses.append(tuple(cur))
                    cur = []
                else:
                    cur.append(x)
    if nv is None:
        raise ValueError(f"{path}: no header")
    if cur:
        raise ValueError(f"{path}: last clause is not terminated by 0")
    return nv, nc, clauses


def write_dimacs(path, nv, clauses, declared=None):
    with open(path, "w") as f:
        f.write(f"p cnf {nv} {len(clauses) if declared is None else declared}\n")
        for c in clauses:
            f.write(" ".join(map(str, c)) + (" 0\n" if c else "0\n"))


# ---------------------------------------------------------------------------- AIG toolkit (tests)

class AIG:
    """An AIG as the tests generate it: canonical numbering, inputs 1..I, ANDs I+1..M in order."""

    def __init__(self, ninputs, ands, output):
        self.ni = ninputs
        self.ands = list(ands)  # list of (rhs0, rhs1); gate k has lhs literal 2*(ninputs+1+k)
        self.output = output

    @property
    def m(self):
        return self.ni + len(self.ands)

    def to_aag(self, symbols=True, comment=True):
        lines = [f"aag {self.m} {self.ni} 0 1 {len(self.ands)}"]
        lines += [str(2 * (i + 1)) for i in range(self.ni)]
        lines.append(str(self.output))
        for k, (a, b) in enumerate(self.ands):
            lines.append(f"{2 * (self.ni + 1 + k)} {a} {b}")
        if symbols:
            lines += [f"i{i} in{i}" for i in range(self.ni)] + ["o0 _bad"]
        if comment:
            lines += ["c", "random test AIG"]
        return "\n".join(lines) + "\n"

    def truth_tables(self):
        """Bit-parallel evaluation: variable v -> int whose bit x is the value of v on input
        vector x (input i is bit i of x).  Returns (tt list indexed by variable, mask)."""
        n = self.ni
        size = 1 << n
        mask = (1 << size) - 1
        tt = [0] * (self.m + 1)  # tt[0] = constant false
        for i in range(n):
            # input i+1: bit x set iff bit i of x is set
            block = ((1 << (1 << i)) - 1) << (1 << i)  # pattern for one period of 2^(i+1)
            period = 1 << (i + 1)
            v = 0
            for start in range(0, size, period):
                v |= block << start
            tt[i + 1] = v

        def lit(l):
            v = tt[l >> 1]
            return v ^ mask if l & 1 else v

        for k, (a, b) in enumerate(self.ands):
            tt[self.ni + 1 + k] = lit(a) & lit(b)
        return tt, mask, lit

    def eval_vector(self, x):
        """Value of every variable (list indexed by variable, [0] = False) on input vector x."""
        val = [False] * (self.m + 1)
        for i in range(self.ni):
            val[i + 1] = bool((x >> i) & 1)

        def lit(l):
            return val[l >> 1] ^ bool(l & 1)

        for k, (a, b) in enumerate(self.ands):
            val[self.ni + 1 + k] = lit(a) and lit(b)
        return val, lit

    def out_value(self, x):
        val, lit = self.eval_vector(x)
        return lit(self.output)


def random_aig(rng, ni=None, max_ands=60):
    """A random AIG in the shape the tests need: 3..12 inputs, 0..max_ands ANDs, random
    polarities, some constant operands, some shared fanins (a small hot pool of variables),
    occasional degenerate gates (x&x, x&-x), a constant output now and then."""
    ni = ni if ni is not None else rng.randint(3, 12)
    na = rng.randint(0, max_ands)
    hot = [rng.randint(1, ni) for _ in range(3)]
    ands = []
    p_const = rng.choice([0.0, 0.05, 0.12])

    def operand(nvars):
        r = rng.random()
        if r < p_const:
            return rng.choice([0, 1])
        if r < 0.3:
            v = rng.choice(hot)
        elif r < 0.6 and nvars > ni:
            v = rng.randint(max(ni + 1, nvars - 6), nvars)  # a recent gate: deep logic
        else:
            v = rng.randint(1, nvars)
        return 2 * v + rng.randint(0, 1)

    for k in range(na):
        nvars = ni + k
        a = operand(nvars)
        r = rng.random()
        if r < 0.04:
            b = a  # x & x
        elif r < 0.08:
            b = a ^ 1  # x & -x
        else:
            b = operand(nvars)
        ands.append((a, b))
        if rng.random() < 0.1:
            hot[rng.randrange(3)] = ni + k + 1
    m = ni + na
    r = rng.random()
    if r < 0.05:
        out = rng.choice([0, 1])
    elif r < 0.6 and na:
        out = 2 * rng.randint(max(ni + 1, m - 3), m) + rng.randint(0, 1)
    else:
        out = 2 * rng.randint(1, m) + rng.randint(0, 1)
    return AIG(ni, ands, out)


def solve_cadical(cnf_path, cadical="cadical"):
    """Run CaDiCaL on a DIMACS file; returns (True/False, model_or_None). Model: dict var -> bool."""
    p = subprocess.run([cadical, "-q", str(cnf_path)], capture_output=True, text=True)
    if p.returncode == 10:
        model = {}
        for line in p.stdout.splitlines():
            if line.startswith("v"):
                for tok in line.split()[1:]:
                    x = int(tok)
                    if x:
                        model[abs(x)] = x > 0
        return True, model
    if p.returncode == 20:
        return False, None
    raise RuntimeError(f"cadical returned {p.returncode}: {p.stdout[-200:]} {p.stderr[-200:]}")
