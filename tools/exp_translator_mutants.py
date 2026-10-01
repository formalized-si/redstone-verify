#!/usr/bin/env python3
"""Experiment 3: mutation testing of the shared translators (the common-mode question).

Does the verification gate notice a bug in tools/graph2v.py, tools/graph2lean.py, tools/v2lean.py or in
`miter_text` of tools/verify.py? The real files are never touched: every mutant lives in a per-mutant
"shadow tree" (a copy of tools/*.py with one file replaced, everything else symlinked to the worktree).

  exp_translator_mutants.py pool                 write the candidate pool (layouts + pool_candidates.json)
  exp_translator_mutants.py baseline             verdicts and artifact signatures of the unmutated gate
  exp_translator_mutants.py gen TARGET           AST mutants of TARGET (graph2v|graph2lean|v2lean|miter)
  exp_translator_mutants.py run TARGET           run the gate parts on every mutant of TARGET
  exp_translator_mutants.py paired               common-mode mutants (same bug in graph2v and graph2lean)
  exp_translator_mutants.py cover                line coverage of the original translators (survivor triage)
  exp_translator_mutants.py probes               hand-built graph.json guard probes on every graph2v / graph2lean mutant
  exp_translator_mutants.py report               rates, Clopper-Pearson intervals, stage histogram, summary.md

Docs and rerun commands: docs/exp/exp-translators.md.
"""
import argparse
import ast
import collections
import copy
import difflib
import glob
import hashlib
import io
import json
import math
import multiprocessing as mp
import os
import random
import re
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
PY = sys.executable
TARGETS = {"graph2v": "graph2v.py", "graph2lean": "graph2lean.py", "v2lean": "v2lean.py", "miter": "verify.py"}
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
LAYOUT_COPY, SPEC_COPY = "input.rsl", "input_spec.v"
DIFF_ARGS = ["--synthetic", "100", "--layouts", "40", "--seed", "1", "--batch", "50"]
SEED = 20260929


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def rd(path, default=""):
    try:
        return open(path).read()
    except OSError:
        return default


def sh(cmd, cwd=None, timeout=None):
    """Run in its own process group; (rc, stdout, stderr, seconds, timed_out). A timeout kills the group."""
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         start_new_session=True, env=ENV)
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out, err, time.perf_counter() - t0, False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        out, err = p.communicate()
        return -9, out or "", err or "", time.perf_counter() - t0, True


# ---------------------------------------------------------------- statistics

def _cdf(k, n, p):
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_pearson(k, n, alpha=0.05):
    """Exact two-sided (1 - alpha) interval for k successes in n trials (no scipy on the box)."""
    if n == 0:
        return (0.0, 1.0)

    def bis(f, lo=0.0, hi=1.0):
        for _ in range(80):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) else (lo, mid)
        return (lo + hi) / 2
    lower = 0.0 if k == 0 else bis(lambda p: 1 - _cdf(k - 1, n, p) < alpha / 2)   # P(X >= k | p) < alpha/2
    upper = 1.0 if k == n else bis(lambda p: _cdf(k, n, p) > alpha / 2)           # P(X <= k | p) > alpha/2
    return (lower, upper)


# ---------------------------------------------------------------- the AST mutator

INT_KEYS = {"ss", "output_strength", "delay"}
CMP_ALT = {ast.Eq: [ast.NotEq], ast.NotEq: [ast.Eq], ast.Lt: [ast.LtE, ast.Gt], ast.LtE: [ast.Lt, ast.GtE],
           ast.Gt: [ast.GtE, ast.Lt], ast.GtE: [ast.Gt, ast.LtE], ast.Is: [ast.IsNot], ast.IsNot: [ast.Is],
           ast.In: [ast.NotIn], ast.NotIn: [ast.In]}
ARITH_ALT = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.BitAnd: ast.BitOr, ast.BitOr: ast.BitAnd}
NONCOMM = (ast.Sub, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.LShift, ast.RShift)
# operators on the strings the translators emit (Verilog / Lean text); occurrence k of each pattern
STR_RULES = [
    ("STR_DIGIT_INC", re.compile(r"(?<=4'd)\d+"), lambda m: str(int(m.group(0)) + 1)),
    ("STR_DIGIT_DEC", re.compile(r"(?<=4'd)\d+"), lambda m: str(int(m.group(0)) - 1)),
    ("STR_GE_GT", re.compile(r">="), lambda m: ">"),
    ("STR_GT_GE", re.compile(r"(?<![>=<\-])>(?![>=])"), lambda m: ">="),
    ("STR_EQ_NE", re.compile(r"=="), lambda m: "!="),
    ("STR_NE_EQ", re.compile(r"!="), lambda m: "=="),
    ("STR_AND_OR", re.compile(r"(?<!&)&(?!&)"), lambda m: "|"),
    ("STR_OR_AND", re.compile(r"(?<!\|)\|(?!\|)"), lambda m: "&"),
    ("STR_SUB_ADD", re.compile(r" - "), lambda m: " + "),
    ("STR_BRANCH", re.compile(r"\? 4'd15 : 4'd0"), lambda m: "? 4'd0 : 4'd15"),
    ("STR_SAT_MX", re.compile(r"\bsat\("), lambda m: "mx("),
    ("STR_MX_SAT", re.compile(r"\bmx\("), lambda m: "sat("),
    ("STR_TORCH_REPEATER", re.compile(r"\btorch\b"), lambda m: "repeater"),
    ("STR_REPEATER_TORCH", re.compile(r"\brepeater\b"), lambda m: "torch"),
    ("STR_COMPARE_SUBTRACT", re.compile(r"\bcompare\b"), lambda m: "subtract"),
    ("STR_SUBTRACT_COMPARE", re.compile(r"\bsubtract\b"), lambda m: "compare"),
    ("STR_TRUE_FALSE", re.compile(r"\btrue\b"), lambda m: "false"),
    ("STR_FALSE_TRUE", re.compile(r"\bfalse\b"), lambda m: "true"),
]
MSG_NAMES = {"die", "exit", "add_argument", "ArgumentParser"}
MSG_LISTS = {"errors", "errs", "problems"}


def parents_map(tree):
    pm = {}
    for p in ast.walk(tree):
        for c in ast.iter_child_nodes(p):
            pm[c] = p
    return pm


def is_message(node, pm):
    """Error messages, exit codes, argparse setup, docstrings: not translator semantics (not mutated)."""
    n = node
    while n in pm:
        n = pm[n]
        if isinstance(n, ast.Raise):
            return True
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            return True
        if isinstance(n, ast.Call):
            f = n.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            if name in MSG_NAMES:
                return True
            if name == "print" and any(k.arg == "file" for k in n.keywords):
                return True
            if name == "append" and isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) \
                    and f.value.id in MSG_LISTS:
                return True
    return False


def in_main_guard(node, pm):
    n = node
    while n in pm:
        n = pm[n]
        if isinstance(n, ast.If) and isinstance(n.test, ast.Compare) and isinstance(n.test.left, ast.Name) \
                and n.test.left.id == "__name__":
            return True
    return False


def negate(t):
    return t.operand if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not) else ast.UnaryOp(ast.Not(), t)


def plus(e, d):
    return ast.BinOp(e, ast.Add() if d > 0 else ast.Sub(), ast.Constant(1))


def _mk_str(rx, rep, k):
    def f(n):
        ms = list(rx.finditer(n.value))
        m = ms[k]
        return ast.Constant(n.value[:m.start()] + rep(m) + n.value[m.end():])
    return f


def _mk_cmp(i, nop):
    def f(n):
        n.ops[i] = nop()
        return n
    return f


def _swap_cmp(n):
    n.left, n.comparators[0] = n.comparators[0], n.left
    return n


def _swap_binop(n):
    n.left, n.right = n.right, n.left
    return n


def _swap_ifexp(n):
    n.body, n.orelse = n.orelse, n.body
    return n


def _neg_test(n):
    n.test = negate(n.test)
    return n


def _set_attr(attr, fn):
    def f(n):
        setattr(n, attr, fn(getattr(n, attr)))
        return n
    return f


def variants_for(node, parent, field, idx, pm):
    """[(operator name, fn(node) -> replacement node)] for one AST node."""
    V = []
    add = lambda name, fn: V.append((name, fn))  # noqa: E731
    T = type(node)
    if T is ast.Constant:
        v = node.value
        if isinstance(v, bool):
            add("BOOL_FLIP", lambda n: ast.Constant(not n.value))
        elif isinstance(v, int) and not is_message(node, pm):
            add("INT_INC", lambda n: ast.Constant(n.value + 1))
            add("INT_DEC", lambda n: ast.Constant(n.value - 1))
        elif isinstance(v, str) and not is_message(node, pm):
            for name, rx, rep in STR_RULES:
                for k in range(len(list(rx.finditer(v)))):
                    add(name, _mk_str(rx, rep, k))
    elif T is ast.Compare:
        for i, op in enumerate(node.ops):
            for nop in CMP_ALT.get(type(op), []):
                add("CMP_FLIP", _mk_cmp(i, nop))
        if len(node.ops) == 1 and type(node.ops[0]) in (ast.Lt, ast.LtE, ast.Gt, ast.GtE):
            add("OPERAND_SWAP", _swap_cmp)
    elif T is ast.BoolOp:
        add("BOOL_SWAP", _set_attr("op", lambda o: ast.Or() if isinstance(o, ast.And) else ast.And()))
    elif T is ast.UnaryOp and isinstance(node.op, ast.Not):
        add("NOT_REMOVE", lambda n: n.operand)
    elif T is ast.BinOp:
        if type(node.op) in ARITH_ALT:
            add("ARITH_SWAP", _set_attr("op", lambda o: ARITH_ALT[type(o)]()))
        if type(node.op) in NONCOMM:
            add("OPERAND_SWAP", _swap_binop)
    elif T is ast.IfExp:
        add("OPERAND_SWAP", _swap_ifexp)
        add("IF_NEG", _neg_test)
    elif T in (ast.If, ast.While) and not in_main_guard(node, pm):
        add("IF_NEG", _neg_test)
    elif T is ast.Slice:
        for b in ("lower", "upper"):
            e = getattr(node, b)
            if e is not None and not isinstance(e, ast.Constant):
                add("SLICE_OFF", _set_attr(b, lambda x: plus(x, 1)))
                add("SLICE_OFF", _set_attr(b, lambda x: plus(x, -1)))
    elif T is ast.Subscript and isinstance(node.slice, ast.Constant) and node.slice.value in INT_KEYS \
            and isinstance(node.ctx, ast.Load):
        add("STRENGTH_OFF", lambda n: plus(n, 1))
        add("STRENGTH_OFF", lambda n: plus(n, -1))
    elif T is ast.Call:
        f = node.func
        name = f.id if isinstance(f, ast.Name) else ""
        if name == "range":
            for i, a in enumerate(node.args):
                if not isinstance(a, ast.Constant):
                    def mk(i, d):
                        def g(n):
                            n.args[i] = plus(n.args[i], d)
                            return n
                        return g
                    add("RANGE_OFF", mk(i, 1))
                    add("RANGE_OFF", mk(i, -1))
        elif name in ("min", "max"):
            add("MINMAX_SWAP", _set_attr("func", lambda x: ast.Name("max" if x.id == "min" else "min", ast.Load())))
        elif name in ("any", "all"):
            add("ANYALL_SWAP", _set_attr("func", lambda x: ast.Name("all" if x.id == "any" else "any", ast.Load())))
        elif name == "sorted" and not any(k.arg == "reverse" for k in node.keywords):
            def rev(n):
                n.keywords.append(ast.keyword("reverse", ast.Constant(True)))
                return n
            add("SORT_REV", rev)
        elif isinstance(f, ast.Attribute) and f.attr == "get" and node.args \
                and isinstance(node.args[0], ast.Constant) and node.args[0].value in INT_KEYS:
            add("STRENGTH_OFF", lambda n: plus(n, 1))
            add("STRENGTH_OFF", lambda n: plus(n, -1))
    elif T is ast.Return and node.value is not None:
        v = node.value
        boolish = isinstance(v, (ast.Compare, ast.BoolOp)) or (isinstance(v, ast.Constant) and isinstance(v.value, bool)) \
            or (isinstance(v, ast.UnaryOp) and isinstance(v.op, ast.Not))
        numeric = isinstance(v, ast.BinOp) or (isinstance(v, ast.Call) and isinstance(v.func, ast.Name)
                                               and v.func.id in ("min", "max", "int", "len", "sum"))
        if boolish:
            add("RET_NEG", _set_attr("value", negate))
        elif numeric:
            add("RET_NEG", _set_attr("value", lambda x: ast.UnaryOp(ast.USub(), x)))
    if field == "ifs" and isinstance(parent, ast.comprehension):
        add("IF_NEG", negate)
    if idx is not None and field in ("body", "orelse", "finalbody") and isinstance(node, ast.stmt) \
            and not in_main_guard(node, pm):
        deletable = isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Return, ast.If, ast.For,
                                      ast.While, ast.Raise, ast.Delete))
        if isinstance(node, ast.Expr) and not isinstance(node.value, ast.Constant):
            v = node.value
            stderr_print = isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "print" \
                and any(k.arg == "file" for k in v.keywords)
            deletable = not stderr_print
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Name) \
                and node.test.left.id == "__name__":
            deletable = False
        if deletable:
            add("STMT_DELETE", lambda n: ast.Pass())
    return V


