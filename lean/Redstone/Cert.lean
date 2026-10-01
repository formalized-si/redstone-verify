/-
What a per-layout certificate proves, and the simp set its proof uses.

`Implements L S` bundles everything tools/graph2lean.py asks Lean to check about a layout `L`
extracted from a `.rsl` file and a spec `S`:
  * the port names match (levers ↔ spec inputs, lamps ↔ spec outputs, same order);
  * `L` is well formed (`Layout.wf`) and its node list is a topological order;
  * every steady state of `L` under every lever assignment lights the lamps as `S` says.
By `Redstone.Steady`, the steady state exists, is unique and is `topoEval`, so this is the
same as "for all inputs, the settled lamps equal the spec" (`Implements.topoEval`).
-/
import Redstone.Semantics
import Redstone.Steady
import Redstone.Specs
import Redstone.SimpAttr

namespace Redstone

def Implements (L : Layout) (S : Spec) : Prop :=
  L.inputs = S.inputs ∧ L.outputs = S.outputs ∧ L.wf = true ∧ TopoSorted L.nodes ∧
    ∀ (x : Inputs) (s : State), Steady x L.nodes s → L.read s = S.eval x

theorem Layout.outIds_mem {L : Layout} (h : L.wf = true) : ∀ i ∈ L.outIds, i ∈ ids L.nodes := by
  intro i hi
  simp only [Layout.wf, Bool.and_eq_true, List.all_eq_true, List.any_eq_true] at h
  obtain ⟨n, hn, hid⟩ := h.2 i hi
  simp only [beq_iff_eq] at hid
  exact hid.1 ▸ List.mem_map_of_mem hn

