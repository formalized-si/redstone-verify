# EXP-MUL: does certified proof time grow with 2^n? (multiplier miters)

Answers review point W1 (docs/REVIEWS.md): the claim "certified proof time does not grow with 2^n" had no
data behind it for multipliers. This experiment measures it on the same miters as `results/hardmiters/`.
Everything below is measured (label: measured). Extrapolations are marked as such.

Integration status (2026-09-29): recovered from uncommitted files of a work tree. All 123 jobs in the driver's default full plan have records:
80 SAT runs (72 certificate runs and 8 solver-only repeats), 32 enumerations and 11 ABC runs.
Two additional ABC runs at n=11 are also present, together with 33 preparation records.
The first local snapshot lacked star n=12 and solo/parallel calibration. A subsequent read of
the original, idle the build host host recovered 21 additional raw records: one preparation record and
20 SAT records. `remote_recovery.json` records their hashes. These include all three star/Wallace
seeds at n=12 (timeouts), seed 0 at n=13 (timeouts), three array seeds at n=13 and 15, and six
solo/parallel calibration records. This is archive recovery and report regeneration, not a new run.
`results/exp_mul/recovery.json` records hashes of the recovered snapshot. The historical
`env.json` has empty `git_rev` and `abc` fields, so it does not establish the exact run-time
driver revision or ABC version. The snapshot hashes do not repair that provenance gap.

Files: `tools/exp_mul.py` (driver), `results/exp_mul/` (`env.json`, `prep/`, `enum/`, `sat/`, `abc/` one JSON per
run, `table.md` the table, `fits.md` and `fits.json` the growth fits and noise figures).

## Result in five lines

1. Against a specification of a different architecture (`a * b` and Wallace, layouts mul5..mul11, 10 to 22
   inputs) CaDiCaL time and LRAT size grow exponentially. Star (`a * b`): 48 s at 18 inputs, 241 s at 20,
   1825 s at 22 (median of 3 seeds); LRAT 0.8, 3.8, 15.8 GB. Fitted growth over 18 to 22 inputs: 2^1.32 per
   input (95% CI +-0.08) for star, 2^1.19 (+-0.27) for Wallace. The local slope keeps rising (star: 0.6 at
   14 to 16 inputs, 1.0 at 16 to 18, 1.5 at 20 to 22), so the fit does not bound later growth.
2. The three checkers exhibit approximately linear empirical scaling with proof size. Log-log slope of check time against LRAT size
   over 72 to 78 proofs (excluding calibration): rup_check 1.00, lrat-check 0.95, cake_lpr 0.86. About 160 s/GB (rup_check),
   13 to 15 s/GB (lrat-check), 40 to 70 s/GB (cake_lpr). Certification time grows with the proof, and the
   proof grows exponentially against these specifications.
3. Against the layout's own architecture (array spec, same layouts, 10 to 32 inputs) CaDiCaL time is nearly
   flat: 2.0 s at 10 inputs, 10.4 s at 22, 20.0 s at 32 (proof 0.04, 0.18, 0.30 GB). Fitted growth 2^0.16 per
   input (+-0.01, R^2 0.94, 10 to 32 inputs). This tracks the miter size (about n^2 gates), not 2^n.
4. Full bit-parallel enumeration of the same miters grows 2^1.11 per input (+-0.02, 18 to 32 inputs) with a
   tiny constant: 2.2 s at 22 inputs, 539 s at 30, 2471 s at 32 (CPU seconds, one core). It is faster than
   CaDiCaL plus cake_lpr against the star and Wallace specs at every measured size, from 10 inputs (0.2 s
   against 5.7 s) to 22 inputs (2.2 s against 2472 s). Against the array spec it wins up to 24 inputs
   (6.6 s against 22.8 s) and loses at 26 inputs (29.8 s against 24.9 s) and 28 inputs (128 s against 47.6 s).
5. Enumeration is not a certificate and visits an exponential number of inputs; its measured time slope is 1.1.
   No measurements at 40 inputs are present. The fitted growth rates do not bound extrapolated running times.

The supported result for the paper: certification cost depends strongly on the specification architecture.
For star and Wallace, enumeration is faster over the measured comparison range of 10 to 22 inputs.
Enumeration alone reaches 32 inputs (41 min); there is no completed star/Wallace certificate above
22 inputs in this archive, so a measured comparison beyond that range is unavailable. These fits
describe this campaign, not an asymptotic complexity guarantee.

## What was run

Miters. Layout `mulN` (N x N, from `tools/gen_mul.py`, sha256 identical to `results/hardmiters/`; the field
`layout_sha256_same_as_hardmiters` in `prep/*.json`) against three frozen specs: `circuits/mulN` (`a * b`, "star"),
`circuits/mulN_wallace`, `circuits/mulN_array` (the layout's own architecture, the control). Miter build is the
funnel's own `hardmiters.prepare` (rsv graph, graph2v.py, `verify.miter_text`, unoptimised Yosys AIGER, `aig2cnf.py`
Tseitin CNF). Nothing frozen is touched. The unoptimised miter has 115k AND gates already at 5x5 and 1.36M at 16x16.