def enumerate_sites(tree, root=None):
    """All (operator, node, parent, field, idx, fn) in a fixed pre-order: the index k names a mutant."""
    pm = parents_map(tree)
    out = []

    def walk(node, parent, field, idx):
        for name, fn in variants_for(node, parent, field, idx, pm):
            out.append((name, node, parent, field, idx, fn))
        for f, v in ast.iter_fields(node):
            if isinstance(v, list):
                for i, c in enumerate(v):
                    if isinstance(c, ast.AST):
                        walk(c, node, f, i)
            elif isinstance(v, ast.AST):
                walk(v, node, f, None)
    walk(root or tree, None, None, None)
    return out, pm


def stmt_range(node, pm):
    n = node
    while not isinstance(n, ast.stmt) and n in pm:
        n = pm[n]
    if not isinstance(n, ast.stmt):
        return (getattr(node, "lineno", 0),) * 2
    compound = isinstance(n, (ast.If, ast.For, ast.While, ast.With, ast.Try, ast.FunctionDef, ast.ClassDef))
    return (n.lineno, n.lineno if compound else n.end_lineno)


def target_source(target):
    return open(os.path.join(TOOLS, TARGETS[target])).read()


def parse_target(src, target):
    tree = ast.parse(src)
    root = None
    if target == "miter":
        root = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "miter_text")
    return tree, root


def render(src, target, tree, root):
    if target == "miter":
        lines = src.split("\n")
        return "\n".join(lines[:root.lineno - 1] + ast.unparse(root).split("\n") + lines[root.end_lineno:])
    return ast.unparse(tree) + "\n"


def norm(src, target):
    tree, root = parse_target(src, target)
    return ast.unparse(root if root is not None else tree)


def mutate_source(src, target, k):
    """Source text of mutant k (identity for k = None)."""
    tree, root = parse_target(src, target)
    if k is not None:
        cands, _ = enumerate_sites(tree, root)
        _, node, parent, field, idx, fn = cands[k]
        new = fn(node)
        if idx is None:
            setattr(parent, field, new)
        else:
            getattr(parent, field)[idx] = new
    return render(src, target, tree, root)


def gen_mutants(target, n, seed):
    src = target_source(target)
    tree, root = parse_target(src, target)
    cands, pm = enumerate_sites(tree, root)
    orig_norm = ast.unparse(root if root is not None else tree)
    order = list(range(len(cands)))
    random.Random(seed).shuffle(order)
    seen = {sha(orig_norm)}
    out, invalid, dup = [], 0, 0
    for k in order:
        if len(out) >= n:
            break
        name, node, *_ = cands[k]
        try:
            text = mutate_source(src, target, k)
            compile(text, "<mutant>", "exec")
            mn = norm(text, target)
        except Exception:
            invalid += 1
            continue
        h = sha(mn)
        if h in seen:
            dup += 1
            continue
        seen.add(h)
        d = list(difflib.unified_diff(orig_norm.splitlines(), mn.splitlines(), lineterm="", n=0))[2:]
        rng = stmt_range(node, pm)
        out.append({"id": len(out) + 1, "kind": "ast", "k": k, "op": name, "line": getattr(node, "lineno", 0),
                    "stmt": list(rng), "diff": [x for x in d if not x.startswith("@@")][:10], "sha": h[:16]})
    return out, {"sites_x_variants": len(cands), "invalid": invalid, "duplicate": dup, "accepted": len(out)}


# text mutants: known-bad controls (the gate must notice them) and paired common-mode bugs
CONTROLS = {
    "graph2v": [
        ("ctl_torch_polarity", "== 4'd0) ? 4'd15 : 4'd0", "!= 4'd0) ? 4'd15 : 4'd0"),
        ("ctl_link_distance", "sat({s}, 4'd{e['ss']})", "sat({s}, 4'd{e['ss'] + 1})"),
        ("ctl_compare_gt", "({b} >= {s}) ? {b} : 4'd0", "({b} > {s}) ? {b} : 4'd0"),
    ],
    "graph2lean": [
        ("ctl_side_inverted", "{'true' if e['side'] else 'false'}", "{'false' if e['side'] else 'true'}"),
        ("ctl_link_distance", "⟨{e['src']}, {e['ss']}, ", "⟨{e['src']}, {e['ss'] + 1}, "),
        ("ctl_mode_swapped", "f\".comparator .{n['params']['mode']}\"",
         "f\".comparator .{'compare' if n['params']['mode'] == 'subtract' else 'subtract'}\""),
    ],
    "v2lean": [
        ("ctl_lit_negated", "(\"!\" if l & 1 else \"\")", "(\"\" if l & 1 else \"!\")"),
        ("ctl_and_to_or", "{lit(a)} && {lit(b)}", "{lit(a)} || {lit(b)}"),
    ],
    "miter": [
        ("ctl_eq_not_ne", "(_rsv_g_{o} != _rsv_i_{o})", "(_rsv_g_{o} == _rsv_i_{o})"),
        ("ctl_vacuous_miter", "\" | \".join(f\"(_rsv_g_{o} != _rsv_i_{o})\" for o in outs)", "\"1'b0\""),
    ],
}
# (name, why, {file: (old, new)}): the same bug in both translators
PAIRED = [
    ("ss_plus1", "every link distance one larger", {
        "graph2v": ("return s if e[\"ss\"] == 0 else f\"sat({s}, 4'd{e['ss']})\"", "return f\"sat({s}, 4'd{e['ss'] + 1})\""),
        "graph2lean": ("⟨{e['src']}, {e['ss']}, ", "⟨{e['src']}, {e['ss'] + 1}, ")}),
    ("ss_minus1", "every link distance one smaller (floor 0)", {
        "graph2v": ("return s if e[\"ss\"] == 0 else f\"sat({s}, 4'd{e['ss']})\"",
                    "return s if e[\"ss\"] <= 1 else f\"sat({s}, 4'd{e['ss'] - 1})\""),
        "graph2lean": ("⟨{e['src']}, {e['ss']}, ", "⟨{e['src']}, {max(e['ss'] - 1, 0)}, ")}),
    ("side_dropped", "side flags ignored: side inputs read as base inputs", {
        "graph2v": ("base = [e for e in n[\"inputs\"] if not e[\"side\"]]\n        side = [e for e in n[\"inputs\"] if e[\"side\"]]",
                    "base = list(n[\"inputs\"])\n        side = []"),
        "graph2lean": ("{'true' if e['side'] else 'false'}", "false")}),
    ("side_swapped", "side flags inverted: base inputs read as side inputs and back", {
        "graph2v": ("base = [e for e in n[\"inputs\"] if not e[\"side\"]]\n        side = [e for e in n[\"inputs\"] if e[\"side\"]]",
                    "base = [e for e in n[\"inputs\"] if e[\"side\"]]\n        side = [e for e in n[\"inputs\"] if not e[\"side\"]]"),
        "graph2lean": ("{'true' if e['side'] else 'false'}", "{'false' if e['side'] else 'true'}")}),
    ("cmp_mode_swapped", "comparator modes exchanged", {
        "graph2v": ("if n[\"params\"][\"mode\"] == \"compare\":", "if n[\"params\"][\"mode\"] == \"subtract\":"),
        "graph2lean": ("f\".comparator .{n['params']['mode']}\"",
                       "f\".comparator .{'compare' if n['params']['mode'] == 'subtract' else 'subtract'}\"")}),
    ("torch_as_repeater", "torch read as repeater", {
        "graph2v": ("== 4'd0) ? 4'd15 : 4'd0", "!= 4'd0) ? 4'd15 : 4'd0"),
        "graph2lean": ("\"torch\": \".torch\"", "\"torch\": \".repeater\"")}),
    ("locking_check_removed", "repeater locking (side input) accepted", {
        "graph2v": ("if t == \"repeater\" and any(i[\"side\"] for i in n[\"inputs\"]):", "if False:"),
        "graph2lean": ("if t == \"repeater\" and any(e[\"side\"] for e in n[\"inputs\"]):", "if False:")}),
    ("far_input_check_removed", "comparator container reading accepted", {
        "graph2v": ("if t == \"comparator\" and n[\"params\"][\"far_input\"] is not None:", "if False:"),
        "graph2lean": ("if t == \"comparator\" and n[\"params\"].get(\"far_input\") is not None:", "if False:")}),
    ("observer_threshold", "non-wire observer output means strength > 1", {
        "graph2v": ("L.append(f\"  assign {o} = n{out_of[o]} != 4'd0;\")",
                    "hi = o in observers and nodes[out_of[o]]['type'] != 'wire'\n        "
                    "L.append(f\"  assign {o} = n{out_of[o]} {'>' if hi else '!='} 4'd{1 if hi else 0};\")"),
        "graph2lean": ("[{\"src\": i, \"ss\": 0, \"side\": False}]", "[{\"src\": i, \"ss\": 1, \"side\": False}]")}),
    ("comparator_first_base", "comparator reads only its first base link", {
        "graph2v": ("b, s = maxof(base), maxof(side)", "b, s = maxof(base[:1]), maxof(side)"),
        "graph2lean": ("ed = \", \".join(edge(e) for e in n[\"inputs\"])",
                       "ed = \", \".join(edge(e) for e in (([e for e in n[\"inputs\"] if not e[\"side\"]][:1] + "
                       "[e for e in n[\"inputs\"] if e[\"side\"]]) if n[\"type\"] == \"comparator\" else n[\"inputs\"]))")}),
]


