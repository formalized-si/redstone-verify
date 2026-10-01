/-
G3 (c): specs of the sequential layouts in seq/ as machines over input vectors
(`Redstone.Seq.Machine`; bit `k` of a vector = input `k`, inputs sorted by name as `rsv graph`
lists them; `out m` lists the lamps sorted by name).
-/
import Redstone.Seq

namespace Redstone.Seq.Specs
open Redstone.Seq

/-- RS latch, textbook contract (r and s never on together). State = q.
Inputs: r = bit 0, s = bit 1. Outputs: [q, qn]. -/
def rsLatch : Machine where
  nIn := 2
  init := 0
  δ m v := if v == 1 then 0 else if v == 2 then 1 else m
  out m := [m == 1, m == 0]
  allowed v := v != 3

/-- RS latch with r = s = 1 allowed. State 2 = both outputs off. Releasing both at once sets the
latch: the levers move in input order, so r is released first and torch q is scheduled first. -/
def rsLatchFull : Machine where
  nIn := 2
  init := 0
  δ m v := if v == 0 then (if m == 2 then 1 else m) else if v == 1 then 0 else if v == 2 then 1 else 2
  out m := [m == 1, m == 0]
  allowed _ := true

/-- T flip-flop: state = 2 q + t (t = the last input); q toggles on every rising edge of t.
Input: t = bit 0. Outputs: [q, qn]. -/
def tff : Machine where
  nIn := 1
  init := 0
  δ m v := 2 * (if v == 1 && m % 2 == 0 then 1 - m / 2 else m / 2) + v
  out m := [m / 2 == 1, m / 2 == 0]
  allowed _ := true

/-- 2-bit counter: state = 2 c + t (c = the count, t = the last input); c goes up by one (mod 4)
on every rising edge of t. Input: t = bit 0. Outputs: [q0, q1] (c = 2 q1 + q0). The world `rsv`
builds (all blocks placed at once, then settled) starts at c = 2: stage 1's latch settles with
q1 lit. -/
def counter2 : Machine where
  nIn := 1
  init := 4
  δ m v := 2 * (if v == 1 && m % 2 == 0 then (m / 2 + 1) % 4 else m / 2) + v
  out m := [m / 2 % 2 == 1, m / 2 / 2 == 1]
  allowed _ := true

end Redstone.Seq.Specs