| what | sizes (inputs = 2n) |
|---|---|
| CaDiCaL + 3 checkers, star and Wallace | n = 5..11 (10..22 inputs) |
| CaDiCaL + 3 checkers, array | n = 5..16 (10..32 inputs) |
| CaDiCaL censored runs, star and Wallace | n = 12, seeds 0..2; n = 13, seed 0; all hit the 3600 s CPU cap |
| full enumeration | star n = 5..16 (10..32 inputs), Wallace and array n = 5..14 (10..28) |
| ABC `&cec -m` | star and Wallace n = 7..11, array n = 8, 10, 12 |

Method (b), 3 seeds. `cadical --lrat --no-binary -q --seed=S` with S = 0, 1, 2, single thread, then `rup_check`
(own Python checker), `lrat-check` (drat-trim, unsound, needs `c VERIFIED`) and `cake_lpr` (verified, needs `s VERIFIED UNSAT`)
on the same LRAT. Each step: 3600 s CPU cap (RLIMIT_CPU) and 90 GB address space. `rup_check` reads the proof into
memory (about 6x its size), so it was skipped above 5 GB: the star and Wallace n = 11 rows have no `rup_check`
(marked "3 not run"). All finished proofs at all sizes were accepted by `lrat-check` and `cake_lpr` (no failed
check). Proofs above 1 GB are checked one at a time (`BigLock`) because of memory. LRAT files are deleted after checking.

Method (a), enumeration. The evaluator behind `tools/baselines.py`: strash, cone of influence, `BitSim`
(numpy, 2^14 words per chunk), all 2^inputs vectors, `stop_first=False`, every run reported "no counterexample
found" (`ok` in `enum/*.json`). `total` is the whole CPU time of the run (parse, strash, simulate), `sim` is the 2^n part
only. Min of 3 runs up to 26 inputs, one run above. The strashed cone is about 20x smaller than the certified
miter (5.8k against 115k ANDs at n = 5), and it is about the same for the three specs (within 2%). Enumeration therefore
gets a strash that the certified chain does not have. The mul16 (32 inputs) run used the star miter only.

Method (c), growth. `tools/exp_mul.py summary` fits log2(value) against the number of inputs by OLS over
every finished observation (each seed is one point) and prints the slope (doublings per added input) with a 95%
half-width from the t distribution (missing when only two sizes), the range and R^2, for 18 to 22 inputs, 10 to 22
inputs and all sizes. It also prints the local slope between consecutive sizes, the checker time against proof
size (log-log), and the noise figures.

Protocol on the box (one AMD EPYC 7R13, 32 vCPU as 16 cores x 2 SMT, about 123 GB, CaDiCaL 3.0.1, Yosys 0.64,
Python 3.10.12, numpy 2.2.6; recorded versions in `env.json`, ABC version missing).
- Three lanes, each pinned to one core (`os.sched_setaffinity` and `taskset`): CPU 0, 2, 4. One job per core at a time,
  at most 3 timing runs at once. The other cores belonged to other work on the same box and were not reserved.
- Load average and the number of runnable threads are recorded from `/proc/loadavg` at the start, the end and every
  10 s of each step (`load1_*`, `other_runnable_*` in every JSON). `env.json` has the load at the start of the campaign.
- Times are CPU seconds (user + sys of the process tree). The wall clock is also stored (`s`).
- Jobs are claimed atomically, so a lane can be restarted; finished jobs are skipped.

## Noise and caveats (measured)

- CPU over wall clock of pinned steps longer than 5 s: median approximately 1.0, minimum 0.990 for CaDiCaL, 0.989 for `rup_check`,
  0.996 for `lrat-check`, 0.999 for `cake_lpr`. Enumeration minimum 0.88 (one of three repeats was preempted; the min of
  three is reported). These ratios do not measure cache or SMT contention.
- Across the original and later runs, the mean 1-minute load during a CaDiCaL run was 0.4 to 18.1 (median 9.4),
  and up to 40 other runnable threads were seen in one sample. The SMT sibling of a lane (CPU k+16) was not reserved, so
  absolute times contain some sibling contention. Do not compare them with runs on an idle machine to better than tens of percent.
- Identical-seed repeats (seed 0, same CNF, same core, solver only, n = 8 and 9, star and Wallace): spread
  (max-min)/median 4% to 11% (`fits.md`).
- Seed variance is larger than timing noise. Star n = 11: 1742 to 1998 s. Wallace n = 11: 943 to 2031 s (a factor 2.2).
  Fitted slopes use every seed as a point, which is why the Wallace CI is wider.
