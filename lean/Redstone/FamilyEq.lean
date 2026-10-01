/-
The n-bit equality comparator of tools/gen_eq.py, for every n ≥ 1.

`EqCmp.layout n` is the graph `rsv graph` extracts from `gen_eq.py`'s `layout(n)` (wire nodes
dropped): tile i (8 columns) owns the graph ids `30 i + j`; its non-wire nodes are the levers
a<i> (local 2) and b<i> (local 10), the comparator XOR (C1 = a - b at local 3 with b lifted by
the repeater at 7 onto its side, C2 = b - a at local 18 with a lifted by the repeater at 22) and,
at the east end of every odd tile and of the last tile, a bus repeater (local 28). Every bus
repeater reads the two comparators of its own tile and of the previous tile (odd tiles) plus the
previous bus repeater; the last repeater drives a block whose wall torch (id 30 n - 1, a NOR)
lights the lamp (id 30 n). tools/lean_family.py checks this node for node.

The proof: C1 ∈ {0, 15} and C2 ∈ {0, 14} and they are non-zero exactly when a ≠ b (tile lemma,
kernel evaluation of the tile on its 4 input combinations); every link into a bus repeater is
shorter than the strength of its source when that source is on (`maxOf_live`), so bus repeater i
is 15 iff some tile ≤ i differs (induction over the repeaters); the torch inverts the last one.
Kernel-only: no `bv_decide`.
-/
import Redstone.FamilyAdder

namespace Redstone
namespace Family

/-- Fan-in in the "live" regime: every source is off or reaches the consumer (`ss < value`). -/
theorem maxOf_live {s : State} {es : List Edge} (h : ∀ e ∈ es, s e.src = 0 ∨ e.ss < s e.src) :
    maxOf s es ≠ 0 ↔ ∃ e ∈ es, s e.src ≠ 0 := by
  rw [maxOf_ne_zero]
  constructor
  · rintro ⟨e, he, hd⟩
    refine ⟨e, he, fun h0 => ?_⟩
    rw [deliver_ne_zero, h0] at hd
    exact absurd hd (by bv_omega)
  · rintro ⟨e, he, hne⟩
    refine ⟨e, he, (deliver_ne_zero s e).mpr ?_⟩
    rcases h e he with h0 | h0
    · exact absurd h0 hne
    · exact h0

namespace EqCmp

def K : Nat := 30
def aLoc : Nat := 2
def bLoc : Nat := 10
def c1Loc : Nat := 3
def c2Loc : Nat := 18
def busLoc : Nat := 28

/-- The XOR of one tile, local ids, topological order: C1 = a - b (3), C2 = b - a (18). -/
def tile : List Node := [
  { id := 7, kind := .repeater, inputs := [⟨bLoc, 0, false⟩], fdiode := true },
  { id := 3, kind := .comparator .subtract, inputs := [⟨7, 0, true⟩, ⟨aLoc, 0, false⟩] },
  { id := 22, kind := .repeater, inputs := [⟨aLoc, 10, false⟩], fdiode := true },
  { id := 18, kind := .comparator .subtract, inputs := [⟨22, 0, true⟩, ⟨bLoc, 1, false⟩] } ]

def tileSys : List Node :=
  [{ id := aLoc, kind := .lever 0, inputs := [] }, { id := bLoc, kind := .lever 1, inputs := [] }] ++ tile

def vec2 (a b : Bool) : Inputs := fun k => if k = 0 then a else if k = 1 then b else false

theorem tile_table : ∀ a b : Bool,
    topoEval (vec2 a b) tileSys c1Loc = (if a && !b then 15 else 0) ∧
      topoEval (vec2 a b) tileSys c2Loc = (if b && !a then 14 else 0) := by decide

/-- **Tile lemma.** -/
theorem tile_local (x : Inputs) (t : State) (a b : Bool) (ht : Steady x tile t)
    (ha : t aLoc = Adder.bool a) (hb : t bLoc = Adder.bool b) :
    t c1Loc = (if a && !b then 15 else 0) ∧ t c2Loc = (if b && !a then 14 else 0) := by
  have hs : Steady (vec2 a b) tileSys t := by
    intro m hm
    simp only [tileSys, List.cons_append, List.mem_cons, List.nil_append] at hm
    rcases hm with rfl | rfl | hm
    · exact ha
    · exact hb
    · have hnl : ∀ k, m.kind ≠ .lever k := by
        intro k
        simp only [tile, List.mem_cons, List.mem_nil_iff, or_false] at hm
        rcases hm with rfl | rfl | rfl | rfl <;> simp
      rw [Adder.step_nolever (vec2 a b) x t m hnl]; exact ht m hm
  have e := (steady_iff_topoEval (topoCheck_sound (by decide)) t).mp hs
  rw [e c1Loc (by decide), e c2Loc (by decide)]
  exact tile_table a b

