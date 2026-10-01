/-
Generator families: lemmas shared by the parametric proofs of `Redstone.FamilyBus` (OR-n / AND-n
buses of tools/gen_wide.py) and `Redstone.FamilyAdder` (n-bit ripple-carry adder of
tools/gen_adder.py).

Everything here is kernel-only: no `bv_decide`, no `native_decide`. The facts are:
  * `maxOf_ne_zero`: the value of a link fan-in is non-zero iff some link delivers a non-zero
    strength (`maxOf` is a maximum);
  * the Boolean regime: if every source of a fan-in is `0` or `15` and every distance is `< 15`,
    the fan-in is non-zero iff some source is `15` (`maxOf_bool`);
  * `relabel`: renaming node ids (`f`) commutes with the node functions (`step_relabel`), so a
    fact proved once for a tile with local ids holds for every copy of the tile;
  * `TopoOK`, a `Prop` form of `topoCheck` that composes over `++` (used to prove `TopoSorted`
    for all sizes of a family).
-/
import Redstone.Semantics
import Redstone.Steady
import Redstone.Specs
import Redstone.Cert

namespace Redstone
namespace Family

/-! ### Fan-in values -/

theorem mx_ne_zero (a b : Sig) : mx a b ≠ 0 ↔ a ≠ 0 ∨ b ≠ 0 := by
  unfold mx
  split <;> bv_omega

theorem foldl_mx_ne_zero (s : State) :
    ∀ (es : List Edge) (acc : Sig), es.foldl (fun a e' => mx a (deliver s e')) acc ≠ 0 ↔
      acc ≠ 0 ∨ ∃ e ∈ es, deliver s e ≠ 0
  | [], acc => by simp
  | e :: es, acc => by
    rw [List.foldl_cons, foldl_mx_ne_zero s es, mx_ne_zero]
    simp only [List.mem_cons, exists_eq_or_imp]
    constructor
    · rintro ((h | h) | h)
      · exact Or.inl h
      · exact Or.inr (Or.inl h)
      · exact Or.inr (Or.inr h)
    · rintro (h | h | h)
      · exact Or.inl (Or.inl h)
      · exact Or.inl (Or.inr h)
      · exact Or.inr h

/-- A fan-in is non-zero iff some link delivers a non-zero strength. -/
theorem maxOf_ne_zero (s : State) (es : List Edge) :
    maxOf s es ≠ 0 ↔ ∃ e ∈ es, deliver s e ≠ 0 := by
  cases es with
  | nil => simp [maxOf]
  | cons e es =>
    rw [maxOf, foldl_mx_ne_zero]
    simp only [List.mem_cons, exists_eq_or_imp]

theorem maxOf_eq_zero (s : State) (es : List Edge) :
    maxOf s es = 0 ↔ ∀ e ∈ es, deliver s e = 0 := by
  have := maxOf_ne_zero s es
  constructor
  · intro h e he
    exact Classical.byContradiction fun hne => (this.mpr ⟨e, he, hne⟩) h
  · intro h
    exact Classical.byContradiction fun hne =>
      let ⟨e, he, hd⟩ := this.mp hne
      hd (h e he)

theorem deliver_ne_zero (s : State) (e : Edge) : deliver s e ≠ 0 ↔ e.ss < s e.src := by
  unfold deliver sat
  split <;> bv_omega

/-- A strength that a lever, torch, repeater or lamp can have. -/
def IsBool (v : Sig) : Prop := v = 0 ∨ v = 15

theorem isBool_ite (p : Prop) [Decidable p] : IsBool (if p then 15 else 0) := by
  unfold IsBool; split <;> simp

theorem ite15_eq15 (p : Prop) [Decidable p] : ((if p then (15 : Sig) else 0) = 15) ↔ p := by
  split <;> simp_all

theorem ite15_ne0 (p : Prop) [Decidable p] : ((if p then (15 : Sig) else 0) ≠ 0) ↔ p := by
  split <;> simp_all