- Slopes over the whole range are lower than over the top of the range (star CaDiCaL 0.78 over 10 to 22 inputs, 1.32
  over 18 to 22) because the small sizes are dominated by fixed cost. Quote the range with every slope.
- ABC `&cec -m` proved star n = 10 in 605 s and Wallace n = 10 in 1032 s. At n = 11 (22 inputs) it returned UNDECIDED on
  its own after 2640 s (star) and 2670 s (Wallace), below the 3600 s cap. It never produces a certificate.
- One machine, one CaDiCaL version, default options, single thread. No cube-and-conquer, no portfolio (a different
  experiment).
- The rate 2^1.3 per input at 18 to 22 inputs is a fit on three sizes. Values at 24 inputs or more for star and Wallace are
  extrapolations (star 1.1e4 s at 24 inputs, 2.6e6 s at 30 from the 18 to 22 fit). The recovered n=12/13
  timeouts establish only a lower bound, not completed solve times or checked certificates.

## Extra runs

- Two more solver-only runs of seed 0 at n = 8 and 9 for the noise figure (tag `rep1`, `rep2`).
- ABC n = 11 was run apart from the main plan (3600 s cap, `EXP_MUL_CAP_ABC=3600 EXP_MUL_ABC_MAX_N=11`).
- Star and Wallace n=12 (three seeds) and n=13 (seed 0) all time out at 3600 CPU seconds.
- Solo/parallel calibration: star n=9 takes 41.690/45.269 CPU seconds, Wallace n=9 takes
  39.399/41.647, and array n=11 takes 9.144/10.593. Parallel execution is 6--16% slower.
  The parallel setting starts 13 pinned driver processes; the measured runs overlap 7--13 of them,
  not all 32 logical CPUs. Wallace calibration is solver-only; star and array also check certificates.
  Logs record low load before the solo sequence. These three pairs do not bound all timing noise.

## How to rerun

Needs the toolchain of `make setup` (yosys, cadical, `lrat-check` built from `third_party/drat-trim`, `cake_lpr`,
python3 with numpy). Run from the repository root. Layouts are generated on demand into `build/hardmiters_layouts/`
(`python3 tools/gen_mul.py --dir build/hardmiters_layouts N` does it by hand).

```sh
# environment record (CPU model, tool versions, caps)
python3 tools/exp_mul.py env

# keep miters and run directories outside the checkout: they reach tens of GB
export EXP_MUL_WORK=$HOME/exp_mul_work

# smoke test, a few minutes: sizes up to n = 6 on one core
taskset -c 0 python3 tools/exp_mul.py lane --cpu 0 --plan quick

# the full plan: three lanes, one core each (about 3.6 h wall clock on the measured box)
for k in 0 2 4; do
  nohup taskset -c $k python3 tools/exp_mul.py lane --cpu $k > lane$k.log 2>&1 &
done

# ABC at n = 11, 3600 s cap (about 45 min each, both returned UNDECIDED here)
EXP_MUL_CAP_ABC=3600 EXP_MUL_ABC_MAX_N=11 taskset -c 4 python3 tools/exp_mul.py lane --cpu 4 --only 'abc:star:11'
EXP_MUL_CAP_ABC=3600 EXP_MUL_ABC_MAX_N=11 taskset -c 0 python3 tools/exp_mul.py lane --cpu 0 --only 'abc:wallace:11'

# optional extra star n = 12 run (the archive records a timeout)
taskset -c 2 python3 tools/exp_mul.py sat star 12 --seed 0

# tables: results/exp_mul/table.md, fits.md, fits.json
python3 tools/exp_mul.py summary
```

Single jobs: `exp_mul.py prep|enum|sat|abc FAM N` with FAM in `star|wallace|array`, `sat` also takes `--seed S`,
`--solve-only`, `--tag T`; `enum` takes `--repeat R`. `--only REGEX` on `lane` selects job ids such as
`sat:star:1[01]:` or `enum:wallace:1[34]`. Every job writes one JSON and is skipped when it exists; delete the JSON to redo a job.
Record `uptime` before and during a run (the driver stores the load itself). Do not run other heavy jobs on the
lane cores, and do not `rsync --delete` a results directory to a box while lanes run.

## Proposed replacement for the scaling sentences

Across multiplier miters, certificate cost depends strongly on the specification architecture.
At 22 inputs, the median CaDiCaL time against the multiplication-operator specification is 1825 s;
against the layout's array architecture it is 10.4 s. Checker time scales approximately with LRAT
size (empirical log-log slopes 0.86--1.00), while proof size and search time grow sharply for the
different-architecture specifications. Exhaustive bit-parallel enumeration is faster throughout
the measured star/Wallace comparison range, 10--22 inputs, but produces no independently checked
proof. These certificate-only experiments do not establish full-gate ACCEPT at those sizes.
