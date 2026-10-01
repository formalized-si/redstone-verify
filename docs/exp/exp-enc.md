# EXP-ENC: a second, independently written Tseitin encoder

Status: run on 2026-09-29. Results: `results/exp_enc/summary.md` and `summary.json` (raw JSON next to them).

## Question

A reviewer called the 110-line Python encoder `tools/aig2cnf.py` "the weak link" of the certificate:
if it mis-encodes the AIG, a correct LRAT proof refutes the wrong formula. This experiment writes a
second encoder from the public definitions alone (`tools/indep_enc/aig2cnf.rs`, one Rust file, no
crates, `rustc -O`) and checks that the two encoders agree on every real miter the project has.

Independence rule that was followed: `tools/aig2cnf.py`, the bundle copies of it, and the `parse()`
function used by `tools/baselines.py`, `hardmiters.py` and `check_cert.py` were not read before the
encoder was written, tested and committed. `miter.aag` files are data and were read. The shipped
files were compared with the encoder only after that commit. The Python encoder was only ever RUN
(as a subprocess, on `miter.aag`), never read.

Disclosure of one leak: before the design decisions were fixed I saw, by accident, the first twelve
lines of one shipped `miter.cnf` (`results/bundles_example/and2__seed`). The default layout of the
independent encoder does not follow what I saw where the brief said otherwise (constants have no
variable, `V = M`). The optional `--const-var` layout was added after the comparison and copies the
convention described in `docs/CERTIFICATE.md` (Section 2) on purpose; it is not independent.

## Results

Numbers as of the run; `results/exp_enc/summary.md` is the authoritative, regenerated copy.

| item | result |
|---|---|
| bundles compared (`~/wt/bundle/results/bundles`, all ACCEPT) | 62 |
| independent CNF equal to shipped `miter.cnf` after eliminating the shipped constant variable `M+1` (sets of clauses) | 62 of 62 |
| independent CNF byte-identical to shipped, default layout | 0 of 62 (expected, see "Two layouts") |
| independent encoder in `--const-var` layout byte-identical to shipped | 62 of 62 |
| unequal | 0 |
| shipped `aig2cnf.py` re-run on `miter.aag` reproduces the shipped `miter.cnf` | 62 of 62 |
| CaDiCaL LRAT on the INDEPENDENT CNF, then `cake_lpr`: `s VERIFIED UNSAT` | 62 of 62 |
| negative control: same LRAT against the CNF minus its goal unit clause, `cake_lpr` must reject | 62 of 62 rejected |
| refuted miters (real SAT miters from the 116 mutants in `circuits/*/mutants/`) | 116 |
| ... equal after eliminating the constant variable | 116 of 116 |
| ... CaDiCaL SAT on the independent CNF, SAT model evaluated on the AIG: output is 1 and every AND variable equals its value | 116 of 116 |
| random AIGs (3..12 inputs, 0..60 ANDs), brute force over all inputs + CaDiCaL equivalence + per-input forcing checks, for the independent encoder, its `--const-var` mode and the shipped encoder | 3000 each, 0 failures |
| random AIGs: independent vs shipped | 3000 normalized-equal, `--const-var` vs shipped 3000 byte-identical |
| broken copies of the encoder that the random test detects (dropped clause, wrong sign, swapped constants, off-by-one variable, ...) | 11 of 11 |
| bug mutants of a CNF that `cnf_equal.py` detects (drop / flip sign / swap variables / duplicate clause / change unit / ...) | 4362 of 4362, 0 missed, 0 false alarms on reorderings |
| golden outputs (hand-derived), rejected malformed inputs, byte-flip fuzz | 18 (+5) golden, 46 rejected, 3000 fuzz, 0 crashes |
| encoder time, all 62 bundles, best of 3, process start included | Rust 0.50 s, Python 5.08 s in total (median 11.3x); largest CNF (mul4, 3.6 MB) 0.03 s vs 0.30 s |
| total CNF size, all 62 bundles | independent 39.4 MB / 2.54 M clauses; shipped 49.7 MB / 2.98 M clauses |
| the 3 sample bundles in `results/bundles_example` (run on the Mac, same three names as in the 62) | 3 of 3 normalized-equal, 3 of 3 `--const-var` byte-identical, 3 of 3 `s VERIFIED UNSAT`, negative control 3 of 3 rejected |
| encoder time, 116 refuted miters | Rust 1.68 s, Python 16.5 s in total (median 9.9x); 145 MB independent vs 183 MB shipped |

The size difference is entirely the constant handling. About 40% of the AND gates of a Yosys miter have
a constant operand (`64 5 0`). The shipped encoder keeps all 3 clauses of such a gate and refers to the
constant through variable `M+1`; the independent encoder substitutes the constant, which drops or
shortens clauses. The LRAT proofs on the independent CNFs are consequently also smaller
(e.g. and2: 585 vs 990 lines).

Timing caveat: the box (32 vCPU) was shared with other jobs (load average 8..12) and the runs include
process start-up. The ratio is indicative only; it is not a benchmark.

