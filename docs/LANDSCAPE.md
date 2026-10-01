# Landscape: LLM-evolutionary simplification of redstone circuits with machine-checkable equivalence

Date: 2026-09-27. All links were opened/found during the research (GitHub, arXiv, official docs). The mark **[verified locally]** means the repository was cloned and built in the sandbox.

Project idea: a Verilog specification → a redstone circuit (Java Edition) → an LLM + evolution propose simplifications → every accepted simplification comes with a machine-checkable proof of equivalence to the specification (Yosys/ABC + LRAT/Lean) + co-simulation on an exact redstone engine.

---

## 1. Redstone simulators / engines aiming at Java Edition accuracy

- **MCHPRS** — https://github.com/MCHPR/MCHPRS — a multithreaded creative server (Rust, MIT) for computational redstone; currently protocol 1.20.4, version 0.5.2-dev. Very active: commits in September 2026 (fractional tick rate, RIL test fixes, CI for the whole workspace). **[verified locally]**: `cargo build --release` on stable Rust 1.95 passes in ~4 min; `cargo test --test timings --test components` — 24/24 green.
  - Workspace structure (what matters to us): `crates/redstone` (a port of vanilla component logic, "TestBackend::Redstone"), `crates/redpiler` (the compiler), `crates/redpiler_graph` (a serializable bincode graph: `Node`, `Link{ty: Default|Side, weight: 0..15, to}`), `crates/rilc` (CLI: `rilc compile <in> [-O] [--export] [--print-after-all]`, `rilc test`), `crates/schematic` (Sponge **v2 and v3** `.schem`, read/write), `crates/world::testing::TestWorld` — a **headless world with no network**, `tests/common` — `BackendRunner` with `tick()`, `use_block()`, `check_powered_for()`; the `test_all_backends!` macro runs one scenario on both the "vanilla" backend and Redpiler — a ready-made differential harness.
  - Tick model: 1 redstone tick = 2 game ticks, 10 rtps by default; a scheduler with `TickPriority` (4 levels, like the vanilla repeater/comparator tick priorities); the wire is a "turbo" implementation (`wire/turbo.rs`, in the spirit of Eigencraft/Paper), i.e. the wire update order is **not necessarily vanilla**.
  - Supported blocks: wire, torch, repeater (1–4, lock), comparator (compare/subtract, far input through a block/containers), lever, button, pressure plate, lamp, trapdoor, note block, redstone block, containers with comparator override (barrel, furnace, hopper, cauldron, composter, cake). **Not supported**: pistons, observers, QC, torch burnout, entity mechanics. For the "computational" subset (as used by ORE) this is sufficient.
