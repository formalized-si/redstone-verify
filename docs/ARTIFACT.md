# Artifact guide

This repository certifies Minecraft redstone layouts against Verilog specifications and contains every
experiment of the paper in `paper/`. This guide is the English entry point; the curated distribution
uses it for both root ARTIFACT.md and README.md. The technical documents are in English
(docs/SEMANTICS.md, RSL.md, FINDINGS.md, CERTIFICATE.md, lean/README.md). The distribution omits private planning,
agent instructions and git history. Upstream bug reports are listed in docs/DECISIONS.md.

The release-preparation container is in `artifact/Dockerfile`, with a small end-to-end check in
`artifact/smoke.sh`. See `artifact/README.md` for build and offline runtime commands. Container
validation of an earlier commit is in `results/container_validation_cb952bd/`; the native checks below are separate evidence.
The root MITNC-1.0 license covers project-owned material, subject to NOTICE.

## Requirements (tested versions)

| tool | version | used for |
|---|---|---|
| Rust (cargo) | 1.95 (edition 2024 needs ≥ 1.85) | `rsv`: MCHPRS as a library, pinned at a056d7f3 |
| Python | 3.10.12 on the Linux measurement host; 3.13.3 on the integration Mac | the funnel and experiments; numpy also used by weak-carry analysis |
| Yosys | 0.64 | ports, miter, SAT proof, AIGER export |
| Icarus Verilog | 13.0 | simulation of specs and models |
| CaDiCaL | 3.0.1 | LRAT proofs (untrusted) |
| drat-trim | 2e3b2dc (built by `make setup`) | `lrat-check`, a third opinion only |
| cake_lpr | a36874a8 (`make cake_lpr`, required; `make setup` builds it) | verified LRAT checker |
| Lean 4 | v4.33.1 via elan, core only | `lean/` |
| JDK 21 + Gradle 8.8 | Temurin/Homebrew | `tools/mcshots` (vanilla Minecraft oracle; opens a window) |

Soundness of the funnel partly depends on the exact text of Yosys warnings (`FATAL_WARNINGS` in
`tools/verify.py`); use the tested Yosys version. See "Trust and tools" below for which of these
versions are enforced.

## Quick start

```
make setup            # builds rsv and drat-trim, checks the tools
make cake_lpr         # verified checker; required, `make setup` builds it too
make check            # suite (178 verdicts) + adversarial audit (22 cases); heavy, see the table below
cd lean && lake build                # semantics, general theorem, specs: about 10 s (lean/README.md)
cd lean && lake build Generated      # re-checks the 49 stored per-layout certificates
```

`make check` is `make suite` plus `make adversarial`. `make suite` runs `tools/verify.py` on every
seed, candidate and mutant of every circuit that has a seed: 62 must ACCEPT and 116 must REJECT (178 in
all; `results/circuits__*.rsl.json` holds one report each). Run `python3 tools/lean_gate_summary.py` right
after it to write `results/lean_gate.json` from those reports. The suite runs the layouts one after
another. The stage times in the 178 reports sum to 5,059 s: Lean 2,706 s, both co-simulations
2,034 s, certificate 275 s, the rest 44 s. The last wall-clock figure the repo records is 28.7 min for the
older 92-layout `make check` (lean/README.md); it was not re-measured for 178 layouts.

The default `lake build` builds only the `Redstone` library. The other Lean libraries (`Generated`,
`Families`, `V2L`, `GeneratedTick`, `GeneratedTickExact`, `GeneratedSeq`, `NegCtl`, `Audit`) are built by
name; the rows below say how.

The co-simulation stage of `tools/verify.py` (`rsv cosim` on both MCHPRS backends) runs all 2^n
input vectors up to 16 inputs. Above 16 inputs it runs the 2n+2 structured vectors (all-zero,
all-one, walking one, walking zero) followed by 4096 fixed pseudo-random vectors, each vector once;
the JSON report gives the two counts (`structured_vectors`, `random_vectors`) and, for a sampled
run, which part saw engine ≠ spec (`spec_mismatches_by_part`). Up to epoch 0.1 the sampled set was
the pseudo-random vectors alone; `rsv cosim L --random-only` still produces it.

## Claims → commands

Paper sections and tables are those of `paper/main.pdf`: Section IV Lean, V audit, VI PBT, VII benchmark;
Table I axioms, II audit, III benchmark, IV LLM study, V baselines, VI hard miters. "Heavy" means: run on a
large box (we used a 32-core, 123 GB machine). "Light" means: minutes on a laptop.

