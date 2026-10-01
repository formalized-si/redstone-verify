#!/usr/bin/env python3
"""Generate the paper's numbers, tables and result sentences from results/*.json.

  python3 paper/gen.py      (run `make check bench` and the experiments first)
"""
import ast
import collections
import glob
import json
import math
import os
import re
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "paper")
R = os.path.join(ROOT, "results")


def load(path, default=None):
    p = os.path.join(R, path)
    return json.load(open(p)) if os.path.exists(p) else default


def tex(s):
    return (str(s).replace("\\", "\\textbackslash{}").replace("_", "\\_").replace("&", "\\&")
            .replace("%", "\\%").replace("$", "\\$").replace("#", "\\#").replace("{", "\\{").replace("}", "\\}"))


def num(n):
    return f"{n:,}".replace(",", "{,}")


def write(name, text):
    open(os.path.join(P, name), "w").write(text)


numbers = {}
funnel_ast = ast.parse(open(os.path.join(ROOT, "tools", "verify.py")).read())
bound = next(node.value for node in funnel_ast.body if isinstance(node, ast.Assign)
             and any(isinstance(target, ast.Name) and target.id == "BOUND" for target in node.targets))
assert isinstance(bound, ast.List) and len(bound.elts) == 10, "update the paper's bound-file enumeration"
numbers["NumBoundFiles"] = str(len(bound.elts))


def lines(path):
    return sum(1 for _ in open(os.path.join(ROOT, path)))


numbers["NumLinesGraphV"] = lines("tools/graph2v.py")
numbers["NumLinesRsv"] = lines("rsv/src/main.rs")
numbers["NumLinesMod"] = lines("tools/mcshots/src/main/java/rs/shots/RsShots.java")

# ---------------------------------------------------------------- audit
adv = load("adversarial.json", [])
SHORT = {  # before, short form for the table
    "miter name clash (g_y)": r"\ACC{} + certificate",
    "multi-bit output": r"\ACC{} + certificate",
    "comma-continued port list": r"\ACC{} + certificate",
    "x in spec is not a don't-care": "proof passed; then crash",
    "undriven spec output": "crash",
    "sequential spec (flip-flop)": r"\REJ{}, wrong reason",
    "sequential spec (latch)": "crash",
    "port names clash with model wires": "crash",
    "floating wire": r"\ACC{} + certificate",
    "wire on a lever": r"\ACC{} + certificate",
    "duplicate lever name": r"\REJ{}, confusing",
    "arithmetic in spec is certified": r"\REJ{} (no certificate)",
    "stale certificate in a reused --keep dir": r"\ACC{}, stale certificate",
    "spec defines a module named like the model": r"\REJ{} (held)",
    "spec defines a module named like the miter": r"\REJ{} (held)",
    "implicit net in spec": r"\REJ{} (held)",
    "forged LRAT proof (lying solver)": r"forged proof accepted$^\dagger$",
    "solver rewrites the CNF it was given": r"certificate for a swapped CNF$^\dagger$",
    "combinational loop in spec": r"proof vacuous; \REJ{} by accident",
    "x from an out-of-range index": r"\REJ{} by accident",
    "division by zero in spec": r"\ACC{} + certificate (0.1)",
    "verified checker missing (cake_lpr)": r"\ACC{}, cake\_lpr optional",
}
rows = []
for r in adv:
    after = (r"\ACC{}" if r["got"] == "ACCEPT" else r"\REJ{}") + (f" @{r['first_fail']}" if r["first_fail"] else "")
    rows.append(f"{tex(r['name'])} & {SHORT.get(r['name'], tex(r['before'] or ''))} & {after} \\\\")
numbers["NumAdvCases"] = len(adv)
numbers["NumAdvFalseAccept"] = sum(1 for r in adv if (r["before"] or "").startswith("ACCEPT"))
numbers["NumWrongAccepts"] = numbers["NumAdvFalseAccept"] + sum(1 for r in adv if (r["before"] or "").startswith("epoch 0.1: ACCEPT"))
write("tab_audit.tex", r"""\begin{table}[t]
\caption{Adversarial audit of the funnel. ``Before'' is measured by running the older code on the same input
(epoch 0 unless marked 0.1, the version after the first fixes); ``now'' is the verdict and the first failing stage.
The five cases before the last were found while rebuilding the certificate. $^\dagger$A lying solver: the circuit is correct,
but the certificate could be forged. The correct verdict is \REJ{} except for ``arithmetic in spec is certified''.}
\label{tab:audit}
\centering\footnotesize
\setlength{\tabcolsep}{3pt}
\begin{tabular}{@{}p{0.43\columnwidth}p{0.3\columnwidth}l@{}}
\toprule
case & before & now \\
\midrule
""" + "\n".join(rows) + r"""
\bottomrule
\end{tabular}
\end{table}
""")

# ---------------------------------------------------------------- PBT
pbt = load("pbt/campaign2_seed11_n20000.json", {})
c = pbt.get("counts", {})
numbers["NumPbtN"] = num(pbt.get("n", 0))
numbers["NumPbtOk"] = num(c.get("ok", 0))
numbers["NumPbtOldMin"] = len(glob.glob(os.path.join(R, "pbt", "campaign1_unbuildable", "*.rsl")))
write("pbt_sentence.tex",
      f"we generated {num(pbt.get('n', 0))} layouts (seed {pbt.get('seed')}). "
      f"{num(c.get('ok', 0))} fell inside the supported subset, {num(c.get('unsupported', 0))} used unsupported "
      f"components, {num(c.get('sequential', 0))} had feedback loops and {num(c.get('extract', 0))} oscillated. "
      f"Of the in-subset layouts, {num(pbt.get('ok_live', 0))} had at least one non-constant output. Of those, "
      f"{num(pbt.get('ok_live_with_components', 0))} contained a torch, repeater or comparator. "
      f"Graphs had up to {pbt.get('max_nodes')} nodes (mean {pbt.get('mean_nodes', 0):.1f}). "
      f"The model, the vanilla-port engine and redpiler agreed on every lever assignment of every one of them "
      f"({pbt.get('mismatches', 0)} mismatches).\n")

# ---------------------------------------------------------------- benchmark
bench = load("bench.json", [])
ORDER = ["not", "and2", "nand2", "xor2", "xnor2", "imply2", "mux2", "maj3", "half_adder", "full_adder",
         "dec2to4", "c17", "mul2", "add4", "add8", "add12", "add15", "eq8", "eq12", "eq16",
         "or17", "or24", "or32", "and24", "and32"]
circuits = [c for c in ORDER if any(r["circuit"] == c for r in bench)]
circuits += sorted({r["circuit"] for r in bench} - set(circuits))
numbers["NumBenchCircuits"] = len(circuits)
brow = []
wide_mut, wide_escape = 0, 0
for cn in circuits:
    rs = [r for r in bench if r["circuit"] == cn]
    seed = next((r for r in rs if r["role"] == "seed"), None)
    cands = [r for r in rs if r["role"] == "cand" and r["verdict"] == "ACCEPT"]
    best = min(cands, key=lambda r: r["blocks"]) if cands else None
    muts = [r for r in rs if r["role"] == "mutant"]
    spec = open(os.path.join(ROOT, "circuits", cn, "spec.v")).read()
    head = re.search(r"\((.*?)\);", spec, re.S).group(1)
    nin, nout = head.count("input"), head.count("output")
    ref = best or seed
    t = ref["time_s"] if ref else {}
    pc = (t.get("prove") or 0) + (t.get("certify") or 0)
    cnf = "/".join(ref["cnf"]) if ref and ref.get("cnf") else "--"
    crit = max((ref.get("critical_path_rt") or {"": 0}).values()) if ref else "--"
    if nin > 16:
        wide_mut += sum(r["verdict"] == "REJECT" for r in muts)
        wide_escape += sum(bool(r["tests_pass"]) for r in muts if r["verdict"] == "REJECT")
    cp = lambda r: max((r.get("critical_path_rt") or {"": 0}).values())
    pair = lambda f: f"{f(seed)}/{f(best)}" if seed and best else (str(f(seed)) if seed else "--")
    brow.append(" & ".join([
        tex(cn), f"{nin}/{nout}",
        str(seed["blocks"]) if seed and seed["verdict"] == "ACCEPT" else "--",
        str(best["blocks"]) if best else "--",
        pair(lambda r: r["components"]), pair(cp), pair(lambda r: r["glitches"]),
        f"{pc:.2f}", cnf, (f"{ref['proof_bytes'] / 1000:.0f}" if ref and ref.get("proof_bytes") else "--"),
        f"{sum(r['verdict'] == 'REJECT' for r in muts)}/{len(muts)} ({sum(bool(r['tests_pass']) for r in muts if r['verdict'] == 'REJECT')})" if muts else "--",
    ]) + r" \\")
numbers["NumWideEscape"] = f"{wide_escape} of {wide_mut}"
env = json.load(open(os.path.join(ROOT, "results", "bench_env.json")))
bench_env = (f"{env['cpu'].replace(' Processor', '')}, {env['cores']} vCPU, load at most "
             f"{math.ceil(env['max_row_load'] * 10) / 10:.1f}")
