import Generated.c17__cand_comparators
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.c17__cand_comparators.witness_N22

/-- Glitch on lamp `N22`: levers 31 -> 26 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.c17__cand_comparators.layout.nodes 3 6
    (fun k => [true, true, true, true, true].getD k false) (fun k => [false, true, false, true, true].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.c17__cand_comparators.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.c17__cand_comparators.layout.nodes 3 6 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.c17__cand_comparators.witness_N22
