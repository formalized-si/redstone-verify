/-
Non-vacuity checks: the theorems of this project are implications ("every steady state lights the
lamps as the spec says", "from every pair of the invariant ..."). An implication is worthless if its
hypotheses can never hold. This file exhibits the hypotheses for concrete accepted circuits.
Everything is proved in the kernel (`decide +kernel`, no `native_decide`, no `bv_decide`).

(a) Combinational: `Implements L S` quantifies over steady states. For xor2 and full_adder we show that
    for every input a steady state exists and is unique (`steady_exists_unique`), that it is
    `topoEval`, and that the lamps read the spec; for one input we write the steady state down by
    hand and let the kernel check `Steady`. The specs are not constant (all outputs occur), so
    `Implements` is not satisfied by a trivial layout.
(b) Sequential: `implements_of_inv` needs a finite set `R` with `invCheck = true`. For the RS latch,
    the T flip-flop and the 2-bit counter (exact tick model with the vanilla-port update tables
    `fwUp`/`fwDn` of the certificates `vanilla_*_impl`) the set that `exploreM` computes satisfies
    `invCheck` (the premises are satisfiable), contains every state of the machine, and an explicit
    input sequence drives the circuit through every lamp pattern of the spec: the counter shows all
    four counts.

Not imported by `Redstone.lean` (it imports `Generated.*` and `GeneratedSeq.*`, which import
`Redstone`); built by `lake build +Redstone.Check` and by `lake build Audit`.
-/
import Redstone
import Generated.xor2__seed
import Generated.full_adder__seed
import GeneratedSeq.rs_latch__kernel
import GeneratedSeq.tff__kernel
import GeneratedSeq.counter2

set_option maxRecDepth 100000
set_option maxHeartbeats 40000000

namespace Redstone.Check
open Redstone

/-! ### (a) Combinational -/

/-- For every input a steady state exists, is unique on the nodes, is `topoEval`, and its lamps
read the spec: `Implements` is not vacuous for a well-formed layout. -/
theorem steady_witness {L : Layout} {S : Spec} (h : Implements L S) (x : Inputs) :
    ∃ s, Steady x L.nodes s ∧ (∀ t, Steady x L.nodes t → ∀ i ∈ ids L.nodes, t i = s i) ∧
      (∀ i ∈ ids L.nodes, s i = topoEval x L.nodes i) ∧ L.read s = S.eval x := by
  obtain ⟨s, hs, hu⟩ := steady_exists_unique x h.2.2.2.1
  exact ⟨s, hs, hu, fun i hi => (hu _ (topoEval_steady x h.2.2.2.1) i hi).symm,
    h.2.2.2.2 x s hs⟩

abbrev xorL : Layout := Generated.xor2__seed.layout
abbrev faL : Layout := Generated.full_adder__seed.layout

/-- xor2 (the accepted seed layout, kernel-only certificate): a steady state for every input. -/
theorem xor2_steady_witness (x : Inputs) :
    ∃ s, Steady x xorL.nodes s ∧ (∀ t, Steady x xorL.nodes t → ∀ i ∈ ids xorL.nodes, t i = s i) ∧
      (∀ i ∈ ids xorL.nodes, s i = topoEval x xorL.nodes i) ∧ xorL.read s = Specs.xor2.eval x :=
  steady_witness Generated.xor2__seed.implements_kernel x

/-- full_adder likewise. -/
theorem full_adder_steady_witness (x : Inputs) :
    ∃ s, Steady x faL.nodes s ∧ (∀ t, Steady x faL.nodes t → ∀ i ∈ ids faL.nodes, t i = s i) ∧
      (∀ i ∈ ids faL.nodes, s i = topoEval x faL.nodes i) ∧ faL.read s = Specs.full_adder.eval x :=
  steady_witness Generated.full_adder__seed.implements_kernel x

/-- The lever assignment a = 1, b = 0. -/
def xorX : Inputs := fun k => [true, false].getD k false

/-- Its steady state, written down by hand (node ids 2, 8, 10, 16, 17, 25 = lever a, lever b, three
torches, lamp y). -/
def xorS : State := fun i => if i = 2 ∨ i = 17 ∨ i = 25 then 15 else 0

theorem xor2_hand_steady : Steady xorX xorL.nodes xorS := by
  unfold Steady; decide +kernel

theorem xor2_hand_is_topoEval : ∀ i ∈ ids xorL.nodes, xorS i = topoEval xorX xorL.nodes i := by
  decide +kernel

/-- ... and its lamp is on, as the spec says for a ⊕ b with a = 1, b = 0. -/
theorem xor2_hand_lamps : xorL.read xorS = [true] ∧ Specs.xor2.eval xorX = [true] := by
  decide +kernel

/-- Neither spec is constant: every output pattern occurs (so a layout that never lights or always
lights its lamps would not satisfy them). -/
theorem xor2_spec_nonconstant : ∀ o ∈ [[false], [true]], ∃ f ∈ allVecs 2, Specs.xor2.eval f = o := by
  decide +kernel

/-- a = 1, b = 1, cin = 0. -/
def faX : Inputs := fun k => [true, true, false].getD k false

/-- Steady state by hand: the nodes at strength 15 for a = b = 1, cin = 0; lamp cout (118) is on and
lamp s (111) is off. -/
def faS : State := fun i => if i ∈ [2, 17, 48, 83, 87, 95, 96, 118] then 15 else 0

theorem full_adder_hand_steady : Steady faX faL.nodes faS := by
  unfold Steady; decide +kernel

theorem full_adder_hand_is_topoEval : ∀ i ∈ ids faL.nodes, faS i = topoEval faX faL.nodes i := by
  decide +kernel

theorem full_adder_hand_lamps : faL.read faS = [true, false] ∧ Specs.full_adder.eval faX = [true, false] := by
  decide +kernel

theorem full_adder_spec_nonconstant :
    ∀ o ∈ [[false, false], [false, true], [true, false], [true, true]],
      ∃ f ∈ allVecs 3, Specs.full_adder.eval f = o := by
  decide +kernel

/-! ### (b) Sequential -/

section seq
open Redstone.Exact Redstone.Seq

/-- Reachable (circuit, machine) pairs from the start, as in the certificates. -/
def reach (X : XLayout) (s0 : XSt) (M : Machine) (T : Nat) : List (XSt × Nat) :=
  exploreM X T M s0 60 [(s0, M.init)]

/-- The lamps after the input sequence `vs`, each vector held `T` rt (exact tick model). -/
def lampsAfter (X : XLayout) (s0 : XSt) (M : Machine) (outs : List Nat) (T : Nat) (vs : List Nat) :
    List Bool :=
  lamps (runSeq X M.nIn T s0 vs) outs

/-- Nothing is scheduled after `vs`. -/
def quietAfter (X : XLayout) (s0 : XSt) (M : Machine) (T : Nat) (vs : List Nat) : Bool :=
  (runSeq X M.nIn T s0 vs).q == emptyQ

/-! RS latch, settle assumption 3 rt. Set (v = 2), hold, reset (v = 1): both lamp patterns. -/
namespace Latch
open GeneratedSeq.rs_latch__kernel (nodesE fwUp fwDn init outs)
def X : XLayout := compile nodesE fwUp fwDn
def s0 : XSt := startOf X init
def M : Machine := Seq.Specs.rsLatch
def R : List (XSt × Nat) := reach X s0 M 3
def tr : List (List Nat) := [[], [2], [2, 0], [2, 0, 1]]

/-- The premises of `implements_of_inv` are satisfiable: the explored set is an inductive invariant. -/
theorem inv : invCheck X s0 outs 3 M R = true := by decide +kernel
theorem impl : Redstone.Seq.Implements X s0 outs 3 M := implements_of_inv inv
theorem start_mem : (s0, M.init) ∈ R := by decide +kernel
theorem covers : (List.range 2).all (fun m => (R.map (·.2)).contains m) = true := by decide +kernel
theorem inputs_allowed : (List.range (2 ^ M.nIn)).filter M.allowed = [0, 1, 2] := by decide +kernel
theorem exec : tr.map (lampsAfter X s0 M outs 3) = [[false, true], [true, false], [true, false], [false, true]] ∧
    tr.all (quietAfter X s0 M 3) = true := by decide +kernel
end Latch

/-! T flip-flop, settle assumption 5 rt: q toggles on every rising edge of t. -/
namespace Tff
open GeneratedSeq.tff__kernel (nodesE fwUp fwDn init outs)
def X : XLayout := compile nodesE fwUp fwDn
def s0 : XSt := startOf X init
def M : Machine := Seq.Specs.tff
def R : List (XSt × Nat) := reach X s0 M 5
def tr : List (List Nat) := [[], [1], [1, 0], [1, 0, 1]]

theorem inv : invCheck X s0 outs 5 M R = true := by decide +kernel
theorem impl : Redstone.Seq.Implements X s0 outs 5 M := implements_of_inv inv
theorem start_mem : (s0, M.init) ∈ R := by decide +kernel
theorem covers : (List.range 4).all (fun m => (R.map (·.2)).contains m) = true := by decide +kernel
theorem exec : tr.map (lampsAfter X s0 M outs 5) = [[false, true], [true, false], [true, false], [false, true]] ∧
    tr.all (quietAfter X s0 M 5) = true := by decide +kernel
end Tff

/-! 2-bit counter, settle assumption 11 rt. The machine state is 2 c + t; the run 1, 0, 1, 0, 1, 0, 1
from c = 2 counts 3, 0, 1, 2 (mod 4): all four values show on the lamps [q0, q1]. -/
namespace Counter2
open GeneratedSeq.counter2 (nodesE fwUp fwDn init outs)
def X : XLayout := compile nodesE fwUp fwDn
def s0 : XSt := startOf X init
def M : Machine := Seq.Specs.counter2
def R : List (XSt × Nat) := reach X s0 M 11
def tr : List (List Nat) := [[], [1], [1, 0, 1], [1, 0, 1, 0, 1], [1, 0, 1, 0, 1, 0, 1]]

theorem inv : invCheck X s0 outs 11 M R = true := by decide +kernel
theorem impl : Redstone.Seq.Implements X s0 outs 11 M := implements_of_inv inv
theorem start_mem : (s0, M.init) ∈ R := by decide +kernel
/-- Every machine state (2 c + t, c < 4, t < 2) is reachable: the invariant is not just the start. -/
theorem covers : (List.range 8).all (fun m => (R.map (·.2)).contains m) = true := by decide +kernel
/-- The counts of the machine along the run: every value 0, 1, 2, 3 occurs. -/
theorem counts : tr.map (fun vs => runM M M.init vs / 2) = [2, 3, 0, 1, 2] := by decide +kernel
/-- The real circuit shows them: lamps [q0, q1] = c in binary, all four patterns, quiet each time. -/
theorem exec : tr.map (lampsAfter X s0 M outs 11) =
      [[false, true], [true, true], [false, false], [true, false], [false, true]] ∧
    tr.all (quietAfter X s0 M 11) = true := by decide +kernel
end Counter2

end seq

end Redstone.Check
