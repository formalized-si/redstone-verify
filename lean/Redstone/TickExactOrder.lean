/-
G3: when does the order of forward links matter?

Redpiler picks the order of a node's consumer *types* at random (`rpTables`), so a statement
"for every order redpiler can pick" quantifies over up to thousands of tables. Most of these
orders cannot make a difference: updating a consumer touches only that consumer's own state and
appends it to one FIFO of the queue (`slots`: torch (1 rt, Normal), comparator (1 rt, High or
Normal), repeater (its delay; Highest, or Higher/High), lamp (2 rt, Normal)). Two link steps
whose consumers are different nodes with disjoint slot sets commute (`linkStep_comm`).

`canonX` sorts every forward list by a bubble sort that only swaps such commuting neighbours,
so it changes no run: `setNode (canonX L) = setNode L`, hence `tick`, `setLevers`, `ticks` and
everything built on them are equal (`ticks_canonX`, `Seq.implements_canonX_iff`). Tables with
the same `canonX` behave identically; a per-layout theorem over all of `rpTables` then needs
one check per distinct canonical table (for seq/counter2.rsl: 18 432 tables, 8 distinct).
-/
import Redstone.TickExact
import Redstone.Seq

-- the case proofs share one simp set across branches
set_option linter.unusedSimpArgs false

namespace Redstone.Exact
open Redstone

/-! ### `modAt` -/

theorem modAt_comm {α : Type} (f g : α → α) :
    ∀ (l : List α) {i j : Nat}, i ≠ j → modAt f (modAt g l j) i = modAt g (modAt f l i) j
  | [], _, _, _ => rfl
  | a :: l, 0, 0, h => absurd rfl h
  | a :: l, 0, j + 1, _ => rfl
  | a :: l, i + 1, 0, _ => rfl
  | a :: l, i + 1, j + 1, h => by
    simp only [modAt]
    rw [modAt_comm f g l (fun e => h (by rw [e]))]

theorem modAt_modAt {α : Type} (f g : α → α) :
    ∀ (l : List α) (i : Nat), modAt f (modAt g l i) i = modAt (f ∘ g) l i
  | [], _ => rfl
  | a :: l, 0 => rfl
  | a :: l, i + 1 => by simp only [modAt]; rw [modAt_modAt f g l i]

theorem getD_modAt_ne {α : Type} (f : α → α) (d : α) :
    ∀ (l : List α) {i j : Nat}, i ≠ j → (modAt f l i).getD j d = l.getD j d
  | [], _, _, _ => rfl
  | a :: l, 0, 0, h => absurd rfl h
  | a :: l, 0, j + 1, _ => rfl
  | a :: l, i + 1, 0, _ => rfl
  | a :: l, i + 1, j + 1, h => by
    simp only [modAt, List.getD_cons_succ]
    exact getD_modAt_ne f d l (fun e => h (by rw [e]))

theorem getD_modAt_self {α : Type} (f : α → α) (d : α) (hd : f d = d) :
    ∀ (l : List α) (i : Nat), (modAt f l i).getD i d = f (l.getD i d)
  | [], _ => by simp [modAt, hd]
  | a :: l, 0 => rfl
  | a :: l, i + 1 => by simp only [modAt, List.getD_cons_succ]; exact getD_modAt_self f d hd l i

/-! ### What an update touches -/

/-- The FIFOs (`q` index = delay − 1, priority) an update of this node can append it to. -/
def slots (n : XNode) : List (Nat × Nat) :=
  match n.kind with
  | .torch => [(0, 3)]
  | .comparator _ => [(0, if n.fdiode then 2 else 3)]
  | .repeater => if n.fdiode then [(n.delay - 1, 0)] else [(n.delay - 1, 1), (n.delay - 1, 2)]
  | .lamp => [(1, 3)]
  | _ => []

/-- Append node `i` to FIFO `sl` of the queue. -/
def qApp (i : Nat) (sl : Nat × Nat) (q : List (List (List Nat))) : List (List (List Nat)) :=
  modAt (fun slot => modAt (fun fifo => fifo ++ [i]) slot sl.2) q sl.1

