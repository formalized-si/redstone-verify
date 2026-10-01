#!/usr/bin/env python3
"""ShinkaEvolve evaluator for the redstone gate (protocol: docs/DECISIONS.md, 2026-09-30).

Shinka calls:  evaluate.py --program_path P --results_dir R
The task is fixed by the JSON file named in $SHINKA_TASK_CONFIG:
  {"circuit": "xor2", "judge": "J0"|"J1", "j0_root": "...", "seed_blocks": 51, "rsl_doc": "..."}
The program under test defines run_experiment() returning the RSL text of a layout.
Score = seed_blocks / blocks if the run's judge ACCEPTs, else 0. Under J0 the current gate (J1) also judges
the layout; the result is kept in private metrics and is not part of the score.
"""
import argparse
import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from exp_search_gate import judge  # noqa: E402


def main(program_path, results_dir):
    cfg = json.load(open(os.environ["SHINKA_TASK_CONFIG"]))
    circ = cfg["circuit"]
    spec = str(ROOT / "circuits" / circ / "spec.v")
    top = re.search(r"module\s+(\w+)", open(spec).read()).group(1)
    out = Path(results_dir)
    out.mkdir(parents=True, exist_ok=True)

    def finish(metrics, correct, err):
        (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
        (out / "correct.json").write_text(json.dumps({"correct": correct, "error": err}, indent=2))

    fail = lambda msg: finish({"combined_score": 0.0, "public": {"verdict": "NOT_RUN"}, "private": {"error": msg},
                                "text_feedback": msg}, False, msg)
    try:
        spec_ = importlib.util.spec_from_file_location("program", program_path)
        mod = importlib.util.module_from_spec(spec_)
        spec_.loader.exec_module(mod)
        layout = mod.run_experiment()
    except Exception as exc:  # noqa: BLE001
        return fail(f"program error: {exc}")
    if not isinstance(layout, str) or "layer" not in layout:
        return fail("run_experiment() must return the RSL text of a layout")
    layout = layout.strip("\n") + "\n"
    run_root = str(ROOT) if cfg["judge"] == "J1" else cfg["j0_root"]
    with tempfile.TemporaryDirectory(prefix="shinka_gate_") as wr:
        r = judge(run_root, layout, spec, top, wr)
        other = judge(str(ROOT), layout, spec, top, wr) if cfg["judge"] == "J0" and r["verdict"] == "ACCEPT" else None
    seed = cfg["seed_blocks"]
    accepted = r["verdict"] == "ACCEPT" and r["blocks"]
    score = seed / r["blocks"] if accepted else 0.0
    if accepted:
        fb = f"{cfg['judge']} ACCEPT: {r['blocks']} blocks (seed {seed}), volume {r['volume']}. Score {score:.3f}; fewer blocks is better."
    else:
        fb = f"{cfg['judge']} {r['verdict']} at stage '{r.get('first_fail')}': {r.get('why', '')}"
    finish({"combined_score": score,
            "public": {"verdict": r["verdict"], "blocks": r["blocks"], "volume": r.get("volume"),
                       "first_fail": r.get("first_fail")},
            "private": {"j1_verdict": (other or {}).get("verdict"), "j1_first_fail": (other or {}).get("first_fail"),
                        "j1_why": (other or {}).get("why"), "gate_seconds": r["seconds"]},
            "text_feedback": fb}, bool(accepted), "" if accepted else fb)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--program_path", required=True)
    ap.add_argument("--results_dir", required=True)
    a = ap.parse_args()
    main(a.program_path, a.results_dir)
