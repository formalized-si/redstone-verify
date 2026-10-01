# Vanilla oracle for the F1/F3 layouts (tools/mc_thirdparty.py, tools/mc_thirdparty_check.py)

## circuits_thirdparty/redstone-compiler/and2/final

- blocks: 28 in the file, 32 placed (with test bench); vectors probed 5, missing []
- removed by vanilla at placement: 0, within 40 ticks: 0, after the last vector: 0, replaced: 0
- outputs stable over 40 more ticks: True
- vanilla vs spec differ at vectors []; vs engine (circuits_thirdparty/redstone-compiler/and2/final/diag_levers_at_ports/layout.rsi) at []
- state after each vector step (1 = lit torch or powered wire), in step order [0, 1, 3, 2, 0]:
  - 8,1,5 wire: 0 1 1 0 0
  - 6,2,4 wall_torch: 0 0 1 0 0
  - 7,2,5 torch: 0 0 0 0 0
  - 9,2,5 wire: 0 1 1 0 0
  - 4,3,5 wire: 0 0 1 1 0
  - 6,3,5 wire: 1 1 0 0 1
  - 7,3,4 wire: 0 1 1 0 0
  - 8,3,4 wire: 0 1 1 0 0
  - 9,3,4 wire: 0 1 1 0 0
  - 4,4,4 wire: 0 0 1 1 0
  - 4,4,6 wire: 0 0 1 1 0
  - 5,4,4 wire: 0 0 1 1 0
  - 5,4,6 wire: 0 0 1 1 0
  - 6,4,5 wall_torch: 1 1 0 0 1
- per-tick trace from placement (1 sample per game tick), 240 samples, run-length coded value x samples:
  - 8,1,5 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 7,2,5 torch: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 9,2,5 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 6,3,5 wire: 1 changes, first at sample 1, last at 1: `0x1 1x239`
  - 7,3,4 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 8,3,4 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 9,3,4 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 6,4,5 wall_torch: 1 changes, first at sample 1, last at 1: `0x1 1x239`
- real-time trace, unfrozen server (1 sample per ~10 game ticks), 120 samples, run-length coded value x samples:
  - 8,1,5 wire: 1 changes, first at sample 1, last at 1: `1x1 0x119`
  - 7,2,5 torch: 1 changes, first at sample 1, last at 1: `1x1 0x119`
  - 9,2,5 wire: 1 changes, first at sample 1, last at 1: `1x1 0x119`
  - 7,3,4 wire: 1 changes, first at sample 1, last at 1: `1x1 0x119`
  - 8,3,4 wire: 1 changes, first at sample 1, last at 1: `1x1 0x119`
  - 9,3,4 wire: 1 changes, first at sample 1, last at 1: `1x1 0x119`
- oscillation_cold: 0 of 14 sampled cells change value
- oscillation_after_levers: 0 of 14 sampled cells change value

## circuits_thirdparty/redstone-compiler/nand2/final

- blocks: 27 in the file, 31 placed (with test bench); vectors probed 5, missing []
- removed by vanilla at placement: 0, within 40 ticks: 0, after the last vector: 0, replaced: 0
- outputs stable over 40 more ticks: True
- vanilla vs spec differ at vectors [[3, 2]]; vs engine (circuits_thirdparty/redstone-compiler/nand2/final/diag_levers_at_ports/layout.rsi) at [[3, 2]]
- state after each vector step (1 = lit torch or powered wire), in step order [0, 1, 3, 2, 0]:
  - 8,1,5 wire: 0 1 1 0 0
  - 7,2,5 torch: 0 0 0 0 0
  - 9,2,5 wire: 0 1 1 0 0
  - 4,3,5 wire: 0 0 1 1 0
  - 6,3,5 wire: 1 1 0 0 1
  - 7,3,4 wire: 0 1 1 0 0
  - 8,3,4 wire: 0 1 1 0 0
  - 9,3,4 wire: 0 1 1 0 0
  - 4,4,4 wire: 0 0 1 1 0
  - 4,4,6 wire: 0 0 1 1 0
  - 5,4,4 wire: 0 0 1 1 0
  - 5,4,6 wire: 0 0 1 1 0
  - 6,4,5 wall_torch: 1 1 0 0 1