write("tab_bench.tex", r"""\begin{table*}[t]
\caption{Benchmark. Blocks count every block, including levers, lamps and floor. ``Best'' is the fewest blocks among the accepted candidates listed (hand-designed, agent, hill-climb), not a claim of optimality. Time: prove + certify of the best layout on an idle AWS server (BENCHENV). CNF and proof sizes are of the best layout. Mutants: shipped mutants (a dropped repeater; for AND2 a longer side wire) rejected / total, and in parentheses how many of the rejected pass co-simulation (exhaustive up to 16 inputs, else structured plus 4096 random vectors); -- means none shipped. Components, critical path (redstone ticks, model; crit.\ rt) and glitches (engine, all vectors) are seed/best: compact layouts tend to be slower and glitchier.}
\label{tab:bench}
\centering\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabular}{@{}lrrrrrrrrrr@{}}
\toprule
circuit & in/out & seed & best & comp. & crit.\ rt & glitches & prove+cert s & CNF vars/cl. & LRAT kB & mutants (tests pass) \\
\midrule
""".replace("BENCHENV", bench_env) + "\n".join(brow) + r"""
\bottomrule
\end{tabular}
\end{table*}
""")
missing = [c for c in ORDER if not any(r["circuit"] == c for r in bench)]
assert not missing, f"results/bench.json lacks {missing}: run the full tools/bench.py before gen.py"
acc = [r for r in bench if r["role"] in ("seed", "cand")]
n_acc = sum(r["verdict"] == "ACCEPT" for r in acc)
tp = [((r["time_s"].get("prove") or 0) + (r["time_s"].get("certify") or 0)) for r in acc if r["verdict"] == "ACCEPT"]
tt = [sum(v for v in r["time_s"].values() if v) for r in acc if r["verdict"] == "ACCEPT"]
gains, clean_gains, best_gaming = [], [], 0
GAMING = ("cand_hillclimb", "cand_levers_on_blocks", "cand_lever_on_block")
for cn in circuits:
    rs = [r for r in bench if r["circuit"] == cn]
    seed = next((r for r in rs if r["role"] == "seed" and r["verdict"] == "ACCEPT"), None)
    cands = [r for r in rs if r["role"] == "cand" and r["verdict"] == "ACCEPT"]
    if seed and cands:
        gains.append((cn, seed["blocks"], min(r["blocks"] for r in cands)))
        best_r = min(cands, key=lambda r: r["blocks"])
        best_gaming += any(g in best_r["layout"] for g in GAMING)
        clean = [r for r in cands if not any(g in r["layout"] for g in GAMING)]
        if clean:
            clean_gains.append((cn, seed["blocks"], min(r["blocks"] for r in clean)))
if bench:
    # Gaming is counted by content (tools/e3_records.py, docs/exp/e3-records.md), not by file name:
    # a candidate is unclean if it has a lever on a torch block or on the lamp or is a hill-climb output.
    e3 = (load("e3_records.json") or {}).get("summary")
    if e3:
        n_gam = e3["content_check"]["with_named_gaming_move"]
        cc = e3["clean_by_content"]["rows"]
        lo = min(r["reduction_pct"] for r in cc)
        hi = max(r["reduction_pct"] for r in cc)
        gaming_txt = (f"By content, {n_gam} of the {len(gains)} best layouts use moves that \\cref{{tab:lessons}} calls "
                      f"objective gaming; "
                      f"without such candidates, {len(cc)} circuits keep a smaller certified layout, by {lo}--{hi}\\,\\%. "
                      f"All reductions are relative to our own seeds; by bounding-box volume no best layout is clearly smaller "
                      f"than the smallest Minecraft Wiki design of the same function.")
    else:
        gaming_txt = (f"{best_gaming} of the {len(gains)} best layouts use moves that \\cref{{tab:lessons}} calls "
                      f"objective gaming (levers on the torch block or on the lamp, a block instead of wire to save floor); "
                      f"excluding such layouts, {len(clean_gains)} circuits still have a smaller certified layout, by "
                      f"{min(100 * (s - b) / s for _, s, b in clean_gains):.0f}--{max(100 * (s - b) / s for _, s, b in clean_gains):.0f}\\,\\%.")
    write("bench_sentence.tex",
          f"All {n_acc} of {len(acc)} seed and candidate layouts were accepted. Proof plus certificate took "
          f"{min(tp):.2f}--{max(tp):.2f}\\,s per layout and the whole funnel {min(tt):.1f}--{max(tt):.1f}\\,s, dominated by "
          f"co-simulation. Compact candidates reduced the block count for {len(gains)} circuits, by "
          f"{min(100 * (s - b) / s for _, s, b in gains):.0f}--{max(100 * (s - b) / s for _, s, b in gains):.0f}\\,\\% "
          f"(\\cref{{tab:bench}}). {gaming_txt}\n")

# ---------------------------------------------------------------- testing baselines
sc_rows = load("scaling.json", [])
ex = {}
for r in sc_rows:
    if r.get("exhaustive_sim_s"):
        fam = r["circuit"].rstrip("0123456789")
        if r["n"] >= ex.get(fam, (0, 0))[0]:
            ex[fam] = (r["n"], r["exhaustive_sim_s"])
proj = [t * 2 ** (32 - n) / 86400 for n, t in ex.values()] or [0]
days_lo, days_hi = min(proj), max(proj)
sc_bitsim = load("scaling_bitsim.json")
assert sc_bitsim is not None and len(sc_bitsim) == 20, "missing complete idle-host enumeration data"
bus32 = [r for r in sc_bitsim if r["n_inputs"] == 32]
assert len(bus32) == 2 and all(r["verdicts"]["bitsim"] == ["pass"] for r in bus32)
assert all(r["stats"]["bitsim"]["n"] == 5 and r["last"]["bitsim"]["vectors_enumerated"] == 2**32 for r in bus32)
bus32_lo, bus32_hi = sorted(r["stats"]["bitsim"]["median"] for r in bus32)
kr = load("baselines/killrate.json")
if kr:
    import statistics
    # results/baselines/summary.md: the study re-run on the LRAT funnel (the epoch-0.1 one is in epoch01/)
    METHODS = [("random", "4096 random (engine)"), ("struct1", "0, 1, walking 1/0 (engine)"),
               ("struct2", "+ 2-hot/2-cold (engine)"),
               ("cosim", "co-simulation: both sets"),
               ("bitsim", "bit-parallel enum. (model)"),
               ("abc_cec", "ABC \\texttt{\\&cec} (unverified)"), ("proof", "SAT proof (Yosys)"),
               ("cert", "certify: CNF + LRAT")]
    refuted = lambda rs: [r for r in rs if r.get("funnel", {}).get("prove_ok") is False]
    recs = refuted(kr["records"])
    bus = [r for r in recs if r.get("family") == "bus"]
    add = [r for r in recs if r.get("circuit") == "add15"]
    eqs = [r for r in recs if r.get("circuit") == "eq16"]
    small = [r for r in recs if r["n_inputs"] <= 16]
    ship = refuted(kr["shipped"])
    assert len(bus) + len(add) + len(eqs) + len(small) == len(recs), "unexpected mutant group in killrate.json"

    def det(rs, m):
        return sum(1 for r in rs if r.get(m, {}).get("verdict") == "detect")

    def med(rs, m):
        ts = [r[m]["time_s"] for r in rs if r.get(m, {}).get("time_s") is not None]
        return statistics.median(ts) if ts else float("nan")

    def sec(x):
        return f"{x:.2f}" if x < 1 else (f"{x:.1f}" if x < 10 else f"{x:.0f}")

    def rng(a, b):
        lo, hi = sorted((a, b))
        return sec(lo) if sec(lo) == sec(hi) else f"{sec(lo)}--{sec(hi)}"
    trows = [f"{name} & {det(bus, m)} & {det(add, m)} & {det(eqs, m)} & {det(ship, m)} & "
             f"{sec(med(bus, m))} & {rng(med(add, m), med(eqs, m))} \\\\" for m, name in METHODS]
    loads = [x for r in recs + ship for x in (r["load_start"][0], r["load_end"][0])]
    write("tab_baselines.tex", r"""\begin{table}[t]
\caption{Detection of mutants that the proof refutes, by method. Bus: single-block mutants of the OR-17,
OR-24 and AND-24 seeds; add31, eq32: the first 60 refuted single-block mutants of the 31-input ripple adder
and the 32-input equality comparator; ship.: the 48 hand-made mutants. All methods also detect a sample of
210 refuted mutants of the $\le$5-input circuits. Engine methods run on the vanilla-port engine. Structured:
all-zero, all-one, walking one and walking zero ($2n{+}2$ vectors). Co-simulation: the structured set, then
4096 random vectors. Median time per mutant, single runs on an Apple M4 under load.}
\label{tab:baselines}
\centering\footnotesize
\setlength{\tabcolsep}{2.5pt}
\begin{tabular}{@{}lrrrrrr@{}}
\toprule
 & \multicolumn{4}{c}{detected} & \multicolumn{2}{c}{median s} \\
\cmidrule(lr){2-5}\cmidrule(l){6-7}
method & bus & add31 & eq32 & ship. & bus & 31--32 \\
 & """ + f"{len(bus)} & {len(add)} & {len(eqs)} & {len(ship)}" + r""" & & \\
\midrule
""" + "\n".join(trows) + r"""
\bottomrule
\end{tabular}
\end{table}
""")
    allm = recs + ship
    esc_ship = [r for r in ship if r["random"]["verdict"] != "detect"]
    s1_add = len(add) - det(add, "struct1")
    # the sentence below states these; fail loudly if the data stop supporting them
    assert det(bus, "struct1") == len(bus) and det(eqs, "struct1") == len(eqs) and s1_add > 0
    assert all(r["random"]["verdict"] == "detect" for r in add if r["struct1"]["verdict"] != "detect")
    assert det(allm, "cosim") == len(allm) and det(allm, "bitsim") == len(allm) and det(allm, "abc_cec") == len(allm)
    pc = lambda rs: statistics.median(r["proof"]["time_s"] + r["cert"]["time_s"] for r in rs)
    cec_max = max(r["abc_cec"]["time_s"] for r in allm)
    cec_bound = next(b for b in (0.1, 0.2, 0.5, 1, 2, 5, 10, 60, 1e9) if b > cec_max)
    write("baselines_sentence.tex",
          f"\\Cref{{tab:baselines}} compares testing, enumeration and proof on {len(allm)} mutants that the proof "
          f"refutes, measured with the LRAT pipeline of \\cref{{sec:funnel}}. About 4096 uniform random vectors on the engine "
          f"miss {len(bus) - det(bus, 'random')} of the {len(bus)} bus mutants. They also miss "
          f"{len(eqs) - det(eqs, 'random')} of {len(eqs)} mutants of the 32-input equality comparator, which outputs 1 "
          f"only when $a = b$. A structured set of $2n{{+}}2$ vectors (all-zero, all-one, walking one, walking zero) "
          f"kills all of these in about {med(bus + eqs, 'struct1'):.1f}\\,s. It misses {s1_add} of {len(add)} mutants "
          f"of the 31-input adder, which random vectors catch. Neither family suffices alone; together they catch all "
          f"of these refuted mutants. So above 16 inputs the funnel's co-simulation now runs both, structured vectors first. This "
          f"catches all {len(esc_ship)} shipped mutants that random vectors alone passed. Exhaustive bit-parallel "
          f"simulation of the extracted model, the object the proof reasons about, detects every mutant. At 31--32 "
          f"inputs it needs a median of {rng(med(add, 'bitsim'), med(eqs, 'bitsim'))}\\,s to the first "
          f"counterexample. All $2^{{32}}$ vectors of an accepted 32-input bus take {bus32_lo:.0f}--{bus32_hi:.0f}\\,s on one Linux core; the "
          f"{days_lo:.0f}--{days_hi:.0f} days of \\cref{{fig:scaling}} are \\emph{{engine}} time. ABC's "
          f"\\texttt{{cec}} decides each of these miters in under {cec_bound:g}\\,s. The proof and the LRAT certificate take a "
          f"median of {sec(pc(bus))}\\,s per bus mutant and {rng(pc(add), pc(eqs))}\\,s per mutant of the 31- and "
          f"32-input circuits.\n")
