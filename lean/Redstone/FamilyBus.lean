/-
The wide OR-n / AND-n buses of tools/gen_wide.py, for every n.

`OrBus.layout n` and `AndBus.layout n` are the graphs `rsv graph` extracts from
`gen_wide.py`'s `or_layout(n)` / `and_layout(n)` (wire nodes dropped, as in graph2lean.py):
graph.json ids, link distances and link order included. tools/lean_family.py checks this
node for node against the committed layouts (or24, or32, and24, and32) and against fresh
gen_wide.py output for other n.

The layouts (x = column, west to east; see gen_wide.py):
  * the bus is a row of wire with a repeater at every x = 13 + 14 j (`GAP` = 13 wires between
    repeaters), so the bus splits into segments [14 j, 14 j + 12]; segment j ends in repeater j,
    the last one in the lamp (OR) or the block + torch that drives the lamp (AND);
  * OR: two levers per even column (above and below the bus): i(2c) and i(2c+1) at x = 2c;
  * AND: lever i(k) at x = 2k drives a wall torch (NOT) onto the bus; the bus is the OR of the
    inverted inputs and the final torch inverts it again.

Every consumer on the bus (a repeater, the lamp, the final torch) receives a link from every
source of its own segment (at distance ≤ 12 < 15) and from the previous repeater. In the Boolean
regime (`Family.maxOf_bool`) repeater j is therefore on iff some source of segments 0 … j is on
(the repeater restores 15), which is the induction below. Kernel-only proofs.
-/
import Redstone.Family

namespace Redstone
namespace Family

/-! ### Port numbering: `rsv graph` sorts port names as strings -/

/-- `a` sorts before `b` as decimal strings (`"10" < "2"`). -/
def decLt (a b : Nat) : Bool := decide (Nat.toDigits 10 a < Nat.toDigits 10 b)

def insertDec (k : Nat) : List Nat → List Nat
  | [] => [k]
  | h :: t => if decLt k h then k :: h :: t else h :: insertDec k t

/-- `0 … n-1` in the order of their names `p0, p1, …` sorted as strings. -/
def portOrder (n : Nat) : List Nat := (List.range n).foldl (fun acc k => insertDec k acc) []

/-- Position of port `k` among the sorted names = its lever index (graph2lean.py). -/
def portIdx (n k : Nat) : Nat := (portOrder n).idxOf k

def portNames (p : String) (n : Nat) : List String := (portOrder n).map (fun k => p ++ toString k)

/-- `idx` numbers the ports `0 … n-1` bijectively. -/
def IsPerm (n : Nat) (idx : Nat → Nat) : Prop :=
  (∀ k, k < n → idx k < n) ∧ ∀ i, i < n → ∃ k, k < n ∧ idx k = i

theorem mem_insertDec (k j : Nat) : ∀ l : List Nat, j ∈ insertDec k l ↔ j = k ∨ j ∈ l
  | [] => by simp [insertDec]
  | h :: t => by
    unfold insertDec
    split
    · simp
    · simp only [List.mem_cons, mem_insertDec k j t]
      constructor
      · rintro (h1 | h1 | h1)
        · exact Or.inr (Or.inl h1)
        · exact Or.inl h1
        · exact Or.inr (Or.inr h1)
      · rintro (h1 | h1 | h1)
        · exact Or.inr (Or.inl h1)
        · exact Or.inl h1
        · exact Or.inr (Or.inr h1)

theorem length_insertDec (k : Nat) : ∀ l : List Nat, (insertDec k l).length = l.length + 1
  | [] => rfl
  | h :: t => by
    unfold insertDec; split
    · rfl
    · simp [length_insertDec k t]

theorem nodup_insertDec (k : Nat) : ∀ l : List Nat, k ∉ l → l.Nodup → (insertDec k l).Nodup
  | [] => fun _ _ => by simp [insertDec]
  | h :: t => fun hk hl => by
    unfold insertDec; split
    · exact List.nodup_cons.mpr ⟨hk, hl⟩
    · have hkt : k ∉ t := fun h' => hk (List.mem_cons_of_mem _ h')
      have hkh : h ≠ k := fun h' => hk (h' ▸ List.mem_cons_self ..)
      refine List.nodup_cons.mpr ⟨?_, nodup_insertDec k t hkt (List.nodup_cons.mp hl).2⟩
      rw [mem_insertDec]
      rintro (h1 | h1)
      · exact hkh h1
      · exact (List.nodup_cons.mp hl).1 h1

theorem foldl_insertDec : ∀ (l acc : List Nat), (∀ j, j ∈ acc → j ∉ l) → acc.Nodup → l.Nodup →
    (∀ j, j ∈ l.foldl (fun acc k => insertDec k acc) acc ↔ j ∈ acc ∨ j ∈ l) ∧
    (l.foldl (fun acc k => insertDec k acc) acc).length = acc.length + l.length ∧
    (l.foldl (fun acc k => insertDec k acc) acc).Nodup
  | [], acc, _, hacc, _ => by simp [hacc]
  | k :: l, acc, hdis, hacc, hl => by
    rw [List.foldl_cons]
    have hkacc : k ∉ acc := fun h => hdis k h (List.mem_cons_self ..)
    have ih := foldl_insertDec l (insertDec k acc)
      (by
        intro j hj hjl
        rcases (mem_insertDec k j acc).mp hj with rfl | hj
        · exact (List.nodup_cons.mp hl).1 hjl
        · exact hdis j hj (List.mem_cons_of_mem _ hjl))
      (nodup_insertDec k acc hkacc hacc) (List.nodup_cons.mp hl).2
    refine ⟨fun j => ?_, ?_, ih.2.2⟩
    · rw [ih.1 j, mem_insertDec, List.mem_cons]
      constructor
      · rintro ((h | h) | h)
        · exact Or.inr (Or.inl h)
        · exact Or.inl h
        · exact Or.inr (Or.inr h)
      · rintro (h | h | h)
        · exact Or.inl (Or.inr h)
        · exact Or.inl (Or.inl h)
        · exact Or.inr h
    · rw [ih.2.1, length_insertDec]; simp; omega

theorem portOrder_spec (n : Nat) :
    (∀ j, j ∈ portOrder n ↔ j < n) ∧ (portOrder n).length = n ∧ (portOrder n).Nodup := by
  have h := foldl_insertDec (List.range n) [] (by simp) List.nodup_nil List.nodup_range
  refine ⟨fun j => ?_, ?_, h.2.2⟩
  · unfold portOrder; rw [h.1 j]; simp
  · unfold portOrder; rw [h.2.1]; simp

/-- The port numbering of `rsv graph` (names sorted as strings) is a permutation, for every `n`. -/
theorem portIdx_perm (n : Nat) : IsPerm n (portIdx n) := by
  obtain ⟨hmem, hlen, hnd⟩ := portOrder_spec n
  refine ⟨fun k hk => ?_, fun i hi => ?_⟩
  · unfold portIdx
    have := List.idxOf_lt_length_of_mem ((hmem k).mpr hk)
    omega
  · refine ⟨(portOrder n)[i]'(by omega), (hmem _).mp (List.getElem_mem _), ?_⟩
    exact List.Nodup.idxOf_getElem hnd i _

