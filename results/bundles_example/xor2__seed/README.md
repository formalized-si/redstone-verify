# Certificate bundle: xor2__seed

One accepted redstone layout, packaged so that its proof layer can be checked with a verified LRAT checker
and nothing else: no Python code of ours, no Yosys, no MCHPRS.

- layout `input.rsl` (from `/home/ubuntu/wt/bundle/circuits/xor2/seed.rsl`), spec `input_spec.v`, top module `xor2`
- 2 levers (inputs) and 1 lamps (outputs)
- verdict recorded in `certificate.json`: **ACCEPT**. Every stage of `verify.py` passed.
- `miter.aag`: 98 inputs, 1261 AND gates. `miter.cnf`: 1360 variables, 3785 clauses,
  51108 bytes. `miter.lrat`: 65800 bytes.

## Check it

    ./check.sh                # needs sha256sum or shasum, and cake_lpr on PATH (or CAKE_LPR=/path/to/cake_lpr)
    ./check.sh --encoding     # also re-derives miter.cnf from miter.aag with the bundled aig2cnf.py (needs python3)

Exit status 0 and the last line `RESULT: VERIFIED` mean that every step below passed. Status 1 is a failed check,
status 2 is a missing tool or file. `cake_lpr` exits 0 even when it rejects a proof, so `check.sh` requires its
exact stdout line `s VERIFIED UNSAT`.

## What a pass proves: layer (A)

1. All ten sha256 values in `certificate.json` match the files, and `CHECKSUMS` matches every file of the bundle.
2. `cake_lpr miter.cnf miter.lrat` prints `s VERIFIED UNSAT`: `miter.lrat` is a valid LRAT refutation of
   `miter.cnf`, so no assignment satisfies the CNF. `cake_lpr` is a proof checker verified in CakeML/HOL4. CaDiCaL,
   which wrote the proof, is not trusted.
3. `miter.cnf` is a plain Tseitin encoding of `miter.aag`, written by `aig2cnf.py` (110 lines, included) and nothing
   else: AIGER variable v is CNF variable v, one extra variable stands for the constant false (a unit clause), each
   AND gate gives 3 clauses (g -> a, g -> b, a & b -> g), and a final unit clause asserts the single output
   `_rsv_bad`. Nothing is simplified, so the CNF has 3 * ANDs + 2 clauses. `./check.sh --encoding` re-runs the
   encoder and compares the bytes. Without that flag this link is not checked by the script, only by reading
   `aig2cnf.py` (whose hash `certificate.json` records) and the CNF.

Together: the AIG `miter.aag` has output `_rsv_bad` = 0 for every assignment of its inputs. That is layer (A) of
docs/CERTIFICATE.md in the repository.

## What it does not prove

- **Layer (B).** That `miter.aag` is the miter of `input_spec.v` and of the model of `input.rsl` is not checked
  here. That chain (`input.rsl` -> `graph.json` by rsv/MCHPRS -> `impl.v` by graph2v.py -> `miter.v` -> `miter.aag`
  by Yosys) needs the pinned tools. All its files are in this directory and bound by hash. From a checkout of the
  repository: `python3 tools/check_cert.py <this directory>` re-derives it byte for byte (`--proof-only` skips it).
- **The game.** The model is the steady state of the redpiler graph. Agreement with Minecraft, timing, glitches and
  settling are covered only by the funnel's co-simulation, and not by this bundle.
- **Other funnel stages.** All stages of the funnel passed (extract, subset, ports, prove, certify, Lean, cosim).
- **Local details.** `certificate.json` is the file verify.py wrote. It also records paths and tool versions of the
  machine that made the bundle.

## Files

| file | role |
|---|---|
| `check.sh`, `CHECKSUMS`, `README.md` | this check; sha256 of every other file; this text |
| `certificate.json` | hashes of the ten bound files, sizes, tool versions, funnel verdict |
| `miter.cnf`, `miter.lrat` | the CNF and its LRAT refutation (checked by `cake_lpr`) |
| `miter.aag`, `aig2cnf.py` | the AIG that the CNF encodes, and the encoder |
| `input.rsl`, `input_spec.v`, `graph.json`, `impl.v`, `miter.v`, `aiger.ys`, `divzero_map.v` | layer (B) derivation |