theorem deliver_bool {s : State} {e : Edge} (hb : IsBool (s e.src)) (hss : e.ss ≠ 15) :
    deliver s e ≠ 0 ↔ s e.src = 15 := by
  rw [deliver_ne_zero]
  rcases hb with h | h <;> rw [h] <;> constructor <;> intro <;> bv_omega

/-- **Boolean regime.** Sources `0`/`15`, distances `< 15`: the fan-in is non-zero iff some
source is `15`. -/
theorem maxOf_bool {s : State} {es : List Edge} (hb : ∀ e ∈ es, IsBool (s e.src))
    (hss : ∀ e ∈ es, e.ss ≠ 15) : maxOf s es ≠ 0 ↔ ∃ e ∈ es, s e.src = 15 := by
  rw [maxOf_ne_zero]
  constructor
  · rintro ⟨e, he, h⟩; exact ⟨e, he, (deliver_bool (hb e he) (hss e he)).mp h⟩
  · rintro ⟨e, he, h⟩; exact ⟨e, he, (deliver_bool (hb e he) (hss e he)).mpr h⟩

theorem baseLinks_of_noSide {es : List Edge} (h : ∀ e ∈ es, e.side = false) : baseLinks es = es := by
  unfold baseLinks
  exact List.filter_eq_self.mpr (fun e he => by simp [h e he])

/-! ### Node equations from `Steady` -/

theorem Steady.node {x : Inputs} {ns : List Node} {s : State} (h : Steady x ns s) {m : Node}
    (hm : m ∈ ns) : s m.id = step x s m := h m hm

theorem step_lever (x : Inputs) (s : State) (i k : Nat) (es : List Edge) (d : BitVec 3) (f : Bool) :
    step x s { id := i, kind := .lever k, inputs := es, delay := d, fdiode := f } =
      if x k then 15 else 0 := rfl

theorem step_repeater (x : Inputs) (s : State) (i : Nat) (es : List Edge) (d : BitVec 3) (f : Bool) :
    step x s { id := i, kind := .repeater, inputs := es, delay := d, fdiode := f } =
      if maxOf s (baseLinks es) ≠ 0 then 15 else 0 := rfl

theorem step_lamp (x : Inputs) (s : State) (i : Nat) (es : List Edge) (d : BitVec 3) (f : Bool) :
    step x s { id := i, kind := .lamp, inputs := es, delay := d, fdiode := f } =
      if maxOf s es ≠ 0 then 15 else 0 := rfl

theorem step_torch (x : Inputs) (s : State) (i : Nat) (es : List Edge) (d : BitVec 3) (f : Bool) :
    step x s { id := i, kind := .torch, inputs := es, delay := d, fdiode := f } =
      if maxOf s es = 0 then 15 else 0 := rfl

/-- Every lever, torch, repeater and lamp holds `0` or `15` in a steady state. -/
theorem Steady.isBool {x : Inputs} {ns : List Node} {s : State} (h : Steady x ns s) {m : Node}
    (hm : m ∈ ns) (hk : m.kind = .torch ∨ m.kind = .repeater ∨ m.kind = .lamp ∨ ∃ k, m.kind = .lever k) :
    IsBool (s m.id) := by
  rw [h m hm]
  obtain ⟨i, kind, es, d, f⟩ := m
  simp only at hk
  rcases hk with rfl | rfl | rfl | ⟨k, rfl⟩
  · exact isBool_ite _
  · exact isBool_ite _
  · exact isBool_ite _
  · exact isBool_ite _

/-! ### Relabelling node ids -/

def _root_.Redstone.Edge.relabel (f : Nat → Nat) (e : Edge) : Edge := { e with src := f e.src }

/-- The copy of node `m` whose id and link sources are renamed by `f`. -/
def _root_.Redstone.Node.relabel (f : Nat → Nat) (m : Node) : Node :=
  { m with id := f m.id, inputs := m.inputs.map (Edge.relabel f) }

theorem deliver_relabel (s : State) (f : Nat → Nat) (e : Edge) :
    deliver s (e.relabel f) = deliver (fun i => s (f i)) e := rfl