- **Redpiler** — https://github.com/MCHPR/MCHPRS/blob/master/docs/Redpiler.md — compiles a world into a directed weighted graph (node = component, edge weight = signal attenuation along the wire, 0–15). Passes: frontend `IdentifyNodes`, `InputSearch` (BFS over wires); opt: `ClampWeights`, `DedupLinks`, `ConstantFold`, `ConstantCoalesce`, `Coalesce`, `UnreachableOutput`, `PruneOrphans`, analysis `ss_range_analysis`; misc `ExportGraph`. There is currently a single backend — **Direct** (an interpreter with a "rotating queue of queues", 4 priorities; `crates/redpiler/src/backend/` contains only `direct`). For us Redpiler = a **ready-made redstone → graph extractor** whose output can be translated into AIG/Verilog.
- **RIL (Redstone Intermediate Language)** — https://github.com/MCHPR/MCHPRS/blob/master/docs/RIL.md — a textual IR of the Redpiler graph (`%x = repeater <delay>, <facing_diode>, <locked>, <powered>, [base_inputs], [side_inputs]`, `comparator`, `torch`, `wire`, `constant` …) + `schematic @name path` + golden tests. An ideal "assembly language" for LLM mutations at the graph level and for translation into Verilog.
- **redstone-rs (azazo1)** — https://github.com/azazo1/redstone-rs — a deterministic JVM-free simulator in Rust, claimed compatibility with Java **26.1.2** (default and experimental update order), pistons, observers, QC, zero-tick, containers; I/O: Litematic v7, Sponge v3, vanilla structure NBT; TOML scenarios with probe/assert, JSONL/**VCD** traces; differential testing against an external Java oracle. Very fresh, 1 star — a strong candidate for a second oracle (especially VCD for co-simulation with iverilog/Verilator). Check the license.
- **redresearch (Delta-Bob)** — https://github.com/Delta-Bob/redresearch — Rust (MIT), v0.1: a JSON description of circuits (compact/DSL/canonical) → an emulator → `.schem`/`.nbt`; the "reference backend" starts a real vanilla server (Java 26.2) and compares traces. Explicitly positioned as agent-friendly; the authors honestly write that parity is not guaranteed for arbitrary compositions.
- **Carpet mod** — https://github.com/gnembon/fabric-carpet — the tech community's standard: `/tick freeze|step|warp`, profiling, scarpet. Together with **Carpet TIS Addition** (https://carpet.tis.world/docs/rules) — a tool for manual timing verification on a real server.
- **Alternate Current** — https://github.com/SpaceWalkerRS/alternate-current — an efficient "non-locational" wire implementation (Space Walker); its logic formed the basis of Mojang's Redstone Experiments. Important: when relying on AC/experimental, the behavior differs from default.
- **Vanilla GameTest** (used by rtl2mc/redresearch as "ground truth") — a headless vanilla server + `.nbt` structures + test functions; the most expensive, but the only 100%-accurate oracle.
- Others (browser-based/educational, inaccurate): MC-ticker https://github.com/Breina/MC-ticker, JavaScript-Redstone-Simulator https://github.com/JonathanLydall/JavaScript-Redstone-Simulator, 3D-Redstone-Simulator https://github.com/GuilhermeRossato/3D-Redstone-Simulator, VeriMC https://github.com/Link14349/VeriMC (its own language + a "high performance" simulator). Not suitable as an oracle.

## 2. Formal/precise descriptions of redstone semantics

- **Redstone mechanics (Minecraft Wiki)** — https://minecraft.wiki/w/Redstone_mechanics — power levels 0–15, strongly/weakly powered blocks, update/tick mechanics; the baseline reference.
- **Redstone Repeater** — https://minecraft.wiki/w/Redstone_Repeater ; **Redstone Comparator** — https://minecraft.wiki/w/Redstone_Comparator ; **Redstone Torch** (including burnout: >8 toggles in 60 game ticks) — https://minecraft.wiki/w/Redstone_Torch ; **Redstone components** — https://minecraft.wiki/w/Redstone_components. A source of timings and priorities.
- **Quasi-connectivity** — https://minecraft.wiki/w/Quasi-connectivity and a technical write-up https://techmcdocs.github.io/pages/GameMechanics/QuasiConnectivity/ (TechMCDocs — a community wiki on game tick phases, block events; some articles are TODO).
- **Redstone Experiments** — https://minecraft.wiki/w/Redstone_Experiments — since 1.21.2 (24w33a) an experimental wire update order (deterministic, without locational dependence); so "Java-accurate" requires fixing the version + mode (default vs experimental).
- **Technical Minecraft Wikia: Tick / 0-tick pulses** — https://technical-minecraft.fandom.com/wiki/Tick , https://technical-minecraft.fandom.com/wiki/0-tick_pulses — the game tick phases (scheduled ticks, block events, entities…), important for a correct model of micro-timing.
- **Source code as specification**: `crates/redstone` of MCHPRS (a compact Rust port of vanilla repeater/comparator/torch/wire logic) and redstone-rs — in effect the most "formal" of the available descriptions.
- **Formalizations in a proof assistant / SMT**: a search (Coq/Lean/Isabelle/SMT + redstone) **found nothing**. The closest is the Redpiler graph/RIL as an informal operational semantics. This is a clear niche: a model of "repeater/torch/comparator/wire-weight" as a synchronous circuit with delays in Lean/SMT.
- Related (not a formalization): Digital Twin for logic gates in Minecraft (Electronics 2026) — https://www.mdpi.com/2079-9292/15/3/499 — a server plugin, checking gates against a truth table via signal injection; simulation only.