else:
    write("baselines_sentence.tex", "(pending)\n")
    write("tab_baselines.tex", "")

# ---------------------------------------------------------------- certificates
cert_rows = [r for r in bench if r["role"] in ("seed", "cand") and r["verdict"] == "ACCEPT" and r.get("aig_ands")]
if cert_rows:
    assert not any(r.get("trivial") for r in cert_rows), "a certificate is trivial"
    small = min(cert_rows, key=lambda r: r["aig_ands"])
    big = max(cert_rows, key=lambda r: int(r["cnf"][0]))
    write("cert_sentence.tex",
          f"None of the {len(cert_rows)} certificates is trivial. The smallest AIG ({tex(small['circuit'])}) has "
          f"{num(small['aig_ands'])} AND gates. The largest CNF ({tex(big['circuit'])}) has {num(int(big['cnf'][0]))} "
          f"variables and {num(int(big['cnf'][1]))} clauses, with a {big['proof_bytes'] / 1e6:.1f}\\,MB LRAT proof.\n")
else:
    write("cert_sentence.tex", "(pending)\n")

# ---------------------------------------------------------------- Lean
lean = json.load(open(os.path.join(ROOT, "lean", "results.json"))) if os.path.exists(os.path.join(ROOT, "lean", "results.json")) else []
if lean:
    acc_l = [r for r in lean if "/mutants/" not in r["layout"]]
    mut_l = [r for r in lean if "/mutants/" in r["layout"]]
    proved = [r for r in acc_l if r["verdict"] == "PROVED"]
    assert all(r["verdict"] == "FAILED" for r in mut_l)
    numbers["NumLeanProved"] = len(proved)
    big_l = max(proved, key=lambda r: r["nodes"])
    write("lean_sentence.tex",
          f"All {len(proved)} accepted layouts we translated are proved ({sum(r['kernel_route'] for r in proved)} of them "
          f"also kernel-only), in {min(r['lean_s'] for r in proved):.1f}--{max(r['lean_s'] for r in proved):.1f}\\,s each "
          f"including Lean start-up; the largest graph ({tex(big_l['layout'].split('/')[1])}) has {big_l['nodes']} nodes. "
          f"All {len(mut_l)} mutants fail with a counterexample that the engine confirms.\n")
else:
    write("lean_sentence.tex", "(pending)\n")

# ---------------------------------------------------------------- Lean stage of the gate
lg = load("lean_gate.json")
if lg:
    rows = [r for r in lg["layouts"] if r["accepted"]]
    kern = [r for r in rows if r["route"] == "kernel"]
    bvd = [r for r in rows if r["route"] == "bv_decide"]
    assert all(r["proved"] for r in rows) and not any(r["proved"] for r in lg["layouts"] if r["mutant"])
    worst = max(bvd, key=lambda r: r["seconds"])
    PARTS = ("alu4", "alu8", "sevenseg", "sevenseg2")
    numbers["NumPartMutants"] = sum(1 for r in lg["layouts"] if r["mutant"] and r["circuit"] in PARTS)
    assert all(r["accepted"] for r in rows if r["circuit"] in PARTS and not r["mutant"])
    write("leangate_sentence.tex",
          f"In \\tool{{make check}}, {len(rows)} accepted layouts and {sum(r['mutant'] for r in lg['layouts'])} mutants are also run through this stage on their own. "
          f"{len(kern)} of the layouts take the kernel route, in at most "
          f"{max(r['seconds'] for r in kern):.1f}\\,s each. {len(bvd)} take \\texttt{{bv\\_decide}}, in at most "
          f"{worst['seconds']:.1f}\\,s ({tex(worst['circuit'])}). All the mutants fail "
          f"it. It costs {100 * lg['lean_seconds'] / lg['total_seconds']:.0f}\\,\\% of the suite's "
          f"verification time.\n")
else:
    write("leangate_sentence.tex", "(pending)\n")

# ---------------------------------------------------------------- Lean: negative controls and axiom audit
nc = load("lean_negctl.json")
if nc:
    sm = nc["summary"]
    assert sm["refuted"] == sm["mutants"] and sm["native"] == 0 and not sm["unrefuted"]
    write("negctl_sentence.tex",
          f"We also prove, for each of the {sm['mutants']} mutants, that it does \\emph{{not}} implement its "
          f"specification. On one input vector, the lamps that the Lean evaluator settles to differ from the "
          f"specification's output, and the steady state is unique. All {sm['refuted']} refutations go through "
          f"\\texttt{{decide +kernel}}. So a rejection no longer rests on a proof search that happened to fail.\n")
else:
    write("negctl_sentence.tex", "(pending)\n")

ax = load("lean_axioms.json")
if ax:
    t = ax["total"]
    assert ax["ok"] and not ax["unguarded"] and t["other"] == 0
    numbers["NumLeanTheorems"] = t["theorems"]
    write("axioms_sentence.tex",
          f"None of the {num(t['theorems'])} theorems in the repository uses \\texttt{{sorry}} or an axiom of our own. "
          f"A generated file pins each theorem's axiom list with \\texttt{{\\#guard\\_msgs in \\#print axioms}}, so "
          f"the build fails when any list changes, and the audit fails when a theorem has no guard. "
          f"\\Cref{{tab:axioms}} counts the theorems by what they trust.\n")
    write("tab_axioms.tex", r"""\begin{table}[t]
\caption{The Lean theorems by what \texttt{\#print axioms} shows. The kernel's own axioms are \texttt{propext}, \texttt{Quot.sound} and \texttt{Classical.choice}.}
\label{tab:axioms}
\centering\footnotesize
\begin{tabular}{@{}lrl@{}}
\toprule
route & theorems & trusts beyond the kernel \\
\midrule
kernel only & %s & nothing \\
\texttt{bv\_decide} & %s & compiled LRAT checker \\
\texttt{native\_decide} & %s & compiled Lean code \\
\bottomrule
\end{tabular}
\end{table}
""" % (num(t["kernel_only"]), num(t["bv_decide"]), num(t["native_decide"])))
else:
    write("axioms_sentence.tex", "(pending)\n")
    write("tab_axioms.tex", "")

# ---------------------------------------------------------------- third-party compilers (epoch 1)
tps = load("thirdparty/summary.json")
if tps:
    tpm = [r for r in tps if r["kind"] != "diagnostic"]
    tpt = load("thirdparty/table.json")
    ll = load("thirdparty/summary_leanlong.json") or []
    ll_ok = sorted(r["entry"].split("__")[1] for r in ll if r["verdict"] == "ACCEPT")
    ll_bad = sorted(r["entry"].split("__")[1] for r in ll if r["verdict"] != "ACCEPT")
    assert all(r["first_fail"] == "lean" for r in ll if r["verdict"] != "ACCEPT")
    def names(xs):
        return "none" if not xs else xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]
    ll_t = sorted(r["entry"].split("__")[1] for r in ll if r["verdict"] == "ACCEPT" and r.get("max_ticks"))
    ll_ticks = (f" ({names(ll_t)} with a 600-tick settle limit)" if ll_t else "")
    ll_fail_txt = " and ".join(
        f"{'times out' if 'timeout' in (r.get('lean') or '') else 'fails'} on {r['entry'].split('__')[1]}"
        for r in sorted((r for r in ll if r["verdict"] != "ACCEPT"), key=lambda r: ("timeout" in (r.get("lean") or ""), r["entry"])))
    nword = lambda n: (["No", "One", "Two", "Three", "Four", "Five"] + [str(n)] * 99)[n]
    rat = [r["blocks"] / r["ours_best"][0] for r in tpt if r["tool"] == "reda" and r["verdict"] == "ACCEPT"
           and r.get("ours_best") and isinstance(r["blocks"], int)]
    fa = next(r for r in tps if r["entry"] == "redstone-compiler__shipped__full_adder")
    ours_fa = min(b["blocks"] for b in bench if b["layout"].startswith("circuits/full_adder/")
                  and b["role"] in ("seed", "cand") and b["verdict"] == "ACCEPT")
    assert fa["verdict"] == "ACCEPT" and fa["blocks"] < ours_fa
    numbers["NumTpLayouts"] = len(tpm)
    numbers["NumTpAccepted"] = sum(r["verdict"] == "ACCEPT" for r in tpm)
    shipped = [r for r in tpm if r["kind"].startswith("shipped")]
    comp = [r for r in tpm if not r["kind"].startswith("shipped")]
    assert all(r["verdict"] == "ACCEPT" for r in shipped)
    numbers["NumTpComp"] = len(comp)
    numbers["NumTpCompAcc"] = sum(r["verdict"] == "ACCEPT" for r in comp)
    bt = {t: (sum(r["verdict"] == "ACCEPT" for r in comp if r["tool"] == t), sum(r["tool"] == t for r in comp))
          for t in ("reda", "redstone-compiler", "rtl2mc")}
    ntile = sum(r["kind"].startswith("shipped-tile") for r in shipped)
    rejects = [r for r in comp if r["verdict"] == "REJECT" and r["first_fail"] != "lean"]
    rc_osc = sum(r["tool"] == "redstone-compiler" and r["first_fail"] == "extract" for r in rejects)
    rc_fb = sum(r["tool"] == "redstone-compiler" and r["first_fail"] == "subset" for r in rejects)
    n_unb = sum(r["tool"] == "reda" for r in rejects)
    assert len(rejects) == rc_osc + rc_fb + n_unb + sum(r["tool"] == "rtl2mc" for r in rejects)
    n_rc_cand = sum(r["kind"] == "compiled-candidate" and r["verdict"] == "ACCEPT" for r in comp)
    write("tp_sentence.tex",
          f"Of {len(tpm)} imported layouts, {len(shipped)} are files that Redstone-Compiler ships ({ntile} of them tiles), and all "
          f"get a certified \\ACC{{}}. Of the {len(comp)} compiled from our specifications, {numbers['NumTpCompAcc']} "
          f"do (REDA {bt['reda'][0]} of {bt['reda'][1]}, Redstone-Compiler {bt['redstone-compiler'][0]} of "
          f"{bt['redstone-compiler'][1]}, rtl2mc {bt['rtl2mc'][0]} of {bt['rtl2mc'][1]}; {n_rc_cand} of the {bt['redstone-compiler'][0]} are candidate layouts of four gates). "
          f"{nword(len(ll_ok + ll_bad))} REDA layouts ({names(sorted(ll_ok + ll_bad))}) pass the proof and the certificate but fail Lean at its default limits "
          f"(the adders also miss the 200-tick settle limit). With the limits lifted, {names(ll_ok)} pass{ll_ticks}; "
          f"even then \\texttt{{bv\\_decide}} {ll_fail_txt} (in the artifact). "
          f"The other {len(rejects)} \\REJ{{}}s have located causes: {rc_osc} Redstone-Compiler worlds never settle, {rc_fb} contain a feedback loop, "
          f"{n_unb} REDA layouts rest dust on nothing, and all {bt['rtl2mc'][1]} rtl2mc layouts use redstone blocks. "
          f"REDA's accepted layouts are {min(rat):.0f}--{max(rat):.0f} times larger than ours. "
          f"Redstone-Compiler's are about our size: its {fa['blocks']}-block full adder (wire outputs, no lamps or floor) is the smallest certified "
          f"one, against our {ours_fa}.\n")
