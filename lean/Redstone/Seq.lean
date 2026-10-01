/-
G3 (c): sequential circuits under the exact tick model (`Redstone.TickExact`).

A spec is a finite machine over input vectors (`Machine`: input codes `v < 2^n`, bit `k` =
input `k`; `δ m v` = next state; `out m` = the lamps in state `m`, so `out (δ m v)` is the
Mealy output of the step). The environment respects a **settle assumption**: after it moves the
levers to a new vector (one lever at a time, as a player does) it waits `T` rt before the next
change. `Implements X s0 outs T M`: from the circuit's start state `s0`, after any finite
sequence of allowed input vectors, each held `T` rt, nothing is scheduled (the circuit is
quiet, so it stays that way for as long as the inputs do) and the lamps show the machine's
output in the machine's state.

The proof is an inductive invariant: a finite list `R` of (circuit state, machine state) pairs
that contains the start, in which every pair is quiet with matching lamps, and which is closed
under every allowed input vector (`invCheck`, decided per layout). `exploreM` computes the
reachable pairs, so `R` need not be written down.
-/
import Redstone.TickExact

namespace Redstone.Seq
open Redstone Redstone.Exact

/-- A finite machine over input vectors. -/
structure Machine where
  nIn : Nat
  init : Nat
  δ : Nat → Nat → Nat
  out : Nat → List Bool
  /-- input vectors the environment may apply -/
  allowed : Nat → Bool

/-- Apply input vector `v` (levers one at a time), then `T` ticks. -/
def stepX (X : XLayout) (nIn T : Nat) (s : XSt) (v : Nat) : XSt :=
  ticks X T (setLevers X nIn (vec v) s)

/-- The circuit after a sequence of input vectors, each held `T` rt. -/
def runSeq (X : XLayout) (nIn T : Nat) (s : XSt) (vs : List Nat) : XSt :=
  vs.foldl (stepX X nIn T) s

/-- The machine after a sequence of input vectors. -/
def runM (M : Machine) (m : Nat) (vs : List Nat) : Nat := vs.foldl M.δ m

/-- Lamps (node positions `outs`) of a state. -/
def lamps (s : XSt) (outs : List Nat) : List Bool := outs.map (lit s)

/-- The layout implements the machine under the settle assumption `T`. -/
def Implements (X : XLayout) (s0 : XSt) (outs : List Nat) (T : Nat) (M : Machine) : Prop :=
  ∀ vs : List Nat, (∀ v ∈ vs, v < 2 ^ M.nIn ∧ M.allowed v = true) →
    (runSeq X M.nIn T s0 vs).q = emptyQ ∧
      lamps (runSeq X M.nIn T s0 vs) outs = M.out (runM M M.init vs)

/-- Inductive invariant `R`: contains the start; every pair is quiet with the machine's lamps;
closed under every allowed input. -/
def invCheck (X : XLayout) (s0 : XSt) (outs : List Nat) (T : Nat) (M : Machine)
    (R : List (XSt × Nat)) : Bool :=
  R.contains (s0, M.init) &&
    R.all fun p =>
      p.1.q == emptyQ && lamps p.1 outs == M.out p.2 &&
        (List.range (2 ^ M.nIn)).all fun v =>
          !M.allowed v || R.contains (stepX X M.nIn T p.1 v, M.δ p.2 v)

theorem inv_step {X : XLayout} {s0 : XSt} {outs : List Nat} {T : Nat} {M : Machine}
    {R : List (XSt × Nat)} (h : invCheck X s0 outs T M R = true) :
    ∀ (vs : List Nat) (s : XSt) (m : Nat), (s, m) ∈ R →
      (∀ v ∈ vs, v < 2 ^ M.nIn ∧ M.allowed v = true) →
      (runSeq X M.nIn T s vs, runM M m vs) ∈ R := by
  simp only [invCheck, Bool.and_eq_true, List.all_eq_true] at h
  intro vs
  induction vs with
  | nil => intro s m hm _; exact hm
  | cons v vs ih =>
    intro s m hm hvs
    have hv := hvs v (List.mem_cons_self ..)
    have hstep := (h.2 (s, m) hm).2 v (List.mem_range.mpr hv.1)
    simp only [hv.2, Bool.not_true, Bool.false_or, List.contains_iff_mem] at hstep
    exact ih _ _ hstep (fun w hw => hvs w (List.mem_cons_of_mem _ hw))