## 3. HDL → redstone and redstone → netlist

**HDL → redstone**
- **MinecraftHDL** — https://github.com/itsfrank/MinecraftHDL — a classic (McGill): Yosys synthesis → standard redstone cells → placement by a Forge mod. Old (1.10–1.12), a 1.19.2 fork: https://github.com/FinnT730/MinecraftHDL-1.19.2.
- **PERSHING** — https://github.com/qmn/pershing ; paper SIGTBD 2016 https://sigtbd.csail.mit.edu/pubs/2016/paper4.pdf ; the C version **dewey** https://github.com/qmn/dewey — automatic place&route for redstone (simulated annealing), BLIF as input. An example of "dry" P&R, with no equivalence checking.
- **rtl2mc** — https://github.com/NTP17/rtl2mc — SystemVerilog → Yosys/DC/Genus → redstone P&R → a vanilla world (Java 1.21.1, Apache-2.0); verification: source vs routed simulation + measurements on a real server via **GameTest**. The closest to "Verilog spec + vanilla oracle", but with no formal proof and no optimization.
- **REDA (Redstone EDA)** — https://github.com/Pr0gCat/REDA — Verilog (yowasp-yosys) → a tech library with redstone costs → a dual placer (relaxation + A*, fallback row/channel) → `.litematic`; a "simulator honest enough to prove the result", conformance tests against servers, MIT. Fresh (2026).
- **Redstone-Compiler** — https://github.com/Redstone-Compiler/redstone-compiler — Rust, HDL → synthesis → clustering → P&R → NBT (MIT, 377 commits).
- **V2MC** — https://github.com/Kenny2github/V2MC ; **MCV** — https://github.com/EngineersBox/MCV ; **minecraft-hdl (cemulate)** — https://github.com/cemulate/minecraft-hdl ; **VeriMC** — https://github.com/Link14349/VeriMC — other Verilog/HDL→redstone compilers of varying maturity.
- **redresearch** (see §1) — JSON code → redstone + vanilla validation.

**redstone → netlist (extraction)**
- **Redpiler / rilc `--export`** (§1) — the best practical extractor: `.schem` → a weighted graph → RIL/bincode. The missing link: RIL → Verilog/AIGER (to be written; ~a few hundred lines).
- **RedHDL** — https://github.com/ebby-s/RedHDL — scans a live world (RaspberryJuice/mcpi) and generates synthesizable SystemVerilog: torch = an inverter with delay 1, repeater = delay 1–4 + lock, wire = OR; a single 10 Hz clock. Exactly our model of "redstone as a synchronous circuit", but a toy (MIT, 19 commits).
- **FYP-Redstone-Circuit-Compiler** — https://github.com/mazei513/FYP-Redstone-Circuit-Compiler — a final-year project: redstone circuit → Verilog.
- **ORE (Open Redstone Engineers)** — https://openredstone.org/ , https://github.com/OpenRedstoneEngineers — the main computational redstone server (MCHPRS was born there); no decompilers of their own were found, but it is a source of reference compact circuits and experts.

## 4. Circuit optimization by search / LLM

**LLM + evolution (general frameworks)**
- **AlphaEvolve** — https://arxiv.org/abs/2506.13131 — LLM code evolution with automatic evaluators; among the results is a proposed simplification of a TPU arithmetic Verilog circuit, confirmed by engineers' verification before integration (the paper is sparse on method details). A direct prototype of our loop.
- **ShinkaEvolve (Sakana AI)** — https://github.com/SakanaAI/ShinkaEvolve , https://arxiv.org/pdf/2509.19349 — an open-source, sample-efficient AlphaEvolve analogue; a candidate for the evolution engine.
- **GigaEvo** — https://arxiv.org/abs/2511.17592 — another open-source LLM+EA framework.