else:
    numbers["NumTpLayouts"] = len(tpm)
    numbers["NumTpAccepted"] = sum(r["verdict"] == "ACCEPT" for r in tpm)
    write("tp_sentence.tex", "(pending)\n")

# ---------------------------------------------------------------- hard miters (multipliers, adders)
hm = load("hardmiters/curve.json")
if hm:
    cap = hm["cap_s"][0]
    fams = hm["seeds"]
    F = {"star": "mul: a*b spec (Yosys: CSA tree + Brent-Kung)", "arr": "mul: array spec (same architecture)",
         "wal": "mul: Wallace-tree + Kogge-Stone spec"}
    def breaks(fam, ok):
        """smallest input count at which the method failed; None if it never failed where it ran"""
        bad = [r["inputs"] for r in fams[fam] if ok(r) is False]
        return min(bad) if bad else None
    cpu_ok = lambda key: (lambda r: None if r[key] is None else not (isinstance(r[key], str)))
    M = [("Lean route (\\texttt{bv\\_decide})", lambda r: None if r["lean"] is None else r["lean"] == "proved"),
         ("Yosys \\texttt{sat} (stage 4)", lambda r: None if r["prove"] is None else r["prove"] == "proved"),
         ("ABC \\texttt{\\&cec} (unverified)", lambda r: None if r["abc"] is None else r["abc"] == "proved"),
         ("our RUP checker", cpu_ok("rup_check_cpu")),
         ("CaDiCaL LRAT", cpu_ok("cadical_cpu")),
         ("cake\\_lpr (verified)", cpu_ok("cake_lpr_cpu"))]
    maxin = {k: max(r["inputs"] for r in fams[v]) for k, v in F.items()}
    cell = lambda b: "--" if b is None else str(b)
    trows = []
    for name, ok in M:
        b = {k: breaks(v, ok) for k, v in F.items()}
        trows.append(f"{name} & {cell(b['arr'])} & {cell(b['star'])} & {cell(b['wal'])} \\\\")
    # claims the text makes
    lean_b = {k: breaks(v, M[0][1]) for k, v in F.items()}
    assert len(set(lean_b.values())) == 1 and lean_b["arr"] == 14
    assert breaks(F["arr"], M[4][1]) is None and maxin["arr"] == 32
    assert breaks(F["star"], M[5][1]) is None and breaks(F["wal"], M[5][1]) is None
    adders = [r for k, v in fams.items() if k.startswith("add") for r in v]
    add_max = max(max(r[c] for c in ("prove_cpu", "certify_cpu", "abc_cpu", "lean_cpu")) for r in adders)
    arr16 = max(fams[F["arr"]], key=lambda r: r["inputs"])
    muts = [r for rs in hm["mutants"].values() for r in rs] if isinstance(hm["mutants"], dict) else hm["mutants"]
    write("tab_hard.tex", r"""\begin{table}[t]
\caption{Hard miters: the smallest array multiplier (in inputs) at which a method needs more than """ + str(cap)
          + r"""\,s of CPU time on a 32-core server. Columns: specification of the same (array) architecture, Yosys' reading of
\texttt{*}, and a Wallace tree with a Kogge--Stone adder. -- = never, up to """ + str(maxin["arr"]) + r""" inputs (array) or """
          + str(maxin["star"]) + r""" inputs (others). Adders never exceed """ + f"{math.ceil(add_max)}" + r"""\,s.}
\label{tab:hard}
\centering\footnotesize
\begin{tabular}{@{}lrrr@{}}
\toprule
method & array & \texttt{*} & Wallace \\
\midrule
""" + "\n".join(trows) + r"""
\bottomrule
\end{tabular}
\end{table}
""")
    write("hard_sentence.tex",
          f"Against its own architecture, the certificate reaches the {maxin['arr']}-input limit of \\tool{{rsv}}: "
          f"{arr16['cnf_vars'] / 1e6:.1f}\\,M variables, a {arr16['lrat_bytes'] / 1e6:.0f}\\,MB proof, "
          f"{arr16['certify_cpu']:.0f}\\,s. Refuting a wrong layout stays easy: the SAT proof refutes each of the {len(muts)} adder and multiplier mutants "
          f"in at most {math.ceil(max((r.get('prove_cpu') or 0) for r in muts))}\\,s, even at "
          f"{max(r['inputs'] for r in muts)} inputs.\n")
else:
    write("tab_hard.tex", "")
    write("hard_sentence.tex", "(pending)\n")

# ---------------------------------------------------------------- exact tick model (G3) and sequential circuits
tx = load("tick/exact/summary.json")
if tx:
    camps = list(tx.values())
    runs = sum(c["runs"] for c in camps)
    numbers["NumTickRuns"] = num(runs)
    n_of = lambda key: sum(int(c[key].split("/")[0]) for c in camps)
    assert n_of("exact/redpiler") == runs, "exact model misses a redpiler run"
    assert n_of("exact/redstone") == n_of("redpiler/redstone (engines vs each other)")
    van = load("tick/exact/vanilla.json")["per_campaign"]
    v_order = sum(c["exact (vanilla order) = vanilla"] for c in van.values())
    resid = sum(v for c in van.values() for k, v in c.items() if k.startswith("residual: lamp turn-off"))
    resid_ok = sum(c.get("residual with every non-lamp node equal", 0) for c in van.values())
    assert resid == resid_ok == runs - v_order
    lt = load("tick/exact/lean_tick_exact.json")
    assert all(r["proved"] for r in lt.values())
    free, wit, wl = 0, 0, set()
    for r in lt.values():
        lamps = {}
        for g_ in r["glitch"].values():
            for lamp, v in g_.items():
                lamps.setdefault(lamp, []).append(v.get("free"))
        for fs in lamps.values():
            free += all(fs)
            wit += not all(fs)
            wl |= set() if all(fs) else {r["name"]}
    lk = load("tick/exact/lean_tick_exact_kernel.json")
    write("tick_sentence.tex",
          f"On {num(runs)} recorded runs in {len(camps)} campaigns, the model matches redpiler on every tick and node "
          f"of every run. It matches the vanilla-port engine on {num(n_of('exact/redstone'))} runs, exactly those where the "
          f"two engines agree with each other. Of the other {runs - n_of('exact/redstone')}, "
          f"{v_order - n_of('exact/redstone')} come from vanilla's block-update order. With that order, learned per layout "
          f"and direction from vanilla's logs, the same model reproduces {num(v_order)} runs. In the remaining {resid}, a "
          f"lamp turns off one or two ticks early after an update that changes none of its inputs; every other node "
          f"agrees. For {len(lt)} layouts, Lean proves three facts under every redpiler order and under vanilla's order. "
          f"The circuit settles within $T$ redstone ticks ({min(r['T_exact'] for r in lt.values())}--"
          f"{max(r['T_exact'] for r in lt.values())}). $T-1$ ticks are not enough. The lamps then show the "
          f"specification. Of their lamps, {free} are glitch-free and {wit}, in {len(wl)} layouts, have a glitch witness, including "
          f"c17 and the full adder. These checks use \\texttt{{native\\_decide}}; "
          f"{sum(r.get('proved', False) for r in lk.values())} of the {len(lk)} layouts also pass kernel-only.\n")
else:
    write("tick_sentence.tex", "(pending)\n")

sq = load("tick/seq/lean_seq.json")
if sq:
    sqk = load("tick/seq/lean_seq_kernel.json")
    sx = load("tick/seq/exact/summary.json")["cases"]
    assert all(r["proved"] for r in sq.values())
    assert sx["exact/redpiler"] == sx["exact/redstone"] == f"{sx['runs']}/{sx['runs']}"
    Ts = [max(m["0"]["T"] for m in r["machines"].values()) for r in sq.values()]
    kern = [r["layout"].split("/")[-1][:-4] for r in sqk.values() if r.get("proved")]
    assert kern == ["rs_latch", "tff"], kern
    write("seq_sentence.tex",
          f"The settle times are {', '.join(map(str, Ts[:-1]))} and {Ts[-1]} redstone ticks, each tight. "
          f"The latch and the flip-flop also pass kernel-only; the counter needs "
          f"\\texttt{{native\\_decide}}. On {sx['runs']} co-simulation runs, half of them violating the settle time, "
          f"the model matches both engines on every tick and node.\n")
else:
    write("seq_sentence.tex", "(pending)\n")

