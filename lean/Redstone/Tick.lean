/-
Tick-level (redstone tick, rt) semantics of the subset: a synchronous circuit.

Every node carries an output strength and a countdown timer (`tmr`, 0 = no tick pending,
1..4 = a tick is due in that many rt, `due` = 7 = due in the current rt). One cycle (`cycle`) =
set the levers, update pass, then one redstone tick:
  1. timers count down; a timer at 1 becomes `due`;
  2. four synchronous stages, one per MCHPRS tick priority (Highest: repeater facing a diode;
     Higher: repeater turning off; High: repeater turning on, comparator facing a diode;
     Normal: torches, other comparators, lamps). In a stage every due node of that priority
     fires at once, reading the outputs left by the earlier stages; then an update pass.
  Update pass: every node without a pending tick compares its output with its node function
  (G1's `nodeFn`, i.e. the steady-state rule) and schedules a tick when they differ (torch and
  comparator 1 rt, repeater its delay); a lamp turns on at once and schedules its turn-off 2 rt
  later. Firing: torch / comparator take the node function; a repeater that is on and whose input
  is off turns off, one that is off turns on (and, if its input is already off again, schedules
  its turn-off `delay` rt later: pulse extension); a lit lamp whose input is off turns off.

This mirrors tools/tickmodel.py (`SyncModel(staged=True)`), which is co-simulated against the
MCHPRS engine in tools/tick_diff.py (results/tick/). Levers change atomically here (rsv/the game
toggle them one at a time; see README).
-/
import Redstone.Semantics
import Redstone.Steady
import Redstone.SimpAttr

namespace Redstone.Tick
open Redstone

/-- Tick state: output strength and timer of every node id. -/
structure St where
  out : State
  tmr : Nat → BitVec 3

/-- Timer value of a tick that is due in the current rt. -/
abbrev due : BitVec 3 := 7

/-- The node function of G1 (steady-state rule) evaluated on the current outputs. -/
def target (s : St) (n : Node) : Sig := nodeFn s.out n.kind n.inputs

/-- MCHPRS tick priority of a due node (0 = Highest … 3 = Normal). -/
def prio (s : St) (n : Node) : BitVec 2 :=
  match n.kind with
  | .repeater => if n.fdiode then 0 else if s.out n.id ≠ 0 then 1 else 2
  | .comparator _ => if n.fdiode then 2 else 3
  | _ => 3

/-- A pass computes each node's new (output, timer) from the state before the pass. -/
abbrev Pass := St → Node → Sig × BitVec 3

def inputPass (x : Inputs) : Pass := fun s n =>
  match n.kind with
  | .lever k => (if x k then 15 else 0, 0)
  | .const c => (c, 0)
  | _ => (s.out n.id, s.tmr n.id)

def updPass : Pass := fun s n =>
  let o := s.out n.id
  let t := s.tmr n.id
  let w := target s n
  match n.kind with
  | .lever _ => (o, t)
  | .const _ => (o, t)
  | .lamp => if o = 0 then (if w ≠ 0 then (15, t) else (o, t)) else
      (if w = 0 ∧ t = 0 then (o, 2) else (o, t))
  | .repeater => if t = 0 ∧ (w != 0) ≠ (o != 0) then (o, n.delay) else (o, t)
  | _ => if t = 0 ∧ w ≠ o then (o, 1) else (o, t)

def decPass : Pass := fun s n =>
  let t := s.tmr n.id
  (s.out n.id, if t = 1 then due else if t = 0 then 0 else t - 1)

def firePass (p : BitVec 2) : Pass := fun s n =>
  let o := s.out n.id
  let t := s.tmr n.id
  let w := target s n
  if t = due ∧ prio s n = p then
    match n.kind with
    | .torch => (w, 0)
    | .comparator _ => (w, 0)
    | .repeater => if o ≠ 0 then (if w = 0 then (0, 0) else (o, 0)) else
        (15, if w = 0 then n.delay else 0)
    | .lamp => if o ≠ 0 ∧ w = 0 then (0, 0) else (o, 0)
    | _ => (o, 0)
  else (o, t)