/-! ### The n-tile comparator -/

def shift (i j : Nat) : Nat := K * i + j
def c1Id (i : Nat) : Nat := K * i + c1Loc
def c2Id (i : Nat) : Nat := K * i + c2Loc
def repId (i : Nat) : Nat := K * i + busLoc
/-- tile `i` ends in a bus repeater -/
def hasRep (n i : Nat) : Bool := i % 2 == 1 || i + 1 == n

/-- links of the bus repeater of tile `i`, in `rsv graph` order -/
def repEdges (i : Nat) : List Edge :=
  if i % 2 = 1 then
    [⟨c2Id i, 2, false⟩, ⟨c1Id i, 6, false⟩, ⟨c2Id (i - 1), 10, false⟩, ⟨c1Id (i - 1), 14, false⟩] ++
      (if 3 ≤ i then [⟨repId (i - 2), 14, false⟩] else [])
  else
    [⟨c2Id i, 2, false⟩, ⟨c1Id i, 6, false⟩] ++ (if 1 ≤ i then [⟨repId (i - 1), 6, false⟩] else [])

def aLever (aIdx : Nat → Nat) (i : Nat) : Node := { id := K * i + aLoc, kind := .lever (aIdx i), inputs := [] }
def bLever (bIdx : Nat → Nat) (i : Nat) : Node := { id := K * i + bLoc, kind := .lever (bIdx i), inputs := [] }
def repNode (i : Nat) : Node := { id := repId i, kind := .repeater, inputs := repEdges i }
def tileNodes (n : Nat) (aIdx bIdx : Nat → Nat) (i : Nat) : List Node :=
  aLever aIdx i :: bLever bIdx i :: tile.map (Node.relabel (shift i)) ++
    (if hasRep n i then [repNode i] else [])
def torchId (n : Nat) : Nat := K * n - 1
def lampId (n : Nat) : Nat := K * n
def torchNode (n : Nat) : Node := { id := torchId n, kind := .torch, inputs := [⟨repId (n - 1), 0, false⟩] }
def lampNode (n : Nat) : Node := { id := lampId n, kind := .lamp, inputs := [⟨torchId n, 0, false⟩] }

def layoutWith (n : Nat) (aIdx bIdx : Nat → Nat) (inputs : List String) : Layout where
  nodes := (List.range n).flatMap (tileNodes n aIdx bIdx) ++ [torchNode n, lampNode n]
  inputs := inputs
  outputs := ["eq"]
  outIds := [lampId n]

def layout (n : Nat) : Layout :=
  layoutWith n (portIdx n) (fun i => n + portIdx n i) (portNames "a" n ++ portNames "b" n)

/-- `eq = (a == b)` (`Specs.equal`, the form of the hand-written eq8 … eq16 specs). -/
def spec (n : Nat) (aIdx bIdx : Nat → Nat) (inputs : List String) : Spec where
  name := "eq" ++ toString n
  inputs := inputs
  outputs := ["eq"]
  eval := Specs.equal n ((List.range n).map aIdx) ((List.range n).map bIdx)

/-! ### Arithmetic side -/

theorem word_eq_iff (x : Nat → Bool) (aPos bPos : List Nat) (n : Nat) :
    Specs.word x aPos 0 n = Specs.word x bPos 0 n ↔ ∀ i, i < n → x (aPos.getD i 0) = x (bPos.getD i 0) := by
  constructor
  · intro h i hi
    have := congrArg (fun v => v.getLsbD i) h
    simp only [Adder.word_getLsbD, Nat.zero_add] at this
    simpa [hi] using this
  · intro h
    apply BitVec.eq_of_getLsbD_eq
    intro i hi
    simp only [Adder.word_getLsbD, Nat.zero_add, hi, decide_true, Bool.true_and]
    exact h i hi

section
variable {n : Nat} {aIdx bIdx : Nat → Nat} {inputs : List String} {x : Inputs} {s : State}

theorem mem_tile_nodes {i : Nat} (hi : i < n) {m : Node} (hm : m ∈ tileNodes n aIdx bIdx i) :
    m ∈ (layoutWith n aIdx bIdx inputs).nodes := by
  simp only [layoutWith, List.mem_append, List.mem_flatMap, List.mem_range]
  exact Or.inl ⟨i, hi, hm⟩

