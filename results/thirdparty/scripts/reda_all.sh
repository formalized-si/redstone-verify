#!/bin/bash
# Compile every circuits/*/spec.v with REDA (build_circuit verilog FILE TOP), one directory per circuit.
S=<scratch>
W=<repo>/.claude/worktrees/agent-af4ec06eebb163abc
export REDA_PYTHON=$S/venv/bin/python
for c in "$@"; do
  d=$S/reda_out/$c
  mkdir -p $d && cd $d
  cp $W/circuits/$c/spec.v $c.v
  top=$(sed -nE 's/^[[:space:]]*module[[:space:]]+([A-Za-z_][A-Za-z0-9_]*).*/\1/p' $c.v | head -1)
  start=$(date +%s)
  timeout 1800 $S/REDA/target/release/build_circuit verilog $c.v $top > build.log 2>&1
  rc=$?
  end=$(date +%s)
  echo "exit=$rc seconds=$((end-start)) top=$top" >> build.log
  echo "$c exit=$rc seconds=$((end-start))"
done
