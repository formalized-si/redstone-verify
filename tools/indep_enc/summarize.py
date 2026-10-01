#!/usr/bin/env python3
"""Collect the JSON results of the independent-encoder experiment into summary.json and summary.md.

    python3 tools/indep_enc/summarize.py [--dir results/exp_enc]

Reads (missing files are reported as absent, never invented):
  run_all_accepted.json   run_all.py over the certificate bundles
  run_all_refuted.json    run_all.py over the refuted miters made by make_refuted.py
  run_all_examples.json   (optional) run_all.py over results/bundles_example
  random.json             test_random.py --shipped
  random_power.json       test_random_power.py (broken encoders detected by the random test)
  cnf_equal_mutation.json test_cnf_equal.py (broken CNFs detected by the equality checker)
  reject.json             test_reject.py
"""
import argparse
import json
import statistics
from pathlib import Path


def load(d, name):
    p = d / name
    return json.loads(p.read_text()) if p.exists() else None


def level_counts(cases):
    c = {"compared": len(cases), "errors": 0, "exact": 0, "multiset": 0, "dedup_set": 0,
         "normalized": 0, "different": 0, "constvar_byte_identical": 0,
         "python_reproduces_shipped_bytes": 0, "bundle_encoder_is_tools_encoder": 0}
    for r in cases:
        if "error" in r:
            c["errors"] += 1
            continue
        c[r["verdict"]] += 1
        c["constvar_byte_identical"] += bool(r.get("constvar_byte_identical_to_shipped"))
        c["python_reproduces_shipped_bytes"] += bool(r.get("python_reproduces_shipped_bytes"))
        c["bundle_encoder_is_tools_encoder"] += bool(r.get("bundle_encoder_sha256_equals_tools"))
    c["set_equal_after_constant_elimination"] = c["normalized"] + c["dedup_set"] + c["multiset"] + c["exact"]
    c["unequal"] = c["different"] + c["errors"]
    return c


def cert_counts(cases):
    c = {"solved": 0, "unsat": 0, "cake_verified_unsat": 0, "sat": 0, "sat_model_output_is_1": 0,
         "sat_model_and_vars_agree": 0, "shipped_cnf_same_answer": 0, "other": 0,
         "negative_control_rejected": 0}
    for r in cases:
        if "result" not in r:
            continue
        c["solved"] += 1
        want = {"UNSAT": 20, "SAT": 10}.get(r["result"])
        c["shipped_cnf_same_answer"] += r.get("shipped_cnf_cadical_rc") == want
        if r["result"] == "UNSAT":
            c["unsat"] += 1
            c["cake_verified_unsat"] += bool(r.get("cake_verified_unsat"))
            c["negative_control_rejected"] += bool(r.get("cake_rejects_cnf_without_goal_unit"))
        elif r["result"] == "SAT":
            c["sat"] += 1
            c["sat_model_output_is_1"] += bool(r.get("sat_model_output_is_1"))
            c["sat_model_and_vars_agree"] += r.get("sat_model_and_vars_disagreeing") == 0
        else:
            c["other"] += 1
    return c


def timing(cases):
    rows = [r for r in cases if r.get("time_rust_s") and r.get("time_python_s")]
    if not rows:
        return None
    ratios = [r["time_python_s"] / r["time_rust_s"] for r in rows]
    big = max(rows, key=lambda r: r["ship"]["bytes"])
    return {
        "cases": len(rows),
        "total_rust_s": round(sum(r["time_rust_s"] for r in rows), 3),
        "total_python_s": round(sum(r["time_python_s"] for r in rows), 3),
        "median_ratio_python_over_rust": round(statistics.median(ratios), 2),
        "min_ratio": round(min(ratios), 2), "max_ratio": round(max(ratios), 2),
        "largest_case": {"name": big["name"], "shipped_cnf_bytes": big["ship"]["bytes"],
                         "rust_s": big["time_rust_s"], "python_s": big["time_python_s"]},
    }


def sizes(cases):
    rows = [r for r in cases if "ind" in r]
    if not rows:
        return None
    t = lambda k, f: sum(r[k][f] for r in rows)
    return {"independent": {f: t("ind", f) for f in ("bytes", "vars", "clauses")},
            "shipped": {f: t("ship", f) for f in ("bytes", "vars", "clauses")}}