| paper claim | command | expected | time |
|---|---|---|---|
| all seeds/candidates ACCEPT, all mutants REJECT (Section IV, Lean gate) | `make suite` | `178/178 as expected` | heavy; 5,059 s of summed stage time (see above) |
| audit table (Table II, Section V) | `make adversarial` | `22/22 as expected`, `results/adversarial.json` | ~1 min |
| certificate of one layout, re-derived | `python3 tools/verify.py L --spec S --top T --keep D && make cert D=D` | exit 0, "established" section | seconds |
| lrat-check accepts a forged proof | `printf 'p cnf 2 2\n1 2 0\n-1 0\n' > s.cnf; echo '3 0 0' > f.lrat; third_party/drat-trim/lrat-check s.cnf f.lrat` | `c VERIFIED` on a satisfiable CNF | instant |
| Lean: steady-state theorem, per-layout proofs (Section IV) | `cd lean && lake build Generated`; `python3 tools/lean_verify.py L` | build succeeds; PROVED / FAILED; `lean/results.json` has 126 rows, 49 PROVED | the 49 proofs took 354 s of Lean time in all (`lean_s` in `lean/results.json`), 0.6 to 190 s each |
| negative controls: every mutant is proved not to implement its spec (Section IV) | `make lean-negctl` (runs `python3 tools/lean_negctl.py --all --jobs 2 --json results/lean_negctl.json`) | `results/lean_negctl.json`: 116 of 116 refuted, all by `decide +kernel`; files in `lean/NegCtl/` | about 4 min with 2 jobs (Makefile) |
| axiom audit of every shipped theorem (Table I) | `make lean-audit` (re-proves the negative controls, then `python3 tools/lean_axioms.py --check --json results/lean_axioms.json`) | `results/lean_axioms.json`: 1,976 theorems, 1,455 kernel only, 264 `bv_decide`, 257 `native_decide`, 0 other; `lake build Audit` passes | heavy |
| Lean families for all widths, kernel-only certificates (Section IV) | `make families` (runs `python3 tools/lean_family.py --extra 20`); `make v2lean-check` (runs `python3 tools/check_v2lean.py --json lean/v2lean_check.json`) | 11 committed layouts in `lean/Families/`; 26 mechanical specs in `lean/V2L/` equal to the hand-written ones (`lean/v2lean_check.json`) | `lake build Families`: 4 to 60 s per layout on a loaded Mac, up to 22 s on a large box (lean/README.md); `v2lean-check` heavy |
| certificate bundles: layer (A) checked by `cake_lpr` alone (docs/CERTIFICATE.md, Section 10) | `make bundle L=circuits/not/seed.rsl OUT=build/bundles && CAKE_LPR=$PWD/third_party/cake_lpr/cake_lpr sh build/bundles/not__seed/check.sh`; `make bundle-suite`; `make bundle-test` | `check.sh` ends with `RESULT: VERIFIED`, exit 0; `python3 tools/cert_bundle.py --suite --list` prints the 62 layouts; `bundle-test` prints `21/21 cases behaved as expected`; examples in `results/bundles_example/` (`CAKE_LPR=... sh results/bundles_example/check_all.sh`) | `bundle` and `bundle-test`: light; `bundle-suite`: heavy. `check.sh` and `bundle-test` need `make cake_lpr` |
| exact tick model matches both engines (Section IV) | `cd lean && lake build tickexact`, then `python3 tools/tick_exact.py --all --out results/tick/exact`; settle and glitch certificates: `python3 tools/lean_tick_exact.py circuits/c17/seed.rsl --json out.json [--kernel]` | `results/tick/exact/summary.json`: 10,282 runs in 6 campaigns, model = redpiler on all 10,282 and = vanilla-port on 10,013; certificates in `lean/GeneratedTickExact/`, `results/tick/exact/lean_tick_exact.json` | heavy |
| sequential circuits (RS latch, T flip-flop, 2-bit counter; `seq/*.rsl`) under the exact tick model (Section IV) | `python3 tools/lean_seq.py cases`; `python3 tools/tick_exact.py --cases results/tick/seq/cases.jsonl --out results/tick/seq/exact`; `python3 tools/lean_seq.py spec --json results/tick/seq/spec_check.json`; `python3 tools/lean_seq.py prove seq/rs_latch.rsl seq/tff.rsl seq/counter2.rsl --json results/tick/seq/lean_seq.json` | 900 of 900 runs match both engines (`results/tick/seq/exact/summary.json`); certificates in `lean/GeneratedSeq/` | heavy |
| PBT, 0 mismatches (Section VI) | `python3 tools/pbt.py --n 20000 --seed 11 --jobs 9 --out results/pbt/run` | counts as in `results/pbt/campaign2_seed11_n20000.json` | ~7 min |
| benchmark table (Table III) | `make bench` (sequential) | `results/bench.json` (92 rows), `results/bench.md` | ~30 min (idle 32-vCPU server; stage times sum to 25 min) |
| mutation analysis | `python3 tools/mutate.py L --max 300` | `results/mutants/*.json` | 0.5–3 min per layout |
| testing baselines (Table V) | five commands, listed in `results/baselines/summary.md`, section 7; the first is `python3 tools/baselines.py killrate --jobs 5 --state stA --out partA.json --methods random struct1 struct2 cosim bitsim bitsim_full abc_dcec abc_cec proof cert` (epoch-0.1 study: `results/baselines/epoch01/`) | `results/baselines/killrate.json` (667 mutants), `tables.md` | ~1.5 h with 2×5 workers |
| certified hill climbing | `python3 tools/hillclimb.py L` | `results/hillclimb/*.json` | 1–5 min |
| scaling figure | `python3 tools/gen_wide.py --dir D 4 8 12 16 18 20 22 24 28 32 && python3 tools/scaling.py D --exhaustive-max 20` | `D/scaling.json` | ~15 min |
| hard miters (Table VI): different-architecture specs (CLA, Kogge-Stone, Wallace) against the ripple/array layouts, where each method breaks | `python3 tools/gen_hard.py check`; `python3 tools/hardmiters.py batch {sat,lean,mut} {add,mul} N...` (lanes may run in parallel), then `python3 tools/hardmiters.py summary` | `results/hardmiters/*.json`, `curve.json`, `table.md`, `summary.md` | heavy; hours; every step capped at 600 s CPU |
| vanilla Minecraft oracle and screenshots (Section VI) | `python3 tools/mc_script.py --out DIR LAYOUT...`; `cd tools/mcshots && ./gradlew runClient -PrsScript=DIR/script.txt -PrsOut=DIR/probe.txt`; `python3 tools/mc_check.py DIR` (the world setup is in README.md, section on Minecraft; parts: `python3 tools/mc_parts.py build --out DIR`, then `check DIR`) | `results/vanilla/summary.json` (47 layouts, no vanilla-vs-MCHPRS mismatch), `results/vanilla_parts/`, `tools/mcshots/run/screenshots/` | ~20 min, GUI |
| random layouts in vanilla Minecraft | `python3 tools/pbt_vanilla.py gen`, then `tools/mc_script.py --no-shots`, the client mod (`tools/mcshots`, needs a graphical session), then `python3 tools/pbt_vanilla.py check` | `results/pbt_vanilla/summary.json`: 200 layouts, 2,074 vectors, 0 differences | about 15 minutes per batch of 50 layouts on a laptop (4 batches) |
| third-party compilers (epoch 1: observer outputs, `.rsi` import) | `python3 tools/run_thirdparty.py && python3 tools/thirdparty_report.py` (reads the committed `circuits_thirdparty/`; the compiler runs are in `results/thirdparty/tool_runs.json` and `scripts/`). A plain run overwrites `runs/` and `summary.json`; for several machines use `--shard K/N` and merge the `runs/` directories, then `--summary-only`. The four REDA layouts whose Lean stage exhausts its default limits are rerun with `--lean-long --tag leanlong` (plus `--max-ticks 600` for the adders) and combined by `python3 tools/merge_leanlong.py` into `summary_leanlong.json`; the 2026-09-29 seven-stage study is kept as `runs_7stage/`, `summary_7stage.json` | `results/thirdparty/summary.md`, `table.md`, `summary.json`: 504 layouts, 470 ACCEPT (full eight-stage gate) | measured on five 32-vCPU machines with `--shard K/5 --jobs 20`: the bulk in about 15 minutes, the largest REDA layouts (Lean, exhaustive or sampled co-simulation) 30 to 60 minutes more; not timed on one machine; heavy (`summary.md` records a Redstone-Compiler run killed for memory at 35–46 GB) |
| epoch-1 PBT (observer outputs, wall levers) | `python3 tools/pbt.py --epoch1 --n 20000 --seed 11 --jobs 9 --out D` | 0 mismatches, `results/pbt/epoch1_seed11_n20000.json` | ~15 min |
| all paper numbers and tables | `python3 paper/gen.py && cd paper && tectonic -X compile main.tex` | byte-identical `.tex` fragments | seconds |