def text_replace(src, old, new):
    if src.count(old) != 1:
        raise SystemExit(f"snippet occurs {src.count(old)} times, expected 1: {old!r}")
    return src.replace(old, new)


def mutant_source(target, rec):
    src = target_source(target)
    if rec["kind"] == "identity":
        return mutate_source(src, target, None)
    if rec["kind"] == "control":
        return text_replace(src, rec["old"], rec["new"])
    return mutate_source(src, target, rec["k"])


# ---------------------------------------------------------------- shadow trees

def make_shadow(path, replaced):
    """path/tools = copies of tools/*.py (with `replaced` {filename: text}); every other top-level entry
    is a symlink into the worktree. verify.py and lean/Tools/diff_semantics.py locate their ROOT from
    their own path without resolving symlinks, so all tools run against the shadow's tools."""
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(os.path.join(path, "tools"))
    for e in os.listdir(TOOLS):
        p = os.path.join(TOOLS, e)
        if e == "__pycache__":
            continue
        if os.path.isfile(p):
            shutil.copy(p, os.path.join(path, "tools", e))
        else:
            os.symlink(p, os.path.join(path, "tools", e))
    for f, text in replaced.items():
        open(os.path.join(path, "tools", f), "w").write(text)
    for e in os.listdir(ROOT):
        if e in ("tools", ".git", ".claude", ".remote"):
            continue
        os.symlink(os.path.join(ROOT, e), os.path.join(path, e))
    return path


# ---------------------------------------------------------------- one gate run, signatures

def verify_run(tools_dir, layout, spec, top, work, timeout):
    rj = work + ".report.json"
    for p in (rj,):
        if os.path.exists(p):
            os.remove(p)
    rc, out, err, secs, to = sh([PY, os.path.join(tools_dir, "verify.py"), layout, "--spec", spec, "--top", top,
                                 "--keep", work, "--json", rj], timeout=timeout)
    rep = json.load(open(rj)) if os.path.exists(rj) else None
    if rep is None:
        return {"verdict": "TIMEOUT" if to else "CRASH", "stages": {}, "msgs": {"driver": (err or out)[-200:]},
                "first_fail": None, "secs": round(secs, 2), "timeout": to}
    st = rep["stages"]
    first = next((k for k, v in st.items() if not v["ok"]), None)
    return {"verdict": rep["verdict"], "stages": {k: v["ok"] for k, v in st.items()},
            "msgs": {k: (v.get("msg") or "")[:160] for k, v in st.items() if not v["ok"]},
            "first_fail": first, "secs": round(secs, 2), "timeout": False,
            "route": st.get("lean", {}).get("route")}


def g2v_sig(tools_dir, wd):
    tmp = tempfile.mkdtemp(prefix="tmsig_")
    try:
        shutil.copy(os.path.join(wd, "graph.json"), tmp)
        rc, out, err, *_ = sh([PY, os.path.join(tools_dir, "graph2v.py"), "graph.json", "rs_impl", "meta.json"], cwd=tmp,
                              timeout=60)
        return [rc, sha(out), sha(rd(os.path.join(tmp, "meta.json")))]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def g2l_sig(tools_dir, wd, top, route):
    tmp = tempfile.mkdtemp(prefix="tmsig_")
    try:
        for f in ("graph.json", "spec.lean"):
            shutil.copy(os.path.join(wd, f), tmp)
        rc, out, err, *_ = sh([PY, os.path.join(tools_dir, "graph2lean.py"), "graph.json", "--spec", "v2lean",
                               "--spec-ref", f"V2L.«{top}».spec", "--name", "cert", "--source", LAYOUT_COPY,
                               "--prelude", "spec.lean", "--route", route, "--print-axioms", "-o", "cert.lean"],
                              cwd=tmp, timeout=60)
        return [rc, sha(rd(os.path.join(tmp, "cert.lean")))]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def v2l_sig(tools_dir, spec_path, top):
    tmp = tempfile.mkdtemp(prefix="tmsig_")
    try:
        shutil.copy(spec_path, os.path.join(tmp, SPEC_COPY))
        rc, out, err, *_ = sh([PY, os.path.join(tools_dir, "v2lean.py"), SPEC_COPY, "--top", top, "--no-header", "--ns",
                               f"V2L.«{top}»", "--work", "v2lean", "--source", SPEC_COPY, "-o", "spec.lean"],
                              cwd=tmp, timeout=120)
        return [rc, sha(rd(os.path.join(tmp, "spec.lean")))]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def miter_ports(miter_text_):
    head = re.search(r"module _rsv_miter\((.*?)\);", miter_text_).group(1)
    ins = re.findall(r"input (\w+)", head)
    outs = re.findall(r"^  wire _rsv_g_(\w+), _rsv_i_\1;$", miter_text_, re.M)
    return ins, outs


def miter_fn(tools_dir):
    """The miter_text function of a shadow's verify.py, executed in isolation."""
    src = open(os.path.join(tools_dir, "verify.py")).read()
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "miter_text")
    ns = {}
    exec(compile(ast.Module([fn], []), "<miter_text>", "exec"), ns)
    return ns["miter_text"]


def lean_run(tools_dir, wd, top, n_inputs, timeout):
    """The lean stage of the shadow's verify.py on a private copy of a baseline work dir."""
    tmp = tempfile.mkdtemp(prefix="tmlean_")
    try:
        for f in ("graph.json", SPEC_COPY, LAYOUT_COPY):
            if os.path.exists(os.path.join(wd, f)):
                shutil.copy(os.path.join(wd, f), tmp)
        rc, out, err, secs, to = sh([PY, os.path.abspath(__file__), "_lean", os.path.dirname(tools_dir), tmp, top,
                                     str(n_inputs)], timeout=timeout)
        try:
            r = json.loads(out.strip().splitlines()[-1])
        except (ValueError, IndexError):
            r = {"ok": False, "msg": ("timeout" if to else "driver: " + (err or out)[-160:]), "route": None}
        return {"verdict": "REJECT" if not r["ok"] else "ACCEPT?", "stages": {"lean": r["ok"]},
                "msgs": {} if r["ok"] else {"lean": r["msg"][:160]}, "first_fail": None if r["ok"] else "lean",
                "secs": round(secs, 2), "timeout": to, "route": r.get("route")}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def handspec_run(tools_dir, root, wd, top, route, timeout):
    """The tools/lean_verify.py path: graph2lean against the hand-written Specs.<top> (no v2lean, no Yosys)."""
    tmp = tempfile.mkdtemp(prefix="tmhand_")
    try:
        shutil.copy(os.path.join(wd, "graph.json"), tmp)
        rc, out, err, secs, to = sh([PY, os.path.join(tools_dir, "graph2lean.py"), "graph.json", "--spec", top,
                                     "--name", "cert", "--source", LAYOUT_COPY, "-o", "cert.lean"], cwd=tmp, timeout=120)
        if rc or not os.path.isfile(os.path.join(tmp, "cert.lean")):
            return {"ok": False, "msg": f"graph2lean exit {rc}: " + err.strip()[-120:], "loud": True}
        rc, out, err, secs, to = sh(["lake", "env", "lean", os.path.join(tmp, "cert.lean")],
                                    cwd=os.path.join(root, "lean"), timeout=timeout)
        o = out + err
        errors = [l for l in o.splitlines() if ": error" in l or l.startswith("error")]
        ok = rc == 0 and not errors and "sorry" not in o and not to
        why = "" if ok else (errors[0] if errors else (o.strip().splitlines() or [f"rc={rc}"])[-1])[:160]
        return {"ok": ok, "msg": why, "secs": round(secs, 1), "timeout": to}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cmd__lean(a):
    sys.path.insert(0, os.path.join(a.shadow, "tools"))
    import verify  # noqa: E402
    ok, msg, info = verify.lean_stage(a.work, a.top, int(a.n))
    print(json.dumps({"ok": ok, "msg": msg, "route": info.get("route")}))


def diff_run(shadow, timeout):
    rc, out, err, secs, to = sh([PY, os.path.join(shadow, "lean", "Tools", "diff_semantics.py")] + DIFF_ARGS,
                                timeout=timeout)
    stats = None
    m = re.search(r"\{[^{}]*\}\s*$", out, re.S)
    if m:
        try:
            stats = json.loads(m.group(0))
        except ValueError:
            pass
    first = next((l for l in out.splitlines() if l.startswith("MISMATCH")), None) or \
        next((l for l in reversed((err or "").splitlines()) if l.strip()), "")
    return {"rc": rc, "timeout": to, "secs": round(secs, 1), "stats": stats, "first": first[:200]}


# ---------------------------------------------------------------- v2lean regression (as check_v2lean.py)

LOCAL = {"not1", "and2", "nand2", "xor2", "xnor2", "imply2", "mux2", "maj3", "half_adder", "full_adder",
         "dec2to4", "c17", "or17", "or24", "or32", "and24", "and32", "add4", "eq8", "mul2", "mul3"}


def reg_text(text, top, kernel_max=10):
    """The eq_hand theorem of tools/check_v2lean.py appended to a v2lean output -> (lean text, route)."""
    n = len(re.search(r"inputs := \[(.*)\]", text).group(1).split(","))
    wide = re.fullmatch(r"(or|and)\d+", top)
    if top in LOCAL and "theorem spec_local" in text and n <= kernel_max:
        route = "kernel"
        proof = "  ⟨rfl, rfl, Spec.eval_eq_of_check spec_local Specs." + top + "_local rfl (by decide +kernel)⟩"
    elif wide:
        route = "kernel-ac"
        fold = "anyN, Bool.false_or" if wide.group(1) == "or" else "allN, Bool.true_and"
        proof = ("  ⟨rfl, rfl, by\n    intro x\n    simp only [spec, f, Specs." + top + ", Specs." + fold +
                 ", List.cons.injEq, and_true,\n      Bool.not_and, Bool.not_not, Bool.and_assoc, Bool.or_assoc]\n"
                 "    ac_rfl⟩")
    else:
        route = "bv_decide"
        proof = "  ⟨rfl, rfl, by\n    intro x\n    simp only [rs_simp, spec, Specs." + top + "]\n    bv_decide⟩"
    text = text.replace("import Redstone\n", "import Redstone\nimport Redstone.SpecEq\n", 1)
    if text.count(f"end V2L.{top}\n") != 1:
        raise ValueError("unexpected v2lean output")
    text = text.replace(f"end V2L.{top}\n", (
        f"theorem eq_hand : spec.inputs = Specs.{top}.inputs ∧ spec.outputs = Specs.{top}.outputs ∧\n"
        f"    ∀ x, spec.eval x = Specs.{top}.eval x :=\n{proof}\n\nend V2L.{top}\n"))
    return text, route


def reg_spec(tools_dir, spec_rel, top):
    """(rc, v2lean output text) with check_v2lean.py's command line."""
    rc, out, err, *_ = sh([PY, os.path.join(tools_dir, "v2lean.py"), os.path.join(ROOT, spec_rel), "--top", top,
                           "--source", spec_rel, "--ns", f"V2L.{top}"], timeout=120)
    return rc, out


