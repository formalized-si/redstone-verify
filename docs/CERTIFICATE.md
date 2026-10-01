# The certificate: what one ACCEPT establishes

This note covers stage 5 (`certify`) of `tools/verify.py`, the file `certificate.json` that it
writes, and the independent re-check `tools/check_cert.py`. It states what is proved and what is
trusted. It also lists what is not covered.

## 1. The statement

Notation for one run of `verify.py L --spec S --top T`:

- `input.rsl` and `input_spec.v` are the bytes of `L` and `S`. They are read once and copied into
  the work directory, and every stage reads the copies.
- `G = rsv graph input.rsl` is the redpiler graph (MCHPRS a056d7f3: IdentifyNodes, InputSearch,
  ClampWeights, no optimising passes) of the world that `rsv` builds from the layout.
- `M = graph2v.py G` is the Verilog module `rs_impl`, the 4-bit steady-state model.
- `miter.v` is `verify.miter_text(T, inputs, outputs)`. Its output `_rsv_bad` is the OR over all
  outputs `o` of `T.o != rs_impl.o`, and both instances share the input nets.
- `miter.aag` is what Yosys writes for (`input_spec.v`, `impl.v`, `miter.v`) under the fixed script
  `aiger.ys` and the fixed techmap rule `divzero_map.v` (Section 2).

> **Certified claim.** If `check_cert.py DIR` exits 0, then, assuming the trusted base of Section 4
> is correct: for every assignment of the levers of the layout with sha256 `h(input.rsl)`, and for
> every value of every undefined bit of the spec with sha256 `h(input_spec.v)` (x constants,
> undriven nets, out-of-range bit selects, division or modulo by zero), each lamp of the graph2v
> model of the layout's redpiler graph is lit exactly when the output of the same name of module
> `T` is 1.
>
> Epoch 1 (docs/DECISIONS.md): an output may instead be an *observer output* (graph.json
> `observers`), and then "lit" reads "the observed wire/torch/repeater/comparator has strength > 0".
> An imported layout (`.rsi`) is one file that embeds the compiler's structure file, so
> `h(input.rsl)` binds those bytes too.
>
> The claim splits in two parts, which need different amounts of trust:
>
> **(A) proof layer.** `miter.aag` has output `_rsv_bad = 0` under all `2^I` assignments to its `I`
> inputs. This rests only on `aig2cnf.py` and one correct LRAT checker.
>
> **(B) derivation layer.** `miter.aag` is the miter of that spec and that model. `check_cert.py`
> re-derives this by recomputing `input.rsl → graph.json → impl.v → miter.v → miter.aag` with the
> pinned tools and comparing every file byte for byte.

A funnel ACCEPT adds the following to the certificate. None of it is certified, and
`check_cert.py` does not re-run it.

- **Ports.** The spec ports, as Yosys elaborates them, are 1-bit and not reserved, and they equal
  the levers and lamps of the layout.
- **Prove.** Yosys `sat` proves the same miter after `prep`/`opt`. This is a second derivation,
  but it is weaker than the certificate on some undefined values (Section 6).
- **Cosim.** On the MCHPRS vanilla-port engine and on redpiler, engine = model = spec on all
  vectors (≤ 16 inputs) or, with more inputs, on the 2n+2 structured vectors (all-zero, all-one,
  walking one, walking zero) followed by 4096 fixed pseudo-random vectors, without duplicates
  (epoch 0.1 used the pseudo-random ones only). Every vector also settles within `--max-ticks`.

## 2. The certify pipeline

Each step runs with the work directory as cwd, on relative file names, so the scripts and their
hashes do not depend on where the directory is. Before a step runs, its output file is deleted
(and `clean()` has already removed every artifact of an earlier run). A step counts only if its
return code is right **and** it wrote its output file during this run.

| # | Step | Output | Accepted only if |
|---|---|---|---|
| 1 | `yosys -q -e '<FATAL_WARNINGS>' -l aiger.log aiger.ys` | `miter.aag` | rc 0, file written |
| 2 | `python3 tools/aig2cnf.py miter.aag miter.cnf` | `miter.cnf` | rc 0; the single AIGER output is named `_rsv_bad`; the named AIGER inputs are exactly the spec inputs |
| 3 | sha256 of every bound file is pinned in memory | | |
| 4 | `cadical --lrat --no-binary -q miter.cnf miter.lrat` (untrusted) | `miter.lrat` | rc 20 (rc 10 = SAT = not equivalent) and a non-empty proof |
| 5 | `rup_check` (in `tools/check_cert.py`), `lrat-check`, and `cake_lpr` | logs | all three accept; the verdict must be an exact stdout line (`c VERIFIED`, `s VERIFIED UNSAT`); a missing checker is a rejection |
| 6 | re-hash the pinned files; compare `input.rsl`/`input_spec.v` with the bytes read at start-up | | nothing changed |
| 7 | `certificate.json` is written when the run finishes, with the funnel verdict | | |

The Yosys script `aiger.ys` has no optimisation pass. Each line is there for a reason:

```
read_verilog -sv input_spec.v        # the three sources
read_verilog -sv impl.v
read_verilog -sv miter.v
hierarchy -check -top _rsv_miter     # unknown modules are an error
proc -noopt                          # always blocks -> cells; -noopt: no opt_expr
flatten
techmap -map divzero_map.v           # x/0 and x%0 -> x (see below)
chtype -map $__rsv_div $div          # (and $mod, $divfloor, $modfloor)
...
setundef -undriven -anyseq           # x constants, undriven nets -> free inputs (as in the prove stage)
techmap                              # word-level -> gate-level
setundef -anyseq                     # x made by lowering (out-of-range $shiftx) -> free inputs
aigmap                               # gates -> AND/NOT
check -assert                        # no logic loop, no multiple drivers
write_aiger -ascii -symbols miter.aag   # refuses any x or z that is left
```

`divzero_map.v` is a 20-line techmap rule, kept as `verify.DIVZERO_MAP`. It rewrites each
`$div/$mod/$divfloor/$modfloor` cell as `B == 0 ? 'x : op(A, B)`. The operation is parked in a
`$__rsv_<op>` cell that `chtype` renames back. It exists because Verilog defines `x / 0` as `x`,
while both Yosys' SAT model and its lowering pick a fixed value (Section 6).

`tools/aig2cnf.py` (110 lines, trusted) accepts only canonical ASCII AIGER:
- L = 0, O = 1, M = I + A, and no B/C/J/F sections;
- inputs `2, 4, …, 2I`;
- AND gate k defines `2(I+k)` and reads only smaller literals, which makes the AIG acyclic.

It rejects anything else, including CR characters. It writes DIMACS over the variables `1..M+1`:
- AIGER variable `v` becomes variable `v`;
- `M+1` stands for the constant, and a unit clause makes it false;
- each AND gate gives the 3 Tseitin clauses;
- a final unit clause asserts the output.

So the CNF has `3A + 2` clauses and nothing is simplified. It is satisfiable exactly when some
input assignment sets the output to 1.

## 3. `certificate.json` and `check_cert.py`

`certificate.json` holds the following:
- `sha256` of the 10 bound files: `input.rsl`, `input_spec.v`, `graph.json`, `impl.v`, `miter.v`,
  `divzero_map.v`, `aiger.ys`, `miter.aag`, `miter.cnf`, `miter.lrat`;
- `top`, `inputs` and `outputs`, in miter port order;
- the `claim` as one sentence;
- the `derivation` commands;
- the AIG size (`inputs`, `spec_inputs`, `free_inputs`, `ands`, `cone_ands`, `cone_inputs`,
  `output_literal`);
- the CNF size, and the LRAT size (`bytes`, `lemmas`, `deletions`);
- the triviality flags (`aig_output_constant`, `cone_has_no_and_gate`,
  `unit_propagation_refutes_cnf`);
- the verdict of every checker, and the time of every step;
- the tool versions and hashes: Yosys, CaDiCaL, the lrat-check binary, its source and its commit,
  cake_lpr, the rsv binary, the MCHPRS revision, Python, and the sha256 of `verify.py`,
  `graph2v.py`, `aig2cnf.py` and `check_cert.py`;
- the funnel verdict, with the status of each stage.

The `--json` report of `verify.py` includes the same summary under `certificate`, together with
the sha256 of `certificate.json` itself.

`python3 tools/check_cert.py DIR` (or `make cert D=DIR`) trusts nothing in `DIR`:

1. **hashes.** It recomputes the sha256 of all bound files. The list of files is fixed in the
   code and cannot be chosen by the certificate.
2. **encoding.** It re-derives `miter.cnf` from `miter.aag` with `aig2cnf.py` and checks that the
   bytes are identical. It also checks the interface: output `_rsv_bad`, and named inputs equal
   to the spec inputs.
3. **proof.** It runs `rup_check`, `lrat-check` and `cake_lpr` (required) on the re-derived
   CNF and the stored proof. It warns if unit propagation alone refutes the CNF.
4. **derivation** (skipped with `--proof-only`). In a fresh directory it recomputes:
   - `rsv graph` from `input.rsl`;
   - `graph2v.py`;
   - the spec ports through Yosys, which must be 1-bit, unreserved and equal to the
     levers/lamps;
   - `miter.v`, `aiger.ys` and `divzero_map.v`;
   - the Yosys run.

   Every result must be byte-identical to the stored file.

It then prints what was established, (A) or (A)+(B), and what that rests on.

Tampering tests (scratch): each case ends in `NOT ESTABLISHED` with the listed check failing.

| Tampering | Failing check |
|---|---|
| A flipped byte in the proof | `hashes` |
| The proof replaced by `k 0 0`, with its hash updated | `proof` (rup_check and cake_lpr reject; lrat-check accepts) |
| Swapped spec, hash updated | `aiger` |
| Swapped layout, hash updated | `graph`, `model` |
| Satisfiable CNF (the and2 mutant) with the forged proof `9999999 0 0` and a consistent certificate.json | `proof` (lrat-check prints `c VERIFIED`) |

`--proof-only` on the swapped spec still establishes (A), and that is correct: (A) speaks about
`miter.aag` only.

Typical times on an M4: `check_cert.py` 0.5 s with `--proof-only` and 1.6 s in full on or32. The
certify stage takes 0.15–0.9 s per layout.

## 4. Trusted computing base

