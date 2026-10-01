# Idle-host scaling repeat, 2026-09-29

The figure now uses fresh sequential measurements on the build host: AMD EPYC 7R13,
32 virtual CPUs, Linux. No experiment workers or build jobs competed with the
measurements. The process snapshot, affinity, versions and 81 frozen hashes are
in `results/final_validation_20260929/environment.json`.

The source was a fresh `git archive ef2639a` extraction. The acceptance gate,
Rust helper, Lean definitions and frozen specifications are unchanged in the
current manuscript revision. The separately copied campaign runner's hash is
recorded in the environment file.

## Protocol and evidence

- Generated AND/OR buses at 4, 8, 12, 16, 18, 20, 22, 24, 28 and 32 inputs.
- Ran the full gate three times for each bus. All 20 final reports are ACCEPT;
  generated negative controls are REJECT. The saved reports are the last repeat,
  while all three proof-plus-certificate timings are retained.
- Exhaustively ran the redstone engine through 20 inputs, once per width.
- Ran bit-parallel model enumeration five times per bus, enumerating all `2^N`
  vectors. Each run reports pass. This timing helper skips engine co-simulation
  in its front end; full-gate acceptance comes from the separate gate runs above.

`tools/final_campaign.py OUTPUT` reproduces this protocol before its full suite
and bundle checks. It needs Linux and an otherwise idle host. The measurement
phase took about 20 minutes on this machine. Do not run a build or other campaign
concurrently with it.

## Results used by the paper

| Quantity | Result |
|---|---:|
| median proof + certificate, 4--32 inputs | 0.14--0.65 s |
| AND20, exhaustive engine, 1,048,576 vectors | 160.252 s |
| OR20, exhaustive engine, 1,048,576 vectors | 120.826 s |
| AND32, median exhaustive model enumeration | 24.1801 s |
| OR32, median exhaustive model enumeration | 22.9591 s |

The blue curve is the median of the three *paired sums* of prove and certify
time. It excludes the Lean and engine stages and is not full-gate latency.
The green curve is the median of five exhaustive model runs. The orange dashed
curves multiply the 20-input engine time by `2^(N-20)`; the 6--8-day value at 32
inputs is an extrapolation, not a completed run or a complexity guarantee. It
does not account for additional memory or per-vector cost at larger widths.

Canonical figure inputs are `results/scaling.json` and `results/scaling_bitsim.json`.
Their archived copies, generated layouts, final gate reports and timing log are
under `results/final_validation_20260929/`. `previous-scaling.json` preserves the
old plotted measurements. The original baseline and multiplier campaigns retain
their original machine conditions and are not relabelled as these idle-host runs.

Regenerate with `python3 paper/gen.py` and `python3 paper/plot_scaling.py` (matplotlib).
The numerical generator requires the complete 20-layout enumeration dataset.
