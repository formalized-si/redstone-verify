#!/usr/bin/env python3
"""Does test_random.py have teeth?  Compile deliberately broken copies of aig2cnf.rs and require
that test_random.py FAILS on every one of them (and passes on the unmodified source).

    python3 tools/indep_enc/test_random_power.py [--n 200] [--json OUT.json]
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import RUST_SRC  # noqa: E402

# name -> (exact text in aig2cnf.rs, replacement)
BROKEN = {
    "third_clause_dropped": (
        "vec![l, r0 ^ 1, r1 ^ 1]]", "vec![l, l ^ 1]]"),
    "second_clause_dropped": (
        "vec![l ^ 1, r1], vec![l, r0 ^ 1, r1 ^ 1]]", "vec![l ^ 1, r0], vec![l, r0 ^ 1, r1 ^ 1]]"),
    "wrong_sign_in_second_clause": (
        "vec![l ^ 1, r1], vec![l,", "vec![l ^ 1, r1 ^ 1], vec![l,"),
    "third_clause_forgets_negation_of_rhs1": (
        "vec![l, r0 ^ 1, r1 ^ 1]]", "vec![l, r0 ^ 1, r1]]"),
    "goal_clause_negated": (
        "o => emit(&[o], &mut body),", "o => emit(&[o ^ 1], &mut body),"),
    "constants_swapped": (
        "if l == 1 {\n            return None; // constant true: clause satisfied\n        }\n"
        "        if l == 0 {\n            continue; // constant false: literal deleted\n        }",
        "if l == 0 {\n            return None; // constant true: clause satisfied\n        }\n"
        "        if l == 1 {\n            continue; // constant false: literal deleted\n        }"),
    "constant_output_true_asserts_false": (
        "1 => {}", "1 => emit(&[], &mut body),"),
    "constant_output_false_asserts_nothing": (
        "0 => emit(&[], &mut body),", "0 => {}"),
    "variables_renumbered_off_by_one": (
        "let v = (l >> 1) as i32;\n    if l & 1 == 1 {", "let v = (l >> 1) as i32 + 1;\n    if l & 1 == 1 {"),
    "goal_clause_missing": (
        "o => emit(&[o], &mut body),", "_ => {}"),
    "first_clause_ignores_rhs0_polarity": (
        "vec![l ^ 1, r0], vec![l ^ 1, r1]", "vec![l ^ 1, r0 ^ (r0 & 1)], vec![l ^ 1, r1]"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    src = RUST_SRC.read_text()
    results = {}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        variants = {"unmodified": src}
        for name, (old, new) in BROKEN.items():
            if src.count(old) != 1:
                print(f"cannot apply mutation {name}: pattern occurs {src.count(old)} times")
                return 2
            variants[name] = src.replace(old, new)
        for name, text in variants.items():
            (td / f"{name}.rs").write_text(text)
            exe = td / name
            b = subprocess.run(["rustc", "-O", "-o", str(exe), str(td / f"{name}.rs")],
                               capture_output=True, text=True)
            if b.returncode != 0:
                results[name] = "does not compile: " + b.stderr.strip().splitlines()[0]
                continue
            env = dict(os.environ, AIG2CNF_BIN=str(exe))
            p = subprocess.run([sys.executable, str(HERE / "test_random.py"), "--n", str(args.n),
                                "--jobs", "4"], capture_output=True, text=True, env=env)
            results[name] = "PASS" if p.returncode == 0 else "FAIL"
    ok = True
    for name, r in results.items():
        expected = "PASS" if name == "unmodified" else "FAIL"
        flag = "ok " if r == expected else "BAD"
        if r != expected:
            ok = False
        print(f"{flag} {name:42s} test_random says {r}")
    killed = sum(1 for n, r in results.items() if n != "unmodified" and r == "FAIL")
    print(f"broken encoders detected: {killed} of {len(BROKEN)}")
    if args.json:
        Path(args.json).write_text(json.dumps({"n_aigs_per_variant": args.n, "results": results,
                                               "killed": killed, "broken": len(BROKEN)}, indent=1))
    print("PASS: test_random_power" if ok else "FAIL: test_random_power")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