**LLM/search for logic synthesis and RTL**
- **CircuitEvo** ("Evolving Graph Structured Programs for Circuit Generation with LLMs", ICLR 2026) — https://mlanthology.org/iclr/2026/bai2026iclr-evolving/ — LLM evolution of logic graphs from truth tables (≤16 inputs), size minimization; correctness is ensured by "structural repair", not by a certificate.
- **EvolVE** — https://arxiv.org/abs/2601.18067 — MCTS / idea-guided refinement for Verilog generation and PPA optimization; correctness by testbenches.
- **Autonomous Evolution of EDA Tools: Self-Evolved ABC** (Yu, Ren, 2026) — https://arxiv.org/abs/2604.15082 — multi-agent LLM evolution of the ABC code itself.
- **MappingEvolve** — https://arxiv.org/html/2604.26591 — LLM evolution of technology-mapping algorithms.
- **RTLRewriter** (ICCAD 2024) — https://www.cse.cuhk.edu.hk/~byu/papers/C239-ICCAD2024-RTL-rewrite.pdf ; **AutoPPA** — https://arxiv.org/html/2604.18445v2 ; **POET** — https://arxiv.org/html/2603.19333v1 ; **RTLScout** — https://arxiv.org/html/2606.06530v1 ; RTL optimization benchmark https://arxiv.org/pdf/2601.01765 — LLM rewriting of RTL for PPA; some use equivalence checking (the degree of formality varies) — useful as a methodology of "the LLM proposes, EC filters out".
- **LLM-Guided Evolutionary Search for T-Count** — https://arxiv.org/html/2603.29894v1 — a similar loop in quantum circuits.
- **Circuit Transformer** (ICLR 2025) — https://arxiv.org/abs/2403.13838 — a transformer that, by construction, preserves logical equivalence when generating AIGs.
- **ShortCircuit** — https://arxiv.org/abs/2408.09858 — AlphaZero for generating AIGs from truth tables.

**Classical exact/rewriting methods**
- **mockturtle / percy (EPFL LSI)** — https://github.com/lsils/mockturtle , https://percy.readthedocs.io/en/latest/introduction.html — SAT-based exact synthesis (optimal circuits for ≤~6 inputs), cut rewriting. For small redstone modules it gives a **lower bound/optimum** — an excellent baseline against the LLM.
- **ABC** — https://people.eecs.berkeley.edu/~alanmi/abc/abc.htm — rewrite/refactor/resub/dch/&deepsyn, plus cec/dsec.
- **E-graphs**: E-Syn https://arxiv.org/html/2403.14242v1 ; E-morphic https://arxiv.org/html/2504.11574v2 ; ROVER (verified e-graph rewriting of RTL) https://arxiv.org/pdf/2406.12421 ; semantic e-graphs for EDA (PLDI'26) https://zsisco.net/papers/nextmap-pldi26.pdf ; a list https://github.com/philzook58/awesome-egraphs. An e-graph with redstone rules (repeater merge, torch double negation, comparator tricks) is a natural non-LLM "mutation operator".