| Component | Role | Size / version | How it is checked, or why it is trusted |
|---|---|---|---|
| `rsv` (`rsv/src/main.rs`) | parses `.rsl`, places blocks, support rules, rejects unbuildable layouts, builds the MCHPRS world, emits the graph | ~650 lines (662 on 2026-09-28, incl. `blocks`/`trace` and the co-simulation vector sets) | trusted. Checked by adversarial cases (floating wire, wire on lever, duplicate lever), cosim and PBT. The vanilla harness loads MCHPRS-computed block states, so it does not check placement independently |
| MCHPRS a056d7f3: world, blocks, wire shapes | the world `rsv` builds | pinned in `rsv/Cargo.toml` | trusted. Differs from vanilla in places (no QC, no update order); covered only by cosim/PBT/vanilla spot checks |
| redpiler frontend (IdentifyNodes, InputSearch, ClampWeights) | extraction: nodes, links, distances `ss`, side/base | same pin | trusted, unverified. Checked by cosim (model = engine on both backends) and 20k-layout differential PBT; redpiler is not independent of itself |
| `tools/graph2v.py` | **the semantics**: graph → 4-bit steady-state Verilog | 136 lines, frozen | a definition, not a derivation. Cosim checks it against the engines |
| `tools/verify.py` glue | input copies, port check, `miter_text` (8 lines), `AIGER_SCRIPT`, `DIVZERO_MAP` (20 lines), return codes, file freshness, hash pinning | 610 lines in all; about 200 matter for the certificate | trusted. 21 adversarial cases; mutation-tested for the stale-file, forged-proof, CNF-swap and division-by-zero guards. `check_cert.py` re-derives with the **same** functions, so it is not an independent check of the miter text |
| Yosys 0.64 (d8dab5b3) | port elaboration (`read_verilog, hierarchy, proc, flatten, write_json`); certify script: `read_verilog -sv` (includes frontend constant folding and function inlining), `hierarchy -check`, `proc -noopt`, `flatten`, `techmap` (stock `techmap.v` + `divzero_map.v`), `chtype`, `setundef`, `aigmap`, `check -assert`, `write_aiger` | Homebrew build | trusted. There are no optimisation passes, so it cannot "decide" the miter. The prove stage (`prep`, `opt`, SatGen) is a partly independent second path, but it shares the frontend |
| `tools/aig2cnf.py` | AIGER → Tseitin CNF | 110 lines | trusted, meant to be read in full. `check_cert.py` re-runs it |
| `rup_check` (`tools/check_cert.py`) | RUP-only LRAT checker in Python | 61 lines + 9 for integer parsing | trusted. Accepts the real proofs; rejects the forged ones (`k 0 0`, unit hint without conflict, RAT hints, non-increasing ids, truncated proofs) |
| `cake_lpr` (required) | LRAT checker verified in CakeML/HOL4 | tanyongkiam/cake_lpr a36874a8, `cake_lpr_arm8.S` + `basis_ffi.c` (472 lines of unverified C I/O) | verified proof checker; trust the CakeML compiler theorem, the assembler/linker and `basis_ffi.c`. Read from `third_party/cake_lpr/cake_lpr` or `$CAKE_LPR`; without it the funnel does not ACCEPT |
| `lrat-check` (drat-trim 2e3b2dc0) | LRAT checker, C | 509 lines | **not relied on.** It is unsound: it prints `c VERIFIED` for the one-line proof `k 0 0` on any CNF, and it crashes (SIGSEGV) on out-of-range hints. It is kept as a third opinion because the task asked for it; an ACCEPT still needs rup_check |
| Python 3.14 (hashlib, json, subprocess) | all glue, hashing, rup_check | | trusted |
| C toolchain (Apple clang), macOS | builds lrat-check and cake_lpr; runs everything | | trusted |
| **CaDiCaL 3.0.1** | finds the LRAT proof | Homebrew | **not trusted.** Its proof is checked, and its input files are pinned by hash (a solver that rewrites `miter.cnf` is caught) |
| Icarus Verilog 13.0 (`iverilog`, `vvp`) | cosim: simulates model and spec | | not part of the certificate; trusted only for the cosim stage |

For claim (A) alone, the trusted base is `aig2cnf.py`, one correct checker (`rup_check` or
`cake_lpr`), Python and `check_cert.py`. Yosys, MCHPRS and CaDiCaL are not in it.

## 5. What the certificate does NOT cover

- **The real game.** The certificate speaks about `graph2v(G)`. Whether `G` describes the world
  (redpiler extraction), whether `rsv` built the world the `.rsl` file means, and whether MCHPRS
  matches vanilla Minecraft are covered only by cosim, PBT and the vanilla spot checks.
- **Time.** Settle time, glitches, pulse lengths, update order, torch burnout. The model is the
  steady state of an acyclic graph, which is unique. Timing is only measured, by cosim.
- **Yosys' reading of Verilog.** The meaning of the spec is the meaning Yosys' frontend and
  lowering give it. `x` sources other than the four listed in Section 1 (e.g. `**` with a
  negative exponent) take Yosys' value and are not freed.
- **The glue.** The miter text and the port check are `verify.py` code. `check_cert.py`
  recomputes them with the same code.
- **The spec's intent**, and anything cosim found. Cosim results are recorded only as the funnel
  verdict in `certificate.json`.
- **Malicious binaries.** `yosys`, `cadical` and the rest run as the same user and could rewrite
  anything, including `verify.py`. Hash pinning catches a solver that alters its inputs, not a
  hostile system. Re-run `check_cert.py` elsewhere with pinned tools if that matters.