theorem maxOf_relabel (s : State) (f : Nat → Nat) (es : List Edge) :
    maxOf s (es.map (Edge.relabel f)) = maxOf (fun i => s (f i)) es := by
  cases es with
  | nil => rfl
  | cons e es =>
    simp only [List.map_cons, maxOf, List.foldl_map]
    rfl

theorem baseLinks_relabel (f : Nat → Nat) (es : List Edge) :
    baseLinks (es.map (Edge.relabel f)) = (baseLinks es).map (Edge.relabel f) := by
  unfold baseLinks; rw [List.filter_map]; rfl

theorem sideLinks_relabel (f : Nat → Nat) (es : List Edge) :
    sideLinks (es.map (Edge.relabel f)) = (sideLinks es).map (Edge.relabel f) := by
  unfold sideLinks; rw [List.filter_map]; rfl

theorem nodeFn_relabel (s : State) (f : Nat → Nat) (k : Kind) (es : List Edge) :
    nodeFn s k (es.map (Edge.relabel f)) = nodeFn (fun i => s (f i)) k es := by
  cases k with
  | lever => rfl
  | const => rfl
  | torch => simp only [nodeFn, maxOf_relabel]
  | repeater => simp only [nodeFn, baseLinks_relabel, maxOf_relabel]
  | comparator m => cases m <;> simp only [nodeFn, baseLinks_relabel, sideLinks_relabel, maxOf_relabel]
  | lamp => simp only [nodeFn, maxOf_relabel]

theorem step_relabel (x : Inputs) (s : State) (f : Nat → Nat) (m : Node) :
    step x s (m.relabel f) = step x (fun i => s (f i)) m := by
  unfold step Node.relabel
  split <;> simp_all [nodeFn_relabel]

/-- A steady state of a graph containing relabelled copies of the nodes `ms` restricts (through
`f`) to a steady state of `ms`. -/
theorem Steady.relabel {x : Inputs} {ns ms : List Node} {s : State} (h : Steady x ns s)
    (f : Nat → Nat) (hsub : ∀ m ∈ ms, m.relabel f ∈ ns) : Steady x ms (fun i => s (f i)) := by
  intro m hm
  have := h _ (hsub m hm)
  rw [step_relabel] at this
  exact this

/-! ### Topological order, compositionally -/

/-- `topoCheck seen ns = true` as a `Prop` that splits over `++`. -/
def TopoOK : List Nat → List Node → Prop
  | _, [] => True
  | seen, n :: ns => n.id ∉ seen ∧ (∀ e ∈ n.inputs, e.src ∈ seen) ∧ TopoOK (n.id :: seen) ns