## Review experiments added after round 3

`make exp-reports` regenerates summaries from archived data; it does not execute the experiments.
It requires numpy, with scipy optional for confidence-bound self-tests. Detailed protocols are
in `docs/exp/exp-{mul,mut2,enc,translators,weak}.md`.

| claim | archived evidence | rerun / validation |
|---|---|---|
| multiplier certificate cost depends on architecture; checker cost tracks proof size | `results/exp_mul/`: 100 SAT records (82 certificate checks, ten solver-only, eight timeouts), 32 enumerations, 13 ABC runs | `tools/exp_mul.py` protocols in exp-mul.md; Linux, up to 90 GB checker address space; certificate route only, not full ACCEPT |
| independent encoder agrees with both accepted and refuted miters | 62 accepted and 116 refuted miters in `results/exp_enc/` | `make exp-enc-check`; 100 random AIGs by default, `EXP_CHECK_N=3000` for the original random-test budget |
| translator faults fail closed in the observed campaign | 314 single-site and ten paired faults in `results/exp_translators/` | exp-translators.md; distinguish gate detection from differential regressions |
| independent wire/timing mutations | 748 mutants in `results/exp_mut2/` | exp-mut2.md; 224 steady-state equivalents, 510 refutations, 14 invalid layouts; no timing-equivalence claim |
| tests miss weak carry-chain faults | `results/exp_weak/` and `wide/` | exp-weak.md; 20/45 main faults survive generic tests but are refuted with engine-confirmed counterexamples; above 15 bits no engine replay |
| best layouts against community designs, and gaming counted by content (added 2026-09-30, rows of the benchmark discussion) | `results/e3_records.json`, `docs/exp/e3-records.md`; wiki numbers transcribed from `docs/REFERENCE_SIZES.md`, not re-checked in the game | `python3 tools/e3_records.py` (stdlib only); `paper/gen.py` reads its summary for the benchmark sentence; none of the 13 best layouts is clearly smaller by bounding-box volume, 10 of 13 use a named gaming move |
| layout counts (44, 49, 62 accepted; 48, 77, 116 mutants; 667 and 3,991 generated mutants) | `docs/DENOMINATORS.md` traces each number to a file | recompute with the commands in that file |