- **Unused free inputs.** The AIG has more inputs than the spec. The extra ones are the `x`
  initial values of function temporaries that Yosys creates when it inlines `sat()`/`mx()` in
  `impl.v`. On all 36 accepted layouts none of them is in the output cone (`cone_inputs` =
  number of spec inputs). They are universally quantified, so they can only make the claim
  stronger.

## 6. Findings made while rebuilding the stage

1. **Vacuous certificates (old path).**
   - ABC `strash; write_cnf` is a cut-based mapper, and Yosys `opt` ran before it. Together they
     decided small miters before the SAT solver did.
   - NOT had 0 AND gates (CNF 3/2, 5-byte DRAT); and2/cand_comparator and imply2/seed had
     `p cnf 5 3`.
   - Now the smallest certificate is NOT with 84 ANDs, 86/254 CNF and a 133-lemma LRAT proof.
   - No accepted certificate is trivial: the output is never constant, every AND gate is in the
     output cone, and unit propagation never refutes the CNF.
2. **lrat-check is unsound** (drat-trim 2e3b2dc0).
   - An empty lemma with no hints passes its RAT branch, because the "pivot" 0 never occurs.
   - So `k 0 0` verifies any CNF, satisfiable ones included. So does `k 0 h 0` whenever clause `h`
     is a unit clause, and clause 1 of every CNF that `aig2cnf.py` writes is one. Shown on the
     and2 mutant's satisfiable miter.
   - A hint beyond the last clause id crashes it.
   - Fix: `rup_check` is mandatory, and `cake_lpr` was used when present. Since the mandatory-checker
     change (section 7) `cake_lpr` is required as well.
   - Adversarial case *forged LRAT proof (lying solver)*: before the fix, ACCEPT.
3. **The solver could replace the CNF.** The checkers re-read `miter.cnf` after CaDiCaL ran.
   Bound files are now pinned by hash before the solver starts. Adversarial case *solver rewrites
   the CNF it was given*: before, ACCEPT.
4. **The stale-certificate regression test was vacuous.**
   - `run_adversarial.py` ran the first job in `work` and the rerun in `work/k`, so the rerun
     never saw a stale file. With `clean()` deleted, the old suite still passed 16/16.
   - Now both runs share one `--keep` directory, and the first run must ACCEPT and leave a
     `certificate.json`.
   - The stub is `cadical` = `exit 20`: it claims UNSAT and writes no proof.
   - With `clean()` and the per-step deletion removed, this case now fails, as it should.
5. **Division by zero was a false ACCEPT with a valid certificate** (old path too).
   - Spec `divzero.v` computes `4 % 0` on the all-zero input of and24, which is `x` in Verilog.
   - Yosys `sat` and techmap both use a fixed value that matches the layout, and cosim's random
     vectors miss that input.
   - Fixed by `divzero_map.v` in the certify stage. Case *division by zero in spec*.
6. **The prove stage alone would accept two malformed specs, and certify is what rejects them.**
   - *Combinational loop in spec* (`loop_spec.v`): no fixpoint, so no counterexample. The proof
     holds vacuously. `check -assert` rejects it.
   - *x from an out-of-range index* (`oob_x.v`): the x arises inside `$shiftx`, where
     `setundef` cannot reach it. The second `setundef` frees it and the CNF becomes SAT.
   - The old path also rejected both, but only because `write_aiger` refused them.
   - Both are regression cases now, so a future `opt` in the certify script cannot silently
     turn them into don't-cares.
7. `cake_lpr` exits 0 even when it rejects a proof, and so does lrat-check on some errors
   (e.g. `usage`). Verdicts are read only from exact stdout lines.
8. At a36874a8, `basis_ffi.c` does not match the repository's own `cake_lpr.sha256` (the other
   three files do). The list of hashes was apparently not updated when the wrapper changed on
   22 Jul 2026.

## 7. cake_lpr

This was time-boxed. On this Apple M4 (macOS, Apple clang), the following builds a native arm64
binary in a few seconds:

```
git clone https://github.com/tanyongkiam/cake_lpr && git checkout a36874a8 && make cake_lpr_arm8
```

No x86 emulation was needed. The binary:
- accepts the example and all 36 LRAT proofs of the accepted layouts (`s VERIFIED UNSAT`,
  6–70 ms each);
- rejects `k 0 0` ("pivot must be non-zero") and out-of-range hints ("clause index unavailable").

`make cake_lpr` builds it into `third_party/cake_lpr/`, and `make setup` builds it too. `verify.py` and
`check_cert.py` read it from there, or from `$CAKE_LPR`, and reject a proof when it is missing. Until
2026-09-29 it was optional, and `make check` ran without it in the early epochs. The measurements below used
a build in a scratch directory.

## 8. Measurements (2026-09-28, Apple M4)

This table covers the 36 accepted layouts that existed when the certify stage was rebuilt (the 34
original ones plus `and2/cand_hillclimb` and `or17/cand_hillclimb`) and their 12 mutants. The 8
arithmetic circuits added later (add4..add15, eq8..eq16, mul2) are in `results/bench.json`: all 44
accepted certificates there were verified by rup_check, lrat-check and cake_lpr; the largest is add15
(54,911 variables, 154,379 clauses, 4.3 MB LRAT).
- Every accepted certificate is verified by rup_check, lrat-check and cake_lpr, and passes a full
  `check_cert.py`.
