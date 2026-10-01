# Denominators: which number counts what

Written 2026-09-29 for the coauthor question "why 44, 49, 62, 77, 116, 667, 3,991, 178?". Every value below was
recomputed from the files named in the table on this date, not copied from prose. Nothing under `paper/` was changed.

Support labels follow docs/RULES.md rule 6: **proof** (Yosys SAT or Lean theorem), **certificate** (LRAT, rup_check +
cake_lpr), **cosim** (engine runs, MCHPRS or vanilla Minecraft), **manual** (counted or classified by reading files).

## The short answer

The layouts are nested sets. Each number is the same three-way split (accepted layouts / mutants / both) over a
bigger circuit list:

| scope | circuits | accepted (seed + cand) | mutants (all REJECT/FAILED) | total verdicts |
|---|---|---|---|---|
| Benchmark table (Table III): `make bench` | 25 | **44** = 25 + 19 | **48** | **92** |
| + Lean per-layout proofs: `lean/results.json` | +5 (alu4, alu8, sevenseg, sevenseg2, mul3) | **49** = 44 + 5 | **77** = 48 + 29 | **126** |
| + generator families, `make suite` / `make check` | +13 (8 adder variants cla/ks, mul3_array, mul3_wallace, mul4, mul4_array, mul4_wallace) | **62** = 49 + 13 | **116** = 77 + 39 | **178** |

62 = 43 seeds + 19 candidates. All 19 candidates belong to the 25 benchmark circuits, so 43 seeds = 25 + 5 + 13.
Three further numbers count something else: **667** and **3,991** count mutants of different kinds (below), and
**22** counts adversarial audit cases, not layouts.

## Table

