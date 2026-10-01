import Generated.c17__seed
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.c17__seed.witness_N22

/-- Glitch on lamp `N22`: levers 17 -> 30 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.c17__seed.layout.nodes 80 5
    (fun k => [true, false, false, false, true].getD k false) (fun k => [false, true, true, true, true].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.c17__seed.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.c17__seed.layout.nodes 80 5 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.c17__seed.witness_N22
