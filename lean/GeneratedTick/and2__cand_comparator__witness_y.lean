import Generated.and2__cand_comparator
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.and2__cand_comparator.witness_y

/-- Glitch on lamp `y`: levers 2 -> 1 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.and2__cand_comparator.layout.nodes 8 4
    (fun k => [false, true].getD k false) (fun k => [true, false].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.and2__cand_comparator.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.and2__cand_comparator.layout.nodes 8 4 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.and2__cand_comparator.witness_y