| number | what it counts | paper section / table | source file + how to reproduce | why it differs from its neighbours |
|---|---|---|---|---|
| 25 | circuits of the benchmark table | Benchmark; abstract (`\NumBenchCircuits`); Table III | `Makefile` `BENCH_CIRCUITS`; `results/bench.json`: `len({r['circuit'] for r in json.load(open(f))})`. Support: manual | 43 circuits have a seed; only 25 are in Table III. |
| 92 | rows of `results/bench.json`: 25 seeds, 19 candidates, 48 shipped mutants | Table III; `docs/ARTIFACT.md` "Which numbers" | `make bench` (25 circuits); `len(json.load(open('results/bench.json')))`. Support: proof + certificate + cosim per row | Subset of the 178 (the other 86 are the 5 + 13 extra circuits). |
| **44** | ACCEPT rows of those 92 (`verdict=='ACCEPT'`): 25 seeds + 19 candidates. Every one carries a cake_lpr-checked certificate, none is trivial | Certificates paragraph (`cert_sentence.tex`, "None of the 44 certificates"); Benchmark "Results" (`bench_sentence.tex`, "All 44 of 44"); vanilla oracle (`vanilla_sentence.tex`, "all 44 accepted layouts") | `results/bench.json`: `sum(r['verdict']=='ACCEPT' for r in rows)`; `r['checkers']` is `[cake_lpr, lrat-check, rup_check]` for all 44. Support: proof + certificate + cosim (full ACCEPT) | Table III only. Excludes alu4, alu8, mul3, sevenseg, sevenseg2 (49) and the 13 family layouts (62). |
| 48 | shipped mutants of the 25 benchmark circuits; all REJECT | Table III column "mutants"; baselines column "ship." | `results/bench.json` `role=='mutant'`. Support: proof (cex) + cosim replay | Subset of the 116 shipped mutants. |
| **49** | layouts with verdict PROVED in `lean/results.json` (126 rows: 49 PROVED, 77 FAILED). = 44 + alu4, alu8, mul3, sevenseg, sevenseg2 | Proofs in Lean (`lean_sentence.tex`, "All 49 accepted layouts we translated"); Lean size and time (0.6 to 190.3 s; 33 kernel; largest sevenseg2, 464 nodes) | `python3 tools/lean_verify.py --all --json lean/results.json`; count `verdict=='PROVED'` (33 have `kernel_route`). Support: proof (Lean theorem) | Output of `lean_verify.py --all`, which covers the benchmark circuits plus alu4, alu8, mul3, sevenseg, sevenseg2. The 13 family layouts appear only in `results/lean_gate.json` (row 62), not in `lean/results.json`. |
| **77** | FAILED rows of `lean/results.json`: mutants of the 49-layout circuits (48 + alu4 7, alu8 7, sevenseg 6, sevenseg2 6, mul3 3 = 29). `lean_verify.py` prints the bv_decide counterexample and replays it on Lean evaluator, spec.v (Icarus) and the MCHPRS engine | `lean_sentence.tex` "All 77 mutants fail with a counterexample that the engine confirms" | same file, `verdict=='FAILED'`. Support: proof (Lean FAILED) + cosim (replay) | Missing the 39 mutants of the 13 family circuits, so 77 < 116. |
| **62** | seeds and candidates that ACCEPT in the current suite: 43 seeds + 19 candidates. 38 take the Lean `kernel` route, 24 `bv_decide` | Lean stage of the gate (`leangate_sentence.tex`, "In make check, 62 accepted layouts"); independent encoder (`exp_support_sentence.tex`, "62 accepted ... miters", "all 62 independent UNSAT certificates") | `results/lean_gate.json` (`accepted`, `route`); `python3 tools/cert_bundle.py --suite --list | wc -l` prints 62; `results/exp_enc/summary.json` `bundles.certificates.cake_verified_unsat`=62. Support: proof + certificate + cosim (full ACCEPT); exp_enc: certificate (independent encoder) | 44 + 5 + 13. Route counts differ from `lean_sentence.tex` (33 of 49 kernel) because of the 13: 5 of them take the kernel route (33 + 5 = 38) and 8 use bv_decide (16 + 8 = 24). |
| **116** | shipped mutants of all circuits that have a seed (`circuits/*/mutants/*.rsl`); all REJECT in the suite; all 116 refuted by `decide +kernel` | Lean gate ("116 mutants"); `negctl_sentence.tex` ("for each of the 116 mutants"); exp_support ("116 refuted miters") | `ls circuits/*/mutants/*.rsl | wc -l`; `results/lean_negctl.json` `summary` (116 refuted, 116 kernel_only, 0 native); `results/exp_enc/refuted_gen.json`; `make lean-negctl`. Support: proof (SAT cex in the Yosys stage; Lean kernel refutation) + cosim (engine replay) | 77 + 39. Not the same as 667 or 3,991, which are generated mutants. |
| **178** | 62 + 116: verdicts printed by `make suite` ("178/178 as expected"), reports `results/circuits__*.rsl.json`, rows of `lean_gate.json` | README; `docs/ARTIFACT.md`; `docs/SUBMISSION_PLAN.md:29` ("178/178 plus 22/22"); not in the paper text | `tools/run_suite.py` (line: `f"{n - bad}/{n} as expected"`); `make suite`. The 178 report files are gitignored (`.gitignore:2`); the committed copy is `results/lean_gate.json` (178 rows). Support: proof + certificate + cosim | Counts all layouts, both kinds. The "22" of "178/178 plus 22/22" is `make adversarial`, a different unit. |
| 22 | adversarial regression cases (the tamper test of a bundle has 21) | Auditing the Gate; Table II (`\NumAdvCases`) | `results/adversarial.json` (22 entries); `tests/adversarial/cases.json`; `make adversarial`. Support: manual (cases designed by hand) + gate verdicts | Test cases against the funnel itself, not layouts. |
| 26 | mutants of the four computer parts alu4, alu8, sevenseg, sevenseg2 (7 + 7 + 6 + 6) | No longer in the paper text (the "Parts of a computer" paragraph was cut for space on 2026-10-01; `\NumPartMutants` is still generated) | `paper/gen.py:351-352` filters `results/lean_gate.json`. Support: proof + cosim | Not 29: mul3's 3 mutants are excluded because mul3 is not a computer part. Do not confuse with the "26 specifications" of the v2lean equality check (`lean/v2lean_check.json`, 26 rows, `make v2lean-check`), an unrelated 26. |
| 1,108 / 1,247 | vanilla-Minecraft probed vectors on the 44 accepted layouts / on all 47 probed layouts (the 44 plus 3 mutants). 30 of the 44 probed exhaustively | Validating the Semantics (`vanilla_sentence.tex`, "1,108 probed vectors of all 44 accepted layouts") | `results/vanilla/summary.json` (47 rows; sum `vectors` over accepted layouts = 1,108; over all = 1,247). Support: cosim (third oracle, vanilla) | Denominator is the benchmark set (44), not 49 or 62; the parts (166 vectors, `results/vanilla_parts/summary.json`) are counted separately in Parts of a computer. |
| **289** | wide-bus mutants (or17, or24, and24 seeds: 115 + 98 + 76) among the archived records; random tests miss 164 of them | Mutation analysis (`mut_sentence.tex`), Table V (`tab:baselines`) | `results/baselines/killrate.json` `records`, `family=='bus'`. Support: proof (refuted) + cosim | Generated mutants of 3 seeds, part of both 667 and 3,991. |
| **667** | mutants in the testing-baselines study, each refuted by the proof: 289 bus + 210 small (14 layouts with at most 5 inputs, 15 each) + 60 add15 + 60 eq16 + 48 shipped | Testing baselines (`baselines_sentence.tex`, "on 667 mutants that the proof refutes") | `results/baselines/killrate.json`: `records` 619 (289 + 210 + 60 + 60, all `class=='killed'`) + `shipped` 48 = 667; `results/baselines/summary.md` table row "all". Support: proof + cosim + bit-parallel enumeration | Only refuted mutants; equivalent and invalid ones are dropped. Includes 48 shipped but not the other 68 (116 - 48). Not a subset of 3,991: the 60 + 60 wide samples and 48 shipped were generated later. The 289 + 210 = 499 are re-runs of records from the 3,991. Table V headers use 289, 60, 60, 48 (sum 457) plus the 210 small ones mentioned in the caption. |
| **3,991** | single-block mutants sampled from 17 accepted layouts (seeds and candidates of the small circuits and or17/or24/and24; up to 300 each, 150 for the widest): 1,268 invalid + 477 equivalent + 2,246 refuted | Mutation analysis (`mut_sentence.tex`, `\NumMutants`) | `results/mutants/*.json` (17 files), `sum(summary['sampled'])`; classes in `summary['classes']`. Reproduce: `make mutants L=circuits/xor2/cand_comparators.rsl` (per layout). Support: proof (refuted / equivalent classes) + cosim | Generated mutants (`tools/mutate.py`), not the hand-made `circuits/*/mutants/`. Covers 17 layouts of epoch 0.1, none of the arithmetic circuits. Only 2,246 of the 3,991 are refuted, so its "killed" is also not the 667. |
| 200 / 2,074 | random PBT layouts run in vanilla Minecraft / their probed lever assignments (all exhaustive, 0 differences with the model and the engine, in two identical passes: `results/pbt_vanilla_run2/`) | Validating the Semantics (`pbtvanilla_sentence.tex`), abstract (`\NumPbtVanillaLayouts`), Table V PBT row | `results/pbt_vanilla/summary.json`. Support: cosim (vanilla as third oracle) | A subset of the 16,873 in-subset layouts of the second campaign: the first 200 of its first 800 seeds with a non-constant output and a torch, repeater or comparator. Not part of the 44. |
| 100 / 1,058 / 569 of 570 | single-block mutants of those random layouts run in vanilla / their probed vectors / predicted differences from the parent that the game showed (positive control; 1 vector disagrees, flaky) | Validating the Semantics (`pbtvanilla_sentence.tex`) | `results/pbt_vanilla_mut/summary.json`, `results/pbt_vanilla_mut/flaky_rerun/`. Support: cosim | Mutants of the 200, not a new population. |
| 504 | third-party layouts (405 shipped by Redstone-Compiler, 99 compiled from our specs); 470 ACCEPT; 65 of the 99 ACCEPT (the full eight-stage gate at default limits; 69 of the 99 pass proof and certificate; the other 4 are REDA add8, add12, add15, eq16, which fail at Lean at default limits, and the three adders also miss the default 200-tick settle limit in co-simulation: only eq16 fails at Lean alone) | Third-party compilers (`\NumTpLayouts`, `\NumTpComp`, `\NumTpCompAcc`) | `results/thirdparty/summary.json`: 509 rows, 5 with `kind=='diagnostic'` are dropped (`paper/gen.py`). The seven-stage run of 2026-09-29 (471 and 66) is archived as `summary_7stage.json`. Support: proof + certificate + Lean + cosim | A different corpus, no overlap with the 62. All 509 rows: 472 ACCEPT, 37 REJECT; the 5 diagnostic rows are 3 dust-dropped variants (REJECT) and 2 control variants with levers at the ports (ACCEPT), hence 472 - 2 = 470. |

