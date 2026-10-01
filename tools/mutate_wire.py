#!/usr/bin/env python3
"""Independent mutant generator: wire-level, component-level and timing faults (experiment exp-mut2).

tools/mutate.py replaces one cell by a fixed alphabet of blocks (delay 1 only, ports never touched).
This generator is written from the layout format (docs/RSL.md) alone and models faults a builder
makes: a wire block missing or added, a component one cell off, a repeater with the wrong delay or
direction, a comparator in the wrong mode, a torch on the wrong side, a lever or lamp moved, two
port names exchanged. It does not import tools/mutate.py.

  mutate_wire.py gen  LAYOUT... [--seed 1] [--per-class 8] [--override repeater_delay=99] [--out results/exp_mut2/manifest.json]
  mutate_wire.py show MANIFEST ID              print one mutant as .rsl
  mutate_wire.py run  MANIFEST [--jobs 6] [--state DIR] [--methods ...] [--no-baselines] [--no-tick]
                      [--only-circuit C ...] [--out results/exp_mut2/results.json]
  mutate_wire.py summary RESULTS [--out-dir results/exp_mut2]
  mutate_wire.py retick  RESULTS [--manifest M] [--jobs 6]   redo the tick probe of the ACCEPTed records
  mutate_wire.py allpairs ID... [--manifest M]                tick probe over all ordered input pairs (n <= 6)

gen is deterministic (per-class sampling seeded with seed:layout:class) and pure Python except for
the buildability pre-filter, which calls `rsv graph`: a candidate that MCHPRS cannot build, or that
changes the port set, is not sampled (its count is kept in the manifest). Every mutant is a list of
cell edits on its parent, so the manifest is the whole data set; `show` renders one.

run sends each mutant through the funnel (tools/verify.py, all stages), then, when the funnel got
past the port check, through the testing baselines of tools/baselines.py on the kept work dir, and,
when the funnel ACCEPTs, through a tick-level probe: the per-tick output trace of the mutant against
its parent on the MCHPRS engine (`rsv trace`) and on the Python tick model (tools/tickmodel.py).
Steady-state equivalence, which the funnel decides, does not see timing; the probe measures what
that leaves out. Ground truth for "the mutant computes the spec": the exhaustive engine run up to
16 inputs; above that the exhaustive bit-parallel simulation of the miter (model level).
"""
import argparse
import collections
import functools
import json
import multiprocessing as mp
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
VERIFY = os.path.join(ROOT, "tools", "verify.py")

STEP = {"N": (-1, 0), "S": (1, 0), "E": (0, 1), "W": (0, -1)}   # (dz, dx)
DIRS = "NSEW"

FAMILY = {
    "wire_remove": "wire", "wire_add": "wire", "shift_wire": "wire", "shift_solid": "wire",
    "shift_torch": "component", "shift_repeater": "component", "shift_comparator": "component",
    "repeater_rotate": "component", "comparator_flip": "component", "comparator_rotate": "component",
    "torch_attach": "component",
    "repeater_delay": "timing",
    "lever_move": "port", "lamp_move": "port", "io_swap_in": "port", "io_swap_out": "port",
}
CLASSES = list(FAMILY)


# ----------------------------------------------------------------------------- layout text

def read_layout(path):
    """(header lines, grids) with grids[layer][z][x] = token; rows padded with air to one rectangle."""
    head, layers = [], []
    for raw in open(path):
        line = raw.split("%")[0].rstrip()
        if not line.strip():
            continue
        if line.strip() == "layer":
            layers.append([])
        elif layers:
            layers[-1].append(line.split())
        else:
            head.append(line.strip())
    h = max(len(g) for g in layers)
    w = max(len(r) for g in layers for r in g)
    grids = [[r + ["."] * (w - len(r)) for r in g] + [["."] * w for _ in range(h - len(g))] for g in layers]
    return head, grids


def write_layout(head, grids):
    out = list(head)
    for g in grids:
        out.append("layer")
        out += [" ".join(r) for r in g]
    return "\n".join(out) + "\n"


def kind(tok):
    b = tok.split("@")[0]
    if b == ".":
        return "air"
    if b == "#":
        return "solid"
    if b == "w":
        return "wire"
    if b == "t":
        return "torch"
    if re.fullmatch(r"t[NSEW]", b):
        return "walltorch"
    if re.fullmatch(r"r[1-4][NSEW]", b):
        return "repeater"
    if re.fullmatch(r"[cs][NSEW]", b):
        return "comparator"
    if b.startswith("L:"):
        return "lever"
    if re.fullmatch(r"L[NSEW]:.+", b):
        return "walllever"
    if b.startswith("O:"):
        return "lamp"
    raise ValueError(f"unknown token {tok!r}")


def observer(tok):
    return "@" in tok


def lever_name(tok):
    return tok.split(":", 1)[1]


