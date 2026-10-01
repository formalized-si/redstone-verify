#!/usr/bin/env python3
"""Tamper tests for certificate bundles (tools/cert_bundle.py, docs/CERTIFICATE.md "Bundles").

  test_bundle.py                    build the bundle of circuits/not/seed.rsl in a scratch directory and test it
  test_bundle.py --bundle DIR       test an existing bundle (needs only python3, sh and cake_lpr: no Yosys, no rsv)

Each case copies the bundle, damages it, runs `check.sh`, and requires exit status 1 (a failed check, with
the expected message; status 2 would mean "could not run" and does not count) or, for the two documented limits
and the control, status 0. cake_lpr: $CAKE_LPR, third_party/cake_lpr/cake_lpr, or PATH. Exit 0 iff every case
behaves as expected.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def flip(d, f, frac=0.5):
    """Flip the low bit of the first digit at or after `frac` of the file (never the CNF header line)."""
    p = os.path.join(d, f)
    b = bytearray(open(p, "rb").read())
    i = next(k for k in range(int(len(b) * frac), len(b)) if 0x30 <= b[k] <= 0x39)
    b[i] ^= 1
    open(p, "wb").write(bytes(b))


def rehash(d, *files):
    """Make certificate.json and CHECKSUMS agree with the (damaged) files: an attacker who is careful."""
    cp = os.path.join(d, "certificate.json")
    text = open(cp).read()
    old = re.findall(r'^  "([^"]+)": "([0-9a-f]{64})"', text, re.M)
    for name, h in old:
        if name in files:
            assert text.count(h) == 1, name
            text = text.replace(h, sha(os.path.join(d, name)))
    open(cp, "w").write(text)
    refresh_checksums(d)


def refresh_checksums(d):
    names = sorted(f for f in os.listdir(d) if f != "CHECKSUMS")
    open(os.path.join(d, "CHECKSUMS"), "w").write("".join(f"{sha(os.path.join(d, f))}  {f}\n" for f in names))


def flip_cert_hash(d, f):
    """Flip one hex digit of the hash that certificate.json records for f."""
    cp = os.path.join(d, "certificate.json")
    text = open(cp).read()
    m = re.search(r'^(  "%s": ")([0-9a-f])' % re.escape(f), text, re.M)
    text = text[:m.end(2) - 1] + ("0" if m.group(2) != "0" else "1") + text[m.end(2):]
    open(cp, "w").write(text)


def drop_cert_entry(d, f):
    """Delete the line of certificate.json that binds f."""
    cp = os.path.join(d, "certificate.json")
    text = re.sub(r'^  "%s": "[0-9a-f]{64}",?\n' % re.escape(f), "", open(cp).read(), count=1, flags=re.M)
    open(cp, "w").write(text)


def find_cake():
    for c in (os.environ.get("CAKE_LPR"), os.path.join(ROOT, "third_party", "cake_lpr", "cake_lpr"),
              shutil.which("cake_lpr")):
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return os.path.abspath(c)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", help="an existing bundle directory (default: build circuits/not/seed.rsl)")
    a = ap.parse_args()
    cake = find_cake()
    if not cake:
        sys.exit("test_bundle: no cake_lpr (set CAKE_LPR=/path/to/cake_lpr, or make cake_lpr)")
    scratch = tempfile.mkdtemp(prefix="test_bundle_")
    try:
        if a.bundle:
            src = os.path.abspath(a.bundle)
        else:
            out = os.path.join(scratch, "out")
            r = subprocess.run([sys.executable, os.path.join(TOOLS, "cert_bundle.py"), out,
                                os.path.join(ROOT, "circuits", "not", "seed.rsl")], capture_output=True, text=True,
                               env=dict(os.environ, CAKE_LPR=cake))
            print(r.stdout.strip().splitlines()[0] if r.stdout.strip() else r.stderr.strip())
            if r.returncode:
                sys.exit("test_bundle: cert_bundle.py failed:\n" + r.stdout + r.stderr)
            src = os.path.join(out, "not__seed")
        n_case, bad = 0, 0

        def case(name, damage, want_rc, want_msg, args=(), env=None):
            nonlocal n_case, bad
            n_case += 1
            d = os.path.join(scratch, f"case{n_case}")
            shutil.copytree(src, d)
            damage(d)
            e = dict(os.environ, CAKE_LPR=cake)
            e.update(env or {})
            r = subprocess.run(["sh", os.path.join(d, "check.sh"), *args], capture_output=True, text=True, env=e)
            out = r.stdout + r.stderr
            ok = r.returncode == want_rc and want_msg in out
            bad += not ok
            lines = [l for l in out.splitlines() if l.startswith(("FAIL", "ERROR"))] or out.strip().splitlines() or ["-"]
            last = lines[0] if r.returncode else lines[-1]
            print(f"  [{'ok' if ok else 'FAIL'}] {name:<62} rc={r.returncode} (want {want_rc})  {last[:90]}")
            shutil.rmtree(d)

        nop = lambda d: None
        print(f"bundle {src}\ncake_lpr {cake}")
        case("control: untouched bundle", nop, 0, "s VERIFIED UNSAT")
        case("control: --encoding on the untouched bundle", nop, 0, "byte-identical", ("--encoding",))
        # The three requested tampers, in the simplest form: only the one file is damaged.
        case("one byte flipped in miter.lrat", lambda d: flip(d, "miter.lrat"), 1, "miter.lrat: sha256")
        case("one byte flipped in miter.cnf", lambda d: flip(d, "miter.cnf"), 1, "miter.cnf: sha256")
        case("one hex digit flipped in certificate.json's hash of miter.lrat",
             lambda d: flip_cert_hash(d, "miter.lrat"), 1, "miter.lrat: sha256")
        case("one hex digit flipped in certificate.json's hash of miter.cnf",
             lambda d: flip_cert_hash(d, "miter.cnf"), 1, "miter.cnf: sha256")
        # Same, with CHECKSUMS made consistent afterwards: certificate.json's hashes must catch it alone.
        for f in ("miter.lrat", "miter.cnf"):
            case(f"one byte flipped in {f}, CHECKSUMS regenerated",
                 lambda d, f=f: (flip(d, f), refresh_checksums(d)), 1, f"{f}: sha256")
        case("certificate.json hash of miter.lrat flipped, CHECKSUMS regenerated",
             lambda d: (flip_cert_hash(d, "miter.lrat"), refresh_checksums(d)), 1, "miter.lrat: sha256")
        # A careful attacker updates every hash: only cake_lpr can still object.
        for f in ("miter.lrat", "miter.cnf"):
            case(f"one byte flipped in {f}, all hashes updated: cake_lpr must reject",
                 lambda d, f=f: (flip(d, f), rehash(d, f)), 1, "cake_lpr did not print 's VERIFIED UNSAT'")
        nc = int(re.search(r"^p cnf \d+ (\d+)", open(os.path.join(src, "miter.cnf")).read(), re.M).group(1))
        case("proof replaced by the one line 'k 0 0', all hashes updated",
             lambda d: (open(os.path.join(d, "miter.lrat"), "w").write(f"{nc + 1} 0 0\n"), rehash(d, "miter.lrat")),
             1, "cake_lpr did not print 's VERIFIED UNSAT'")
        case("empty proof, all hashes updated",
             lambda d: (open(os.path.join(d, "miter.lrat"), "w").close(), rehash(d, "miter.lrat")),
             1, "cake_lpr did not print 's VERIFIED UNSAT'")
        # Structure of certificate.json and of the bundle.
        case("certificate.json does not bind miter.lrat", lambda d: (drop_cert_entry(d, "miter.lrat"), refresh_checksums(d)),
             1, "exactly 10 files")
        case("miter.lrat deleted", lambda d: os.remove(os.path.join(d, "miter.lrat")), 1, "miter.lrat is missing")
        case("CHECKSUMS deleted", lambda d: os.remove(os.path.join(d, "CHECKSUMS")), 1, "CHECKSUMS is missing")
        case("README.md changed (CHECKSUMS catches files certificate.json does not bind)",
             lambda d: open(os.path.join(d, "README.md"), "a").write("x"), 1, "README.md: sha256")
        # cake_lpr itself.
        case("cake_lpr missing: 'cannot run' (2), never a pass", nop, 2, "cake_lpr not found",
             env={"CAKE_LPR": os.path.join(scratch, "no_such_cake_lpr")})
        case("a 'checker' that prints nothing and exits 0 is not accepted", nop, 1, "did not print 's VERIFIED UNSAT'",
             env={"CAKE_LPR": shutil.which("true")})
        # The documented limit: without --encoding the script does not read miter.aag beyond its hash.
        case("miter.aag damaged, all hashes updated: plain check.sh does not notice (documented limit)",
             lambda d: (flip(d, "miter.aag"), rehash(d, "miter.aag")), 0, "s VERIFIED UNSAT")
        case("... and --encoding does", lambda d: (flip(d, "miter.aag"), rehash(d, "miter.aag")), 1,
             "aig2cnf.py", ("--encoding",))
        print(f"{n_case - bad}/{n_case} cases behaved as expected")
        return 1 if bad else 0
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