theorem topoCheck_of_TopoOK : ∀ (seen : List Nat) (ns : List Node), TopoOK seen ns → topoCheck seen ns = true
  | _, [], _ => rfl
  | seen, n :: ns, ⟨h1, h2, h3⟩ => by
    simp only [topoCheck, Bool.and_eq_true, Bool.not_eq_true', List.all_eq_true, List.contains_iff_mem]
    refine ⟨⟨?_, h2⟩, topoCheck_of_TopoOK _ ns h3⟩
    simpa using h1

theorem TopoSorted.of_TopoOK {ns : List Node} (h : TopoOK [] ns) : TopoSorted ns :=
  topoCheck_sound (topoCheck_of_TopoOK [] ns h)

theorem TopoOK_of_topoCheck : ∀ (seen : List Nat) (ns : List Node), topoCheck seen ns = true → TopoOK seen ns
  | _, [], _ => trivial
  | seen, n :: ns, h => by
    simp only [topoCheck, Bool.and_eq_true, Bool.not_eq_true', List.all_eq_true, List.contains_iff_mem] at h
    obtain ⟨⟨h1, h2⟩, h3⟩ := h
    refine ⟨?_, h2, TopoOK_of_topoCheck _ ns h3⟩
    simpa using h1

theorem TopoOK.mono : ∀ {seen seen' : List Nat} {ns : List Node}, (∀ i, i ∈ seen ↔ i ∈ seen') →
    TopoOK seen ns → TopoOK seen' ns
  | _, _, [], _, _ => trivial
  | seen, seen', n :: ns, heq, ⟨h1, h2, h3⟩ =>
    ⟨fun h => h1 ((heq _).mpr h), fun e he => (heq _).mp (h2 e he),
      TopoOK.mono (fun i => by simp [heq i]) h3⟩

theorem TopoOK.append : ∀ {seen : List Nat} {as bs : List Node},
    TopoOK seen (as ++ bs) ↔ TopoOK seen as ∧ TopoOK ((ids as).reverse ++ seen) bs
  | seen, [], bs => by simp [TopoOK, ids]
  | seen, a :: as, bs => by
    simp only [List.cons_append, TopoOK]
    rw [TopoOK.append]
    have : ∀ i, i ∈ (ids as).reverse ++ a.id :: seen ↔ i ∈ (ids (a :: as)).reverse ++ seen := by
      intro i; simp only [ids, List.map_cons, List.reverse_cons, List.mem_append, List.mem_reverse,
        List.mem_cons, List.append_assoc, List.singleton_append]
    constructor
    · rintro ⟨h1, h2, h3, h4⟩; exact ⟨⟨h1, h2, h3⟩, TopoOK.mono this h4⟩
    · rintro ⟨⟨h1, h2, h3⟩, h4⟩; exact ⟨h1, h2, h3, TopoOK.mono (fun i => (this i).symm) h4⟩

theorem TopoOK.singleton {seen : List Nat} {n : Node} :
    TopoOK seen [n] ↔ n.id ∉ seen ∧ ∀ e ∈ n.inputs, e.src ∈ seen := by
  simp [TopoOK]

theorem mem_ids_reverse_map {α : Type} (f : α → Node) (l : List α) (i : Nat) :
    i ∈ (ids (l.map f)).reverse ↔ ∃ a ∈ l, (f a).id = i := by
  simp [ids]

/-- `TopoOK` for a list `f 0, f 1, …, f (m-1)`: fresh distinct ids, links from `seen` or from
earlier elements. -/
theorem TopoOK.range_map (f : Nat → Node) :
    ∀ (m : Nat) (seen : List Nat),
      (∀ i, i < m → (f i).id ∉ seen) → (∀ i i', i' < i → i < m → (f i').id ≠ (f i).id) →
      (∀ i, i < m → ∀ e ∈ (f i).inputs, e.src ∈ seen ∨ ∃ i', i' < i ∧ e.src = (f i').id) →
      TopoOK seen ((List.range m).map f)
  | 0, _, _, _, _ => trivial
  | m + 1, seen, h1, h2, h3 => by
    rw [List.range_succ, List.map_append, TopoOK.append]
    refine ⟨TopoOK.range_map f m seen (fun i hi => h1 i (by omega))
      (fun i i' hi' hi => h2 i i' hi' (by omega)) (fun i hi => h3 i (by omega)), ?_⟩
    rw [List.map_singleton, TopoOK.singleton]
    constructor
    · simp only [List.mem_append, mem_ids_reverse_map, List.mem_range, not_or, not_exists, not_and]
      exact ⟨fun i hi => h2 m i hi (by omega), h1 m (by omega)⟩
    · intro e he
      simp only [List.mem_append, mem_ids_reverse_map, List.mem_range]
      rcases h3 m (by omega) e he with h | ⟨i', hi', he'⟩
      · exact Or.inr h
      · exact Or.inl ⟨i', hi', he'.symm⟩

/-- `TopoOK` for `g 0 ++ g 1 ++ … ++ g (m-1)`. -/
theorem TopoOK.range_flatMap (g : Nat → List Node) :
    ∀ (m : Nat) (seen : List Nat),
      (∀ i, i < m → TopoOK ((ids ((List.range i).flatMap g)).reverse ++ seen) (g i)) →
      TopoOK seen ((List.range m).flatMap g)
  | 0, _, _ => trivial
  | m + 1, seen, h => by
    rw [List.range_succ, List.flatMap_append, TopoOK.append]
    refine ⟨TopoOK.range_flatMap g m seen (fun i hi => h i (by omega)), ?_⟩
    simpa using h m (by omega)

theorem TopoOK.fresh : ∀ {seen : List Nat} {ms : List Node}, TopoOK seen ms → ∀ m ∈ ms, m.id ∉ seen
  | _, [], _, m, hm => by simp at hm
  | seen, n :: ns, ⟨h1, _, h3⟩, m, hm => by
    rcases List.mem_cons.mp hm with rfl | hm
    · exact h1
    · exact fun h => TopoOK.fresh h3 m hm (List.mem_cons_of_mem _ h)

/-- A relabelled copy of a topologically ordered list is topologically ordered, if the
relabelling is injective on the ids involved, maps the local inputs `seenL` into `seen` and gives
the copies fresh ids. -/
theorem TopoOK.relabel (f : Nat → Nat) :
    ∀ (ms : List Node) (seenL seen : List Nat), TopoOK seenL ms →
      (∀ a ∈ seenL ++ ids ms, ∀ b ∈ seenL ++ ids ms, f a = f b → a = b) →
      (∀ j ∈ seenL, f j ∈ seen) → (∀ m ∈ ms, f m.id ∉ seen) →
      TopoOK seen (ms.map (Node.relabel f))
  | [], _, _, _, _, _, _ => trivial
  | m :: ms, seenL, seen, ⟨h1, h2, h3⟩, hinj, hseen, hfresh => by
    refine ⟨hfresh m (List.mem_cons_self ..), ?_, ?_⟩
    · intro e he
      simp only [Node.relabel, List.mem_map] at he
      obtain ⟨e0, he0, rfl⟩ := he
      exact hseen _ (h2 e0 he0)
    · have hsub : ∀ a, a ∈ (m.id :: seenL) ++ ids ms → a ∈ seenL ++ ids (m :: ms) := by
        intro a ha
        have hc : ids (m :: ms) = m.id :: ids ms := rfl
        rw [hc]
        rcases List.mem_append.mp ha with ha | ha
        · rcases List.mem_cons.mp ha with rfl | ha
          · exact List.mem_append_right _ (List.mem_cons_self ..)
          · exact List.mem_append_left _ ha
        · exact List.mem_append_right _ (List.mem_cons_of_mem _ ha)
      apply TopoOK.relabel f ms (m.id :: seenL) _ h3
      · intro a ha b hb hab
        exact hinj a (hsub a ha) b (hsub b hb) hab
      · intro j hj
        rcases List.mem_cons.mp hj with rfl | hj
        · exact List.mem_cons_self ..
        · exact List.mem_cons_of_mem _ (hseen j hj)
      · intro m' hm' hmem
        rcases List.mem_cons.mp hmem with heq | hmem
        · have hne : m'.id ≠ m.id := fun h => TopoOK.fresh h3 m' hm' (h ▸ List.mem_cons_self ..)
          apply hne
          apply hinj
          · simp [ids, hm', List.mem_map_of_mem]
          · simp [ids]
          · exact heq
        · exact hfresh m' (List.mem_cons_of_mem _ hm') hmem

/-- Transfer: a layout `L` whose nodes include those of `G` (e.g. the extracted graph of a
generator instance), with the same lamps, inherits `Implements` from `G`. -/
theorem Implements.of_family {L G : Layout} {S S' : Spec} (hG : Implements G S')
    (hsub : ∀ m ∈ G.nodes, m ∈ L.nodes) (hout : L.outIds = G.outIds) (hin : L.inputs = S.inputs)
    (houtn : L.outputs = S.outputs) (hwf : L.wf = true) (ht : TopoSorted L.nodes)
    (heval : ∀ x, S'.eval x = S.eval x) : Implements L S := by
  refine ⟨hin, houtn, hwf, ht, fun x s hs => ?_⟩
  have h1 : Steady x G.nodes s := fun m hm => hs m (hsub m hm)
  have h2 := hG.2.2.2.2 x s h1
  unfold Layout.read at h2 ⊢
  rw [hout, h2, heval]

end Family
end Redstone
