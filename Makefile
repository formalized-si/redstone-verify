# Redstone Proof-Carrying Evolution — verification funnel.
RSV       := rsv/target/release/rsv
DRAT_TRIM := third_party/drat-trim/drat-trim
LRAT_CHECK := third_party/drat-trim/lrat-check
CAKE_LPR  := third_party/cake_lpr/cake_lpr
export RSV DRAT_TRIM LRAT_CHECK
PY ?= python3

.PHONY: setup suite adversarial check bench pbt mutants verify schem clean cake_lpr cert bundle bundle-suite bundle-test families v2lean-check lean-negctl lean-audit

setup: $(RSV) $(DRAT_TRIM) $(CAKE_LPR)
	@which yosys iverilog vvp cadical >/dev/null || \
	  (echo "need: yosys, iverilog, cadical  e.g. apt install yosys iverilog cadical"; exit 1)
	@which lake >/dev/null || (echo "need: lake (elan, Lean $$(cat lean/lean-toolchain)): the gate's lean stage"; exit 1)
	@test -x $(LRAT_CHECK) || (echo "missing $(LRAT_CHECK): cd third_party/drat-trim && make"; exit 1)
	@echo "setup OK"

$(RSV):
	cd rsv && cargo build --release

$(DRAT_TRIM):
	mkdir -p third_party && git clone -q https://github.com/marijnheule/drat-trim third_party/drat-trim
	cd third_party/drat-trim && git checkout -q 2e3b2dc0ecf938addbd779d42877b6ed69d9a985 && $(MAKE) -s

# Verified LRAT checker (CakeML). Required by `make setup`: verify.py never ACCEPTs without it.
cake_lpr: $(CAKE_LPR)
$(CAKE_LPR):
	git clone -q https://github.com/tanyongkiam/cake_lpr third_party/cake_lpr
	cd third_party/cake_lpr && git checkout -q a36874a8b750b43fe4b385b8ddbf5b033e46a3fa && \
	  case "$$(uname -m)" in arm64|aarch64) $(MAKE) -s cake_lpr_arm8 ;; *) $(MAKE) -s cake_lpr ;; esac

# Re-check a certificate kept by verify.py --keep: make cert D=build/seed [ARGS=--proof-only]
cert:
	$(PY) tools/check_cert.py $(D) $(ARGS)

# Certificate bundle (docs/CERTIFICATE.md "Bundles"): make bundle L=circuits/not/seed.rsl OUT=build/bundles
# Runs stages 1-5 of verify.py (--certify-only, verdict PROOF-ACCEPT; ARGS=--full runs the whole funnel) and
# writes OUT/<name>/ with check.sh, which needs only sha256sum/shasum and cake_lpr. Skips non-ACCEPT layouts.
OUT ?= build/bundles
bundle: $(RSV) $(DRAT_TRIM)
	$(PY) tools/cert_bundle.py $(OUT) $(L) $(ARGS)

# Bundles of every seed and candidate in circuits/*/ (ARGS='--only "add4*,xor2"' narrows it).
bundle-suite: $(RSV) $(DRAT_TRIM)
	$(PY) tools/cert_bundle.py $(OUT) --suite $(ARGS)

# Tamper test of a bundle: needs cake_lpr (make cake_lpr).
bundle-test: $(RSV) $(DRAT_TRIM)
	$(PY) tools/test_bundle.py $(ARGS)

# All circuits: seeds/candidates must be ACCEPTed, mutants REJECTed.
suite: setup
	$(PY) tools/run_suite.py

# Holes once found in the funnel itself must stay closed (tests/adversarial/cases.json).
adversarial: setup
	$(PY) tools/run_adversarial.py

check: suite adversarial

# Lean generator families vs. rsv graph, and kernel-only certificates of the family layouts.
families: setup
	$(PY) tools/lean_family.py --extra 20

# Mechanical Lean specs (tools/v2lean.py) proved equal to lean/Redstone/Specs.lean.
v2lean-check: setup
	$(PY) tools/check_v2lean.py --json lean/v2lean_check.json

# Negative controls as Lean theorems: every circuits/*/mutants/*.rsl is proved NOT to implement its
# spec in the kernel (lean/NegCtl/, results/lean_negctl.json). ~4 min with 2 jobs; run on the build host.
lean-negctl: setup
	$(PY) tools/lean_negctl.py --all --jobs 2 --json results/lean_negctl.json