theorem portNames_length (p : String) (n : Nat) : (portNames p n).length = n := by
  unfold portNames; rw [List.length_map]; exact (portOrder_spec n).2.1

theorem anyN_perm {n : Nat} {idx : Nat → Nat} (hp : IsPerm n idx) (x : Inputs) :
    (∃ k, k < n ∧ x (idx k) = true) ↔ Specs.anyN n x = true := by
  rw [Specs.anyN_iff]
  constructor
  · rintro ⟨k, hk, h⟩; exact ⟨idx k, hp.1 k hk, h⟩
  · rintro ⟨i, hi, h⟩; obtain ⟨k, hk, rfl⟩ := hp.2 i hi; exact ⟨k, hk, h⟩

theorem allN_perm {n : Nat} {idx : Nat → Nat} (hp : IsPerm n idx) (x : Inputs) :
    (∀ k, k < n → x (idx k) = true) ↔ Specs.allN n x = true := by
  rw [Specs.allN_iff]
  constructor
  · intro h i hi; obtain ⟨k, hk, rfl⟩ := hp.2 i hi; exact h k hk
  · intro h k hk; exact h (idx k) (hp.1 k hk)

/-! ### OR-n -/

namespace OrBus

def cols (n : Nat) : Nat := (n + 1) / 2
/-- bus positions `0 … len n - 1` (row z = 1); the lamp is at `x = len n` -/
def len (n : Nat) : Nat := 2 * cols n + 1
/-- the lever columns: even `x < 2 * cols n` -/
def leverCol (n x : Nat) : Bool := x % 2 == 0 && x + 1 < len n
/-- graph nodes (levers, bus wire or repeater, lamp) in column `x`; ids are given in (x, z) order -/
def colCount (n x : Nat) : Nat :=
  if x < len n then (if leverCol n x then (if x + 1 < n then 3 else 2) else 1)
  else if x = len n then 1 else 0
def base (n : Nat) : Nat → Nat
  | 0 => 0
  | x + 1 => base n x + colCount n x
/-- lever `i<k>`: top of column `2 (k / 2)` for even `k`, bottom for odd `k` -/
def leverId (n k : Nat) : Nat := base n (2 * (k / 2)) + 2 * (k % 2)
def reps (n : Nat) : Nat := len n / 14
def repId (n j : Nat) : Nat := base n (14 * j + 13)
def lampId (n : Nat) : Nat := base n (len n)
/-- the bus wire read by consumer `j` (repeater `j < reps n`, or the lamp for `j = reps n`) -/
def xw (n j : Nat) : Nat := if j < reps n then 14 * j + 12 else len n - 1
/-- the levers next to bus wire `x`, reached at distance `d` -/
def leversAt (n x d : Nat) : List Edge :=
  if leverCol n x then
    ⟨leverId n x, (d : Sig), false⟩ :: (if x + 1 < n then [⟨leverId n (x + 1), (d : Sig), false⟩] else [])
  else []