# ---------------------------------------------------------------- LLM design logs
llm = load("llm_design/summary.json", [])
AG = {"assistant": "A", "adders": "B", "netlists": "C", "gates": "D"}
import statistics
lrows = []
for ag in ["A", "B", "C", "D"]:
    rs = [r for r in llm if AG.get(r["agent"], tex(r["agent"])) == ag]
    if not rs:
        continue
    bl = [r["blocks"] for r in rs if r.get("blocks")]
    fa = [r["to_first_accept"] for r in rs if r.get("to_first_accept")]
    lrows.append(" & ".join([ag, str(len(rs)), f"{min(bl)}--{max(bl)}", str(sum(r["verdict"] == "ACCEPT" for r in rs)),
                             f"{statistics.median(fa):g}", str(sum(r["total"] for r in rs))]) + r" \\")
numbers["NumLlmEvals"] = sum(r["total"] for r in llm)
probes = 0
for pth in glob.glob(os.path.join(R, "llm_design", "*.jsonl")):
    for line in open(pth):
        try:
            probes += json.loads(line).get("design") == "probe"
        except ValueError:
            pass
numbers["NumLlmProbes"] = probes
numbers["NumLlmAccepted"] = sum(r["verdict"] == "ACCEPT" for r in llm)
write("tab_llm.tex", r"""\begin{table}[t]
\caption{AI-designed small layouts, by agent (A: the assistant; B--D: the design agents). Each logged its
own evaluations; the agent that designed the adder cell kept no log. Blocks: range over the layouts, seeds
included. First: median evaluations until the first \ACC{}.}
\label{tab:llm}
\centering\footnotesize
\begin{tabular}{@{}lrrrrr@{}}
\toprule
agent & layouts & blocks & \ACC{} & first & evaluations \\
\midrule
""" + ("\n".join(lrows) if lrows else r"\multicolumn{6}{c}{(pending)} \\") + r"""
\bottomrule
\end{tabular}
\end{table}
""")

# ---------------------------------------------------------------- mutation analysis
mut = [json.load(open(p))["summary"] for p in sorted(glob.glob(os.path.join(R, "mutants", "*.json")))]
if mut:
    tot = sum(m["sampled"] for m in mut)
    cls = {}
    for m in mut:
        for k, v in m["classes"].items():
            cls[k] = cls.get(k, 0) + v
    killed = cls.get("killed", 0)
    esc = sum(m["killed_tests_pass"] for m in mut)
    esc_wide = sum(m["killed_tests_pass"] for m in mut if m["exhaustive_tests"] is False)
    assert all(m["killed_tests_pass"] == 0 for m in mut if m["exhaustive_tests"]), "exhaustive tests missed a mutant"
    assert sum(m["model_engine_mismatch"] for m in mut) == 0 and sum(m["proved_but_engine_differs"] for m in mut) == 0
    killed_wide = sum(m["classes"].get("killed", 0) for m in mut if m["exhaustive_tests"] is False)
    write("mut_sentence.tex",
          f"We applied single-block substitutions to {len(mut)} accepted layouts, including air cells next to the "
          f"circuit. We sampled up to 300 mutants per layout (150 for the widest), {num(tot)} in all. {num(cls.get('invalid', 0))} were rejected before the proof: "
          f"unbuildable, outside the subset, or with a changed interface. {num(cls.get('equivalent', 0))} were "
          f"proved equivalent and {num(killed)} were refuted by the proof. Where co-simulation is exhaustive it "
          f"caught every refuted mutant, as it must. On the wide circuits, {esc_wide} of {killed_wide} refuted mutants "
          f"passed 4096 random vectors; the structured vectors that co-simulation now adds catch all of them "
          f"(\\cref{{tab:baselines}}). Across all mutants the model disagreed with the engine "
          f"{sum(m['model_engine_mismatch'] for m in mut)} times, and a proved mutant disagreed with the specification on "
          f"the engine {sum(m['proved_but_engine_differs'] for m in mut)} times.\n")
    numbers["NumMutants"] = num(tot)
else:
    write("mut_sentence.tex", "(pending)\n")

# ---------------------------------------------------------------- scaling
sc = load("scaling.json", [])
if sc:
    sc_time = lambda r: statistics.median(r["prove_certify_s_all"])
    big = max((r for r in sc if r.get("exhaustive_sim_s")), key=lambda r: r["n"])
    p32 = [r for r in sc if r["n"] == max(x["n"] for x in sc)]
    write("scaling_sentence.tex",
          f"Proof plus certificate grows from {min(map(sc_time, sc)):.2f}\\,s to "
          f"{max(map(sc_time, sc)):.2f}\\,s between 4 and {max(r['n'] for r in sc)} inputs, "
          f"with CNFs of up to {max(int(r['cnf'][0]) for r in sc if r.get('cnf'))} variables. Exhaustive simulation of "
          f"{big['circuit'].upper()} ({num(big['exhaustive_vectors'])} vectors) took {big['exhaustive_sim_s']:.0f}\\,s on one backend; "
          f"extrapolated to 32 inputs, engine enumeration would take {days_lo:.0f}--{days_hi:.0f} days.\n")
else:
    write("scaling_sentence.tex", "(pending)\n")

# ---------------------------------------------------------------- hill climbing
hcs = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(R, "hillclimb", "*.json")))]
if hcs:
    seeds = [h for h in hcs if h["start"].endswith("/seed.rsl")]
    cands = [h for h in hcs if not h["start"].endswith("/seed.rsl")]
    moved = [h for h in cands if h["steps"]]
    steps = lambda k: f"{k} step" + ("s" if k != 1 else "")
    parts = [f"{tex(h['start'].split('/')[1])} {h['start_blocks']}$\\to${h['end_blocks']} blocks in {steps(len(h['steps']))} "
             f"({num(h['evaluated'])} funnel runs)" for h in moved]
    kinds = sorted({(st["from"], st["to"]) for h in moved for st in h["steps"]})
    write("hc_sentence.tex",
          f"From the {len(seeds)} torch-logic seeds it found nothing smaller. From the "
          f"{len(cands)} compact candidates, it improved {len(moved)} of them by "
          f"{min(h['start_blocks'] - h['end_blocks'] for h in moved)}--{max(h['start_blocks'] - h['end_blocks'] for h in moved)} "
          f"blocks each, after {num(min(h['evaluated'] for h in moved))}--{num(max(h['evaluated'] for h in moved))} funnel runs per "
          f"candidate. "
          + ("Every accepted step replaces a wire by a sandstone block, which needs no floor block. " if kinds == [("w", "#")] else "")
          + "The climber refines structure; it does not invent it.\n")
else:
    write("hc_sentence.tex", "(pending)\n")

# ---------------------------------------------------------------- vanilla Minecraft check
van = load("vanilla/summary.json", [])
if van:
    acc = [r for r in van if "/mutants/" not in r["layout"]]
    mut = [r for r in van if "/mutants/" in r["layout"]]
    nvec = sum(r["vectors"] for r in acc)
    bad = [r for r in acc if r["vanilla_vs_spec_mismatch"] or r["vanilla_vs_mchprs_mismatch"]]
    numbers["NumVanillaLayouts"] = len(acc)
    numbers["NumVanillaVectors"] = num(nvec)
    n_accepted = sum(1 for r in bench if r["role"] in ("seed", "cand") and r["verdict"] == "ACCEPT")
    man = {m["layout"]: m for m in json.load(open(os.path.join(R, "vanilla", "manifest.json")))}
    for r in mut:  # a mutant must differ from the spec in vanilla exactly on the proof's counterexample
        cex = next(b["cex"] for b in bench if b["layout"] == r["layout"])
        names = man[r["layout"]]["inputs"]
        vec = sum(cex.get(n, 0) << k for k, n in enumerate(names))
        probed = set(man[r["layout"]]["vectors"])
        assert r["vanilla_vs_spec_mismatch"], r["layout"]
        assert vec not in probed or vec in r["vanilla_vs_spec_mismatch"], (r["layout"], vec)
        assert not r["vanilla_vs_mchprs_mismatch"], r["layout"]
    unprobed = sorted({r["layout"].split("/")[1] for r in bench if r["role"] in ("seed", "cand")} -
                      {r["layout"].split("/")[1] for r in acc})
    numbers["NumVanillaAccepted"] = n_accepted
    write("vanilla_sentence.tex",
          f"Vanilla agreed with the specification and with MCHPRS on all {num(nvec)} probed vectors of "
          + (f"all {n_accepted} accepted layouts" if len(acc) == n_accepted else f"{len(acc)} of the {n_accepted} accepted layouts")
          + ("" if not bad else f", except {', '.join(tex(r['layout']) for r in bad)}") + ". "
          f"We probed {sum(r['exhaustive'] for r in acc)} layouts exhaustively. For more than five inputs we probed "
          f"all-zero, all-one, walking one and zero, and 16 random vectors. "
          + (f"The {', '.join(tex(u) for u in unprobed)} layouts were not loaded. " if unprobed else "")
          + f"The {len(mut)} mutants we loaded failed in vanilla on {min(len(r['vanilla_vs_spec_mismatch']) for r in mut)}--"
          f"{max(len(r['vanilla_vs_spec_mismatch']) for r in mut)} probed vectors each, including the proof's counterexample "
          f"wherever we probed it, and always exactly as MCHPRS predicted.\n")
else:
    write("vanilla_sentence.tex", "(pending)\n")

pv = load("pbt_vanilla/summary.json")["summary"]
assert pv["vanilla_vs_model_mismatch_vectors"] == 0 and pv["vanilla_vs_engine_mismatch_vectors"] == 0
assert pv["layouts_without_probes"] == 0 and pv["exhaustive_layouts"] == pv["layouts"]
numbers["NumPbtVanillaLayouts"] = pv["layouts"]
numbers["NumPbtVanillaVectors"] = num(pv["vectors"])
_sel = load("pbt_vanilla/selection.json")["selected"]
_rows = load("pbt_vanilla/summary.json")["rows"]
assert len(_sel) == pv["layouts"]
pm = load("pbt_vanilla_mut/summary.json")["summary"]
assert pm["layouts"] == 100 and pm["exhaustive_layouts"] == 100 and pm["vanilla_vs_model_mismatch_vectors"] == 1
def _x20(name):   # lamp o0 at lever off in each of the 20 copies of the one disagreeing mutant
    res = {}
    for l in open(os.path.join(R, "pbt_vanilla_mut/flaky_x20", name)):
        if "\t" in l and not l.startswith(("#", "dbg|")):
            lab, st = l.rstrip("\n").split("\t")
            lay, vec, lamp = lab.split("|")
            if lamp == "o0" and vec == "0":
                res.setdefault(lay, []).append("lit=true" in st)
    assert len(res) == 20
    return sum(all(v) for v in res.values()), sum(not any(v) for v in res.values())