/-- The new state of node `i` after `update`, as a function of its old state. -/
def uSt (L : XLayout) (i : Nat) (st : NSt) : NSt :=
  let n := L.getD i noNode
  match n.kind with
  | .repeater =>
      if st.pend then st else
      if (inBase n st != 0) == (st.out != 0) then st else { st with pend := true }
  | .torch =>
      if st.pend then st else
      if (st.out != 0) == (inBase n st == 0) then st else { st with pend := true }
  | .comparator m =>
      if st.pend then st else
      if cmpOut m (inBase n st) (inSide n st) == st.out then st else { st with pend := true }
  | .lamp =>
      if st.out != 0 && !(inBase n st != 0) then { st with pend := true }
      else if st.out == 0 && (inBase n st != 0) then { st with out := 15 } else st
  | _ => st

/-- The FIFO `update` appends node `i` to, as a function of its old state. -/
def uSlot (L : XLayout) (i : Nat) (st : NSt) : Option (Nat × Nat) :=
  let n := L.getD i noNode
  match n.kind with
  | .repeater =>
      if st.pend then none else
      let should := inBase n st != 0
      if should == (st.out != 0) then none
      else some (n.delay - 1, if n.fdiode then 0 else if should then 2 else 1)
  | .torch =>
      if st.pend then none else
      if (st.out != 0) == (inBase n st == 0) then none else some (0, 3)
  | .comparator m =>
      if st.pend then none else
      if cmpOut m (inBase n st) (inSide n st) == st.out then none
      else some (0, if n.fdiode then 2 else 3)
  | .lamp =>
      if st.out != 0 && !(inBase n st != 0) then some (1, 3) else none
  | _ => none

def qOp (i : Nat) : Option (Nat × Nat) → List (List (List Nat)) → List (List (List Nat))
  | none, q => q
  | some sl, q => qApp i sl q

theorem modAt_eq_of_at {α : Type} (f g : α → α) (d : α) :
    ∀ (l : List α) (i : Nat), (i < l.length → f (l.getD i d) = g (l.getD i d)) →
      modAt f l i = modAt g l i
  | [], _, _ => rfl
  | a :: l, 0, h => by
    simp only [modAt]
    have := h (by simp)
    simp only [List.getD_cons_zero] at this
    rw [this]
  | a :: l, i + 1, h => by
    simp only [modAt]
    rw [modAt_eq_of_at f g d l i (fun hi => by
      have := h (by simp only [List.length_cons]; omega)
      simpa only [List.getD_cons_succ] using this)]