/-- links of consumer `j`, in `rsv graph` order: breadth-first from its wire, westwards, then the
previous repeater (whose output enters the segment's first wire) -/
def segEdges (n j : Nat) : List Edge :=
  (List.range (xw n j - 14 * j + 1)).flatMap (fun d => leversAt n (xw n j - d) d) ++
    (if j = 0 then [] else [⟨repId n (j - 1), ((xw n j - 14 * j : Nat) : Sig), false⟩])

def leverNode (n : Nat) (idx : Nat → Nat) (k : Nat) : Node :=
  { id := leverId n k, kind := .lever (idx k), inputs := [] }
def repNode (n j : Nat) : Node := { id := repId n j, kind := .repeater, inputs := segEdges n j }
def lampNode (n : Nat) : Node := { id := lampId n, kind := .lamp, inputs := segEdges n (reps n) }

/-- The OR-n bus with lever `i<k>` reading input bit `idx k`. -/
def layoutWith (n : Nat) (idx : Nat → Nat) (names : List String) : Layout where
  nodes := (List.range n).map (leverNode n idx) ++ (List.range (reps n)).map (repNode n) ++ [lampNode n]
  inputs := names
  outputs := ["y"]
  outIds := [lampId n]

/-- `gen_wide.py`'s OR-n bus, ports numbered as `rsv graph` does. -/
def layout (n : Nat) : Layout := layoutWith n (portIdx n) (portNames "i" n)

def spec (n : Nat) (names : List String) : Spec where
  name := "or" ++ toString n
  inputs := names
  outputs := ["y"]
  eval x := [Specs.anyN n x]

/-! Arithmetic of the layout -/

theorem len_odd (n : Nat) : len n % 2 = 1 := by unfold len; omega
theorem lt_len_of_lt (n k : Nat) (hk : k < n) : k + 1 < len n := by unfold len cols; omega

theorem xw_ge (n j : Nat) (hj : j ≤ reps n) : 14 * j ≤ xw n j := by
  unfold xw reps at *; split <;> (have := len_odd n; omega)
theorem xw_le (n j : Nat) (hj : j ≤ reps n) : xw n j ≤ 14 * j + 12 := by
  unfold xw reps at *; split <;> (have := len_odd n; omega)
theorem xw_lt (n j : Nat) (_hj : j ≤ reps n) : xw n j < len n := by
  unfold xw reps at *; split <;> (have := len_odd n; omega)

/-- Sources of the links of consumer `j`: levers of segment `j`, and repeater `j - 1`. -/
theorem segEdges_src (n j : Nat) (hj : j ≤ reps n) :
    ∀ e ∈ segEdges n j, e.ss ≠ 15 ∧
      ((∃ k, k < n ∧ 2 * (k / 2) / 14 = j ∧ e.src = leverId n k) ∨ (j ≠ 0 ∧ e.src = repId n (j - 1))) := by
  have h1 := xw_ge n j hj
  have h2 := xw_le n j hj
  have h3 := xw_lt n j hj
  intro e he
  simp only [segEdges, List.mem_append, List.mem_flatMap, List.mem_range] at he
  rcases he with ⟨d, hd, he⟩ | he
  · have hd15 : ((d : Sig)) ≠ 15 := by
      intro h; have := congrArg BitVec.toNat h; simp at this; omega
    simp only [leversAt] at he
    split at he
    · next hc =>
      simp only [leverCol, Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq] at hc
      simp only [List.mem_cons] at he
      rcases he with rfl | he
      · refine ⟨hd15, Or.inl ⟨xw n j - d, ?_, ?_, rfl⟩⟩ <;> (unfold len cols at hc; omega)
      · split at he
        · simp only [List.mem_singleton] at he; subst he
          refine ⟨hd15, Or.inl ⟨xw n j - d + 1, by omega, ?_, rfl⟩⟩; omega
        · simp at he
    · simp at he
  · split at he
    · simp at he
    · next hj0 =>
      simp only [List.mem_singleton] at he; subst he
      refine ⟨?_, Or.inr ⟨hj0, rfl⟩⟩
      intro h; have := congrArg BitVec.toNat h; simp at this; omega

theorem segEdges_lever (n j : Nat) (hj : j ≤ reps n) (k : Nat) (hk : k < n) (hseg : 2 * (k / 2) / 14 = j) :
    ∃ e ∈ segEdges n j, e.src = leverId n k := by
  have h1 := xw_ge n j hj
  have h2 := xw_le n j hj
  have h3 := xw_lt n j hj
  have hkl := lt_len_of_lt n k hk
  have hx : 2 * (k / 2) ≤ xw n j := by
    unfold xw reps at *; split <;> omega
  simp only [segEdges, List.mem_append, List.mem_flatMap, List.mem_range]
  have hcol : leverCol n (2 * (k / 2)) = true := by
    simp only [leverCol, Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq]; omega
  have hxd : xw n j - (xw n j - 2 * (k / 2)) = 2 * (k / 2) := by omega
  rcases Nat.mod_two_eq_zero_or_one k with hk2 | hk2
  · refine ⟨⟨leverId n (2 * (k / 2)), ((xw n j - 2 * (k / 2) : Nat) : Sig), false⟩,
      Or.inl ⟨xw n j - 2 * (k / 2), by omega, ?_⟩, ?_⟩
    · rw [hxd, leversAt, hcol]; simp
    · show leverId n (2 * (k / 2)) = leverId n k
      congr 1; omega
  · refine ⟨⟨leverId n (2 * (k / 2) + 1), ((xw n j - 2 * (k / 2) : Nat) : Sig), false⟩,
      Or.inl ⟨xw n j - 2 * (k / 2), by omega, ?_⟩, ?_⟩
    · rw [hxd, leversAt, hcol]
      have : 2 * (k / 2) + 1 < n := by omega
      simp [this]
    · show leverId n (2 * (k / 2) + 1) = leverId n k
      congr 1; omega

theorem segEdges_rep (n j : Nat) (hj0 : j ≠ 0) : ∃ e ∈ segEdges n j, e.src = repId n (j - 1) := by
  simp only [segEdges, List.mem_append, hj0, if_false, List.mem_singleton]
  exact ⟨_, Or.inr rfl, rfl⟩

theorem segEdges_noSide (n j : Nat) : ∀ e ∈ segEdges n j, e.side = false := by
  intro e he
  simp only [segEdges, List.mem_append, List.mem_flatMap, List.mem_range] at he
  rcases he with ⟨d, _, he⟩ | he
  · simp only [leversAt] at he
    split at he
    · simp only [List.mem_cons] at he
      rcases he with rfl | he
      · rfl
      · split at he
        · simp only [List.mem_singleton] at he; subst he; rfl
        · simp at he
    · simp at he
  · split at he
    · simp at he
    · simp only [List.mem_singleton] at he; subst he; rfl

/-! The steady state of the OR bus -/

section
variable {n : Nat} {idx : Nat → Nat} {names : List String} {x : Inputs} {s : State}

theorem lever_val (h : Steady x (layoutWith n idx names).nodes s) (k : Nat) (hk : k < n) :
    s (leverId n k) = if x (idx k) then 15 else 0 := by
  have hm : leverNode n idx k ∈ (layoutWith n idx names).nodes := by
    simp only [layoutWith, List.mem_append, List.mem_map, List.mem_range]
    exact Or.inl (Or.inl ⟨k, hk, rfl⟩)
  exact h _ hm

theorem rep_eq (h : Steady x (layoutWith n idx names).nodes s) (j : Nat) (hj : j < reps n) :
    s (repId n j) = if maxOf s (segEdges n j) ≠ 0 then 15 else 0 := by
  have hm : repNode n j ∈ (layoutWith n idx names).nodes := by
    simp only [layoutWith, List.mem_append, List.mem_map, List.mem_range]
    exact Or.inl (Or.inr ⟨j, hj, rfl⟩)
  have := h _ hm
  simp only [repNode, step_repeater, baseLinks_of_noSide (segEdges_noSide n j)] at this
  exact this

theorem lamp_eq (h : Steady x (layoutWith n idx names).nodes s) :
    s (lampId n) = if maxOf s (segEdges n (reps n)) ≠ 0 then 15 else 0 := by
  have hm : lampNode n ∈ (layoutWith n idx names).nodes := by
    simp [layoutWith]
  exact h _ hm

/-- The fan-in of consumer `j ≤ reps n`, once repeater `j - 1` is known to be Boolean. -/
theorem seg_on (h : Steady x (layoutWith n idx names).nodes s) (j : Nat) (hj : j ≤ reps n)
    (hprev : j ≠ 0 → IsBool (s (repId n (j - 1)))) :
    maxOf s (segEdges n j) ≠ 0 ↔
      (∃ k, k < n ∧ 2 * (k / 2) / 14 = j ∧ x (idx k) = true) ∨ (j ≠ 0 ∧ s (repId n (j - 1)) = 15) := by
  have hsrc := segEdges_src n j hj
  rw [maxOf_bool]
  · constructor
    · rintro ⟨e, he, hon⟩
      rcases (hsrc e he).2 with ⟨k, hk, hseg, hsk⟩ | ⟨hj0, hsk⟩
      · rw [hsk, lever_val h k hk] at hon
        refine Or.inl ⟨k, hk, hseg, ?_⟩
        cases hx : x (idx k) <;> simp_all
      · rw [hsk] at hon; exact Or.inr ⟨hj0, hon⟩
    · rintro (⟨k, hk, hseg, hx⟩ | ⟨hj0, hon⟩)
      · obtain ⟨e, he, hsk⟩ := segEdges_lever n j hj k hk hseg
        exact ⟨e, he, by rw [hsk, lever_val h k hk, hx]; rfl⟩
      · obtain ⟨e, he, hsk⟩ := segEdges_rep n j hj0
        exact ⟨e, he, by rw [hsk, hon]⟩
  · intro e he
    rcases (hsrc e he).2 with ⟨k, hk, _, hsk⟩ | ⟨hj0, hsk⟩
    · rw [hsk, lever_val h k hk]; exact isBool_ite _
    · rw [hsk]; exact hprev hj0
  · exact fun e he => (hsrc e he).1

/-- **Segment lemma, by induction over the repeaters**: repeater `j` is `15` iff some lever of
segments `0 … j` is on, and `0` otherwise. -/
theorem rep_val (h : Steady x (layoutWith n idx names).nodes s) :
    ∀ j, j < reps n → IsBool (s (repId n j)) ∧
      (s (repId n j) = 15 ↔ ∃ k, k < n ∧ 2 * (k / 2) / 14 ≤ j ∧ x (idx k) = true)
  | 0, hj => by
    rw [rep_eq h 0 hj]
    refine ⟨isBool_ite _, ?_⟩
    rw [ite15_eq15, seg_on h 0 (by omega) (by simp)]
    constructor
    · rintro (⟨k, hk, hseg, hx⟩ | ⟨h0, _⟩)
      · exact ⟨k, hk, by omega, hx⟩
      · exact absurd rfl h0
    · rintro ⟨k, hk, hseg, hx⟩; exact Or.inl ⟨k, hk, by omega, hx⟩
  | j + 1, hj => by
    have ih := rep_val h j (by omega)
    rw [rep_eq h (j + 1) hj]
    refine ⟨isBool_ite _, ?_⟩
    have hs := seg_on h (j + 1) (by omega) (fun _ => ih.1)
    simp only [Nat.add_sub_cancel] at hs
    rw [ite15_eq15, hs, ih.2]
    constructor
    · rintro (⟨k, hk, hseg, hx⟩ | ⟨_, k, hk, hseg, hx⟩)
      · exact ⟨k, hk, by omega, hx⟩
      · exact ⟨k, hk, by omega, hx⟩
    · rintro ⟨k, hk, hseg, hx⟩
      rcases Nat.lt_or_ge j (2 * (k / 2) / 14) with hlt | hge
      · exact Or.inl ⟨k, hk, by omega, hx⟩
      · exact Or.inr ⟨by omega, k, hk, hge, hx⟩

/-- The lamp is lit iff some lever is on. -/
theorem lamp_on (h : Steady x (layoutWith n idx names).nodes s) :
    s (lampId n) ≠ 0 ↔ ∃ k, k < n ∧ x (idx k) = true := by
  rw [lamp_eq h]
  have hs := seg_on h (reps n) (Nat.le_refl _)
    (fun h0 => (rep_val h (reps n - 1) (by omega)).1)
  rw [ite15_ne0, hs]
  constructor
  · rintro (⟨k, hk, _, hx⟩ | ⟨h0, hon⟩)
    · exact ⟨k, hk, hx⟩
    · obtain ⟨k, hk, _, hx⟩ := (rep_val h (reps n - 1) (by omega)).2.mp hon
      exact ⟨k, hk, hx⟩
  · rintro ⟨k, hk, hx⟩
    have hkl := lt_len_of_lt n k hk
    rcases Nat.lt_or_ge (2 * (k / 2) / 14) (reps n) with hlt | hge
    · refine Or.inr ⟨by omega, (rep_val h (reps n - 1) (by omega)).2.mpr ⟨k, hk, by omega, hx⟩⟩
    · refine Or.inl ⟨k, hk, ?_, hx⟩
      unfold reps len cols at *; omega

end

/-! Ids are distinct and the node list is in topological order, for every `n` -/

theorem base_add_lt (n : Nat) {x y a : Nat} (hxy : x < y) (ha : a < colCount n x) :
    base n x + a < base n y := by
  induction y with
  | zero => omega
  | succ y ih =>
    simp only [base]
    rcases Nat.lt_or_ge x y with h | h
    · have := ih h; omega
    · have : x = y := by omega
      subst this; omega

theorem off_lt (n k : Nat) (hk : k < n) :
    2 * (k % 2) < colCount n (2 * (k / 2)) := by
  have hkl := lt_len_of_lt n k hk
  unfold colCount leverCol
  have h1 : 2 * (k / 2) < len n := by omega
  have h2 : (2 * (k / 2) % 2 == 0 && 2 * (k / 2) + 1 < len n) = true := by
    simp only [Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq]; omega
  simp only [h1, h2, if_true]
  split <;> omega

theorem rep_col (n j : Nat) (hj : j < reps n) : colCount n (14 * j + 13) = 1 := by
  unfold colCount leverCol
  have h1 : 14 * j + 13 < len n := by unfold reps at hj; omega
  have h2 : (((14 * j + 13) % 2 == 0) && 14 * j + 13 + 1 < len n) = false := by
    simp only [Bool.and_eq_false_iff, beq_eq_false_iff_ne]; omega
  simp [h1, h2]

theorem lamp_col (n : Nat) : colCount n (len n) = 1 := by
  unfold colCount; simp

theorem leverId_ne (n : Nat) {k k' : Nat} (hk : k < n) (hk' : k' < k) : leverId n k' ≠ leverId n k := by
  unfold leverId
  have h1 := off_lt n k hk
  have h2 := off_lt n k' (by omega)
  rcases Nat.lt_or_ge (2 * (k' / 2)) (2 * (k / 2)) with h | h
  · have := base_add_lt n h h2; omega
  · have : k' / 2 = k / 2 := by omega
    rw [this]; omega

theorem leverId_ne_repId (n : Nat) {k j : Nat} (hk : k < n) (hj : j < reps n) : leverId n k ≠ repId n j := by
  unfold leverId repId
  have h1 := off_lt n k hk
  have h2 := rep_col n j hj
  rcases Nat.lt_or_ge (2 * (k / 2)) (14 * j + 13) with h | h
  · have := base_add_lt n h h1; omega
  · have := base_add_lt n (a := 0) (show 14 * j + 13 < 2 * (k / 2) by omega) (by omega); omega

theorem repId_lt (n : Nat) {j j' : Nat} (hj : j < reps n) (hj' : j' < j) : repId n j' < repId n j := by
  unfold repId
  have := base_add_lt n (a := 0) (show 14 * j' + 13 < 14 * j + 13 by omega) (by rw [rep_col n j' (by omega)]; omega)
  omega

theorem lt_lampId_lever (n : Nat) {k : Nat} (hk : k < n) : leverId n k < lampId n := by
  unfold leverId lampId
  have := base_add_lt n (show 2 * (k / 2) < len n by have := lt_len_of_lt n k hk; omega) (off_lt n k hk)
  omega

theorem lt_lampId_rep (n : Nat) {j : Nat} (hj : j < reps n) : repId n j < lampId n := by
  unfold repId lampId
  have := base_add_lt n (a := 0) (show 14 * j + 13 < len n by unfold reps at hj; omega)
    (by rw [rep_col n j hj]; omega)
  omega

theorem topoSorted (n : Nat) (idx : Nat → Nat) (names : List String) :
    TopoSorted (layoutWith n idx names).nodes := by
  apply TopoSorted.of_TopoOK
  simp only [layoutWith]
  rw [TopoOK.append, TopoOK.append]
  simp only [List.append_nil, ids_append, List.reverse_append]
  refine ⟨⟨?_, ?_⟩, ?_⟩
  · apply TopoOK.range_map
    · intro i _; simp
    · intro i i' hi' hi; exact leverId_ne n hi hi'
    · intro i _ e he; simp [leverNode] at he
  · apply TopoOK.range_map
    · intro j hj hmem
      obtain ⟨k, hk, hid⟩ := (mem_ids_reverse_map _ _ _).mp hmem
      exact leverId_ne_repId n (List.mem_range.mp hk) hj hid
    · intro j j' hj' hj; exact Nat.ne_of_lt (repId_lt n hj hj')
    · intro j hj e he
      simp only [repNode] at he
      rcases (segEdges_src n j (by omega) e he).2 with ⟨k, hk, _, hsk⟩ | ⟨hj0, hsk⟩
      · left; rw [mem_ids_reverse_map]; exact ⟨k, List.mem_range.mpr hk, hsk.symm⟩
      · right; exact ⟨j - 1, by omega, hsk⟩
  · rw [TopoOK.singleton]
    constructor
    · intro hmem
      rcases List.mem_append.mp hmem with hmem | hmem
      · obtain ⟨j, hj, hid⟩ := (mem_ids_reverse_map _ _ _).mp hmem
        exact Nat.ne_of_lt (lt_lampId_rep n (List.mem_range.mp hj)) hid
      · obtain ⟨k, hk, hid⟩ := (mem_ids_reverse_map _ _ _).mp hmem
        exact Nat.ne_of_lt (lt_lampId_lever n (List.mem_range.mp hk)) hid
    · intro e he
      simp only [lampNode] at he
      rw [List.mem_append, mem_ids_reverse_map, mem_ids_reverse_map]
      rcases (segEdges_src n (reps n) (Nat.le_refl _) e he).2 with ⟨k, hk, _, hsk⟩ | ⟨hj0, hsk⟩
      · exact Or.inr ⟨k, List.mem_range.mpr hk, hsk.symm⟩
      · exact Or.inl ⟨reps n - 1, List.mem_range.mpr (by omega), hsk.symm⟩

theorem wf (n : Nat) (idx : Nat → Nat) (names : List String) (hp : IsPerm n idx)
    (hlen : names.length = n) : (layoutWith n idx names).wf = true := by
  simp only [Layout.wf, layoutWith, Bool.and_eq_true, List.all_eq_true, List.any_eq_true,
    List.mem_append, List.mem_map, List.mem_range, List.mem_singleton, beq_iff_eq]
  refine ⟨⟨?_, rfl⟩, ?_⟩
  · rintro m ((⟨k, hk, rfl⟩ | ⟨j, hj, rfl⟩) | rfl)
    · simp [leverNode, hlen, hp.1 k hk]
    · simp only [repNode, List.all_eq_true, Bool.not_eq_true']
      exact segEdges_noSide n j
    · rfl
  · intro i hi
    exact ⟨lampNode n, Or.inr rfl, hi.symm, rfl⟩

/-- **OR-n, for every n.** The bus of `gen_wide.py` implements the OR of its `n` inputs, for any
numbering `idx` of the levers that is a permutation of the input positions. -/
theorem implements (n : Nat) (idx : Nat → Nat) (names : List String) (hp : IsPerm n idx)
    (hlen : names.length = n) : Implements (layoutWith n idx names) (spec n names) := by
  refine ⟨rfl, rfl, wf n idx names hp hlen, topoSorted n idx names, ?_⟩
  intro x s h
  simp only [Layout.read, layoutWith, spec, List.map_cons, List.map_nil, List.cons.injEq, and_true]
  apply Bool.eq_iff_iff.mpr
  rw [bne_iff_ne, ne_eq, ← ne_eq, lamp_on h, anyN_perm hp]

end OrBus

/-! ### AND-n -/

namespace AndBus

/-- bus positions `0 … len n - 1` (row z = 4); block at `len n`, final torch at `len n + 1`,
lamp at `len n + 2` -/
def len (n : Nat) : Nat := 2 * n + 1
/-- the input columns `x = 2 k`, `k < n`: lever (z = 0), wire (z = 1), block, wall torch (z = 3),
bus (z = 4) -/
def inCol (n x : Nat) : Bool := x % 2 == 0 && x < 2 * n
def colCount (n x : Nat) : Nat :=
  if x < len n then (if inCol n x then 4 else 1)
  else if x = len n + 1 ∨ x = len n + 2 then 1 else 0
def base (n : Nat) : Nat → Nat
  | 0 => 0
  | x + 1 => base n x + colCount n x
def leverId (n k : Nat) : Nat := base n (2 * k)
def torchId (n k : Nat) : Nat := base n (2 * k) + 2
def reps (n : Nat) : Nat := len n / 14
def repId (n j : Nat) : Nat := base n (14 * j + 13)
def finalId (n : Nat) : Nat := base n (len n + 1)
def lampId (n : Nat) : Nat := base n (len n + 2)
def xw (n j : Nat) : Nat := if j < reps n then 14 * j + 12 else len n - 1
def torchesAt (n x d : Nat) : List Edge :=
  if inCol n x then [⟨torchId n (x / 2), (d : Sig), false⟩] else []
def segEdges (n j : Nat) : List Edge :=
  (List.range (xw n j - 14 * j + 1)).flatMap (fun d => torchesAt n (xw n j - d) d) ++
    (if j = 0 then [] else [⟨repId n (j - 1), ((xw n j - 14 * j : Nat) : Sig), false⟩])

def leverNode (n : Nat) (idx : Nat → Nat) (k : Nat) : Node :=
  { id := leverId n k, kind := .lever (idx k), inputs := [] }
def torchNode (n k : Nat) : Node :=
  { id := torchId n k, kind := .torch, inputs := [⟨leverId n k, 0, false⟩] }
def repNode (n j : Nat) : Node := { id := repId n j, kind := .repeater, inputs := segEdges n j }
def finalNode (n : Nat) : Node := { id := finalId n, kind := .torch, inputs := segEdges n (reps n) }
def lampNode (n : Nat) : Node := { id := lampId n, kind := .lamp, inputs := [⟨finalId n, 0, false⟩] }

def layoutWith (n : Nat) (idx : Nat → Nat) (names : List String) : Layout where
  nodes := (List.range n).map (leverNode n idx) ++ (List.range n).map (torchNode n) ++
    (List.range (reps n)).map (repNode n) ++ [finalNode n, lampNode n]
  inputs := names
  outputs := ["y"]
  outIds := [lampId n]

/-- `gen_wide.py`'s AND-n bus, ports numbered as `rsv graph` does. -/
def layout (n : Nat) : Layout := layoutWith n (portIdx n) (portNames "i" n)

def spec (n : Nat) (names : List String) : Spec where
  name := "and" ++ toString n
  inputs := names
  outputs := ["y"]
  eval x := [Specs.allN n x]

theorem xw_ge (n j : Nat) (hj : j ≤ reps n) : 14 * j ≤ xw n j := by
  unfold xw reps len at *; split <;> omega
theorem xw_le (n j : Nat) (hj : j ≤ reps n) : xw n j ≤ 14 * j + 12 := by
  unfold xw reps len at *; split <;> omega
theorem xw_lt (n j : Nat) (_hj : j ≤ reps n) : xw n j < len n := by
  unfold xw reps len at *; split <;> omega

theorem segEdges_src (n j : Nat) (hj : j ≤ reps n) :
    ∀ e ∈ segEdges n j, e.ss ≠ 15 ∧
      ((∃ k, k < n ∧ k / 7 = j ∧ e.src = torchId n k) ∨ (j ≠ 0 ∧ e.src = repId n (j - 1))) := by
  have h1 := xw_ge n j hj
  have h2 := xw_le n j hj
  intro e he
  simp only [segEdges, List.mem_append, List.mem_flatMap, List.mem_range] at he
  rcases he with ⟨d, hd, he⟩ | he
  · have hd15 : ((d : Sig)) ≠ 15 := by
      intro h; have := congrArg BitVec.toNat h; simp at this; omega
    simp only [torchesAt] at he
    split at he
    · next hc =>
      simp only [inCol, Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq] at hc
      simp only [List.mem_singleton] at he; subst he
      exact ⟨hd15, Or.inl ⟨(xw n j - d) / 2, by omega, by omega, rfl⟩⟩
    · simp at he
  · split at he
    · simp at he
    · next hj0 =>
      simp only [List.mem_singleton] at he; subst he
      refine ⟨?_, Or.inr ⟨hj0, rfl⟩⟩
      intro h; have := congrArg BitVec.toNat h; simp at this; omega

theorem segEdges_torch (n j : Nat) (hj : j ≤ reps n) (k : Nat) (hk : k < n) (hseg : k / 7 = j) :
    ∃ e ∈ segEdges n j, e.src = torchId n k := by
  have h1 := xw_ge n j hj
  have h2 := xw_le n j hj
  have hx : 2 * k ≤ xw n j := by unfold xw reps len at *; split <;> omega
  simp only [segEdges, List.mem_append, List.mem_flatMap, List.mem_range]
  have hcol : inCol n (2 * k) = true := by
    simp only [inCol, Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq]; omega
  have hxd : xw n j - (xw n j - 2 * k) = 2 * k := by omega
  refine ⟨⟨torchId n (2 * k / 2), ((xw n j - 2 * k : Nat) : Sig), false⟩,
    Or.inl ⟨xw n j - 2 * k, by omega, ?_⟩, ?_⟩
  · rw [hxd, torchesAt, hcol]; simp
  · show torchId n (2 * k / 2) = torchId n k
    congr 1; omega

theorem segEdges_rep (n j : Nat) (hj0 : j ≠ 0) : ∃ e ∈ segEdges n j, e.src = repId n (j - 1) := by
  simp only [segEdges, List.mem_append, hj0, if_false, List.mem_singleton]
  exact ⟨_, Or.inr rfl, rfl⟩

theorem segEdges_noSide (n j : Nat) : ∀ e ∈ segEdges n j, e.side = false := by
  intro e he
  simp only [segEdges, List.mem_append, List.mem_flatMap, List.mem_range] at he
  rcases he with ⟨d, _, he⟩ | he
  · simp only [torchesAt] at he
    split at he
    · simp only [List.mem_singleton] at he; subst he; rfl
    · simp at he
  · split at he
    · simp at he
    · simp only [List.mem_singleton] at he; subst he; rfl

section
variable {n : Nat} {idx : Nat → Nat} {names : List String} {x : Inputs} {s : State}

theorem mem_nodes {m : Node} (h : m ∈ (List.range n).map (leverNode n idx) ∨ m ∈ (List.range n).map (torchNode n) ∨
    m ∈ (List.range (reps n)).map (repNode n) ∨ m = finalNode n ∨ m = lampNode n) :
    m ∈ (layoutWith n idx names).nodes := by
  simp only [layoutWith, List.mem_append, List.mem_cons, List.mem_nil_iff, or_false]
  rcases h with h | h | h | h | h
  · exact Or.inl (Or.inl (Or.inl h))
  · exact Or.inl (Or.inl (Or.inr h))
  · exact Or.inl (Or.inr h)
  · exact Or.inr (Or.inl h)
  · exact Or.inr (Or.inr h)

theorem lever_val (h : Steady x (layoutWith n idx names).nodes s) (k : Nat) (hk : k < n) :
    s (leverId n k) = if x (idx k) then 15 else 0 :=
  h _ (mem_nodes (Or.inl (List.mem_map.mpr ⟨k, List.mem_range.mpr hk, rfl⟩)))

/-- The input torch inverts its lever. -/
theorem torch_val (h : Steady x (layoutWith n idx names).nodes s) (k : Nat) (hk : k < n) :
    s (torchId n k) = if x (idx k) then 0 else 15 := by
  have := h _ (mem_nodes (Or.inr (Or.inl (List.mem_map.mpr ⟨k, List.mem_range.mpr hk, rfl⟩))))
  simp only [torchNode, step_torch, maxOf, List.foldl_nil, deliver, sat] at this
  rw [this, lever_val h k hk]
  cases x (idx k) <;> decide

theorem rep_eq (h : Steady x (layoutWith n idx names).nodes s) (j : Nat) (hj : j < reps n) :
    s (repId n j) = if maxOf s (segEdges n j) ≠ 0 then 15 else 0 := by
  have := h _ (mem_nodes (Or.inr (Or.inr (Or.inl (List.mem_map.mpr ⟨j, List.mem_range.mpr hj, rfl⟩)))))
  simp only [repNode, step_repeater, baseLinks_of_noSide (segEdges_noSide n j)] at this
  exact this

theorem seg_on (h : Steady x (layoutWith n idx names).nodes s) (j : Nat) (hj : j ≤ reps n)
    (hprev : j ≠ 0 → IsBool (s (repId n (j - 1)))) :
    maxOf s (segEdges n j) ≠ 0 ↔
      (∃ k, k < n ∧ k / 7 = j ∧ x (idx k) = false) ∨ (j ≠ 0 ∧ s (repId n (j - 1)) = 15) := by
  have hsrc := segEdges_src n j hj
  rw [maxOf_bool]
  · constructor
    · rintro ⟨e, he, hon⟩
      rcases (hsrc e he).2 with ⟨k, hk, hseg, hsk⟩ | ⟨hj0, hsk⟩
      · rw [hsk, torch_val h k hk] at hon
        refine Or.inl ⟨k, hk, hseg, ?_⟩
        cases hx : x (idx k) <;> simp_all
      · rw [hsk] at hon; exact Or.inr ⟨hj0, hon⟩
    · rintro (⟨k, hk, hseg, hx⟩ | ⟨hj0, hon⟩)
      · obtain ⟨e, he, hsk⟩ := segEdges_torch n j hj k hk hseg
        exact ⟨e, he, by rw [hsk, torch_val h k hk, hx]; rfl⟩
      · obtain ⟨e, he, hsk⟩ := segEdges_rep n j hj0
        exact ⟨e, he, by rw [hsk, hon]⟩
  · intro e he
    rcases (hsrc e he).2 with ⟨k, hk, _, hsk⟩ | ⟨hj0, hsk⟩
    · rw [hsk, torch_val h k hk]; unfold IsBool; split <;> simp
    · rw [hsk]; exact hprev hj0
  · exact fun e he => (hsrc e he).1

/-- Repeater `j` is `15` iff some lever of segments `0 … j` is off. -/
theorem rep_val (h : Steady x (layoutWith n idx names).nodes s) :
    ∀ j, j < reps n → IsBool (s (repId n j)) ∧
      (s (repId n j) = 15 ↔ ∃ k, k < n ∧ k / 7 ≤ j ∧ x (idx k) = false)
  | 0, hj => by
    rw [rep_eq h 0 hj]
    refine ⟨isBool_ite _, ?_⟩
    rw [ite15_eq15, seg_on h 0 (by omega) (by simp)]
    constructor
    · rintro (⟨k, hk, hseg, hx⟩ | ⟨h0, _⟩)
      · exact ⟨k, hk, by omega, hx⟩
      · exact absurd rfl h0
    · rintro ⟨k, hk, hseg, hx⟩; exact Or.inl ⟨k, hk, by omega, hx⟩
  | j + 1, hj => by
    have ih := rep_val h j (by omega)
    rw [rep_eq h (j + 1) hj]
    refine ⟨isBool_ite _, ?_⟩
    have hs := seg_on h (j + 1) (by omega) (fun _ => ih.1)
    simp only [Nat.add_sub_cancel] at hs
    rw [ite15_eq15, hs, ih.2]
    constructor
    · rintro (⟨k, hk, hseg, hx⟩ | ⟨_, k, hk, hseg, hx⟩)
      · exact ⟨k, hk, by omega, hx⟩
      · exact ⟨k, hk, by omega, hx⟩
    · rintro ⟨k, hk, hseg, hx⟩
      rcases Nat.lt_or_ge j (k / 7) with hlt | hge
      · exact Or.inl ⟨k, hk, by omega, hx⟩
      · exact Or.inr ⟨by omega, k, hk, hge, hx⟩

/-- The bus (input of the final torch) is on iff some lever is off. -/
theorem bus_on (h : Steady x (layoutWith n idx names).nodes s) :
    maxOf s (segEdges n (reps n)) ≠ 0 ↔ ∃ k, k < n ∧ x (idx k) = false := by
  rw [seg_on h (reps n) (Nat.le_refl _) (fun h0 => (rep_val h (reps n - 1) (by omega)).1)]
  constructor
  · rintro (⟨k, hk, _, hx⟩ | ⟨h0, hon⟩)
    · exact ⟨k, hk, hx⟩
    · obtain ⟨k, hk, _, hx⟩ := (rep_val h (reps n - 1) (by omega)).2.mp hon
      exact ⟨k, hk, hx⟩
  · rintro ⟨k, hk, hx⟩
    rcases Nat.lt_or_ge (k / 7) (reps n) with hlt | hge
    · exact Or.inr ⟨by omega, (rep_val h (reps n - 1) (by omega)).2.mpr ⟨k, hk, by omega, hx⟩⟩
    · refine Or.inl ⟨k, hk, ?_, hx⟩
      unfold reps len at *; omega

/-- The lamp is lit iff every lever is on. -/
theorem lamp_on (h : Steady x (layoutWith n idx names).nodes s) :
    s (lampId n) ≠ 0 ↔ ∀ k, k < n → x (idx k) = true := by
  have hl := h _ (mem_nodes (Or.inr (Or.inr (Or.inr (Or.inr rfl)))))
  have hf := h _ (mem_nodes (Or.inr (Or.inr (Or.inr (Or.inl rfl)))))
  simp only [lampNode, step_lamp, maxOf, List.foldl_nil, deliver, sat] at hl
  simp only [finalNode, step_torch] at hf
  rw [hl, ite15_ne0]
  have hb := bus_on h
  constructor
  · intro hne k hk
    cases hx : x (idx k)
    · exfalso; apply hne
      have : maxOf s (segEdges n (reps n)) ≠ 0 := hb.mpr ⟨k, hk, hx⟩
      rw [hf, if_neg this]; decide
    · rfl
  · intro hall
    have : maxOf s (segEdges n (reps n)) = 0 := by
      apply Classical.byContradiction; intro hne
      obtain ⟨k, hk, hx⟩ := hb.mp hne
      rw [hall k hk] at hx; exact Bool.noConfusion hx
    rw [hf, if_pos this]; decide

end

/-! Ids and order -/

theorem base_add_lt (n : Nat) {x y a : Nat} (hxy : x < y) (ha : a < colCount n x) :
    base n x + a < base n y := by
  induction y with
  | zero => omega
  | succ y ih =>
    simp only [base]
    rcases Nat.lt_or_ge x y with h | h
    · have := ih h; omega
    · have : x = y := by omega
      subst this; omega

theorem in_col (n k : Nat) (hk : k < n) : colCount n (2 * k) = 4 := by
  have h1 : 2 * k < len n := by unfold len; omega
  have h2 : inCol n (2 * k) = true := by
    simp only [inCol, Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq]; omega
  unfold colCount; rw [if_pos h1, if_pos h2]

theorem rep_col (n j : Nat) (hj : j < reps n) : colCount n (14 * j + 13) = 1 := by
  have h1 : 14 * j + 13 < len n := by unfold reps at hj; omega
  have h2 : inCol n (14 * j + 13) = false := by
    simp only [inCol, Bool.and_eq_false_iff, beq_eq_false_iff_ne]; omega
  unfold colCount; rw [if_pos h1, h2]; rfl

theorem final_col (n : Nat) : colCount n (len n + 1) = 1 := by
  unfold colCount; rw [if_neg (by omega), if_pos (Or.inl rfl)]

/-- Every node lies in a column `c` at offset `o < colCount n c`: `base n c + o`. -/
theorem id_lt {n c o c' o' : Nat} (hc : c < c') (ho : o < colCount n c) : base n c + o < base n c' + o' := by
  have := base_add_lt n hc ho; omega

theorem topoSorted (n : Nat) (idx : Nat → Nat) (names : List String) :
    TopoSorted (layoutWith n idx names).nodes := by
  apply TopoSorted.of_TopoOK
  simp only [layoutWith]
  rw [TopoOK.append, TopoOK.append, TopoOK.append]
  simp only [List.append_nil, ids_append, List.reverse_append]
  have hlev : ∀ k k', k < n → k' < n → k ≠ k' → leverId n k ≠ leverId n k' := by
    intro k k' hk hk' hne
    unfold leverId
    rcases Nat.lt_or_ge k k' with h | h
    · exact Nat.ne_of_lt (by have := id_lt (n := n) (o := 0) (o' := 0) (show 2 * k < 2 * k' by omega) (by rw [in_col n k hk]; omega); simpa using this)
    · exact Nat.ne_of_gt (by have := id_lt (n := n) (o := 0) (o' := 0) (show 2 * k' < 2 * k by omega) (by rw [in_col n k' hk']; omega); simpa using this)
  have htor : ∀ k k', k < n → k' < n → k ≠ k' → torchId n k ≠ torchId n k' := by
    intro k k' hk hk' hne
    unfold torchId
    rcases Nat.lt_or_ge k k' with h | h
    · exact Nat.ne_of_lt (id_lt (show 2 * k < 2 * k' by omega) (by rw [in_col n k hk]; omega))
    · exact Nat.ne_of_gt (id_lt (show 2 * k' < 2 * k by omega) (by rw [in_col n k' hk']; omega))
  have hlt : ∀ k k', k < n → k' < n → leverId n k ≠ torchId n k' := by
    intro k k' hk hk'
    unfold leverId torchId
    rcases Nat.lt_trichotomy k k' with h | rfl | h
    · have := id_lt (n := n) (o := 0) (o' := 2) (show 2 * k < 2 * k' by omega) (by rw [in_col n k hk]; omega)
      omega
    · omega
    · have := id_lt (n := n) (o := 2) (o' := 0) (show 2 * k' < 2 * k by omega) (by rw [in_col n k' hk']; omega)
      omega
  have hrep : ∀ j k o, j < reps n → k < n → o < 4 → repId n j ≠ base n (2 * k) + o := by
    intro j k o hj hk ho
    unfold repId
    rcases Nat.lt_or_ge (14 * j + 13) (2 * k) with h | h
    · have := id_lt (n := n) (o := 0) (o' := o) h (by rw [rep_col n j hj]; omega); omega
    · have := id_lt (n := n) (o := o) (o' := 0) (show 2 * k < 14 * j + 13 by omega) (by rw [in_col n k hk]; omega)
      omega
  have hfin : ∀ c o, c < len n + 1 → o < colCount n c → base n c + o < finalId n := by
    intro c o hc ho; have := id_lt (n := n) (o' := 0) hc ho; simpa [finalId] using this
  have hlamp : ∀ c o, c < len n + 2 → o < colCount n c → base n c + o < lampId n := by
    intro c o hc ho; have := id_lt (n := n) (o' := 0) hc ho; simpa [lampId] using this
  refine ⟨⟨⟨?_, ?_⟩, ?_⟩, ?_⟩
  · apply TopoOK.range_map
    · intro i _; simp
    · intro i i' hi' hi; exact hlev i' i (by omega) hi (by omega)
    · intro i _ e he; simp [leverNode] at he
  · apply TopoOK.range_map
    · intro k hk hmem
      obtain ⟨k', hk', hid⟩ := (mem_ids_reverse_map _ _ _).mp hmem
      exact hlt k' k (List.mem_range.mp hk') hk hid
    · intro i i' hi' hi; exact htor i' i (by omega) hi (by omega)
    · intro k hk e he
      simp only [torchNode, List.mem_singleton] at he; subst he
      left; rw [mem_ids_reverse_map]; exact ⟨k, List.mem_range.mpr hk, rfl⟩
  · apply TopoOK.range_map
    · intro j hj hmem
      rcases List.mem_append.mp hmem with hmem | hmem
      · obtain ⟨k, hk, hid⟩ := (mem_ids_reverse_map _ _ _).mp hmem
        simp only [torchNode, torchId, repNode] at hid
        exact hrep j k 2 hj (List.mem_range.mp hk) (by omega) hid.symm
      · obtain ⟨k, hk, hid⟩ := (mem_ids_reverse_map _ _ _).mp hmem
        simp only [leverNode, leverId, repNode] at hid
        exact hrep j k 0 hj (List.mem_range.mp hk) (by omega) hid.symm
    · intro j j' hj' hj
      simp only [repNode, repId]
      have := id_lt (n := n) (o := 0) (o' := 0) (show 14 * j' + 13 < 14 * j + 13 by omega)
        (by rw [rep_col n j' (by omega)]; omega)
      omega
    · intro j hj e he
      simp only [repNode] at he
      rcases (segEdges_src n j (by omega) e he).2 with ⟨k, hk, _, hsk⟩ | ⟨hj0, hsk⟩
      · left; rw [List.mem_append, mem_ids_reverse_map]; exact Or.inl ⟨k, List.mem_range.mpr hk, hsk.symm⟩
      · right; exact ⟨j - 1, by omega, hsk⟩
  · have hrepf : ∀ j, j < reps n → repId n j < finalId n := fun j hj => by
      have := hfin (14 * j + 13) 0 (by unfold reps at hj; omega) (by rw [rep_col n j hj]; omega)
      unfold repId; omega
    have hrepl : ∀ j, j < reps n → repId n j < lampId n := fun j hj => by
      have := hlamp (14 * j + 13) 0 (by unfold reps at hj; omega) (by rw [rep_col n j hj]; omega)
      unfold repId; omega
    have hlevf : ∀ k o, k < n → o < 4 → base n (2 * k) + o < finalId n := fun k o hk ho =>
      hfin (2 * k) o (by unfold len; omega) (by rw [in_col n k hk]; omega)
    have hlevl : ∀ k o, k < n → o < 4 → base n (2 * k) + o < lampId n := fun k o hk ho =>
      hlamp (2 * k) o (by unfold len; omega) (by rw [in_col n k hk]; omega)
    have hfl : finalId n < lampId n := by
      have := hlamp (len n + 1) 0 (by omega) (by rw [final_col]; omega)
      simp only [Nat.add_zero] at this; unfold finalId; exact this
    -- the seen list: rep ids ++ torch ids ++ lever ids (each reversed)
    have hseen : ∀ i, i ∈ (ids ((List.range (reps n)).map (repNode n))).reverse ++
        ((ids ((List.range n).map (torchNode n))).reverse ++ (ids ((List.range n).map (leverNode n idx))).reverse) →
        (∃ j, j < reps n ∧ i = repId n j) ∨ (∃ k o, k < n ∧ o < 4 ∧ i = base n (2 * k) + o) := by
      intro i hi
      rcases List.mem_append.mp hi with hi | hi
      · obtain ⟨j, hj, rfl⟩ := (mem_ids_reverse_map _ _ _).mp hi
        exact Or.inl ⟨j, List.mem_range.mp hj, rfl⟩
      · rcases List.mem_append.mp hi with hi | hi
        · obtain ⟨k, hk, rfl⟩ := (mem_ids_reverse_map _ _ _).mp hi
          exact Or.inr ⟨k, 2, List.mem_range.mp hk, by omega, rfl⟩
        · obtain ⟨k, hk, rfl⟩ := (mem_ids_reverse_map _ _ _).mp hi
          exact Or.inr ⟨k, 0, List.mem_range.mp hk, by omega, rfl⟩
    refine ⟨?_, ?_, ?_, ?_, trivial⟩
    · intro hmem
      rcases hseen _ hmem with ⟨j, hj, hid⟩ | ⟨k, o, hk, ho, hid⟩
      · have := hrepf j hj; simp only [finalNode] at hid; omega
      · have := hlevf k o hk ho; simp only [finalNode] at hid; omega
    · intro e he
      simp only [finalNode] at he
      rcases (segEdges_src n (reps n) (Nat.le_refl _) e he).2 with ⟨k, hk, _, hsk⟩ | ⟨hj0, hsk⟩
      · rw [List.mem_append, List.mem_append]
        exact Or.inr (Or.inl ((mem_ids_reverse_map _ _ _).mpr ⟨k, List.mem_range.mpr hk, hsk.symm⟩))
      · rw [List.mem_append, mem_ids_reverse_map]
        exact Or.inl ⟨reps n - 1, List.mem_range.mpr (by omega), hsk.symm⟩
    · intro hmem
      rcases List.mem_cons.mp hmem with hid | hmem
      · simp only [lampNode, finalNode] at hid; omega
      · rcases hseen _ hmem with ⟨j, hj, hid⟩ | ⟨k, o, hk, ho, hid⟩
        · have := hrepl j hj; simp only [lampNode] at hid; omega
        · have := hlevl k o hk ho; simp only [lampNode] at hid; omega
    · intro e he
      simp only [lampNode, List.mem_singleton] at he; subst he
      exact List.mem_cons_self ..

theorem wf (n : Nat) (idx : Nat → Nat) (names : List String) (hp : IsPerm n idx)
    (hlen : names.length = n) : (layoutWith n idx names).wf = true := by
  simp only [Layout.wf, layoutWith, Bool.and_eq_true, List.all_eq_true, List.any_eq_true,
    List.mem_append, List.mem_map, List.mem_range, List.mem_cons, List.mem_nil_iff, or_false, beq_iff_eq]
  refine ⟨⟨?_, rfl⟩, ?_⟩
  · rintro m (((⟨k, hk, rfl⟩ | ⟨k, hk, rfl⟩) | ⟨j, hj, rfl⟩) | rfl | rfl)
    · simp [leverNode, hlen, hp.1 k hk]
    · rfl
    · simp only [repNode, List.all_eq_true, Bool.not_eq_true']
      exact segEdges_noSide n j
    · rfl
    · rfl
  · intro i hi
    exact ⟨lampNode n, Or.inr (Or.inr rfl), hi.symm, rfl⟩

/-- **AND-n, for every n.** -/
theorem implements (n : Nat) (idx : Nat → Nat) (names : List String) (hp : IsPerm n idx)
    (hlen : names.length = n) : Implements (layoutWith n idx names) (spec n names) := by
  refine ⟨rfl, rfl, wf n idx names hp hlen, topoSorted n idx names, ?_⟩
  intro x s h
  simp only [Layout.read, layoutWith, spec, List.map_cons, List.map_nil, List.cons.injEq, and_true]
  apply Bool.eq_iff_iff.mpr
  rw [bne_iff_ne, ne_eq, ← ne_eq, lamp_on h, allN_perm hp]

end AndBus

end Family
end Redstone