- Every mutant is REJECTed at `prove` first; its certify stage finds the CNF satisfiable.
- "unused" counts the AIG inputs outside the output cone (Section 5).
- The last column is the old ABC/DRAT certificate from `results/bench.json`.

| layout | verdict | AIG ANDs | AIG inputs: spec + unused | CNF vars / clauses | LRAT bytes (lemmas) | certify s | before: ABC CNF, DRAT bytes |
|---|---|--:|--:|--:|--:|--:|--:|
| and2/seed | ACCEPT | 496 | 2 + 28 | 527 / 1490 | 22329 (609) | 0.21 | 9/20, 20 |
| and2/cand_comparator | ACCEPT | 233 | 2 + 12 | 248 / 701 | 10504 (338) | 0.22 | 5/3, 5 |
| and2/cand_hillclimb | ACCEPT | 233 | 2 + 12 | 248 / 701 | 10504 (338) | 0.16 | (new layout) |
| and2/mutants/long_side_wire | REJECT | 369 | | 392 / 1109 | SAT | 0.16 | SAT |
| and24/seed | ACCEPT | 6055 | 24 + 468 | 6548 / 18167 | 282731 (4552) | 0.80 | 130/420, 902 |
| and24/mutants/no_repeater_0 | REJECT | 4540 | | 4913 / 13622 | SAT | 0.37 | SAT |
| and24/mutants/no_repeater_1 | REJECT | 2777 | | 3130 / 8333 | SAT | 0.33 | SAT |
| and24/mutants/no_repeater_2 | REJECT | 1758 | | 2171 / 5276 | SAT | 0.38 | SAT |
| and32/seed | ACCEPT | 8074 | 32 + 628 | 8735 / 24224 | 382567 (6038) | 0.90 | 184/602, 1536 |
| and32/mutants/no_repeater_0 | REJECT | 6559 | | 7100 / 19679 | SAT | 0.47 | SAT |
| and32/mutants/no_repeater_1 | REJECT | 4796 | | 5317 / 14390 | SAT | 0.43 | SAT |
| and32/mutants/no_repeater_2 | REJECT | 3033 | | 3554 / 9101 | SAT | 0.45 | SAT |
| and32/mutants/no_repeater_3 | REJECT | 1766 | | 2327 / 5300 | SAT | 0.46 | SAT |
| c17/seed | ACCEPT | 3785 | 5 + 256 | 4047 / 11357 | 181296 (3478) | 0.44 | 24/70, 132 |
| c17/cand_comparators | ACCEPT | 1200 | 5 + 88 | 1294 / 3602 | 60058 (1426) | 0.30 | 44/149, 168 |
| dec2to4/seed | ACCEPT | 1807 | 2 + 112 | 1922 / 5423 | 96545 (2549) | 0.31 | 10/21, 26 |
| dec2to4/cand_comparators | ACCEPT | 883 | 2 + 48 | 934 / 2651 | 46599 (1259) | 0.35 | 18/52, 51 |
| full_adder/seed | ACCEPT | 4583 | 3 + 324 | 4911 / 13751 | 284887 (6417) | 0.61 | 29/96, 102 |
| full_adder/cand_comparators | ACCEPT | 1780 | 3 + 148 | 1932 / 5342 | 94799 (2122) | 0.34 | 63/224, 204 |
| half_adder/seed | ACCEPT | 2006 | 2 + 140 | 2149 / 6020 | 105319 (2792) | 0.33 | 14/41, 39 |
| half_adder/cand_comparators | ACCEPT | 917 | 2 + 68 | 988 / 2753 | 49714 (1311) | 0.23 | 12/38, 33 |
| imply2/seed | ACCEPT | 442 | 2 + 28 | 473 / 1328 | 21162 (619) | 0.20 | 5/3, 5 |
| imply2/cand_levers_on_blocks | ACCEPT | 170 | 2 + 12 | 185 / 512 | 7343 (249) | 0.25 | 8/19, 17 |
| maj3/seed | ACCEPT | 1375 | 3 + 108 | 1487 / 4127 | 64808 (1533) | 0.37 | 20/63, 87 |
| maj3/cand_comparators | ACCEPT | 938 | 3 + 68 | 1010 / 2816 | 47863 (1249) | 0.36 | 48/175, 156 |
| maj3/cand_hillclimb | ACCEPT | 938 | 3 + 68 | 1010 / 2816 | 47815 (1251) | 0.32 | 48/175, 156 |
| mux2/seed | ACCEPT | 1091 | 3 + 76 | 1171 / 3275 | 56069 (1470) | 0.28 | 15/40, 45 |
| mux2/cand_comparators | ACCEPT | 510 | 3 + 36 | 550 / 1532 | 25019 (655) | 0.27 | 31/103, 71 |
| nand2/seed | ACCEPT | 469 | 2 + 28 | 500 / 1409 | 22831 (668) | 0.28 | 9/20, 20 |
| nand2/cand_levers_on_blocks | ACCEPT | 197 | 2 + 12 | 212 / 593 | 8638 (292) | 0.20 | 8/19, 17 |
| not/seed | ACCEPT | 84 | 1 + 0 | 86 / 254 | 3809 (133) | 0.15 | 3/2, 5 |
| not/cand_lever_on_block | ACCEPT | 84 | 1 + 0 | 86 / 254 | 3809 (133) | 0.16 | 3/2, 5 |
| or17/seed | ACCEPT | 3772 | 17 + 328 | 4118 / 11318 | 190388 (4360) | 0.67 | 137/484, 619 |
| or17/cand_folded | ACCEPT | 3745 | 17 + 328 | 4091 / 11237 | 208588 (5121) | 0.57 | 160/561, 1154 |
| or17/cand_hillclimb | ACCEPT | 3745 | 17 + 328 | 4091 / 11237 | 208387 (5117) | 0.49 | (new layout) |
| or17/mutants/no_repeater | REJECT | 2861 | | 3127 / 8585 | SAT | 0.34 | SAT |
| or24/seed | ACCEPT | 5190 | 24 + 460 | 5675 / 15572 | 253438 (5515) | 0.58 | 182/620, 687 |
| or24/mutants/no_repeater_0 | REJECT | 3089 | | 3382 / 9269 | SAT | 0.29 | SAT |
| or32/seed | ACCEPT | 6857 | 32 + 612 | 7502 / 20573 | 393084 (9402) | 0.72 | 250/839, 1705 |
| or32/mutants/no_repeater_0 | REJECT | 4314 | | 4727 / 12944 | SAT | 0.41 | SAT |
| or32/mutants/no_repeater_1 | REJECT | 3097 | | 3650 / 9293 | SAT | 0.56 | SAT |
| xnor2/seed | ACCEPT | 1288 | 2 + 96 | 1387 / 3866 | 66940 (1774) | 0.35 | 12/30, 42 |
| xnor2/cand_comparators | ACCEPT | 770 | 2 + 52 | 825 / 2312 | 39019 (1075) | 0.24 | 11/29, 36 |
| xnor2/cand_hillclimb | ACCEPT | 770 | 2 + 52 | 825 / 2312 | 39087 (1071) | 0.24 | 11/29, 36 |
| xor2/seed | ACCEPT | 1261 | 2 + 96 | 1360 / 3785 | 65800 (1747) | 0.25 | 12/30, 42 |
| xor2/cand_agent | ACCEPT | 825 | 2 + 60 | 888 / 2477 | 40644 (1130) | 0.23 | 24/76, 66 |
| xor2/cand_comparators | ACCEPT | 743 | 2 + 52 | 798 / 2231 | 37110 (1032) | 0.38 | 12/34, 33 |
| xor2/cand_hillclimb | ACCEPT | 743 | 2 + 52 | 798 / 2231 | 37320 (1028) | 0.24 | 12/34, 33 |

