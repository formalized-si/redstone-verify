#!/usr/bin/env python3
"""Mutation test of cnf_equal.py: does the equality checker catch injected encoder bugs?

Base CNFs are produced by the Rust encoder from (a) the three sample miters in
results/bundles_example/ and (b) random AIGs.  Each base is mutated in the ways a buggy encoder
could go wrong:

  drop_clause          one clause missing
  flip_sign            one literal of one clause has the wrong sign
  swap_vars_local      inside ONE clause a variable is replaced by another variable
  swap_vars_global     two variables exchanged in every clause (a renumbering slip)
  duplicate_clause     one clause written twice
  overwrite_clause     one clause replaced by a copy of another (clause count unchanged)
  change_unit          the goal unit clause asserts another literal
  drop_unit            the goal unit clause missing
  extra_literal        one clause gets an additional literal (weakened)
  header_vars          the header variable count is off by one
  header_count         the header clause count is wrong (clauses untouched)

and each of them is written twice: once with the header clause count fixed up to the new number of
clauses and once with the old number left in place.  Benign transformations must NOT be reported as
different:

  shuffle_clauses      exact = False, verdict multiset
  shuffle_literals     exact = False, verdict multiset
  identity             exact

Ground truth for "is the mutant really different" comes from a deliberately naive oracle
(sorted list of sorted tuples plus the header), independent of cnf_equal.compare.

    python3 tools/indep_enc/test_cnf_equal.py [--seeds N] [--json OUT.json]
"""
import argparse
import json
import random
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import REPO, ensure_binary, parse_dimacs, random_aig, run_rust, write_dimacs  # noqa
import cnf_equal  # noqa: E402

BUG_KINDS = ["drop_clause", "flip_sign", "swap_vars_local", "swap_vars_global",
             "duplicate_clause", "overwrite_clause", "change_unit", "drop_unit",
             "extra_literal", "header_vars", "header_count"]
BENIGN_KINDS = ["shuffle_clauses", "shuffle_literals", "identity"]


def oracle_equal(a, b):
    """Naive ground truth: same header and same multiset of clauses up to order."""
    (va, ca, cla), (vb, cb, clb) = a, b
    return (va, ca) == (vb, cb) and sorted(sorted(c) for c in cla) == sorted(sorted(c) for c in clb)


def mutate(kind, base, rng):
    """Return (nv, declared, clauses) or None if the mutation does not apply."""
    nv, nc, cl = base
    cl = [tuple(c) for c in cl]
    if kind == "identity":
        return nv, nc, cl
    if kind == "shuffle_clauses":
        cl = cl[:]
        rng.shuffle(cl)
        return nv, nc, cl
    if kind == "shuffle_literals":
        cl = [tuple(rng.sample(c, len(c))) for c in cl]
        return nv, nc, cl
    if kind == "header_vars":
        return nv + 1, nc, cl
    if kind == "header_count":
        return nv, nc + rng.choice([-1, 1]), cl
    if not cl:
        return None
    i = rng.randrange(len(cl))
    if kind == "drop_clause":
        return nv, nc, cl[:i] + cl[i + 1:]
    if kind == "drop_unit":
        units = [j for j, c in enumerate(cl) if len(c) == 1]
        if not units:
            return None
        j = units[-1]
        return nv, nc, cl[:j] + cl[j + 1:]
    if kind == "flip_sign":
        cands = [j for j, c in enumerate(cl) if c]
        if not cands:
            return None
        j = rng.choice(cands)
        k = rng.randrange(len(cl[j]))
        c = list(cl[j])
        c[k] = -c[k]
        cl[j] = tuple(c)
        return nv, nc, cl
    if kind == "swap_vars_local":
        for _ in range(50):
            j = rng.randrange(len(cl))
            c = list(cl[j])
            if not c or nv < 2:
                continue
            k = rng.randrange(len(c))
            new = rng.randint(1, nv)
            if new in map(abs, c):
                continue
            c[k] = new if c[k] > 0 else -new
            cl[j] = tuple(c)
            return nv, nc, cl
        return None
    if kind == "swap_vars_global":
        if nv < 2:
            return None
        x, y = rng.sample(range(1, nv + 1), 2)
        sw = {x: y, y: x}
        cl = [tuple((sw.get(abs(l), abs(l))) * (1 if l > 0 else -1) for l in c) for c in cl]
        return nv, nc, cl
    if kind == "duplicate_clause":
        return nv, nc, cl + [cl[i]]
    if kind == "overwrite_clause":
        if len(cl) < 2:
            return None
        j = rng.randrange(len(cl))
        cl[i] = cl[j]
        return nv, nc, cl
    if kind == "change_unit":
        units = [j for j, c in enumerate(cl) if len(c) == 1]
        if not units:
            return None
        j = units[-1]
        old = cl[j][0]
        new = rng.choice([-old, rng.randint(1, max(nv, 1)) * rng.choice([-1, 1])])
        if new == old or nv < 1:
            new = -old
        cl[j] = (new,)
        return nv, nc, cl
    if kind == "extra_literal":
        j = rng.randrange(len(cl))
        c = list(cl[j])
        v = rng.randint(1, max(nv, 1))
        if v in map(abs, c):
            return None
        c.append(v * rng.choice([-1, 1]))
        cl[j] = tuple(c)
        return nv, nc, cl
    raise ValueError(kind)