The local integration checks passed adversarial 22/22, bundle tamper/control 21/21, 4,362 CNF-comparator
mutations, 100 random AIGs and the three example bundles through the independent encoder and cake_lpr.
Idle-host scaling measurements are in `docs/exp/scaling-final.md`. The final complete suite
(178/178) and adversarial run (22/22) of 2026-10-01 are recorded in `docs/DECISIONS.md`.
Use a completed `tools/final_campaign.py` status and its actual logs as evidence; a running process
or an old 178/178 report is not a fresh pass.

`make bench` runs the 25 circuits of the table (`BENCH_CIRCUITS` in the Makefile). A bare `python3 tools/bench.py` runs every circuit
that has a spec, including the hard-miter multipliers, and would overwrite `results/bench.json` with more than 92 rows.

## Which numbers count what

Several layout counts appear in the paper and the repository. They count different subsets of the same
circuits. The 92, 44 and 49 come from the benchmark table and from `lean/results.json`. The 62, 116 and 178
come from the current suite.

| number | what it counts | source file |
|---|---|---|
| 25 | circuits of the benchmark table (Table III) | `results/bench.json` |
| 92 | rows of the benchmark table: 25 seeds, 19 candidates, 48 shipped mutants of those 25 circuits | `results/bench.json` |
| 44 | the ACCEPT rows among the 92 (25 seeds + 19 candidates); the "44 benchmark layouts" of the paper; the accepted layouts of the vanilla oracle | `results/bench.json`, `results/vanilla/summary.json` |
| 49 | layouts with a PROVED Lean certificate in `lean/results.json` (126 rows, 77 FAILED, all mutants); it is the 44 plus alu4, alu8, mul3, sevenseg and sevenseg2 | `lean/results.json` |
| 62 | seeds and candidates that ACCEPT in the current suite (43 seeds, 19 candidates); the layouts of `python3 tools/cert_bundle.py --suite --list`; 38 use the kernel route, 24 `bv_decide` | `results/lean_gate.json` |
| 116 | shipped mutants of all circuits with a seed; all REJECT; all refuted in the Lean kernel | `results/lean_gate.json`, `results/lean_negctl.json` |
| 178 | 62 + 116: the layouts `make suite` runs, the reports `results/circuits__*.rsl.json`, the rows of `lean_gate.json` | `results/lean_gate.json` |
| 1,108 / 1,247 | probed vanilla vectors on the 44 accepted layouts / on all 47 layouts (the 47 are the 44 and 3 mutants) | `results/vanilla/summary.json` |
| 504 | third-party layouts: 405 shipped with Redstone-Compiler (400 of them tiles) and 99 compiled from our specs; `summary.json` has 509 rows, 5 of them diagnostic and not counted | `results/thirdparty/summary.json` |
| 667 | mutants in the baselines study, all refuted by the proof: 619 archived mutation records and the 48 shipped mutants of the 92 | `results/baselines/killrate.json` |
| 1,976 | Lean theorems in the repository (1,455 kernel only, 264 `bv_decide`, 257 `native_decide`) | `results/lean_axioms.json` |
| 10,282 | recorded runs of the exact tick model, in 6 campaigns (900 more runs for the sequential circuits) | `results/tick/exact/summary.json`, `results/tick/seq/exact/summary.json` |
| 22 | adversarial audit cases (the tamper test of a bundle has 21 cases) | `results/adversarial.json`, `tests/adversarial/cases.json` |
| 20,000 | random layouts of the PBT campaign, seed 11 | `results/pbt/campaign2_seed11_n20000.json` |