_lit60, _dark60 = _x20("probe_wait60.txt")
_lit400, _dark400 = _x20("probe_wait400.txt")
assert _dark60 == 19 and _lit400 == 20
_same = open(os.path.join(R, "pbt_vanilla/probe.txt")).read() == open(os.path.join(R, "pbt_vanilla_run2/probe.txt")).read()
assert _same and load("pbt_vanilla_run2/summary.json")["summary"]["vanilla_vs_model_mismatch_vectors"] == 0
write("pbtvanilla_sentence.tex",
      f"In the game we also placed {pv['layouts']} random layouts (the first {pv['layouts']} qualifying seeds of the second campaign, rule in the artifact; "
      f"{min(r['inputs'] for r in _rows)}--{max(r['inputs'] for r in _rows)} levers, "
      f"{min(r['outputs'] for r in _rows)}--{max(r['outputs'] for r in _rows)} lamps, at most {max(x['nodes'] for x in _sel)} nodes). "
      f"All {num(pv['vectors'])} lever assignments, each reached by real lever uses, gave the lamp states of the model and of MCHPRS: "
      f"0 differences (a second full pass read the same lamp states), which excludes (95\\,\\%) a mismatch rate per layout above {300 / pv['layouts']:.1f}\\,\\%. "
      f"As a positive control we changed one block in each of {pm['layouts']} so that the engine's lamps change; the game showed "
      f"{pm['observed_difference_vectors']} of the {pm['predicted_difference_vectors']} predicted differences. "
      f"The one miss is the only disagreement with the model among {num(pm['vectors'])} mutant vectors, and it depends on the wait: "
      f"after the engine-derived wait the lamp stayed dark in {_dark60} of 20 copies of that mutant, after 400 ticks it was lit, as predicted, in {_lit400} of 20.\n")

# Review experiments: regenerate the new prose from the archived evidence. These
# assertions guard categorical claims ("all", "no false ACCEPT"), not fixed totals.
weak = load("exp_weak/summary.json")
wide = load("exp_weak/wide/summary.json")
weak_runs = [load(os.path.relpath(p, R)) for p in sorted(glob.glob(os.path.join(R, "exp_weak/runs/skip*.json")))]
wide_runs = [load(os.path.relpath(p, R)) for p in sorted(glob.glob(os.path.join(R, "exp_weak/wide/runs/skip*.json")))]
faults = [r for r in weak_runs if r["kind"] == "faulty"]
controls = [r for r in weak_runs if r["kind"] == "ok"]
assert len(faults) == weak["n_faulty"] and len(controls) == weak["n_ok"]
assert not weak["layouts_with_errors"] and not wide["layouts_with_errors"]
assert all(r["engine"] and r["replay"]["all_confirmed"] for r in faults)
assert all(r["gate"]["verdict"] == "ACCEPT" for r in controls)
assert all(weak["methods"][m]["detected"] == len(faults) for m in ("funnel", "abc_cec", "s3", "r1e6"))
engine_width = max(r["n"] for r in weak_runs + wide_runs if r["engine"])
assert all(not r["engine"] for r in wide_runs if r["n"] > engine_width)
widths = sorted(map(int, weak["by_width"]))
wide_widths = sorted(map(int, wide["by_width"]))
write("exp_weak_sentence.tex",
      "A separate carry-skip adder experiment exposes faults missed by the tests. "
      f"At widths {widths[0]}--{widths[-1]},\n"
      f"{weak['tiers']['T0']['passes']} of {len(faults)} faulty layouts pass the gate's co-simulation and both generic structured suites.\n"
      f"The proof refutes all {len(faults)}, with counterexamples confirmed on the engine; all {len(controls)} fault-free\n"
      "controls receive full \\ACC{}. ABC also finds every fault, as do a fault-specific structured suite\n"
      f"and $10^6$ random model vectors. At widths {wide_widths[0]}--{wide_widths[-1]}, $10^7$ random model vectors miss "
      f"{wide['tiers']['R7']['passes']} of {wide['n_faulty']} faults;\n"
      f"above {engine_width} bits the engine's 32-input limit prevents replay and full \\ACC{{}}.\n")

mul = load("exp_mul/fits.json")
cross = [r for r in mul["rows"] if r["fam"] in ("star", "wallace") and r["cadical"]["cpu"] and r.get("enum")]
assert cross and all(r["enum"]["ok"] and not r["cadical"]["censored"] and not r["cadical"]["errors"] for r in cross)
assert all(len(r["cadical"]["cpu"]) == len(r["cake_lpr"]["cpu"]) == 3 for r in cross)
assert all(r["enum"]["min_cpu"] < statistics.median(r["cadical"]["cpu"]) + statistics.median(r["cake_lpr"]["cpu"]) for r in cross)
max_inputs = max(r["inputs"] for r in cross)
star = next(r for r in cross if r["fam"] == "star" and r["inputs"] == max_inputs)
array = next(r for r in mul["rows"] if r["fam"] == "array" and r["inputs"] == max_inputs)
slopes = [f["slope"] for f in mul["size_fits"].values()]
write("exp_mul_sentence.tex",
      f"A separate three-seed campaign extends certificate measurements: at {max_inputs} inputs, median CaDiCaL\n"
      f"time is {statistics.median(star['cadical']['cpu']):.0f}\\,s against \\texttt{{a*b}}, versus "
      f"{statistics.median(array['cadical']['cpu']):.1f}\\,s against the layout's array architecture.\n"
      f"Checker time scales approximately with LRAT size (empirical log-log slopes {min(slopes):.2f}--{max(slopes):.2f}), while\n"
      "proof search and size grow sharply across architectures. Bit-parallel enumeration is faster\n"
      f"throughout the measured {min(r['inputs'] for r in cross)}--{max_inputs}-input cross-architecture range, but yields no checked proof.\n"
      "These are certificate-route results, not full-gate \\ACC{}s; timings use a shared host.\n")

enc = load("exp_enc/summary.json")
trans = load("exp_translators/summary.json")
wire = load("exp_mut2/summary.json")
assert all(enc[g]["levels"]["unequal"] == 0 for g in ("bundles", "refuted_miters"))
n_enc = enc["bundles"]["levels"]["compared"]
assert enc["bundles"]["certificates"]["cake_verified_unsat"] == n_enc
assert all(r["classes"].get("HOLE", 0) == 0 for r in trans["rates"].values())
assert all(not r["hole"] for r in trans["paired"])
assert all(r["wrong_accept"] == 0 and r["false_reject"] == 0 for r in wire["per_class"].values())
wire_wide = wire["baselines_on_refuted"]["wide (>16 inputs)"]
_cls = collections.Counter()
for _r in trans["rates"].values():
    _cls.update(_r["classes"])
n_tm = sum(r["mutants"] for r in trans["rates"].values())
_pg = sum(bool(r["detected_by"]) for r in trans["paired"])
_po = sum((not r["detected_by"]) and r["diff_rc"] != 0 for r in trans["paired"])
tm_ci = _cls["DETECTED_CI"] + _po
tm_inv = _cls["INVISIBLE"]
tm_det = _cls["DETECTED"] + _cls["DETECTED_CI"] + _pg + _po
tm_none = n_tm + len(trans["paired"]) - tm_det - tm_inv
write("exp_support_sentence.tex",
      f"A separately written Rust encoder agrees on {n_enc} accepted and "
      f"{enc['refuted_miters']['levels']['compared']}\n"
      f"refuted miters, with all {n_enc} independent UNSAT certificates checked by cake\\_lpr.\n"
      f"Translator mutation tests exercise {n_tm} single-site and "
      f"{len(trans['paired'])} paired faults, with no observed false\n"
      f"\\ACC{{}}: {tm_det} are detected ({tm_ci} only by differential regressions outside the gate), {tm_inv} change no layout of "
      f"the test pool, and {tm_none} are noticed by nothing.\n"
      f"A separate wire/timing generator produces {wire['n']} mutants, including "
      f"{wire['confusion']['reject/differs']} proof refutations and\n"
      f"{wire['confusion']['accept/equal']} steady-state equivalences; co-simulation misses "
      f"{wire_wide['n'] - wire_wide['cosim']} refuted wide-layout mutants.\n")

