# Redstone design hints (learned from MCHPRS @ a056d7f3, matches vanilla for these cases)

Read first: docs/RSL.md (layout format) and docs/SEMANTICS.md.

Tools (run from the repository root):
- Quick engine truth table: `python3 results/llm_design/materials/tt.py L.rsl 'y=a^b;c=a&b'` (python expr per output; prints MISMATCH rows, block count)
- Acceptance (the only thing that counts): `python3 tools/verify.py L.rsl --spec spec.v --top <module> --keep <your dir>/k_<name> [--seed seed.rsl]`
  ACCEPT needs: buildable layout, supported combinational subset, 1-bit ports equal to lever/lamp names,
  SAT proof, DRAT certificate, cosim on both MCHPRS backends equal to model and spec.

Mechanics that matter:
- Grid: rows = z (north->south), tokens = x (west->east). `layer` = y=1, next `layer` = y=2 ...
  Auto sandstone floor under layer-1 wires/torches/repeaters/comparators/levers. Components on layer 2+
  need a full block below (`#` or a lamp `O:`); a wall torch `tD` needs a full block BEHIND it (on the side
  opposite to D). Otherwise extract fails ("unbuildable layout").
- Wire shape follows vanilla placement: a wire connects to adjacent wires and to redstone components
  (torches, levers, comparators on any side, repeaters only front/back); NOT to plain blocks or lamps.
  A wire with one connection extends straight through (points into the block/lamp on the far side);
  a corner or T only points where it connects. A wire powers the block it points into (weak power) and
  the block under it. Adjacent wires ALWAYS merge into one net: keep different signals >= 1 cell apart
  (diagonal neighbours on the same layer do not connect).
- Signal strength: lever/torch/repeater output 15; each wire block -1; after 15 blocks it is 0.
- A lever powers adjacent wires and lamps directly, strongly powers the block it stands on, and gives
  15 to a comparator directly in front of it (comparator back input). A torch powers adjacent wires,
  lamps, and the block above; a torch hanging on a powered block turns off (NOT/NOR = wire-OR into a block + torch).
- Comparator `sD`/`cD` outputs toward D; back input from the opposite side; side inputs from the two
  perpendicular neighbours but ONLY from wires, repeaters, comparators (NOT from torches or levers).
  subtract: out = max(back - max(side), 0), so a AND NOT b needs side strength >= back strength
  (a repeater `r1D` lifts a side signal back to 15). compare: out = back if back >= side else 0.
- A comparator/repeater/torch directly facing a lamp lights it; two comparators facing the same lamp = OR.
- Crossing two signals needs a second layer (wire on sandstone on layer 2, climbing via blocks) or a
  repeater/comparator bridge.
- Metric: `blocks` from `rsv stats` counts every non-air block including levers, lamps and auto floor.
