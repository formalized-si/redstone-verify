#!/bin/bash
# usage: rc_default_box.sh MAXRSS_KB TIMEOUT_S C1 C2 ...
# The unmodified CLI on the RC-dialect Verilog: redstone-compiler C.v C_default.nbt (default config,
# no sampling limit), one at a time, killed above MAXRSS_KB or TIMEOUT_S.
S=<host-home>/tp/t
m=$1; tmo=$2; shift 2
cd $S/rc_in
for n in "$@"; do
  rm -rf ${n}_default.snapshot ${n}_default.rsnap
  start=$(date +%s)
  $S/redstone-compiler/target/release/redstone-compiler $n.v ${n}_default.nbt > ${n}_default.log 2>&1 &
  pid=$!
  peak=0
  while kill -0 $pid 2>/dev/null; do
    rss=$(ps -o rss= -p $pid | tr -d ' ')
    [ -n "$rss" ] && [ "$rss" -gt "$peak" ] && peak=$rss
    if [ -n "$rss" ] && [ "$rss" -gt "$m" ]; then kill -9 $pid; echo "KILLED rss=$rss" >> ${n}_default.log; fi
    if [ $(( $(date +%s) - start )) -gt $tmo ]; then kill -9 $pid; echo "KILLED timeout" >> ${n}_default.log; fi
    sleep 1
  done
  wait $pid; rc=$?
  echo "exit=$rc seconds=$(( $(date +%s) - start )) peak_rss_kb=$peak" >> ${n}_default.log
  echo "$n default exit=$rc seconds=$(( $(date +%s) - start )) peak_rss_kb=$peak $(grep -o 'Error.*' ${n}_default.log | head -1)"
done