theorem modAt_id' {α : Type} : ∀ (l : List α) (i : Nat), modAt (fun x => x) l i = l
  | [], _ => rfl
  | a :: l, 0 => rfl
  | a :: l, i + 1 => by simp only [modAt]; rw [modAt_id' l i]

theorem modAt_id_of_at {α : Type} (f : α → α) (d : α) (l : List α) (i : Nat)
    (h : i < l.length → f (l.getD i d) = l.getD i d) : modAt f l i = l := by
  rw [modAt_eq_of_at f (fun x => x) d l i h, modAt_id']

theorem update_eq (L : XLayout) (s : XSt) (i : Nat) :
    update L s i = ⟨modAt (uSt L i) s.ns i, qOp i (uSlot L i (s.get i)) s.q⟩ := by
  obtain ⟨ns, q⟩ := s
  have hat : ∀ (f : NSt → NSt), f (ns.getD i noSt) = uSt L i (ns.getD i noSt) →
      modAt f ns i = modAt (uSt L i) ns i :=
    fun f hf => modAt_eq_of_at f _ noSt ns i (fun _ => hf)
  have hid : uSt L i (ns.getD i noSt) = ns.getD i noSt → ns = modAt (uSt L i) ns i :=
    fun h => (modAt_id_of_at _ noSt ns i (fun _ => h)).symm
  unfold update uSlot
  simp only [schedule, XSt.get, XSt.mod]
  cases hk : (L.getD i noNode).kind with
  | repeater =>
    simp only
    by_cases h1 : (ns.getD i noSt).pend = true
    · simp only [h1, if_true, qOp]; congr 1; exact hid (by simp only [uSt, hk, h1, Bool.false_eq_true, ↓reduceIte])
    · by_cases h2 : ((inBase (List.getD L i noNode) (ns.getD i noSt) != 0) ==
          ((ns.getD i noSt).out != 0)) = true
      · simp only [h1, h2, if_true, if_false, qOp, Bool.false_eq_true, ↓reduceIte]; congr 1; exact hid (by simp only [uSt, hk, h1, h2, Bool.false_eq_true, ↓reduceIte])
      · simp only [h1, h2, if_false, qOp, qApp, Bool.false_eq_true]; congr 1
        exact hat _ (by simp only [uSt, hk, h1, h2, Bool.false_eq_true, ↓reduceIte])
  | torch =>
    simp only
    by_cases h1 : (ns.getD i noSt).pend = true
    · simp only [h1, if_true, qOp]; congr 1; exact hid (by simp only [uSt, hk, h1, Bool.false_eq_true, ↓reduceIte])
    · by_cases h2 : (((ns.getD i noSt).out != 0) ==
          (inBase (List.getD L i noNode) (ns.getD i noSt) == 0)) = true
      · simp only [h1, h2, if_true, if_false, qOp, Bool.false_eq_true, ↓reduceIte]; congr 1; exact hid (by simp only [uSt, hk, h1, h2, Bool.false_eq_true, ↓reduceIte])
      · simp only [h1, h2, if_false, qOp, qApp, Bool.false_eq_true]; congr 1
        exact hat _ (by simp only [uSt, hk, h1, h2, Bool.false_eq_true, ↓reduceIte])
  | comparator m =>
    simp only
    by_cases h1 : (ns.getD i noSt).pend = true
    · simp only [h1, if_true, qOp]; congr 1; exact hid (by simp only [uSt, hk, h1, Bool.false_eq_true, ↓reduceIte])
    · by_cases h2 : (cmpOut m (inBase (List.getD L i noNode) (ns.getD i noSt))
          (inSide (List.getD L i noNode) (ns.getD i noSt)) == (ns.getD i noSt).out) = true
      · simp only [h1, h2, if_true, if_false, qOp, Bool.false_eq_true, ↓reduceIte]; congr 1; exact hid (by simp only [uSt, hk, h1, h2, Bool.false_eq_true, ↓reduceIte])
      · simp only [h1, h2, if_false, qOp, qApp, Bool.false_eq_true]; congr 1
        exact hat _ (by simp only [uSt, hk, h1, h2, Bool.false_eq_true, ↓reduceIte])
  | lamp =>
    simp only
    by_cases h1 : ((ns.getD i noSt).out != 0 && !inBase (List.getD L i noNode) (ns.getD i noSt) != 0) = true
    · simp only [h1, if_true, qOp, qApp]; congr 1
      exact hat _ (by simp only [uSt, hk, h1, Bool.false_eq_true, ↓reduceIte])
    · by_cases h2 : ((ns.getD i noSt).out == 0 && inBase (List.getD L i noNode) (ns.getD i noSt) != 0) = true
      · simp only [h1, h2, if_true, if_false, qOp, Bool.false_eq_true]; congr 1
        exact hat _ (by simp only [uSt, hk, h1, h2, Bool.false_eq_true, ↓reduceIte])
      · simp only [h1, h2, if_false, qOp, Bool.false_eq_true]; congr 1
        exact hid (by simp only [uSt, hk, h1, h2, Bool.false_eq_true, ↓reduceIte])
  | lever k => simp only [qOp]; congr 1; exact hid (by simp only [uSt, hk])
  | const c => simp only [qOp]; congr 1; exact hid (by simp only [uSt, hk])

/-! ### Two link steps with disjoint footprints commute -/

theorem uSlot_mem (L : XLayout) (i : Nat) (st : NSt) (sl : Nat × Nat) (h : uSlot L i st = some sl) :
    sl ∈ slots (L.getD i noNode) := by
  unfold uSlot at h
  unfold slots
  cases hk : (L.getD i noNode).kind <;> simp only [hk] at h ⊢ <;> (repeat' split at h) <;>
    (try simp only [reduceCtorEq] at h) <;> (try (simp only [Option.some.injEq] at h; subst h)) <;>
    (repeat' split) <;> simp_all

/-- Consumers `a` and `b` (node positions) are different and their updates use disjoint FIFOs. -/
def commutes (L : XLayout) (a b : Nat × Nat) : Bool :=
  a.1 != b.1 && (slots (L.getD a.1 noNode)).all (fun x => !(slots (L.getD b.1 noNode)).contains x)

/-- What a link step does to the consumer at `i`: new state `g` of its old state, and the FIFO
it is appended to (as a function of its old state). -/
def eff (i : Nat) (g : NSt → NSt) (sl : NSt → Option (Nat × Nat)) (s : XSt) : XSt :=
  ⟨modAt g s.ns i, qOp i (sl (s.get i)) s.q⟩

theorem qOp_comm (i j : Nat) (o1 o2 : Option (Nat × Nat))
    (h : ∀ x y, o1 = some x → o2 = some y → x ≠ y) (q : List (List (List Nat))) :
    qOp i o1 (qOp j o2 q) = qOp j o2 (qOp i o1 q) := by
  cases o1 with
  | none => rfl
  | some x =>
    cases o2 with
    | none => rfl
    | some y =>
      have hxy := h x y rfl rfl
      simp only [qOp, qApp]
      by_cases h1 : x.1 = y.1
      · rw [h1, modAt_modAt, modAt_modAt]
        congr 1
        funext slot
        simp only [Function.comp]
        have h2 : x.2 ≠ y.2 := fun e => hxy (Prod.ext h1 e)
        exact modAt_comm _ _ slot h2
      · exact modAt_comm _ _ q h1

theorem eff_comm (i j : Nat) (g h : NSt → NSt) (sli slj : NSt → Option (Nat × Nat)) (s : XSt)
    (hij : i ≠ j)
    (hq : ∀ x y, ∀ a b, sli x = some a → slj y = some b → a ≠ b) :
    eff j h slj (eff i g sli s) = eff i g sli (eff j h slj s) := by
  obtain ⟨ns, q⟩ := s
  simp only [eff, XSt.get]
  rw [getD_modAt_ne _ _ ns hij, getD_modAt_ne _ _ ns (Ne.symm hij), modAt_comm h g ns (Ne.symm hij)]
  congr 1
  exact (qOp_comm i j _ _ (fun a b ha hb => hq _ _ a b ha hb) q).symm

/-- A link step is the identity or an effect on its consumer. -/
theorem linkStep_eq (L : XLayout) (old v : Sig) (s : XSt) (ck : Nat × Nat) :
    linkStep L old v s ck =
      if sat old ((L.getD ck.1 noNode).links.getD ck.2 noLink).ss ==
          sat v ((L.getD ck.1 noNode).links.getD ck.2 noLink).ss then s
      else eff ck.1
        (uSt L ck.1 ∘ fun st => { st with lv := st.lv.set ck.2 (sat v ((L.getD ck.1 noNode).links.getD ck.2 noLink).ss) })
        (fun st => uSlot L ck.1 { st with lv := st.lv.set ck.2 (sat v ((L.getD ck.1 noNode).links.getD ck.2 noLink).ss) })
        s := by
  unfold linkStep
  simp only
  split
  · rfl
  · rw [update_eq]
    obtain ⟨ns, q⟩ := s
    simp only [XSt.mod, XSt.get, eff]
    rw [modAt_modAt, getD_modAt_self _ noSt rfl]

theorem linkStep_comm (L : XLayout) (old v : Sig) (s : XSt) (a b : Nat × Nat)
    (h : commutes L a b = true) :
    linkStep L old v (linkStep L old v s a) b = linkStep L old v (linkStep L old v s b) a := by
  simp only [commutes, Bool.and_eq_true, bne_iff_ne, ne_eq, List.all_eq_true, Bool.not_eq_true'] at h
  obtain ⟨hne, hdisj⟩ := h
  by_cases ga : (sat old ((L.getD a.1 noNode).links.getD a.2 noLink).ss ==
      sat v ((L.getD a.1 noNode).links.getD a.2 noLink).ss) = true <;>
  by_cases gb : (sat old ((L.getD b.1 noNode).links.getD b.2 noLink).ss ==
      sat v ((L.getD b.1 noNode).links.getD b.2 noLink).ss) = true <;>
  simp only [linkStep_eq, ga, gb, if_true, if_false, Bool.false_eq_true, ↓reduceIte]
  refine eff_comm _ _ _ _ _ _ _ hne ?_
  intro x y p r hp hr e
  subst e
  have h1 := hdisj p (uSlot_mem L a.1 _ p hp)
  have h2 : (slots (L.getD b.1 noNode)).contains p = true :=
    List.contains_iff_mem.mpr (uSlot_mem L b.1 _ p hr)
  rw [h1] at h2
  exact Bool.noConfusion h2


/-! ### Canonical forward lists -/

/-- One bubble step carrying `x` to the right past smaller-keyed elements it commutes with. -/
def bubble1 (L : XLayout) (key : Nat × Nat → Nat) (x : Nat × Nat) : List (Nat × Nat) → List (Nat × Nat)
  | [] => [x]
  | b :: l => if key b < key x && commutes L x b then b :: bubble1 L key x l else x :: bubble1 L key b l

def bubblePass (L : XLayout) (key : Nat × Nat → Nat) : List (Nat × Nat) → List (Nat × Nat)
  | [] => []
  | a :: l => bubble1 L key a l

/-- `f` applied `n` times. -/
def iterN {α : Type} (f : α → α) : Nat → α → α
  | 0, a => a
  | n + 1, a => iterN f n (f a)

/-- Bubble sort by `key` that only swaps neighbours whose link steps commute. -/
def canonList (L : XLayout) (key : Nat × Nat → Nat) (l : List (Nat × Nat)) : List (Nat × Nat) :=
  iterN (bubblePass L key) l.length l

theorem foldl_bubble1 (L : XLayout) (key : Nat × Nat → Nat) (old v : Sig) :
    ∀ (l : List (Nat × Nat)) (x : Nat × Nat) (s : XSt),
      (bubble1 L key x l).foldl (linkStep L old v) s = (x :: l).foldl (linkStep L old v) s
  | [], _, _ => rfl
  | b :: l, x, s => by
    unfold bubble1
    split
    · next h =>
      simp only [Bool.and_eq_true] at h
      simp only [List.foldl_cons]
      rw [foldl_bubble1 L key old v l x, List.foldl_cons, linkStep_comm L old v s x b h.2]
    · simp only [List.foldl_cons]
      rw [foldl_bubble1 L key old v l b]
      rfl

theorem foldl_bubblePass (L : XLayout) (key : Nat × Nat → Nat) (old v : Sig) (l : List (Nat × Nat))
    (s : XSt) : (bubblePass L key l).foldl (linkStep L old v) s = l.foldl (linkStep L old v) s := by
  cases l with
  | nil => rfl
  | cons a l => exact foldl_bubble1 L key old v l a s

theorem foldl_iterate (L : XLayout) (key : Nat × Nat → Nat) (old v : Sig) :
    ∀ (n : Nat) (l : List (Nat × Nat)) (s : XSt),
      (iterN (bubblePass L key) n l).foldl (linkStep L old v) s = l.foldl (linkStep L old v) s
  | 0, _, _ => rfl
  | n + 1, l, s => by
    rw [iterN, foldl_iterate L key old v n, foldl_bubblePass]

theorem foldl_canonList (L : XLayout) (key : Nat × Nat → Nat) (old v : Sig) (l : List (Nat × Nat))
    (s : XSt) : (canonList L key l).foldl (linkStep L old v) s = l.foldl (linkStep L old v) s :=
  foldl_iterate L key old v _ l s

/-- Sort key: consumer type (torch, comparator, repeater, lamp, other), then position. -/
def rank : Kind → Nat
  | .torch => 0
  | .comparator _ => 1
  | .repeater => 2
  | .lamp => 3
  | _ => 4

def canonKey (L : XLayout) (ck : Nat × Nat) : Nat :=
  rank (L.getD ck.1 noNode).kind * 1000000000 + ck.1 * 1000 + ck.2

def canonN (L : XLayout) (n : XNode) : XNode :=
  { n with fwd := canonList L (canonKey L) n.fwd, fwdDn := canonList L (canonKey L) n.fwdDn }

/-- Every forward list canonically sorted (commuting swaps only). -/
def canonX (L : XLayout) : XLayout := L.map (canonN L)

theorem canonN_noNode (L : XLayout) : canonN L noNode = noNode := rfl

theorem getD_map_canonN (L : XLayout) (i : Nat) :
    (L.map (canonN L)).getD i noNode = canonN L (L.getD i noNode) := by
  rw [List.getD_eq_getElem?_getD, List.getElem?_map, List.getD_eq_getElem?_getD]
  cases L[i]? <;> rfl

theorem getD_canonX (L : XLayout) (i : Nat) : (canonX L).getD i noNode = canonN L (L.getD i noNode) :=
  getD_map_canonN L i

theorem length_canonX (L : XLayout) : (canonX L).length = L.length := List.length_map _

theorem update_canonX (L : XLayout) : update (canonX L) = update L := by
  funext s i
  unfold update
  rw [getD_canonX]
  rfl

theorem linkStep_canonX (L : XLayout) : linkStep (canonX L) = linkStep L := by
  funext old v s ck
  unfold linkStep
  rw [getD_canonX, update_canonX]
  rfl

theorem setNode_canonX (L : XLayout) : setNode (canonX L) = setNode L := by
  funext s i v
  unfold setNode
  rw [getD_canonX, linkStep_canonX]
  simp only [canonN]
  split <;> exact foldl_canonList L _ _ _ _ _

theorem tickNode_canonX (L : XLayout) : tickNode (canonX L) = tickNode L := by
  funext s i
  unfold tickNode
  rw [getD_canonX, setNode_canonX]
  rfl

theorem tick_canonX (L : XLayout) : tick (canonX L) = tick L := by
  funext s
  unfold tick
  rw [tickNode_canonX]

theorem leverStep_canonX (L : XLayout) (x : Inputs) :
    setLevers.leverStep (canonX L) x = setLevers.leverStep L x := by
  funext s k
  unfold setLevers.leverStep
  rw [length_canonX, setNode_canonX]
  congr 1
  funext s i
  rw [getD_canonX]
  rfl

theorem setLevers_canonX (L : XLayout) : setLevers (canonX L) = setLevers L := by
  funext nIn x s
  unfold setLevers
  rw [leverStep_canonX]

theorem ticks_canonX (L : XLayout) : ticks (canonX L) = ticks L := by
  funext k s
  induction k generalizing s with
  | zero => rfl
  | succ k ih => simp only [ticks, tick_canonX, ih]

theorem settledOf_canonX (L : XLayout) (val : Nat → Sig) : settledOf (canonX L) val = settledOf L val := by
  unfold settledOf
  congr 1
  unfold canonX
  rw [List.map_map]
  congr 1
  funext n
  simp only [Function.comp, getD_map_canonN]
  rfl

end Redstone.Exact

namespace Redstone.Seq
open Redstone Redstone.Exact

theorem stepX_canonX (L : XLayout) : stepX (canonX L) = stepX L := by
  funext nIn T s v
  simp only [stepX, ticks_canonX, setLevers_canonX]

theorem runSeq_canonX (L : XLayout) : runSeq (canonX L) = runSeq L := by
  funext nIn T s vs
  simp only [runSeq, stepX_canonX]

theorem startOf_canonX (L : XLayout) (init : List (Nat × Nat)) : startOf (canonX L) init = startOf L init := by
  unfold startOf; rw [settledOf_canonX]

/-- Tables with the same canonical form implement the same machines. -/
theorem implements_canonX_iff (L : XLayout) (s0 : XSt) (outs : List Nat) (T : Nat) (M : Machine) :
    Implements (canonX L) s0 outs T M ↔ Implements L s0 outs T M := by
  unfold Implements
  rw [runSeq_canonX]

/-- Representatives: the distinct canonical forms of redpiler's possible tables. -/
def canonReps (ns : List Node) : List XLayout :=
  ((rpTables ns).map fun fw => canonX (compile ns fw fw)).eraseDups

/-- A per-layout certificate over every redpiler table from one invariant check per
representative. -/
theorem implements_all_tables (ns : List Node) (init : List (Nat × Nat)) (outs : List Nat)
    (T : Nat) (M : Machine) (fuel : Nat)
    (hcov : (rpTables ns).all (fun fw => (canonReps ns).contains (canonX (compile ns fw fw))) = true)
    (hreps : (canonReps ns).all (fun X => invCheck X (startOf X init) outs T M
      (exploreM X T M (startOf X init) fuel [(startOf X init, M.init)])) = true) :
    ∀ fw ∈ rpTables ns, Implements (compile ns fw fw) (startOf (compile ns fw fw) init) outs T M := by
  intro fw hfw
  have hmem : canonX (compile ns fw fw) ∈ canonReps ns :=
    List.contains_iff_mem.mp (List.all_eq_true.mp hcov fw hfw)
  have h := implements_of_inv (List.all_eq_true.mp hreps _ hmem)
  rw [startOf_canonX, implements_canonX_iff] at h
  exact h

end Redstone.Seq
