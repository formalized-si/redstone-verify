#!/usr/bin/env python3
"""Hand-derived golden outputs, rejection cases and a byte-flip fuzz for tools/indep_enc/aig2cnf.rs.

The expected CNF text of every golden case was worked out by hand from the rules D1-D3 in the
header of aig2cnf.rs (nothing is compared with the shipped encoder here).

    python3 tools/indep_enc/test_reject.py [--json OUT.json]   # builds the binary with rustc -O
"""
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ensure_binary  # noqa: E402

GOLDEN = {
    # name: (aag text, expected CNF text)
    "plain_and_with_symbols_and_comment": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\ni0 a\ni1 b\no0 bad\nc\nhello\x00\xff\n",
        "p cnf 3 4\n-3 1 0\n-3 -2 0\n3 -1 2 0\n3 0\n",
    ),
    "rhs1_is_true": (
        "aag 3 2 0 1 1\n2\n4\n7\n6 2 1\n",
        "p cnf 3 3\n-3 1 0\n3 -1 0\n-3 0\n",
    ),
    "rhs0_is_true": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 1 4\n",
        "p cnf 3 3\n-3 2 0\n3 -2 0\n3 0\n",
    ),
    "rhs1_is_false": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 2 0\n",
        "p cnf 3 3\n-3 1 0\n-3 0\n3 0\n",
    ),
    "rhs0_is_false_negated_rhs1": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 0 5\n",
        "p cnf 3 3\n-3 0\n-3 -2 0\n3 0\n",
    ),
    "both_true": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 1 1\n",
        "p cnf 3 2\n3 0\n3 0\n",
    ),
    "both_false": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 0 0\n",
        "p cnf 3 2\n-3 0\n3 0\n",
    ),
    "same_operand_twice": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 2 2\n",
        "p cnf 3 3\n-3 1 0\n3 -1 0\n3 0\n",
    ),
    "operand_and_its_negation": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 2 3\n",
        "p cnf 3 3\n-3 1 0\n-3 -1 0\n3 0\n",
    ),
    "output_constant_true_asserts_nothing": (
        "aag 3 2 0 1 1\n2\n4\n1\n6 2 4\n",
        "p cnf 3 3\n-3 1 0\n-3 2 0\n3 -1 -2 0\n",
    ),
    "output_constant_false_is_empty_clause": (
        "aag 3 2 0 1 1\n2\n4\n0\n6 2 4\n",
        "p cnf 3 4\n-3 1 0\n-3 2 0\n3 -1 -2 0\n0\n",
    ),
    "output_is_an_input_negated": (
        "aag 2 2 0 1 0\n2\n4\n3\n",
        "p cnf 2 1\n-1 0\n",
    ),
    "no_variables_output_false": (
        "aag 0 0 0 1 0\n0\n",
        "p cnf 0 1\n0\n",
    ),
    "no_variables_output_true": (
        "aag 0 0 0 1 0\n1\n",
        "p cnf 0 0\n",
    ),
    "forward_reference_is_fine_if_acyclic": (
        "aag 4 2 0 1 2\n2\n4\n8\n8 6 3\n6 2 4\n",
        "p cnf 4 7\n-4 3 0\n-4 -1 0\n4 -3 1 0\n-3 1 0\n-3 2 0\n3 -1 -2 0\n4 0\n",
    ),
    "inputs_not_in_order_and_high_literals": (
        "aag 4 2 0 1 2\n6\n2\n8\n4 6 2\n8 5 7\n",
        "p cnf 4 7\n-2 3 0\n-2 1 0\n2 -3 -1 0\n-4 -2 0\n-4 -3 0\n4 2 3 0\n4 0\n",
    ),
    "crlf_and_tabs_and_trailing_blanks": (
        "aag 3 2 0 1 1\r\n2\r\n4 \r\n6\r\n6\t2\t5\r\n",
        "p cnf 3 4\n-3 1 0\n-3 -2 0\n3 -1 2 0\n3 0\n",
    ),
    "no_trailing_newline": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 2 5",
        "p cnf 3 4\n-3 1 0\n-3 -2 0\n3 -1 2 0\n3 0\n",
    ),
}

