import Generated.dec2to4__seed
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.dec2to4__seed.witness_y1

/-- Glitch on lamp `y1`: levers 3 -> 0 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.dec2to4__seed.layout.nodes 31 4
    (fun k => [true, true].getD k false) (fun k => [false, false].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.dec2to4__seed.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.dec2to4__seed.layout.nodes 31 4 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.dec2to4__seed.witness_y1
