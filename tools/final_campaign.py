#!/usr/bin/env python3
"""Sequential final measurements on an otherwise idle Linux host.

Run once from a fresh source snapshot: python3 tools/final_campaign.py OUTPUT_DIR.
Keeps new measurements separate from the paper's archived data. Does not stop the host.
Each command has a log and a durable status; a nonzero exit stops the campaign.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import baselines


def write(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def frozen():
    paths = sorted((ROOT / "circuits").glob("*/spec.v"))
    paths += [ROOT / "tools/graph2v.py", ROOT / "rsv/Cargo.toml"]
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=False)
    os.chdir(ROOT)
    initial = frozen()
    status = {"started": time.time(), "pid": os.getpid(), "state": "running", "steps": []}
    write(out / "status.json", status)

    def run(name, command, env=None):
        step = {"name": name, "command": command, "started": time.time(), "load": os.getloadavg()}
        status["steps"].append(step)
        write(out / "status.json", status)
        print(name, "started", flush=True)
        with (out / (name + ".log")).open("w") as log:
            result = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        step.update(returncode=result.returncode, elapsed_s=time.time() - step["started"])
        write(out / "status.json", status)
        result.check_returncode()

    try:
        versions = {}
        for name, command in {"yosys": ["yosys", "-V"], "cadical": ["cadical", "--version"],
                              "rust": ["rustc", "--version"], "cpu": ["lscpu"],
                              "processes": ["ps", "-eo", "pid,ppid,pcpu,args", "--sort=-pcpu"]}.items():
            versions[name] = subprocess.check_output(command, text=True)
        write(out / "environment.json", {"platform": platform.platform(), "python": sys.version,
              "source_revision": os.environ.get("SOURCE_REVISION"), "versions": versions,
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "frozen": initial, "load": os.getloadavg(), "affinity": sorted(os.sched_getaffinity(0))})
        widths = [4, 8, 12, 16, 18, 20, 22, 24, 28, 32]
        layouts = ROOT / "build/final-scaling-layouts"
        run("scaling-generate", [sys.executable, "tools/gen_wide.py", "--dir", str(layouts), *map(str, widths)])
        run("scaling-gate", [sys.executable, "tools/scaling.py", str(layouts), "--exhaustive-max", "20", "--repeat", "3"])
        rows = json.loads((layouts / "scaling.json").read_text())
        assert len(rows) == 2 * len(widths)
        assert all(r["verdict"] == "ACCEPT" for r in rows)
        assert all(r.get("mutant_verdict", "REJECT") == "REJECT" for r in rows)
        assert all(r["exhaustive_vectors"] == 2 ** r["n"] for r in rows if r["n"] <= 20)
        write(out / "scaling.json", rows)
        timings = []
        for row in rows:
            name = row["circuit"]
            d = layouts / name
            t = baselines.time_layout(str(d / "seed.rsl"), str(d / "spec.v"), name,
                                      str(ROOT / "build/final-bitsim" / name), 5, ["bitsim"])
            assert t["funnel_verdict"] == "ACCEPT", t
            assert t["verdicts"]["bitsim"] == ["pass"], t["verdicts"]
            assert t["last"]["bitsim"]["vectors_enumerated"] == 2 ** row["n"]
            timings.append(t)
            write(out / "bitsim.json", timings)
        run("check", ["make", "check"])
        log = (out / "check.log").read_text()
        assert "178/178 as expected" in log and "22/22 as expected" in log
        reports = {}
        for p in sorted((ROOT / "results").glob("circuits__*.rsl.json")):
            reports[p.name] = json.loads(p.read_text())
        assert len(reports) == 178
        write(out / "suite-reports.json", reports)
        write(out / "adversarial.json", json.loads((ROOT / "results/adversarial.json").read_text()))
        bundles = out / "bundles"
        run("bundle-build", ["make", "bundle-suite", "OUT=" + str(bundles)])
        checks = sorted(bundles.glob("*/check.sh"))
        assert len(checks) == 62, len(checks)
        env = dict(os.environ, CAKE_LPR=str(ROOT / "third_party/cake_lpr/cake_lpr"))
        run("bundle-check", ["sh", str(bundles / "check_all.sh")], env)
        for check in checks:
            run("bundle-encoding-" + check.parent.name, ["sh", str(check), "--encoding"], env)
            run("bundle-derivation-" + check.parent.name,
                [sys.executable, "tools/check_cert.py", str(check.parent)], env)
        run("bundle-tamper", ["make", "bundle-test", "ARGS=--bundle " + str(bundles / "not__seed")])
        assert frozen() == initial, "frozen source changed"
        status.update(state="complete", finished=time.time())
    except BaseException as error:
        status.update(state="failed", finished=time.time(), error=repr(error))
        raise
    finally:
        write(out / "status.json", status)


if __name__ == "__main__":
    main()
