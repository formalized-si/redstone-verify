/-
The steady-state theorem, once for all graphs:

  for a topologically sorted node list (= an acyclic graph with a topological order),
  a steady state exists, it is unique on the nodes of the graph, and it is the
  topological evaluation `topoEval`.

This is the "acyclic ⇒ unique fixpoint" argument that docs/SEMANTICS.md states informally.
Nothing here depends on a particular layout.
-/
import Redstone.Semantics

namespace Redstone

/-! ### A node reads only its link sources -/

theorem foldl_mx_congr {s t : State} :
    ∀ (es : List Edge) (acc : Sig), (∀ e ∈ es, s e.src = t e.src) →
      es.foldl (fun a e' => mx a (deliver s e')) acc =
        es.foldl (fun a e' => mx a (deliver t e')) acc
  | [], _, _ => rfl
  | e :: es, acc, h => by
    have he : deliver s e = deliver t e := by
      simp only [deliver, h e (List.mem_cons_self ..)]
    simp only [List.foldl_cons, he]
    exact foldl_mx_congr es _ (fun e' he' => h e' (List.mem_cons_of_mem _ he'))

theorem maxOf_congr {s t : State} :
    ∀ {es : List Edge}, (∀ e ∈ es, s e.src = t e.src) → maxOf s es = maxOf t es
  | [], _ => rfl
  | e :: es, h => by
    have he : deliver s e = deliver t e := by
      simp only [deliver, h e (List.mem_cons_self ..)]
    simp only [maxOf, he]
    exact foldl_mx_congr es _ (fun e' he' => h e' (List.mem_cons_of_mem _ he'))

theorem maxOf_filter_congr {s t : State} {es : List Edge} (p : Edge → Bool)
    (h : ∀ e ∈ es, s e.src = t e.src) : maxOf s (es.filter p) = maxOf t (es.filter p) :=
  maxOf_congr (fun e he => h e (List.mem_filter.mp he).1)

theorem nodeFn_congr {s t : State} (k : Kind) {es : List Edge}
    (h : ∀ e ∈ es, s e.src = t e.src) : nodeFn s k es = nodeFn t k es := by
  have hb : maxOf s (baseLinks es) = maxOf t (baseLinks es) := maxOf_filter_congr _ h
  have hs : maxOf s (sideLinks es) = maxOf t (sideLinks es) := maxOf_filter_congr _ h
  have ha : maxOf s es = maxOf t es := maxOf_congr h
  cases k with
  | lever => rfl
  | const => rfl
  | torch => simp only [nodeFn]; rw [ha]
  | repeater => simp only [nodeFn]; rw [hb]
  | comparator m => cases m <;> (simp only [nodeFn]; rw [hb, hs])
  | lamp => simp only [nodeFn]; rw [ha]

theorem step_congr (x : Inputs) {s t : State} (n : Node)
    (h : ∀ e ∈ n.inputs, s e.src = t e.src) : step x s n = step x t n := by
  unfold step
  split
  · rfl
  · exact nodeFn_congr _ h

/-! ### Basic facts about the order -/

@[simp] theorem ids_append (a b : List Node) : ids (a ++ b) = ids a ++ ids b := by
  simp [ids]

@[simp] theorem ids_singleton (n : Node) : ids [n] = [n.id] := rfl

theorem mem_ids_of_mem {n : Node} {ns : List Node} (h : n ∈ ns) : n.id ∈ ids ns :=
  List.mem_map_of_mem h

/-- Every link of a sorted list comes from a node of the list. -/
theorem TopoSorted.srcs {ns : List Node} (h : TopoSorted ns) :
    ∀ n ∈ ns, ∀ e ∈ n.inputs, e.src ∈ ids ns := by
  induction h with
  | nil => intro n hn; simp at hn
  | @snoc ns n _ _ hsrc ih =>
    intro m hm e he
    rw [ids_append]
    rcases List.mem_append.mp hm with hm | hm
    · exact List.mem_append_left _ (ih m hm e he)
    · have : m = n := by simpa using hm
      subst this
      exact List.mem_append_left _ (hsrc e he)

/-- Ids of a sorted list are distinct. -/
theorem TopoSorted.nodup {ns : List Node} (h : TopoSorted ns) : (ids ns).Nodup := by
  induction h with
  | nil => simp [ids]
  | @snoc ns n _ hid _ ih =>
    rw [ids_append, ids_singleton, List.nodup_append]
    refine ⟨ih, by simp, ?_⟩
    intro a ha b hb
    simp only [List.mem_singleton] at hb
    subst hb
    exact fun e => hid (e ▸ ha)

theorem topoEval_snoc (x : Inputs) (ns : List Node) (n : Node) :
    topoEval x (ns ++ [n]) = upd (topoEval x ns) n.id (step x (topoEval x ns) n) := by
  simp [topoEval, List.foldl_append]

theorem Steady.of_append {x : Inputs} {a b : List Node} {s : State}
    (h : Steady x (a ++ b) s) : Steady x a s :=
  fun n hn => h n (List.mem_append_left _ hn)

/-! ### The theorem -/

