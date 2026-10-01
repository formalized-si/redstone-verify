import Generated.full_adder__cand_comparators
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.full_adder__cand_comparators.witness_cout

/-- Glitch on lamp `cout`: levers 6 -> 3 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.full_adder__cand_comparators.layout.nodes 1 9
    (fun k => [false, true, true].getD k false) (fun k => [true, true, false].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.full_adder__cand_comparators.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.full_adder__cand_comparators.layout.nodes 1 9 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.full_adder__cand_comparators.witness_cout