**Redstone-specific optimization**
- Automated optimization/compaction of redstone (GA, SAT, LLM) **was not found**; only the manual culture (ORE, "smallest AND gate" forums, https://minecraft.wiki/w/Redstone_circuits/Logic) and P&R tools (PERSHING, REDA, Redstone-Compiler), which optimize placement, not logic while preserving timing. Inside Redpiler there are equivalence-preserving graph passes (ConstantFold, Coalesce, DedupLinks), but they serve simulation speed, not shrinking the build.

## 5. Equivalence checking and certificates

- **Yosys equiv_* / miter / sat** — https://yosyshq.readthedocs.io/projects/yosys/en/stable/cmd/index_passes_equiv.html — `equiv_make/equiv_simple/equiv_induct/equiv_status`, `miter -equiv` + `sat -tempinduct`; for redstone with delays (registers) sequential equivalence is needed.
- **EQY** — https://github.com/YosysHQ/eqy , docs https://yosyshq.readthedocs.io/projects/eqy/en/latest/ — partitioning + SBY engines; good for gold-vs-gate comparison of large circuits.
- **SymbiYosys** — https://yosyshq.readthedocs.io/en/latest/tools.html — BMC/k-induction/PDR via smtbmc/abc/pono.
- **ABC cec / dcec / dsec / dprove** — https://people.eecs.berkeley.edu/~alanmi/abc/abc.htm , CEC improvements https://people.eecs.berkeley.edu/~alanmi/publications/2006/iccad06_cec.pdf — fast combinational and sequential EC; ABC itself does not produce a checkable certificate.
- **SAT certificates**: drat-trim / lrat-check — https://github.com/marijnheule/drat-trim ; the verified checker **cake_lpr** (CakeML) — https://github.com/tanyongkiam/cake_lpr ; FRAT — https://github.com/digama0/frat. The path: miter → AIGER → CNF → CaDiCaL/Kissat with LRAT → cake_lpr = a proof of combinational equivalence without trusting the Yosys/ABC solver (we trust only the encoding).
- **Lean 4 bv_decide** — https://lean-lang.org/doc/api/Lean/Elab/Tactic/BVDecide.html (since Lean 4.12, https://lean-lang.org/blog/2024-10-3-lean-4120 ; based on LeanSAT https://github.com/leanprover/leansat) — bit-blasting into an AIG + external CaDiCaL + LRAT checking by the Lean kernel. Gives a **Lean theorem** "spec ≡ circuit" for fixed-length unrollings / the combinational part.
- **Certifaiger** — https://github.com/Froleyks/certifaiger — checking witness certificates for hardware model checking (AIGER), reduces to SAT with LRAT; certificates were introduced in HWMCC (https://hwmcc.github.io/2025/ , paper https://link.springer.com/chapter/10.1007/978-3-031-98668-0_14). This is the path to certified **sequential** equivalence (an invariant certificate for the miter of two FSMs).
- **valaig** — https://github.com/opencompl/valaig — AIG infrastructure in Lean + the verified Certifaiger checker (no latches yet). Fits directly with our goal of a "proof in Lean".
- **Certified Sequential Sweep Without Unrolling** (2026) — https://arxiv.org/html/2607.27498 — judging by the title/search results, certified sequential sweeping (the text could not be extracted — read manually); relevant for SEC of small FSMs.
- **CircuitProver** (2026) — https://arxiv.org/abs/2607.27259 — agentic Lean 4 proving of circuit properties with a library of reusable lemmas; a neighboring approach (the LLM writes the proof, not only the circuit).
- For small FSMs (redstone counters, T flip-flop) a practical scheme: miter → `abc dsec`/k-induction for search → export the invariant as a Certifaiger witness → check with the checker (Certifaiger/valaig) with LRAT.

## 6. Minecraft file formats and tools

- **Sponge Schematic `.schem`** — spec v3: https://github.com/SpongePowered/Schematic-Specification/blob/master/versions/schematic-3.md (v2: …/schematic-2.md). The WorldEdit/MCHPRS format; MCHPRS reads v2 and v3, writes v2.
- **`.litematic`** — format description https://litemapy.readthedocs.io/en/latest/litematics.html ; Python **litemapy** — https://github.com/SmylerMC/litemapy.
- **Vanilla structure `.nbt`** — the structure block/GameTest format (used by rtl2mc, redresearch, redstone-rs).
- **nbtlib** — https://github.com/vberlier/nbtlib — Python NBT read/write; **nbtschematic** — https://github.com/cbs228/nbtschematic (the old MCEdit format on top of nbtlib).
- **mcschematic** — https://github.com/Sloimayyy/mcschematic — generating `.schem` from Python code (convenient for LLM mutations at the block level).
- **Amulet** — https://github.com/Amulet-Team/Amulet-Core/releases , editor https://github.com/Podshot/Amulet-Map-Editor — reading/writing worlds of all versions; heavy, but universal.
- **redstone-rs** and **redresearch** (§1) — Rust I/O for Litematic v7 / Sponge v3 / NBT; can be reused as converters.

## 7. Closest work to the full idea

- **No full analogue (LLM/evolution + formal equivalence + redstone) was found.** The closest pieces:
  - rtl2mc, REDA, redresearch, redstone-rs (2025–2026) — a surge of "Redstone EDA" with **empirical** validation against a vanilla server; none produces a formal certificate or searches over simplifications.
  - RedHDL, FYP-Redstone-Circuit-Compiler — redstone → Verilog (what is needed for EC), but toys.
  - CircuitEvo, EvolVE, AlphaEvolve/ShinkaEvolve, Self-Evolved ABC — LLM evolution of circuits/EDA, correctness via tests or an uncertified CEC.
  - Circuit Transformer, ROVER — equivalence "by construction" (ROVER — verified e-graph rewrites of RTL).
- **LLM + redstone (agents)**: SciCrafter / "Can Current Agents Close the Discovery-to-Application Gap?" — https://arxiv.org/html/2604.24697 — a benchmark of parametric redstone tasks (light lamps according to a pattern); GPT-5.2/Gemini-3-Pro/Claude-Opus-4.5 hit a ceiling of ~26% — **the LLM "understands" redstone poorly when working directly**, an argument for working at the graph/RIL/Verilog level rather than the block level. MirrorCraft — https://arxiv.org/html/2607.29218v1 — hidden rule changes in Minecraft.
- **Sakana AI Dream-Cubed** — https://pub.sakana.ai/dream-cubed/ , https://arxiv.org/html/2604.22847v1 , code https://github.com/SakanaAI/DreamCubed — diffusion generation of Minecraft worlds on "billions of cubes" (Merino, Earle, Iwai, Togelius, Cetin, 2026); nothing about redstone/functionality — context, not a competitor.
- **Sam Earle** — https://github.com/smearle , Scholar https://scholar.google.com/citations?user=pilikrUAAAAJ&hl=en — NYU Game Innovation Lab/Togelius; PCGRL, **DreamCraft** (functional 3D environments in Minecraft from text) https://arxiv.org/html/2404.15538v1 , co-author of Dream-Cubed; an openness/QD approach, useful as a methodology (quality-diversity over size/delay).
- **EvoCraft** — https://arxiv.org/abs/2012.04751 , API https://github.com/real-itu/Evocraft-py — evolution in Minecraft, explicitly poses redstone machines as an open-endedness challenge; no formal verification.

## 8. PBT / fuzzing of HDL tools

- **DepTyCheck verilog-model** — https://github.com/DepTyCheck/verilog-model — Idris 2, dependent types, generation of semantically correct SystemVerilog/VHDL; nightly runs, automatic issues in iverilog/Verilator and others (Apache-2.0). Relevant: the same generator can be pointed at Verilog specs for redstone and at testing the Yosys→AIG→redstone pipeline.
- **Verismith** — https://github.com/ymherklotz/verismith ; paper FPGA'20 https://yannherklotz.com/docs/fpga2020/verismith_paper.pdf — a Csmith-like Verilog generator, fuzzing synthesizers via EC (Yosys/Vivado/Quartus) — a direct precedent of "EC as an oracle".
- **VeriEQ** (PACMPL 2026) — https://doi.org/10.1145/3798235 — finding bugs in simulators/synthesizers through equivalent circuit transformations (metamorphic testing): the same technique applies to redstone engines (equivalent redstone rebuilds must give identical traces).
- **Bottom-Up Generation of Verilog Designs for Testing EDA Tools** — https://arxiv.org/pdf/2504.06295 — a Verilog generator for testing EDA.
- **Cross-checking Verilog compilers** (TODAES) — https://dl.acm.org/doi/10.1145/3715325 ; the **awesome-hardware-fuzzing** list — https://github.com/forestfoxx/awesome-hardware-fuzzing.
- For us: the author's PBT experience transfers 1:1 to **differential testing of MCHPRS vs redstone-rs vs vanilla GameTest** (a generator of random small redstone circuits from RIL primitives) — this would yield a map of oracle disagreements that nobody has right now.

---

## Gaps / novelty assessment

1. **Certified equivalence for redstone — empty.** All the recent Redstone-EDA tools (rtl2mc, REDA, redresearch, redstone-rs) validate empirically (simulation + vanilla GameTest). Nobody produces an LRAT/Lean proof that "this build implements this Verilog spec".
2. **There is no formal semantics of redstone** in Lean/Coq or in SMT. Even an abstract model of the "computational subset" (wire-weight, repeater delay/lock, torch, comparator, 2 game ticks/rt, tick priorities) would be a new contribution; complex effects (QC, update order, burnout, 0-tick) can be explicitly taken out of the model and caught by co-simulation.
3. **Automatic (non-P&R) logic-and-timing optimization of redstone does not exist**: no GA/LLM/SAT-exact for compaction that preserves timing. LLM evolution of circuits (CircuitEvo, EvolVE, AlphaEvolve) exists, but without certificates and not for redstone.
4. **The key subtlety is what counts as equivalence**: combinational (steady state), cycle-accurate (per redstone tick, accounting for delays), or with a latency tolerance (retiming). "Simplification" almost certainly needs SEC with a caveat on latency/initial state — this is non-trivial and also barely covered.
5. **The oracles disagree with each other** (MCHPRS 1.20.4 turbo-wire; redstone-rs 26.1.2 default/experimental; vanilla). Differential PBT between them is a publishable result in its own right.
6. Risk: SciCrafter shows that LLMs are weak at direct redstone reasoning → mutations must be made at the RIL/graph/Verilog level + a deterministic "lowering" into blocks, or the LLM must be given a strong simulator tool.

## Recommended building blocks

- **Engine/oracle #1**: the MCHPRS workspace as a library — `mchprs_world::testing::TestWorld` + `mchprs_redpiler` (Direct backend) + `mchprs_schematic` (Sponge v2/v3) + `rilc`. Headless, fast, MIT, builds on stable. Add a thin binary: `.schem` + stimuli → VCD.
- **Extractor**: the Redpiler frontend (`IdentifyNodes`+`InputSearch`, without -O or with vetted opt passes) → RIL/`redpiler_graph` → **our own RIL → Verilog/AIGER translator** (repeater = a shift register of 2·delay game ticks with a lock multiplexer, torch = inverter+delay, wire = OR/max with attenuation, comparator = 4-bit arithmetic). For simplicity start with the digital subset (ss ∈ {0,15}), then 4-bit signals.
- **Oracle #2/#3**: redstone-rs (Java 26.1.2, VCD, pistons/observers) and vanilla GameTest/Carpet for final confirmation; differential PBT between them.
- **Equivalence**: Yosys (`read_verilog` of the spec, `miter -equiv`, `flatten`, `write_aiger`) → ABC `cec`/`dsec` for quick filtering → CaDiCaL/Kissat with **LRAT** → **cake_lpr** (combinational part / BMC unrolling) and **Certifaiger / valaig** for the sequential part (k-inductive invariant certificates); optionally Lean `bv_decide` for a "theorem in Lean" on small modules.
- **Search**: ShinkaEvolve (or an OpenEvolve-like loop) with mutations on RIL/Verilog; non-LLM operators: mockturtle/percy exact synthesis for ≤6-input subgraphs and an e-graph (egg) with redstone rules; fitness = number of blocks/bounding-box volume/delay (quality-diversity over these axes), **hard filter = certificate + co-simulation**.
- **I/O**: mcschematic/litemapy/nbtlib (Python) for generating/reading `.schem`/`.litematic`; Sponge v3 as the canonical interchange format.
- **Benchmarks/specs**: Verilog specs from classic ORE modules (adder, ALU bit, T-FF, counters, decoders) + spec generation via the DepTyCheck verilog-model / Verismith.