/-- **Existence.** The topological evaluation is a steady state. -/
theorem topoEval_steady (x : Inputs) {ns : List Node} (h : TopoSorted ns) :
    Steady x ns (topoEval x ns) := by
  induction h with
  | nil => intro n hn; simp at hn
  | @snoc ns n hT hid hsrc ih =>
    rw [topoEval_snoc]
    -- the new node leaves the values of the old ones (and of their sources) unchanged
    have keep : ∀ i ∈ ids ns, upd (topoEval x ns) n.id (step x (topoEval x ns) n) i
        = topoEval x ns i := by
      intro i hi
      have : i ≠ n.id := fun e => hid (e ▸ hi)
      simp [upd, this]
    intro m hm
    rcases List.mem_append.mp hm with hm | hm
    · rw [keep m.id (mem_ids_of_mem hm), ih m hm]
      exact step_congr x m (fun e he => (keep e.src (hT.srcs m hm e he)).symm)
    · have : m = n := by simpa using hm
      subst this
      simp only [upd]
      exact step_congr x m (fun e he => (keep e.src (hsrc e he)).symm)

/-- **Uniqueness.** Two steady states agree on every node of the graph. -/
theorem steady_unique {x : Inputs} {ns : List Node} (h : TopoSorted ns) {s t : State}
    (hs : Steady x ns s) (ht : Steady x ns t) : ∀ i ∈ ids ns, s i = t i := by
  induction h with
  | nil => intro i hi; simp [ids] at hi
  | @snoc ns n _ _ hsrc ih =>
    have ih' := ih hs.of_append ht.of_append
    intro i hi
    rw [ids_append, ids_singleton] at hi
    rcases List.mem_append.mp hi with hi | hi
    · exact ih' i hi
    · have : i = n.id := by simpa using hi
      subst this
      have hn : n ∈ ns ++ [n] := List.mem_append_right _ (List.mem_singleton_self n)
      rw [hs n hn, ht n hn]
      exact step_congr x n (fun e he => ih' e.src (hsrc e he))

/-- **Characterisation.** `s` is a steady state iff it equals the topological evaluation on
every node of the graph (values at ids outside the graph are irrelevant). -/
theorem steady_iff_topoEval {x : Inputs} {ns : List Node} (h : TopoSorted ns) (s : State) :
    Steady x ns s ↔ ∀ i ∈ ids ns, s i = topoEval x ns i := by
  constructor
  · intro hs
    exact steady_unique h hs (topoEval_steady x h)
  · intro heq m hm
    rw [heq m.id (mem_ids_of_mem hm), topoEval_steady x h m hm]
    exact step_congr x m (fun e he => (heq e.src (h.srcs m hm e he)).symm)

/-- Existence and uniqueness in one statement. -/
theorem steady_exists_unique (x : Inputs) {ns : List Node} (h : TopoSorted ns) :
    ∃ s, Steady x ns s ∧ ∀ t, Steady x ns t → ∀ i ∈ ids ns, t i = s i :=
  ⟨topoEval x ns, topoEval_steady x h, fun _ ht => steady_unique h ht (topoEval_steady x h)⟩

/-- The steady state does not depend on which topological order is used: two sorted
arrangements of the same nodes evaluate to the same values. -/
theorem topoEval_perm (x : Inputs) {ns ms : List Node} (hn : TopoSorted ns)
    (hm : TopoSorted ms) (hp : ∀ n, n ∈ ns ↔ n ∈ ms) :
    ∀ i ∈ ids ns, topoEval x ns i = topoEval x ms i := by
  have hs : Steady x ns (topoEval x ms) := fun n hn' => topoEval_steady x hm n ((hp n).mp hn')
  exact fun i hi => (steady_unique hn hs (topoEval_steady x hn) i hi).symm

/-! ### The executable order check is sound -/

theorem topoCheck_sound_aux :
    ∀ (ns pre : List Node) (seen : List Nat), TopoSorted pre → (∀ j, j ∈ seen ↔ j ∈ ids pre) →
      topoCheck seen ns = true → TopoSorted (pre ++ ns)
  | [], pre, _, hpre, _, _ => by simpa using hpre
  | n :: ns, pre, seen, hpre, hseen, hc => by
    simp only [topoCheck, Bool.and_eq_true, Bool.not_eq_true', List.all_eq_true,
      List.contains_iff_mem] at hc
    obtain ⟨⟨hid, hsrc⟩, hrest⟩ := hc
    have hid' : n.id ∉ ids pre := by
      intro hm
      have := (hseen n.id).mpr hm
      simp [this] at hid
    have hsrc' : ∀ e ∈ n.inputs, e.src ∈ ids pre := fun e he => (hseen e.src).mp (hsrc e he)
    have h1 : TopoSorted (pre ++ [n]) := TopoSorted.snoc hpre hid' hsrc'
    have h2 : ∀ j, j ∈ n.id :: seen ↔ j ∈ ids (pre ++ [n]) := by
      intro j
      simp [hseen j, or_comm]
    have := topoCheck_sound_aux ns (pre ++ [n]) (n.id :: seen) h1 h2 hrest
    simpa using this

theorem topoCheck_sound {ns : List Node} (h : topoCheck [] ns = true) : TopoSorted ns := by
  simpa using topoCheck_sound_aux ns [] [] TopoSorted.nil (by simp [ids]) h

end Redstone
