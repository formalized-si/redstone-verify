import Generated.half_adder__cand_comparators
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.half_adder__cand_comparators.witness_c

/-- Glitch on lamp `c`: levers 0 -> 2 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.half_adder__cand_comparators.layout.nodes 5 6
    (fun k => [false, false].getD k false) (fun k => [false, true].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.half_adder__cand_comparators.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.half_adder__cand_comparators.layout.nodes 5 6 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.half_adder__cand_comparators.witness_c