GOOD = "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\n"

# --const-var layout (variable M+1 constant false, 3 unsimplified clauses per AND, first clause
# -(M+1), last clause the output unit), again worked out by hand.
GOLDEN_CV = {
    "plain_and": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\ni0 a\ni1 b\no0 bad\nc\nhello\n",
        "p cnf 4 5\n-4 0\n-3 1 0\n-3 -2 0\n3 -1 2 0\n3 0\n",
    ),
    "rhs1_is_true": (
        "aag 3 2 0 1 1\n2\n4\n7\n6 2 1\n",
        "p cnf 4 5\n-4 0\n-3 1 0\n-3 -4 0\n3 -1 4 0\n-3 0\n",
    ),
    "both_false": (
        "aag 3 2 0 1 1\n2\n4\n6\n6 0 0\n",
        "p cnf 4 5\n-4 0\n-3 4 0\n-3 4 0\n3 -4 -4 0\n3 0\n",
    ),
    "output_constant_false": (
        "aag 2 2 0 1 0\n2\n4\n0\n",
        "p cnf 3 2\n-3 0\n3 0\n",
    ),
    "output_constant_true": (
        "aag 2 2 0 1 0\n2\n4\n1\n",
        "p cnf 3 2\n-3 0\n-3 0\n",
    ),
}

REJECT = {
    "empty_file": "",
    "binary_aiger_header": "aig 3 2 0 1 1\n",
    "header_too_short": "aag 3 2 0 1\n2\n4\n6\n6 2 5\n",
    "header_aiger_1_9_extension": "aag 3 2 0 1 1 0 0\n2\n4\n6\n6 2 5\n",
    "header_not_numbers": "aag x 2 0 1 1\n2\n4\n6\n6 2 5\n",
    "header_negative": "aag 3 2 0 1 -1\n2\n4\n6\n6 2 5\n",
    "header_plus_sign": "aag +3 2 0 1 1\n2\n4\n6\n6 2 5\n",
    "latch": "aag 4 2 1 1 1\n2\n4\n6 2\n8\n8 2 4\n",
    "no_output": "aag 3 2 0 0 1\n2\n4\n6 2 5\n",
    "two_outputs": "aag 3 2 0 2 1\n2\n4\n6\n6\n6 2 5\n",
    "M_not_I_plus_A": "aag 4 2 0 1 1\n2\n4\n6\n6 2 5\n",
    "M_less_than_I_plus_A": "aag 2 2 0 1 1\n2\n4\n6\n6 2 5\n",
    "M_huge": "aag 4294967295 2 0 1 1\n2\n4\n6\n6 2 5\n",
    "number_too_long": "aag 3 2 0 1 1\n2\n4\n6\n6 2 00000000005\n",
    "input_odd": "aag 3 2 0 1 1\n3\n4\n6\n6 2 5\n",
    "input_zero": "aag 3 2 0 1 1\n0\n4\n6\n6 2 5\n",
    "input_duplicate": "aag 3 2 0 1 1\n2\n2\n6\n6 2 5\n",
    "input_out_of_range": "aag 3 2 0 1 1\n2\n8\n6\n6 2 5\n",
    "input_line_two_tokens": "aag 3 2 0 1 1\n2 4\n6\n6 2 5\n",
    "and_lhs_odd": "aag 3 2 0 1 1\n2\n4\n6\n7 2 5\n",
    "and_lhs_is_an_input": "aag 3 2 0 1 1\n2\n4\n6\n4 2 5\n",
    "and_lhs_zero": "aag 3 2 0 1 1\n2\n4\n6\n0 2 5\n",
    "and_lhs_out_of_range": "aag 3 2 0 1 1\n2\n4\n6\n8 2 5\n",
    "and_lhs_twice": "aag 4 2 0 1 2\n2\n4\n6\n6 2 5\n6 2 4\n",
    "and_operand_out_of_range": "aag 3 2 0 1 1\n2\n4\n6\n6 2 8\n",
    "and_operand_way_out_of_range": "aag 3 2 0 1 1\n2\n4\n6\n6 2 99\n",
    "and_line_two_tokens": "aag 3 2 0 1 1\n2\n4\n6\n6 2\n",
    "and_line_four_tokens": "aag 3 2 0 1 1\n2\n4\n6\n6 2 4 5\n",
    "output_out_of_range": "aag 3 2 0 1 1\n2\n4\n8\n6 2 5\n",
    "self_loop": "aag 3 2 0 1 1\n2\n4\n6\n6 6 2\n",
    "two_cycle": "aag 4 2 0 1 2\n2\n4\n8\n6 8 2\n8 6 4\n",
    "three_cycle_behind_a_good_gate": "aag 6 2 0 1 4\n2\n4\n12\n6 2 4\n8 12 6\n10 8 2\n12 10 4\n",
    "truncated_in_inputs": "aag 3 2 0 1 1\n2\n",
    "truncated_before_output": "aag 3 2 0 1 1\n2\n4\n",
    "truncated_in_ands": "aag 4 2 0 1 2\n2\n4\n6\n6 2 5\n",
    "garbage_after_ands": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\nhello\n",
    "extra_and_line": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\n8 2 4\n",
    "blank_line_in_definitions": "aag 3 2 0 1 1\n2\n4\n\n6\n6 2 5\n",
    "blank_line_before_symbols": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\n\ni0 a\n",
    "symbol_index_out_of_range": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\ni2 a\n",
    "output_symbol_index_out_of_range": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\no1 a\n",
    "latch_symbol": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\nl0 a\n",
    "symbol_without_name": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\ni0\n",
    "symbol_bad_kind": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\nx0 a\n",
    "symbol_no_index": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\ni a\n",
    "comment_marker_with_text": "aag 3 2 0 1 1\n2\n4\n6\n6 2 5\nc extra\n",
}


