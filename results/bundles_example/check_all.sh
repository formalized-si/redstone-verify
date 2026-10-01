#!/bin/sh
# Run check.sh of every bundle in this directory (cake_lpr on PATH or CAKE_LPR=...).
cd "$(dirname "$0")" || exit 2
bad=0; n=0
for d in */; do
  [ -f "$d/check.sh" ] || continue
  n=$((n + 1))
  if out=$(sh "$d/check.sh" 2>&1); then echo "ok    $d"; else echo "FAIL  $d"; echo "$out" | tail -n 3; bad=$((bad + 1)); fi
done
echo "$n bundles, $bad failed"
[ "$n" -gt 0 ] && [ "$bad" = 0 ]
