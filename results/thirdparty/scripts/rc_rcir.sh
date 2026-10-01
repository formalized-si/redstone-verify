#!/bin/bash
# usage: rc_rcir.sh NAME SAMPLES [MAXRSS_KB] [TIMEOUT_S]
# Takes rc_in/NAME.routable.rcir (rc_lower output = what the CLI writes to ir/routable.rcir),
# sets `combinational-samples SAMPLES` (the only change), compiles it with the unmodified CLI;
# kills the run above MAXRSS_KB or TIMEOUT_S.
S=<scratch>
cd $S/rc_in
n=$1; k=$2; maxrss=${3:-7000000}; tmo=${4:-900}
sed -e "s/combinational-samples none;/combinational-samples $k;/" $n.routable.rcir > ${n}_s$k.rcir
rm -rf ${n}_s$k.snapshot ${n}_s$k.rsnap
start=$(date +%s)
$S/redstone-compiler/target/release/redstone-compiler ${n}_s$k.rcir ${n}_s$k.nbt > ${n}_s$k.log 2>&1 &
pid=$!
peak=0
while kill -0 $pid 2>/dev/null; do
  rss=$(ps -o rss= -p $pid | tr -d ' ')
  [ -n "$rss" ] && [ "$rss" -gt "$peak" ] && peak=$rss
  if [ -n "$rss" ] && [ "$rss" -gt "$maxrss" ]; then kill -9 $pid; echo "KILLED rss=$rss" >> ${n}_s$k.log; fi
  now=$(date +%s)
  if [ $((now-start)) -gt $tmo ]; then kill -9 $pid; echo "KILLED timeout" >> ${n}_s$k.log; fi
  sleep 1
done
wait $pid; rc=$?
end=$(date +%s)
echo "exit=$rc seconds=$((end-start)) peak_rss_kb=$peak" >> ${n}_s$k.log
echo "$n samples=$k exit=$rc seconds=$((end-start)) peak_rss_kb=$peak $(grep -o 'Error.*' ${n}_s$k.log | head -1)"