## Reading rules for the paper

1. "Accepted layouts": 44 in the benchmark table and everything derived from it (certificate sizes, timing, vanilla);
   49 for the older per-layout Lean run; 62 for anything phrased "make check" (Lean gate, independent encoder).
2. "Shipped mutants": 48 in Table III, 77 in the older per-layout Lean run, 116 in the current suite and in the
   negative controls. All three are subsets of one list.
3. "Generated mutants": 3,991 (epoch-0.1 sample, of which 2,246 refuted) and 667 (baselines, all refuted). These
   are different studies. The 289 bus mutants appear in both.

## Inconsistencies found (paper and docs vs data)

The 2026-10-01 audit of the paper's numbers against data found these errors in the prose, now fixed: the third-party sentence said add8, add12 and add15 failed only at Lean (they also miss the settle limit); 'Five deliberately wrong specifications' is three (`lean/README.md`); the hard-miter Lean failure at 14 inputs is the heartbeat limit, not `simp`; 'the tools' own simulators' held for REDA only. Older findings:

1. `lean/README.md:341`: "44/44 accepted layouts PROVED, 48/48 mutants FAIL". `lean/results.json` now has 49 PROVED and
   77 FAILED. Line 159 of the same file already says `results.json` is the authority.
2. `lean/README.md:729-733`, `docs/DECISIONS.md:88` and `docs/DECISIONS.md:256,263`: "suite 92/92, adversarial 21/21, 44
   accepted: 30 kernel, 14 bv_decide". These are dated 2026-09-28 log entries. The current values are 178/178, 22/22
   (`docs/DECISIONS.md:298`), 62 accepted with 38 kernel and 24 bv_decide.
