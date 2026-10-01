/-
Equality of two specs by a finite check (used by the v2lean regression, lean/V2L/*.lean): two
specs that read only their first `n` input bits and agree on all `2^n` vectors of `allVecs n`
agree everywhere. The check itself is `decide +kernel`, so the result rests on the kernel only.
-/
import Redstone.Cert

namespace Redstone

theorem Spec.eval_eq_of_check {S T : Spec} (hS : S.Local) (hT : T.Local)
    (hlen : T.inputs.length = S.inputs.length)
    (hc : ∀ f ∈ allVecs S.inputs.length, S.eval f = T.eval f) : ∀ x, S.eval x = T.eval x := by
  intro x
  obtain ⟨f, hf, hfx⟩ := allVecs_complete x S.inputs.length
  rw [hS x f (fun k hk => (hfx k hk).symm), hc f hf, hT f x (fun k hk => hfx k (hlen ▸ hk))]

end Redstone
