import Generated.half_adder__seed
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.half_adder__seed.witness_s

/-- Glitch on lamp `s`: levers 3 -> 0 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.half_adder__seed.layout.nodes 46 4
    (fun k => [true, true].getD k false) (fun k => [false, false].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.half_adder__seed.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.half_adder__seed.layout.nodes 46 4 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.half_adder__seed.witness_s
