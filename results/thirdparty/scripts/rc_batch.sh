#!/bin/bash
# usage: rc_batch.sh SAMPLES MAXRSS_KB TIMEOUT_S C1 C2 ...
S=<scratch>
k=$1; m=$2; t=$3; shift 3
for c in "$@"; do
  bash $S/rc_rcir.sh $c $k $m $t
done
