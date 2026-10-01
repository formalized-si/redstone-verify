#!/bin/bash
# Reproduce EXPERIMENT 2 (independent Tseitin encoder) end to end.
#
#   tools/indep_enc/run_all.sh [BUNDLES_DIR]     (default BUNDLES_DIR: results/bundles, else the sample bundles)
#
# Needs: rustc, python3, cadical, yosys and rsv (only for the refuted miters), and third_party/cake_lpr.
# Writes results/exp_enc/*.json, summary.json and summary.md.  Heavy: about 10 minutes on a 32-core
# box; run it there (nice -n 10), not on a laptop.
# Steps 1-4 are the tests of the encoder and of the equality checker; step 5 makes the refuted
# miters; step 6 runs the encoders on every bundle and every refuted miter; step 7 summarises.
set -u
cd "$(dirname "$0")/../.." || exit 1
OUT=results/exp_enc
BUNDLES=${1:-results/bundles}
[ -d "$BUNDLES" ] || BUNDLES=results/bundles_example
JOBS=${JOBS:-4}
mkdir -p "$OUT" build
rc=0
step() { echo "== $*"; "$@" || { echo "FAILED: $*"; rc=1; }; }

# 1. build (plain rustc, no crates) and test the encoder: golden outputs, rejections, fuzz
step python3 tools/indep_enc/test_reject.py --json "$OUT/reject.json"
# 2. the equality checker must catch every injected bug (drop clause, flip sign, swap variables, ...)
step python3 tools/indep_enc/test_cnf_equal.py --json "$OUT/cnf_equal_mutation.json"
# 3. >= 2000 random AIGs: brute force over all inputs + SAT equivalence, and vs the shipped encoder
step python3 tools/indep_enc/test_random.py --n 3000 --seed 1 --jobs "$JOBS" \
     --shipped tools/aig2cnf.py --json "$OUT/random.json"
# 4. the random test itself must fail on deliberately broken encoders
step python3 tools/indep_enc/test_random_power.py --n 300 --json "$OUT/random_power.json"
# 5. real refuted (SAT) miters: every mutant of circuits/*/mutants through the funnel's certify stage
step python3 tools/indep_enc/make_refuted.py build/exp_enc_refuted --jobs "$JOBS" --json "$OUT/refuted_gen.json"
# 6. every bundle and every refuted miter: encode, compare with the shipped miter.cnf, CaDiCaL LRAT,
#    cake_lpr, model check for SAT, timing
step python3 tools/indep_enc/run_all.py --group "accepted:$BUNDLES" --jobs "$JOBS" \
     --out "$OUT/run_all_accepted.json"
step python3 tools/indep_enc/run_all.py --group "refuted:build/exp_enc_refuted" --jobs "$JOBS" \
     --out "$OUT/run_all_refuted.json"
# 7. counts
step python3 tools/indep_enc/summarize.py --dir "$OUT"
exit $rc