/-- The finite check proves the implementation. -/
theorem implements_of_inv {X : XLayout} {s0 : XSt} {outs : List Nat} {T : Nat} {M : Machine}
    {R : List (XSt × Nat)} (h : invCheck X s0 outs T M R = true) : Implements X s0 outs T M := by
  intro vs hvs
  have h0 : (s0, M.init) ∈ R := by
    simp only [invCheck, Bool.and_eq_true] at h
    exact List.contains_iff_mem.mp h.1
  have hmem := inv_step h vs s0 M.init h0 hvs
  simp only [invCheck, Bool.and_eq_true, List.all_eq_true] at h
  have := (h.2 _ hmem).1
  simp only [beq_iff_eq] at this
  exact this

/-- ... and from every pair of the invariant, not only from the start. -/
theorem implements_from_inv {X : XLayout} {s0 : XSt} {outs : List Nat} {T : Nat} {M : Machine}
    {R : List (XSt × Nat)} (h : invCheck X s0 outs T M R = true) :
    ∀ p ∈ R, Implements X p.1 outs T { M with init := p.2 } := by
  intro p hp vs hvs
  have hmem := inv_step h vs p.1 p.2 hp hvs
  simp only [invCheck, Bool.and_eq_true, List.all_eq_true] at h
  have := (h.2 _ hmem).1
  simp only [beq_iff_eq] at this
  exact this

/-- From every reachable state: after any allowed prefix `vs0`, the circuit (in the state the
prefix leads to) implements the machine started in the machine's corresponding state. -/
theorem Implements.reachable {X : XLayout} {s0 : XSt} {outs : List Nat} {T : Nat} {M : Machine}
    (h : Implements X s0 outs T M) (vs0 : List Nat)
    (hvs0 : ∀ v ∈ vs0, v < 2 ^ M.nIn ∧ M.allowed v = true) :
    Implements X (runSeq X M.nIn T s0 vs0) outs T { M with init := runM M M.init vs0 } := by
  intro vs hvs
  have := h (vs0 ++ vs) (fun v hv => by
    rcases List.mem_append.mp hv with hv | hv
    · exact hvs0 v hv
    · exact hvs v hv)
  simp only [runSeq, runM, List.foldl_append] at this ⊢
  exact this

/-- Reachable (circuit, machine) pairs, breadth first, at most `fuel` rounds. -/
def exploreM (X : XLayout) (T : Nat) (M : Machine) (s0 : XSt) : Nat → List (XSt × Nat) → List (XSt × Nat)
  | 0, seen => seen
  | fuel + 1, seen =>
      let next := seen.flatMap fun p =>
        ((List.range (2 ^ M.nIn)).filter M.allowed).map fun v => (stepX X M.nIn T p.1 v, M.δ p.2 v)
      let seen' := next.foldl (fun acc q => if acc.contains q then acc else acc ++ [q]) seen
      if seen'.length == seen.length then seen else exploreM X T M s0 fuel seen'

/-- Executable helper (never used in proofs): the shortest input sequence after which the
circuit is not quiet or its lamps differ from the machine, breadth first over reachable pairs. -/
def findBad (X : XLayout) (outs : List Nat) (T : Nat) (M : Machine) (s0 : XSt) :
    Nat → List (XSt × Nat × List Nat) → List (XSt × Nat) → Option (List Nat)
  | 0, _, _ => none
  | fuel + 1, frontier, seen =>
      match frontier.find? (fun p => !(p.1.q == emptyQ && lamps p.1 outs == M.out p.2.1)) with
      | some p => some p.2.2
      | none =>
        let next := frontier.flatMap fun p =>
          ((List.range (2 ^ M.nIn)).filter M.allowed).map fun v =>
            (stepX X M.nIn T p.1 v, M.δ p.2.1 v, p.2.2 ++ [v])
        let fresh := next.foldl (fun acc q =>
          if (seen ++ acc.map (fun r => (r.1, r.2.1))).contains (q.1, q.2.1) then acc else acc ++ [q]) []
        if fresh.isEmpty then none
        else findBad X outs T M s0 fuel fresh (seen ++ fresh.map (fun r => (r.1, r.2.1)))

/-- The engine's start state: every node at the strength `rsv` built it with, nothing scheduled
(`rsv` settles the world after building it). -/
def startOf (X : XLayout) (init : List (Nat × Nat)) : XSt :=
  settledOf X (fun i => BitVec.ofNat 4 ((init.find? (·.1 == i)).map (·.2) |>.getD 0))

end Redstone.Seq