def with_name(tok, name):
    return tok.split(":", 1)[0] + ":" + name


# ----------------------------------------------------------------------------- fault models

def cells(grids):
    for li, g in enumerate(grids):
        for z, row in enumerate(g):
            for x, tok in enumerate(row):
                yield li, z, x, tok


def free_neighbours(grids, li, z, x):
    g = grids[li]
    for d in DIRS:
        dz, dx = STEP[d]
        nz, nx = z + dz, x + dx
        if 0 <= nz < len(g) and 0 <= nx < len(g[0]) and g[nz][nx] == ".":
            yield d, nz, nx


def moves(grids, li, z, x, tok):
    """Edits that move the block at (li,z,x) to each free 4-neighbour in its layer."""
    for d, nz, nx in free_neighbours(grids, li, z, x):
        yield f"{d}", [(li, z, x, tok, "."), (li, nz, nx, ".", tok)]


def candidates(grids):
    """{class: [(description, edits)]}; an edit is (layer, z, x, old, new)."""
    c = collections.defaultdict(list)
    occupied = {(li, z, x) for li, z, x, t in cells(grids) if t != "."}
    levers = []
    lamps = []
    for li, z, x, tok in cells(grids):
        k = kind(tok)
        if k == "wire" and not observer(tok):
            c["wire_remove"].append((f"remove wire at {li},{z},{x}", [(li, z, x, tok, ".")]))
        if k == "wire":
            c["shift_wire"] += [(f"move wire {d}", e) for d, e in moves(grids, li, z, x, tok)]
        if k == "solid":
            c["shift_solid"] += [(f"move solid {d}", e) for d, e in moves(grids, li, z, x, tok)]
        if k in ("torch", "walltorch"):
            c["shift_torch"] += [(f"move torch {d}", e) for d, e in moves(grids, li, z, x, tok)]
            b, obs = tok.split("@")[0], tok[len(tok.split("@")[0]):]
            alts = [f"t{d}" for d in DIRS] + ["t"]
            for a in alts:
                if a != b:
                    c["torch_attach"].append((f"torch {b}->{a} at {li},{z},{x}", [(li, z, x, tok, a + obs)]))
        if k == "repeater":
            c["shift_repeater"] += [(f"move repeater {d}", e) for d, e in moves(grids, li, z, x, tok)]
            b, obs = tok.split("@")[0], tok[len(tok.split("@")[0]):]
            d0, dir0 = int(b[1]), b[2]
            for nd in (d0 - 1, d0 + 1):
                if 1 <= nd <= 4:
                    c["repeater_delay"].append((f"repeater delay {d0}->{nd} at {li},{z},{x}",
                                                [(li, z, x, tok, f"r{nd}{dir0}{obs}")]))
            for nd in DIRS:
                if nd != dir0:
                    c["repeater_rotate"].append((f"repeater {dir0}->{nd} at {li},{z},{x}",
                                                 [(li, z, x, tok, f"r{d0}{nd}{obs}")]))
        if k == "comparator":
            c["shift_comparator"] += [(f"move comparator {d}", e) for d, e in moves(grids, li, z, x, tok)]
            b, obs = tok.split("@")[0], tok[len(tok.split("@")[0]):]
            flip = ("s" if b[0] == "c" else "c") + b[1]
            c["comparator_flip"].append((f"comparator {b}->{flip} at {li},{z},{x}", [(li, z, x, tok, flip + obs)]))
            for nd in DIRS:
                if nd != b[1]:
                    c["comparator_rotate"].append((f"comparator {b[1]}->{nd} at {li},{z},{x}",
                                                   [(li, z, x, tok, f"{b[0]}{nd}{obs}")]))
        if k in ("lever", "walllever"):
            levers.append((li, z, x, tok))
            c["lever_move"] += [(f"move lever {lever_name(tok)} {d}", e) for d, e in moves(grids, li, z, x, tok)]
        if k == "lamp":
            lamps.append((li, z, x, tok))
            c["lamp_move"] += [(f"move lamp {lever_name(tok)} {d}", e) for d, e in moves(grids, li, z, x, tok)]
        if k == "air":
            near = [(li, z + dz, x + dx) for dz, dx in STEP.values() if (li, z + dz, x + dx) in occupied]
            supported = li == 0 or grids[li - 1][z][x] == "#"
            if near and supported:
                c["wire_add"].append((f"add wire at {li},{z},{x}", [(li, z, x, ".", "w")]))
    for group, name in ((levers, "io_swap_in"), (lamps, "io_swap_out")):
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                (l1, z1, x1, t1), (l2, z2, x2, t2) = group[i], group[j]
                n1, n2 = lever_name(t1), lever_name(t2)
                c[name].append((f"swap {n1} and {n2}", [(l1, z1, x1, t1, with_name(t1, n2)),
                                                        (l2, z2, x2, t2, with_name(t2, n1))]))
    return c