theorem c_val (h : Steady x (layoutWith n aIdx bIdx inputs).nodes s) {i : Nat} (hi : i < n) :
    s (c1Id i) = (if x (aIdx i) && !x (bIdx i) then 15 else 0) ∧
      s (c2Id i) = (if x (bIdx i) && !x (aIdx i) then 14 else 0) := by
  have ht : Steady x tile (fun j => s (shift i j)) :=
    Steady.relabel h (shift i) (fun m hm => mem_tile_nodes hi (by
      simp only [tileNodes, List.cons_append, List.mem_cons, List.mem_append, List.mem_map]
      exact Or.inr (Or.inr (Or.inl ⟨m, hm, rfl⟩))))
  have ha : s (shift i aLoc) = Adder.bool (x (aIdx i)) :=
    h _ (mem_tile_nodes hi (List.mem_cons_self ..))
  have hb : s (shift i bLoc) = Adder.bool (x (bIdx i)) :=
    h _ (mem_tile_nodes hi (List.mem_cons_of_mem _ (List.mem_cons_self ..)))
  exact tile_local x _ _ _ ht ha hb

/-- A tile's XOR is live (off, or on with more than 14 / 10) and on iff `a ≠ b`. -/
theorem c_facts (h : Steady x (layoutWith n aIdx bIdx inputs).nodes s) {i : Nat} (hi : i < n) :
    (s (c1Id i) = 0 ∨ (14 : Sig) < s (c1Id i)) ∧ (s (c2Id i) = 0 ∨ (10 : Sig) < s (c2Id i)) ∧
      ((s (c1Id i) ≠ 0 ∨ s (c2Id i) ≠ 0) ↔ x (aIdx i) ≠ x (bIdx i)) := by
  obtain ⟨h1, h2⟩ := c_val h hi
  rw [h1, h2]
  cases x (aIdx i) <;> cases x (bIdx i) <;> decide

theorem repEdges_all (i : Nat) : (repEdges i).all (fun e => !e.side) = true := by
  unfold repEdges; split <;> split <;> rfl

theorem repEdges_noSide (i : Nat) : ∀ e ∈ repEdges i, e.side = false := by
  intro e he
  have := List.all_eq_true.mp (repEdges_all i) e he
  simpa using this

theorem rep_eq (h : Steady x (layoutWith n aIdx bIdx inputs).nodes s) {i : Nat} (hi : i < n)
    (hr : hasRep n i = true) : s (repId i) = if maxOf s (repEdges i) ≠ 0 then 15 else 0 := by
  have := h (repNode i) (mem_tile_nodes hi (by simp [tileNodes, hr]))
  simp only [repNode, step_repeater, baseLinks_of_noSide (repEdges_noSide i)] at this
  exact this

