/-
The n-bit ripple-carry adder of tools/gen_adder.py, for every n ≥ 1.

`Adder.layout n` is the graph `rsv graph` extracts from `gen_adder.py`'s `layout(n)` (wire nodes
dropped): column 0 holds the `cin` lever (graph id 0); tile i occupies the 88 graph ids
`1 + 88 i … 88 + 88 i` (wires included); its 18 non-wire nodes are the levers a<i>, b<i> and the
16 nodes of `tile` below, at local id `j` ↦ `1 + 88 i + j`. The only link into a tile from outside
is the carry: from the `cin` lever (tile 0) or from the carry repeater of tile i-1 (local 74),
two wire blocks further away (`delta`). The last tile's carry repeater also drives the `cout`
lamp (local 86, where the other tiles have a wire). tools/lean_family.py checks all of this node
for node against add4/add8/add12/add15 and against fresh gen_adder.py output for other n.

The proof:
  * **tile lemma** (`tile_local`): whenever the carry input is `0` or `15`, the tile's steady
    state shows `s = a ⊕ b ⊕ c` on its lamp and restores the carry-out repeater to exactly
    `15 · maj(a, b, c)`. Proved once per carry distance (`delta` = 0 or 2) by evaluating the tile
    in the kernel on its 8 input combinations (`decide`);
  * **relabelling** (`Family.Steady.relabel`): a steady state of the whole graph restricts to a
    steady state of every tile copy;
  * **induction over the tiles**: carry-out of tile i = ripple carry `c (i+1)`;
  * **arithmetic**: `Specs.adder` (the BitVec spec `{cout, s} = a + b + cin`) is bit-wise the
    ripple-carry sum (`adder_bits`, from `BitVec.getLsbD_add_add_bool` and `BitVec.carry_succ`).
Kernel-only: no `bv_decide`.
-/
import Redstone.FamilyBus

namespace Redstone
namespace Family
namespace Adder

/-! ### The arithmetic side -/

theorem word_getLsbD (x : Nat → Bool) (pos : List Nat) :
    ∀ (n i j : Nat), (Specs.word x pos j n).getLsbD i = (decide (i < n) && x (pos.getD (j + i) 0))
  | 0, i, j => by simp [Specs.word]
  | n + 1, i, j => by
    rw [Specs.word, BitVec.getLsbD_concat]
    split
    · next h => subst h; simp
    · next h =>
      rw [word_getLsbD x pos n (i - 1) (j + 1)]
      have : j + 1 + (i - 1) = j + i := by omega
      rw [this]
      congr 1
      simp only [decide_eq_decide]; omega

/-- Ripple carry: `c 0 = cin`, `c (i+1) = maj (a i) (b i) (c i)`. -/
def ripple (a b : Nat → Bool) (c : Bool) : Nat → Bool
  | 0 => c
  | i + 1 => Bool.atLeastTwo (a i) (b i) (ripple a b c i)

theorem ripple_congr {a b a' b' : Nat → Bool} (c : Bool) :
    ∀ i, (∀ j, j < i → a j = a' j ∧ b j = b' j) → ripple a b c i = ripple a' b' c i
  | 0, _ => rfl
  | i + 1, h => by
    simp only [ripple, (h i (by omega)).1, (h i (by omega)).2,
      ripple_congr c i (fun j hj => h j (by omega))]

theorem carry_eq_ripple (x : Nat → Bool) (aPos bPos : List Nat) (n : Nat) (c : Bool) :
    ∀ i, i ≤ n → BitVec.carry i ((Specs.word x aPos 0 n).zeroExtend (n + 1))
      ((Specs.word x bPos 0 n).zeroExtend (n + 1)) c =
      ripple (fun i => x (aPos.getD i 0)) (fun i => x (bPos.getD i 0)) c i
  | 0, _ => by simp [ripple, BitVec.carry_zero]
  | i + 1, hi => by
    rw [BitVec.carry_succ, carry_eq_ripple x aPos bPos n c i (by omega), ripple]
    simp only [BitVec.zeroExtend, BitVec.getLsbD_setWidth, word_getLsbD]
    have h1 : decide (i < n + 1) = true := by simp; omega
    have h2 : decide (i < n) = true := by simp; omega
    simp [h1, h2]