def apply(grids, edits):
    out = [[list(r) for r in g] for g in grids]
    for li, z, x, old, new in edits:
        assert out[li][z][x] == old, (li, z, x, old, out[li][z][x])
        out[li][z][x] = new
    return out


MUTATE_PY_ALPHABET = {".", "#", "w", "t", "tN", "tS", "tE", "tW", "r1N", "r1S", "r1E", "r1W",
                      "cN", "cS", "cE", "cW", "sN", "sS", "sE", "sW"}


def in_single_block_space(grids, edits):
    """Could tools/mutate.py have produced this mutant: one cell, new token in its alphabet, no port
    cell touched, an air cell only next to something and only becoming # or w? (Re-derived here from
    the docstring of mutate.py, not imported.)"""
    if len(edits) != 1:
        return False
    li, z, x, old, new = edits[0]
    if kind(old) in ("lever", "walllever", "lamp") or "@" in old or "@" in new:
        return False
    if old == ".":
        near = any(0 <= z + dz < len(grids[li]) and 0 <= x + dx < len(grids[li][0]) and grids[li][z + dz][x + dx] != "."
                   for dz, dx in STEP.values())
        return new in ("#", "w") and near
    return new in MUTATE_PY_ALPHABET


# ----------------------------------------------------------------------------- gen

def rsv_graph(text):
    with tempfile.NamedTemporaryFile("w", suffix=".rsl", delete=False) as f:
        f.write(text)
    try:
        r = subprocess.run([RSV, "graph", f.name], capture_output=True, text=True)
    finally:
        os.unlink(f.name)
    if r.returncode:
        return None
    g = json.loads(r.stdout)
    return sorted(g["inputs"]), sorted(g["outputs"])


def circuit_of(path):
    return os.path.basename(os.path.dirname(os.path.abspath(path)))


def cmd_gen(a):
    over = {k: int(v) for k, v in (x.split("=") for x in a.override)}
    manifest = {"seed": a.seed, "per_class": a.per_class, "override": over, "layouts": [], "counts": {}, "mutants": []}
    for lay in a.layouts:
        rel = os.path.relpath(os.path.abspath(lay), ROOT)
        head, grids = read_layout(lay)
        base_ports = rsv_graph(write_layout(head, grids))
        assert base_ports is not None, f"{lay} does not build"
        cands = candidates(grids)
        manifest["layouts"].append(rel)
        counts = manifest["counts"][rel] = {}
        for cls in CLASSES:
            pool = list(cands.get(cls, []))
            random.Random(f"{a.seed}:{rel}:{cls}").shuffle(pool)
            taken = []
            tried = 0
            for desc, edits in pool:
                if len(taken) >= over.get(cls, a.per_class):
                    break
                tried += 1
                if rsv_graph(write_layout(head, apply(grids, edits))) == base_ports:
                    taken.append((desc, edits))
            counts[cls] = {"candidates": len(pool), "tried": tried, "buildable_sampled": len(taken)}
            for k, (desc, edits) in enumerate(taken):
                manifest["mutants"].append({
                    "id": f"{circuit_of(lay)}.{os.path.splitext(os.path.basename(lay))[0]}.{cls}.{k}",
                    "parent": rel, "class": cls, "family": FAMILY[cls], "desc": desc,
                    "edits": [list(e) for e in edits], "ndiff": len(edits),
                    "single_block_space": in_single_block_space(grids, edits)})
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(manifest, open(a.out, "w"), indent=1)
    by = collections.Counter(m["class"] for m in manifest["mutants"])
    print(f"{len(manifest['mutants'])} mutants of {len(manifest['layouts'])} layouts; " +
          ", ".join(f"{k}={by[k]}" for k in CLASSES if by[k]))
    print(f"single-block space of mutate.py: {sum(m['single_block_space'] for m in manifest['mutants'])} of them")


def materialise(m):
    head, grids = read_layout(os.path.join(ROOT, m["parent"]))
    return write_layout(head, apply(grids, [tuple(e) for e in m["edits"]]))


def cmd_show(a):
    man = json.load(open(a.manifest))
    m = next(x for x in man["mutants"] if x["id"] == a.id)
    print(materialise(m), end="")


# ----------------------------------------------------------------------------- tick probe

@functools.lru_cache(maxsize=None)
def _tm():
    import tickmodel
    return tickmodel


def lamp_trace(tr):
    return [snap["lamps"] for seg in tr["segments"] for snap in seg["ticks"]]


