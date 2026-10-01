#!/usr/bin/env python3
"""Replay four imported-layout controls without the original compiler workspaces."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/artifact-smoke/imports"
CASES = [
    ("reda/not", "ACCEPT", None),
    ("reda/xor2", "REJECT", "extract"),
    ("redstone-compiler/and2/final", "REJECT", "extract"),
    ("redstone-compiler/and2/final/diag_levers_at_ports", "ACCEPT", None),
]

OUT.mkdir(parents=True, exist_ok=True)
for name, expected, stage in CASES:
    source = ROOT / "circuits_thirdparty" / name
    entry = json.loads((source / "entry.json").read_text())
    report = OUT / (name.replace("/", "__") + ".json")
    report.unlink(missing_ok=True)
    with report.with_suffix(".log").open("w") as log:
        result = subprocess.run([sys.executable, str(ROOT / "tools/verify.py"), str(source / "layout.rsi"),
            "--spec", str(ROOT / entry["spec"]), "--top", entry["top"], "--json", str(report)],
            cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    assert result.returncode == (0 if expected == "ACCEPT" else 1), (name, result.returncode)
    data = json.loads(report.read_text())
    assert data["verdict"] == expected, (name, data["verdict"])
    failed = next((key for key, value in data["stages"].items() if not value["ok"]), None)
    assert failed == stage, (name, failed)
    print(name, expected, flush=True)
print("4/4 imported-layout controls passed")
