import Generated.mux2__cand_comparators
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.mux2__cand_comparators.witness_y

/-- Glitch on lamp `y`: levers 5 -> 2 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.mux2__cand_comparators.layout.nodes 4 5
    (fun k => [true, false, true].getD k false) (fun k => [false, true, false].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.mux2__cand_comparators.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.mux2__cand_comparators.layout.nodes 4 5 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.mux2__cand_comparators.witness_y