Certify step times across the accepted layouts:

| Step | Time |
|---|---|
| Yosys | 0.04–0.43 s |
| aig2cnf | 0.05–0.10 s |
| CaDiCaL | ≤ 0.04 s |
| rup_check | ≤ 0.12 s |
| lrat-check | ≤ 0.05 s |
| cake_lpr | ≤ 0.07 s |

On the new wide adders the certify stage takes 6–9 s: add15 has 51k ANDs and a 4.3 MB LRAT proof.

The certificate is larger than before because nothing is optimised away. For the same reason it
is no longer decided by a trusted optimiser.

## 9. The Lean stage (stage 6 of `verify.py`, since 2026-09-28 evening)

After `certify`, the funnel proves the same claim a second time, in Lean 4, and ACCEPT requires
that proof too. The stage works on the same copies in the work directory:

| # | Step | Output | Accepted only if |
|---|---|---|---|
| 1 | `tools/v2lean.py input_spec.v --top T` (Yosys on the spec alone, with this document's certify script minus model and miter; AIG → Lean) | `spec.lean` (`V2L.«T».spec`) | rc 0; canonical combinational AIG, 1-bit ports |
| 2 | `tools/graph2lean.py graph.json --spec-ref V2L.«T».spec --prelude spec.lean --route R --print-axioms` | `cert.lean` | rc 0 (same subset checks as graph2v.py) |
| 3 | `lake env lean cert.lean` (cwd `lean/`) | `lean.log` | rc 0, no error, no `sorry`; `#print axioms Generated.cert.certified` parsed; on route `kernel` no native axiom |

The theorem is `Generated.cert.certified : Implements layout V2L.«T».spec` (lean/README.md): the
ports agree, the layout is well formed and topologically ordered, and for every assignment of
the levers **and of the spec's undefined bits** every steady state lights the lamps as the spec
says. Route `kernel` (≤ 8 inputs, no undefined bits) evaluates all input vectors in the kernel
(axioms `propext`, `Quot.sound`); route `bv_decide` adds `Classical.choice` and bv_decide's
native-code axiom.

`certificate.json` gets a key `lean`: `proved`, `route`, `axioms`, the theorem, the sha256 of
`spec.lean` and `cert.lean`, and the AIG size of the spec (port inputs, free inputs, AND gates).
`check_cert.py` does not re-run Lean (re-check: `cd lean && lake env lean <work>/cert.lean`); the
list of files it binds is unchanged. `tool_versions` now also records the sha256 of v2lean.py
and graph2lean.py and the Lean toolchain.

What the two routes share: the frontend reading of the spec (Yosys `read_verilog`, `proc`,
`techmap`, `aigmap`), the extraction (`rsv graph`), and the funnel glue. What they do not share:
the model (graph2v.py's Verilog vs. `Redstone/Semantics.lean`), the equivalence encoding (miter +
Tseitin CNF vs. `Implements`), and the checker (rup_check/cake_lpr vs. the Lean kernel, plus
Lean's compiled LRAT check on the `bv_decide` route).

Adversarial cases (tests/adversarial, measured with the stage in place). The stage runs wherever
the funnel gets past `ports`, like cosim, so every spec that reaches it gets a Lean counterpart:

| cases | first failing stage (unchanged) | lean stage |
|---|---|---|
| 3 unbuildable layouts, 5 bad port lists / sequential specs | extract, ports | does not run (no graph or no port match) |
| 7 wrong or ill-formed specs/layouts (name clashes, x, undriven, shadowing modules, out-of-range x, x / 0) | prove or certify | NOT PROVED: `decide` false (kernel route) or a counterexample (bv_decide route) |
| implicit net, combinational loop in the spec | prove, certify | NOT PROVED: v2lean.py rejects the spec (Yosys `-e` warning, `check -assert`) |
| 3 lying solvers (stale certificate, forged LRAT proof, rewritten CNF) | certify | PROVED (kernel route): layout and spec are right, the certificate is not; certify alone rejects, as these cases intend |
| `notdiv.v` (NOT through a divider), must ACCEPT | none | PROVED on the `bv_decide` route: the divide-by-zero rule gives the spec 16 undefined bits, and the proof shows that they never reach the output |

The Lean stage can only add a failure, never turn a required REJECT into an ACCEPT. On the 13
cases that reach it, its answer to "does the layout meet the spec?" is the right one: it fails
exactly on the 9 wrong or ill-formed specs, and it proves the 3 lying-solver cases and `notdiv`,
whose layouts do meet their specs.

## 10. Bundles: layer (A) with `cake_lpr` alone

A bundle is one directory that lets a third party check layer (A) of Section 1 with the verified
checker `cake_lpr` and `sha256sum`, without our Python, Yosys, MCHPRS or Lean. It is made from the
files of one `verify.py --keep` run of a layout that was accepted.

```
make bundle L=circuits/not/seed.rsl OUT=build/bundles          # one layout -> build/bundles/not__seed/
python3 tools/cert_bundle.py OUT_DIR A.rsl B.rsl [--spec S.v --top T]   # the same, several layouts
python3 tools/cert_bundle.py OUT_DIR --suite [--only 'add4*,xor2']      # every seed and candidate of circuits/*/
python3 tools/cert_bundle.py --suite --list                             # layout / spec / top triples, no run
python3 tools/cert_bundle.py OUT_DIR A.rsl --full                       # whole funnel first (Lean, cosim)
```

`--spec` defaults to `spec.v` next to the layout (`mutants/` maps to its parent) and `--top` to the first
module of the spec. A layout that is not accepted gets no bundle. The tool prints why (`verdict REJECT,
stage prove: counterexample: a=1`) and exits 1 when nothing was built. For each bundle it prints one
line: name, `miter.cnf` size (and clauses), `miter.lrat` size, verdict, and the result of running
`check.sh` when `cake_lpr` is available. It also writes `OUT_DIR/index.tsv` and `OUT_DIR/check_all.sh`.

**Verdict.** By default the bundle run uses `verify.py --certify-only` (an additive flag: stages 1-5
only, Lean/cosim/metrics skipped and listed in `certificate.json` under `funnel.skipped_stages`). Its
verdict is `PROOF-ACCEPT`, never `ACCEPT`. A `PROOF-ACCEPT` bundle proves layer (A) for that layout; it
is not a funnel acceptance in the sense of docs/RULES.md. Use `--full` for bundles that carry a real `ACCEPT`:
it runs `verify.py` without the flag (needs `lake`, iverilog and the rsv cosim) and takes longer.
`verify.py` without `--certify-only` behaves as before.

**Contents** (`ls` of `not__seed`, 15 files):

| File | What it is |
|---|---|
| `miter.cnf`, `miter.lrat` | the CNF (Tseitin encoding of `miter.aag`) and the CaDiCaL LRAT refutation of it |
| `input.rsl`, `input_spec.v` | the layout and the spec, the exact bytes that `verify.py` read |
| `graph.json`, `impl.v`, `miter.v`, `aiger.ys`, `divzero_map.v`, `miter.aag` | the derivation chain of layer (B) |
| `certificate.json` | as in Section 3; its `sha256` object binds the ten files above |
| `aig2cnf.py` | the encoder, for `check.sh --encoding` and for reading |
| `CHECKSUMS` | `sha256  name` for every other file (transport integrity, `check.sh`, `README.md` included) |
| `check.sh`, `README.md` | the checker script and the statement of what a pass means |

**Check.**

```
sh check.sh                      # hashes + cake_lpr; exit 0 iff verified
sh check.sh --encoding           # also: aig2cnf.py miter.aag is byte-identical to miter.cnf (needs python3)
CAKE_LPR=/path/to/cake_lpr sh check.sh
```

`check.sh` (POSIX sh; sha256sum or shasum, sed, grep, awk) does four things. (1) It requires that
`certificate.json` has exactly one top-level `sha256` object with the ten names of `verify.py` `BOUND`
and that every hash matches its file. (2) It checks `CHECKSUMS`. (3) With `--encoding` it checks the
CNF against the AIG. (4) It runs `cake_lpr miter.cnf miter.lrat` and requires the exact stdout line
`s VERIFIED UNSAT`, because `cake_lpr` exits 0 when it rejects. The last line is `RESULT: VERIFIED` or
`RESULT: NOT VERIFIED`. Exit status: 0 verified, 1 a check failed, 2 cannot run (no `cake_lpr`, no
hash tool). A missing `cake_lpr` is never a pass. `cake_lpr` builds with `make cake_lpr` (arm64 and
x86-64; both were used for the tests below).

**What a pass proves, and what it does not.** `check.sh` proves that `miter.cnf` has no model. That is
layer (A) of Section 1, provided `miter.cnf` is what `aig2cnf.py` makes of `miter.aag`: `miter.aag` has
output 0 on all inputs. It does not prove that `miter.aag` is the miter of `input.rsl` and
`input_spec.v`. That is layer (B), the derivation, and it needs the pinned tools:
`python3 tools/check_cert.py DIR` on the bundle directory re-derives every file (`make cert D=DIR`; run
on `not__seed`, it passes both layers). Plain `check.sh` reads `miter.aag` only for its hash, so a bundle whose
`miter.aag` was replaced and whose hashes were updated passes it; `--encoding` closes that gap
(`test_bundle.py` checks both). Nothing in a bundle covers timing, the agreement of the model with
vanilla Minecraft (cosim), or the Lean stage. `README.md` in each bundle says the same.

**Tamper test.** `python3 tools/test_bundle.py` (`make bundle-test`) builds the bundle of
`circuits/not/seed.rsl` in a scratch directory, copies it once per case, damages it and runs `check.sh`.
The result on 2026-09-29 was 21/21 cases as expected, on the Mac (arm64 `cake_lpr`) and on `the build host`
(x86-64 `cake_lpr`, `sh` = dash). `--bundle DIR` tests an existing bundle and needs only python3, sh and
`cake_lpr`.

| Case | Expected |
|---|---|
| one byte flipped in `miter.lrat`; in `miter.cnf`; one hex digit of `certificate.json`'s hash of either file; each again with `CHECKSUMS` regenerated | exit 1, `sha256` mismatch naming the file |
| a byte flipped in `miter.lrat` or `miter.cnf` with every hash updated; the proof replaced by `k 0 0`; an empty proof | exit 1, `cake_lpr did not print 's VERIFIED UNSAT'` |
| `certificate.json` without the entry for `miter.lrat`; `miter.lrat` or `CHECKSUMS` deleted; `README.md` changed | exit 1 |
| `cake_lpr` missing | exit 2 |
| a "checker" that prints nothing and exits 0 | exit 1 |
| control: the untouched bundle, with and without `--encoding` | exit 0 |
| `miter.aag` damaged, hashes updated | exit 0 without `--encoding` (the documented limit), exit 1 with it |

**Sizes** (measured 2026-09-29, seeds, `--certify-only`; xz is `tar` + `xz -6` of the directory):

| Layout | CNF clauses | `miter.cnf` | `miter.lrat` | directory | tar.xz |
|---|---|---|---|---|---|
| not | 254 | 2,566 | 3,809 | 31,416 | 11,568 |
| xor2 | 3,785 | 51,108 | 65,800 | 167,355 | 38,912 |
| full_adder | 13,751 | 201,786 | 284,887 | 626,177 | 117,140 |
| c17 | 11,357 | 165,446 | 181,296 | 461,216 | 87,620 |
| or17 | 11,318 | 164,978 | 190,388 | 459,564 | 89,116 |
| add4 | 41,327 | 659,300 | 811,916 | 1,871,649 | 307,176 |

Besides the CNF, LRAT, `miter.aag` and `graph.json`, a bundle holds about 22 KB (scripts,
`certificate.json`, `README.md`, the small Verilog files). The 14 bundles of the suite run over these six
circuits (the six seeds and the candidates of not, xor2, c17, full_adder and or17) come to 1.78 MB of CNF
plus 2.23 MB of LRAT, 5.3 MB as directories and 1.02 MB as 14 separate tar.xz files.

**A release archive of all accepted layouts is realistic.** For the 44 ACCEPT layouts in
`results/bench.json` (which include add8, add12 and add15, the largest) the LRAT proofs total 16.4 MB and,
from the clause counts (about 15 bytes per clause; this estimate is 2 to 8% high on the layouts measured
above), the CNFs about 12 MB, so about 39 MB as directories and about 7 MB as tar.xz (19% of the directory
size, as measured above). The largest bundle, add15, has 4.3 MB of LRAT and roughly 2.6 MB of CNF. The 18
seeds that `bench.json` lacks (`add*_cla`, `add*_ks`, `alu4/8`, `mul3/4` variants, `sevenseg*`) were not
built, so their sizes are unmeasured. If they are like the plain adders, all 62 seeds and candidates
come to roughly 20 MB as tar.xz files (a guess, not a measurement), still small. The certify stage of
the 44 takes 23 s in all (`bench.json`); the extraction and prove stages come on top. Should size
matter, `miter.cnf` (about 40% of the CNF+LRAT bytes) could be left out of an archive and recreated with
`aig2cnf.py miter.aag`, but then `check.sh` fails until it is put back: it is bound by
`certificate.json`.
