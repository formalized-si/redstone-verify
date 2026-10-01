import Generated.mux2__seed
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.mux2__seed.witness_y

/-- Glitch on lamp `y`: levers 2 -> 5 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.mux2__seed.layout.nodes 21 5
    (fun k => [false, true, false].getD k false) (fun k => [true, false, true].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.mux2__seed.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.mux2__seed.layout.nodes 21 5 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.mux2__seed.witness_y
