#!/bin/bash
# For each circuit: (1) Yosys equivalence of rc_in/C.v (RC dialect) with circuits/C/spec.v,
# (2) RC frontend: lower to routable RCIR (rc_in/C.routable.rcir).
S=<scratch>
W=<repo>/.claude/worktrees/agent-af4ec06eebb163abc
cd $S/rc_in
for c in "$@"; do
  top=$(sed -nE 's/^[[:space:]]*module[[:space:]]+([A-Za-z_][A-Za-z0-9_]*).*/\1/p' $c.v | head -1)
  sed "s/^module $top(/module ${top}_rc(/" $c.v > eq_$c.v
  yosys -q -p "read_verilog $W/circuits/$c/spec.v; read_verilog eq_$c.v; prep; miter -equiv -flatten -make_assert $top ${top}_rc miter; sat -verify -prove-asserts -show-ports miter" > eq_$c.log 2>&1
  eq=$([ $? = 0 ] && echo EQUIV || echo NOT-EQUIV)
  $S/redstone-compiler/target/release/rc_lower $c.v > $c.routable.rcir 2> $c.lower.err
  rc=$?
  nodes=$(grep -c "^  node" $c.routable.rcir)
  echo "$c yosys=$eq rc_lower_exit=$rc leaf_nodes=$nodes $(head -c 200 $c.lower.err | tr '\n' ' ')"
done