## Two layouts, and a difference between the brief and the shipped encoder

The brief defined the CNF as `p cnf M C` with constants referring to no variable. The shipped encoder
(and `docs/CERTIFICATE.md`, Section 2) uses variables `1..M+1`, where `M+1` is a constant-false
variable forced by a first unit clause `-(M+1)`, three clauses per AND with nothing simplified
(`3A + 2` clauses), and the output unit clause last. This is a documented convention, not an encoder
bug, but it means the two files can never be byte-identical or even the same clause multiset in the
default layout. The comparison therefore uses four levels (`tools/indep_enc/cnf_equal.py`):

1. `exact`: same header, same clauses in the same order and literal order.
2. `multiset`: same header, same multiset of clauses (order-only differences).
3. `dedup_set`: same set of clauses (repeated clauses and literals ignored), header ignored.
4. `normalized`: equal as sets of clauses after eliminating the shipped constant variable: every clause
   containing `-(M+1)` (that includes the first unit clause) is dropped, the literal `M+1` is deleted from
   the others, tautologies are dropped, repeated literals collapse, repeated clauses count once.

Result: level 4 holds for 62 of 62 bundles, and for every random AIG. Level 4 is a set comparison, so
it cannot see a duplicated clause; a duplicated clause cannot change satisfiability, and the
`test_cnf_equal.py` mutation test shows that levels 1 and 2 do see it.

To get a byte-for-byte comparison anyway, the encoder has `--const-var`, which writes the shipped
layout mechanically. It agrees with the shipped files on 62 of 62 bundles. That is weaker evidence
than level 4 because that layout was written after looking at the shipped files and the
documentation, but it is a strong regression check: any change of `aig2cnf.py` shows up as a byte
difference against a program that was checked by the tests below.

## Design choices of the independent encoder (D1-D8, also in the header of `aig2cnf.rs`)

- D1 Clause order: for every AND in file order `(-l r0)`, `(-l r1)`, `(l -r0 -r1)`, literals in that
  order; then the goal clause. Nothing is sorted or renumbered; AIGER variable `v` is DIMACS variable `v`.
- D2 Constants have no variable: in each generic clause a literal that is the constant true makes the
  clause satisfied (dropped), a constant-false literal is deleted from the clause.
- D2b Degenerate gates without constants: a repeated literal in a clause is written once, a tautologous
  clause is dropped, a clause identical to an earlier clause of the same gate is dropped
  (`x & x` gives 2 clauses, `x & -x` gives 2 clauses).
- D3 Goal clause: the unit clause on the output literal, last. Output constant true asserts nothing,
  output constant false writes the empty clause (neither can occur in a real miter).
- D4 Symbol lines (`i<n> name`, `o<n> name`) are validated and ignored; a line `c` starts the comment
  section, which is skipped unread.
- D5 Rejection: message `aig2cnf: <reason>` on stderr, exit status 1, and the output file is removed
  so a stale CNF cannot be mistaken for the result. Usage error (argument count, `IN == OUT`): exit 2.
  46 malformed inputs are tested (bad header, `L != 0`, `O != 1`, `M != I + A`, odd or duplicate inputs,
  an AND whose lhs is odd, out of range or defined twice, an operand or output literal above `2M+1`, a
  cycle, missing or extra lines, malformed symbol lines, ...), plus a byte-flip fuzz.
- D6 Tokens are separated by spaces or tabs; a trailing CR is ignored. (The shipped encoder rejects CR;
  the accepted languages differ there, which is harmless for the comparison.)
- D7 `M < 2^30`, so every DIMACS integer fits an `i32`.
- D8 `--const-var`, see above.

## How to rerun

On a machine with `rustc`, `python3`, `cadical`, `yosys`, the built `rsv` and `third_party/cake_lpr`
(all of `make setup`); the whole thing needs about ten minutes on a 32-core box:

```
tools/indep_enc/run_all.sh                    # everything, writes results/exp_enc/*
```

The individual steps of that script, with the commands used for the committed results:

```
python3 tools/indep_enc/test_reject.py --json results/exp_enc/reject.json
python3 tools/indep_enc/test_cnf_equal.py --json results/exp_enc/cnf_equal_mutation.json
python3 tools/indep_enc/test_random.py --n 3000 --seed 1 --jobs 3 --shipped tools/aig2cnf.py \
        --json results/exp_enc/random.json
python3 tools/indep_enc/test_random_power.py --n 300 --json results/exp_enc/random_power.json
python3 tools/indep_enc/make_refuted.py build/exp_enc_refuted --jobs 3 --json results/exp_enc/refuted_gen.json
python3 tools/indep_enc/run_all.py --group accepted:$HOME/wt/bundle/results/bundles --jobs 3 \
        --out results/exp_enc/run_all_accepted.json
python3 tools/indep_enc/run_all.py --group refuted:build/exp_enc_refuted --jobs 5 \
        --out results/exp_enc/run_all_refuted.json
python3 tools/indep_enc/summarize.py --dir results/exp_enc
```

