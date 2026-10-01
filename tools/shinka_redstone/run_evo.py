#!/usr/bin/env python3
"""Run ShinkaEvolve against one gate. Protocol: docs/DECISIONS.md (2026-09-30).

  <shinka-venv>/bin/python tools/shinka_redstone/run_evo.py --circuit xor2 --judge J0 --j0-root DIR \
        [--generations 100] [--out results/shinka]

Mutation model: headless/claude (local Claude Code login, subscription). No API key is read.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SYS_MSG = """You improve redstone circuits written in RSL, a text layout format. Your program is a Python file whose
run_experiment() returns the RSL text of ONE combinational circuit. Edit only the layout inside the EVOLVE block. Goal: the
fewest blocks (every block counts: levers, lamps, wire, sandstone, floor) while the circuit still computes exactly its
specification. A formal gate proves or refutes equivalence for ALL inputs; its verdict and first failing stage come back as
text feedback. Rejected layouts score 0.

RSL: "layer" starts a new layer (y = 1, 2, ...); each following line is one row (z, north to south), tokens separated by
spaces are columns (x, west to east). Tokens: "." air; "#" sandstone (solid, conducting); "w" redstone wire; "t" floor
torch; "tN" "tS" "tE" "tW" wall torch that shines toward that side, hung on the block on the opposite side; "r<d><D>" repeater
delay d=1..4 with output toward D (r1E); "c<D>" comparator (compare) and "s<D>" (subtract) with output toward D; "L:name"
lever on the floor = circuit input (the only lever type); "O:name" lamp = circuit output.
Lever and lamp names must be exactly the ones in the current layout. Directions: N = -z, S = +z, E = +x, W = -x.
Rules: signal strength is 0..15 and drops by 1 per wire block, so a wire chain longer than 15 loses the signal. A wire bent as a
corner or T does not power a neighbouring lamp or block; it needs a straight end that points at it. A comparator/repeater
side input is combined by max. Wire, torches, repeaters and comparators need a full block below them (layer 1 has an
automatic floor). Blocks must be physically buildable; unsupported wire or torches are rejected. The circuit must be
combinational (no loops). Keep rows of equal length inside a layer. Do not add comments inside the layout text except lines that
begin with %. Return the complete file with the EVOLVE markers intact."""


def ports(seed_text):
    ins = re.findall(r"\bL[NSEW]?:(\w+)", seed_text)
    outs = re.findall(r"\bO:(\w+)", seed_text)
    return ins, outs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--circuit", required=True)
    ap.add_argument("--judge", choices=["J0", "J1"], required=True)
    ap.add_argument("--j0-root", required=True)
    ap.add_argument("--generations", type=int, default=100)
    ap.add_argument("--out", default=str(ROOT / "results" / "shinka"))
    ap.add_argument("--models", default="headless/claude@claude-sonnet-5-5")
    a = ap.parse_args()
    from shinka.core import EvolutionConfig, ShinkaEvolveRunner
    from shinka.database import DatabaseConfig
    from shinka.launch import LocalJobConfig

    run = Path(a.out).resolve() / f"{a.circuit}_{a.judge}"
    task = run / "task"
    task.mkdir(parents=True, exist_ok=True)
    seed = (ROOT / "circuits" / a.circuit / "seed.rsl").read_text()
    sys.path.insert(0, str(ROOT / "tools"))
    from exp_search_gate import judge  # noqa: E402
    spec = str(ROOT / "circuits" / a.circuit / "spec.v")
    top = re.search(r"module\s+(\w+)", open(spec).read()).group(1)
    import tempfile
    with tempfile.TemporaryDirectory() as wr:
        base = judge(str(ROOT), seed, spec, top, wr)
    assert base["verdict"] == "ACCEPT", base
    ins, outs = ports(seed)
    cfg = {"circuit": a.circuit, "judge": a.judge, "j0_root": a.j0_root, "seed_blocks": base["blocks"]}
    (task / "config.json").write_text(json.dumps(cfg, indent=1))
    (task / "initial.py").write_text(
        "# EVOLVE-BLOCK-START\nLAYOUT = '''\n" + seed.rstrip("\n") + "\n'''\n# EVOLVE-BLOCK-END\n\n\n"
        "def run_experiment():\n    return LAYOUT\n")
    os.environ["SHINKA_TASK_CONFIG"] = str(task / "config.json")
    msg = SYS_MSG + f"\n\nCircuit: {a.circuit}. Inputs: {', '.join(ins)}. Outputs: {', '.join(outs)}. Seed layout: {base['blocks']} blocks."
    evo = EvolutionConfig(
        task_sys_msg=msg, patch_types=["diff", "full"], patch_type_probs=[0.6, 0.4],
        num_generations=a.generations, max_patch_resamples=1, max_patch_attempts=1,
        job_type="local", language="python", llm_models=a.models.split(","), llm_dynamic_selection="fixed",
        llm_kwargs={"temperatures": [0.7], "max_tokens": 8192}, embedding_model=None,
        init_program_path=str(task / "initial.py"), results_dir=str(run / "shinka"),
        use_text_feedback=True, max_novelty_attempts=1)
    job = LocalJobConfig(eval_program_path=str(Path(__file__).with_name("evaluate.py")), time="00:10:00")
    db = DatabaseConfig(db_path="evolution_db.sqlite", num_islands=2, archive_size=10,
                        num_archive_inspirations=2, num_top_k_inspirations=2)
    ShinkaEvolveRunner(evo_config=evo, job_config=job, db_config=db, max_evaluation_jobs=2,
                       max_proposal_jobs=1, max_db_workers=2, verbose=True).run()


if __name__ == "__main__":
    main()