/-- **Bus repeaters, by induction**: the repeater of tile `i` is `15` iff some tile `≤ i` has
`a ≠ b`, and `0` otherwise. -/
theorem rep_val (h : Steady x (layoutWith n aIdx bIdx inputs).nodes s) :
    ∀ i, i < n → hasRep n i = true →
      IsBool (s (repId i)) ∧ (s (repId i) = 15 ↔ ∃ t, t ≤ i ∧ x (aIdx t) ≠ x (bIdx t)) := by
  intro i hi hr
  rw [rep_eq h hi hr]
  refine ⟨isBool_ite _, ?_⟩
  rw [ite15_eq15]
  have cf := fun t (ht : t < n) => c_facts h ht
  unfold repEdges
  split
  · next hodd =>
    have hprev : 3 ≤ i → IsBool (s (repId (i - 2))) ∧
        (s (repId (i - 2)) = 15 ↔ ∃ t, t ≤ i - 2 ∧ x (aIdx t) ≠ x (bIdx t)) := fun h3 =>
      rep_val h (i - 2) (by omega) (by simp [hasRep]; omega)
    rw [maxOf_live]
    · simp only [List.mem_append, List.mem_cons, List.mem_nil_iff, or_false]
      constructor
      · rintro ⟨e, he, hne⟩
        rcases he with (rfl | rfl | rfl | rfl) | he
        · exact ⟨i, Nat.le_refl _, (cf i hi).2.2.mp (Or.inr hne)⟩
        · exact ⟨i, Nat.le_refl _, (cf i hi).2.2.mp (Or.inl hne)⟩
        · exact ⟨i - 1, by omega, (cf (i - 1) (by omega)).2.2.mp (Or.inr hne)⟩
        · exact ⟨i - 1, by omega, (cf (i - 1) (by omega)).2.2.mp (Or.inl hne)⟩
        · split at he
          · next h3 =>
            simp only [List.mem_singleton] at he; subst he
            rcases (hprev h3).1 with h0 | h15
            · exact absurd h0 hne
            · obtain ⟨t, ht, hd⟩ := (hprev h3).2.mp h15
              exact ⟨t, by omega, hd⟩
          · simp at he
      · rintro ⟨t, ht, hd⟩
        rcases Nat.lt_or_ge t (i - 1) with hlt | hge
        · have h3 : 3 ≤ i := by omega
          refine ⟨⟨repId (i - 2), 14, false⟩, Or.inr (by simp [h3]), ?_⟩
          rw [(hprev h3).2.mpr ⟨t, by omega, hd⟩]; decide
        · rcases (show t = i - 1 ∨ t = i by omega) with rfl | rfl
          · rcases (cf _ (by omega)).2.2.mpr hd with h1 | h2
            · exact ⟨_, Or.inl (Or.inr (Or.inr (Or.inr rfl))), h1⟩
            · exact ⟨_, Or.inl (Or.inr (Or.inr (Or.inl rfl))), h2⟩
          · rcases (cf _ hi).2.2.mpr hd with h1 | h2
            · exact ⟨_, Or.inl (Or.inr (Or.inl rfl)), h1⟩
            · exact ⟨_, Or.inl (Or.inl rfl), h2⟩
    · intro e he
      simp only [List.mem_append, List.mem_cons, List.mem_nil_iff, or_false] at he
      rcases he with (rfl | rfl | rfl | rfl) | he
      · rcases (cf i hi).2.1 with h0 | h0
        · exact Or.inl h0
        · exact Or.inr (by show (2 : Sig) < _; bv_omega)
      · rcases (cf i hi).1 with h0 | h0
        · exact Or.inl h0
        · exact Or.inr (by show (6 : Sig) < _; bv_omega)
      · rcases (cf (i - 1) (by omega)).2.1 with h0 | h0
        · exact Or.inl h0
        · exact Or.inr h0
      · exact (cf (i - 1) (by omega)).1
      · split at he
        · next h3 =>
          simp only [List.mem_singleton] at he; subst he
          rcases (hprev h3).1 with h0 | h0
          · exact Or.inl h0
          · exact Or.inr (by rw [h0]; show (14 : Sig) < 15; decide)
        · simp at he
  · next heven =>
    have hlast : i + 1 = n := by simp [hasRep] at hr; omega
    have hprev : 1 ≤ i → IsBool (s (repId (i - 1))) ∧
        (s (repId (i - 1)) = 15 ↔ ∃ t, t ≤ i - 1 ∧ x (aIdx t) ≠ x (bIdx t)) := fun h1 =>
      rep_val h (i - 1) (by omega) (by simp [hasRep]; omega)
    rw [maxOf_live]
    · simp only [List.mem_append, List.mem_cons, List.mem_nil_iff, or_false]
      constructor
      · rintro ⟨e, he, hne⟩
        rcases he with (rfl | rfl) | he
        · exact ⟨i, Nat.le_refl _, (cf i hi).2.2.mp (Or.inr hne)⟩
        · exact ⟨i, Nat.le_refl _, (cf i hi).2.2.mp (Or.inl hne)⟩
        · split at he
          · next h1 =>
            simp only [List.mem_singleton] at he; subst he
            rcases (hprev h1).1 with h0 | h15
            · exact absurd h0 hne
            · obtain ⟨t, ht, hd⟩ := (hprev h1).2.mp h15
              exact ⟨t, by omega, hd⟩
          · simp at he
      · rintro ⟨t, ht, hd⟩
        rcases Nat.lt_or_ge t i with hlt | hge
        · have h1 : 1 ≤ i := by omega
          refine ⟨⟨repId (i - 1), 6, false⟩, Or.inr (by simp [h1]), ?_⟩
          rw [(hprev h1).2.mpr ⟨t, by omega, hd⟩]; decide
        · have : t = i := by omega
          subst this
          rcases (cf _ hi).2.2.mpr hd with h1 | h2
          · exact ⟨_, Or.inl (Or.inr rfl), h1⟩
          · exact ⟨_, Or.inl (Or.inl rfl), h2⟩
    · intro e he
      simp only [List.mem_append, List.mem_cons, List.mem_nil_iff, or_false] at he
      rcases he with (rfl | rfl) | he
      · rcases (cf i hi).2.1 with h0 | h0
        · exact Or.inl h0
        · exact Or.inr (by show (2 : Sig) < _; bv_omega)
      · rcases (cf i hi).1 with h0 | h0
        · exact Or.inl h0
        · exact Or.inr (by show (6 : Sig) < _; bv_omega)
      · split at he
        · next h1 =>
          simp only [List.mem_singleton] at he; subst he
          rcases (hprev h1).1 with h0 | h0
          · exact Or.inl h0
          · exact Or.inr (by rw [h0]; show (6 : Sig) < 15; decide)
        · simp at he