/-- Apply a pass to every node of the list (other ids keep their values). -/
def run (f : Pass) (ns : List Node) (s : St) : St :=
  ⟨fun i => match ns.find? (·.id == i) with | some n => (f s n).1 | none => s.out i,
   fun i => match ns.find? (·.id == i) with | some n => (f s n).2 | none => s.tmr i⟩

/-- One redstone tick with inputs `x`: levers, update, count down, four priority stages. -/
def cycle (x : Inputs) (ns : List Node) (s : St) : St :=
  let s := run updPass ns (run (inputPass x) ns s)
  let s := run decPass ns s
  let s := run updPass ns (run (firePass 0) ns s)
  let s := run updPass ns (run (firePass 1) ns s)
  let s := run updPass ns (run (firePass 2) ns s)
  run updPass ns (run (firePass 3) ns s)

/-- `T` cycles with constant inputs. -/
def cycles (x : Inputs) (ns : List Node) : Nat → St → St
  | 0, s => s
  | k + 1, s => cycles x ns k (cycle x ns s)

/-! ### Relational form (what `bv_decide` sees: one equation per node and pass) -/

/-- `s'` is `s` after pass `f` on the nodes `ns`. -/
def Rel (f : Pass) (ns : List Node) (s s' : St) : Prop :=
  ∀ n ∈ ns, s'.out n.id = (f s n).1 ∧ s'.tmr n.id = (f s n).2

/-- `m 0 … m 10` are the intermediate states of one cycle from `s` to `s'`. -/
def CycleRel (x : Inputs) (ns : List Node) (s : St) (m : Nat → St) (s' : St) : Prop :=
  Rel (inputPass x) ns s (m 0) ∧ Rel updPass ns (m 0) (m 1) ∧ Rel decPass ns (m 1) (m 2) ∧
  Rel (firePass 0) ns (m 2) (m 3) ∧ Rel updPass ns (m 3) (m 4) ∧
  Rel (firePass 1) ns (m 4) (m 5) ∧ Rel updPass ns (m 5) (m 6) ∧
  Rel (firePass 2) ns (m 6) (m 7) ∧ Rel updPass ns (m 7) (m 8) ∧
  Rel (firePass 3) ns (m 8) (m 9) ∧ Rel updPass ns (m 9) s'

/-- `k < T → P k`, unfolded by `simp` for a literal `T`. -/
def below : Nat → (Nat → Prop) → Prop
  | 0, _ => True
  | T + 1, P => below T P ∧ P T

theorem find?_id {ns : List Node} (h : (ids ns).Nodup) {n : Node} (hn : n ∈ ns) :
    ns.find? (·.id == n.id) = some n := by
  induction ns with
  | nil => simp at hn
  | cons m ms ih =>
    simp only [ids, List.map_cons, List.nodup_cons] at h
    rcases List.mem_cons.mp hn with rfl | hn
    · simp
    · have hne' : m.id ≠ n.id := fun e => h.1 (e ▸ List.mem_map_of_mem hn)
      have hne : (m.id == n.id) = false := by simpa using hne'
      simp only [List.find?_cons, hne]
      exact ih h.2 hn

theorem run_rel (f : Pass) {ns : List Node} (h : (ids ns).Nodup) (s : St) :
    Rel f ns s (run f ns s) := by
  intro n hn
  simp [run, find?_id h hn]

theorem cycle_rel (x : Inputs) {ns : List Node} (h : (ids ns).Nodup) (s : St) :
    ∃ m, CycleRel x ns s m (cycle x ns s) := by
  let m0 := run (inputPass x) ns s
  let m1 := run updPass ns m0
  let m2 := run decPass ns m1
  let m3 := run (firePass 0) ns m2
  let m4 := run updPass ns m3
  let m5 := run (firePass 1) ns m4
  let m6 := run updPass ns m5
  let m7 := run (firePass 2) ns m6
  let m8 := run updPass ns m7
  let m9 := run (firePass 3) ns m8
  refine ⟨fun k => match k with
    | 0 => m0 | 1 => m1 | 2 => m2 | 3 => m3 | 4 => m4 | 5 => m5 | 6 => m6 | 7 => m7 | 8 => m8
    | _ => m9, ?_⟩
  exact ⟨run_rel _ h _, run_rel _ h _, run_rel _ h _, run_rel _ h _, run_rel _ h _,
    run_rel _ h _, run_rel _ h _, run_rel _ h _, run_rel _ h _, run_rel _ h _, run_rel _ h _⟩

theorem below_iff (T : Nat) (P : Nat → Prop) : below T P ↔ ∀ k, k < T → P k := by
  induction T with
  | zero => simp [below]
  | succ T ih =>
    simp only [below, ih]
    constructor
    · rintro ⟨h, hT⟩ k hk
      rcases Nat.lt_succ_iff_lt_or_eq.mp hk with hk | rfl
      · exact h k hk
      · exact hT
    · intro h
      exact ⟨fun k hk => h k (Nat.lt_succ_of_lt hk), h T (Nat.lt_succ_self T)⟩

/-- Every run of `T` cycles has a relational description (`ss k` = state after `k` cycles). -/
theorem cycles_rel (x : Inputs) {ns : List Node} (h : (ids ns).Nodup) (T : Nat) (s : St) :
    ∃ (ss : Nat → St) (mm : Nat → Nat → St), ss 0 = s ∧ ss T = cycles x ns T s ∧
      below T (fun k => CycleRel x ns (ss k) (mm k) (ss (k + 1))) := by
  induction T generalizing s with
  | zero => exact ⟨fun _ => s, fun _ _ => s, rfl, rfl, trivial⟩
  | succ T ih =>
    obtain ⟨ss, mm, h0, hT, hrel⟩ := ih (cycle x ns s)
    obtain ⟨m, hm⟩ := cycle_rel x h s
    refine ⟨fun k => if k = 0 then s else ss (k - 1),
            fun k => if k = 0 then m else mm (k - 1), by simp, ?_, ?_⟩
    · simp [cycles, hT]
    · rw [below_iff] at hrel ⊢
      intro k hk
      cases k with
      | zero => simpa [h0] using hm
      | succ k => simpa using hrel k (by omega)

/-! ### Settling -/

/-- The tick state in which every node holds its steady-state value for `x` and no tick is
pending (what the engine rests in after the inputs have been constant long enough). -/
def settled (x : Inputs) (ns : List Node) : St := ⟨topoEval x ns, fun _ => 0⟩

/-- Per-layout settle certificate: starting from the settled state of any old input `x'`,
after `T` cycles with the new input `x` every node holds the new steady state (checked by
`bv_decide` on the relational form). -/
def SettlesWithin (ns : List Node) (T : Nat) : Prop :=
  ∀ (x' x : Inputs) (sOld sNew : State) (ss : Nat → St) (mm : Nat → Nat → St),
    Steady x' ns sOld → Steady x ns sNew →
    (∀ n ∈ ns, (ss 0).out n.id = sOld n.id ∧ (ss 0).tmr n.id = 0) →
    below T (fun k => CycleRel x ns (ss k) (mm k) (ss (k + 1))) →
    ∀ n ∈ ns, (ss T).out n.id = sNew n.id

theorem fst_ite {α β : Type} {c : Prop} [Decidable c] (a b : α × β) :
    (if c then a else b).1 = if c then a.1 else b.1 := by split <;> rfl
theorem snd_ite {α β : Type} {c : Prop} [Decidable c] (a b : α × β) :
    (if c then a else b).2 = if c then a.2 else b.2 := by split <;> rfl

attribute [tick_simp] SettlesWithin below CycleRel Rel inputPass updPass decPass firePass target prio
  List.forall_mem_cons List.not_mem_nil false_implies implies_true and_true true_and fst_ite snd_ite

/-- Functional corollary: from `settled x'`, `T` cycles of `x` reach the steady state of `x`
(G1's `topoEval`, the unique steady state) on every node. -/
theorem settles {ns : List Node} {T : Nat} (ht : TopoSorted ns) (h : SettlesWithin ns T)
    (x' x : Inputs) : ∀ n ∈ ns, (cycles x ns T (settled x' ns)).out n.id = topoEval x ns n.id := by
  have hnd : (ids ns).Nodup := TopoSorted.nodup ht
  obtain ⟨ss, mm, h0, hT, hrel⟩ := cycles_rel x hnd T (settled x' ns)
  rw [← hT]
  exact h x' x _ _ ss mm (topoEval_steady x' ht) (topoEval_steady x ht)
    (fun n _ => by simp [h0, settled]) hrel

/-! ### Glitches -/

/-- Values of lamp `o` along a run: before the change, right after the levers change (a lamp
turns on at once), then after each of `T` ticks. -/
def lampTrace (ss : Nat → St) (mm : Nat → Nat → St) (o : Nat) : Nat → List Bool
  | 0 => [(ss 0).out o != 0, (mm 0 1).out o != 0]
  | T + 1 => lampTrace ss mm o T ++ [(ss (T + 1)).out o != 0]

/-- At most one change: once the value flips it never flips again. -/
def monotone : List Bool → Bool
  | [] => true
  | [_] => true
  | a :: b :: rest => if a == b then monotone (b :: rest) else (b :: rest).all (· == b)

/-- No glitch on lamp `o` within `T` ticks after any input change from any settled state. -/
def GlitchFree (ns : List Node) (o : Nat) (T : Nat) : Prop :=
  ∀ (x' x : Inputs) (sOld : State) (ss : Nat → St) (mm : Nat → Nat → St),
    Steady x' ns sOld →
    (∀ n ∈ ns, (ss 0).out n.id = sOld n.id ∧ (ss 0).tmr n.id = 0) →
    below T (fun k => CycleRel x ns (ss k) (mm k) (ss (k + 1))) →
    monotone (lampTrace ss mm o T) = true

/-- Glitch witness: the run from the settled state of `x'` after switching to `x` makes lamp
`o` change more than once within `T` ticks (checked by `bv_decide` for concrete `x'`, `x`). -/
def GlitchesOn (ns : List Node) (o T : Nat) (x' x : Inputs) : Prop :=
  ∀ (sOld : State) (ss : Nat → St) (mm : Nat → Nat → St),
    Steady x' ns sOld →
    (∀ n ∈ ns, (ss 0).out n.id = sOld n.id ∧ (ss 0).tmr n.id = 0) →
    below T (fun k => CycleRel x ns (ss k) (mm k) (ss (k + 1))) →
    monotone (lampTrace ss mm o T) = false

/-- A witness refutes glitch-freedom (the run exists: `cycles_rel`). -/
theorem not_glitchFree {ns : List Node} {o T : Nat} {x' x : Inputs} (ht : TopoSorted ns)
    (h : GlitchesOn ns o T x' x) : ¬ GlitchFree ns o T := by
  intro hg
  obtain ⟨ss, mm, h0, _, hrel⟩ := cycles_rel x (TopoSorted.nodup ht) T (settled x' ns)
  have hinit : ∀ n ∈ ns, (ss 0).out n.id = topoEval x' ns n.id ∧ (ss 0).tmr n.id = 0 :=
    fun n _ => by simp [h0, settled]
  have h1 := hg x' x _ ss mm (topoEval_steady x' ht) hinit hrel
  have h2 := h _ ss mm (topoEval_steady x' ht) hinit hrel
  rw [h1] at h2
  exact Bool.noConfusion h2

attribute [tick_simp] GlitchFree GlitchesOn lampTrace monotone List.all_cons List.all_nil
  List.cons_append List.nil_append List.getD_cons_zero List.getD_cons_succ

end Redstone.Tick