# Axiom audit (lean/Audit/, results/lean_axioms.json): `#guard_msgs in #print axioms X` for every shipped
# theorem (general, Generated, Families, V2L, GeneratedTick*, GeneratedSeq, NegCtl, Redstone.Check);
# `lake build Audit` fails when any axiom list changes. Regenerate on purpose:
#   $(PY) tools/lean_axioms.py --regen --json results/lean_axioms.json
# Heavy (bv_decide certificates, kernel c17): run on the build host. Also re-proves the negative controls.
lean-audit: setup lean-negctl
	$(PY) tools/lean_axioms.py --check --json results/lean_axioms.json

# Benchmark table (results/bench.md): every circuit, sequential runs for clean timings.
# The 25 circuits of the paper's Table III (92 layouts). A bare tools/bench.py runs every circuit with a spec.
BENCH_CIRCUITS ?= not and2 nand2 xor2 xnor2 imply2 mux2 maj3 half_adder full_adder dec2to4 c17 mul2 add4 add8 add12 add15 eq8 eq12 eq16 or17 or24 or32 and24 and32
bench: setup
	$(PY) tools/bench.py $(BENCH_CIRCUITS)

# Differential PBT: graph2v model vs MCHPRS vanilla-port vs redpiler on random buildable layouts.
PBT_N ?= 2000
pbt: setup
	$(PY) tools/pbt.py --n $(PBT_N) --seed 1 --out results/pbt

# Mutation analysis of one layout: make mutants L=circuits/xor2/cand_comparators.rsl
mutants: setup
	$(PY) tools/mutate.py $(L)

# One candidate: make verify L=circuits/and2/cand_comparator.rsl
verify: setup
	@d=$$(dirname $(L)); d=$${d%/mutants}; top=$$(sed -nE 's/^[[:space:]]*module[[:space:]]+([A-Za-z_][A-Za-z0-9_]*).*/\1/p' $$d/spec.v | head -1); \
	$(PY) tools/verify.py $(L) --spec $$d/spec.v --top $$top --seed $$d/seed.rsl --keep build/$$(basename $(L) .rsl)

# Export a layout to a Sponge schematic for WorldEdit/Litematica: make schem L=...
schem: $(RSV)
	mkdir -p build/schem && $(RSV) build $(L) build/schem/$$(basename $(L) .rsl).schem

# Removes generated outputs only; results/ holds archived raw data used by the paper.
clean:
	rm -rf build results/circuits__*.json

# Archived review experiments. These targets regenerate reports from committed
# records; they do not rerun the expensive campaigns. exp-weak needs numpy.
# Full campaign commands and evidence limits: docs/exp/README.md.
.PHONY: exp-reports exp-mul exp-mut2 exp-enc exp-translators exp-weak exp-enc-check
exp-reports: exp-mul exp-mut2 exp-enc exp-translators exp-weak

exp-mul:
	$(PY) tools/exp_mul.py summary

exp-mut2:
	$(PY) tools/mutate_wire.py summary results/exp_mut2/results.json --out-dir results/exp_mut2
	$(PY) tools/conf_bounds.py

exp-enc:
	$(PY) tools/indep_enc/summarize.py --dir results/exp_enc

exp-translators:
	$(PY) tools/exp_translator_mutants.py report

exp-weak:
	$(PY) tools/exp_weak.py table
	EXP_WEAK_DIR=results/exp_weak/wide $(PY) tools/exp_weak.py table \
	  --title "Experiment 5, extension: the same faults beyond 14 bits (exp-weak wide)"

# Bounded independent-encoder validation; fresh results stay outside the archive.
EXP_CHECK_OUT ?= build/exp-enc-check
EXP_CHECK_N ?= 100
exp-enc-check: setup
	mkdir -p $(EXP_CHECK_OUT)
	$(PY) tools/indep_enc/test_reject.py --json $(EXP_CHECK_OUT)/reject.json
	$(PY) tools/indep_enc/test_cnf_equal.py --json $(EXP_CHECK_OUT)/cnf_equal_mutation.json
	$(PY) tools/indep_enc/test_random.py --n $(EXP_CHECK_N) --seed 1 --jobs 1 \
	  --shipped tools/aig2cnf.py --json $(EXP_CHECK_OUT)/random.json
	$(PY) tools/indep_enc/run_all.py --group examples:results/bundles_example --jobs 1 \
	  --out $(EXP_CHECK_OUT)/examples.json --skip-timing