/-- Outputs are the same in every steady state. -/
theorem Layout.read_steady {L : Layout} (hwf : L.wf = true) (ht : TopoSorted L.nodes)
    {x : Inputs} {s t : State} (hs : Steady x L.nodes s) (hs' : Steady x L.nodes t) :
    L.read s = L.read t := by
  unfold Layout.read
  apply List.map_congr_left
  intro i hi
  rw [steady_unique ht hs hs' i (Layout.outIds_mem hwf i hi)]

/-- For every lever assignment, the lamps of the topological evaluation equal the spec. -/
theorem Implements.topoEval {L : Layout} {S : Spec} (h : Implements L S) (x : Inputs) :
    L.read (topoEval x L.nodes) = S.eval x :=
  h.2.2.2.2 x _ (topoEval_steady x h.2.2.2.1)

/-- For every lever assignment there is exactly one steady state (on the nodes of the graph),
and its lamps equal the spec. -/
theorem Implements.unique {L : Layout} {S : Spec} (h : Implements L S) (x : Inputs) :
    ∃ s, Steady x L.nodes s ∧ (∀ t, Steady x L.nodes t → ∀ i ∈ ids L.nodes, t i = s i) ∧
      L.read s = S.eval x := by
  obtain ⟨s, hs, hu⟩ := steady_exists_unique x h.2.2.2.1
  exact ⟨s, hs, hu, h.2.2.2.2 x s hs⟩

/-! ### A second, kernel-only proof route for layouts with few inputs

`bv_decide` asserts the result of a compiled LRAT check as an axiom. For small input counts the
same `Implements` statement can instead be proved by `decide`: evaluate `topoEval` on every input
vector inside the kernel. `implements_of_check` turns that finite check into `Implements`. -/

/-- `x` with bit `n` set to `b`. -/
def setBit (x : Inputs) (n : Nat) (b : Bool) : Inputs := fun k => if k = n then b else x k

/-- All `2^n` assignments of the bits `0 … n-1` (the other bits are `false`). -/
def allVecs : Nat → List Inputs
  | 0 => [fun _ => false]
  | n + 1 => (allVecs n).flatMap (fun f => [setBit f n false, setBit f n true])

theorem allVecs_complete (x : Inputs) :
    ∀ n, ∃ f ∈ allVecs n, ∀ k, k < n → f k = x k
  | 0 => ⟨_, List.mem_singleton_self _, fun _ hk => absurd hk (Nat.not_lt_zero _)⟩
  | n + 1 => by
    obtain ⟨f, hf, hfx⟩ := allVecs_complete x n
    refine ⟨setBit f n (x n), ?_, ?_⟩
    · simp only [allVecs, List.mem_flatMap]
      exact ⟨f, hf, by cases x n <;> simp⟩
    · intro k hk
      by_cases hkn : k = n
      · subst hkn; simp [setBit]
      · simp only [setBit, hkn, if_false]
        exact hfx k (by omega)

theorem foldl_congr_inputs {x y : Inputs} :
    ∀ (ns : List Node) (s : State), (∀ n ∈ ns, ∀ k, n.kind = .lever k → x k = y k) →
      ns.foldl (fun s n => upd s n.id (step x s n)) s =
        ns.foldl (fun s n => upd s n.id (step y s n)) s
  | [], _, _ => rfl
  | n :: ns, s, h => by
    have hn : step x s n = step y s n := by
      unfold step
      split
      · next k hk => rw [h n (List.mem_cons_self ..) k hk]
      · rfl
    simp only [List.foldl_cons, hn]
    exact foldl_congr_inputs ns _ (fun m hm => h m (List.mem_cons_of_mem _ hm))

/-- The model reads only the input bits of its levers. -/
theorem topoEval_congr_inputs {x y : Inputs} {ns : List Node}
    (h : ∀ n ∈ ns, ∀ k, n.kind = .lever k → x k = y k) : topoEval x ns = topoEval y ns :=
  foldl_congr_inputs ns _ h

theorem Layout.lever_lt {L : Layout} (h : L.wf = true) :
    ∀ n ∈ L.nodes, ∀ k, n.kind = .lever k → k < L.inputs.length := by
  intro n hn k hk
  simp only [Layout.wf, Bool.and_eq_true, List.all_eq_true] at h
  have := h.1.1 n hn
  rw [hk] at this
  simp only [Bool.and_eq_true, decide_eq_true_eq] at this
  exact this.1

/-- Finite check ⇒ `Implements`. -/
theorem implements_of_check {L : Layout} {S : Spec} (hin : L.inputs = S.inputs)
    (hout : L.outputs = S.outputs) (hwf : L.wf = true) (ht : TopoSorted L.nodes)
    (hS : S.Local)
    (hc : ∀ f ∈ allVecs L.inputs.length, L.read (topoEval f L.nodes) = S.eval f) :
    Implements L S := by
  refine ⟨hin, hout, hwf, ht, fun x s hs => ?_⟩
  obtain ⟨f, hf, hfx⟩ := allVecs_complete x L.inputs.length
  have h1 : L.read s = L.read (topoEval x L.nodes) :=
    Layout.read_steady hwf ht hs (topoEval_steady x ht)
  have h2 : topoEval x L.nodes = topoEval f L.nodes :=
    topoEval_congr_inputs (fun n hn k hk => (hfx k (Layout.lever_lt hwf n hn k hk)).symm)
  have h3 : S.eval f = S.eval x := hS f x (fun k hk => hfx k (hin ▸ hk))
  rw [h1, h2, hc f hf, h3]

/-! The simp set used by generated proofs: it turns `Steady x L.nodes s` for a concrete `L`
into a conjunction `s i = <bit-vector term over s j, x k>` (one per node) and the goal into
Boolean equations, which `bv_decide` then decides. -/
attribute [rs_simp] Steady step nodeFn maxOf baseLinks sideLinks deliver sat mx Layout.read
  List.forall_mem_cons List.not_mem_nil false_implies implies_true and_true
  List.filter List.foldl List.map Bool.not_true Bool.not_false List.cons.injEq
  List.getD_cons_zero List.getD_cons_succ BitVec.concat

end Redstone
