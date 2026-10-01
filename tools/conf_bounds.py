#!/usr/bin/env python3
"""Confidence bounds for the zero-mismatch claims of the paper, and cluster-level intervals for the
kill rates (experiment exp-mut2, part B).

  conf_bounds.py [--alpha 0.05] [--boot 10000] [--seed 1] [--wire results/exp_mut2/results.json]
                 [--out-dir results/exp_mut2] [--selftest]

A claim "0 mismatches in n trials" is a statement about a sample. What it licenses is an upper bound
on the failure probability p of the sampled population, at a stated confidence. We give the exact
one-sided Clopper-Pearson bound (p such that P(X <= k | p) = alpha, i.e. 1 - alpha^(1/n) for k = 0)
and the rule-of-three shortcut 3/n (the 95 % case). Both need independent trials from one
population. That is a good model for the property-based campaigns (one random layout per trial,
one seed) and a poor one where trials share a layout or a circuit: the 1,108 vanilla vectors
belong to 44 layouts, the mutants of one layout are correlated. For those claims the record also
carries the bound with the layout as the unit of trial (n = number of layouts).

Kill rates come with a Clopper-Pearson interval per layout and a bootstrap over layouts (resample
the layouts with replacement, recompute the pooled rate; percentile interval). With few layouts the
bootstrap is only a rough guide (and degenerate when every layout has the same rate); the per-layout
intervals are exact.

Every number is read from committed results (the files named in `source`), following the derivation
of paper/gen.py; nothing is measured here. Writes <out-dir>/bounds.json and <out-dir>/bounds.tex.
"""
import argparse
import collections
import glob
import json
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(ROOT, "results")


# ----------------------------------------------------------------------------- exact binomial bounds

def _logpmf(i, n, p):
    if p <= 0.0:
        return 0.0 if i == 0 else -math.inf
    if p >= 1.0:
        return 0.0 if i == n else -math.inf
    return (math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
            + i * math.log(p) + (n - i) * math.log1p(-p))


