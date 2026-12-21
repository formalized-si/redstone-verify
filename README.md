# redstone-verify

> Formal verification of Minecraft redstone circuits.

**Project page with 3D viewers for every layout: <https://formalized.si/projects/redstone-verify/>**

**Certified equivalence checking for Minecraft redstone circuits** (SAT, LRAT proof certificates, Lean 4, Verilog specifications). A gate that accepts a redstone layout only if it comes with a machine-checkable
argument that it computes its Verilog specification, for every input, not just the ones a test happens to try.

```
.rsl layout ─rsv─► MCHPRS world ─redpiler─► graph ─► Verilog model ┐
                                                                    ├─ Yosys SAT ─► Tseitin CNF ─► CaDiCaL LRAT ─► rup_check + cake_lpr
spec.v ─────────────────────────────────────────────────────────────┘                                  (verified checker)
graph ─► Lean 4 (`bv_decide` / kernel) ─► theorem `Implements`
world ─► co-simulation on two MCHPRS backends (and a vanilla Minecraft 1.21.1 oracle)
```

Why it exists. Two 17-input OR buses both pass 4,096 random tests on the game engine; only one is correct. The signal of four levers dies in the
wire when the other thirteen are off. The proof finds the counterexample (`i3=1`), the engine confirms it:

```
L:i0 .. L:i8 .   L:i9 .. L:i16 . .
w    .. w    r1E w    .. w     w O:y   seed   (ACCEPT)
w    .. w    w   w    .. w     w O:y   mutant (REJECT: counterexample i3=1)
```

## What is in here

| | |
|---|---|
| `rsv/` | Rust tool built on [MCHPRS](https://github.com/MCHPR/MCHPRS) (pinned): layout → world → redpiler graph, cosimulation, schematic export |
| `tools/verify.py` | the gate (extract, subset, ports, prove, certify, Lean, cosim on two backends) |
| `lean/` | Lean 4 semantics, steady-state theorem, per-layout proofs, all-width families for buses, adders, comparators |
| `circuits/` | 43 circuits: gates, adders up to 15 bits, comparators, multipliers, ALUs, wide buses; frozen `spec.v`, seeds, candidates, mutants |
| `docs/` | [artifact guide](docs/ARTIFACT.md), [certificate format](docs/CERTIFICATE.md), [semantics](docs/SEMANTICS.md), [RSL format](docs/RSL.md), experiments in `docs/exp/`, decision log [DECISIONS.md](docs/DECISIONS.md) |
| `results/` | archived raw data behind every number in the paper |

## Quick start

Needs Rust, Yosys, Icarus Verilog, CaDiCaL, a C compiler and [elan](https://github.com/leanprover/elan) (Lean 4.33.1).

```sh
make setup                               # builds rsv, drat-trim and the verified checker cake_lpr; checks the tools
make verify L=circuits/or17/seed.rsl     # one layout through the whole funnel
make verify L=circuits/or17/mutants/no_repeater.rsl   # REJECT with a counterexample
make suite                               # 178 layouts: 62 ACCEPT, 116 mutants REJECT
make adversarial                         # 22 audit cases; every hole found stays closed
```

Or in a container: `docker build -f artifact/Dockerfile -t redstone-verify . && docker run --rm redstone-verify`.

## What has and has not been shown

- Every ACCEPT needs a SAT proof, an LRAT certificate checked by two independent checkers (our RUP checker and the verified cake_lpr),
  a Lean theorem, and co-simulation on two engine backends. `make bundle` writes a self-contained bundle re-checked by `cake_lpr` alone.
- We audited the gate ourselves: 7 wrong acceptances, two ways for an untrusted solver to forge a certificate, and an unsound `lrat-check` in
  drat-trim ([issue 42](https://github.com/marijnheule/drat-trim/issues/42), [PR 43](https://github.com/marijnheule/drat-trim/pull/43)); reports to REDA, Redstone-Compiler and MCHPRS are listed in `docs/DECISIONS.md`. Each comes with a fix and a regression case in `tests/adversarial/`.
- The proof covers the **steady state of acyclic layouts** in the modelled subset. Timing is measured by co-simulation and, for small
  circuits, by an exact tick model in Lean; it is not proved in general. Sequential circuits are limited to three small examples.
- Compact layouts found by AI agents and by search are **certified, not record-setting**. By bounding-box volume none of our best layouts is
  clearly smaller than the smallest Minecraft Wiki design of the same function, and most of the smallest ones use moves the paper itself
  calls objective gaming (see `docs/exp/e3-records.md`, `docs/exp/e1-shinka.md`). The gate certifies that a layout is correct; it does not
  say the layout is good.
- Most of the code was written with AI assistance (Claude Code; disclosure in the paper). The authors set the goals, reviewed everything
  and are responsible for it.

Provenance note: the decision log (`docs/DECISIONS.md`) and the experiment reports cite commit hashes (for example the epoch-0 gate `d4f363a`).
They refer to the private development history, which this repository does not contain; the frozen-file hashes in `artifact/FROZEN.sha256`
and the archived raw data in `results/` are included.

## Paper

*Certified Equivalence for Minecraft Redstone: A Verification Funnel and an Audit of Its Soundness*, Mike Murunov and Maksim Borisov.
Preprint of a manuscript under review: [paper/preprint.pdf](paper/preprint.pdf) (LaTeX source in `paper/`).

```bibtex
@misc{murunov2026certified,
  author = {Murunov, Mike and Borisov, Maksim},
  title  = {Certified Equivalence for Minecraft Redstone: A Verification Funnel and an Audit of Its Soundness},
  year   = {2026},
  note   = {Preprint, under review. Code and data: https://github.com/balalaika-ai/redstone-verify}
}
```

## License

Project-owned code, benchmark data and technical documentation are licensed under [MITNC-1.0](LICENSE).
The manuscript in `paper/` is excluded. Third-party material retains its own terms.
See [NOTICE](NOTICE) and [third-party licenses](artifact/THIRD_PARTY.md).