def settle_ticks(trace, hold):
    """Per vector block: index (in ticks) of the last output change inside the block, -1 if none."""
    per = 2 * hold
    out = []
    for b in range(len(trace) // per):
        blk = trace[b * per:(b + 1) * per]
        last = -1
        for i in range(1, len(blk)):
            if blk[i] != blk[i - 1]:
                last = i // 2
        out.append(last)
    return out


def probe_sequence(n, hold, seed, v1=False):
    """0, each input alone high (back to 0), all high, each input alone low (back to all high), 16 random.
    v1 (first run of exp-mut2) walked only 10 inputs and had no all-high part: AND-like outputs never toggled."""
    rng = random.Random(seed)
    vecs = [0]
    for k in range(min(n, 10 if v1 else 24)):
        vecs += [1 << k, 0]
    if not v1:
        full = (1 << n) - 1
        vecs.append(full)
        for k in range(min(n, 24)):
            vecs += [full ^ (1 << k), full]
    vecs += [rng.getrandbits(n) for _ in range(16)]
    return vecs


def tick_probe(parent, mutant, n_inputs, seed=7):
    """Per-tick output traces of parent and mutant on the same input sequence; engine and model."""
    tm = _tm()
    res = {}
    gp = json.loads(subprocess.run([RSV, "graph", parent], capture_output=True, text=True).stdout)
    gm = json.loads(subprocess.run([RSV, "graph", mutant], capture_output=True, text=True).stdout)

    def bound(g):
        try:
            return tm.settle_bound(g)
        except (ValueError, KeyError):
            return 40
    bp, bm = bound(gp), bound(gm)
    hold = max(bp, bm) + 4
    vecs = probe_sequence(n_inputs, hold, seed)
    seq = [v for v in vecs for _ in range(hold)]
    res.update(settle_bound_parent=bp, settle_bound_mutant=bm, hold=hold, blocks=len(vecs))
    try:
        tp = lamp_trace(tm.engine_trace(parent, seq, "redstone"))
        tmu = lamp_trace(tm.engine_trace(mutant, seq, "redstone"))
    except RuntimeError as e:
        res["engine_error"] = str(e)[:160]
        return res
    diff = [i for i, (p, q) in enumerate(zip(tp, tmu)) if p != q]
    sp, sm = settle_ticks(tp, hold), settle_ticks(tmu, hold)
    per = 2 * hold
    final_diff = sum(1 for b in range(len(tp) // per) if tp[(b + 1) * per - 1] != tmu[(b + 1) * per - 1])
    res["engine"] = {"trace_differs": bool(diff), "differing_ticks": len(diff), "ticks": len(tp),
                     "blocks_with_final_state_diff": final_diff,
                     "first_diff_block": diff[0] // per if diff else None,
                     "first_diff_rt_after_change": (diff[0] % per) // 2 if diff else None,
                     "settle_shift_max": max((abs(p - q) for p, q in zip(sp, sm)), default=0),
                     "settle_last_parent": max(sp), "settle_last_mutant": max(sm)}
    try:
        traces = []
        for lay, g in ((parent, gp), (mutant, gm)):
            G = tm.Graph(g)
            init = tm.init_state(G, tm.engine_trace(lay, [0], "redstone"))
            rows = tm.run_model(tm.make_model("staged", G, init), seq)
            traces.append([snap[0] for row in rows for snap in row])
        mdiff = [i for i, (p, q) in enumerate(zip(*traces)) if p != q]
        res["model"] = {"trace_differs": bool(mdiff), "differing_ticks": len(mdiff)}
    except (ValueError, KeyError) as e:
        res["model_error"] = str(e)[:120]
    return res


# ----------------------------------------------------------------------------- run

BASE_METHODS = ["random", "struct1", "struct2", "cosim", "bitsim", "bitsim_full", "abc_cec", "proof"]


def run_baselines(lay, spec, top, kwork, n, methods):
    """The methods of tools/baselines.py on the funnel's kept work dir (same miter, same AIG)."""
    import baselines as bl
    res = {}
    if "random" in methods:
        res["random"], _ = bl.engine_check(lay, spec, top, kwork, random_only=True)
    for name, tier in (("struct1", 1), ("struct2", 2)):
        if name in methods:
            fam = bl.structured(n, tier)
            vecs = sorted(set(v for vs in fam.values() for v in vs))
            res[name], _ = bl.engine_check(lay, spec, top, kwork, vectors=vecs, families=fam)
    if "cosim" in methods:
        res["cosim"], _ = bl.engine_check(lay, spec, top, kwork)
    if "bitsim" in methods and n <= bl.BITSIM_MAX:
        res["bitsim"] = bl.m_bitsim(kwork)
    if "bitsim_full" in methods and n <= bl.FULLCOUNT_MAX:
        r = bl.m_bitsim(kwork, stop_first=False)
        if r["verdict"] in ("detect", "pass"):
            r["p_detect_random4096"] = 1 - (1 - r["failing_seen"] / 2 ** r["inputs"]) ** 4096
        res["bitsim_full"] = r
    if "abc_cec" in methods:
        res["abc_cec"] = bl.m_abc(kwork, "abc_cec")
    if "proof" in methods:
        res["proof"] = bl.m_proof(kwork)
    return res


def top_of(spec):
    return re.search(r"module\s+(\w+)", open(spec).read()).group(1)


def gate_record(rep):
    st = rep["stages"]
    first = next((k for k, v in st.items() if not v["ok"]), None)
    rec = {"verdict": rep["verdict"], "first_fail": first,
           "failing_stages": [k for k, v in st.items() if not v["ok"]],
           "stage_time_s": {k: v["time_s"] for k, v in st.items()}}
    if first:
        rec["first_fail_msg"] = st[first].get("msg", "")[:200]
    if "lean" in st:
        rec["lean_route"] = st["lean"].get("route")
    if "certify" in st and st["certify"]["ok"]:
        rec["checkers"] = sorted(st["certify"].get("checkers", {}))
    cos = st.get("cosim_redstone", {})
    rec["cosim_tests_vs_spec_pass"] = cos.get("tests_vs_spec_pass")
    rec["cosim_exhaustive"] = cos.get("exhaustive")
    rec["cosim_vectors"] = cos.get("vectors")
    m = rep.get("metrics") or {}
    rec["metrics"] = {k: m.get(k) for k in ("blocks", "max_settle_ticks", "glitches", "critical_path_rt")}
    if first in ("extract", "subset", "ports"):
        rec["class"] = "invalid"
    elif rep["verdict"] == "ACCEPT":
        rec["class"] = "accept"
    elif st.get("prove", {}).get("ok"):
        rec["class"] = "proved_but_rejected"
    else:
        rec["class"] = "reject"
    return rec


def truth_of(methods, n):
    """Does the mutant compute the spec in steady state? (label, basis) or (None, reason)."""
    if n <= 16 and "cosim" in methods and methods["cosim"].get("verdict") in ("pass", "detect"):
        c = methods["cosim"]
        return ("differs" if c["failing"] else "unsettled" if c["unsettled"] else "equal"), "exhaustive engine run"
    b = methods.get("bitsim", {})
    if b.get("verdict") in ("pass", "detect"):
        return ("differs" if b["verdict"] == "detect" else "equal"), "exhaustive bit-simulation of the miter"
    return None, "no exhaustive method finished"


def job(args):
    m, opts = args
    parent = os.path.join(ROOT, m["parent"])
    circ = circuit_of(parent)
    spec = os.path.join(ROOT, "circuits", circ, "spec.v")
    top = top_of(spec)
    work = tempfile.mkdtemp(dir=opts["scratch"], prefix="w_")
    rec = {k: m[k] for k in ("id", "parent", "class", "family", "desc", "ndiff", "single_block_space", "edits")}
    rec["circuit"] = circ
    try:
        lay = os.path.join(work, "mutant.rsl")
        open(lay, "w").write(materialise(m))
        kw = os.path.join(work, "k")
        out = os.path.join(work, "gate.json")
        t = time.perf_counter()
        subprocess.run([sys.executable, VERIFY, lay, "--spec", spec, "--top", top, "--keep", kw, "--json", out],
                       capture_output=True, text=True, timeout=opts["timeout"])
        rec["gate_wall_s"] = round(time.perf_counter() - t, 2)
        if not os.path.exists(out):
            rec["gate"] = {"class": "crash"}
            return rec
        rep = json.load(open(out))
        rec["gate"] = g = gate_record(rep)
        n = len(json.load(open(os.path.join(kw, "graph.json")))["inputs"]) if os.path.exists(os.path.join(kw, "graph.json")) else None
        rec["n_inputs"] = n
        if g["class"] != "invalid" and opts["baselines"]:
            rec["methods"] = run_baselines(lay, spec, top, kw, n, opts["methods"])
            rec["truth"], rec["truth_basis"] = truth_of(rec["methods"], n)
        if g["class"] == "accept" and opts["tick"]:
            rec["tick"] = tick_probe(parent, lay, n)
    except Exception as e:   # keep the run going; the record says what failed
        rec["error"] = repr(e)[:300]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return rec


def job_wrapper(args):
    m, opts = args
    p = os.path.join(opts["state"], m["id"] + ".json")
    if os.path.exists(p):
        return json.load(open(p))
    r = job(args)
    json.dump(r, open(p + ".tmp", "w"))
    os.replace(p + ".tmp", p)
    return r


def cmd_run(a):
    man = json.load(open(a.manifest))
    ms = man["mutants"]
    if a.only_circuit:
        ms = [m for m in ms if circuit_of(os.path.join(ROOT, m["parent"])) in a.only_circuit]
    if a.limit:
        ms = ms[:a.limit]
    scratch = tempfile.mkdtemp(prefix="mw_")
    state = a.state or os.path.join(scratch, "state")
    os.makedirs(state, exist_ok=True)
    opts = {"scratch": scratch, "state": state, "baselines": not a.no_baselines, "tick": not a.no_tick,
            "methods": a.methods or BASE_METHODS, "timeout": a.timeout}
    # controls: the parents through the same pipeline (must be ACCEPT with a silent tick probe)
    parents = sorted({m["parent"] for m in ms})
    ctrl = [{"id": f"control.{circuit_of(p)}.{os.path.splitext(os.path.basename(p))[0]}", "parent": p,
             "class": "control", "family": "control", "desc": "unmodified parent (padded to a rectangle)",
             "edits": [], "ndiff": 0, "single_block_space": False} for p in parents]
    t0 = time.time()
    load0 = os.getloadavg()
    with mp.Pool(a.jobs) as pool:
        recs = []
        for i, r in enumerate(pool.imap_unordered(job_wrapper, [(m, opts) for m in ctrl + ms], chunksize=1)):
            recs.append(r)
            if (i + 1) % 25 == 0:
                print(f"{i + 1}/{len(ctrl) + len(ms)} done, {time.time() - t0:.0f} s", flush=True)
    shutil.rmtree(scratch, ignore_errors=True)
    order = {m["id"]: i for i, m in enumerate(ctrl + ms)}
    recs.sort(key=lambda r: order[r["id"]])
    env = {"jobs": a.jobs, "wall_s": round(time.time() - t0, 1), "load_start": [round(x, 2) for x in load0],
           "load_end": [round(x, 2) for x in os.getloadavg()], "ncpu": os.cpu_count(),
           "manifest_seed": man["seed"], "per_class": man["per_class"], "methods": opts["methods"]}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump({"env": env, "records": recs}, open(a.out, "w"), indent=1)
    print(f"wrote {a.out}: {len(recs)} records in {env['wall_s']} s")


# ----------------------------------------------------------------------------- summary

def pct(k, n):
    return f"{100 * k / n:.0f}%" if n else "-"


def retick_job(args):
    r, man = args
    m = man.get(r["id"])
    parent = os.path.join(ROOT, r["parent"])
    work = tempfile.mkdtemp(prefix="rt_")
    try:
        lay = os.path.join(work, "mutant.rsl")
        if m is None:
            head, grids = read_layout(parent)
            open(lay, "w").write(write_layout(head, grids))
        else:
            open(lay, "w").write(materialise(m))
        r = dict(r)
        r["tick_v1"] = r["tick"]
        r["tick"] = tick_probe(parent, lay, r["n_inputs"])
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return r


def cmd_retick(a):
    """Recompute the tick probe (current probe_sequence) for the ACCEPTed records of a results file; keeps the old one as tick_v1."""
    d = json.load(open(a.results))
    man = {m["id"]: m for m in json.load(open(a.manifest))["mutants"]}
    todo = [r for r in d["records"] if "tick" in r and "tick_v1" not in r]
    with mp.Pool(a.jobs) as pool:
        new = {r["id"]: r for r in pool.imap_unordered(retick_job, [(r, man) for r in todo], chunksize=1)}
    d["records"] = [new.get(r["id"], r) for r in d["records"]]
    d["env"]["tick_probe"] = "v2: walking-one over up to 24 inputs, all-high, walking-zero, 16 random; tick_v1 keeps the first probe"
    json.dump(d, open(a.out or a.results, "w"), indent=1)
    print(f"reticked {len(new)} records")


def cmd_allpairs(a):
    """Tick probe over every ordered pair of input vectors (2^n x 2^n settled transitions); n <= 6."""
    man = {m["id"]: m for m in json.load(open(a.manifest))["mutants"]}
    for mid in a.ids:
        m = man[mid]
        parent = os.path.join(ROOT, m["parent"])
        n = len(json.loads(subprocess.run([RSV, "graph", parent], capture_output=True, text=True).stdout)["inputs"])
        if n > 6:
            print(f"{mid}: {n} inputs, too many for all pairs")
            continue
        work = tempfile.mkdtemp(prefix="ap_")
        lay = os.path.join(work, "mutant.rsl")
        open(lay, "w").write(materialise(m))
        orig = globals()["probe_sequence"]
        globals()["probe_sequence"] = lambda n, hold, seed, v1=False: [x for u in range(1 << n) for v in range(1 << n) for x in (u, v)]
        try:
            r = tick_probe(parent, lay, n)
        finally:
            globals()["probe_sequence"] = orig
            shutil.rmtree(work, ignore_errors=True)
        e = r.get("engine", {})
        print(f"{mid}: {m['desc']}: engine trace differs {e.get('trace_differs')} ({e.get('differing_ticks')} of {e.get('ticks')} ticks), "
              f"model differs {r.get('model', {}).get('trace_differs')}, settle bounds {r['settle_bound_parent']}/{r['settle_bound_mutant']}", flush=True)


def cmd_summary(a):
    d = json.load(open(a.results))
    recs = [r for r in d["records"] if r["class"] != "control"]
    ctrl = [r for r in d["records"] if r["class"] == "control"]
    lines = []

    def gclass(r):
        return r.get("gate", {}).get("class", "crash")
    out = {"n": len(recs), "env": d["env"]}
    out["controls"] = [{"id": r["id"], "gate": gclass(r), "tick_engine_differs": r.get("tick", {}).get("engine", {}).get("trace_differs"),
                        "tick_model_differs": r.get("tick", {}).get("model", {}).get("trace_differs")} for r in ctrl]
    # per class
    per = collections.OrderedDict()
    for cls in CLASSES:
        rs = [r for r in recs if r["class"] == cls]
        if not rs:
            continue
        acc = [r for r in rs if gclass(r) == "accept"]
        rej = [r for r in rs if gclass(r) in ("reject", "proved_but_rejected")]
        inv = [r for r in rs if gclass(r) == "invalid"]
        wrong = [r for r in acc if r.get("truth") == "differs"]
        false_rej = [r for r in rej if r.get("truth") == "equal"]
        per[cls] = {"family": FAMILY[cls], "n": len(rs), "accept": len(acc), "reject": len(rej), "invalid": len(inv),
                    "crash": sum(1 for r in rs if gclass(r) == "crash" or "error" in r),
                    "wrong_accept": len(wrong), "false_reject": len(false_rej),
                    "accept_tick_engine_diff": sum(1 for r in acc if r.get("tick", {}).get("engine", {}).get("trace_differs")),
                    "accept_tick_model_diff": sum(1 for r in acc if r.get("tick", {}).get("model", {}).get("trace_differs")),
                    "single_block_space": sum(1 for r in rs if r["single_block_space"])}
    out["per_class"] = per
    fam = collections.OrderedDict()
    for f in ("wire", "component", "timing", "port"):
        rs = [r for r in recs if r["family"] == f]
        acc = [r for r in rs if gclass(r) == "accept"]
        fam[f] = {"n": len(rs), "accept": len(acc), "reject": sum(1 for r in rs if gclass(r) in ("reject", "proved_but_rejected")),
                  "invalid": sum(1 for r in rs if gclass(r) == "invalid"),
                  "wrong_accept": sum(1 for r in acc if r.get("truth") == "differs"),
                  "accept_tick_engine_diff": sum(1 for r in acc if r.get("tick", {}).get("engine", {}).get("trace_differs"))}
    out["per_family"] = fam
    # per layout
    lay = collections.OrderedDict()
    for p in sorted({r["parent"] for r in recs}):
        rs = [r for r in recs if r["parent"] == p]
        lay[p] = {"n": len(rs), "n_inputs": next((r.get("n_inputs") for r in rs if r.get("n_inputs")), None),
                  "accept": sum(1 for r in rs if gclass(r) == "accept"),
                  "reject": sum(1 for r in rs if gclass(r) in ("reject", "proved_but_rejected")),
                  "invalid": sum(1 for r in rs if gclass(r) == "invalid"),
                  "wrong_accept": sum(1 for r in rs if gclass(r) == "accept" and r.get("truth") == "differs")}
    out["per_layout"] = lay
    # baselines on the refuted mutants (funnel REJECT, ground truth differs)
    kill = [r for r in recs if gclass(r) in ("reject", "proved_but_rejected") and r.get("truth") == "differs"]
    meth = ["random", "struct1", "struct2", "cosim", "bitsim", "abc_cec", "proof"]
    bl = {}
    for grp, sel in (("all", kill), ("narrow (<=16 inputs)", [r for r in kill if r["n_inputs"] <= 16]),
                     ("wide (>16 inputs)", [r for r in kill if r["n_inputs"] > 16])):
        bl[grp] = {"n": len(sel)}
        for mth in meth:
            bl[grp][mth] = sum(1 for r in sel if r.get("methods", {}).get(mth, {}).get("verdict") == "detect")
    out["baselines_on_refuted"] = bl
    # weak bugs: refuted by the funnel but missed by the random-vector baseline / by cosim
    out["missed"] = {mth: [r["id"] for r in kill if r.get("methods", {}).get(mth, {}).get("verdict") == "pass"] for mth in ("random", "struct1", "struct2", "cosim")}
    # funnel vs ground truth
    conf = collections.Counter((gclass(r), r.get("truth")) for r in recs)
    out["confusion"] = {f"{k[0]}/{k[1]}": v for k, v in sorted(conf.items(), key=str)}
    # the funnel's redundant stages on rejected mutants
    fs = collections.Counter()
    for r in recs:
        if gclass(r) in ("reject", "proved_but_rejected"):
            fs[tuple(r["gate"]["failing_stages"])] += 1
    out["failing_stage_sets"] = {"+".join(k): v for k, v in fs.most_common()}
    # timing
    tacc = [r for r in recs if gclass(r) == "accept" and "tick" in r]
    out["timing"] = {
        "accepted_probed": len(tacc),
        "engine_differs": sum(1 for r in tacc if r["tick"].get("engine", {}).get("trace_differs")),
        "model_differs": sum(1 for r in tacc if r["tick"].get("model", {}).get("trace_differs")),
        "engine_only": sum(1 for r in tacc if r["tick"].get("engine", {}).get("trace_differs") and not r["tick"].get("model", {}).get("trace_differs")),
        "model_only": sum(1 for r in tacc if r["tick"].get("model", {}).get("trace_differs") and not r["tick"].get("engine", {}).get("trace_differs")),
        "engine_differs_first_probe": sum(1 for r in tacc if r.get("tick_v1", {}).get("engine", {}).get("trace_differs")),
        "settle_bound_changed": sum(1 for r in tacc if r["tick"]["settle_bound_parent"] != r["tick"]["settle_bound_mutant"]),
        "errors": sum(1 for r in tacc if "engine_error" in r["tick"] or "model_error" in r["tick"])}
    os.makedirs(a.out_dir, exist_ok=True)
    json.dump(out, open(os.path.join(a.out_dir, "summary.json"), "w"), indent=1)
    lines.append(f"# exp-mut2: independent wire and timing mutants ({len(recs)} mutants, {len(lay)} layouts)\n")
    lines.append("| class | family | mutants | ACCEPT | REJECT | invalid | wrong ACCEPT | false REJECT | ACCEPT with tick diff (engine/model) | in single-block space |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for k, v in per.items():
        lines.append(f"| {k} | {v['family']} | {v['n']} | {v['accept']} | {v['reject']} | {v['invalid']} | {v['wrong_accept']} | "
                     f"{v['false_reject']} | {v['accept_tick_engine_diff']}/{v['accept_tick_model_diff']} | {v['single_block_space']} |")
    lines.append("\n| layout | inputs | mutants | ACCEPT | REJECT | invalid | wrong ACCEPT |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for k, v in lay.items():
        lines.append(f"| {k} | {v['n_inputs']} | {v['n']} | {v['accept']} | {v['reject']} | {v['invalid']} | {v['wrong_accept']} |")
    lines.append("\nBaselines on refuted mutants (funnel REJECT and ground truth differs): detected / total\n")
    lines.append("| group | n | " + " | ".join(meth) + " |")
    lines.append("|---|---:|" + "---:|" * len(meth))
    for grp, v in bl.items():
        lines.append(f"| {grp} | {v['n']} | " + " | ".join(str(v[m_]) for m_ in meth) + " |")
    lines.append("\nTiming probe on ACCEPTed mutants: " + json.dumps(out["timing"]))
    open(os.path.join(a.out_dir, "summary.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gen")
    g.add_argument("layouts", nargs="+")
    g.add_argument("--seed", type=int, default=1)
    g.add_argument("--per-class", type=int, default=8)
    g.add_argument("--override", nargs="*", default=[], metavar="CLASS=N", help="per-class cap for single classes")
    g.add_argument("--out", default=os.path.join(ROOT, "results", "exp_mut2", "manifest.json"))
    s = sub.add_parser("show")
    s.add_argument("manifest")
    s.add_argument("id")
    r = sub.add_parser("run")
    r.add_argument("manifest")
    r.add_argument("--jobs", type=int, default=6)
    r.add_argument("--state")
    r.add_argument("--methods", nargs="*")
    r.add_argument("--no-baselines", action="store_true")
    r.add_argument("--no-tick", action="store_true")
    r.add_argument("--only-circuit", nargs="*")
    r.add_argument("--limit", type=int)
    r.add_argument("--timeout", type=int, default=3600)
    r.add_argument("--out", default=os.path.join(ROOT, "results", "exp_mut2", "results.json"))
    m = sub.add_parser("summary")
    m.add_argument("results")
    m.add_argument("--out-dir", default=os.path.join(ROOT, "results", "exp_mut2"))
    t = sub.add_parser("retick")
    t.add_argument("results")
    t.add_argument("--manifest", default=os.path.join(ROOT, "results", "exp_mut2", "manifest.json"))
    t.add_argument("--jobs", type=int, default=6)
    t.add_argument("--out")
    p = sub.add_parser("allpairs")
    p.add_argument("ids", nargs="+")
    p.add_argument("--manifest", default=os.path.join(ROOT, "results", "exp_mut2", "manifest.json"))
    a = ap.parse_args()
    {"gen": cmd_gen, "show": cmd_show, "run": cmd_run, "summary": cmd_summary, "retick": cmd_retick, "allpairs": cmd_allpairs}[a.cmd](a)


if __name__ == "__main__":
    main()