def md_table(cases, with_cert=True):
    hdr = ("| case | M | ANDs | shipped V/C | independent V/C | verdict | const-var exact | "
           "result | cake_lpr | Rust s | Python s |")
    out = [hdr, "|" + "---|" * 11]
    for r in cases:
        if "error" in r:
            out.append(f"| {r['name']} | | | | | ERROR {r['error'][:60]} | | | | | |")
            continue
        out.append("| {n} | {M} | {A} | {sv}/{sc} | {iv}/{ic} | {v} | {cv} | {res} | {ck} | {tr} | {tp} |".format(
            n=r["name"], M=r["M"], A=r["A"], sv=r["ship"]["vars"], sc=r["ship"]["clauses"],
            iv=r["ind"]["vars"], ic=r["ind"]["clauses"], v=r["verdict"],
            cv="yes" if r.get("constvar_byte_identical_to_shipped") else "NO",
            res=r.get("result", "-"),
            ck=("VERIFIED UNSAT" if r.get("cake_verified_unsat") else
                ("model ok" if r.get("sat_model_output_is_1") and r.get("sat_model_and_vars_disagreeing") == 0
                 else "-")),
            tr=r.get("time_rust_s", "-"), tp=r.get("time_python_s", "-")))
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="results/exp_enc")
    args = ap.parse_args()
    d = Path(args.dir)
    acc = load(d, "run_all_accepted.json")
    ref = load(d, "run_all_refuted.json")
    ex = load(d, "run_all_examples.json")
    rnd = load(d, "random.json")
    pw = load(d, "random_power.json")
    cm = load(d, "cnf_equal_mutation.json")
    rj = load(d, "reject.json")
    S = {"files_present": {n: (d / n).exists() for n in (
        "run_all_accepted.json", "run_all_refuted.json", "run_all_examples.json", "random.json",
        "random_power.json", "cnf_equal_mutation.json", "reject.json")}}
    for key, doc in (("bundles", acc), ("refuted_miters", ref), ("examples", ex)):
        if doc:
            S[key] = {"levels": level_counts(doc["cases"]), "certificates": cert_counts(doc["cases"]),
                      "timing": timing(doc["cases"]), "sizes": sizes(doc["cases"]),
                      "tool_versions": doc.get("tool_versions"),
                      "loadavg_after_parallel_phase": doc.get("loadavg_after_parallel_phase"),
                      "unequal_cases": [r["name"] for r in doc["cases"]
                                        if "error" in r or r["verdict"] == "different"]}
    if rnd:
        S["random_aigs"] = {"aigs": rnd["aigs"], "seed": rnd["seed"], "sat": rnd["sat_aigs"],
                            "unsat": rnd["unsat_aigs"], "inputs_range": rnd["inputs_range"],
                            "ands_range": rnd["ands_range"], "encoders": rnd["encoders"],
                            "rust_vs_shipped": rnd.get("rust_vs_shipped_verdicts"),
                            "rust_constvar_vs_shipped": rnd.get("rust_constvar_vs_shipped_verdicts"),
                            "solver_calls_per_encoder": rnd["encoders"]["rust"]["solver_calls"]}
    if pw:
        S["random_test_power"] = {"broken_encoders": pw["broken"], "detected": pw["killed"],
                                  "aigs_per_variant": pw["n_aigs_per_variant"]}
    if cm:
        S["checker_mutation"] = {"bug_mutants_that_differ": cm["bug_mutants_different"],
                                 "killed": cm["killed"], "missed": cm["missed"],
                                 "false_alarms": cm["false_alarms"],
                                 "kills_only_visible_at_multiset_level":
                                     cm["kills_only_visible_at_multiset_level"],
                                 "bases": cm["bases"]}
    if rj:
        S["reject_and_golden"] = rj
    (d / "summary.json").write_text(json.dumps(S, indent=1))

    L = ["# Independent Tseitin encoder: results", "",
         "Generated by `tools/indep_enc/summarize.py` from the JSON files next to this file. "
         "See `docs/exp/exp-enc.md` for what this does and does not show.", ""]
    for key, title in (("bundles", "Certificate bundles (62 accepted layouts)"),
                       ("refuted_miters", "Refuted miters (rejected mutants, real SAT miters)"),
                       ("examples", "results/bundles_example (3 samples)")):
        if key not in S:
            continue
        lv, ce, tm, sz = (S[key][k] for k in ("levels", "certificates", "timing", "sizes"))
        L += [f"## {title}", "",
              f"- cases compared: {lv['compared']} (encoder errors: {lv['errors']})",
              f"- independent CNF byte-identical to the shipped file (default layout): {lv['exact']}",
              f"- same clauses, different order (multiset): {lv['multiset']}",
              f"- same clause set, different header/multiplicity (dedup_set): {lv['dedup_set']}",
              f"- equal as clause sets after eliminating the shipped constant variable M+1 "
              f"(`normalized`): {lv['normalized']}",
              f"- unequal (each analysed by hand below): {lv['unequal']}"
              + (f" ({', '.join(S[key]['unequal_cases'])})" if lv['unequal'] else ""),
              f"- independent encoder in `--const-var` mode byte-identical to the shipped file: "
              f"{lv['constvar_byte_identical']} of {lv['compared']}",
              f"- shipped Python encoder re-run on miter.aag reproduces the shipped miter.cnf byte for "
              f"byte: {lv['python_reproduces_shipped_bytes']} of {lv['compared']}",
              f"- CaDiCaL on the independent CNF: {ce['unsat']} UNSAT, {ce['sat']} SAT"
              f"; shipped CNF gives the same answer in {ce['shipped_cnf_same_answer']} of {ce['solved']}",
              f"- cake_lpr prints `s VERIFIED UNSAT` for the independent CNF + its LRAT: "
              f"{ce['cake_verified_unsat']} of {ce['unsat']}; negative control (same LRAT, CNF minus "
              f"its goal unit) rejected by cake_lpr: {ce['negative_control_rejected']} of {ce['unsat']}",
              ]
        if ce["sat"]:
            L.append(f"- SAT models evaluated on the AIG: output is 1 in {ce['sat_model_output_is_1']} "
                     f"of {ce['sat']}, every AND variable equals its evaluated value in "
                     f"{ce['sat_model_and_vars_agree']} of {ce['sat']}")
        if sz:
            L.append(f"- total CNF size, independent vs shipped: {sz['independent']['bytes']} vs "
                     f"{sz['shipped']['bytes']} bytes, {sz['independent']['clauses']} vs "
                     f"{sz['shipped']['clauses']} clauses, {sz['independent']['vars']} vs "
                     f"{sz['shipped']['vars']} variables")
        if tm:
            L.append(f"- encoder time (best of {(acc or ref or ex)['timing_reps']}, process start "
                     f"included, machine may be shared with other jobs): Rust {tm['total_rust_s']} s total, Python "
                     f"{tm['total_python_s']} s total, median Python/Rust {tm['median_ratio_python_over_rust']}x "
                     f"(range {tm['min_ratio']}x to {tm['max_ratio']}x); largest case "
                     f"{tm['largest_case']['name']} ({tm['largest_case']['shipped_cnf_bytes']} bytes): Rust "
                     f"{tm['largest_case']['rust_s']} s, Python {tm['largest_case']['python_s']} s")
        L.append("")
    if "random_aigs" in S:
        r = S["random_aigs"]
        L += ["## Random AIGs", "",
              f"- {r['aigs']} random AIGs (seed {r['seed']}, {r['inputs_range'][0]}..{r['inputs_range'][1]} "
              f"inputs, {r['ands_range'][0]}..{r['ands_range'][1]} ANDs; {r['sat']} satisfiable, "
              f"{r['unsat']} unsatisfiable)",
              "- each encoder's CNF checked by (i) brute force over all input vectors, (ii) CaDiCaL "
              "equivalence with model check, (iii) per-input SAT queries with forcing check: "
              + "; ".join(f"{k}: {v['aigs_failed']} failures of {v['aigs_checked']} "
                          f"({v['solver_calls']} solver calls)" for k, v in r["encoders"].items()),
              f"- independent (default layout) vs shipped: {r['rust_vs_shipped']}; independent "
              f"--const-var vs shipped: {r['rust_constvar_vs_shipped']}", ""]
    if "random_test_power" in S:
        r = S["random_test_power"]
        L += ["## Does the random test have teeth?", "",
              f"- {r['detected']} of {r['broken_encoders']} deliberately broken copies of the encoder are "
              f"caught by test_random.py ({r['aigs_per_variant']} AIGs each); the unmodified source passes", ""]
    if "checker_mutation" in S:
        r = S["checker_mutation"]
        L += ["## Mutation test of the equality checker (cnf_equal.py)", "",
              f"- {r['bug_mutants_that_differ']} mutated CNFs that really differ (dropped clause, flipped "
              f"sign, swapped variables, duplicated clause, changed unit, ...) on {r['bases']} base CNFs: "
              f"killed {r['killed']}, missed {r['missed']}, false alarms on benign reorderings "
              f"{r['false_alarms']}; {r['kills_only_visible_at_multiset_level']} kills need the multiset "
              f"level (a plain set comparison would have missed them)", ""]
    if "reject_and_golden" in S:
        r = S["reject_and_golden"]
        L += ["## Golden, rejection and fuzz tests of the encoder", "",
              f"- {r['golden']} hand-derived golden outputs (+{r['golden_const_var']} for --const-var), "
              f"{r['reject']} malformed inputs rejected with exit 1 and a message, {r['fuzz']} byte-flip "
              f"fuzz inputs ({r['fuzz_accepted']} accepted, {r['fuzz_rejected']} rejected, "
              f"{r['fuzz_crashes']} crashes); problems: {r['problems']}", ""]
    for key, title in (("bundles", "Per-bundle table"), ("refuted_miters", "Refuted miters table")):
        doc = {"bundles": acc, "refuted_miters": ref}[key]
        if doc:
            L += [f"## {title}", "", md_table(doc["cases"]), ""]
    (d / "summary.md").write_text("\n".join(L))
    print("\n".join(L[:60]))


if __name__ == "__main__":
    main()