def reg_lean(shadow, text, top, timeout):
    tmp = tempfile.mkdtemp(prefix="tmreg_")
    try:
        text, route = reg_text(text, top)
        p = os.path.join(tmp, f"{top}.lean")
        open(p, "w").write(text)
        rc, out, err, secs, to = sh(["lake", "env", "lean", p], cwd=os.path.join(shadow, "lean"), timeout=timeout)
        o = out + err
        ok = rc == 0 and "error" not in o and "sorry" not in o
        return {"ok": ok, "route": route, "secs": round(secs, 1), "timeout": to}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def all_specs():
    rows = {}
    for spec in sorted(glob.glob(os.path.join(ROOT, "circuits", "*", "spec.v"))):
        top = re.search(r"^\s*module\s+([A-Za-z_][A-Za-z0-9_]*)", open(spec).read(), re.M).group(1)
        rows.setdefault(top, os.path.relpath(spec, ROOT))
    return rows


# ---------------------------------------------------------------- pool

ACCEPTED = [("not", "seed"), ("and2", "seed"), ("and2", "cand_comparator"), ("imply2", "cand_levers_on_blocks"),
            ("mux2", "cand_comparators"), ("xor2", "cand_comparators"), ("xor2", "cand_agent"),
            ("half_adder", "cand_comparators"), ("dec2to4", "cand_comparators"), ("c17", "cand_comparators"),
            ("c17", "seed"), ("maj3", "cand_comparators"), ("full_adder", "cand_comparators"), ("add4", "seed"),
            ("or17", "seed"), ("mul2", "seed")]
REFUTED_BASES = [("not", "seed"), ("and2", "cand_comparator"), ("mux2", "cand_comparators"),
                 ("xor2", "cand_comparators"), ("half_adder", "cand_comparators"), ("dec2to4", "cand_comparators"),
                 ("c17", "cand_comparators"), ("maj3", "cand_comparators"), ("full_adder", "cand_comparators"),
                 ("imply2", "cand_levers_on_blocks")]
SHIPPED = ["and2", "mul2", "add4", "or17"]
# Observer layouts (epoch 1): no shipped .rsl has an `@name` token. Each is a shipped layout with the lamp
# `O:y` replaced (one text edit); candidates that the baseline gate does not ACCEPT are dropped.
OBS_EDITS = [
    ("obs_not_wire", "not/seed", "w O:y", "w@y", "wire observed after the torch"),
    ("obs_not_torch", "not/seed", "tE w O:y", "tE@y . .", "torch observed"),
    ("obs_and2_wire", "and2/seed", "tE w O:y", "tE w@y .", "wire observed after the last torch"),
    ("obs_and2_torch", "and2/seed", "tE w O:y", "tE@y . .", "last torch observed"),
    ("obs_and2c_wire", "and2/cand_comparator", "sE w O:y", "sE w@y .", "wire observed after the comparator"),
    ("obs_and2c_cmp", "and2/cand_comparator", "sE w O:y", "sE@y . .", "comparator observed"),
    ("obs_xor2_wire", "xor2/cand_comparators", "O:y", "w@y", "wire with two comparator links observed"),
    ("obs_mux2_wire", "mux2/cand_comparators", "O:y", "w@y", "wire with two comparator links observed"),
]
OBS_HAND = [  # (id, note, layout text); spec results/exp_translators/pool/buf1.v
    ("obs_buf_repeater", "repeater observed", "name: obs_buf_repeater\nlayer\nL:a w r1E@y\n"),
    ("obs_buf_repeater2", "repeater directly behind the lever, observed", "name: obs_buf_repeater2\nlayer\nL:a r1E@y\n"),
]


def spec_top(spec_path):
    return re.search(r"^\s*module\s+([A-Za-z_][A-Za-z0-9_]*)", open(spec_path).read(), re.M).group(1)


def cmd_pool(a):
    import mutate
    pd = os.path.join(OUT, "pool")
    os.makedirs(pd, exist_ok=True)
    open(os.path.join(pd, "buf1.v"), "w").write("module buf1(input a, output y);\n  assign y = a;\nendmodule\n")
    cands = []
    for c, l in ACCEPTED:
        sp = f"circuits/{c}/spec.v"
        cands.append({"id": f"A_{c}_{l}", "role": "accepted", "circuit": c, "top": spec_top(os.path.join(ROOT, sp)),
                      "layout": f"circuits/{c}/{l}.rsl", "spec": sp, "note": "shipped layout"})
    for oid, base, old, new, note in OBS_EDITS:
        c = base.split("/")[0]
        text = open(os.path.join(ROOT, "circuits", base + ".rsl")).read()
        if text.count(old) != 1:
            sys.exit(f"{oid}: {old!r} occurs {text.count(old)} times in {base}")
        rel = f"results/exp_translators/pool/{oid}.rsl"
        open(os.path.join(ROOT, rel), "w").write(text.replace(old, new))
        cands.append({"id": "A_" + oid, "role": "accepted", "circuit": c, "top": spec_top(os.path.join(ROOT, f"circuits/{c}/spec.v")),
                      "layout": rel, "spec": f"circuits/{c}/spec.v", "note": f"observer output ({note}); {base}: {old} -> {new}"})
    for oid, note, text in OBS_HAND:
        rel = f"results/exp_translators/pool/{oid}.rsl"
        open(os.path.join(ROOT, rel), "w").write(text)
        cands.append({"id": "A_" + oid, "role": "accepted", "circuit": "buf1", "top": "buf1", "layout": rel,
                      "spec": "results/exp_translators/pool/buf1.v", "note": f"observer output ({note})"})
    for c, l in REFUTED_BASES:
        base = os.path.join(ROOT, "circuits", c, l + ".rsl")
        head, layers = mutate.parse(base)
        ms = list(mutate.mutants(layers))
        random.Random(f"{SEED}/{c}/{l}").shuffle(ms)
        for j, (li, z, x, alt) in enumerate(ms[:a.candidates]):
            ls = copy.deepcopy(layers)
            old = ls[li][z][x]
            ls[li][z][x] = alt
            rel = f"results/exp_translators/pool/R_{c}_{l}_{j}.rsl"
            open(os.path.join(ROOT, rel), "w").write(mutate.render(head, ls))
            cands.append({"id": f"R_{c}_{l}_{j}", "role": "refuted", "circuit": c, "group": f"{c}/{l}",
                          "top": spec_top(os.path.join(ROOT, f"circuits/{c}/spec.v")), "layout": rel,
                          "spec": f"circuits/{c}/spec.v", "note": f"cell {li},{z},{x}: {old} -> {alt}",
                          "generated": True})
    for c in SHIPPED:
        for p in sorted(glob.glob(os.path.join(ROOT, "circuits", c, "mutants", "*.rsl"))):
            cands.append({"id": f"S_{c}_{os.path.basename(p)[:-4]}", "role": "refuted", "circuit": c, "group": "shipped",
                          "top": spec_top(os.path.join(ROOT, f"circuits/{c}/spec.v")),
                          "layout": os.path.relpath(p, ROOT), "spec": f"circuits/{c}/spec.v", "note": "shipped mutant",
                          "shipped": True})
    json.dump(cands, open(os.path.join(OUT, "pool_candidates.json"), "w"), indent=1)
    print(len(cands), "candidates")


def base_one(job):
    c, workroot, timeout = job
    wd = os.path.join(workroot, "base", c["id"])
    shutil.rmtree(wd, ignore_errors=True)
    r = verify_run(TOOLS, os.path.join(ROOT, c["layout"]), os.path.join(ROOT, c["spec"]), c["top"], wd, timeout)
    e = dict(c, workdir=wd, **{"verdict": r["verdict"], "stages": r["stages"], "msgs": r["msgs"],
                                "first_fail": r["first_fail"], "secs": r["secs"], "route": r.get("route")})
    sig = {}
    st = r["stages"]
    if "subset" in st:
        sig["g2v"] = g2v_sig(TOOLS, wd)
    if "prove" in st or "certify" in st:
        mv = rd(os.path.join(wd, "miter.v"))
        ins, outs = miter_ports(mv)
        e["miter_ports"] = [ins, outs]
        sig["miter"] = sha(mv)
    if "lean" in st and os.path.exists(os.path.join(wd, "spec.lean")):
        sig["v2l"] = [0, sha(rd(os.path.join(wd, "spec.lean")))]
        if os.path.exists(os.path.join(wd, "cert.lean")):
            sig["g2l"] = g2l_sig(TOOLS, wd, c["top"], r["route"])
        e["n_inputs"] = len(json.load(open(os.path.join(wd, "graph.json")))["inputs"])
        if c["top"] in LOCAL and "g2l" in sig:
            e["handspec"] = handspec_run(TOOLS, ROOT, wd, c["top"], r["route"], timeout)
    if os.path.exists(os.path.join(wd, "graph.json")):
        g = json.load(open(os.path.join(wd, "graph.json")))
        types = {n["id"]: n["type"] for n in g["nodes"]}
        e["obs_types"] = sorted({types.get(i) for i in g.get("observers", {}).values()})
        e["node_types"] = sorted(set(types.values()))
    e["sig"] = sig
    return e


def reg_one(job):
    top, rel, timeout = job
    rc, text = reg_spec(TOOLS, rel, top)
    if rc:
        return top, {"spec": rel, "ok": False, "sha": None}
    r = reg_lean(ROOT, text, top, timeout)
    return top, dict(r, spec=rel, sha=sha(text))


def pick_regression(n, max_gates=400):
    """n specs spread over the AND-gate counts of the mechanical specs (check_v2lean.py runs all of them)."""
    rows = []
    for top, rel in sorted(all_specs().items()):
        rc, text = reg_spec(TOOLS, rel, top)
        m = re.search(r"(\d+) AND gates", text) if rc == 0 else None
        if m and int(m.group(1)) <= max_gates:
            rows.append((int(m.group(1)), top, rel))
    rows.sort()
    step = max(len(rows) / n, 1)
    return [(t, r) for _, t, r in [rows[int(i * step)] for i in range(min(n, len(rows)))]]


def cmd_baseline(a):
    os.makedirs(OUT, exist_ok=True)
    cands = json.load(open(a.pool))
    with mp.Pool(a.jobs) as p:
        rows = p.map(base_one, [(c, a.workroot, a.timeout) for c in cands], chunksize=1)
    by_group = collections.defaultdict(list)
    for e in rows:
        e["selected"] = False
        if e["role"] == "accepted":
            e["selected"] = e["verdict"] == "ACCEPT"
            if not e["selected"]:
                print("DROP accepted candidate (not ACCEPT):", e["id"], e["verdict"], e["first_fail"])
        elif e.get("shipped"):
            if e["verdict"] == "ACCEPT":
                sys.exit(f"gate broken: shipped mutant {e['id']} is accepted (docs/RULES.md rule 4)")
            e["selected"] = e["first_fail"] not in ("extract",)
        elif e["verdict"] == "ACCEPT":
            e["role"], e["selected"] = "accepted", True
            e["note"] += " (generated single-cell variant that the gate accepts)"
        else:
            by_group[e["group"]].append(e)
    for g, es in sorted(by_group.items()):
        killed = [e for e in es if e["verdict"] == "REJECT" and e["first_fail"] == "prove"][:2]
        sub = [e for e in es if e["verdict"] == "REJECT" and e["first_fail"] == "subset"][:1]
        for e in killed + sub:
            e["selected"] = True
    with mp.Pool(a.jobs) as p:
        reg = dict(p.map(reg_one, [(t, r, 300) for t, r in pick_regression(12)], chunksize=1))
    d = diff_run(ROOT, 900)
    out = {"created": time.strftime("%Y-%m-%d %H:%M"), "layouts": rows, "regression": reg, "differential": d,
           "diff_args": DIFF_ARGS}
    json.dump(out, open(os.path.join(a.out, "baseline.json"), "w"), indent=1)
    sel = [e for e in rows if e["selected"]]
    print(f"pool: {sum(e['role'] == 'accepted' for e in sel)} accepted, {sum(e['role'] == 'refuted' for e in sel)} refuted; "
          f"regression {sum(v['ok'] for v in reg.values())}/{len(reg)} equal; differential rc={d['rc']} {d['stats']}")


