#!/bin/sh
# Small end-to-end artifact check. Full evaluation: make check; make bundle-suite.
set -eu
cd "$(dirname "$0")/.."
make setup
mkdir -p build/artifact-smoke
python3 - <<'PY'
import hashlib
from pathlib import Path
for line in Path('artifact/FROZEN.sha256').read_text().splitlines():
    digest, name = line.split('  ', 1)
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, name
print('81 frozen source hashes verified')
PY
python3 tools/verify.py circuits/not/seed.rsl --spec circuits/not/spec.v --top not1 \
    --keep build/artifact-smoke/not --json build/artifact-smoke/not.json
python3 tools/check_cert.py build/artifact-smoke/not
python3 - <<'PY'
import json, subprocess, sys
from pathlib import Path
spec = Path('circuits/or17/spec.v')
import re
top = re.search(r'module\s+(\w+)', spec.read_text()).group(1)
out = Path('build/artifact-smoke/mutant.json')
p = subprocess.run([sys.executable, 'tools/verify.py', 'circuits/or17/mutants/no_repeater.rsl',
                    '--spec', str(spec), '--top', top, '--json', str(out)])
assert p.returncode == 1, p.returncode
r = json.loads(out.read_text())
assert r['verdict'] == 'REJECT' and not r['stages']['prove']['ok'], r
PY
make bundle-test ARGS='--bundle results/bundles_example/not__seed'
make exp-enc-check EXP_CHECK_N=100
python3 artifact/check_imports.py
python3 paper/gen.py
echo 'ARTIFACT SMOKE PASSED: full ACCEPT, proof-based REJECT, certificate rederivation, bundle tamper checks, encoder checks, imported controls, paper data'
