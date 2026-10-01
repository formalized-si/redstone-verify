#!/bin/sh
# check.sh -- check a redstone-pce certificate bundle with the verified LRAT checker cake_lpr.
#
#   ./check.sh              hashes + cake_lpr on (miter.cnf, miter.lrat)
#   ./check.sh --encoding   also re-derive miter.cnf from miter.aag with the bundled aig2cnf.py
#                           (needs python3) and require the same bytes
#
# Needs only: sha256sum or shasum, sed, grep, awk, cut, mktemp, and cake_lpr (on PATH, or
# CAKE_LPR=/path/to/cake_lpr). No Python, Yosys or MCHPRS, except for --encoding (python3).
# Exit status: 0 = every check passed, 1 = a check FAILED, 2 = cannot run (missing tool or file).
# See README.md in this directory for what a pass proves and what it does not.
set -u

say()  { printf '%s\n' "$*"; }
fail() { say "FAIL  $*"; say "RESULT: NOT VERIFIED"; exit 1; }
die()  { say "ERROR $*"; exit 2; }

cd "$(dirname "$0")" || exit 2
encoding=0
for a in "$@"; do
  case $a in --encoding) encoding=1 ;; *) die "usage: check.sh [--encoding]" ;; esac
done

if command -v sha256sum >/dev/null 2>&1; then
  hash256() { sha256sum "$1" | cut -d' ' -f1; }
elif command -v shasum >/dev/null 2>&1; then
  hash256() { shasum -a 256 "$1" | cut -d' ' -f1; }
else
  die "need sha256sum or shasum"
fi

# The ten files certificate.json must bind (the same list as tools/verify.py BOUND).
required="input.rsl input_spec.v graph.json impl.v miter.v divzero_map.v aiger.ys miter.aag miter.cnf miter.lrat"

# 1. Every hash in certificate.json ("sha256" object, one "name": "hex" line each) matches its file.
[ -f certificate.json ] || die "certificate.json is missing"
[ "$(grep -c '^ "sha256": {$' certificate.json)" = 1 ] || fail "certificate.json: no single top-level sha256 object"
block=$(sed -n '/^ "sha256": {$/,/^ },\{0,1\}$/p' certificate.json)
body=$(printf '%s\n' "$block" | sed '1d;$d')
[ -n "$body" ] || fail "certificate.json: empty sha256 object"
bad=$(printf '%s\n' "$body" | grep -Ev '^  "[A-Za-z0-9_.]+": "[0-9a-f]{64}",?$')
[ -z "$bad" ] || fail "certificate.json: malformed sha256 entry: $bad"
listed=$(printf '%s\n' "$body" | sed -E 's/^  "([^"]+)": "([0-9a-f]+)",?$/\1 \2/')
[ "$(printf '%s\n' "$listed" | wc -l | tr -d ' ')" = 10 ] || fail "certificate.json binds other than exactly 10 files"
for r in $required; do
  [ "$(printf '%s\n' "$listed" | awk -v r="$r" '$1 == r { n++ } END { print n + 0 }')" = 1 ] ||
    fail "certificate.json does not bind $r exactly once"
done
while read -r name want; do
  [ -f "$name" ] || fail "$name is missing"
  got=$(hash256 "$name")
  [ "$got" = "$want" ] || fail "$name: sha256 $got differs from certificate.json ($want)"
done <<EOF
$listed
EOF
say "ok    10 sha256 in certificate.json match miter.cnf, miter.lrat and the 8 derivation files"

# 2. CHECKSUMS (transport integrity of every file in the bundle, certificate.json included).
[ -f CHECKSUMS ] || fail "CHECKSUMS is missing"
nsum=0
while read -r want name || [ -n "$want" ]; do
  case $want in
    *[!0-9a-f]* | "") fail "CHECKSUMS: malformed line for '$name'" ;;
  esac
  [ ${#want} = 64 ] || fail "CHECKSUMS: malformed hash for '$name'"
  case $name in
    "" | */* | .* ) fail "CHECKSUMS: unexpected file name '$name'" ;;
  esac
  [ -f "$name" ] || fail "CHECKSUMS lists $name, which is missing"
  got=$(hash256 "$name")
  [ "$got" = "$want" ] || fail "$name: sha256 $got differs from CHECKSUMS ($want)"
  nsum=$((nsum + 1))
done < CHECKSUMS
for r in certificate.json miter.cnf miter.lrat; do
  grep -q "  $r\$" CHECKSUMS || fail "CHECKSUMS does not list $r"
done
say "ok    CHECKSUMS: $nsum files match"

# 3. Optional: miter.cnf is exactly what the bundled Tseitin encoder makes of miter.aag.
if [ "$encoding" = 1 ]; then
  command -v python3 >/dev/null 2>&1 || die "--encoding needs python3"
  [ -f aig2cnf.py ] || die "--encoding needs aig2cnf.py in the bundle"
  want=$(sed -n 's/^   *"aig2cnf.py": "\([0-9a-f]\{64\}\)",\{0,1\}$/\1/p' certificate.json)
  [ -n "$want" ] && [ "$(printf '%s\n' "$want" | wc -l | tr -d ' ')" = 1 ] ||
    fail "certificate.json does not record one hash of aig2cnf.py"
  [ "$(hash256 aig2cnf.py)" = "$want" ] || fail "aig2cnf.py is not the encoder that certificate.json names"
  tmp=$(mktemp -d) || die "mktemp failed"
  trap 'rm -rf "$tmp"' EXIT
  python3 aig2cnf.py miter.aag "$tmp/miter.cnf" >/dev/null 2>"$tmp/err" ||
    fail "aig2cnf.py rejects miter.aag: $(tail -n 1 "$tmp/err")"
  cmp -s "$tmp/miter.cnf" miter.cnf || fail "miter.cnf is not aig2cnf.py's encoding of miter.aag"
  say "ok    encoding: aig2cnf.py miter.aag is byte-identical to miter.cnf"
fi

# 4. The verified checker. It exits 0 even when it rejects, so the verdict is the exact stdout line.
cake=${CAKE_LPR:-cake_lpr}
command -v "$cake" >/dev/null 2>&1 || die "cake_lpr not found (put it on PATH or set CAKE_LPR=/path/to/cake_lpr)"
errf=$(mktemp) || die "mktemp failed"
out=$("$cake" miter.cnf miter.lrat 2>"$errf")
rc=$?
if [ "$rc" = 0 ] && printf '%s\n' "$out" | grep -qx 's VERIFIED UNSAT'; then
  rm -f "$errf"
  say "ok    cake_lpr miter.cnf miter.lrat: s VERIFIED UNSAT"
else
  last=$( (printf '%s\n' "$out"; cat "$errf") | grep . | tail -n 1)
  rm -f "$errf"
  fail "cake_lpr did not print 's VERIFIED UNSAT' (rc=$rc): ${last:-no output}"
fi

say "RESULT: VERIFIED (layer A: miter.lrat refutes miter.cnf; see README.md for what that covers)"
exit 0
