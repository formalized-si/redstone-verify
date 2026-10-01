#!/usr/bin/env python3
"""Independent re-check of a certificate written by tools/verify.py (see docs/CERTIFICATE.md).

  check_cert.py DIR                 full check: hashes, CNF, LRAT proof, and the whole derivation
                                    from DIR/input.rsl and DIR/input_spec.v re-run in a fresh directory
  check_cert.py DIR --proof-only    only what needs no Yosys/MCHPRS: hashes, CNF, LRAT proof

DIR is a verify.py --keep directory holding certificate.json. Nothing in DIR is trusted: every
bound file is re-hashed, the CNF is re-derived from the AIGER by tools/aig2cnf.py, and the proof is
re-checked by lrat-check. Without --proof-only the chain layout -> graph -> model -> miter -> AIGER
is also recomputed with the pinned tools and compared byte for byte. Exit 0 iff every check passes.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
failed = []


def ints(tokens):
    """Plain decimal integers only (int() alone would also take '+5', '1_0', non-ASCII digits)."""
    out = []
    for t in tokens:
        d = t[1:] if t[:1] == "-" else t
        if not (d.isascii() and d.isdigit()):
            raise ValueError(f"not an integer: {t!r}")
        out.append(int(t))
    return out


def rup_check(cnf_text, lrat_text):
    """TRUSTED. Check an LRAT refutation made of RUP steps only (what CaDiCaL writes) -> (ok, msg).

    CNF: the strict form aig2cnf.py writes ("p cnf V C", then C lines "l1 .. lk 0"); clause i has id i.
    Proof line "id l1 .. lk 0 h1 .. hm 0" adds clause C = (l1 .. lk): assume every literal of C false,
    then each hint clause, in order, must have exactly one literal not yet false (it is made true)
    or none (a conflict: C follows from the live clauses by unit propagation, so it is implied by
    the CNF). Hints must be live ids (negative = RAT is refused); new ids must increase, so no clause
    is ever replaced. "id d i1 .. 0" deletes clauses, which can only weaken the formula. The CNF is
    UNSAT iff the empty clause is added this way. (lrat-check at drat-trim 2e3b2dc0 accepts the
    one-line proof "k 0 0" for ANY CNF: an empty clause with no hints passes its RAT branch.)"""
    try:
        lines = cnf_text.split("\n")
        head = lines[0].split(" ")
        if len(head) != 4 or head[:2] != ["p", "cnf"]:
            return False, "CNF header is not 'p cnf V C'"
        nv, nc = ints(head[2:])
        db = {}
        for i in range(1, nc + 1):
            c = ints(lines[i].split(" ")) if i < len(lines) else []
            if not c or c[-1] != 0 or 0 in c[:-1] or any(abs(l) > nv for l in c):
                return False, f"CNF clause {i} malformed"
            db[i] = c[:-1]
        if any(lines[nc + 1:]):
            return False, "CNF has more lines than its header says"
        last = nc
        for n, line in enumerate(lrat_text.split("\n"), 1):
            tok = line.split()
            if len(tok) >= 2 and tok[1] == "d":
                for i in ints(tok[2:])[:-1]:
                    db.pop(i, None)
                continue
            if not tok:
                continue
            nums = ints(tok)
            if nums[-1] != 0 or nums[1:].count(0) != 2:
                return False, f"proof line {n}: malformed"
            cid, z = nums[0], nums.index(0, 1)
            clause, hints = nums[1:z], nums[z + 1:-1]
            if cid <= last:
                return False, f"proof line {n}: clause id {cid} does not increase"
            true = {-l for l in clause}             # the negation of C, as true literals
            for h in hints:
                if h not in db:
                    return False, f"proof line {n}: hint {h} is RAT or not a live clause"
                if any(l in true for l in db[h]):
                    continue                        # already satisfied: adds nothing
                free = {l for l in db[h] if -l not in true}
                if not free:
                    break                           # conflict: C is implied
                if len(free) > 1:
                    return False, f"proof line {n}: hint {h} is not unit"
                true |= free
            else:
                return False, f"proof line {n}: hints end without a conflict"
            db[cid], last = clause, cid
            if not clause:
                return True, f"empty clause derived at proof line {n}"
        return False, "the proof never derives the empty clause"
    except (ValueError, IndexError) as e:
        return False, f"parse error: {e}"


def check(name, ok, msg):
    print(f"  [{'ok' if ok else 'FAIL'}] {name:<9} {msg}")
    if not ok:
        failed.append(name)
    return ok


def run(cmd, cwd):
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    except OSError as e:
        return subprocess.CompletedProcess(cmd, 127, "", str(e))


def same(a, b):
    return os.path.isfile(a) and os.path.isfile(b) and open(a, "rb").read() == open(b, "rb").read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--proof-only", action="store_true")
    a = ap.parse_args()
    a.dir = os.path.abspath(a.dir)  # sub-commands run in a temp dir; a relative path would not resolve there
    import verify  # the funnel's constants and helpers (file list, miter text, Yosys script, tool paths)
    D = lambda f: os.path.join(a.dir, f)
    cert = json.load(open(D("certificate.json")))
    ins, outs, top = cert["inputs"], cert["outputs"], cert["top"]
    print(f"certificate {D('certificate.json')}: top {top}, {len(ins)} inputs, {len(outs)} outputs")
    tmp = tempfile.mkdtemp(prefix="check_cert_")
    T = lambda f: os.path.join(tmp, f)

    # 1. integrity: the files are the ones the certificate names (the list itself is fixed here)
    bad = [f for f in verify.BOUND if not os.path.isfile(D(f)) or verify.sha256(D(f)) != cert["sha256"].get(f)]
    check("hashes", not bad and sorted(cert["sha256"]) == sorted(verify.BOUND),
          f"{len(verify.BOUND)} files match certificate.json" if not bad else f"mismatch or missing: {bad}")

    # 2. encoding: re-derive the CNF from the AIGER with the trusted encoder, compare byte for byte
    r = run([sys.executable, os.path.join(TOOLS, "aig2cnf.py"), D("miter.aag"), T("miter.cnf")], tmp)
    enc = json.loads(r.stdout) if r.returncode == 0 else None
    if check("encoding", enc is not None and same(T("miter.cnf"), D("miter.cnf")),
             "aig2cnf.py miter.aag == miter.cnf" if enc else f"aig2cnf failed: {r.stderr.strip()}"):
        named = [v for k, v in sorted(enc["symbols"].items()) if k[0] == "i"]
        _, I, ands, out, _ = verify.aig2cnf.parse(open(D("miter.aag"), encoding="ascii").read())
        cone_ands, cone_inputs = verify.aig_cone(I, ands, out)
        check("interface", enc["symbols"].get("o0") == "_rsv_bad" and sorted(named) == sorted(ins),
              f"AIG output _rsv_bad; {len(named)} named inputs = spec inputs, {enc['inputs'] - len(named)} free "
              f"({cone_inputs} inputs, {cone_ands} of {enc['ands']} ANDs in the output cone); "
              f"CNF {enc['vars']} vars, {enc['clauses']} clauses")

    # 3. proof: every checker on the re-derived CNF and the stored proof (rup_check above is the one
    #    relied on; lrat-check alone is not enough, see rup_check; cake_lpr is verified and required)
    if os.path.isfile(D("miter.lrat")) and os.path.isfile(T("miter.cnf")):
        accepted, rejected, verdicts = verify.run_checkers(T("miter.cnf"), D("miter.lrat"), tmp, {})
    else:
        accepted, rejected, verdicts = [], ["all"], {"all": "miter.lrat or the CNF is missing"}
    check("proof", "rup_check" in accepted and not rejected,
          "; ".join(f"{k}: {v}" for k, v in verdicts.items()) +
          f" ({os.path.getsize(D('miter.lrat')) if os.path.isfile(D('miter.lrat')) else 0} bytes of LRAT)")
    if enc and verify.unit_refutes(verify.read_cnf(T("miter.cnf"))):
        print("  [warn] trivial   unit propagation alone refutes the CNF: the proof carries no information")

    # 4. derivation: recompute layout -> graph -> impl.v -> miter.v -> miter.aag in a fresh directory
    if not a.proof_only:
        for f in (verify.LAYOUT_COPY, verify.SPEC_COPY):
            shutil.copyfile(D(f), T(f))
        r = run([verify.RSV, "graph", verify.LAYOUT_COPY], tmp)
        open(T("graph.json"), "w").write(r.stdout)
        check("graph", r.returncode == 0 and same(T("graph.json"), D("graph.json")),
              "rsv graph input.rsl == graph.json" if r.returncode == 0 else f"rsv failed: {r.stderr.strip()[-200:]}")
        r = run([sys.executable, os.path.join(TOOLS, "graph2v.py"), "graph.json", "rs_impl", "meta.json"], tmp)
        open(T("impl.v"), "w").write(r.stdout)
        check("model", r.returncode == 0 and same(T("impl.v"), D("impl.v")), "graph2v.py graph.json == impl.v")
        sp, seq = verify.spec_ports(T(verify.SPEC_COPY), top, tmp)
        g = json.load(open(T("graph.json"))) if os.path.getsize(T("graph.json")) else {"inputs": [], "outputs": []}
        ok = (sp is not None and not seq and all(w == 1 for _, w in sp.values())
              and [p for p, (d, _) in sp.items() if d == "input"] == ins
              and [p for p, (d, _) in sp.items() if d == "output"] == outs and len(sp) == len(ins) + len(outs)
              and sorted(ins) == sorted(g["inputs"]) and sorted(outs) == sorted(g["outputs"])
              and not any(verify.RESERVED.search(p) for p in ins + outs + [top]))
        open(T("miter.v"), "w").write(verify.miter_text(top, ins, outs))
        check("miter", ok and same(T("miter.v"), D("miter.v")),
              "spec ports (Yosys) == levers/lamps, 1-bit; miter.v regenerated identically")
        open(T("aiger.ys"), "w").write(verify.AIGER_SCRIPT)
        open(T("divzero_map.v"), "w").write(verify.DIVZERO_MAP)
        r = run(["yosys", "-q", "-e", verify.FATAL_WARNINGS, "-l", "aiger.log", "aiger.ys"], tmp)
        check("aiger", same(T("aiger.ys"), D("aiger.ys")) and same(T("divzero_map.v"), D("divzero_map.v"))
              and r.returncode == 0 and same(T("miter.aag"), D("miter.aag")),
              "yosys aiger.ys (unoptimised) == miter.aag")
    shutil.rmtree(tmp, ignore_errors=True)

    h = cert["sha256"]
    if failed:
        print(f"\nNOT ESTABLISHED: failed checks {failed}")
        sys.exit(1)
    lrat_commit = (cert.get("tools", {}).get("lrat_check") or {}).get("drat_trim_commit") or "?"
    mchprs = ((cert.get("tools", {}).get("rsv") or {}).get("mchprs_rev") or "?")[:8]
    print(f"""
