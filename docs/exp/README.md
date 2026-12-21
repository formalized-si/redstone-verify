# Review experiments

The five experiments are integrated into `epoch-0.1`. Their archived measurements came from
the original campaigns; regenerating a report is not a new solver run or a certificate check.
The frozen specifications, `tools/graph2v.py`, MCHPRS pin and acceptance gate are unchanged.

| Experiment | Report command | Evidence and limit |
|---|---|---|
| [Multiplier scaling](exp-mul.md) | `make exp-mul` | 123/123 default-plan jobs, two additional ABC runs and 20 later SAT/calibration records; empirical CPU-time fits, not a complexity theorem or full-gate ACCEPT. Star/Wallace-12 and -13 reach the CPU cap. |
| [Independent encoder](exp-enc.md) | `make exp-enc` | Two encodings agree on 62 accepted and 116 refuted miters; 62 independent UNSAT certificates checked by cake_lpr. This tests the encoder, not the correctness of the AIG front end. |
| [Translator mutations](exp-translators.md) | `make exp-translators` | 314 single-site mutants and ten paired faults; no observed false ACCEPT. Gate-only detection and additional regression checks are reported separately; survivor triage is manual. |
| [Wire and timing mutations](exp-mut2.md) | `make exp-mut2` | 748 mutants: 224 equivalent ACCEPTs, 510 proof refutations, 14 invalid. Ground truth above 16 inputs is model-level enumeration. Timing equivalence is outside the gate's property. |
| [Weak carry chains](exp-weak.md) | `make exp-weak` | 20/45 faults at 12--14 bits survive gate cosim, S1 and S2 but are refuted with engine-confirmed counterexamples. Above 15 bits, engine validation is unavailable. |

## Regenerate archived reports

Python 3 and numpy are needed for all reports together. scipy is optional: when available,
the confidence-bound self-test also compares against `scipy.stats.beta`.

```sh
python3 -m venv build/exp-venv
build/exp-venv/bin/python -m pip install numpy scipy
make exp-reports PY=build/exp-venv/bin/python
```

The commands rewrite only derived reports in `results/exp_*`; raw records remain intact.
The translator report refreshes its generation timestamp. Absolute source paths in some archived
records describe the original machine; report generation does not require those paths to exist.
Review `git diff` after regeneration. See each experiment's document for the full campaign commands,
tool dependencies, concurrency limits and original machine conditions.

## Check the integrated code

```sh
make check
make exp-enc-check
make bundle-test
```

`exp-enc-check` runs the independent encoder's golden/malformed-input tests, mutation tests of the
CNF comparator, 100 random AIGs with SAT and assignment checks, and the three shipped example
bundles through the independent encoding and certificate route. It writes fresh records under
`build/exp-enc-check`, preserving the archived 3,000-AIG campaign. Set `EXP_CHECK_N=3000` to repeat
that random-test budget. The independent-encoder comparison is an experiment, not a new gate stage.

The full timing and mutation campaigns belong on the Linux measurement host. They need the complete
toolchain, and `exp-mul` uses Linux CPU affinity and resource limits. Do not mix their timings with
the local integration checks or overwrite the original campaign with an idle-machine repeat.

## Remaining integration work

- `done`: four committed experiment branches integrated locally; multiplier archive recovered.
- `done`: recovered star-12/13 and solo/parallel calibration from the original host. The dedicated
  measurement session has completed the bus scaling plot; the full suite and bundle checks follow.
- `done`: local adversarial 22/22, bundle tamper/control 21/21, independent-encoder checks
  (4,362 comparator mutations, 100 random AIGs and three example bundles) pass.
- `warn`: the fresh complete `make check` is running on the measurement host. The previous
  178/178 is historical evidence until that run finishes; the partial Mac run is not a full pass.
- `done`: the author approved the [article integration](paper-integration.md). Multiplier and
  weak-carry results, three supporting sentences and the F1/path-wording corrections are applied.
  New numerical sentences come from `paper/gen.py`; the GenAI disclosure includes Codex's assistance.
- `done`: the author confirmed FormaliSE, Maksim's agreement, and Opus 5.5 / Claude Code 2.1 attribution.
- `done`: The original release used MIT for project-owned material. The author chose to keep the page local until submission.
- `warn`: external artifact publication still needs its own decision. Local integration does not
  publish the artifact or authorize upstream messages.
