import Generated.full_adder__seed
import Redstone.Tick
open Redstone Redstone.Tick
set_option maxRecDepth 100000
set_option maxHeartbeats 4000000

namespace GeneratedTick.full_adder__seed.witness_s

/-- Glitch on lamp `s`: levers 5 -> 3 (bit k = input k). -/
theorem glitches : GlitchesOn Generated.full_adder__seed.layout.nodes 111 7
    (fun k => [true, false, true].getD k false) (fun k => [true, true, false].getD k false) := by
  intro sOld ss mm hOld h0 hrun
  simp (config := { maxSteps := 100000000 }) only [tick_simp, rs_simp, Generated.full_adder__seed.layout] at hOld h0 hrun ⊢
  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })

theorem not_glitch_free : ¬ GlitchFree Generated.full_adder__seed.layout.nodes 111 7 :=
  not_glitchFree (topoCheck_sound (by decide)) glitches

end GeneratedTick.full_adder__seed.witness_s