def make_bases(tmp, nrandom, rng):
    bases = []
    for d in sorted((REPO / "results" / "bundles_example").glob("*/miter.aag")):
        out = tmp / (d.parent.name + ".cnf")
        p = run_rust(d, out)
        assert p.returncode == 0, p.stderr
        bases.append((d.parent.name, parse_dimacs(out)))
    for i in range(nrandom):
        a = random_aig(rng, max_ands=25)
        f = tmp / f"r{i}.aag"
        f.write_text(a.to_aag())
        out = tmp / f"r{i}.cnf"
        p = run_rust(f, out)
        assert p.returncode == 0, p.stderr
        bases.append((f"random{i}", parse_dimacs(out)))
    return bases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=25, help="mutants per (kind, base)")
    ap.add_argument("--random-bases", type=int, default=6)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    ensure_binary()
    rng = random.Random(4242)
    stats = defaultdict(lambda: defaultdict(int))
    problems = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bases = make_bases(tmp, args.random_bases, rng)
        fa = tmp / "a.cnf"
        fb = tmp / "b.cnf"
        for name, base in bases:
            write_dimacs(fa, base[0], base[2], declared=base[1])
            for kind in BUG_KINDS + BENIGN_KINDS:
                for s in range(args.seeds):
                    m = mutate(kind, base, rng)
                    if m is None:
                        stats[kind]["not_applicable"] += 1
                        continue
                    nv, declared, cl = m
                    variants = [declared]
                    if kind not in ("header_vars", "header_count", "identity", "shuffle_clauses",
                                    "shuffle_literals"):
                        # header fixed up to the new clause count, and header left stale
                        variants = [len(cl), declared]
                    for dv in variants:
                        write_dimacs(fb, nv, cl, declared=dv)
                        truth_equal = oracle_equal(base, parse_dimacs(fb))
                        rep = cnf_equal.compare(fa, fb)
                        got_equal = rep["verdict"] in ("exact", "multiset")
                        st = stats[kind]
                        st["mutants"] += 1
                        if truth_equal:
                            st["equivalent_mutants"] += 1  # e.g. swap of a symmetric pair
                            if not got_equal:
                                st["FALSE_ALARM"] += 1
                                problems.append((kind, name, "false alarm", rep["verdict"]))
                        else:
                            if got_equal:
                                st["MISSED"] += 1
                                problems.append((kind, name, "missed", rep["verdict"]))
                            else:
                                st["killed"] += 1
                                if rep["verdict"] == "dedup_set":
                                    st["killed_only_by_multiset_level"] += 1
                        if kind in BENIGN_KINDS:
                            if kind == "identity" and rep["verdict"] != "exact":
                                st["FALSE_ALARM"] += 1
                                problems.append((kind, name, "identity not exact", rep["verdict"]))
                            if kind != "identity" and rep["verdict"] not in ("exact", "multiset"):
                                st["FALSE_ALARM"] += 1
                                problems.append((kind, name, "benign flagged", rep["verdict"]))
                            if kind != "identity" and rep["exact"] and (
                                    cl != list(base[2])):
                                st["exact_claimed_on_reordered"] += 1
                                problems.append((kind, name, "exact claimed on reordered", ""))
    total_bug = sum(stats[k]["mutants"] - stats[k]["equivalent_mutants"] for k in BUG_KINDS)
    killed = sum(stats[k]["killed"] for k in BUG_KINDS)
    missed = sum(stats[k]["MISSED"] for k in BUG_KINDS)
    false_alarms = sum(stats[k]["FALSE_ALARM"] for k in BUG_KINDS + BENIGN_KINDS)
    print(f"{'kind':18s} {'mutants':>8s} {'equiv':>6s} {'killed':>7s} {'missed':>7s} {'n/a':>5s}")
    for k in BUG_KINDS + BENIGN_KINDS:
        s = stats[k]
        print(f"{k:18s} {s['mutants']:8d} {s['equivalent_mutants']:6d} {s['killed']:7d} "
              f"{s['MISSED']:7d} {s['not_applicable']:5d}")
    print(f"bug mutants that differ from the base: {total_bug}; killed {killed}; missed {missed}; "
          f"false alarms {false_alarms}")
    only_multiset = sum(stats[k]["killed_only_by_multiset_level"] for k in BUG_KINDS)
    print(f"({only_multiset} of the kills are visible only at the multiset level, e.g. duplicated "
          f"clauses: a plain set comparison would have missed them)")
    if args.json:
        Path(args.json).write_text(json.dumps({
            "bases": len(bases), "per_kind": {k: dict(v) for k, v in stats.items()},
            "bug_mutants_different": total_bug, "killed": killed, "missed": missed,
            "false_alarms": false_alarms,
            "kills_only_visible_at_multiset_level": only_multiset,
        }, indent=1))
    if problems or missed or false_alarms or killed != total_bug:
        print("FAIL")
        for p in problems[:20]:
            print("  ", p)
        return 1
    print("PASS: test_cnf_equal")
    return 0


if __name__ == "__main__":
    sys.exit(main())