3. `CONTEXT.md:61`: "PBT on 20 000 physically valid layouts: 0 mismatches". Data: 16,873 of the 20,000 are in the
   subset and 8,828 have a non-constant output (`results/pbt/campaign2_seed11_n20000.json`, `paper/pbt_sentence.tex`).
   `CONTEXT.md` also says "17 circuits"; the benchmark has 25.
4. `docs/ARTIFACT.md:47` and `paper/leangate_sentence.tex:1` ("53 %"): `results/lean_gate.json` gives 2,705.7 s of
   5,059.4 s = 53.5%. The local reports `results/circuits__*.rsl.json` (gitignored) sum to 2,864.6 s of 5,319.3 s = 53.9%,
   so `python3 tools/lean_gate_summary.py` on this checkout would print 54%, not 53%. The committed JSON and the
   text agree with each other.
5. `paper/exp_support_sentence.tex:2` says all 62 independent UNSAT certificates were checked by cake_lpr. That matches
   `results/exp_enc/summary.json` (62 of 62, bundles built on the build host, not in this repo).
   `docs/SUBMISSION_PLAN.md:30,47` and `docs/ARTIFACT.md:110` still list "collect and verify all 62 bundles" as open,
   and only 3 bundles are shipped (`results/bundles_example`). These are different checks (independent encoder plus
   cake_lpr, versus each bundle's own `check.sh`), but the wording invites the question.
6. Naming, not numbers: paper Table V columns "add31" and "eq32" are the 31- and 32-input circuits `add15` and `eq16`;
   `results/baselines/summary.md:153` calls the latter "eq16". Also `results/baselines/summary.md` call the baselines table "Table IV" (lines 144, 147, 170); in `paper/main.tex` order it is Table V (axioms I, audit II, bench III, llm IV, baselines V), as `docs/ARTIFACT.md:84` says.

UNTRACED: none of the numbers in the table. Not checked: the timing figures outside `results/bench.json`, `results/lean_gate.json` and `lean/results.json`.

## Suggested paper table

```latex
\begin{table}[t]
\caption{Layout counts in the paper. Each row adds circuits to the row above.
Accepted: seeds plus candidates, all certified. Mutants: hand-made, all rejected.
Table~\ref{tab:bench} uses the first row, the per-layout Lean proofs the second,
\texttt{make check} the third. The 667 generated mutants of the testing baselines
and the 3{,}991 sampled ones of the mutation analysis are separate studies.}
\label{tab:denominators}
\centering\footnotesize
\setlength{\tabcolsep}{4pt}
\begin{tabular}{@{}lrrrr@{}}
\toprule
scope & circ. & accepted & mutants & total \\
\midrule
benchmark table         & 25 & 44 & 48  & 92 \\
+ Lean per-layout proofs & 30 & 49 & 77  & 126 \\
+ generator families    & 43 & 62 & 116 & 178 \\
\midrule
\multicolumn{5}{@{}l}{Generated mutants (single-block substitutions)} \\
testing baselines       & & \multicolumn{2}{r}{667 refuted} & \\
mutation analysis       & & \multicolumn{2}{r}{3{,}991 (2{,}246 refuted)} & \\
\bottomrule
\end{tabular}
\end{table}
```

Check of the table cells: 25 + 5 = 30 circuits and 30 + 13 = 43 circuits with a seed; 44 + 5 = 49 and 49 + 13 = 62;
48 + 29 = 77 and 77 + 39 = 116; 92 + 34 = 126 and 126 + 52 = 178. Support for every cell: proof + certificate + cosim for
accepted layouts, proof (SAT counterexample, Lean refutation) + cosim for mutants.