def run(binary, inp_text, workdir, name, pre_existing_out=True, flags=()):
    inp = workdir / f"{name}.aag"
    out = workdir / f"{name}.cnf"
    inp.write_bytes(inp_text.encode("latin-1"))
    if pre_existing_out:
        out.write_text("stale\n")
    p = subprocess.run([str(binary), *flags, str(inp), str(out)], capture_output=True, text=True)
    return p, out


def main():
    json_out = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    binary = ensure_binary()
    fails = []
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        for name, (aag, want) in GOLDEN.items():
            p, out = run(binary, aag, wd, name)
            got = out.read_text() if out.exists() else None
            if p.returncode != 0 or got != want or p.stdout:
                fails.append(f"golden {name}: rc={p.returncode} stderr={p.stderr.strip()!r}\n"
                             f"    want {want!r}\n    got  {got!r}")
        for name, (aag, want) in GOLDEN_CV.items():
            p, out = run(binary, aag, wd, "cv_" + name, flags=("--const-var",))
            got = out.read_text() if out.exists() else None
            if p.returncode != 0 or got != want or p.stdout:
                fails.append(f"golden --const-var {name}: rc={p.returncode} "
                             f"stderr={p.stderr.strip()!r}\n    want {want!r}\n    got  {got!r}")
        for name, aag in REJECT.items():
            # every rejection case is rejected in BOTH layouts
            p2, out2 = run(binary, aag, wd, "cv_" + name, flags=("--const-var",))
            if p2.returncode != 1 or out2.exists() or p2.stdout:
                fails.append(f"reject --const-var {name}: rc={p2.returncode} "
                             f"out_exists={out2.exists()}")
            p, out = run(binary, aag, wd, name)
            problems = []
            if p.returncode != 1:
                problems.append(f"rc={p.returncode} (want 1)")
            if not p.stderr.startswith("aig2cnf: "):
                problems.append(f"stderr={p.stderr!r}")
            if out.exists():
                problems.append("stale OUT not removed")
            if p.stdout:
                problems.append("wrote to stdout")
            if problems:
                fails.append(f"reject {name}: " + "; ".join(problems))
        # the control: the file all reject cases were derived from is fine
        p, out = run(binary, GOOD, wd, "good")
        if p.returncode != 0:
            fails.append("control case rejected")

        # usage and I/O errors
        p = subprocess.run([str(binary)], capture_output=True, text=True)
        if p.returncode != 2:
            fails.append(f"no args: rc={p.returncode} (want 2)")
        p = subprocess.run([str(binary), "a", "b", "c"], capture_output=True, text=True)
        if p.returncode != 2:
            fails.append(f"three args: rc={p.returncode} (want 2)")
        same = wd / "same.aag"
        same.write_text(GOOD)
        p = subprocess.run([str(binary), str(same), str(same)], capture_output=True, text=True)
        if p.returncode != 2 or same.read_text() != GOOD:
            fails.append("IN == OUT must be a usage error and must not touch the file")
        p = subprocess.run([str(binary), str(wd / "missing.aag"), str(wd / "m.cnf")],
                           capture_output=True, text=True)
        if p.returncode != 1 or not p.stderr.startswith("aig2cnf: "):
            fails.append(f"missing input: rc={p.returncode} stderr={p.stderr!r}")
        p = subprocess.run([str(binary), str(same), str(wd / "no_such_dir" / "x.cnf")],
                           capture_output=True, text=True)
        if p.returncode != 1:
            fails.append(f"unwritable output: rc={p.returncode} (want 1)")

        # byte-flip fuzz: the encoder must answer 0 or 1, never panic (101) or hang
        rng = random.Random(20260929)
        seeds = [GOOD] + [a for a, _ in GOLDEN.values()]
        crashes = accepted = rejected = 0
        n = 3000
        for k in range(n):
            base = bytearray(rng.choice(seeds).encode("latin-1"))
            for _ in range(rng.choice([1, 1, 2, 3])):
                op = rng.choice(["flip", "delete", "insert", "dup_line"])
                if not base:
                    break
                pos = rng.randrange(len(base))
                if op == "flip":
                    base[pos] = rng.choice(b"0123456789 \n-+ac\xffx")
                elif op == "delete":
                    del base[pos]
                elif op == "insert":
                    base.insert(pos, rng.choice(b"0123456789 \nx"))
                else:
                    lines = bytes(base).split(b"\n")
                    i = rng.randrange(len(lines))
                    lines.insert(i, lines[i])
                    base = bytearray(b"\n".join(lines))
            inp = wd / "fuzz.aag"
            out = wd / "fuzz.cnf"
            inp.write_bytes(bytes(base))
            if out.exists():
                out.unlink()
            try:
                p = subprocess.run([str(binary), str(inp), str(out)], capture_output=True,
                                   timeout=10)
            except subprocess.TimeoutExpired:
                fails.append(f"fuzz {k}: timeout on {bytes(base)!r}")
                continue
            if p.returncode == 0:
                accepted += 1
                if not out.exists() or not out.read_bytes().startswith(b"p cnf "):
                    fails.append(f"fuzz {k}: rc 0 but no CNF for {bytes(base)!r}")
            elif p.returncode == 1:
                rejected += 1
                if out.exists():
                    fails.append(f"fuzz {k}: rc 1 but OUT exists")
            else:
                crashes += 1
                fails.append(f"fuzz {k}: rc={p.returncode} on {bytes(base)!r}")
        print(f"golden {len(GOLDEN)} (+{len(GOLDEN_CV)} --const-var), reject {len(REJECT)}, fuzz {n} "
              f"(accepted {accepted}, rejected {rejected}, crashes {crashes})")
    if json_out:
        import json
        Path(json_out).write_text(json.dumps({
            "golden": len(GOLDEN), "golden_const_var": len(GOLDEN_CV), "reject": len(REJECT),
            "fuzz": n, "fuzz_accepted": accepted, "fuzz_rejected": rejected,
            "fuzz_crashes": crashes, "problems": len(fails)}, indent=1))
    if fails:
        print(f"FAIL: {len(fails)} problem(s)")
        for f in fails[:40]:
            print("  " + f)
        return 1
    print("PASS: test_reject")
    return 0


if __name__ == "__main__":
    sys.exit(main())