ESTABLISHED
  (A) miter.aag (sha256 {h['miter.aag'][:16]}..) has output _rsv_bad = 0 under all 2^{enc['inputs']}
      assignments to its {enc['inputs']} inputs ({len(ins)} named after the spec inputs, {enc['inputs'] - len(ins)} unnamed).""")
    if not a.proof_only:
        print(f"""  (B) Hence, for layout input.rsl (sha256 {h['input.rsl'][:16]}..) and spec input_spec.v
      (sha256 {h['input_spec.v'][:16]}..), top {top}: for every lever assignment, and every value of every
      x in the spec (x constants, undriven nets, out-of-range selects, division by zero), each lamp
      of the graph2v model of the layout's redpiler graph equals the spec output of the same name.
      The chain input.rsl -> graph.json -> impl.v -> miter.v -> miter.aag was recomputed here.""")
    print(f"""
TRUSTED for (A): tools/aig2cnf.py (Tseitin encoder); the proof checkers, of which all that ran
  accepted, so ONE correct checker suffices: rup_check in this file, cake_lpr (verified in CakeML;
  its C wrapper is trusted; required), lrat-check (drat-trim @ {lrat_commit[:8]}; known unsound, it
  accepts the proof "k 0 0"); Python (hashlib, file comparison) and this script.
  NOT trusted: CaDiCaL, and whoever produced DIR (every file is re-hashed or recomputed).""")
    if not a.proof_only:
        print(f"""TRUSTED in addition for (B): rsv + MCHPRS @ {mchprs} (placement, redpiler extraction),
  tools/graph2v.py (the semantics), verify.py (port checks, miter text, Yosys script, divzero map),
  Yosys ({verify.run(['yosys', '-V']).stdout.split(' (')[0]}: read_verilog, hierarchy, proc, flatten, techmap, chtype,
  setundef, aigmap, check, write_aiger).""")
    print("""NOT COVERED: timing, glitches and settling; agreement of the model with vanilla Minecraft
  (only the funnel's cosim, not re-run here, checks the model against the MCHPRS engines);
  that the spec says what its author meant. See docs/CERTIFICATE.md.""")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as e:   # missing or malformed files
        print(f"\nNOT ESTABLISHED: {type(e).__name__}: {e}")
        sys.exit(1)