def load_base(a):
    b = json.load(open(os.path.join(a.out, "baseline.json")))
    return b, [e for e in b["layouts"] if e["selected"]]


# ---------------------------------------------------------------- campaigns

def reached(target, e):
    st = e["stages"]
    return {"graph2v": "subset" in st, "graph2lean": "lean" in st and "g2l" in e["sig"],
            "v2lean": "lean" in st and "v2l" in e["sig"], "miter": "prove" in st}[target]


def eval_mutant(job):
    target, rec, base, pool, cfg = job
    mid = rec["id"]
    shadow = os.path.join(cfg["shadow_root"], f"exp-tm-{target}-{mid}")
    res = {"id": mid, "layouts": {}, "unchanged": [], "not_reached": []}
    try:
        text = mutant_source(target, rec)
        make_shadow(shadow, {TARGETS[target]: text})
        st = os.path.join(shadow, "tools")
        if target == "miter":
            try:
                mfn = miter_fn(st)
            except Exception as ex:   # noqa: BLE001
                res["load_error"] = repr(ex)[:200]
                mfn = None
        v2l_cache = {}
        for e in pool:
            if not reached(target, e):
                res["not_reached"].append(e["id"])
                continue
            wd = e["workdir"]
            if cfg["noprune"]:
                changed = True
            elif target == "graph2v":
                changed = g2v_sig(st, wd) != e["sig"]["g2v"]
            elif target == "graph2lean":
                changed = g2l_sig(st, wd, e["top"], e["route"]) != e["sig"]["g2l"]
            elif target == "v2lean":
                if e["top"] not in v2l_cache:
                    v2l_cache[e["top"]] = v2l_sig(st, os.path.join(wd, SPEC_COPY), e["top"])
                changed = v2l_cache[e["top"]] != e["sig"]["v2l"]
            else:
                try:
                    ins, outs = e["miter_ports"]
                    changed = mfn is None or sha(mfn(e["top"], ins, outs)) != e["sig"]["miter"]
                except Exception:   # noqa: BLE001
                    changed = True
            if not changed:
                res["unchanged"].append(e["id"])
                continue
            if target in ("graph2v", "miter"):
                w = os.path.join(shadow, "w_" + e["id"])
                r = verify_run(st, os.path.join(ROOT, e["layout"]), os.path.join(ROOT, e["spec"]), e["top"], w,
                               cfg["timeout"])
                shutil.rmtree(w, ignore_errors=True)
            else:
                r = lean_run(st, wd, e["top"], e["n_inputs"], cfg["timeout"])
                if target == "graph2lean" and "handspec" in e and not cfg["nodiff"]:
                    r["handspec"] = handspec_run(st, shadow, wd, e["top"], e["route"], cfg["timeout"])
            res["layouts"][e["id"]] = r
            if r.get("timeout"):
                res["aborted"] = {"after": e["id"], "why": "timeout"}
                break
        if target in ("graph2v", "graph2lean") and not cfg["nodiff"]:
            res["differential"] = diff_run(shadow, cfg["diff_timeout"])
        if target == "v2lean" and not cfg["nodiff"]:
            regr, changed_tops = {}, 0
            for top, rowb in sorted(base["regression"].items()):
                rc, t = reg_spec(st, rowb["spec"], top)
                if rc == 0 and sha(t) == rowb["sha"]:
                    continue
                changed_tops += 1
                if rc or not t.strip():
                    regr[top] = {"ok": False, "route": None, "secs": 0, "timeout": False, "loud": True}
                else:
                    try:
                        regr[top] = reg_lean(shadow, t, top, cfg["reg_timeout"])
                    except (AttributeError, ValueError):
                        regr[top] = {"ok": False, "route": None, "secs": 0, "timeout": False, "loud": True}
            res["regression"] = regr
    except Exception as ex:   # noqa: BLE001
        res["driver_error"] = repr(ex)[:300]
    finally:
        shutil.rmtree(shadow, ignore_errors=True)
    return res


def cmd_gen(a):
    os.makedirs(a.out, exist_ok=True)
    n = 10 ** 9 if a.target == "miter" else a.n
    muts, stats = gen_mutants(a.target, n, a.seed)
    src = target_source(a.target)
    ident = {"id": 0, "kind": "identity", "op": "IDENTITY"}
    ctl = [{"id": name, "kind": "control", "op": "CONTROL", "old": old, "new": new} for name, old, new in CONTROLS[a.target]]
    for c in ctl:
        text_replace(src, c["old"], c["new"])
    json.dump({"target": a.target, "file": TARGETS[a.target], "seed": a.seed, "python": sys.version.split()[0],
               "stats": stats, "identity": ident, "controls": ctl, "mutants": muts},
              open(os.path.join(a.out, f"mutants_{a.target}.json"), "w"), indent=1)
    print(a.target, stats)


def cmd_run(a):
    base, pool = load_base(a)
    m = json.load(open(os.path.join(a.out, f"mutants_{a.target}.json")))
    recs = [m["identity"]] + m["controls"] + m["mutants"]
    if a.ids:
        want = set(a.ids.split(","))
        recs = [r for r in recs if str(r["id"]) in want]
    outp = os.path.join(a.out, f"run_{a.target}{a.tag}.jsonl")
    done = set()
    if os.path.exists(outp):
        done = {str(json.loads(l)["id"]) for l in open(outp) if l.strip()}
    recs = [r for r in recs if str(r["id"]) not in done]
    cfg = {"shadow_root": a.shadow_root, "timeout": a.timeout, "diff_timeout": 900, "reg_timeout": 120,
           "noprune": a.noprune, "nodiff": a.nodiff}
    os.makedirs(a.shadow_root, exist_ok=True)
    print(f"{a.target}: {len(recs)} mutants to run over {len(pool)} layouts, {a.jobs} jobs", flush=True)
    t0 = time.time()
    with mp.Pool(a.jobs) as p, open(outp, "a") as f:
        for k, r in enumerate(p.imap_unordered(eval_mutant, [(a.target, rec, base, pool, cfg) for rec in recs]), 1):
            f.write(json.dumps(r) + "\n")
            f.flush()
            print(f"  [{k}/{len(recs)}] mutant {r['id']}: {len(r['layouts'])} layouts run, {len(r['unchanged'])} unchanged, "
                  f"{time.time() - t0:.0f} s", flush=True)


def paired_text(rec_files):
    return {TARGETS[t]: text_replace(target_source(t), old, new) for t, (old, new) in rec_files.items()}


def eval_paired(job):
    name, why, files, base, pool, cfg = job
    shadow = os.path.join(cfg["shadow_root"], f"exp-tm-paired-{name}")
    res = {"id": name, "why": why, "layouts": {}, "unchanged": []}
    try:
        make_shadow(shadow, paired_text(files))
        st = os.path.join(shadow, "tools")
        for e in pool:
            wd = e["workdir"]
            same_v = "g2v" not in e["sig"] or g2v_sig(st, wd) == e["sig"]["g2v"]
            same_l = "g2l" not in e["sig"] or g2l_sig(st, wd, e["top"], e["route"]) == e["sig"]["g2l"]
            if same_v and same_l and not cfg["noprune"]:
                res["unchanged"].append(e["id"])
                continue
            w = os.path.join(shadow, "w_" + e["id"])
            res["layouts"][e["id"]] = verify_run(st, os.path.join(ROOT, e["layout"]), os.path.join(ROOT, e["spec"]),
                                                 e["top"], w, cfg["timeout"])
            shutil.rmtree(w, ignore_errors=True)
        res["differential"] = diff_run(shadow, cfg["diff_timeout"])
    except Exception as ex:   # noqa: BLE001
        res["driver_error"] = repr(ex)[:300]
    finally:
        shutil.rmtree(shadow, ignore_errors=True)
    return res


def cmd_paired(a):
    base, pool = load_base(a)
    cfg = {"shadow_root": a.shadow_root, "timeout": a.timeout, "diff_timeout": 900, "noprune": a.noprune}
    os.makedirs(a.shadow_root, exist_ok=True)
    jobs = [(n, w, f, base, pool, cfg) for n, w, f in PAIRED]
    with mp.Pool(min(a.jobs, len(jobs))) as p:
        rows = p.map(eval_paired, jobs, chunksize=1)
    json.dump(rows, open(os.path.join(a.out, "paired.json"), "w"), indent=1)
    for r in rows:
        print(r["id"], "layouts changed:", len(r["layouts"]), "differential rc:", r.get("differential", {}).get("rc"))


# ---------------------------------------------------------------- line coverage of the originals

class Tracer:
    def __init__(self, path):
        self.path, self.lines = path, set()

    def __call__(self, frame, event, arg):
        if frame.f_code.co_filename != self.path:
            return None
        if event == "line":
            self.lines.add(frame.f_lineno)
        return self

    def run(self, argv, cwd):
        old_argv, old_out, old_err, old_cwd = sys.argv, sys.stdout, sys.stderr, os.getcwd()
        sys.argv, sys.stdout, sys.stderr = argv, io.StringIO(), io.StringIO()
        os.chdir(cwd)
        sys.settrace(self)
        try:
            runpy.run_path(self.path, run_name="__main__")
        except SystemExit:
            pass
        except Exception:   # noqa: BLE001
            pass
        finally:
            sys.settrace(None)
            os.chdir(old_cwd)
            sys.argv, sys.stdout, sys.stderr = old_argv, old_out, old_err