- per-tick trace from placement (1 sample per game tick), 240 samples, run-length coded value x samples:
  - 8,1,5 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 7,2,5 torch: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 9,2,5 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 6,3,5 wire: 1 changes, first at sample 1, last at 1: `0x1 1x239`
  - 7,3,4 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 8,3,4 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 9,3,4 wire: 16 changes, first at sample 1, last at 31: `0x1 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x2 1x2 0x209`
  - 6,4,5 wall_torch: 1 changes, first at sample 1, last at 1: `0x1 1x239`
- real-time trace, unfrozen server (1 sample per ~10 game ticks), 120 samples, run-length coded value x samples:
  - 8,1,5 wire: 1 changes, first at sample 2, last at 2: `1x2 0x118`
  - 7,2,5 torch: 1 changes, first at sample 2, last at 2: `1x2 0x118`
  - 9,2,5 wire: 1 changes, first at sample 2, last at 2: `1x2 0x118`
  - 7,3,4 wire: 1 changes, first at sample 2, last at 2: `1x2 0x118`
  - 8,3,4 wire: 1 changes, first at sample 2, last at 2: `1x2 0x118`
  - 9,3,4 wire: 1 changes, first at sample 2, last at 2: `1x2 0x118`
- oscillation_cold: 0 of 13 sampled cells change value
- oscillation_after_levers: 0 of 13 sampled cells change value

## circuits_thirdparty/redstone-compiler/and2/final/diag_levers_at_ports

- blocks: 28 in the file, 28 placed (with test bench); vectors probed 5, missing []
- removed by vanilla at placement: 0, within 40 ticks: 0, after the last vector: 0, replaced: 0
- outputs stable over 40 more ticks: True
- vanilla vs spec differ at vectors []; vs engine (circuits_thirdparty/redstone-compiler/and2/final/diag_levers_at_ports/layout.rsi) at []

## circuits_thirdparty/redstone-compiler/nand2/final/diag_levers_at_ports

- blocks: 27 in the file, 27 placed (with test bench); vectors probed 5, missing []
- removed by vanilla at placement: 0, within 40 ticks: 0, after the last vector: 0, replaced: 0
- outputs stable over 40 more ticks: True
- vanilla vs spec differ at vectors []; vs engine (circuits_thirdparty/redstone-compiler/nand2/final/diag_levers_at_ports/layout.rsi) at []

## circuits_thirdparty/reda/xor2

- blocks: 193 in the file, 193 placed (with test bench); vectors probed 5, missing []
- removed by vanilla at placement: 1, within 40 ticks: 0, after the last vector: 0, replaced: 0
  - [26, 3, 28] minecraft:redstone_wire[power=0] -> minecraft:air
- outputs stable over 40 more ticks: True
- vanilla vs spec differ at vectors [[0, 0], [4, 0]]; vs engine (circuits_thirdparty/reda/xor2/diag_dust_dropped/layout.rsi) at []

## circuits_thirdparty/reda/xnor2

- blocks: 193 in the file, 193 placed (with test bench); vectors probed 5, missing []
- removed by vanilla at placement: 1, within 40 ticks: 0, after the last vector: 0, replaced: 0
  - [26, 3, 28] minecraft:redstone_wire[power=0] -> minecraft:air
- outputs stable over 40 more ticks: True
- vanilla vs spec differ at vectors [[0, 0], [4, 0]]; vs engine (circuits_thirdparty/reda/xnor2/diag_dust_dropped/layout.rsi) at []

## circuits_thirdparty/reda/or17

- blocks: 1761 in the file, 1761 placed (with test bench); vectors probed 45, missing []
- removed by vanilla at placement: 1, within 40 ticks: 0, after the last vector: 0, replaced: 0
  - [137, 2, 57] minecraft:redstone_wire[power=0] -> minecraft:air
- outputs stable over 40 more ticks: True
- vanilla vs spec differ at vectors [[9, 128], [10, 256]]; vs engine (circuits_thirdparty/reda/or17/diag_dust_dropped/layout.rsi) at []

## circuits_thirdparty/reda/xor2/diag_dust_dropped

- blocks: 192 in the file, 192 placed (with test bench); vectors probed 5, missing []
- removed by vanilla at placement: 0, within 40 ticks: 0, after the last vector: 0, replaced: 0
- outputs stable over 40 more ticks: True
- vanilla vs spec differ at vectors [[0, 0], [4, 0]]; vs engine (circuits_thirdparty/reda/xor2/diag_dust_dropped/layout.rsi) at []