write("numbers.tex", "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in numbers.items()))
print(numbers)


# ---------------------------------------------------------------- detection summary: first rejecting stage (tab:stages)
# Not an ablation. Each cell counts the cases whose FIRST rejecting gate stage in the recorded run is that stage;
# later stages may not have run. n/r = not recorded. Protocol and sources: docs/exp/stages-and-coverage.md.
import collections


def _need(path):
    assert os.path.exists(os.path.join(ROOT, path)), f"missing {path} (needed by tab_stages.tex / tab_coverage.tex)"
    return os.path.join(ROOT, path)


def _jload(path):
    return json.load(open(_need(path)))


def _norm_layout(path):
    return re.search(r"(circuits/.*)$", path).group(1)


def _suite_reports():
    """The 178 per-layout reports of `make suite` (gitignored; results/lean_gate.json is the committed summary)."""
    files = sorted(glob.glob(os.path.join(R, "circuits__*.rsl.json")))
    assert len(files) == 178, f"expected the 178 suite reports results/circuits__*.rsl.json, found {len(files)} (run `make suite`)"
    reps = {}
    for f in files:
        d = json.load(open(f))
        reps[_norm_layout(d["layout"])] = d
    assert len(reps) == 178
    return reps


def _gen_stages():
    FUN = ["extract", "subset", "ports", "prove", "certify", "lean", "cosim"]
    COLS = FUN + ["crash", "out", "acc", "none"]
    ORDER = ["extract", "subset", "ports", "prove", "certify", "lean", "cosim_redstone", "cosim_redpiler", "metrics",
             "crash", "timeout", "load"]
    CI = ("differential", "regression", "handspec")

    def stage_col(s):
        if s.startswith("cosim"):
            return "cosim"
        if s in ("crash", "timeout", "load"):
            return "crash"
        assert s in FUN, s
        return s

    rows = []  # (label, expected N, counts, set of n/r columns)

    def add(label, n, counts, nr=()):
        assert sum(counts.values()) == n, (label, counts, n)
        assert set(counts) <= set(COLS)
        rows.append((label, n, counts, set(nr)))

    # -- adversarial audit: 22 cases, 21 must be rejected, 1 is a positive control
    adv = _jload("results/adversarial.json")
    cases = _jload("tests/adversarial/cases.json")
    assert [c["name"] for c in cases] == [r["name"] for r in adv] and len(adv) == 22
    assert all(r["ok"] and r["got"] == r["want"] for r in adv)
    must = [r for r in adv if r["want"] == "REJECT"]
    ctl = [r for r in adv if r["want"] == "ACCEPT"]
    assert len(must) == 21 and len(ctl) == 1 and ctl[0]["first_fail"] is None
    add("Audit, must reject", 21, dict(collections.Counter(stage_col(r["first_fail"]) for r in must)))
    add("Audit, must accept (control)", 1, {"acc": 1})

    # -- the 116 shipped mutants: first failing stage in the suite reports (cross-checked against bench.json for 48)
    reps = _suite_reports()
    bench_rows = _jload("results/bench.json")
    shipped = collections.Counter()
    first_of = {}
    for p, d in reps.items():
        if "/mutants/" not in p:
            continue
        assert d["verdict"] == "REJECT"
        ff = next(k for k, v in d["stages"].items() if not v["ok"])
        first_of[p] = ff
        shipped[stage_col(ff)] += 1
    assert sum(shipped.values()) == 116
    for b in bench_rows:
        if b["role"] == "mutant":
            assert b["first_fail"] == first_of[b["layout"]], b["layout"]
    add("Shipped mutants", 116, dict(shipped))

    # -- injected translator faults (exp_translators): 314 single-site AST faults + 10 paired faults
    cl = _jload("results/exp_translators/classified.json")
    tsum = _jload("results/exp_translators/summary.json")
    per = {}
    for tgt, muts in cl.items():
        c = collections.Counter()
        inv = 0
        for e in muts.values():
            gate = [k for k in e["layers"] if k not in CI]
            if e["class"] == "DETECTED":
                c[stage_col(min(gate, key=ORDER.index))] += 1
            elif e["class"] == "DETECTED_CI":
                assert not gate
                c["out"] += 1
            else:
                assert e["class"] in ("SURVIVED", "INVISIBLE", "MASKED", "HOLE", "ERROR") and e["class"] not in ("HOLE", "ERROR")
                c["none"] += 1
                inv += e["class"] == "INVISIBLE"
        r = tsum["rates"][tgt]
        assert len(muts) == r["mutants"] and sum(c.values()) == len(muts)
        assert sum(v for k, v in c.items() if k not in ("out", "none")) == r["detected_gate"]["k"]
        assert c["out"] == r["detected"]["k"] - r["detected_gate"]["k"]
        per[tgt] = (c, inv)
    assert sum(len(m) for m in cl.values()) == 314
    full = collections.Counter()
    for t in ("graph2v", "miter"):
        full.update(per[t][0])
    lean_only = collections.Counter()
    for t in ("graph2lean", "v2lean"):
        lean_only.update(per[t][0])
    assert set(lean_only) <= {"lean", "out", "none"}
    n_invisible = sum(v[1] for v in per.values())
    add("Transl.\\ faults, funnel run$^a$", 114, dict(full))
    add("Transl.\\ faults, Lean only$^b$", 200, dict(lean_only),
        nr=[c for c in COLS if c not in ("lean", "out", "none", "acc")])
    pc = collections.Counter()
    paired = tsum["paired"]
    assert len(paired) == 10 and all(not p["hole"] for p in paired)
    for p in paired:
        if p["detected_by"]:
            pc[stage_col(min(p["detected_by"], key=ORDER.index))] += 1
        elif p["diff_rc"] != 0:
            pc["out"] += 1
        else:
            pc["none"] += 1
    add("Transl.\\ faults, paired$^c$", 10, dict(pc))

    # -- generated wire/timing mutants of exp_mut2 (first_fail is recorded per mutant)
    recs = [r for r in _jload("results/exp_mut2/results.json")["records"] if r["class"] != "control"]
    assert len(recs) == 748
    mc = collections.Counter()
    for r in recs:
        g = r["gate"]
        if g["verdict"] == "ACCEPT":
            assert r["truth"] == "equal"  # no wrong ACCEPT (independent ground truth in exp_mut2)
            mc["acc"] += 1
        else:
            assert r.get("truth") in ("differs", None)
            mc[stage_col(g["first_fail"])] += 1
    add("Wire, timing mutants", 748, dict(mc))

    # -- carry-skip faults of exp_weak: per-layout gate first_fail
    wruns = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(R, "exp_weak/runs/skip*.json"))
                                                + glob.glob(os.path.join(R, "exp_weak/wide/runs/skip*.json")))]
    wf = collections.Counter()
    wc = collections.Counter()
    for r in wruns:
        g = r["gate"]
        if r["kind"] == "faulty":
            assert g["verdict"] == "REJECT"
            wf[stage_col(g["first_fail"])] += 1
        else:
            wc["acc" if g["verdict"] == "ACCEPT" else stage_col(g["first_fail"])] += 1
    assert sum(wf.values()) == 69 and sum(wc.values()) == 12
    add("Carry-skip faults", 69, dict(wf))
    add("Carry-skip controls", 12, dict(wc))

    assert len(rows) == 9
    body = []
    for label, n, counts, nr in rows:
        cells = []
        for c in COLS:
            cells.append("n/r" if c in nr else str(counts.get(c, 0)))
        body.append(f"{label} & {num(n)} & " + " & ".join(cells) + " \\\\")
    # grouped midrules: gate audit | shipped | translators | generated faults
    body.insert(6, "\\midrule")
    body.insert(3, "\\midrule")
    body.insert(2, "\\midrule")
    write("tab_stages.tex", r"""\begin{table}[t]
\caption{Detection summary, not an ablation: the first stage that rejected each case. ext, sub, prt, prv, cer, lea, cos: extract, subset, ports, prove, certify, Lean, co-simulation. crs: crash or timeout. out: caught only by a check outside the gate. acc: accepted (the right answer for controls). none: nothing noticed (for translator faults mostly because no test layout exercises the fault; none was a wrong \\ACC{}). n/r: not recorded; the five carry-skip controls in cos are wider than the engine's 32-input limit. Translator faults are injected: $^a$ graph2v and miter text, funnel run; $^b$ graph2lean and v2lean, Lean only; $^c$ paired edits.}
\label{tab:stages}
\centering\scriptsize
\setlength{\tabcolsep}{1.6pt}
\begin{tabular}{@{}p{0.27\columnwidth}r*{11}{r}@{}}
\toprule
class & $N$ & ext & sub & prt & prv & cer & lea & cos & crs & out & acc & none \\
\midrule
""" + "\n".join(body) + r"""
\bottomrule
\end{tabular}
\end{table}
""")


_gen_stages()