termination_by i => i
decreasing_by all_goals omega

/-- The lamp is lit iff `a = b` bit for bit. -/
theorem lamp_on (hn : 1 ≤ n) (h : Steady x (layoutWith n aIdx bIdx inputs).nodes s) :
    s (lampId n) ≠ 0 ↔ ∀ t, t < n → x (aIdx t) = x (bIdx t) := by
  have hl := h (lampNode n) (by simp [layoutWith])
  have ht := h (torchNode n) (by simp [layoutWith])
  simp only [lampNode, step_lamp, maxOf, List.foldl_nil, deliver, sat] at hl
  simp only [torchNode, step_torch, maxOf, List.foldl_nil, deliver, sat] at ht
  have hr := rep_val h (n - 1) (by omega) (by simp [hasRep]; omega)
  have hsat : ∀ v : Sig, (if v > 0 then v - 0 else 0) = v := by intro v; split <;> bv_omega
  rw [hsat] at hl ht
  rw [hl, ite15_ne0, ht]
  rcases hr.1 with h0 | h15
  · rw [if_pos h0]
    simp only [ne_eq, BitVec.reduceEq, not_false_eq_true, true_iff]
    intro t htn
    apply Classical.byContradiction; intro hd
    have := hr.2.mpr ⟨t, by omega, hd⟩
    rw [h0] at this; exact absurd this (by decide)
  · rw [if_neg (by rw [h15]; decide)]
    simp only [ne_eq, not_true_eq_false, false_iff, Classical.not_forall]
    obtain ⟨t, ht, hd⟩ := hr.2.mp h15
    exact ⟨t, ⟨by omega, hd⟩⟩

end

/-! ### Ids, order and well-formedness -/

theorem tile_ids : ids tile = [7, 3, 22, 18] := rfl

theorem tile_topo : TopoOK [aLoc, bLoc] tile := TopoOK_of_topoCheck _ _ (by decide)

theorem tileNodes_id {n : Nat} {aIdx bIdx : Nat → Nat} {i : Nat} {m : Node}
    (hm : m ∈ tileNodes n aIdx bIdx i) :
    ∃ j, j ∈ [aLoc, bLoc, 7, 3, 22, 18, busLoc] ∧ m.id = K * i + j := by
  simp only [tileNodes, List.cons_append, List.mem_cons, List.mem_append, List.mem_map] at hm
  rcases hm with rfl | rfl | ⟨m0, hm0, rfl⟩ | hm
  · exact ⟨aLoc, by decide, rfl⟩
  · exact ⟨bLoc, by decide, rfl⟩
  · have : m0.id ∈ ids tile := mem_ids_of_mem hm0
    rw [tile_ids] at this
    exact ⟨m0.id, by simp only [List.mem_cons, List.mem_nil_iff, or_false] at this ⊢; omega, rfl⟩
  · split at hm
    · simp only [List.mem_singleton] at hm; subst hm; exact ⟨busLoc, by decide, rfl⟩
    · simp at hm

