#!/usr/bin/env python3
"""Certificate bundles: layer (A) of a funnel ACCEPT, checkable with cake_lpr alone (docs/CERTIFICATE.md, Bundles).

  cert_bundle.py OUT_DIR LAYOUT.rsl [LAYOUT.rsl ...] [--spec S.v --top T]
  cert_bundle.py OUT_DIR --suite [--only GLOB[,GLOB...]]      seeds and candidates of circuits/*/spec.v
  cert_bundle.py --list [--suite ...]                          print the layout/spec/top triples and stop

For each layout, tools/verify.py runs with --keep into a work directory, and only an accepted layout is
copied to OUT_DIR/<name>/ together with check.sh, README.md and CHECKSUMS. A layout that is not accepted is
skipped, with the failing stage. Nothing is re-implemented here: the certify stage is verify.py's.

By default verify.py runs with --certify-only (stages 1-5: extract, subset, ports, prove, certify; no Lean, cosim or
metrics), which ends with the verdict PROOF-ACCEPT, and that is what such a bundle records. --full runs the whole
funnel and needs Lean and the engines; its verdict is ACCEPT.

Without --spec the spec is <layout dir>/spec.v (mutants/ counts as its parent), and the top module is the first
module in the spec, as in `make verify`. Layouts are processed one after another.
"""
import argparse
import fnmatch
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import verify  # noqa: E402  (BOUND, sha256, CAKE_LPR)

VERIFY = os.path.join(TOOLS, "verify.py")
CHECK_SH = os.path.join(TOOLS, "bundle_check.sh")
AIG2CNF = os.path.join(TOOLS, "aig2cnf.py")
EXTRA = ["certificate.json", "aig2cnf.py"]           # besides verify.BOUND, the bundle carries these two
MIN_FILES = list(verify.BOUND) + EXTRA

README = """# Certificate bundle: {name}

One accepted redstone layout, packaged so that its proof layer can be checked with a verified LRAT checker
and nothing else: no Python code of ours, no Yosys, no MCHPRS.

- layout `input.rsl` (from `{layout}`), spec `input_spec.v`, top module `{top}`
- {n_in} levers (inputs) and {n_out} lamps (outputs)
- verdict recorded in `certificate.json`: **{verdict}**. {verdict_note}
- `miter.aag`: {aig_inputs} inputs, {aig_ands} AND gates. `miter.cnf`: {cnf_vars} variables, {cnf_clauses} clauses,
  {cnf_bytes} bytes. `miter.lrat`: {lrat_bytes} bytes.

## Check it

    ./check.sh                # needs sha256sum or shasum, and cake_lpr on PATH (or CAKE_LPR=/path/to/cake_lpr)
    ./check.sh --encoding     # also re-derives miter.cnf from miter.aag with the bundled aig2cnf.py (needs python3)

Exit status 0 and the last line `RESULT: VERIFIED` mean that every step below passed. Status 1 is a failed check,
status 2 is a missing tool or file. `cake_lpr` exits 0 even when it rejects a proof, so `check.sh` requires its
exact stdout line `s VERIFIED UNSAT`.

## What a pass proves: layer (A)

1. All ten sha256 values in `certificate.json` match the files, and `CHECKSUMS` matches every file of the bundle.
2. `cake_lpr miter.cnf miter.lrat` prints `s VERIFIED UNSAT`: `miter.lrat` is a valid LRAT refutation of
   `miter.cnf`, so no assignment satisfies the CNF. `cake_lpr` is a proof checker verified in CakeML/HOL4. CaDiCaL,
   which wrote the proof, is not trusted.
3. `miter.cnf` is a plain Tseitin encoding of `miter.aag`, written by `aig2cnf.py` (110 lines, included) and nothing
   else: AIGER variable v is CNF variable v, one extra variable stands for the constant false (a unit clause), each
   AND gate gives 3 clauses (g -> a, g -> b, a & b -> g), and a final unit clause asserts the single output
   `_rsv_bad`. Nothing is simplified, so the CNF has 3 * ANDs + 2 clauses. `./check.sh --encoding` re-runs the
   encoder and compares the bytes. Without that flag this link is not checked by the script, only by reading
   `aig2cnf.py` (whose hash `certificate.json` records) and the CNF.

Together: the AIG `miter.aag` has output `_rsv_bad` = 0 for every assignment of its inputs. That is layer (A) of
docs/CERTIFICATE.md in the repository.

## What it does not prove

- **Layer (B).** That `miter.aag` is the miter of `input_spec.v` and of the model of `input.rsl` is not checked
  here. That chain (`input.rsl` -> `graph.json` by rsv/MCHPRS -> `impl.v` by graph2v.py -> `miter.v` -> `miter.aag`
  by Yosys) needs the pinned tools. All its files are in this directory and bound by hash. From a checkout of the
  repository: `python3 tools/check_cert.py <this directory>` re-derives it byte for byte (`--proof-only` skips it).
- **The game.** The model is the steady state of the redpiler graph. Agreement with Minecraft, timing, glitches and
  settling are covered only by the funnel's co-simulation, and not by this bundle.
- **Other funnel stages.** {stages_note}
- **Local details.** `certificate.json` is the file verify.py wrote. It also records paths and tool versions of the
  machine that made the bundle.

## Files

| file | role |
|---|---|
| `check.sh`, `CHECKSUMS`, `README.md` | this check; sha256 of every other file; this text |
| `certificate.json` | hashes of the ten bound files, sizes, tool versions, funnel verdict |
| `miter.cnf`, `miter.lrat` | the CNF and its LRAT refutation (checked by `cake_lpr`) |
| `miter.aag`, `aig2cnf.py` | the AIG that the CNF encodes, and the encoder |
| `input.rsl`, `input_spec.v`, `graph.json`, `impl.v`, `miter.v`, `aiger.ys`, `divzero_map.v` | layer (B) derivation |
"""