def cmd_cover(a):
    base, pool = load_base(a)
    sys.path.insert(0, os.path.join(ROOT, "lean", "Tools"))
    sys.path.insert(0, TOOLS)
    import diff_semantics as ds
    res = {}
    g2v, g2l = Tracer(os.path.join(TOOLS, "graph2v.py")), Tracer(os.path.join(TOOLS, "graph2lean.py"))
    v2l = Tracer(os.path.join(TOOLS, "v2lean.py"))
    tmp = tempfile.mkdtemp(prefix="tmcov_")
    snap = {}
    for e in pool:
        wd = e["workdir"]
        if "g2v" in e["sig"]:
            g2v.run([g2v.path, os.path.join(wd, "graph.json"), "rs_impl", os.path.join(tmp, "meta.json")], tmp)
        if "g2l" in e["sig"]:
            for f in ("graph.json", "spec.lean"):
                shutil.copy(os.path.join(wd, f), tmp)
            g2l.run([g2l.path, "graph.json", "--spec", "v2lean", "--spec-ref", f"V2L.«{e['top']}».spec", "--name", "cert",
                     "--source", LAYOUT_COPY, "--prelude", "spec.lean", "--route", e["route"], "--print-axioms", "-o",
                     os.path.join(tmp, "cert.lean")], tmp)
    snap["graph2v"], snap["graph2lean"] = set(g2v.lines), set(g2l.lines)
    for top, rel in sorted(all_specs().items()):
        v2l.run([v2l.path, os.path.join(ROOT, rel), "--top", top, "--work", os.path.join(tmp, "y"), "-o",
                 os.path.join(tmp, "s.lean")], tmp)
    snap["v2lean"] = set(v2l.lines)
    pool_lines = {k: sorted(v) for k, v in snap.items()}
    rng = random.Random(1)
    for k in range(100):
        g = ds.make_synthetic(rng)
        gp = os.path.join(tmp, f"s{k}.json")
        json.dump(g, open(gp, "w"))
        g2v.run([g2v.path, gp, "rs_impl"], tmp)
        g2l.run([g2l.path, gp, "--spec", "none", "--name", f"s{k}", "--eval", ""], tmp)
    res = {"pool": pool_lines, "pool_plus_synthetic": {"graph2v": sorted(g2v.lines), "graph2lean": sorted(g2l.lines),
                                                        "v2lean": sorted(v2l.lines)}}
    shutil.rmtree(tmp, ignore_errors=True)
    json.dump(res, open(os.path.join(a.out, "coverage.json"), "w"))
    print({k: len(v) for k, v in pool_lines.items()}, {k: len(v) for k, v in res["pool_plus_synthetic"].items()})


# ---------------------------------------------------------------- guard probes (hand-built graph.json)

def gn(i, t, name=None, links=(), params=None, out=0):
    return {"id": i, "type": t, "params": params or {}, "pos": [[i, 0, 0]], "name": name,
            "state": {"powered": False, "locked": False, "output_strength": out},
            "inputs": [{"src": s, "ss": ss, "side": side} for s, ss, side in links]}


def graph_probes():
    """name -> (note, graph). Graphs that no .rsl layout can produce (unsupported blocks, containers, constants)
    or that no pool layout does; every mutant of graph2v / graph2lean runs on all of them."""
    P = {}

    def add(name, note, nodes, obs=None, outs=("y",)):
        g = {"nodes": nodes, "inputs": [n["name"] for n in nodes if n["type"] == "lever"], "outputs": list(outs)}
        if obs is not None:
            g["observers"] = obs
        P[name] = (note, g)
    a, b = gn(0, "lever", "a"), gn(1, "lever", "b")
    cmpp = {"mode": "compare", "far_input": None, "facing_diode": False}
    add("ok_lamp", "control: lever -> lamp", [a, gn(1, "lamp", "y", [(0, 0, False)])])
    add("ok_constant", "constant strength 7 -> lamp (no .rsl layout has a constant)",
        [gn(0, "constant", None, out=7), gn(1, "lamp", "y", [(0, 0, False)])], outs=("y",))
    add("unsupported", "unsupported component (e.g. a button) on the path",
        [a, gn(1, "unsupported", None, [(0, 0, False)], {"debug": "Button"}), gn(2, "lamp", "y", [(1, 0, False)])])
    add("locking", "repeater with a side (lock) input",
        [a, b, gn(2, "repeater", None, [(0, 0, False), (1, 0, True)], {"delay": 1, "facing_diode": False}),
         gn(3, "lamp", "y", [(2, 0, False)])])
    add("far_input", "comparator reading a container",
        [a, gn(1, "comparator", None, [(0, 0, False)], dict(cmpp, far_input=3)), gn(2, "lamp", "y", [(1, 0, False)])])
    add("cycle", "feedback loop of two torches",
        [a, gn(1, "torch", None, [(2, 0, False)]), gn(2, "torch", None, [(1, 0, False)]), gn(3, "lamp", "y", [(1, 0, False)])])
    add("obs_wire_chain", "observed wire fed by another wire",
        [a, gn(1, "wire", None, [(0, 0, False)]), gn(2, "wire", None, [(1, 0, False)])], obs={"y": 2})
    add("obs_wire_side", "observed wire with a side link",
        [a, b, gn(2, "wire", None, [(0, 0, False), (1, 0, True)])], obs={"y": 2})
    add("obs_two", "two observed wires fed by the lever (independent observer lines)",
        [a, gn(1, "wire", None, [(0, 0, False)]), gn(2, "wire", None, [(0, 0, False)])], obs={"y": 1, "z": 2}, outs=("y", "z"))
    add("obs_dup", "two observer outputs on the same wire node",
        [a, gn(1, "wire", None, [(0, 0, False)])], obs={"y": 1, "z": 1}, outs=("y", "z"))
    add("obs_null", "observer at a position without a node (null id)", [a], obs={"y": None})
    add("obs_lamp", "observer on a lamp node", [a, gn(1, "lamp", "z", [(0, 0, False)])], obs={"y": 1})
    add("obs_clash", "observer name equal to a lamp name",
        [a, b, gn(2, "lamp", "y", [(1, 0, False)])], obs={"y": 0})
    add("link_missing", "link from a node that does not exist", [a, gn(1, "lamp", "y", [(9, 0, False)])])
    add("wire_source", "torch fed by a wire node", [a, gn(1, "wire", None, [(0, 0, False)]),
                                                     gn(2, "torch", None, [(1, 0, False)]), gn(3, "lamp", "y", [(2, 0, False)])])
    add("ss_asym", "subtract comparator: back link one step weaker than the constant side (attenuation matters)",
        [a, gn(1, "constant", None, out=14),
         gn(2, "comparator", None, [(0, 1, False), (1, 0, True)], dict(cmpp, mode="subtract")), gn(3, "lamp", "y", [(2, 0, False)])])
    add("cmp_mode", "compare comparator with back 14 and side 15 (strict ordering)",
        [a, gn(1, "constant", None, out=15),
         gn(2, "comparator", None, [(0, 1, False), (1, 0, True)], cmpp), gn(3, "lamp", "y", [(2, 0, False)])])
    add("repeater_delay", "chain of a repeater and a torch (delay only feeds the metrics)",
        [a, gn(1, "repeater", None, [(0, 0, False)], {"delay": 3, "facing_diode": False}),
         gn(2, "torch", None, [(1, 0, False)]), gn(3, "lamp", "y", [(2, 0, False)])])
    return P


def probe_one(job):
    target, mid, text, probes = job
    tmp = tempfile.mkdtemp(prefix="tmprobe_")
    res = {}
    try:
        tool = os.path.join(tmp, "tool.py")
        open(tool, "w").write(text)
        for name, (_, g) in probes.items():
            json.dump(g, open(os.path.join(tmp, "g.json"), "w"))
            for f in ("meta.json", "p.lean"):
                if os.path.exists(os.path.join(tmp, f)):
                    os.remove(os.path.join(tmp, f))
            if target == "graph2v":
                cmd = [PY, tool, "g.json", "rs_impl", "meta.json"]
            else:
                cmd = [PY, tool, "g.json", "--spec", "none", "--name", "p", "-o", "p.lean"]
            rc, out, err, secs, to = sh(cmd, cwd=tmp, timeout=60)
            gen = rd(os.path.join(tmp, "p.lean")) if target == "graph2lean" else out
            last = [l for l in err.strip().splitlines() if l.strip()][-1:] or [""]
            res[name] = {"rc": rc, "out": sha(gen)[:12], "meta": sha(rd(os.path.join(tmp, "meta.json")))[:12],
                         "err": last[0][:120].replace(tmp, "")}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return mid, res


def cmd_probes(a):
    probes = graph_probes()
    out = {"probes": {k: v[0] for k, v in probes.items()}, "real": {}, "mutants": {}}
    for t in ("graph2v", "graph2lean"):
        m = json.load(open(os.path.join(a.out, f"mutants_{t}.json")))
        jobs = [(t, "real", target_source(t), probes)]
        jobs += [(t, str(r["id"]), mutant_source(t, r), probes) for r in m["mutants"]]
        with mp.Pool(a.jobs) as p:
            rows = dict(p.map(probe_one, jobs, chunksize=4))
        real = rows.pop("real")
        out["real"][t] = real
        out["mutants"][t] = {}
        for i, r in rows.items():
            diff = {k: v for k, v in r.items() if v != real[k]}
            if diff:
                out["mutants"][t][i] = diff
        print(t, "real rc:", {k: v["rc"] for k, v in real.items()}, "| mutants that change a probe:", len(out["mutants"][t]))
    json.dump(out, open(os.path.join(a.out, "probes.json"), "w"), indent=1)


# ---------------------------------------------------------------- report

EXCLUDED = ("equivalent", "dead", "metric", "failclosed")   # triage classes that cannot change a gate verdict
LOUD_RX = re.compile(r"Traceback|\b[A-Z]\w*Error\b|timeout|lake build|cannot run|driver|TIMEOUT|CRASH")
LAYER_ORDER = ["extract", "subset", "ports", "prove", "certify", "lean", "cosim_redstone", "cosim_redpiler", "metrics",
               "crash", "timeout", "load", "differential", "regression", "handspec"]
CI_LAYERS = ("differential", "regression", "handspec")


def new_vector(target, b, r):
    """(verdict, stage->ok, msgs) of a mutant run on a layout with baseline row b."""
    if target in ("graph2v", "miter"):
        return r["verdict"], r["stages"], r["msgs"]
    st = dict(b["stages"])
    st["lean"] = r["stages"]["lean"]
    return ("ACCEPT" if all(st.values()) else "REJECT"), st, r["msgs"]


def failing(st):
    return {k for k, v in st.items() if not v}


def classify(target, res, base_by_id, diff_base):
    """One mutant -> {class, layers, loud_only, hole, masked, changed}."""
    out = {"id": res["id"], "layers": {}, "hole": [], "masked": [], "handspec_weak": [], "changed": len(res["layouts"])}
    if "driver_error" in res:
        return dict(out, **{"class": "ERROR", "note": res["driver_error"]})

    def hit(layer, loud):
        out["layers"][layer] = out["layers"].get(layer, False) or loud

    if "load_error" in res:
        hit("load", True)
    for lid, r in res["layouts"].items():
        b = base_by_id[lid]
        if r["verdict"] in ("CRASH", "TIMEOUT"):
            verdict, st, msgs = r["verdict"], {}, {"driver": r["verdict"]}
        else:
            verdict, st, msgs = new_vector(target, b, r)
        if b["role"] == "accepted":
            if verdict == "ACCEPT":
                pass
            elif verdict in ("CRASH", "TIMEOUT"):
                hit(verdict.lower(), True)
            else:
                new = [s for s in failing(st) if b["stages"].get(s, True)]
                for s in new or ["metrics"]:
                    hit(s, bool(LOUD_RX.search(msgs.get(s, ""))))
        else:
            if verdict == "ACCEPT":
                out["hole"].append(lid)
            elif st and (failing(b["stages"]) - failing(st)):
                out["masked"].append(lid)
        hs = r.get("handspec")
        bh = b.get("handspec")
        if hs is not None and bh is not None:
            if b["role"] == "accepted" and bh["ok"] and not hs["ok"]:
                hit("handspec", bool(hs.get("loud") or LOUD_RX.search(hs.get("msg", ""))))
            if b["role"] != "accepted" and not bh["ok"] and hs["ok"]:
                out["handspec_weak"].append(lid)
    d = res.get("differential")
    if d and diff_base is not None and d["rc"] != diff_base["rc"]:
        hit("differential", bool(d["timeout"]) or not d["first"].startswith("MISMATCH"))
    for top, r in res.get("regression", {}).items():
        if not r["ok"]:
            hit("regression", bool(r.get("loud") or r.get("timeout")))
    if out["hole"]:
        out["class"] = "HOLE"
    elif out["layers"]:
        out["class"] = "DETECTED" if any(k not in CI_LAYERS for k in out["layers"]) else "DETECTED_CI"
    elif out["masked"]:
        out["class"] = "MASKED"
    elif out["changed"]:
        out["class"] = "SURVIVED"
    else:
        out["class"] = "INVISIBLE"
    out["loud_only"] = bool(out["layers"]) and all(out["layers"].values())
    return out