/-- `{cout, s} = a + b + cin`, bit by bit: sum bit `i < n` is `a i ⊕ b i ⊕ c i`, bit `n` is `c n`. -/
theorem adder_bits (x : Nat → Bool) (aPos bPos : List Nat) (cinPos n : Nat) (outBits : List Nat)
    (hout : ∀ i ∈ outBits, i ≤ n) :
    Specs.adder n aPos bPos cinPos outBits x = outBits.map (fun i =>
      if i < n then (x (aPos.getD i 0) ^^ (x (bPos.getD i 0) ^^
        ripple (fun i => x (aPos.getD i 0)) (fun i => x (bPos.getD i 0)) (x cinPos) i))
      else ripple (fun i => x (aPos.getD i 0)) (fun i => x (bPos.getD i 0)) (x cinPos) n) := by
  unfold Specs.adder
  simp only
  apply List.map_congr_left
  intro i hi
  have hin := hout i hi
  rw [BitVec.zeroExtend, BitVec.getLsbD_add_add_bool (by omega), carry_eq_ripple x aPos bPos n _ i hin]
  simp only [BitVec.getLsbD_setWidth, word_getLsbD]
  split
  · next h =>
    have h1 : decide (i < n + 1) = true := by simp; omega
    simp [h1, h]
  · next h =>
    have : i = n := by omega
    subst this
    simp

/-! ### One tile -/

