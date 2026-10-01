import Generated.dec2to4__cand_comparators
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.dec2to4__cand_comparators.witness_y0

/-- Glitch on lamp `y0`: levers 2 -> 1 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.dec2to4__cand_comparators.layout.nodes 15 5
    (fun k => [false, true].getD k false) (fun k => [true, false].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.dec2to4__cand_comparators.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.dec2to4__cand_comparators.layout.nodes 15 5 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.dec2to4__cand_comparators.witness_y0