theorem seen_lt {n : Nat} {aIdx bIdx : Nat → Nat} {i j : Nat}
    (h : j ∈ (ids ((List.range i).flatMap (tileNodes n aIdx bIdx))).reverse ++ []) : j < K * i := by
  simp only [List.append_nil, List.mem_reverse, ids, List.mem_map, List.mem_flatMap, List.mem_range] at h
  obtain ⟨m, ⟨i', hi', hm⟩, rfl⟩ := h
  obtain ⟨jl, hjl, hid⟩ := tileNodes_id hm
  simp only [List.mem_cons, List.mem_nil_iff, or_false, aLoc, bLoc, busLoc] at hjl
  have : K * i' + K ≤ K * i := by
    have := Nat.mul_le_mul_left K (show i' + 1 ≤ i by omega); simpa [Nat.mul_succ] using this
  unfold K at *; omega

theorem mem_seen_of {n : Nat} {aIdx bIdx : Nat → Nat} {i i' : Nat} (hi' : i' < i) {m : Node}
    (hm : m ∈ tileNodes n aIdx bIdx i') :
    m.id ∈ (ids ((List.range i).flatMap (tileNodes n aIdx bIdx))).reverse ++ [] := by
  simp only [List.append_nil, List.mem_reverse, ids, List.mem_map, List.mem_flatMap, List.mem_range]
  exact ⟨m, ⟨i', hi', hm⟩, rfl⟩

theorem c_mem {n : Nat} {aIdx bIdx : Nat → Nat} {i : Nat} :
    (∃ m ∈ tileNodes n aIdx bIdx i, m.id = c1Id i) ∧ (∃ m ∈ tileNodes n aIdx bIdx i, m.id = c2Id i) := by
  constructor
  · refine ⟨Node.relabel (shift i) (tile.get ⟨1, by decide⟩), ?_, rfl⟩
    simp only [tileNodes, List.cons_append, List.mem_cons, List.mem_append, List.mem_map]
    exact Or.inr (Or.inr (Or.inl ⟨_, List.getElem_mem (by decide), rfl⟩))
  · refine ⟨Node.relabel (shift i) (tile.get ⟨3, by decide⟩), ?_, rfl⟩
    simp only [tileNodes, List.cons_append, List.mem_cons, List.mem_append, List.mem_map]
    exact Or.inr (Or.inr (Or.inl ⟨_, List.getElem_mem (by decide), rfl⟩))

theorem rep_mem {n : Nat} {aIdx bIdx : Nat → Nat} {i : Nat} (hr : hasRep n i = true) :
    ∃ m ∈ tileNodes n aIdx bIdx i, m.id = repId i :=
  ⟨repNode i, by simp [tileNodes, hr], rfl⟩

theorem topoSorted (n : Nat) (hn : 1 ≤ n) (aIdx bIdx : Nat → Nat) (inputs : List String) :
    TopoSorted (layoutWith n aIdx bIdx inputs).nodes := by
  apply TopoSorted.of_TopoOK
  simp only [layoutWith]
  rw [TopoOK.append]
  refine ⟨TopoOK.range_flatMap _ n [] (fun i hi => ?_), ?_⟩
  · have hS := @seen_lt n aIdx bIdx i
    simp only [tileNodes, List.cons_append]
    refine ⟨fun h => by have := hS h; dsimp only [aLever, aLoc] at this; omega, by simp [aLever],
      fun h => ?_, by simp [bLever], ?_⟩
    · rcases List.mem_cons.mp h with h | h
      · simp [aLever, bLever, aLoc, bLoc] at h
      · have := hS h; dsimp only [bLever, bLoc] at this; omega
    · rw [TopoOK.append]
      refine ⟨?_, ?_⟩
      · apply TopoOK.relabel (shift i) tile [aLoc, bLoc] _ tile_topo
        · intro a ha b hb hab; unfold shift at hab; omega
        · intro j hj
          simp only [List.mem_cons, List.mem_nil_iff, or_false] at hj
          rcases hj with rfl | rfl
          · exact List.mem_cons_of_mem _ (List.mem_cons_self ..)
          · exact List.mem_cons_self ..
        · intro m hm h
          have hj : m.id ∈ ids tile := mem_ids_of_mem hm
          rw [tile_ids] at hj
          simp only [List.mem_cons, List.mem_nil_iff, or_false] at hj
          rcases List.mem_cons.mp h with h | h
          · simp only [bLever, shift, bLoc] at h; omega
          · rcases List.mem_cons.mp h with h | h
            · simp only [aLever, shift, aLoc] at h; omega
            · have := hS h; unfold shift at this; omega
      · split
        · next hr =>
          rw [TopoOK.singleton]
          have hcur : ∀ j, (j = c1Id i ∨ j = c2Id i) →
              j ∈ (ids (List.map (Node.relabel (shift i)) tile)).reverse ++
                (bLever bIdx i).id :: (aLever aIdx i).id :: ((ids ((List.range i).flatMap
                  (tileNodes n aIdx bIdx))).reverse ++ []) := by
            intro j hj
            apply List.mem_append_left
            rw [mem_ids_reverse_map]
            rcases hj with rfl | rfl
            · exact ⟨tile.get ⟨1, by decide⟩, List.getElem_mem (by decide), rfl⟩
            · exact ⟨tile.get ⟨3, by decide⟩, List.getElem_mem (by decide), rfl⟩
          have hold : ∀ j, j < K * i → ¬ (j = repId i) := by intro j hj h; unfold repId at h; omega
          refine ⟨fun h => ?_, fun e he => ?_⟩
          · rcases List.mem_append.mp h with h | h
            · obtain ⟨m0, hm0, hid⟩ := (mem_ids_reverse_map _ _ _).mp h
              have hj : m0.id ∈ ids tile := mem_ids_of_mem hm0
              rw [tile_ids] at hj
              simp only [List.mem_cons, List.mem_nil_iff, or_false] at hj
              simp only [Node.relabel, shift, repNode, repId, busLoc] at hid; omega
            · rcases List.mem_cons.mp h with h | h
              · simp only [bLever, repNode, repId, bLoc, busLoc] at h; omega
              · rcases List.mem_cons.mp h with h | h
                · simp only [aLever, repNode, repId, aLoc, busLoc] at h; omega
                · exact hold _ (hS h) rfl
          · simp only [repNode, repEdges] at he
            split at he
            · simp only [List.mem_append, List.mem_cons, List.mem_nil_iff, or_false] at he
              rcases he with (rfl | rfl | rfl | rfl) | he
              · exact hcur _ (Or.inr rfl)
              · exact hcur _ (Or.inl rfl)
              · apply List.mem_append_right; apply List.mem_cons_of_mem; apply List.mem_cons_of_mem
                obtain ⟨m, hm, hid⟩ := (c_mem (n := n) (aIdx := aIdx) (bIdx := bIdx) (i := i - 1)).2
                rw [← hid]; exact mem_seen_of (by omega) hm
              · apply List.mem_append_right; apply List.mem_cons_of_mem; apply List.mem_cons_of_mem
                obtain ⟨m, hm, hid⟩ := (c_mem (n := n) (aIdx := aIdx) (bIdx := bIdx) (i := i - 1)).1
                rw [← hid]; exact mem_seen_of (by omega) hm
              · split at he
                · next h3 =>
                  simp only [List.mem_singleton] at he; subst he
                  apply List.mem_append_right; apply List.mem_cons_of_mem; apply List.mem_cons_of_mem
                  obtain ⟨m, hm, hid⟩ := rep_mem (n := n) (aIdx := aIdx) (bIdx := bIdx) (i := i - 2)
                    (by simp [hasRep]; omega)
                  rw [← hid]; exact mem_seen_of (by omega) hm
                · simp at he
            · simp only [List.mem_append, List.mem_cons, List.mem_nil_iff, or_false] at he
              rcases he with (rfl | rfl) | he
              · exact hcur _ (Or.inr rfl)
              · exact hcur _ (Or.inl rfl)
              · split at he
                · next h1 =>
                  simp only [List.mem_singleton] at he; subst he
                  apply List.mem_append_right; apply List.mem_cons_of_mem; apply List.mem_cons_of_mem
                  obtain ⟨m, hm, hid⟩ := rep_mem (n := n) (aIdx := aIdx) (bIdx := bIdx) (i := i - 1)
                    (by simp [hasRep]; omega)
                  rw [← hid]; exact mem_seen_of (by omega) hm
                · simp at he
        · trivial
  · -- torch and lamp
    have hS : ∀ j, j ∈ (ids ((List.range n).flatMap (tileNodes n aIdx bIdx))).reverse ++ [] → j < K * n - 1 := by
      intro j hj
      simp only [List.append_nil, List.mem_reverse, ids, List.mem_map, List.mem_flatMap, List.mem_range] at hj
      obtain ⟨m, ⟨i', hi', hm⟩, rfl⟩ := hj
      obtain ⟨jl, hjl, hid⟩ := tileNodes_id hm
      simp only [List.mem_cons, List.mem_nil_iff, or_false, aLoc, bLoc, busLoc] at hjl
      have : K * i' + K ≤ K * n := by
        have := Nat.mul_le_mul_left K (show i' + 1 ≤ n by omega); simpa [Nat.mul_succ] using this
      unfold K at *; omega
    refine ⟨fun h => ?_, fun e he => ?_, fun h => ?_, fun e he => ?_, trivial⟩
    · have := hS _ h; simp only [torchNode, torchId] at this; omega
    · simp only [torchNode, List.mem_singleton] at he; subst he
      obtain ⟨m, hm, hid⟩ := rep_mem (n := n) (aIdx := aIdx) (bIdx := bIdx) (i := n - 1)
        (by simp [hasRep]; omega)
      rw [← hid]; exact mem_seen_of (by omega) hm
    · rcases List.mem_cons.mp h with h | h
      · simp only [lampNode, torchNode, lampId, torchId, K] at h; omega
      · have := hS _ h; simp only [lampNode, lampId, K] at this; omega
    · simp only [lampNode, List.mem_singleton] at he; subst he
      exact List.mem_cons_self ..

theorem wf (n : Nat) (aIdx bIdx : Nat → Nat) (inputs : List String)
    (ha : ∀ i, i < n → aIdx i < inputs.length) (hb : ∀ i, i < n → bIdx i < inputs.length) :
    (layoutWith n aIdx bIdx inputs).wf = true := by
  simp only [Layout.wf, layoutWith, Bool.and_eq_true, List.all_eq_true, List.any_eq_true, beq_iff_eq]
  refine ⟨⟨?_, rfl⟩, ?_⟩
  · intro m hm
    simp only [List.mem_append, List.mem_flatMap, List.mem_range, List.mem_cons, List.mem_nil_iff,
      or_false] at hm
    rcases hm with ⟨i, hi, hm⟩ | rfl | rfl
    · simp only [tileNodes, List.cons_append, List.mem_cons, List.mem_append, List.mem_map] at hm
      rcases hm with rfl | rfl | ⟨m0, hm0, rfl⟩ | hm
      · simp [aLever, ha i hi]
      · simp [bLever, hb i hi]
      · simp only [tile, List.mem_cons, List.mem_nil_iff, or_false] at hm0
        rcases hm0 with rfl | rfl | rfl | rfl <;> rfl
      · split at hm
        · simp only [List.mem_singleton] at hm; subst hm
          exact repEdges_all i
        · simp at hm
    · rfl
    · rfl
  · intro i hi
    simp only [List.mem_singleton] at hi
    exact ⟨lampNode n, by simp, hi.symm, rfl⟩

/-- **n-bit equality comparator, for every n ≥ 1.** -/
theorem implements (n : Nat) (hn : 1 ≤ n) (aIdx bIdx : Nat → Nat) (inputs : List String)
    (ha : ∀ i, i < n → aIdx i < inputs.length) (hb : ∀ i, i < n → bIdx i < inputs.length) :
    Implements (layoutWith n aIdx bIdx inputs) (spec n aIdx bIdx inputs) := by
  refine ⟨rfl, rfl, wf n aIdx bIdx inputs ha hb, topoSorted n hn aIdx bIdx inputs, ?_⟩
  intro x s h
  simp only [Layout.read, layoutWith, spec, Specs.equal, List.map_cons, List.map_nil, List.cons.injEq,
    and_true]
  apply Bool.eq_iff_iff.mpr
  rw [bne_iff_ne, ne_eq, ← ne_eq, lamp_on hn h, decide_eq_true_iff, word_eq_iff]
  have hget : ∀ (g : Nat → Nat) (i : Nat), i < n → ((List.range n).map g).getD i 0 = g i := by
    intro g i hi; simp [List.getD_eq_getElem?_getD, hi]
  constructor
  · intro hall i hi; rw [hget aIdx i hi, hget bIdx i hi]; exact hall i hi
  · intro hall i hi; have := hall i hi; rwa [hget aIdx i hi, hget bIdx i hi] at this

theorem implements_layout (n : Nat) (hn : 1 ≤ n) :
    Implements (layout n) (spec n (portIdx n) (fun i => n + portIdx n i) (portNames "a" n ++ portNames "b" n)) := by
  have hp := portIdx_perm n
  apply implements n hn
  · intro i hi; simp [portNames_length]; have := hp.1 i hi; omega
  · intro i hi; simp [portNames_length]; have := hp.1 i hi; omega

/-- `EqCmp.spec` with the port numbering of a hand-written `Specs.Arith` comparator is that spec. -/
theorem spec_eq_arith (A : Specs.Arith) (hop : A.op = .eq) (n : Nat) (aIdx bIdx : Nat → Nat)
    (inputs : List String) (hn : A.n = n) (ha : (List.range n).map aIdx = A.aPos)
    (hb : (List.range n).map bIdx = A.bPos) :
    ∀ x, (spec n aIdx bIdx inputs).eval x = A.toSpec.eval x := by
  intro x
  simp only [spec, Specs.Arith.toSpec, Specs.Arith.eval, hop, ha, hb, hn]

theorem spec_eq_eq8 : ∀ x, (spec 8 (portIdx 8) (fun i => 8 + portIdx 8 i)
    (portNames "a" 8 ++ portNames "b" 8)).eval x = Specs.eq8.eval x :=
  spec_eq_arith _ rfl _ _ _ _ rfl (by decide) (by decide)
theorem spec_eq_eq12 : ∀ x, (spec 12 (portIdx 12) (fun i => 12 + portIdx 12 i)
    (portNames "a" 12 ++ portNames "b" 12)).eval x = Specs.eq12.eval x :=
  spec_eq_arith _ rfl _ _ _ _ rfl (by decide) (by decide)
theorem spec_eq_eq16 : ∀ x, (spec 16 (portIdx 16) (fun i => 16 + portIdx 16 i)
    (portNames "a" 16 ++ portNames "b" 16)).eval x = Specs.eq16.eval x :=
  spec_eq_arith _ rfl _ _ _ _ rfl (by decide) (by decide)

end EqCmp
end Family
end Redstone