def rate_row(k, n):
    lo, hi = clopper_pearson(k, n)
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "lo": round(lo, 4), "hi": round(hi, 4)}


def pct(r):
    return f"{100 * r['rate']:.1f}% [{100 * r['lo']:.1f}, {100 * r['hi']:.1f}]" if r["n"] else "-"


def read_jsonl(path):
    return [json.loads(l) for l in open(path) if l.strip()] if os.path.exists(path) else []


def cmd_report(a):
    base = json.load(open(os.path.join(OUT, "baseline.json")))
    base_by_id = {e["id"]: e for e in base["layouts"]}
    pool = [e for e in base["layouts"] if e["selected"]]
    diff_base = base["differential"]
    tpath = a.triage or os.path.join(OUT, "triage.json")
    triage = json.load(open(tpath)) if os.path.exists(tpath) else {}
    cpath = os.path.join(OUT, "coverage.json")
    cover = json.load(open(cpath)) if os.path.exists(cpath) else None
    prpath = os.path.join(OUT, "probes.json")
    probes = json.load(open(prpath)) if os.path.exists(prpath) else None
    rates, rows, ctl = {}, {}, {}
    for t in TARGETS:
        mpath = os.path.join(OUT, f"mutants_{t}.json")
        if not os.path.exists(mpath):
            continue
        m = json.load(open(mpath))
        runs = {str(r["id"]): r for r in read_jsonl(os.path.join(OUT, f"run_{t}.jsonl"))}
        meta = {str(x["id"]): x for x in [m["identity"]] + m["controls"] + m["mutants"]}
        cls = {i: classify(t, r, base_by_id, diff_base) for i, r in runs.items()}
        nop = {str(r["id"]): classify(t, r, base_by_id, diff_base) for r in read_jsonl(os.path.join(OUT, f"run_{t}_noprune.jsonl"))}
        agree = None
        if nop:
            def status(c):
                return c["class"] if c["class"] in ("DETECTED", "DETECTED_CI", "HOLE", "MASKED", "ERROR") else "UNDETECTED"
            diff = [i for i, c in nop.items() if i in cls and status(c) != status(cls[i]) and meta[i]["kind"] != "identity"]
            agree = {"n": len(nop), "same_class": len([i for i in nop if i in cls and i not in diff and meta[i]["kind"] != "identity"]),
                     "different": diff, "ids": sorted(nop)}
        idn = nop.get("0") or cls.get("0")
        ctl[t] = {"identity": ("NO_EFFECT" if idn["class"] == "SURVIVED" else idn["class"]) if idn else None,
                  "controls": {i: c["class"] for i, c in cls.items() if meta[i]["kind"] == "control"},
                  "control_detail": {i: {"layers": c["layers"], "hole": c["hole"], "aborted": runs[i].get("aborted")}
                                     for i, c in cls.items() if meta[i]["kind"] == "control"}}
        muts = {i: c for i, c in cls.items() if meta[i]["kind"] == "ast"}
        tri = triage.get(t, {})
        cnt = collections.Counter(c["class"] for c in muts.values())
        n = len(muts)
        det = cnt["DETECTED"] + cnt["DETECTED_CI"]
        layer_any = collections.Counter(l for c in muts.values() for l in c["layers"])
        layer_only = collections.Counter(next(iter(c["layers"])) for c in muts.values() if len(c["layers"]) == 1)
        loud = sum(1 for c in muts.values() if c["layers"] and c["loud_only"])
        undet = [i for i, c in muts.items() if c["class"] in ("SURVIVED", "INVISIBLE", "MASKED")]
        tcount = collections.Counter(tri.get(i, {}).get("class", "untriaged") for i in undet)
        excluded = sum(tcount[c] for c in EXCLUDED)
        rates[t] = {"mutants": n, "classes": dict(cnt), "detected": rate_row(det, n),
                    "detected_gate": rate_row(cnt["DETECTED"], n), "loud_only": rate_row(loud, det) if det else None,
                    "layer_any": dict(layer_any), "layer_only": dict(layer_only), "triage": dict(tcount),
                    "detected_of_non_equivalent": rate_row(det, n - excluded),
                    "hole_count": tcount["hole"] + cnt["HOLE"], "errors": cnt["ERROR"], "python": m["python"],
                    "not_run": sorted(set(meta) - set(runs), key=lambda x: (len(x), x)), "prune_check": agree,
                    "aborted": sorted((i for i in muts if runs[i].get("aborted")), key=int),
                    "handspec_weak": {i: len(c["handspec_weak"]) for i, c in muts.items() if c["handspec_weak"]},
                    "gen_stats": m["stats"]}
        rows[t] = {i: dict(meta[i], **{k: v for k, v in c.items() if k != "id"}, triage=tri.get(i)) for i, c in muts.items()}
        if probes and t in probes["mutants"]:
            for i, r in rows[t].items():
                ch = probes["mutants"][t].get(i, {})
                real = probes["real"][t]
                r["probes_changed"] = sorted(ch)
                r["probes_bypass"] = sorted(k for k, v in ch.items() if real[k]["rc"] != 0 and v["rc"] == 0)
        if cover and t in cover["pool"]:
            for i, r in rows[t].items():
                lo, hi = r["stmt"]
                r["pool_covered"] = any(lo <= l <= hi for l in cover["pool"][t])
                r["synthetic_covered"] = any(lo <= l <= hi for l in cover["pool_plus_synthetic"][t])
    ppath = os.path.join(OUT, "paired.json")
    paired = json.load(open(ppath)) if os.path.exists(ppath) else []
    prow = []
    for p in paired:
        d = {"id": p["id"], "why": p["why"], "changed": len(p["layouts"]), "detected_by": collections.Counter(),
             "hole": [], "cosim_only": [], "diff_rc": p.get("differential", {}).get("rc")}
        for lid, r in p["layouts"].items():
            b = base_by_id[lid]
            st, verdict = r["stages"], r["verdict"]
            if b["role"] == "accepted":
                if verdict != "ACCEPT":
                    for s in [s for s in failing(st) if b["stages"].get(s, True)] or [verdict.lower()]:
                        d["detected_by"][s] += 1
            elif verdict == "ACCEPT":
                d["hole"].append(lid)
            elif failing(st) and all(s.startswith("cosim") for s in failing(st)) and failing(b["stages"]) - failing(st):
                d["cosim_only"].append(lid)
        d["detected_by"] = dict(d["detected_by"])
        prow.append(d)
    pout = None
    if probes:
        pout = {"notes": probes["probes"], "real": {t: {k: v["rc"] for k, v in r.items()} for t, r in probes["real"].items()},
                "changed": {t: {k: sorted((i for i, ch in mm.items() if k in ch), key=int) for k in probes["probes"]}
                            for t, mm in probes["mutants"].items()},
                "bypass": {t: {k: sorted((i for i, ch in mm.items() if k in ch and probes["real"][t][k]["rc"] != 0 and ch[k]["rc"] == 0),
                                         key=int) for k in probes["probes"]} for t, mm in probes["mutants"].items()}}
    out = {"created": time.strftime("%Y-%m-%d %H:%M"), "probes": pout, "pool": {"accepted": sum(e["role"] == "accepted" for e in pool),
                                                              "refuted": sum(e["role"] == "refuted" for e in pool)},
           "rates": rates, "controls": ctl, "paired": prow}
    json.dump(out, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
    json.dump(rows, open(os.path.join(OUT, "classified.json"), "w"), indent=1)
    write_summary(out, rows, triage, base)
    print(json.dumps({t: {"n": r["mutants"], "classes": r["classes"], "detected": pct(r["detected"])} for t, r in rates.items()}, indent=1))


def write_summary(out, rows, triage, base):
    L = ["# Experiment 3: mutation testing of the translators", "",
         f"Generated by `tools/exp_translator_mutants.py report` ({out['created']}). Evidence labels: cosim, proof, certificate, "
         "manual (survivor analysis).", "",
         "We mutate the shared translators (`tools/graph2v.py`, `tools/graph2lean.py`, `tools/v2lean.py`, `miter_text` in "
         "`tools/verify.py`) one AST site at a time and ask whether the gate notices. The real files are never edited: every mutant "
         "runs in a shadow tree. A mutant is DETECTED when a layout accepted at baseline is now rejected, or when a CI layer "
         "(Lean vs Python differential, v2lean regression, hand-spec Lean check) fails. DETECTED means a gate stage caught it, DETECTED_CI "
         "means only a CI layer did. HOLE means a refuted layout is now accepted. MASKED means a stage that rejects a refuted layout at "
         "baseline now passes, but the verdict is still REJECT. SURVIVED means the translator output changed and nothing noticed; INVISIBLE "
         "means the output of every layout is byte-identical to the original.", "",
         f"Pool: {out['pool']['accepted']} accepted layouts (wire, torch, repeater, comparator, lever, lamp, observer outputs, buses) "
         f"and {out['pool']['refuted']} refuted layouts (shipped and generated single-cell mutants). "
         f"Baseline differential: rc {base['differential']['rc']}, stats `{json.dumps(base['differential']['stats'])}`.", "",
         "## Detection rates", "",
         "| translator | mutants | detected (gate) | detected (gate or CI) | 95% CP interval | HOLE | MASKED | SURVIVED | INVISIBLE | error |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for t, r in out["rates"].items():
        c = r["classes"]
        L.append(f"| {t} | {r['mutants']} | {c.get('DETECTED', 0)} | {r['detected']['k']} | {pct(r['detected'])} | {c.get('HOLE', 0)} | "
                 f"{c.get('MASKED', 0)} | {c.get('SURVIVED', 0)} | {c.get('INVISIBLE', 0)} | {c.get('ERROR', 0)} |")
    L += ["", "Rate over the mutants that can change a gate verdict. After the manual survivor analysis below we remove four "
          "classes from the denominator: equivalent (same behaviour), dead (no gate path executes the code), metric (changes only "
          "`meta.json`, which no stage checks) and failclosed (changes only an error path, the layout is still rejected). "
          "Unexercised mutants (no pool layout reaches the change) and redundant mutants (one stage is weakened, another stage still "
          "rejects every refuted layout) stay in the denominator.", "",
          "| translator | detected / verdict-relevant | 95% CP interval | equivalent | dead | metric | failclosed | unexercised | redundant | hole | untriaged |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for t, r in out["rates"].items():
        tc = r["triage"]
        d = r["detected_of_non_equivalent"]
        L.append(f"| {t} | {d['k']} / {d['n']} | {pct(d)} | {tc.get('equivalent', 0)} | {tc.get('dead', 0)} | {tc.get('metric', 0)} | "
                 f"{tc.get('failclosed', 0)} | {tc.get('unexercised', 0)} | {tc.get('redundant', 0)} | {r['hole_count']} | "
                 f"{tc.get('untriaged', 0)} |")
    L += ["", "Notes on individual campaigns:", ""]
    for t, r in out["rates"].items():
        if r["aborted"]:
            L.append(f"- {t}: mutants {', '.join(r['aborted'])} hung (a layout ran past the per-layout timeout). We count a hang as "
                     "DETECTED (loud, the gate would never return) and skip the remaining layouts of that mutant, so holes are not checked on them.")
        if r["handspec_weak"]:
            L.append(f"- {t}: mutants {', '.join(r['handspec_weak'])} make the hand-spec Lean check accept a refuted layout. "
                     "That check is a CI layer, not a gate stage, and the gate's Lean stage still rejects those layouts, so we do not count a HOLE.")
        if r["not_run"]:
            L.append(f"- {t}: not run: {', '.join(r['not_run'])}")
        if r["errors"]:
            L.append(f"- {t}: {r['errors']} driver errors")
    L += ["", "## Stage histogram", "",
          "A mutant counts once for every layer that detects it (`any`) and once for the only layer that detects it (`only`). "
          "Layers: subset = graph2v exit, prove = Yosys SAT on the miter, certify = LRAT certificate, lean = Lean stage, "
          "cosim_* = engine runs, differential = Lean vs Python evaluation of graph2v / graph2lean, regression = v2lean vs hand "
          "specs, handspec = graph2lean vs `Specs.<top>` (lean_verify.py).", ""]
    for t, r in out["rates"].items():
        L += [f"**{t}**", "", "| layer | any | only |", "|---|---|---|"]
        for l in LAYER_ORDER:
            if r["layer_any"].get(l) or r["layer_only"].get(l):
                L.append(f"| {l} | {r['layer_any'].get(l, 0)} | {r['layer_only'].get(l, 0)} |")
        lo = r["loud_only"]
        L += ["", (f"Loud only (crash, traceback, timeout: every detection is a loud one): {lo['k']} of {lo['n']} detected. "
                   f"The other {lo['n'] - lo['k']} were silent semantic changes caught by a checking stage." if lo else "No detections."), ""]
    L += ["## Controls and identity", "",
          "The identity mutant (source re-rendered by `ast.unparse`, run with `--noprune`) must have no effect: NO_EFFECT means every "
          "layout ran and no stage, differential or regression differs from the baseline. Known-bad controls must be detected.", "",
          "| translator | identity | controls |", "|---|---|---|"]
    for t, c in out["controls"].items():
        L.append(f"| {t} | {c['identity']} | " + ", ".join(f"{k}: {v}" for k, v in c["controls"].items()) + " |")
    L += ["", "Pruning check. The main runs skip a layout when the mutant's translator output is byte-identical to the original's. "
          "We re-ran a few mutants on every layout (`--noprune`) and compare the status (detected, MASKED, HOLE or undetected):", ""]
    for t, r in out["rates"].items():
        pc = r["prune_check"]
        if pc:
            L.append(f"- {t}: mutants {', '.join(i for i in pc['ids'] if i != '0')}: {pc['same_class']} of "
                     f"{pc['n'] - (1 if '0' in pc['ids'] else 0)} same status" +
                     (f", different: {pc['different']}" if pc["different"] else ""))
        else:
            L.append(f"- {t}: not run")
    L += ["", "## Common-mode (paired) mutants", "",
          "The same bug in graph2v and graph2lean, injected by hand (ten mutants, `PAIRED` in the tool). The Lean-vs-graph2v part of the "
          "differential cannot see a bug both copies share. The columns show which stages reject the accepted layouts and how many "
          "refuted layouts only cosim rejects.", "",
          "| paired mutant | layouts changed | accepted layouts rejected by | refuted now accepted (HOLE) | refuted rejected by cosim only | differential rc |",
          "|---|---|---|---|---|---|"]
    for p in out["paired"]:
        db = p["detected_by"]
        cells = "-" if not db else (f"{max(db.values())} layouts: " + ", ".join(sorted(db)) if len(set(db.values())) == 1
                                    else ", ".join(f"{s} {n}" for s, n in sorted(db.items())))
        L.append(f"| {p['id']}: {p['why']} | {p['changed']} | {cells} | {len(p['hole'])} | {len(p['cosim_only'])} | {p['diff_rc']} |")
    if out["paired"]:
        pp = out["paired"]
        det = [p["id"] for p in pp if p["detected_by"]]
        blind = [p["id"] for p in pp if not p["detected_by"]]
        co = [f"{p['id']} ({len(p['cosim_only'])})" for p in pp if p["cosim_only"]]
        L += ["", f"{len(det)} of {len(pp)} paired mutants reject at least one accepted layout ({', '.join(det) or 'none'}). "
              f"Refuted layouts now accepted: {sum(len(p['hole']) for p in pp)}. Refuted layouts that the mutated formal stages "
              f"(prove, certify, lean) let through and only cosim rejects: {', '.join(co) or 'none'}. "
              f"The other {len(blind)} ({', '.join(blind)}) change the translator output of some pool layouts, but no accepted layout is "
              "rejected: the changed text is either the same Boolean function or affects only layouts that stay rejected. The pool does "
              "not expose them (a pool coverage gap, not a verdict change). The differential is silent for eight of ten paired mutants; it "
              "fails for side_swapped (Lean vs engine) and torch_as_repeater (Lean vs graph2v, Lean vs engine), see paired.json."]
    L += ["", "## Undetected mutants (manual analysis)", "",
          "Class: equivalent (same behaviour), dead (code no gate path executes), metric (only `meta.json` changes), failclosed (only "
          "an error path changes; the layout is still rejected), unexercised (reachable but the pool never drives it), "
          "redundant (weakens one stage, another stage still rejects every refuted layout), "
          "hole (a real gap). `cov` = `P` if a pool run executes the mutated statement, `S` if only the synthetic probes do, `-` if neither "
          "(line coverage of the original file, `coverage.json`). `probes` lists the hand-built graph.json probes on which the mutant differs from the original "
          "(`!` = the original rejects, the mutant accepts). Diffs are against the `ast.unparse` normal form of the original.", ""]
    for t, rr in rows.items():
        und = {i: r for i, r in rr.items() if r["class"] in ("SURVIVED", "INVISIBLE", "MASKED")}
        if not und:
            continue
        L += [f"**{t}** ({len(und)} undetected)", "", "| id | line | op | class | triage | cov | probes | change | why |", "|---|---|---|---|---|---|---|---|---|"]
        for i, r in sorted(und.items(), key=lambda kv: int(kv[0])):
            tri = r.get("triage") or {}
            ch = (r["diff"][-1] if r["diff"] else "").replace("|", "\\|")[:110]
            pr = ", ".join(("!" if k in r.get("probes_bypass", []) else "") + k for k in r.get("probes_changed", [])) or "-"
            cv = "P" if r.get("pool_covered") else "S" if r.get("synthetic_covered") else "-" if "pool_covered" in r else "?"
            L.append(f"| {i} | {r['line']} | {r['op']} | {r['class']} | {tri.get('class', 'untriaged')} | {cv} | {pr} | `{ch}` | "
                     f"{tri.get('why', '').replace('|', chr(92) + '|')} |")
        L.append("")
    pr = out.get("probes")
    if pr:
        L += ["## Guard probes", "",
              "Hand-built graph.json files that no pool layout produces (unsupported blocks, containers, constants, odd observers). "
              "Each mutant of graph2v and graph2lean runs on every probe. `rc` is the exit code of the original translator; "
              "`changed` counts the mutants whose exit code, output or message differs; `bypass` counts the mutants that accept "
              "(rc 0) what the original rejects.", "",
              "| probe | what | graph2v rc | changed | bypass | graph2lean rc | changed | bypass |", "|---|---|---|---|---|---|---|---|"]
        for k, note in pr["notes"].items():
            cells = []
            for t in ("graph2v", "graph2lean"):
                by = pr["bypass"].get(t, {}).get(k, [])
                cells += [pr["real"][t][k], len(pr["changed"].get(t, {}).get(k, [])), (f"{len(by)}: " + ", ".join(by)) if by else "0"]
            L.append(f"| {k} | {note} | " + " | ".join(str(c) for c in cells) + " |")
        L.append("")
    if triage.get("notes"):
        L += ["## Findings", ""] + [f"- {x}" for x in triage["notes"]] + [""]
    open(os.path.join(OUT, "summary.md"), "w").write("\n".join(L) + "\n")



def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "exp_translators"))
    ap.add_argument("--workroot", default=os.path.expanduser("~/wt/exp-tm-work"))
    ap.add_argument("--shadow-root", default=os.path.expanduser("~/wt/exp-tm-shadow"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("pool")
    s.add_argument("--candidates", type=int, default=14)
    s = sub.add_parser("baseline")
    s.add_argument("--pool", default=os.path.join(ROOT, "results", "exp_translators", "pool_candidates.json"))
    s.add_argument("--jobs", type=int, default=6)
    s.add_argument("--timeout", type=int, default=600)
    s = sub.add_parser("gen")
    s.add_argument("target", choices=list(TARGETS))
    s.add_argument("--n", type=int, default=100)
    s.add_argument("--seed", type=int, default=1)
    s = sub.add_parser("run")
    s.add_argument("target", choices=list(TARGETS))
    s.add_argument("--jobs", type=int, default=6)
    s.add_argument("--timeout", type=int, default=400)
    s.add_argument("--ids")
    s.add_argument("--tag", default="")
    s.add_argument("--noprune", action="store_true", help="run every layout, also where the translator output is unchanged")
    s.add_argument("--nodiff", action="store_true", help="skip the differential / v2lean regression")
    s = sub.add_parser("paired")
    s.add_argument("--jobs", type=int, default=6)
    s.add_argument("--timeout", type=int, default=400)
    s.add_argument("--noprune", action="store_true")
    sub.add_parser("cover")
    s = sub.add_parser("probes")
    s.add_argument("--jobs", type=int, default=4)
    s = sub.add_parser("report")
    s.add_argument("--triage", default=None)
    s = sub.add_parser("_lean")
    s.add_argument("shadow")
    s.add_argument("work")
    s.add_argument("top")
    s.add_argument("n")
    a = ap.parse_args()
    global OUT
    OUT = a.out
    if a.cmd == "_lean":
        return cmd__lean(a)
    if a.cmd == "report":
        return cmd_report(a)
    os.makedirs(a.out, exist_ok=True)
    {"pool": cmd_pool, "baseline": cmd_baseline, "gen": cmd_gen, "run": cmd_run, "paired": cmd_paired,
     "cover": cmd_cover, "probes": cmd_probes}[a.cmd](a)


if __name__ == "__main__":
    main()