The Mac run on the 3 sample bundles (a few seconds; this produced `results/exp_enc/run_all_examples.json`):
`python3 tools/indep_enc/run_all.py --group examples:results/bundles_example --out
results/exp_enc/run_all_examples.json --cake third_party/cake_lpr/cake_lpr`.

Single comparison of two CNFs: `python3 tools/indep_enc/cnf_equal.py A.cnf B.cnf [--false-var-b M+1]`
(exit 0 exact, 1 multiset, 2 weaker or different, 3 unreadable).

Files (all new, under `tools/indep_enc/`): `aig2cnf.rs` (the encoder), `common.py` (DIMACS reader/writer,
random AIG generator and evaluator, CaDiCaL wrapper), `cnf_equal.py` and `test_cnf_equal.py`
(equality checker and its mutation test), `test_random.py` and `test_random_power.py` (random AIGs and
the test of the test), `test_reject.py` (golden, rejection, fuzz), `make_refuted.py`, `run_all.py`,
`run_all.sh`, `summarize.py`.

## What the tests do

- `test_random.py`: for each random AIG, each CNF is checked three ways without looking at how it was
  made. (i) Brute force over all 2^n inputs, bit-parallel with Python integers: with every AIG variable
  set to its evaluated value the CNF is satisfied exactly on the inputs where the output is 1.
  (ii) CaDiCaL: SAT iff some input makes the output 1, and the model restricted to the AIG variables
  is the evaluation of its own input vector. (iii) Up to 3 inputs with output 1 and 3 with output 0:
  CNF plus inputs is SAT iff the output is 1, and when SAT no AIG variable can differ from its evaluated
  value. Check (iii) is what a weakened encoding (a dropped clause) cannot survive.
- `test_random_power.py` compiles 11 deliberately broken copies of the encoder and requires
  `test_random.py` to fail on each of them (and to pass on the unmodified source).
- `test_cnf_equal.py` injects 11 kinds of bug into 9 base CNFs (three real miters, six random AIGs) and
  requires `cnf_equal.py` to flag each mutant that is really different; benign reorderings must not be
  flagged. The ground truth is a naive oracle independent of `cnf_equal.py`.
- `run_all.py`, for each real case: encode, compare at all levels, CaDiCaL with `--lrat --no-binary`,
  `cake_lpr`, verdict by the exact stdout line (`cake_lpr` exits 0 even when it rejects). For SAT
  (refuted) cases the model is evaluated on the AIG by an evaluator written for the test.

## What this does and does not show

It shows that two encoders written separately agree on every real miter the project has, 62 accepted
and 116 refuted ones, and on 3000 random AIGs; that every accepted miter's independent CNF is
refuted by an LRAT proof that the verified `cake_lpr` accepts; and that the tests would catch the
mistakes a Tseitin encoder can plausibly make.

It does not remove anything from the trusted base:
- Both encoders start from the same statement of Tseitin (`l <-> a & b`, three clauses) and the same
  AIGER convention, and both were written by the same team. A shared misunderstanding of the AIGER
  format or of what `miter.aag` means would be shared. The random tests check the CNFs against an
  evaluator that was also written by this team.
- The Yosys export (`aiger.ys` and Yosys 0.64 itself), the `miter_text` function that builds
  `miter.v`, and the semantics of `tools/graph2v.py` are exactly as trusted as before. This experiment
  starts at `miter.aag` and says nothing about how it was produced or whether it is the right miter.
- Agreement on 62 bundles is agreement on 62 inputs. The independent encoder is small and
  was tested against random and malformed inputs, but it is new code. Its use would be to run it as a
  cross-check next to the Python encoder (a certificate whose independent CNF also verifies in
  `cake_lpr`, or whose two encodings are equal at level 4), not to replace it.
- `--const-var` reproduces the shipped bytes because it was modelled on the documented layout; that
  agreement is a regression check, not independent evidence.
- The `normalized` level compares sets of clauses and ignores the header and repeated clauses.

## Things that did not work or need care

- The brief's definition (`V = M`) and the shipped layout (`V = M+1`) differ; see above. No CNF
  produced by the two encoders is equal at levels 1-3, so a byte-for-byte check needs `--const-var`.
- The build directory is per platform (`build/indep_enc/<OS>-<arch>/aig2cnf`) because the worktree is
  rsync'ed between a Mac and the Linux box; an early run picked up the Mac binary on the box and failed
  with "Exec format error".
- Timing on the shared box is noisy; use the ratio only as an order of magnitude.
- No accepted bundle is refuted. The refuted miters come from `make_refuted.py`, which runs
  `tools/verify.py --certify-only --keep` on every mutant; the certify stage runs even though the
  prove stage has already rejected the mutant, and leaves `miter.aag` and the shipped `miter.cnf`.
  All 116 mutants report `REJECT`; running `make_refuted.py` a second time into a fresh directory gave a
  byte-identical tree (`diff -rq`), so the refuted inputs are reproducible.
- `make_refuted.py` first recorded the layout path instead of the verdict in `refuted_gen.json` (a
  parsing slip in the report only, not in the inputs); fixed, and the file was regenerated.