# ---------------------------------------------------------------- evidence coverage by object set (tab:coverage)
def _gen_coverage():
    reps = _suite_reports()
    bench_rows = _jload("results/bench.json")
    leanres = _jload("lean/results.json")
    gate = _jload("results/lean_gate.json")["layouts"]
    negctl = _jload("results/lean_negctl.json")
    A = {r["layout"] for r in bench_rows}
    B = {r["layout"] for r in leanres}
    C = {r["layout"] for r in gate}
    assert A < B < C and C == set(reps), "the three layout sets are no longer nested"
    is_mut = lambda p: "/mutants/" in p
    acc_of = lambda S: sorted(p for p in S if not is_mut(p))
    mut_of = lambda S: sorted(p for p in S if is_mut(p))
    assert [len(acc_of(S)) for S in (A, B, C)] == [44, 49, 62] and [len(mut_of(S)) for S in (A, B, C)] == [48, 77, 116]
    assert {p for p in C if reps[p]["verdict"] == "ACCEPT"} == set(acc_of(C))
    assert {r["layout"] for r in bench_rows if r["verdict"] == "ACCEPT"} == set(acc_of(A))

    fmt = lambda a, na, m=None, nm=None: (f"{num(a)}/{num(na)}" if m is None else f"{num(a)}/{num(na)}+{num(m)}/{num(nm)}")

    def sat(p):
        st = reps[p]["stages"]["prove"]
        return st["ok"] if not is_mut(p) else (not st["ok"] and bool(st.get("counterexample")))

    def lrat(p):
        st = reps[p]["stages"]["certify"]
        return st["ok"] and "VERIFIED" in st["checkers"]["cake_lpr"]

    def cosim(p):
        s = reps[p]["stages"]
        both = s["cosim_redstone"], s["cosim_redpiler"]
        if not is_mut(p):
            return all(x["ok"] for x in both)
        return all((not x["ok"]) and "model==engine" in x["msg"] and "DIFFER" in x["msg"] for x in both)

    exhaustive = lambda p: "exhaustive" in reps[p]["stages"]["cosim_redstone"]["msg"]
    lean_gate = {r["layout"]: r for r in gate}
    refuted = {m["layout"] for m in negctl["mutants"] if m["proved"]}
    assert negctl["summary"]["refuted"] == 116 and len(refuted) == 116
    lean_c = lambda p: lean_gate[p]["proved"] if not is_mut(p) else p in refuted
    lean_b = {r["layout"]: r["verdict"] == ("FAILED" if is_mut(r["layout"]) else "PROVED") for r in leanres}
    assert all(r["verdict"] == r["expected"] for r in leanres)

    van = _jload("results/vanilla/summary.json")
    vparts = _jload("results/vanilla_parts/summary.json")
    V = {r["layout"]: r for r in van + vparts}
    assert len(V) == 51 and set(V) <= B

    def vanilla_ok(p):
        r = V[p]
        if r["missing"] or r["vanilla_vs_mchprs_mismatch"]:
            return False
        return bool(r["vanilla_vs_spec_mismatch"]) if is_mut(p) else not r["vanilla_vs_spec_mismatch"]

    def count(S, pred, only=None):
        a = [p for p in acc_of(S) if (only is None or p in only) and pred(p)]
        m = [p for p in mut_of(S) if (only is None or p in only) and pred(p)]
        return a, m

    def cell(S, pred, mut_too=True):
        a, m = count(S, pred)
        return fmt(len(a), len(acc_of(S)), len(m), len(mut_of(S))) if mut_too else fmt(len(a), len(acc_of(S)))

    def modes(S, pred, exh):
        a, m = count(S, pred)
        ps = a + m
        return f"{num(sum(exh(p) for p in ps))}a+{num(sum(not exh(p) for p in ps))}s"

    def van_cell(S):
        ps = [p for p in S if p in V]
        a = [p for p in ps if not is_mut(p) and vanilla_ok(p)]
        m = [p for p in ps if is_mut(p) and vanilla_ok(p)]
        assert len(a) == len([p for p in ps if not is_mut(p)]) and len(m) == len([p for p in ps if is_mut(p)])
        return fmt(len(a), len(acc_of(S)), len(m), len(mut_of(S))), \
            f"{sum(V[p]['exhaustive'] for p in ps)}a+{sum(not V[p]['exhaustive'] for p in ps)}s"

    for p in C:  # every suite layout has its solver and engine verdicts as expected
        assert sat(p) and cosim(p) and (is_mut(p) or lrat(p)), p
    rows = []
    # A, B, C: layout sets that are nested (A < B < C), verified above by path
    for name, S, lean_cell, extra in (
            (r"A. Benchmark table (Tab.~\ref{tab:bench}): 25 circuits, 44 + 48 = 92", A,
             fmt(len([p for p in acc_of(A) if lean_c(p)]), 44, len([p for p in mut_of(A) if lean_c(p)]), 48),
             r"$\subset$ B $\subset$ C"),
            (r"B. Per-layout Lean run: 49 + 77 = 126", B,
             fmt(sum(lean_b[p] for p in acc_of(B)), 49, sum(lean_b[p] for p in mut_of(B)), 77),
             r"$\supset$ A, $\subset$ C"),
            (r"C. \texttt{make check} suite: 62 + 116 = 178", C,
             fmt(len([p for p in acc_of(C) if lean_c(p)]), 62, len([p for p in mut_of(C) if lean_c(p)]), 116),
             r"$\supset$ A, B")):
        for p in S:
            assert sat(p), p
        v_cell, v_mode = van_cell(S)
        nlrat = sum(lrat(p) for p in acc_of(S))
        rows.append((name, cell(S, sat), fmt(nlrat, len(acc_of(S))), lean_cell, cell(S, cosim),
                     modes(S, cosim, exhaustive), v_cell, v_mode, extra))
    # cross-check of the vanilla and Lean counts against the traced numbers
    assert sum(p in V for p in acc_of(A)) == 44 and sum(p in V for p in mut_of(A)) == 3
    assert sum(V[p]["exhaustive"] for p in acc_of(A)) == 30

    # D: property-based testing on generated layouts (no layout files, no solver)
    pbt = _jload("results/pbt/campaign2_seed11_n20000.json")
    assert pbt["n"] == 20000 and pbt["counts"]["ok"] == 16873 and pbt["mismatches"] == 0
    rows.append((r"PBT: 20{,}000 generated layouts, 16{,}873 in the supported subset", "--", "--", "--",
                 fmt(pbt["counts"]["ok"], pbt["n"]), f"{num(pbt['counts']['ok'])}a+0s",
                 f"{pv['layouts']}/{pv['layouts']}", f"{pv['exhaustive_layouts']}a+0s", "generated; none in A--C"))

    # E: third-party layouts compiled from our specifications (99), the full eight-stage gate at its default limits
    tp = [r for r in _jload("results/thirdparty/summary.json") if r["kind"] != "diagnostic"]
    comp = [r for r in tp if not r["kind"].startswith("shipped")]
    lean_ok = lambda r: bool(((r.get("stages") or {}).get("lean") or {}).get("ok"))
    tpruns = {r["entry"]: _jload(f"results/thirdparty/runs/{r['entry']}.json") for r in comp}
    n_acc = sum(r["verdict"] == "ACCEPT" for r in comp)
    assert len(comp) == 99 and n_acc == numbers["NumTpCompAcc"]
    ok_prove = [r for r in comp if (tpruns[r["entry"]]["stages"].get("certify") or {}).get("ok")]
    ok_lean = [r for r in comp if lean_ok(tpruns[r["entry"]])]
    assert all(r["cert"] for r in ok_prove)
    ok_cosim = [r for r in comp if r["cosim"] and all(r["cosim"][b]["ok"] for b in ("redstone", "redpiler"))]
    assert {r["entry"] for r in comp if r["verdict"] == "ACCEPT"} == \
        {r["entry"] for r in ok_prove} & {r["entry"] for r in ok_lean} & {r["entry"] for r in ok_cosim}
    e_ex = sum(r["cosim"]["redstone"]["exhaustive"] for r in ok_cosim)
    rows.append((rf"Third-party, compiled from our specifications: 99 layouts, {n_acc} accepted", fmt(len(ok_prove), 99),
                 fmt(len(ok_prove), 99), fmt(len(ok_lean), 99), fmt(len(ok_cosim), 99), f"{e_ex}a+{len(ok_cosim) - e_ex}s", "--", "--",
                 "tool outputs; specs from C"))

    # F: generator families for every width (Lean kernel-only theorems)
    axg = _jload("results/lean_axioms.json")["groups"]
    ax = axg["Families"]
    fam = {"circuits/" + os.path.basename(f).split("__")[0] + "/seed.rsl"
           for f in glob.glob(os.path.join(ROOT, "lean/Families/*.lean"))}
    assert len(fam) == ax["modules"] == 11 and fam <= set(acc_of(A))
    assert ax["theorems"] == ax["kernel_only"] == 37
    assert axg["Redstone"]["theorems"] == axg["Redstone"]["kernel_only"] and not axg["Redstone"]["not_kernel_only"]
    n_fam_thm = sum(len(re.findall(r"^theorem implements ", open(_need(f"lean/Redstone/{m}.lean")).read(), re.M))
                    for m in ("FamilyBus", "FamilyAdder", "FamilyEq"))
    assert n_fam_thm == 4, n_fam_thm  # OrBus, AndBus, Adder, EqCmp
    rows.append((r"Generator families (or, and, adder, eq) for every width $n$", "--", "--",
                 r"$\forall n$: %d/4 thm., %d/11 lay." % (n_fam_thm, ax["modules"]), "--", "--", "--", "--",
                 r"11 layouts $\subset$ A"))

    # G: hard-miter study (layout, specification) pairs
    hm = _jload("results/hardmiters/curve.json")
    seeds = [r for rs in hm["seeds"].values() for r in rs]
    hmut = hm["mutants"]
    assert len(seeds) == 44 and len(hmut) == 105
    g_sat = sum(r["prove"] == "proved" or r["certify"] == "proved" for r in seeds)
    g_lrat = sum(r["certify"] == "proved" and isinstance(r["cake_lpr_cpu"], (int, float)) for r in seeds)
    g_lean = sum(r["lean"] == "proved" for r in seeds)
    g_lean_m = sum(r["lean"] == "refuted" for r in hmut)
    g_fun = sum(r["funnel"] == "ACCEPT" for r in seeds)
    assert all(r["prove"] == "refuted" for r in hmut)
    g_lay = {r["layout"] for r in seeds}
    g_in = sum(p in C for p in g_lay)
    rows.append((r"Hard miters: 44 (layout, spec) pairs + 105 mutants", fmt(g_sat, 44, 105, 105), fmt(g_lrat, 44),
                 fmt(g_lean, 44, g_lean_m, 105), fmt(g_fun, 44), "n/r", "--", "--",
                 f"{len(g_lay)} layouts, {g_in} in C"))

    # H: exact tick-model runs
    camps = _jload("results/tick/exact/summary.json")
    runs = sum(c["runs"] for c in camps.values())
    assert runs == 10282
    n_rp = sum(int(c["exact/redpiler"].split("/")[0]) for c in camps.values())
    n_vp = sum(int(c["exact/redstone"].split("/")[0]) for c in camps.values())
    tick_layouts = set()
    gen_runs = 0
    for c in camps:
        for line in open(_need(f"results/tick/exact/{c}.jsonl")):
            l = json.loads(line)["layout"]
            if l is None:
                gen_runs += 1
            else:
                tick_layouts.add(l)
    lt = _jload("results/tick/exact/lean_tick_exact.json")
    assert tick_layouts <= C and set(lt) <= tick_layouts and len(lt) == 20
    assert all(r["proved"] for r in lt.values())
    rows.append((rf"Exact tick-model runs: {num(runs)} ({num(gen_runs)} on generated layouts)",
                 "--", "--", fmt(len(lt), len(tick_layouts)) + " lay.", fmt(n_rp, runs), f"vp {num(n_vp)}", "--", "--",
                 f"{len(tick_layouts)} layouts $\\subset$ C"))

    body = [" & ".join(r) + " \\\\" for r in rows]
    body.insert(3, "\\midrule")
    write("tab_coverage.tex", r"""\begin{table*}[t]
\caption{Evidence by object set: layouts passing the stage/total, then refuted mutants/total. SAT: solver decided; LRAT: cake\_lpr-verified UNSAT (layouts that reach it); Lean: proved or refuted; cosim: MCHPRS engines agree with the model ($a$ exhaustive, $s$ sampled); vanilla: real Minecraft. A $\subset$ B $\subset$ C by layout path, so rows are not additive. -- not applicable; n/r not recorded.}
\label{tab:coverage}
\centering\scriptsize
\setlength{\tabcolsep}{2.5pt}
\begin{tabular}{@{}p{0.21\textwidth}lllllllp{0.10\textwidth}@{}}
\toprule
object set & SAT & LRAT & Lean & cosim & a+s & vanilla & a+s & overlap \\
\midrule
""" + "\n".join(body) + r"""
\bottomrule
\end{tabular}
\end{table*}
""")


_gen_coverage()