/-- graph ids per tile (wire nodes included) -/
def K : Nat := 88
/-- local id standing for the carry source (outside the tile's 0 … 87) -/
def cIn : Nat := 88
def aLoc : Nat := 47
def bLoc : Nat := 29
def sLoc : Nat := 26
def coLoc : Nat := 74
def coutLoc : Nat := 86

/-- The 16 non-lever nodes of a full-adder tile, local ids, in topological order; `δ` is the
extra distance of the carry links (2 when the carry comes from the previous tile's repeater).
x = a XOR b: C1 = a - b (48), C2 = b - a (15), X refreshed by repeater 32;
s = x XOR c: C4 = c - x (20), C3 = x - c (34), lamp 26;
cout = x ? c : a: C6 = c - NOT x (58, torch 56), C5 = a - x (70), carry repeater 74. -/
def tile (δ : Nat) : List Node := [
  { id := 39, kind := .repeater, inputs := [⟨bLoc, 0, false⟩], fdiode := true },
  { id := 48, kind := .comparator .subtract, inputs := [⟨39, 0, true⟩, ⟨aLoc, 0, false⟩] },
  { id := 8, kind := .repeater, inputs := [⟨aLoc, 10, false⟩], fdiode := true },
  { id := 15, kind := .comparator .subtract, inputs := [⟨8, 0, true⟩, ⟨bLoc, 1, false⟩] },
  { id := 32, kind := .repeater, inputs := [⟨48, 3, false⟩, ⟨15, 3, false⟩] },
  { id := 19, kind := .repeater, inputs := [⟨32, 2, false⟩], fdiode := true },
  { id := 35, kind := .repeater, inputs := [⟨cIn, BitVec.ofNat 4 (7 + δ), false⟩], fdiode := true },
  { id := 20, kind := .comparator .subtract, inputs := [⟨19, 0, true⟩, ⟨cIn, BitVec.ofNat 4 (6 + δ), false⟩] },
  { id := 34, kind := .comparator .subtract, inputs := [⟨35, 0, true⟩, ⟨32, 3, false⟩] },
  { id := 26, kind := .lamp, inputs := [⟨34, 0, false⟩, ⟨20, 0, false⟩] },
  { id := 56, kind := .torch, inputs := [⟨32, 4, false⟩] },
  { id := 58, kind := .comparator .subtract, inputs := [⟨56, 0, true⟩, ⟨cIn, BitVec.ofNat 4 (8 + δ), false⟩] },
  { id := 69, kind := .repeater, inputs := [⟨32, 8, false⟩], fdiode := true },
  { id := 78, kind := .repeater, inputs := [⟨aLoc, 6, false⟩] },
  { id := 70, kind := .comparator .subtract, inputs := [⟨69, 0, true⟩, ⟨78, 7, false⟩] },
  { id := 74, kind := .repeater, inputs := [⟨70, 3, false⟩, ⟨58, 3, false⟩] } ]

/-- the tile with its three inputs as levers 0 (a), 1 (b), 2 (carry in) -/
def tileSys (δ : Nat) : List Node :=
  [{ id := aLoc, kind := .lever 0, inputs := [] }, { id := bLoc, kind := .lever 1, inputs := [] },
    { id := cIn, kind := .lever 2, inputs := [] }] ++ tile δ

def vec (a b c : Bool) : Inputs := fun k => if k = 0 then a else if k = 1 then b else if k = 2 then c else false

def bool (b : Bool) : Sig := if b then 15 else 0

theorem tileSys_sorted (δ : Nat) (hδ : δ = 0 ∨ δ = 2) : TopoSorted (tileSys δ) := by
  rcases hδ with rfl | rfl
  · exact topoCheck_sound (by decide)
  · exact topoCheck_sound (by decide)

/-- The tile evaluated on its 8 input combinations (kernel evaluation). -/
theorem tile_table0 : ∀ a b c : Bool,
    (topoEval (vec a b c) (tileSys 0) sLoc != 0) = (a ^^ (b ^^ c)) ∧
      topoEval (vec a b c) (tileSys 0) coLoc = bool (Bool.atLeastTwo a b c) := by decide

theorem tile_table2 : ∀ a b c : Bool,
    (topoEval (vec a b c) (tileSys 2) sLoc != 0) = (a ^^ (b ^^ c)) ∧
      topoEval (vec a b c) (tileSys 2) coLoc = bool (Bool.atLeastTwo a b c) := by decide

theorem step_nolever (x y : Inputs) (t : State) (m : Node) (h : ∀ k, m.kind ≠ .lever k) :
    step x t m = step y t m := by
  unfold step
  split
  · next k hk => exact absurd hk (h k)
  · rfl

theorem tile_nolever (δ : Nat) : ∀ m ∈ tile δ, ∀ k, m.kind ≠ .lever k := by
  intro m hm k
  simp only [tile, List.mem_cons, List.mem_nil_iff, or_false] at hm
  rcases hm with rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl <;>
    simp

/-- **Tile lemma.** A steady state of a tile whose inputs are Boolean (0 or 15) lights the sum
lamp iff `a ⊕ b ⊕ c`, and its carry repeater holds exactly `15 · maj(a, b, c)`. -/
theorem tile_local (δ : Nat) (hδ : δ = 0 ∨ δ = 2) (x : Inputs) (t : State) (a b c : Bool)
    (ht : Steady x (tile δ) t) (ha : t aLoc = bool a) (hb : t bLoc = bool b) (hc : t cIn = bool c) :
    (t sLoc != 0) = (a ^^ (b ^^ c)) ∧ t coLoc = bool (Bool.atLeastTwo a b c) := by
  have hs : Steady (vec a b c) (tileSys δ) t := by
    intro m hm
    simp only [tileSys, List.cons_append, List.mem_cons, List.nil_append] at hm
    rcases hm with rfl | rfl | rfl | hm
    · exact ha
    · exact hb
    · exact hc
    · rw [step_nolever (vec a b c) x t m (tile_nolever δ m hm)]; exact ht m hm
  have e := (steady_iff_topoEval (tileSys_sorted δ hδ) t).mp hs
  have h26 : t sLoc = topoEval (vec a b c) (tileSys δ) sLoc := e _ (by rcases hδ with rfl | rfl <;> decide)
  have h74 : t coLoc = topoEval (vec a b c) (tileSys δ) coLoc := e _ (by rcases hδ with rfl | rfl <;> decide)
  rw [h26, h74]
  rcases hδ with rfl | rfl
  · exact tile_table0 a b c
  · exact tile_table2 a b c

/-! ### The n-tile adder -/

def carrySrc (i : Nat) : Nat := if i = 0 then 0 else 1 + K * (i - 1) + coLoc
def delta (i : Nat) : Nat := if i = 0 then 0 else 2
/-- local id `j` of tile `i` ↦ graph id; the carry input ↦ the carry source -/
def f (i j : Nat) : Nat := if j = cIn then carrySrc i else 1 + K * i + j
def sumId (i : Nat) : Nat := 1 + K * i + sLoc
def coId (i : Nat) : Nat := 1 + K * i + coLoc
def coutId (n : Nat) : Nat := 1 + K * (n - 1) + coutLoc

def aLever (aIdx : Nat → Nat) (i : Nat) : Node := { id := 1 + K * i + aLoc, kind := .lever (aIdx i), inputs := [] }
def bLever (bIdx : Nat → Nat) (i : Nat) : Node := { id := 1 + K * i + bLoc, kind := .lever (bIdx i), inputs := [] }
def tileNodes (aIdx bIdx : Nat → Nat) (i : Nat) : List Node :=
  aLever aIdx i :: bLever bIdx i :: (tile (delta i)).map (Node.relabel (f i))
def cinNode (cinIdx : Nat) : Node := { id := 0, kind := .lever cinIdx, inputs := [] }
def coutNode (n : Nat) : Node := { id := coutId n, kind := .lamp, inputs := [⟨coId (n - 1), 0, false⟩] }

/-- The n-bit adder; `a<i>` reads input bit `aIdx i`, `b<i>` bit `bIdx i`, `cin` bit `cinIdx`;
the outputs are `cout` and then the sum bits in the order `sumOrder`. -/
def layoutWith (n : Nat) (aIdx bIdx : Nat → Nat) (cinIdx : Nat) (sumOrder : List Nat)
    (inputs outputs : List String) : Layout where
  nodes := cinNode cinIdx :: (List.range n).flatMap (tileNodes aIdx bIdx) ++ [coutNode n]
  inputs := inputs
  outputs := outputs
  outIds := coutId n :: sumOrder.map sumId

/-- `gen_adder.py`'s n-bit adder, ports numbered as `rsv graph` does (inputs `a*`, `b*`, `cin`
and outputs `cout`, `s*`, each sorted as strings). -/
def layout (n : Nat) : Layout :=
  layoutWith n (portIdx n) (fun i => n + portIdx n i) (2 * n) (portOrder n)
    (portNames "a" n ++ portNames "b" n ++ ["cin"]) ("cout" :: portNames "s" n)

/-- `{cout, s} = a + b + cin` (`Specs.adder`, the form of the hand-written add4 … add15 specs). -/
def spec (n : Nat) (aIdx bIdx : Nat → Nat) (cinIdx : Nat) (sumOrder : List Nat)
    (inputs outputs : List String) : Spec where
  name := "add" ++ toString n
  inputs := inputs
  outputs := outputs
  eval := Specs.adder n ((List.range n).map aIdx) ((List.range n).map bIdx) cinIdx (n :: sumOrder)

section
variable {n : Nat} {aIdx bIdx : Nat → Nat} {cinIdx : Nat} {sumOrder : List Nat}
  {inputs outputs : List String} {x : Inputs} {s : State}

theorem mem_tile_nodes {i : Nat} (hi : i < n) {m : Node} (hm : m ∈ tileNodes aIdx bIdx i) :
    m ∈ (layoutWith n aIdx bIdx cinIdx sumOrder inputs outputs).nodes := by
  simp only [layoutWith, List.cons_append, List.mem_cons, List.mem_append, List.mem_flatMap, List.mem_range]
  exact Or.inr (Or.inl ⟨i, hi, hm⟩)

theorem tile_steady (h : Steady x (layoutWith n aIdx bIdx cinIdx sumOrder inputs outputs).nodes s)
    {i : Nat} (hi : i < n) : Steady x (tile (delta i)) (fun j => s (f i j)) :=
  Steady.relabel h (f i) (fun m hm => mem_tile_nodes hi (List.mem_cons_of_mem _ (List.mem_cons_of_mem _
    (List.mem_map.mpr ⟨m, hm, rfl⟩))))

/-- Induction over the tiles: the carry repeater of tile `i` holds `15 · c (i+1)` and the sum
lamp of tile `i` shows `a i ⊕ b i ⊕ c i`. -/
theorem tiles_val (h : Steady x (layoutWith n aIdx bIdx cinIdx sumOrder inputs outputs).nodes s) :
    ∀ i, i < n →
      s (coId i) = bool (ripple (fun j => x (aIdx j)) (fun j => x (bIdx j)) (x cinIdx) (i + 1)) ∧
      (s (sumId i) != 0) = (x (aIdx i) ^^ (x (bIdx i) ^^
        ripple (fun j => x (aIdx j)) (fun j => x (bIdx j)) (x cinIdx) i)) := by
  intro i hi
  have hcarry : s (carrySrc i) = bool (ripple (fun j => x (aIdx j)) (fun j => x (bIdx j)) (x cinIdx) i) := by
    cases i with
    | zero =>
      have := h _ (show cinNode cinIdx ∈ _ by simp [layoutWith])
      simp only [cinNode, step] at this
      simp only [carrySrc, if_true, ripple]
      rw [this]; rfl
    | succ i =>
      have := (tiles_val h i (by omega)).1
      simpa [carrySrc, coId] using this
  have ha : s (f i aLoc) = bool (x (aIdx i)) :=
    h _ (mem_tile_nodes hi (List.mem_cons_self ..))
  have hb : s (f i bLoc) = bool (x (bIdx i)) :=
    h _ (mem_tile_nodes hi (List.mem_cons_of_mem _ (List.mem_cons_self ..)))
  have hc : s (f i cIn) = bool (ripple (fun j => x (aIdx j)) (fun j => x (bIdx j)) (x cinIdx) i) := by
    simpa [f] using hcarry
  have hδ : delta i = 0 ∨ delta i = 2 := by unfold delta; split <;> simp
  have := tile_local (delta i) hδ x (fun j => s (f i j)) _ _ _ (tile_steady h hi) ha hb hc
  exact ⟨by simpa [f, coId, cIn, coLoc, ripple] using this.2, by simpa [f, sumId, cIn, sLoc] using this.1⟩
termination_by i => i
decreasing_by omega

theorem cout_val (hn : 1 ≤ n) (h : Steady x (layoutWith n aIdx bIdx cinIdx sumOrder inputs outputs).nodes s) :
    (s (coutId n) != 0) = ripple (fun j => x (aIdx j)) (fun j => x (bIdx j)) (x cinIdx) n := by
  have hl := h _ (show coutNode n ∈ _ by simp [layoutWith])
  simp only [coutNode, step_lamp, maxOf, List.foldl_nil, deliver, sat] at hl
  have hco := (tiles_val h (n - 1) (by omega)).1
  have : n - 1 + 1 = n := by omega
  rw [this] at hco
  rw [hl, hco]
  cases ripple (fun j => x (aIdx j)) (fun j => x (bIdx j)) (x cinIdx) n <;> decide

theorem read_eq (hn : 1 ≤ n) (hsum : ∀ i ∈ sumOrder, i < n)
    (h : Steady x (layoutWith n aIdx bIdx cinIdx sumOrder inputs outputs).nodes s) :
    (layoutWith n aIdx bIdx cinIdx sumOrder inputs outputs).read s =
      (spec n aIdx bIdx cinIdx sumOrder inputs outputs).eval x := by
  simp only [Layout.read, layoutWith, spec, List.map_cons]
  rw [adder_bits x _ _ cinIdx n (n :: sumOrder) (by
    intro i hi; simp only [List.mem_cons] at hi; rcases hi with rfl | hi
    · exact Nat.le_refl _
    · exact Nat.le_of_lt (hsum i hi))]
  have hget : ∀ (g : Nat → Nat) (i : Nat), i < n → ((List.range n).map g).getD i 0 = g i := by
    intro g i hi; simp [List.getD_eq_getElem?_getD, hi]
  have hrip : ∀ i, i ≤ n →
      ripple (fun i => x (((List.range n).map aIdx).getD i 0)) (fun i => x (((List.range n).map bIdx).getD i 0))
        (x cinIdx) i = ripple (fun j => x (aIdx j)) (fun j => x (bIdx j)) (x cinIdx) i :=
    fun i hi => ripple_congr _ i (fun j hj => ⟨by rw [hget aIdx j (by omega)], by rw [hget bIdx j (by omega)]⟩)
  simp only [List.map_cons, List.map_map, List.cons.injEq]
  refine ⟨?_, ?_⟩
  · rw [if_neg (Nat.lt_irrefl n), hrip n (Nat.le_refl _), cout_val hn h]
  · apply List.map_congr_left
    intro i hi
    have hin := hsum i hi
    simp only [Function.comp, if_pos hin, hget aIdx i hin, hget bIdx i hin, hrip i (Nat.le_of_lt hin)]
    exact (tiles_val h i hin).2

end

/-! ### Ids, order and well-formedness, for every n ≥ 1 -/

theorem tile_ids (δ : Nat) : ids (tile δ) = [39, 48, 8, 15, 32, 19, 35, 20, 34, 26, 56, 58, 69, 78, 70, 74] := rfl

theorem tile_id_facts (δ : Nat) : ∀ j ∈ ids (tile δ), j < cIn ∧ j ≠ aLoc ∧ j ≠ bLoc ∧ j ≠ coutLoc := by
  rw [tile_ids]; decide

theorem tile_topo (δ : Nat) (hδ : δ = 0 ∨ δ = 2) : TopoOK [aLoc, bLoc, cIn] (tile δ) := by
  rcases hδ with rfl | rfl
  · exact TopoOK_of_topoCheck _ _ (by decide)
  · exact TopoOK_of_topoCheck _ _ (by decide)

theorem delta_cases (i : Nat) : delta i = 0 ∨ delta i = 2 := by unfold delta; split <;> simp

theorem f_loc (i j : Nat) (hj : j ≠ cIn) : f i j = 1 + K * i + j := by unfold f; simp [hj]

theorem carrySrc_lt (i : Nat) : carrySrc i < 1 + K * i := by
  unfold carrySrc K coLoc; split
  · omega
  · have : 88 * (i - 1) + 88 = 88 * i := by
      cases i with
      | zero => omega
      | succ i => simp [Nat.mul_succ]
    omega

/-- Every node of tile `i` has id `1 + 88 i + j` with `j` its local id (a lever or a tile node). -/
theorem tileNodes_id {aIdx bIdx : Nat → Nat} {i : Nat} {m : Node} (hm : m ∈ tileNodes aIdx bIdx i) :
    ∃ j, (j = aLoc ∨ j = bLoc ∨ j ∈ ids (tile (delta i))) ∧ m.id = 1 + K * i + j := by
  simp only [tileNodes, List.mem_cons, List.mem_map] at hm
  rcases hm with rfl | rfl | ⟨m0, hm0, rfl⟩
  · exact ⟨aLoc, Or.inl rfl, rfl⟩
  · exact ⟨bLoc, Or.inr (Or.inl rfl), rfl⟩
  · have hj := (tile_id_facts (delta i) m0.id (mem_ids_of_mem hm0)).1
    exact ⟨m0.id, Or.inr (Or.inr (mem_ids_of_mem hm0)), f_loc i m0.id (Nat.ne_of_lt hj)⟩

theorem local_facts {δ j : Nat} (h : j = aLoc ∨ j = bLoc ∨ j ∈ ids (tile δ)) : j < cIn ∧ j ≠ coutLoc := by
  rcases h with rfl | rfl | h
  · decide
  · decide
  · exact ⟨(tile_id_facts δ j h).1, (tile_id_facts δ j h).2.2.2⟩

theorem mem_seen {aIdx bIdx : Nat → Nat} {i j : Nat}
    (h : j ∈ (ids ((List.range i).flatMap (tileNodes aIdx bIdx))).reverse ++ [0]) :
    j = 0 ∨ ∃ i', i' < i ∧ ∃ m ∈ tileNodes aIdx bIdx i', m.id = j := by
  simp only [List.mem_append, List.mem_reverse, ids, List.mem_map, List.mem_flatMap, List.mem_range,
    List.mem_singleton] at h
  rcases h with ⟨m, ⟨i', hi', hm⟩, rfl⟩ | h
  · exact Or.inr ⟨i', hi', m, hm, rfl⟩
  · exact Or.inl h

theorem seen_lt {aIdx bIdx : Nat → Nat} {i j : Nat}
    (h : j ∈ (ids ((List.range i).flatMap (tileNodes aIdx bIdx))).reverse ++ [0]) : j < 1 + K * i := by
  rcases mem_seen h with rfl | ⟨i', hi', m, hm, rfl⟩
  · omega
  · obtain ⟨jl, hjl, hid⟩ := tileNodes_id hm
    have := (local_facts hjl).1
    unfold K cIn at *
    have : 88 * i' + 88 ≤ 88 * i := by
      have := Nat.mul_le_mul_left 88 (show i' + 1 ≤ i by omega); simpa [Nat.mul_succ] using this
    omega

theorem co_mem {aIdx bIdx : Nat → Nat} {i : Nat} :
    coId i ∈ ids (tileNodes aIdx bIdx i) := by
  have : Node.relabel (f i) { id := 74, kind := .repeater, inputs := [⟨70, 3, false⟩, ⟨58, 3, false⟩] } ∈
      tileNodes aIdx bIdx i := by
    simp only [tileNodes, List.mem_cons, List.mem_map]
    refine Or.inr (Or.inr ⟨_, ?_, rfl⟩)
    rcases delta_cases i with h | h <;> rw [h] <;> simp [tile]
  have h2 := mem_ids_of_mem this
  simpa [Node.relabel, f_loc i 74 (by decide), coId, coLoc] using h2

theorem topoSorted (n : Nat) (hn : 1 ≤ n) (aIdx bIdx : Nat → Nat) (cinIdx : Nat) (sumOrder : List Nat)
    (inputs outputs : List String) :
    TopoSorted (layoutWith n aIdx bIdx cinIdx sumOrder inputs outputs).nodes := by
  apply TopoSorted.of_TopoOK
  simp only [layoutWith, List.cons_append]
  refine ⟨by simp, by simp [cinNode], ?_⟩
  rw [TopoOK.append]
  refine ⟨TopoOK.range_flatMap _ n [0] (fun i hi => ?_), ?_⟩
  · -- tile i: the two levers, then the relabelled tile
    have hS := @seen_lt aIdx bIdx i
    refine ⟨fun h => by have := hS h; dsimp only [aLever, aLoc] at this; omega, by simp [aLever],
      fun h => ?_, by simp [bLever], ?_⟩
    · rcases List.mem_cons.mp h with h | h
      · simp [aLever, bLever, aLoc, bLoc] at h
      · have := hS h; dsimp only [bLever, bLoc] at this; omega
    · apply TopoOK.relabel (f i) (tile (delta i)) [aLoc, bLoc, cIn] _ (tile_topo _ (delta_cases i))
      · intro a ha b hb hab
        have hloc : ∀ c, c ∈ [aLoc, bLoc, cIn] ++ ids (tile (delta i)) → c = cIn ∨ c < cIn := by
          intro c hc
          rcases List.mem_append.mp hc with hc | hc
          · simp only [List.mem_cons, List.mem_nil_iff, or_false] at hc
            rcases hc with rfl | rfl | rfl <;> decide
          · exact Or.inr (tile_id_facts _ c hc).1
        have hcs := carrySrc_lt i
        rcases hloc a ha with rfl | ha' <;> rcases hloc b hb with rfl | hb'
        · rfl
        · rw [f_loc i b (Nat.ne_of_lt hb')] at hab; unfold f at hab; simp at hab; omega
        · rw [f_loc i a (Nat.ne_of_lt ha')] at hab; unfold f at hab; simp at hab; omega
        · rw [f_loc i a (Nat.ne_of_lt ha'), f_loc i b (Nat.ne_of_lt hb')] at hab; omega
      · intro j hj
        simp only [List.mem_cons, List.mem_nil_iff, or_false] at hj
        rcases hj with rfl | rfl | rfl
        · exact List.mem_cons_of_mem _ (List.mem_cons_self ..)
        · exact List.mem_cons_self ..
        · apply List.mem_cons_of_mem _ (List.mem_cons_of_mem _ _)
          unfold f; simp only [if_true]
          cases i with
          | zero => simp [carrySrc]
          | succ i =>
            simp only [carrySrc, Nat.add_one_ne_zero, if_false, Nat.add_sub_cancel]
            apply List.mem_append_left
            rw [List.mem_reverse, List.range_succ, List.flatMap_append, ids_append]
            apply List.mem_append_right
            simpa [coId] using (co_mem (aIdx := aIdx) (bIdx := bIdx) (i := i))
      · intro m hm h
        have hj := tile_id_facts _ m.id (mem_ids_of_mem hm)
        rw [f_loc i m.id (Nat.ne_of_lt hj.1)] at h
        rcases List.mem_cons.mp h with h | h
        · simp only [bLever] at h; omega
        · rcases List.mem_cons.mp h with h | h
          · simp only [aLever] at h; omega
          · have := hS h; omega
  · -- the cout lamp
    rw [TopoOK.singleton]
    constructor
    · intro h
      rcases mem_seen h with h | ⟨i', hi', m, hm, hid⟩
      · simp [coutNode, coutId] at h
      · obtain ⟨jl, hjl, hid'⟩ := tileNodes_id hm
        have hf := local_facts hjl
        simp only [coutNode, coutId] at hid
        rw [hid'] at hid
        unfold K cIn coutLoc at *
        rcases Nat.lt_or_ge i' (n - 1) with hlt | hge
        · have : 88 * i' + 88 ≤ 88 * (n - 1) := by
            have := Nat.mul_le_mul_left 88 (show i' + 1 ≤ n - 1 by omega); simpa [Nat.mul_succ] using this
          omega
        · have : i' = n - 1 := by omega
          subst this; omega
    · intro e he
      simp only [coutNode, List.mem_singleton] at he; subst he
      apply List.mem_append_left
      rw [List.mem_reverse]
      have : n = (n - 1) + 1 := by omega
      rw [this, List.range_succ, List.flatMap_append, ids_append]
      apply List.mem_append_right
      simpa using (co_mem (aIdx := aIdx) (bIdx := bIdx) (i := n - 1))

theorem wf (n : Nat) (_hn : 1 ≤ n) (aIdx bIdx : Nat → Nat) (cinIdx : Nat) (sumOrder : List Nat)
    (inputs outputs : List String) (ha : ∀ i, i < n → aIdx i < inputs.length)
    (hb : ∀ i, i < n → bIdx i < inputs.length) (hc : cinIdx < inputs.length)
    (hsum : ∀ i ∈ sumOrder, i < n) (hout : outputs.length = sumOrder.length + 1) :
    (layoutWith n aIdx bIdx cinIdx sumOrder inputs outputs).wf = true := by
  simp only [Layout.wf, layoutWith, Bool.and_eq_true, List.all_eq_true, List.any_eq_true, beq_iff_eq]
  refine ⟨⟨?_, ?_⟩, ?_⟩
  · intro m hm
    simp only [List.cons_append, List.mem_cons, List.mem_append, List.mem_flatMap, List.mem_range,
      List.mem_nil_iff, or_false] at hm
    rcases hm with rfl | ⟨i, hi, hm⟩ | rfl
    · simp [cinNode, hc]
    · simp only [tileNodes, List.mem_cons, List.mem_map] at hm
      rcases hm with rfl | rfl | ⟨m0, hm0, rfl⟩
      · simp [aLever, ha i hi]
      · simp [bLever, hb i hi]
      · -- tile nodes: no lever; repeaters have no side links
        have : ∀ δ, ∀ m0 ∈ tile δ, (match m0.kind with
            | .lever _ => false | .repeater => m0.inputs.all (fun e => !e.side) | _ => true) = true := by
          intro δ m0 hm0
          simp only [tile, List.mem_cons, List.mem_nil_iff, or_false] at hm0
          rcases hm0 with rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl <;>
            rfl
        have h0 := this _ m0 hm0
        simp only [Node.relabel]
        revert h0
        cases m0.kind <;> simp [Edge.relabel]
    · rfl
  · simp [hout]
  · intro i hi
    simp only [List.mem_cons, List.mem_map] at hi
    rcases hi with rfl | ⟨k, hk, rfl⟩
    · exact ⟨coutNode n, by simp, rfl, rfl⟩
    · refine ⟨Node.relabel (f k) { id := 26, kind := .lamp, inputs := [⟨34, 0, false⟩, ⟨20, 0, false⟩] }, ?_, ?_, rfl⟩
      · simp only [List.cons_append, List.mem_cons, List.mem_append, List.mem_flatMap, List.mem_range]
        refine Or.inr (Or.inl ⟨k, hsum k hk, ?_⟩)
        simp only [tileNodes, List.mem_cons, List.mem_map]
        refine Or.inr (Or.inr ⟨_, ?_, rfl⟩)
        rcases delta_cases k with h | h <;> rw [h] <;> simp [tile]
      · simp [Node.relabel, f_loc k 26 (by decide), sumId, sLoc]

/-- **n-bit ripple-carry adder, for every n ≥ 1.** For any numbering of the ports (levers
`a<i>` ↦ `aIdx i`, `b<i>` ↦ `bIdx i`, `cin` ↦ `cinIdx`, sum lamps in the order `sumOrder`),
the tiled layout implements `{cout, s} = a + b + cin`. -/
theorem implements (n : Nat) (hn : 1 ≤ n) (aIdx bIdx : Nat → Nat) (cinIdx : Nat) (sumOrder : List Nat)
    (inputs outputs : List String) (ha : ∀ i, i < n → aIdx i < inputs.length)
    (hb : ∀ i, i < n → bIdx i < inputs.length) (hc : cinIdx < inputs.length)
    (hsum : ∀ i ∈ sumOrder, i < n) (hout : outputs.length = sumOrder.length + 1) :
    Implements (layoutWith n aIdx bIdx cinIdx sumOrder inputs outputs)
      (spec n aIdx bIdx cinIdx sumOrder inputs outputs) :=
  ⟨rfl, rfl, wf n hn aIdx bIdx cinIdx sumOrder inputs outputs ha hb hc hsum hout,
    topoSorted n hn aIdx bIdx cinIdx sumOrder inputs outputs,
    fun _ _ h => read_eq hn hsum h⟩

/-- The instance with `rsv graph`'s port numbering. -/
theorem implements_layout (n : Nat) (hn : 1 ≤ n) :
    Implements (layout n) (spec n (portIdx n) (fun i => n + portIdx n i) (2 * n) (portOrder n)
      (portNames "a" n ++ portNames "b" n ++ ["cin"]) ("cout" :: portNames "s" n)) := by
  have hp := portIdx_perm n
  have hlen := portNames_length
  apply implements n hn
  · intro i hi; simp [hlen]; have := hp.1 i hi; omega
  · intro i hi; simp [hlen]; have := hp.1 i hi; omega
  · simp [hlen]; omega
  · intro i hi; exact ((portOrder_spec n).1 i).mp hi
  · simp [hlen, (portOrder_spec n).2.1]

/-- `Adder.spec` with a port numbering equal to that of a hand-written `Specs.Arith` adder spec
is that spec. -/
theorem spec_eq_arith (A : Specs.Arith) (hop : A.op = .add) (n : Nat) (aIdx bIdx : Nat → Nat) (cinIdx : Nat)
    (sumOrder : List Nat) (inputs outputs : List String) (hn : A.n = n)
    (ha : (List.range n).map aIdx = A.aPos) (hb : (List.range n).map bIdx = A.bPos) (hc : cinIdx = A.cinPos)
    (ho : n :: sumOrder = A.outBits) :
    ∀ x, (spec n aIdx bIdx cinIdx sumOrder inputs outputs).eval x = A.toSpec.eval x := by
  intro x
  simp only [spec, Specs.Arith.toSpec, Specs.Arith.eval, hop, ha, hb, hc, ho, hn]

theorem spec_eq_add4 : ∀ x, (spec 4 (portIdx 4) (fun i => 4 + portIdx 4 i) (2 * 4) (portOrder 4)
    (portNames "a" 4 ++ portNames "b" 4 ++ ["cin"]) ("cout" :: portNames "s" 4)).eval x = Specs.add4.eval x :=
  spec_eq_arith _ rfl _ _ _ _ _ _ _ rfl (by decide) (by decide) rfl (by decide)
theorem spec_eq_add8 : ∀ x, (spec 8 (portIdx 8) (fun i => 8 + portIdx 8 i) (2 * 8) (portOrder 8)
    (portNames "a" 8 ++ portNames "b" 8 ++ ["cin"]) ("cout" :: portNames "s" 8)).eval x = Specs.add8.eval x :=
  spec_eq_arith _ rfl _ _ _ _ _ _ _ rfl (by decide) (by decide) rfl (by decide)
theorem spec_eq_add12 : ∀ x, (spec 12 (portIdx 12) (fun i => 12 + portIdx 12 i) (2 * 12) (portOrder 12)
    (portNames "a" 12 ++ portNames "b" 12 ++ ["cin"]) ("cout" :: portNames "s" 12)).eval x = Specs.add12.eval x :=
  spec_eq_arith _ rfl _ _ _ _ _ _ _ rfl (by decide) (by decide) rfl (by decide)
theorem spec_eq_add15 : ∀ x, (spec 15 (portIdx 15) (fun i => 15 + portIdx 15 i) (2 * 15) (portOrder 15)
    (portNames "a" 15 ++ portNames "b" 15 ++ ["cin"]) ("cout" :: portNames "s" 15)).eval x = Specs.add15.eval x :=
  spec_eq_arith _ rfl _ _ _ _ _ _ _ rfl (by decide) (by decide) rfl (by decide)

end Adder
end Family
end Redstone
