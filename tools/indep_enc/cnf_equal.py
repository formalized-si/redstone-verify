#!/usr/bin/env python3
"""Decide whether two DIMACS CNF files are equal, and if not, how they differ.

    python3 tools/indep_enc/cnf_equal.py A.cnf B.cnf [--json] [--show N]
                                         [--false-var-a V] [--false-var-b V]

Levels (each implies the ones below it):

  exact        same header (variables, clause count) AND the same clauses in the same order with
               the same literal order inside every clause.
  multiset     same header AND the same MULTISET of clauses, where a clause is its sorted literal
               tuple.  Only the order of clauses and of literals inside clauses may differ.
  dedup_set    the same SET of clauses, where a clause is a frozenset of literals (duplicate
               clauses and duplicate literals inside a clause are ignored).  Header ignored.
  normalized   (only with --false-var-a/-b) equal as SETS of clauses after eliminating a "constant
               false" variable: the clauses satisfied by -V (this includes the unit clause (-V)
               itself) are dropped, the literal V is deleted from the other clauses, tautologies
               and repeated literals are cleaned, and repeated clauses count once (see
               normalise()).  This compares two encodings that treat constants differently.
  different    none of the above.

The verdict is the strongest level that holds ("exact" > "multiset" > "dedup_set" >
"normalized" > "different"); the report also lists counts of differences by kind:

  header_vars, header_clauses   the header numbers differ
  declared_count_wrong_a/b      the file's declared clause count is not the clauses it holds
  clause_order                  1 if the clause sequences differ only in order (else 0)
  literal_order_clauses         clauses that match a clause of the other file only after
                                sorting their literals
  multiplicity                  sum over clauses present in both of |count_a - count_b|
  only_in_a, only_in_b          clauses (after the sorted-tuple match) with no counterpart
  sign_flip_pairs               an only_in_a and an only_in_b clause over the same variables
  var_substituted_pairs         ... over the same literals except one variable replaced
  missing_a, extra_b            only_in_a / only_in_b left after those pairings
  first_position_diff           index and content of the first clause position that differs

Exit status: 0 exact, 1 multiset (order-only difference), 2 anything weaker, 3 unreadable file.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import parse_dimacs  # noqa: E402

LEVELS = ["exact", "multiset", "dedup_set", "normalized", "different"]


def _sorted_key(c):
    return tuple(sorted(c))


def normalise(clauses, false_var=None):
    """Normal form for the `normalized` level: a SET of frozenset clauses.

    If false_var is given, its value is fixed to False first (unit propagation of the unit clause
    (-false_var) that an encoder using a constant variable writes): clauses containing -false_var
    are dropped, the literal false_var is deleted from the others.  Then tautologies are dropped,
    repeated literals collapse (frozenset) and repeated clauses count once (set)."""
    out = set()
    for c in clauses:
        lits = set(c)
        if false_var is not None:
            if -false_var in lits:
                continue  # satisfied by v = False
            lits.discard(false_var)
        if any(-x in lits for x in lits):
            continue  # tautology
        out.add(frozenset(lits))
    return out


def compare(path_a, path_b, false_var_a=None, false_var_b=None, show=5):
    va, ca, cla = parse_dimacs(path_a)
    vb, cb, clb = parse_dimacs(path_b)
    rep = {
        "a": str(path_a), "b": str(path_b),
        "header_a": [va, ca], "header_b": [vb, cb],
        "clauses_a": len(cla), "clauses_b": len(clb),
    }
    header_equal = (va, ca) == (vb, cb)
    kinds = {
        "header_vars": int(va != vb),
        "header_clauses": int(ca != cb),
        "declared_count_wrong_a": int(ca != len(cla)),
        "declared_count_wrong_b": int(cb != len(clb)),
    }
    exact = header_equal and cla == clb
    sa = Counter(_sorted_key(c) for c in cla)
    sb = Counter(_sorted_key(c) for c in clb)
    multiset = header_equal and sa == sb
    dedup = {frozenset(c) for c in cla} == {frozenset(c) for c in clb}

    normalized = False
    norm_diff = None
    if false_var_a is not None or false_var_b is not None:
        na, nb = normalise(cla, false_var_a), normalise(clb, false_var_b)
        normalized = na == nb
        norm_diff = {"clauses_a": len(na), "clauses_b": len(nb),
                     "only_in_a": len(na - nb), "only_in_b": len(nb - na),
                     "examples_only_in_a": [sorted(c, key=abs) for c in sorted(na - nb, key=sorted)[:show]],
                     "examples_only_in_b": [sorted(c, key=abs) for c in sorted(nb - na, key=sorted)[:show]]}

    if exact:
        verdict = "exact"
    elif multiset:
        verdict = "multiset"
    elif dedup:
        verdict = "dedup_set"
    elif normalized:
        verdict = "normalized"
    else:
        verdict = "different"

    # ---- counts by kind
    kinds["clause_order"] = int(sa == sb and cla != clb)
    # literal-order: clauses of A whose exact tuple has no exact match in B but whose sorted
    # tuple has a match
    ea, eb = Counter(cla), Counter(clb)
    only_exact_a = ea - eb
    only_exact_b = eb - ea
    lo_a = sum(n for c, n in only_exact_a.items() if sb[_sorted_key(c)] > 0)
    kinds["literal_order_clauses"] = lo_a
    mult = 0
    for k in set(sa) & set(sb):
        mult += abs(sa[k] - sb[k])
    kinds["multiplicity"] = mult
    rest_a = sa - sb
    rest_b = sb - sa
    only_a = [k for k in rest_a if sb[k] == 0]
    only_b = [k for k in rest_b if sa[k] == 0]
    kinds["only_in_a"] = sum(rest_a[k] for k in only_a)
    kinds["only_in_b"] = sum(rest_b[k] for k in only_b)

    # pairings of the leftovers, to name the kind of discrepancy
    used_b = set()
    by_vars = {}
    for k in only_b:
        by_vars.setdefault(frozenset(abs(x) for x in k), []).append(k)
    flips = []
    left_a = []
    for k in only_a:
        cand = [q for q in by_vars.get(frozenset(abs(x) for x in k), []) if q not in used_b]
        if cand:
            used_b.add(cand[0])
            flips.append((k, cand[0]))
        else:
            left_a.append(k)
    by_drop = {}
    for q in only_b:
        if q in used_b:
            continue
        for i in range(len(q)):
            by_drop.setdefault(q[:i] + q[i + 1:], []).append(q)
    subs = []
    left_a2 = []
    for k in left_a:
        found = None
        for i in range(len(k)):
            for q in by_drop.get(k[:i] + k[i + 1:], []):
                if q not in used_b and len(q) == len(k):
                    found = q
                    break
            if found:
                break
        if found:
            used_b.add(found)
            subs.append((k, found))
        else:
            left_a2.append(k)
    kinds["sign_flip_pairs"] = len(flips)
    kinds["var_substituted_pairs"] = len(subs)
    kinds["missing_a"] = len(left_a2)
    kinds["extra_b"] = len([q for q in only_b if q not in used_b])

    first_pos = None
    for i in range(min(len(cla), len(clb))):
        if cla[i] != clb[i]:
            first_pos = {"index": i, "a": list(cla[i]), "b": list(clb[i])}
            break
    if first_pos is None and len(cla) != len(clb):
        n = min(len(cla), len(clb))
        first_pos = {"index": n, "a": list(cla[n]) if len(cla) > n else None,
                     "b": list(clb[n]) if len(clb) > n else None}

    rep.update({
        "exact": exact, "multiset": multiset, "dedup_set": dedup,
        "normalized": normalized, "normalized_diff": norm_diff, "verdict": verdict,
        "kinds": kinds, "first_position_diff": first_pos,
        "examples": {
            "only_in_a": [list(k) for k in only_a[:show]],
            "only_in_b": [list(k) for k in only_b[:show]],
            "sign_flip": [[list(x), list(y)] for x, y in flips[:show]],
            "var_substituted": [[list(x), list(y)] for x, y in subs[:show]],
        },
    })
    return rep


EXIT = {"exact": 0, "multiset": 1}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--show", type=int, default=5, help="examples to print per kind")
    ap.add_argument("--false-var-a", type=int, default=None,
                    help="variable of A that is a constant-false variable (level `normalized`)")
    ap.add_argument("--false-var-b", type=int, default=None)
    args = ap.parse_args(argv)
    try:
        rep = compare(args.a, args.b, args.false_var_a, args.false_var_b, args.show)
    except (OSError, ValueError) as e:
        print(f"cnf_equal: {e}", file=sys.stderr)
        return 3
    if args.json:
        print(json.dumps(rep, indent=1))
    else:
        print(f"A {rep['a']}: p cnf {rep['header_a'][0]} {rep['header_a'][1]}, "
              f"{rep['clauses_a']} clauses")
        print(f"B {rep['b']}: p cnf {rep['header_b'][0]} {rep['header_b'][1]}, "
              f"{rep['clauses_b']} clauses")
        print(f"verdict: {rep['verdict']}   (exact={rep['exact']} multiset={rep['multiset']} "
              f"dedup_set={rep['dedup_set']} normalized={rep['normalized']})")
        if rep["normalized_diff"]:
            nd = rep["normalized_diff"]
            print(f"after eliminating the constant variable: {nd['clauses_a']} vs {nd['clauses_b']} "
                  f"distinct clauses, only in A {nd['only_in_a']}, only in B {nd['only_in_b']}")
            for k in ("examples_only_in_a", "examples_only_in_b"):
                if nd[k]:
                    print(f"  {k}: {nd[k]}")
        nz = {k: v for k, v in rep["kinds"].items() if v}
        if nz:
            print("differences by kind: " + ", ".join(f"{k}={v}" for k, v in nz.items()))
        if rep["first_position_diff"]:
            print(f"first differing clause position: {rep['first_position_diff']}")
        for name, ex in rep["examples"].items():
            if ex:
                print(f"  {name}: {ex}")
    return EXIT.get(rep["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
