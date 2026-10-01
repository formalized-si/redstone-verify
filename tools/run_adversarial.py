#!/usr/bin/env python3
"""Regression cases for holes found in the verification funnel itself (tests/adversarial/cases.json).

Each case is a (layout, spec) pair the funnel once judged wrongly; `want` is the correct verdict and
`stage` the first stage that must fail. `stub` maps program names to shell-script bodies that are put
first on PATH for the checked run (e.g. a lying `cadical`); `env` sets environment variables for it. A "stale" case first runs the same job,
without stubs, in the SAME --keep directory, which must ACCEPT and leave a certificate there; the
stubbed rerun must then fail on its own and never reuse that run's files.
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(ROOT, "tests", "adversarial")
VERIFY = [sys.executable, os.path.join(ROOT, "tools", "verify.py")]


def verify(case, work, env=None):
    out = os.path.join(work, "rep.json")
    if os.path.exists(out):
        os.remove(out)
    cmd = VERIFY + [os.path.join(T, case["layout"]), "--spec", os.path.join(T, case["spec"]),
                    "--top", case["top"], "--keep", work, "--json", out]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    rep = json.load(open(out)) if os.path.exists(out) else None
    return r, rep


def stub_env(work, progs):
    """Environment whose PATH starts with the stub programs {name: shell-script body}."""
    d = os.path.join(work, "stub")
    os.makedirs(d)
    for name, body in progs.items():
        open(os.path.join(d, name), "w").write("#!/bin/sh\n" + body + "\n")
        os.chmod(os.path.join(d, name), 0o755)
    env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"])
    for name in progs:                     # an explicit override (e.g. CADICAL=...) would bypass PATH
        env.pop(name.upper().replace("-", "_"), None)
    return env


bad = 0
results = []
cases = json.load(open(os.path.join(T, "cases.json")))
w = max(len(c["name"]) for c in cases)
for c in cases:
    with tempfile.TemporaryDirectory(prefix="adv_") as work:
        keep = os.path.join(work, "k")
        setup_ok = True
        if c.get("stale"):                 # leave a valid certificate in the very same --keep dir
            _, pre = verify(c, keep)
            setup_ok = bool(pre) and pre["verdict"] == "ACCEPT" and os.path.exists(os.path.join(keep, "certificate.json"))
        env = stub_env(work, c["stub"]) if c.get("stub") else None
        if c.get("env"):                   # explicit environment overrides, e.g. CAKE_LPR=/nonexistent
            env = dict(env or os.environ, **c["env"])
        r, rep = verify(c, keep, env)
    if not setup_ok:
        got, first = "SETUP", "first run did not ACCEPT"
    elif rep is None:
        got, first = "CRASH", (r.stderr.strip().splitlines() or ["?"])[-1][:60]
    else:
        got = rep["verdict"]
        first = next((k for k, v in rep["stages"].items() if not v["ok"]), None)
    ok = got == c["want"] and (c["stage"] is None or first == c["stage"])
    bad += not ok
    results.append({"name": c["name"], "want": c["want"], "got": got, "first_fail": first, "ok": ok,
                    "before": c.get("before"),
                    "msg": rep["stages"].get(first, {}).get("msg", "")[:160] if rep and first else ""})
    print(f"{c['name']:<{w}}  want {c['want']:<6} got {got:<6} first fail {str(first):<14} {'ok' if ok else 'UNEXPECTED'}")
os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
json.dump(results, open(os.path.join(ROOT, "results", "adversarial.json"), "w"), indent=1)
print(f"\n{len(cases) - bad}/{len(cases)} as expected")
sys.exit(1 if bad else 0)