def binom_cdf(k, n, p):
    """P(X <= k), X ~ Bin(n, p), summed in log space."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    ls = [_logpmf(i, n, p) for i in range(k + 1)]
    m = max(ls)
    return math.exp(m) * sum(math.exp(x - m) for x in ls) if m > -math.inf else 0.0


def cp_upper(k, n, alpha=0.05):
    """Exact one-sided upper bound: the p with P(X <= k | p) = alpha."""
    if n <= 0:
        return 1.0
    if k >= n:
        return 1.0
    if k == 0:
        return 1.0 - alpha ** (1.0 / n)
    lo, hi = k / n, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def cp_lower(k, n, alpha=0.05):
    """Exact one-sided lower bound: the p with P(X >= k | p) = alpha."""
    if n <= 0 or k <= 0:
        return 0.0
    if k == n:
        return alpha ** (1.0 / n)
    lo, hi = 0.0, k / n
    for _ in range(200):
        mid = (lo + hi) / 2
        if 1.0 - binom_cdf(k - 1, n, mid) < alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def cp_interval(k, n, alpha=0.05):
    """Two-sided (1 - alpha) Clopper-Pearson interval."""
    return (cp_lower(k, n, alpha / 2), cp_upper(k, n, alpha / 2))


def rule_of_three(n):
    return 3.0 / n if n > 0 else 1.0


def bootstrap(clusters, boot, seed, alpha=0.05):
    """Layout bootstrap of the pooled rate sum(k)/sum(n); clusters = [(k, n)]. Percentile interval."""
    clusters = [(k, n) for k, n in clusters if n > 0]
    if not clusters:
        return None
    rng = random.Random(seed)
    vals = []
    for _ in range(boot):
        s = [clusters[rng.randrange(len(clusters))] for _ in clusters]
        n = sum(x[1] for x in s)
        vals.append(sum(x[0] for x in s) / n)
    vals.sort()
    lo = vals[int(boot * alpha / 2)]
    hi = vals[min(boot - 1, int(boot * (1 - alpha / 2)))]
    return (lo, hi)


def selftest():
    for k, n in ((0, 100), (0, 16873), (1, 20), (3, 116), (72, 10282), (5, 5), (10, 10)):
        assert 0 <= cp_lower(k, n) <= k / n <= cp_upper(k, n) <= 1
    assert abs(cp_upper(0, 100) - (1 - 0.05 ** 0.01)) < 1e-12
    try:
        from scipy.stats import beta
    except ImportError:
        print("selftest: scipy not available, checked identities only")
        return
    for k, n in ((0, 100), (2, 50), (72, 10282), (7, 9), (0, 32250), (115, 116)):
        for a in (0.05, 0.01):
            u = beta.ppf(1 - a, k + 1, n - k) if k < n else 1.0
            l = beta.ppf(a, k, n - k + 1) if k > 0 else 0.0
            assert abs(cp_upper(k, n, a) - u) < 1e-9, (k, n, a, cp_upper(k, n, a), u)
            assert abs(cp_lower(k, n, a) - l) < 1e-9, (k, n, a)
    print("selftest: agrees with scipy.stats.beta")


# ----------------------------------------------------------------------------- claims

def load(rel):
    return json.load(open(os.path.join(R, rel)))


def claim(cid, text, source, unit, k, n, notes="", clusters=None, cluster_unit=None):
    return {"id": cid, "claim": text, "source": source, "unit": unit, "failures": k, "trials": n,
            "notes": notes, "clusters": clusters, "cluster_unit": cluster_unit}


def collect():
    C = []
    # property-based campaigns
    p2 = load("pbt/campaign2_seed11_n20000.json")
    C.append(claim("pbt_layouts", "PBT campaign 2: model, vanilla-port engine and redpiler agree on every lever assignment of every in-subset layout",
                   "results/pbt/campaign2_seed11_n20000.json", "in-subset layout", p2["mismatches"], p2["counts"]["ok"],
                   "One seed of the generator; the bound is for the generator's distribution."))
    p1 = load("pbt/epoch1_seed11_n20000.json")
    C.append(claim("pbt_epoch1_layouts", "PBT epoch 1 (observers and wall levers): same agreement, in-subset layouts",
                   "results/pbt/epoch1_seed11_n20000.json", "in-subset layout", p1["mismatches"], p1["counts"]["ok"]))
    C.append(claim("pbt_epoch1_observers", "PBT epoch 1: every observer output agrees",
                   "results/pbt/epoch1_seed11_n20000.json", "observer output", p1["mismatches"],
                   sum(p1["observer_outputs_checked"].values()),
                   "Outputs of the same layouts, so not independent of the row above."))
    # vanilla probes
    for cid, rel, text in (("vanilla_vs_spec", "vanilla/summary.json", "vanilla Minecraft"),
                           ("vanilla_parts_vs_spec", "vanilla_parts/summary.json", "vanilla Minecraft, parts")):
        rows = [r for r in load(rel) if "mutants" not in r["layout"]]
        nvec = sum(r["vectors"] for r in rows)
        kspec = sum(len(r["vanilla_vs_spec_mismatch"]) for r in rows)
        keng = sum(len(r["vanilla_vs_mchprs_mismatch"]) for r in rows)
        clusters = [(len(r["vanilla_vs_spec_mismatch"]) + len(r["vanilla_vs_mchprs_mismatch"]), r["vectors"]) for r in rows]
        C.append(claim(cid, f"{text} agrees with the specification and with MCHPRS on every probed vector of every accepted layout",
                       "results/" + rel, "probed vector", kspec + keng, nvec,
                       "Vectors of one layout are not independent; small circuits are probed exhaustively (n 2^i), wide ones on structured and 16 random vectors.",
                       clusters=clusters, cluster_unit="layout"))
    # tick model
    tx = load("tick/exact/summary.json")
    camps = list(tx.values())
    runs = sum(c["runs"] for c in camps)
    n_of = lambda key: sum(int(c[key].split("/")[0]) for c in camps)
    C.append(claim("tick_model_vs_redpiler", "tick model matches redpiler on every tick and node",
                   "results/tick/exact/summary.json", "recorded run", runs - n_of("exact/redpiler"), runs,
                   f"{len(camps)} campaigns; runs of one layout share structure.", clusters=None))
    van = load("tick/exact/vanilla.json")["per_campaign"]
    v_order = sum(c["exact (vanilla order) = vanilla"] for c in van.values())
    resid = sum(v for c in van.values() for k, v in c.items() if k.startswith("residual: lamp turn-off"))
    assert resid == runs - v_order
    C.append(claim("tick_model_vs_vanilla_residual", "tick model with vanilla's learned update order matches the vanilla-port engine on every tick and node (residual runs are failures here)",
                   "results/tick/exact/vanilla.json", "recorded run", resid, runs,
                   "Not a zero claim: 72 residual runs, each a lamp turning off 1-2 ticks early with every other node equal."))
    C.append(claim("tick_redpiler_vs_engine", "redpiler and the vanilla-port engine disagree on some tick (reported for scale; 269 of 10,282 runs)",
                   "results/tick/exact/summary.json", "recorded run", runs - n_of("redpiler/redstone (engines vs each other)"), runs,
                   "Not a zero claim; the two engines differ in block-update order, which the paper reports."))
    # negative controls
    nc = load("lean_negctl.json")["summary"]
    C.append(claim("lean_negctl", "Lean refutes every mutant by decide +kernel (a failure is an unrefuted mutant)",
                   "results/lean_negctl.json", "mutant", nc["mutants"] - nc["refuted"], nc["mutants"],
                   "The 116 mutants are chosen by us (add/mul/eq/bus families), not sampled from one distribution."))
    lg = load("lean_gate.json")["layouts"]
    mut = [r for r in lg if r["mutant"]]
    C.append(claim("lean_gate_mutants", "Lean stage of the gate proves no mutant",
                   "results/lean_gate.json", "mutant", sum(1 for r in mut if r["proved"]), len(mut)))
    # bench: shipped mutants and cosim
    bench = load("bench.json")
    shipped = [r for r in bench if r["role"] == "mutant"]
    C.append(claim("shipped_wrong_accepts", "the gate accepts no shipped mutant (wrong ACCEPT)",
                   "results/bench.json", "shipped mutant", sum(1 for r in shipped if r["verdict"] != "REJECT"), len(shipped),
                   "Hand-written mutants of 14 circuits.",
                   clusters=[(sum(1 for r in shipped if r["circuit"] == c and r["verdict"] != "REJECT"),
                              sum(1 for r in shipped if r["circuit"] == c)) for c in sorted({r["circuit"] for r in shipped})],
                   cluster_unit="circuit"))
    acc = [r for r in bench if r["verdict"] == "ACCEPT"]
    C.append(claim("bench_cosim", "co-simulation of every accepted benchmark layout agrees with the specification (a failure is a vector that disagrees)",
                   "results/bench.json", "co-simulated vector", sum(1 for r in acc if r.get("tests_pass") is not True), sum(r.get("vectors") or 0 for r in acc),
                   "Failures are counted per accepted layout (a layout whose tests fail); the gate cannot accept one, so the 0 is by construction and the bound is about the vector count only. Small circuits are exhaustive.",
                   clusters=[(0, r.get("vectors") or 0) for r in acc], cluster_unit="layout"))
    # mutation analysis
    mfiles = sorted(glob.glob(os.path.join(R, "mutants", "*.json")))
    ms = [json.load(open(p))["summary"] for p in mfiles]
    valid = sum(m["classes"].get("equivalent", 0) + m["classes"].get("killed", 0) for m in ms)
    equiv = sum(m["classes"].get("equivalent", 0) for m in ms)
    C.append(claim("mut_model_vs_engine", "across all buildable mutants the model agrees with the engine",
                   "results/mutants/*.json", "buildable mutant", sum(m["model_engine_mismatch"] for m in ms), valid,
                   f"{len(ms)} layouts, up to 300 mutants each; mutants of a layout share structure.",
                   clusters=[(m["model_engine_mismatch"], m["classes"].get("equivalent", 0) + m["classes"].get("killed", 0)) for m in ms],
                   cluster_unit="layout"))
    C.append(claim("mut_proved_but_differs", "a mutant that the proof accepts as equivalent never disagrees with the specification on the engine",
                   "results/mutants/*.json", "proved-equivalent mutant", sum(m["proved_but_engine_differs"] for m in ms), equiv,
                   clusters=[(m["proved_but_engine_differs"], m["classes"].get("equivalent", 0)) for m in ms], cluster_unit="layout"))
    # adversarial audit after the fixes
    adv = load("adversarial.json")
    C.append(claim("adversarial_after_fixes", "the audited funnel gives the intended verdict on every adversarial input (a failure is a wrong verdict)",
                   "results/adversarial.json", "adversarial case", sum(1 for r in adv if not r["ok"]), len(adv),
                   "22 hand-built cases, chosen after the bugs were found: selection makes this an existence check, not an estimate."))
    return C


def finish(c, alpha, boot, seed):
    k, n = c["failures"], c["trials"]
    c["rate"] = k / n if n else None
    c["cp_upper_one_sided"] = cp_upper(k, n, alpha)
    c["cp_upper_99"] = cp_upper(k, n, 0.01)
    c["cp_two_sided"] = list(cp_interval(k, n, alpha))
    c["rule_of_three"] = rule_of_three(n) if k == 0 else None
    if c["clusters"]:
        cl = c["clusters"]
        kc = sum(1 for x in cl if x[0] > 0)
        c["cluster_level"] = {"unit": c["cluster_unit"], "n": len(cl), "with_failures": kc,
                              "cp_upper_one_sided": cp_upper(kc, len(cl), alpha),
                              "rule_of_three": rule_of_three(len(cl)) if kc == 0 else None}
    del c["clusters"], c["cluster_unit"]
    return c


# ----------------------------------------------------------------------------- kill rates

METHODS = ["random", "struct1", "struct2", "cosim", "bitsim", "abc_cec", "proof", "cert"]


def rates(groups, alpha, boot, seed):
    """groups: {cluster: [k, n]} -> per-cluster CP intervals, pooled rate with CP and layout bootstrap."""
    per = {}
    for g, (k, n) in sorted(groups.items()):
        lo, hi = cp_interval(k, n, alpha)
        per[g] = {"k": k, "n": n, "rate": k / n if n else None, "cp_lo": lo, "cp_hi": hi}
    K = sum(v["k"] for v in per.values())
    N = sum(v["n"] for v in per.values())
    lo, hi = cp_interval(K, N, alpha)
    bs = bootstrap([(v["k"], v["n"]) for v in per.values()], boot, seed, alpha)
    partial = sum(1 for v in per.values() if v["k"] < v["n"])
    return {"pooled": {"k": K, "n": N, "rate": K / N if N else None, "cp_lo": lo, "cp_hi": hi,
                       "layout_bootstrap": list(bs) if bs else None, "layouts": len(per),
                       "layouts_with_a_miss": partial,
                       "layout_level_miss_upper": cp_upper(partial, len(per), alpha) if per else None},
            "per_layout": per}


def killrate_bounds(alpha, boot, seed):
    kr = load("baselines/killrate.json")
    out = {"source": "results/baselines/killrate.json"}
    for sec, key in (("records", "layout"), ("shipped", "circuit")):
        rows = kr[sec]
        out[sec] = {}
        for sel, name in ((lambda r: True, "all"), (lambda r: r["wide"], "wide (>16 inputs)"), (lambda r: not r["wide"], "narrow")):
            rs = [r for r in rows if sel(r)]
            if not rs:
                continue
            out[sec][name] = {"mutants": len(rs), "layouts": len({r[key] for r in rs})}
            for m in METHODS:
                g = collections.defaultdict(lambda: [0, 0])
                for r in rs:
                    v = (r.get(m) or {}).get("verdict")
                    if v in ("detect", "pass"):
                        g[r[key]][1] += 1
                        g[r[key]][0] += v == "detect"
                if g:
                    out[sec][name][m] = rates(g, alpha, boot, seed)
    return out


def mutants_bounds(alpha, boot, seed):
    ms = {os.path.basename(p): json.load(open(p))["summary"] for p in sorted(glob.glob(os.path.join(R, "mutants", "*.json")))}
    out = {"source": "results/mutants/*.json", "layouts": len(ms)}
    def group(f):
        return {m["layout"]: list(f(m)) for m in ms.values()}
    wide = {m["layout"]: m for m in ms.values() if m["exhaustive_tests"] is False}
    out["random_tests_catch_refuted_wide"] = rates({l: [m["killed_tests_fail"], m["killed_tests_fail"] + m["killed_tests_pass"]] for l, m in wide.items()}, alpha, boot, seed)
    out["random_tests_catch_refuted_wide"]["what"] = "refuted mutants of the wide layouts that fail 4096 random vectors (before the structured vectors were added)"
    out["refuted_share_of_buildable"] = rates({m["layout"]: [m["classes"].get("killed", 0), m["classes"].get("killed", 0) + m["classes"].get("equivalent", 0)]
                                               for m in ms.values()}, alpha, boot, seed)
    out["refuted_share_of_buildable"]["what"] = "refuted / (refuted + proved equivalent), the fraction of buildable single-block edits that change the function"
    out["invalid_share"] = rates({m["layout"]: [m["classes"].get("invalid", 0), m["sampled"]] for m in ms.values()}, alpha, boot, seed)
    out["invalid_share"]["what"] = "sampled mutants rejected before the proof / sampled"
    return out


# ----------------------------------------------------------------------------- wire mutants (exp-mut2 part A)

def wire_bounds(path, alpha, boot, seed):
    d = json.load(open(path))
    recs = [r for r in d["records"] if r["class"] != "control"]
    gc = lambda r: r.get("gate", {}).get("class", "crash")
    valid = [r for r in recs if gc(r) != "invalid" and r.get("truth") in ("differs", "equal", "unsettled")]
    differs = [r for r in valid if r["truth"] == "differs"]
    unsettled = [r for r in valid if r["truth"] == "unsettled"]
    out = {"source": os.path.relpath(os.path.abspath(path), ROOT), "mutants": len(recs), "buildable_valid": len(valid), "truth_differs": len(differs),
           "truth_unsettled": len(unsettled), "unsettled_accepted": sum(1 for r in unsettled if gc(r) == "accept"),
           "gate_classes": dict(collections.Counter(gc(r) for r in recs))}
    wrong = sum(1 for r in differs if gc(r) == "accept")
    lay = collections.defaultdict(lambda: [0, 0])
    for r in differs:
        lay[r["parent"]][1] += 1
        lay[r["parent"]][0] += gc(r) == "accept"
    out["wrong_accepts"] = {"k": wrong, "n": len(differs), "cp_upper_one_sided": cp_upper(wrong, len(differs), alpha),
                            "cp_upper_99": cp_upper(wrong, len(differs), 0.01),
                            "rule_of_three": rule_of_three(len(differs)) if not wrong else None,
                            "per_layout": {l: {"k": k, "n": n, "cp_upper_one_sided": cp_upper(k, n, alpha)} for l, (k, n) in sorted(lay.items())},
                            "layout_level": {"n": len(lay), "with_wrong_accepts": sum(1 for v in lay.values() if v[0]),
                                             "cp_upper_one_sided": cp_upper(sum(1 for v in lay.values() if v[0]), len(lay), alpha)}}
    fam = {}
    for f in ("wire", "component", "timing", "port"):
        rs = [r for r in differs if r["family"] == f]
        w = sum(1 for r in rs if gc(r) == "accept")
        fam[f] = {"k": w, "n": len(rs), "cp_upper_one_sided": cp_upper(w, len(rs), alpha) if rs else None}
    out["wrong_accepts_by_family"] = fam
    # a gate REJECT of a mutant that computes the spec (false reject)
    equal = [r for r in valid if r["truth"] == "equal"]
    fr = sum(1 for r in equal if gc(r) != "accept")
    out["false_rejects"] = {"k": fr, "n": len(equal), "cp_upper_one_sided": cp_upper(fr, len(equal), alpha)}
    # baselines on the mutants the gate refuted (ground truth differs)
    ref = [r for r in differs if gc(r) in ("reject", "proved_but_rejected")]
    out["baselines"] = {"refuted_mutants": len(ref)}
    for grp, sel in (("all", lambda r: True), ("wide", lambda r: (r.get("n_inputs") or 0) > 16), ("narrow", lambda r: (r.get("n_inputs") or 0) <= 16)):
        rs = [r for r in ref if sel(r)]
        out["baselines"][grp] = {"mutants": len(rs), "layouts": len({r["parent"] for r in rs})}
        for m in ("random", "struct1", "struct2", "cosim", "bitsim", "abc_cec", "proof"):
            g = collections.defaultdict(lambda: [0, 0])
            for r in rs:
                v = (r.get("methods", {}).get(m) or {}).get("verdict")
                if v in ("detect", "pass"):
                    g[r["parent"]][1] += 1
                    g[r["parent"]][0] += v == "detect"
            if g:
                out["baselines"][grp][m] = rates(g, alpha, boot, seed)
    # timing scope: gate-accepted mutants whose per-tick output trace differs from the parent's
    tacc = [r for r in recs if gc(r) == "accept" and "tick" in r and "engine" in r["tick"]]
    t = {}
    for name, sel in (("all accepted", lambda r: True), ("repeater_delay", lambda r: r["class"] == "repeater_delay")):
        rs = [r for r in tacc if sel(r)]
        k = sum(1 for r in rs if r["tick"]["engine"]["trace_differs"])
        t[name] = {"n": len(rs), "engine_trace_differs": k, "cp_two_sided": list(cp_interval(k, len(rs), alpha)) if rs else None,
                   "model_trace_differs": sum(1 for r in rs if r["tick"].get("model", {}).get("trace_differs")),
                   "first_probe_engine_trace_differs": sum(1 for r in rs if r.get("tick_v1", {}).get("engine", {}).get("trace_differs")),
                   "final_state_differs": sum(1 for r in rs if r["tick"]["engine"].get("blocks_with_final_state_diff"))}
    out["timing_visible_on_accepted"] = t
    return out


# ----------------------------------------------------------------------------- output

def pct(p):
    if p is None:
        return "--"
    x = 100 * p
    if x >= 99.95:
        return "100"
    if x == 0:
        return "0"
    return f"{x:.2g}" if x < 10 else f"{x:.0f}"


def num(n):
    return f"{n:,}".replace(",", "{,}")


def tex_escape(s):
    return s.replace("_", "\\_").replace("%", "\\%").replace("&", "\\&")


ROWS = [  # (claim id, table label)
    ("pbt_layouts", "PBT layouts, engine and model agree"),
    ("pbt_epoch1_observers", "PBT observer outputs"),
    ("vanilla_vs_spec", "vanilla vs spec and MCHPRS, vectors"),
    ("vanilla_parts_vs_spec", "vanilla, parts, vectors"),
    ("tick_model_vs_redpiler", "tick model vs redpiler, runs"),
    ("tick_model_vs_vanilla_residual", "tick model vs vanilla, residual runs"),
    ("lean_negctl", "Lean negative controls unrefuted"),
    ("shipped_wrong_accepts", "shipped mutants accepted"),
    ("mut_proved_but_differs", "proved mutants that differ on the engine"),
    ("mut_model_vs_engine", "mutants where model and engine differ"),
]


def write_tex(path, claims, kill, wire, alpha):
    by = {c["id"]: c for c in claims}
    L = [r"% generated by tools/conf_bounds.py; do not edit",
         r"\begin{table*}[t]",
         r"\caption{Upper confidence bounds for the failure rate behind each measured count. Exact Clopper-Pearson, one-sided, "
         + f"{100 * (1 - alpha):.0f}" + r"\,\%; for a count of 0 this is $1-\alpha^{1/n}\approx 3/n$. Trials of one layout are not independent, so the last column gives the bound with the layout (or circuit) as the unit of trial. The $n$ trials are runs, vectors, layouts or mutants as named.}",
         r"\label{tab:bounds}", r"\centering\footnotesize",
         r"\begin{tabular}{@{}lrrrr@{}}", r"\toprule",
         r"claim & failures & trials & bound (\%) & per layout (\%) \\", r"\midrule"]
    for cid, label in ROWS:
        c = by[cid]
        cl = c.get("cluster_level")
        L.append(f"{tex_escape(label)} & {c['failures']} & {num(c['trials'])} & {pct(c['cp_upper_one_sided'])} & "
                 + (f"{pct(cl['cp_upper_one_sided'])} ({cl['n']})" if cl else "--") + r" \\")
    if wire:
        w = wire["wrong_accepts"]
        L.append(f"wrong \\ACC{{}} of independent wire and timing mutants & {w['k']} & {num(w['n'])} & {pct(w['cp_upper_one_sided'])} & "
                 f"{pct(w['layout_level']['cp_upper_one_sided'])} ({w['layout_level']['n']}) \\\\")
    L += [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    wide = kill["records"].get("wide (>16 inputs)")
    if wide:
        L += [r"\begin{table*}[t]",
              r"\caption{Kill rates of the testing baselines on the refuted mutants of the layouts with more than 16 inputs (the " + f"{wide['layouts']}" + r" layouts of the block-substitution sample, then those of the independent generator). "
              r"Pooled rate with its exact 95\,\% Clopper-Pearson interval, and a percentile interval of a bootstrap over layouts (10,000 resamples). "
              r"Mutants of one layout are correlated, so the bootstrap interval is the fairer one; it degenerates at 100\,\%.}",
              r"\label{tab:killci}", r"\centering\footnotesize",
              r"\begin{tabular}{@{}lrrrr@{}}", r"\toprule",
              r"method & detected / mutants & rate (\%) & Clopper-Pearson (\%) & layout bootstrap (\%) \\", r"\midrule"]
        for m, label in (("random", "4096 random vectors"), ("struct1", "structured S1 (0, 1, walking)"),
                         ("struct2", "structured S2 (S1, 2-hot, 2-cold)"), ("cosim", "co-simulation")):
            p = wide.get(m, {}).get("pooled")
            if not p:
                continue
            b = p["layout_bootstrap"]
            L.append(f"{label} & {p['k']}/{p['n']} & {pct(p['rate'])} & {pct(p['cp_lo'])}--{pct(p['cp_hi'])} & "
                     + (f"{pct(b[0])}--{pct(b[1])}" if b else "--") + r" \\")
        ww = (wire or {}).get("baselines", {}).get("wide")
        if ww:
            L.append(r"\midrule")
            L.append(f"\\multicolumn{{5}}{{@{{}}l}}{{independent generator, {ww['layouts']} wide layouts}} \\\\")
            for m, label in (("random", "4096 random vectors"), ("struct1", "structured S1"),
                             ("struct2", "structured S2"), ("cosim", "co-simulation")):
                p = ww.get(m, {}).get("pooled")
                if p:
                    b = p["layout_bootstrap"]
                    L.append(f"{label} & {p['k']}/{p['n']} & {pct(p['rate'])} & {pct(p['cp_lo'])}--{pct(p['cp_hi'])} & "
                             + (f"{pct(b[0])}--{pct(b[1])}" if b else "--") + r" \\")
        L += [r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""]
    # two sentences
    p2, ob, vn, tk, nc = by["pbt_layouts"], by["pbt_epoch1_observers"], by["vanilla_vs_spec"], by["tick_model_vs_redpiler"], by["lean_negctl"]
    P = lambda c: pct(c["cp_upper_one_sided"])
    s = (f"With 95\\,\\% confidence, the model and the engines disagree on fewer than {P(p2)}\\,\\% of generated in-subset layouts "
         f"(0 in {num(p2['trials'])}), on fewer than {P(ob)}\\,\\% of observer outputs (0 in {num(ob['trials'])}) "
         f"and on fewer than {P(tk)}\\,\\% of recorded tick runs (0 in {num(tk['trials'])}). "
         f"These bounds are for the generator's distribution, not for all layouts. "
         f"Vanilla Minecraft agreed on all {num(vn['trials'])} probed vectors, which bounds the per-vector rate below {P(vn)}\\,\\%. "
         f"The vectors come from {vn['cluster_level']['n']} layouts, and with the layout as the unit the bound is {pct(vn['cluster_level']['cp_upper_one_sided'])}\\,\\%. "
         f"All {nc['trials']} negative controls were refuted, which bounds the unrefuted share of that family below {P(nc)}\\,\\%.")
    L += [r"% short paragraph", s, ""]
    if wire:
        w = wire["wrong_accepts"]
        b = wire["baselines"]
        t = wire["timing_visible_on_accepted"].get("repeater_delay", {})
        nl = len({r for r in w["per_layout"]})
        L += [r"% independent mutants",
              (f"A second generator, written from the layout format alone, produced {num(wire['mutants'])} mutants "
               f"(wire, component, timing and port faults on {nl} layouts). "
               f"The gate accepted {w['k']} of the {num(w['n'])} that differ from the specification: below {pct(w['cp_upper_one_sided'])}\\,\\% per mutant "
               f"and below {pct(w['layout_level']['cp_upper_one_sided'])}\\,\\% per layout at 95\\,\\%."
               + (f" It accepted all {t['n']} repeater-delay changes, as it must, because delays do not change the steady state; "
                  f"the tick trace differs in {t['engine_trace_differs']} of them." if t.get("n") else "")), ""]
    open(path, "w").write("\n".join(L))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--boot", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--wire", default=os.path.join(R, "exp_mut2", "results.json"))
    ap.add_argument("--out-dir", default=os.path.join(R, "exp_mut2"))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    selftest()
    if a.selftest:
        return
    claims = [finish(c, a.alpha, a.boot, a.seed) for c in collect()]
    out = {"alpha": a.alpha, "bootstrap": {"resamples": a.boot, "seed": a.seed, "unit": "layout"},
           "claims": claims, "killrate": killrate_bounds(a.alpha, a.boot, a.seed),
           "mutants": mutants_bounds(a.alpha, a.boot, a.seed)}
    wire = wire_bounds(a.wire, a.alpha, a.boot, a.seed) if os.path.exists(a.wire) else None
    if wire:
        out["wire_mutants"] = wire
    os.makedirs(a.out_dir, exist_ok=True)
    json.dump(out, open(os.path.join(a.out_dir, "bounds.json"), "w"), indent=1)
    write_tex(os.path.join(a.out_dir, "bounds.tex"), claims, out["killrate"], wire, a.alpha)
    print(f"{'claim':34s} {'k':>4s} {'n':>7s} {'CP up 95%':>10s} {'3/n':>9s} {'layout-level':>14s}")
    for c in claims:
        cl = c.get("cluster_level")
        print(f"{c['id']:34s} {c['failures']:4d} {c['trials']:7d} {100 * c['cp_upper_one_sided']:9.4f}% "
              f"{(str(round(100 * c['rule_of_three'], 4)) + '%') if c['rule_of_three'] else '-':>9s} "
              + (f"{100 * cl['cp_upper_one_sided']:.2f}% ({cl['with_failures']}/{cl['n']})" if cl else ""))
    if wire:
        w = wire["wrong_accepts"]
        print(f"wire mutants: wrong accepts {w['k']}/{w['n']}, CP upper {100 * w['cp_upper_one_sided']:.3f}%, layout-level "
              f"{100 * w['layout_level']['cp_upper_one_sided']:.1f}% ({w['layout_level']['n']} layouts)")


if __name__ == "__main__":
    main()