## Trust and tools

- `cake_lpr` is required for an ACCEPT. `tools/verify.py` runs `rup_check`, `lrat-check` and `cake_lpr` on
  every proof and all three must accept; a missing binary fails the certify stage ("missing ...: required,
  build it with `make cake_lpr`") and `make setup` builds it. The exact stdout line `s VERIFIED UNSAT` is
  required, because `cake_lpr` exits 0 when it rejects. A certificate bundle's `check.sh` applies the
  same rule (a missing `cake_lpr` gives exit 2). The case *verified checker missing (cake_lpr)* in
  `tests/adversarial/cases.json` keeps this closed. Every ACCEPT in `results/bench.json` (44) and
  `results/circuits__*.rsl.json` (62) was already checked by `cake_lpr`, so no result changed.
- Pinned and enforced by the build: MCHPRS a056d7f3 (`rsv/Cargo.toml`), Lean v4.33.1 (`lean/lean-toolchain`,
  via elan), drat-trim 2e3b2dc and cake_lpr a36874a8 (checked out by the Makefile). For the vanilla
  oracle: Minecraft 1.21.1, Fabric loader 0.16.10, Fabric API 0.116.4 (`tools/mcshots/build.gradle`) and
  Gradle 8.8 (`gradle-wrapper.properties`).
- Pinned by the Docker recipe but not version-rejected by the gate itself: Yosys 0.64,
  CaDiCaL 3.0.1, Icarus 13.0 and Rust 1.95. Native Python versions are listed above.
  `verify.py` writes the Yosys, CaDiCaL and Python versions into `certificate.json` (`tools`) and does not
  compare them with anything; the Icarus and Rust versions are not recorded. Cargo needs only a Rust that
  supports edition 2024.
- The root LICENSE grants MITNC-1.0 terms for project-owned material. NOTICE records exclusions.
  Public distribution is a separate decision from licensing.

## Data layout

- `results/` holds archived raw data used by the paper: `bench.json`, `mutants/`, `pbt/`, `baselines/`,
  `hillclimb/`, `llm_design/` (agent logs, hints, examples, every intermediate layout), `vanilla/`,
  `vanilla_parts/`, `hardmiters/`, `thirdparty/`, `tick/`, `bundles_example/`, `scaling.json`,
  `adversarial.json`, `lean_gate.json`, `lean_negctl.json`, `lean_axioms.json`. `make clean` removes only
  `build/` and the per-run suite reports `results/circuits__*.json`.
- `circuits/<name>/` has `spec.v` (frozen, hashes in `artifact/FROZEN.sha256`), `seed.rsl`, `cand_*.rsl`
  and `mutants/`. `circuits_thirdparty/` holds the imported third-party layouts and `seq/` the sequential ones.
- `lean/` is the Lean 4 project; `lean/Generated/` is produced by `tools/graph2lean.py`. Its module list
  is in `lean/README.md`.

The archived compiler-campaign scripts contain original scratch paths; see
`results/thirdparty/scripts/README.md`. Verification of the shipped imports is portable and
does not require those paths. The artifact smoke check includes four imported-layout controls.
