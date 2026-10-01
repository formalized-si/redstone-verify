#!/usr/bin/env python3
"""Tseitin encoding of a combinational ASCII AIGER miter into DIMACS CNF.  TRUSTED CODE.

  aig2cnf.py miter.aag miter.cnf      (prints a JSON summary on stdout; exit 1 on any rejection)

Input: ASCII AIGER ("aag", as written by `yosys write_aiger -ascii`), accepted only in the
canonical form that binary AIGER prescribes, so that nothing has to be renumbered:
  header "aag M I L O A" (optional B C J F fields must be 0), L = 0, O = 1, M = I + A;
  input k (k = 1..I) is the line "2k"; then the output line (one literal);
  AND gate k (k = 1..A) is the line "lhs rhs0 rhs1" with lhs = 2(I+k) and rhs0, rhs1 < lhs.
The last rule means every gate reads only inputs, constants and EARLIER gates: the AIG is
acyclic, so each input assignment gives every gate exactly one value. Latches, constraints,
bad-state/justice/fairness properties and anything unexpected are rejected, never repaired.

Output: DIMACS over the variables 1..M+1, with no simplification of any kind:
  - DIMACS variable v (1..M) is AIGER variable v; AIGER literal 2v is v, literal 2v+1 is -v;
  - variable M+1 stands for the AIGER constant: clause (-(M+1)) makes it false, so AIGER
    literal 0 (false) becomes M+1 and literal 1 (true) becomes -(M+1);
  - each AND gate g = a & b gives the 3 clauses (-g a) (-g b) (g -a -b), i.e. g <-> a & b;
  - the last clause (o) asserts the single output.
Hence clauses = 3A + 2, and the CNF is satisfiable iff some assignment to the I inputs makes
the output 1 (the gate variables are functions of the inputs). UNSAT = the output is 0 for
every one of the 2^I input assignments.
"""
import json
import sys


def fail(msg):
    sys.exit(f"aig2cnf: {msg}")


def nat(tok):
    """A plain decimal natural number (Python's int() would also take '+5', '1_0', ' 5')."""
    if not (tok.isascii() and tok.isdigit()):
        fail(f"not a natural number: {tok!r}")
    return int(tok)


def parse(text):
    """-> (M, I, ands [(lhs, rhs0, rhs1)], output literal, {"i<k>"/"o<k>": name})."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()                       # the final newline
    head = lines[0].split(" ") if lines else []
    if len(head) < 6 or len(head) > 10 or head[0] != "aag":
        fail("header must be 'aag M I L O A [B C J F]'")
    M, I, L, O, A, *extra = (nat(t) for t in head[1:])
    if L != 0 or O != 1 or any(extra) or M != I + A:
        fail(f"need L=0, O=1, no B/C/J/F, M=I+A; got {' '.join(head[1:])}")
    if len(lines) < 1 + I + 1 + A:
        fail("file ends early")
    for k in range(1, I + 1):             # inputs: exactly 2, 4, ..., 2I
        if lines[k] != str(2 * k):
            fail(f"input {k} must be the line '{2 * k}', got {lines[k]!r}")
    out = nat(lines[I + 1])
    if out > 2 * M + 1:
        fail(f"output literal {out} > 2M+1")
    ands = []
    for k in range(1, A + 1):             # gates: lhs = 2(I+k), inputs strictly below lhs
        f = lines[I + 1 + k].split(" ")
        if len(f) != 3:
            fail(f"AND line {k} must have 3 fields: {lines[I + 1 + k]!r}")
        lhs, r0, r1 = (nat(t) for t in f)
        if lhs != 2 * (I + k) or r0 >= lhs or r1 >= lhs:
            fail(f"AND line {k} not canonical/acyclic: {lhs} {r0} {r1}")
        ands.append((lhs, r0, r1))
    symbols = {}
    for line in lines[I + 2 + A:]:        # optional symbol table, then an optional comment
        if line == "c":
            break
        tag, _, name = line.partition(" ")
        if not name or len(tag) < 2 or tag[0] not in ("i", "o") or tag in symbols:
            fail(f"bad symbol line {line!r}")
        if nat(tag[1:]) >= (I if tag[0] == "i" else O):
            fail(f"symbol for a nonexistent port: {line!r}")
        symbols[tag] = name
    return M, I, ands, out, symbols


def encode(M, ands, out):
    """Clauses (lists of DIMACS literals) exactly as described in the module docstring."""
    const = M + 1                         # the variable standing for AIGER 'false'

    def lit(x):                           # AIGER literal -> DIMACS literal
        v = x // 2 if x >= 2 else const
        return -v if x % 2 else v

    clauses = [[-const]]
    for g, a, b in ands:
        clauses += [[-lit(g), lit(a)], [-lit(g), lit(b)], [lit(g), -lit(a), -lit(b)]]
    clauses.append([lit(out)])
    return clauses


def main():
    if len(sys.argv) != 3:
        fail("usage: aig2cnf.py IN.aag OUT.cnf")
    with open(sys.argv[1], encoding="ascii", newline="") as f:   # no newline translation: "\r" is rejected
        M, I, ands, out, symbols = parse(f.read())
    clauses = encode(M, ands, out)
    with open(sys.argv[2], "w", encoding="ascii") as f:
        f.write(f"p cnf {M + 1} {len(clauses)}\n")
        f.writelines(" ".join(map(str, c)) + " 0\n" for c in clauses)
    print(json.dumps({"inputs": I, "ands": len(ands), "output_literal": out, "vars": M + 1,
                      "clauses": len(clauses), "symbols": symbols}))


if __name__ == "__main__":
    main()