def first_module(spec):
    m = re.search(r"^\s*module\s+([A-Za-z_]\w*)", open(spec, encoding="utf-8", errors="replace").read(), re.M)
    return m.group(1) if m else None


def spec_for(layout):
    d = os.path.dirname(os.path.abspath(layout))
    if os.path.basename(d) == "mutants":
        d = os.path.dirname(d)
    return os.path.join(d, "spec.v")


def suite_layouts(only):
    """Seeds and candidates of every circuit, as tools/run_suite.py lists them (mutants are expected REJECTs)."""
    out = []
    for spec in sorted(glob.glob(os.path.join(ROOT, "circuits", "*", "spec.v"))):
        d = os.path.dirname(spec)
        if only and not any(fnmatch.fnmatch(os.path.basename(d), g) for g in only):
            continue
        seed = os.path.join(d, "seed.rsl")
        if os.path.exists(seed):
            out += [seed] + sorted(glob.glob(os.path.join(d, "cand_*.rsl")))
    return out


def bundle_name(layout, taken):
    rel = os.path.relpath(os.path.abspath(layout), ROOT)
    parts = [p for p in os.path.splitext(rel)[0].split(os.sep) if p not in ("..", "")]
    if parts and parts[0] == "circuits":
        parts = parts[1:]
    elif rel.startswith(".."):
        parts = parts[-2:]
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", "__".join(parts))
    n, base = 1, name
    while name in taken:
        n += 1
        name = f"{base}__{n}"
    taken.add(name)
    return name


def sh_check(bundle, cake):
    """Run the bundle's own check.sh -> (ok, last line of output)."""
    env = dict(os.environ)
    if cake:
        env["CAKE_LPR"] = cake
    r = subprocess.run(["sh", os.path.join(bundle, "check.sh")], capture_output=True, text=True, env=env)
    lines = (r.stdout + r.stderr).strip().splitlines()
    return r.returncode == 0, (lines[-1] if lines else f"rc={r.returncode}")


