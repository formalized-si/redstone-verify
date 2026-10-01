import Generated.maj3__cand_comparators
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.maj3__cand_comparators.witness_y

/-- Glitch on lamp `y`: levers 1 -> 4 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.maj3__cand_comparators.layout.nodes 8 5
    (fun k => [true, false, false].getD k false) (fun k => [false, false, true].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.maj3__cand_comparators.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.maj3__cand_comparators.layout.nodes 8 5 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.maj3__cand_comparators.witness_y