def make_bundle(layout, spec, top, out_dir, name, full, work_root, keep_work, cake):
    """-> (status, detail): status 'ok' (bundle written), 'skip' (not accepted) or 'error'."""
    work = tempfile.mkdtemp(prefix=name + "_", dir=work_root)
    rep_path = os.path.join(work, "report.json")
    keep = os.path.join(work, "w")
    cmd = [sys.executable, VERIFY, layout, "--spec", spec, "--top", top, "--keep", keep, "--json", rep_path]
    if not full:
        cmd.append("--certify-only")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
        rep = json.load(open(rep_path)) if os.path.exists(rep_path) else None
        want = "ACCEPT" if full else "PROOF-ACCEPT"
        if rep is None:
            return "error", "verify.py wrote no report: " + ((r.stderr.strip().splitlines() or ["?"])[-1])
        if rep["verdict"] != want or r.returncode != 0:
            bad = next(((k, v.get("msg", "")) for k, v in rep["stages"].items() if not v["ok"]), None)
            return "skip", f"verdict {rep['verdict']}" + (f", stage {bad[0]}: {bad[1][:160]}" if bad else "")
        # The certificate must describe exactly the files we are about to ship.
        cert = json.load(open(os.path.join(keep, "certificate.json")))
        if cert["funnel"]["verdict"] != want or sorted(cert["sha256"]) != sorted(verify.BOUND):
            return "error", "certificate.json does not carry the expected verdict and file list"
        for f in verify.BOUND:
            if verify.sha256(os.path.join(keep, f)) != cert["sha256"][f]:
                return "error", f"{f} does not match certificate.json"
        dst = os.path.join(out_dir, name)
        shutil.rmtree(dst, ignore_errors=True)
        os.makedirs(dst)
        for f in verify.BOUND + ["certificate.json"]:
            shutil.copyfile(os.path.join(keep, f), os.path.join(dst, f))
        shutil.copyfile(AIG2CNF, os.path.join(dst, "aig2cnf.py"))
        shutil.copyfile(CHECK_SH, os.path.join(dst, "check.sh"))
        os.chmod(os.path.join(dst, "check.sh"), 0o755)
        size = lambda f: os.path.getsize(os.path.join(dst, f))
        full_note = "All stages of the funnel passed (extract, subset, ports, prove, certify, Lean, cosim)."
        part_note = ("Stages extract, subset, ports, prove and certify passed. The Lean and co-simulation stages "
                     "were not run for this bundle (`skipped_stages` in `certificate.json`), so this is not a "
                     "funnel ACCEPT.")
        n_in, n_out = len(cert["inputs"]), len(cert["outputs"])
        open(os.path.join(dst, "README.md"), "w").write(README.format(
            name=name, layout=layout, top=top, n_in=n_in, n_out=n_out, verdict=cert["funnel"]["verdict"],
            verdict_note=("Every stage of `verify.py` passed." if full else
                          "Only the proof stages ran (`verify.py --certify-only`)."),
            aig_inputs=cert["aig"]["inputs"], aig_ands=cert["aig"]["ands"], cnf_vars=cert["cnf"]["vars"],
            cnf_clauses=cert["cnf"]["clauses"], cnf_bytes=size("miter.cnf"), lrat_bytes=size("miter.lrat"),
            stages_note=full_note if full else part_note))
        names = sorted(f for f in os.listdir(dst) if f != "CHECKSUMS")
        open(os.path.join(dst, "CHECKSUMS"), "w").write("".join(f"{verify.sha256(os.path.join(dst, f))}  {f}\n"
                                                               for f in names))
        info = {"cnf_bytes": size("miter.cnf"), "lrat_bytes": size("miter.lrat"), "verdict": cert["funnel"]["verdict"],
                "cnf": cert["cnf"], "ands": cert["aig"]["ands"], "lrat_lemmas": cert["lrat"]["lemmas"],
                "dir_bytes": sum(size(f) for f in os.listdir(dst)), "cake_lpr_in_certify": cert["checkers"].get("cake_lpr")}
        if cake:
            ok, last = sh_check(dst, cake)
            info["check_sh"] = "ok" if ok else f"FAILED: {last}"
            if not ok:
                return "error", f"check.sh failed on the fresh bundle: {last}"
        else:
            info["check_sh"] = "not run (no cake_lpr)"
        return "ok", info
    finally:
        if not keep_work:
            shutil.rmtree(work, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("out_dir", nargs="?", help="output directory; one subdirectory per accepted layout")
    ap.add_argument("layouts", nargs="*", help="layouts (.rsl)")
    ap.add_argument("--spec", help="spec for every listed layout (default: spec.v next to the layout)")
    ap.add_argument("--top", help="top module (default: first module of the spec)")
    ap.add_argument("--suite", action="store_true", help="add the seeds and candidates of circuits/*/spec.v")
    ap.add_argument("--only", help="with --suite: comma-separated globs on the circuit directory names, e.g. 'add4*,xor2'")
    ap.add_argument("--full", action="store_true", help="run the whole funnel (Lean, cosim): verdict ACCEPT, not PROOF-ACCEPT")
    ap.add_argument("--list", action="store_true", help="print the layout/spec/top triples and stop")
    ap.add_argument("--work", help="directory for the work files (default: OUT_DIR/.work)")
    ap.add_argument("--keep-work", action="store_true", help="keep the verify.py work directories")
    a = ap.parse_args()
    # `--list --suite` has no out_dir: the first positional is then a layout.
    if a.list and a.out_dir and not os.path.isdir(a.out_dir) and a.out_dir.endswith((".rsl", ".rsi")):
        a.layouts.insert(0, a.out_dir)
        a.out_dir = None
    layouts = list(a.layouts) + (suite_layouts([g for g in (a.only or "").split(",") if g]) if a.suite else [])
    if not layouts:
        ap.error("no layouts: give LAYOUT.rsl arguments or --suite")
    if not a.list and not a.out_dir:
        ap.error("OUT_DIR is required")
    jobs, taken = [], set()
    for lay in layouts:
        spec = a.spec or spec_for(lay)
        top = a.top or (first_module(spec) if os.path.isfile(spec) else None)
        jobs.append((lay, spec, top, bundle_name(lay, taken)))
    if a.list:
        for lay, spec, top, name in jobs:
            print(f"{name}\t{os.path.relpath(lay)}\t{os.path.relpath(spec)}\t{top}")
        return 0

    out_dir = os.path.abspath(a.out_dir)
    os.makedirs(out_dir, exist_ok=True)
    work_root = os.path.abspath(a.work or os.path.join(out_dir, ".work"))
    os.makedirs(work_root, exist_ok=True)
    cake = os.environ.get("CAKE_LPR") or (verify.CAKE_LPR if os.path.isfile(verify.CAKE_LPR) else None) \
        or shutil.which("cake_lpr")
    built, skipped, errors, index = 0, 0, 0, []
    w = max(len(j[3]) for j in jobs)
    for lay, spec, top, name in jobs:
        if not os.path.isfile(lay) or not os.path.isfile(spec) or not top:
            errors += 1
            print(f"{name:<{w}}  ERROR: missing layout/spec or no module in {spec}", flush=True)
            continue
        st, info = make_bundle(lay, spec, top, out_dir, name, a.full, work_root, a.keep_work, cake)
        if st == "ok":
            built += 1
            print(f"{name:<{w}}  miter.cnf {info['cnf_bytes']:>9} B ({info['cnf']['clauses']} clauses)  "
                  f"miter.lrat {info['lrat_bytes']:>9} B  {info['verdict']}  check.sh {info['check_sh']}", flush=True)
            index.append((name, info))
        elif st == "skip":
            skipped += 1
            print(f"{name:<{w}}  SKIPPED (not accepted): {info}", flush=True)
        else:
            errors += 1
            print(f"{name:<{w}}  ERROR: {info}", flush=True)
    if index:
        with open(os.path.join(out_dir, "index.tsv"), "w") as f:
            f.write("name\tverdict\tcnf_vars\tcnf_clauses\tcnf_bytes\tlrat_bytes\tlrat_lemmas\tdir_bytes\n")
            for name, i in index:
                f.write(f"{name}\t{i['verdict']}\t{i['cnf']['vars']}\t{i['cnf']['clauses']}\t{i['cnf_bytes']}\t"
                        f"{i['lrat_bytes']}\t{i['lrat_lemmas']}\t{i['dir_bytes']}\n")
        with open(os.path.join(out_dir, "check_all.sh"), "w") as f:
            f.write("#!/bin/sh\n# Run check.sh of every bundle in this directory (cake_lpr on PATH or CAKE_LPR=...).\n"
                    "cd \"$(dirname \"$0\")\" || exit 2\nbad=0; n=0\nfor d in */; do\n"
                    "  [ -f \"$d/check.sh\" ] || continue\n  n=$((n + 1))\n"
                    "  if out=$(sh \"$d/check.sh\" 2>&1); then echo \"ok    $d\"; else echo \"FAIL  $d\"; "
                    "echo \"$out\" | tail -n 3; bad=$((bad + 1)); fi\ndone\n"
                    "echo \"$n bundles, $bad failed\"\n[ \"$n\" -gt 0 ] && [ \"$bad\" = 0 ]\n")
        os.chmod(os.path.join(out_dir, "check_all.sh"), 0o755)
    if not a.keep_work:
        try:
            os.rmdir(work_root)
        except OSError:
            pass
    print(f"\n{built} bundles in {out_dir}, {skipped} skipped (not accepted), {errors} errors")
    return 0 if built and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
