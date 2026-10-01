/-
G3: exact tick semantics — the priority + FIFO event queue of MCHPRS' redpiler direct backend
(crates/redpiler/src/backend/direct/{mod,update,tick}.rs at a056d7f3), restated as a
deterministic interpreter over the node graph.

State (`XSt`): per node its output strength, a `pending` flag and the strength each incoming
link delivers as the node last saw it (redpiler keeps these as per-strength counts; the
maximum is the same); plus the tick queue: 4 slots (due in 1..4 rt) × 4 priorities (Highest,
Higher, High, Normal), each a FIFO list of nodes.

  * `setNode i v` (redpiler `set_node`): set the output, then walk the node's forward links in
    order; for every link whose delivered strength changes, store the new strength and run
    `update` on the consumer at once (so a consumer can see a partially updated input when a
    source feeds it through two links, exactly as in redpiler).
  * `update i` (redpiler `update_node`): repeater / torch / comparator without a pending tick
    schedule one if their output differs from what their inputs ask for (repeater `delay` rt at
    Highest if facing a diode, else Higher when turning off / High when turning on; torch 1 rt
    Normal; comparator 1 rt, High if facing a diode, else Normal). A lamp turns on at once, or,
    if lit with no input, schedules its turn-off in 2 rt at Normal **without a pending check**.
  * `tickNode i` (redpiler `tick_node`): clear pending; repeater: on with input off → off, off →
    on (and if its input is already off, schedule another tick in `delay` rt at Higher before
    turning on: pulse extension); torch / comparator: recompute and `setNode` if different;
    lamp: lit with input off → off.
  * `tick`: take the slot that is due, shift the queue, run the due nodes priority by
    priority, each priority in FIFO (scheduling) order. Everything a node changes is seen by the
    nodes ticked after it in the same rt.
  * `setLevers x`: levers change one at a time in input order (what `rsv trace` and a player
    do), each change propagating before the next lever moves.

The order of forward links is data (`XNode.fwd`; `fwdDn` for a falling output). Redpiler sorts
a node's outgoing links by consumer id and then groups them by consumer type in the order of a
`HashMap` with a random seed, so the order *between* consumer types is chosen per node and per
run (`rpTables` enumerates every possibility; `Redstone.TickExactOrder` shows when it cannot
matter); `rsv trace --backend redpiler --log` reports the one a run used. The vanilla-port
backend updates consumers in block-update order, which can differ for a rising and a falling
output (`compile ns fwUp fwDn`; redpiler: `compile ns fw fw`).

Validated against both backends by tools/tick_exact.py (lean/README.md, G3).

Wires are not nodes here (as in G1): in the backend a wire node only records its own strength
and has no forward links, so dropping it changes nothing else. Constants have no forward links.
-/
import Redstone.Semantics
import Redstone.Steady
import Redstone.Cert
import Redstone.Tick

namespace Redstone.Exact
open Redstone

/-! ### Data -/

/-- `l` with the element at `i` replaced by `f` of it (unchanged if `i` is out of range). -/
def modAt {α : Type} (f : α → α) : List α → Nat → List α
  | [], _ => []
  | a :: l, 0 => f a :: l
  | a :: l, i + 1 => a :: modAt f l i

/-- An incoming link: position of its source in the node list, distance, side input. -/
structure XLink where
  src : Nat
  ss : Sig
  side : Bool
  deriving DecidableEq, Repr

/-- A node of the exact model. `fwd` = its forward links in engine order, as
(consumer position, index of the link in the consumer's `links`), used when its output rises;
`fwdDn` when it falls. Redpiler uses one order for both; the vanilla-port engine's
(block-update) order can depend on the direction (README, G3). -/
structure XNode where
  id : Nat
  kind : Kind
  links : List XLink
  delay : Nat
  fdiode : Bool
  fwd : List (Nat × Nat)
  fwdDn : List (Nat × Nat)
  deriving DecidableEq, Repr

/-- Node list; a node is referred to by its position. -/
abbrev XLayout := List XNode

/-- Per-node state: output strength, pending tick, strength delivered by each incoming link. -/
structure NSt where
  out : Sig
  pend : Bool
  lv : List Sig
  deriving DecidableEq, Repr

/-- Whole state: per-node states (by position) and the tick queue: `q[d][p]` = nodes due in
`d + 1` rt with priority `p` (0 Highest, 1 Higher, 2 High, 3 Normal), in scheduling order. -/
structure XSt where
  ns : List NSt
  q : List (List (List Nat))
  deriving DecidableEq, Repr

def noNode : XNode := ⟨0, .const 0, [], 1, false, [], []⟩
def noSt : NSt := ⟨0, false, []⟩
def noLink : XLink := ⟨0, 0, false⟩
def emptySlot : List (List Nat) := [[], [], [], []]
def emptyQ : List (List (List Nat)) := [emptySlot, emptySlot, emptySlot, emptySlot]

def XSt.get (s : XSt) (i : Nat) : NSt := s.ns.getD i noSt
def XSt.mod (s : XSt) (i : Nat) (f : NSt → NSt) : XSt := { s with ns := modAt f s.ns i }

/-- Output strength of every node (by position). -/
def XSt.outs (s : XSt) : List Sig := s.ns.map (·.out)

/-- No tick is scheduled: nothing will ever change again (`tick_quiescent`). -/
def XSt.quiet (s : XSt) : Bool := s.q.all (fun slot => slot.all (·.isEmpty))

/-! ### The engine's rules -/

/-- Base input: maximum of the stored strengths of the non-side links. -/
def inBase (n : XNode) (st : NSt) : Sig :=
  (n.links.zip st.lv).foldl (fun a p => if p.1.side then a else mx a p.2) 0

/-- Side input: maximum of the stored strengths of the side links. -/
def inSide (n : XNode) (st : NSt) : Sig :=
  (n.links.zip st.lv).foldl (fun a p => if p.1.side then mx a p.2 else a) 0

/-- redpiler `calculate_comparator_output`. -/
def cmpOut : CmpMode → Sig → Sig → Sig
  | .compare, b, s => if b ≥ s then b else 0
  | .subtract, b, s => sat b s

/-- Schedule node `i` in `d` rt (1..4) at priority `p`: set pending, append to the FIFO. -/
def schedule (s : XSt) (i d p : Nat) : XSt :=
  ⟨modAt (fun st => { st with pend := true }) s.ns i,
   modAt (fun slot => modAt (fun fifo => fifo ++ [i]) slot p) s.q (d - 1)⟩

/-- redpiler `update_node`: a consumer's input changed. -/
def update (L : XLayout) (s : XSt) (i : Nat) : XSt :=
  let n := L.getD i noNode
  let st := s.get i
  match n.kind with
  | .repeater =>
      if st.pend then s else
      let should := inBase n st != 0
      if should == (st.out != 0) then s
      else schedule s i n.delay (if n.fdiode then 0 else if should then 2 else 1)
  | .torch =>
      if st.pend then s else
      if (st.out != 0) == (inBase n st == 0) then s else schedule s i 1 3
  | .comparator m =>
      if st.pend then s else
      if cmpOut m (inBase n st) (inSide n st) == st.out then s
      else schedule s i 1 (if n.fdiode then 2 else 3)
  | .lamp =>
      let should := inBase n st != 0
      if st.out != 0 && !should then schedule s i 2 3
      else if st.out == 0 && should then s.mod i (fun st => { st with out := 15 })
      else s
  | _ => s

/-- One forward link `ck` = (consumer, link index) of a node whose output goes `old → v`: if
the strength the link delivers changes, store it and update the consumer. -/
def linkStep (L : XLayout) (old v : Sig) (s : XSt) (ck : Nat × Nat) : XSt :=
  let d := ((L.getD ck.1 noNode).links.getD ck.2 noLink).ss
  let nw := sat v d
  if sat old d == nw then s
  else update L (s.mod ck.1 (fun st => { st with lv := st.lv.set ck.2 nw })) ck.1

/-- redpiler `set_node`: new output, then every forward link in order. -/
def setNode (L : XLayout) (s : XSt) (i : Nat) (v : Sig) : XSt :=
  let old := (s.get i).out
  let n := L.getD i noNode
  (if old < v then n.fwd else n.fwdDn).foldl (linkStep L old v) (s.mod i (fun st => { st with out := v }))

/-- redpiler `tick_node`. -/
def tickNode (L : XLayout) (s : XSt) (i : Nat) : XSt :=
  let s := s.mod i (fun st => { st with pend := false })
  let n := L.getD i noNode
  let st := s.get i
  match n.kind with
  | .repeater =>
      let should := inBase n st != 0
      if st.out != 0 then (if should then s else setNode L s i 0)
      else setNode L (if should then s else schedule s i n.delay 1) i 15
  | .torch =>
      let should := inBase n st == 0
      if (st.out != 0) == should then s else setNode L s i (if should then 15 else 0)
  | .comparator m =>
      let w := cmpOut m (inBase n st) (inSide n st)
      if w == st.out then s else setNode L s i w
  | .lamp => if st.out != 0 && inBase n st == 0 then setNode L s i 0 else s
  | _ => s

/-- One redstone tick: the due slot, priority by priority, FIFO within a priority. -/
def tick (L : XLayout) (s : XSt) : XSt :=
  let slot := s.q.headD emptySlot
  let s : XSt := ⟨s.ns, s.q.tail ++ [emptySlot]⟩
  slot.foldl (fun s fifo => fifo.foldl (tickNode L) s) s

/-- Levers take the inputs one at a time, in input order (lever `k` = input bit `k`). -/
def setLevers (L : XLayout) (nIn : Nat) (x : Inputs) (s : XSt) : XSt :=
  (List.range nIn).foldl (leverStep L x) s
where
  /-- Lever(s) of input `k` take `x k`. -/
  leverStep (L : XLayout) (x : Inputs) (s : XSt) (k : Nat) : XSt :=
    (List.range L.length).foldl (fun s i =>
      match (L.getD i noNode).kind with
      | .lever k' =>
          if k' == k then
            let v : Sig := if x k then 15 else 0
            if (s.get i).out == v then s else setNode L s i v
          else s
      | _ => s) s

/-- `k` ticks. -/
def ticks (L : XLayout) : Nat → XSt → XSt
  | 0, s => s
  | k + 1, s => ticks L k (tick L s)

/-- The states after 0, 1, …, k ticks. -/
def trace (L : XLayout) : Nat → XSt → List XSt
  | 0, s => [s]
  | k + 1, s => s :: trace L k (tick L s)

theorem tick_quiet (L : XLayout) (s : XSt) (h : s.q = emptyQ) : tick L s = s := by
  obtain ⟨ns, q⟩ := s
  subst h
  simp [tick, emptyQ, emptySlot]

theorem ticks_quiet (L : XLayout) (s : XSt) (h : s.q = emptyQ) : ∀ k, ticks L k s = s
  | 0 => rfl
  | k + 1 => by simp only [ticks, tick_quiet L s h]; exact ticks_quiet L s h k

/-! ### From a G1 layout to the exact model -/

/-- Position of the node with id `i` in `ns`. -/
def posOf (ns : List Node) (i : Nat) : Nat := ns.findIdx (·.id == i)

/-- Forward tables: for each source id, the consumer ids in the order the engine updates them
(a consumer appears once per link from that source). -/
abbrev Fwd := List (Nat × List Nat)

def Fwd.get (fw : Fwd) (i : Nat) : List Nat :=
  match fw.find? (·.1 == i) with
  | some p => p.2
  | none => []

/-- Index (in `es`) of the `k`-th link from source id `src`. -/
def linkIdx (src : Nat) : List Edge → Nat → Nat → Nat
  | [], _, _ => 0
  | e :: es, k, acc =>
      if e.src == src then (if k == 0 then acc else linkIdx src es (k - 1) (acc + 1))
      else linkIdx src es k (acc + 1)

/-- Forward links of source `src` as (consumer position, link index): the `k`-th occurrence
of consumer `c` in the table is its `k`-th link from `src`. -/
def fwdLinks (ns : List Node) (src : Nat) : List Nat → List Nat → List (Nat × Nat)
  | [], _ => []
  | c :: cs, seen =>
      let es := match ns.find? (·.id == c) with | some n => n.inputs | none => []
      (posOf ns c, linkIdx src es (seen.count c) 0) :: fwdLinks ns src cs (c :: seen)

/-- The exact-model layout of a node list (positions = list order) and the forward tables for
rising and falling outputs (the same table for redpiler: `compile ns fw fw`). -/
def compile (ns : List Node) (fw fwDn : Fwd) : XLayout :=
  ns.map (fun n =>
    { id := n.id, kind := n.kind,
      links := n.inputs.map (fun e => ⟨posOf ns e.src, e.ss, e.side⟩),
      delay := n.delay.toNat, fdiode := n.fdiode,
      fwd := fwdLinks ns n.id (fw.get n.id) [],
      fwdDn := fwdLinks ns n.id (fwDn.get n.id) [] })

/-- Consumer ids of `src`, once per link, in list order. -/
def consumers (ns : List Node) (src : Nat) : List Nat :=
  ns.flatMap (fun c => (c.inputs.filter (·.src == src)).map (fun _ => c.id))

/-- The table lists, for every node, exactly its consumers (with multiplicity). -/
def Fwd.complete (ns : List Node) (fw : Fwd) : Bool :=
  ns.all (fun n => (fw.get n.id).isPerm (consumers ns n.id)) &&
    fw.all (fun p => ns.any (·.id == p.1))

/-- Consumer type, the key redpiler groups forward links by. -/
def tag : Kind → Nat
  | .lever _ => 0
  | .const _ => 1
  | .torch => 2
  | .repeater => 3
  | .comparator _ => 4
  | .lamp => 5

def kindOf (ns : List Node) (i : Nat) : Kind :=
  match ns.find? (·.id == i) with | some n => n.kind | none => .const 0

/-- All orders of a list (insert the head everywhere). -/
def insertAll {α : Type} (a : α) : List α → List (List α)
  | [] => [[a]]
  | b :: l => (a :: b :: l) :: (insertAll a l).map (b :: ·)

def perms {α : Type} : List α → List (List α)
  | [] => [[]]
  | a :: l => (perms l).flatMap (insertAll a)

/-- Redpiler's forward links of `src` for one order of the consumer types: consumers (in list
order, i.e. by id when `ns` is sorted by id) grouped by type in the order `tags`. -/
def rpLinks (ns : List Node) (src : Nat) (tags : List Nat) : List Nat :=
  tags.flatMap (fun t => (consumers ns src).filter (fun c => tag (kindOf ns c) == t))

/-- Consumer types of `src` in order of first appearance. -/
def rpTags (ns : List Node) (src : Nat) : List Nat :=
  ((consumers ns src).map (fun c => tag (kindOf ns c))).eraseDups

/-- Every forward table redpiler can produce for `ns` (node list sorted by id): per node, any
order of its consumer types. -/
def rpTables (ns : List Node) : List Fwd :=
  ns.foldr (fun n acc =>
    (perms (rpTags ns n.id)).flatMap (fun o => acc.map (fun fw => (n.id, rpLinks ns n.id o) :: fw)))
    [[]]

/-- A settled state: every node holds `val` of its id, no tick pending, links consistent. -/
def settledOf (L : XLayout) (val : Nat → Sig) : XSt :=
  ⟨L.map (fun n => ⟨val n.id, false, n.links.map (fun l => sat (val (L.getD l.src noNode).id) l.ss)⟩),
   emptyQ⟩

/-! ### Runs of a benchmark layout and what the per-layout certificates state

`L1` is the G1 layout (its node list is a topological order, so `topoEval x L1.nodes` is the
unique steady state for input `x`), `X` the exact model of the same graph in engine order. A
run: start in the settled state of the old input `x'`, move the levers to `x` (one at a time),
then tick. -/

/-- Settled state of `x'`: every node at its G1 steady-state value, nothing scheduled. -/
def start (L1 : Layout) (X : XLayout) (x' : Inputs) : XSt := settledOf X (topoEval x' L1.nodes)

/-- After `k` ticks of the run `x' → x` (`k = 0`: right after the levers moved). -/
def runX (L1 : Layout) (X : XLayout) (x' x : Inputs) (k : Nat) : XSt :=
  ticks X k (setLevers X L1.inputs.length x (start L1 X x'))

/-- The steady state of `x` on the nodes of `X`. -/
def steadyOuts (L1 : Layout) (X : XLayout) (x : Inputs) : List Sig :=
  X.map (fun n => topoEval x L1.nodes n.id)

/-- Settle bound: `T` rt after any input change from any settled state, nothing is scheduled
any more and every node holds the new steady state (and so forever: `Settles.stable`). -/
def Settles (L1 : Layout) (X : XLayout) (T : Nat) : Prop :=
  ∀ x' x : Inputs, (runX L1 X x' x T).q = emptyQ ∧ (runX L1 X x' x T).outs = steadyOuts L1 X x

/-- Is the node at position `p` on? -/
def lit (s : XSt) (p : Nat) : Bool := (s.get p).out != 0

/-- Lamp (position `p`) along a run: settled before, after the levers moved, after each tick. -/
def lampTraceX (L1 : Layout) (X : XLayout) (x' x : Inputs) (p T : Nat) : List Bool :=
  lit (start L1 X x') p :: (List.range (T + 1)).map (fun k => lit (runX L1 X x' x k) p)

/-- The lamp at position `p` changes at most once after any input change from any settled
state, within `T` rt (with `Settles … T`: ever). -/
def GlitchFreeX (L1 : Layout) (X : XLayout) (p T : Nat) : Prop :=
  ∀ x' x : Inputs, Tick.monotone (lampTraceX L1 X x' x p T) = true

theorem ticks_add (X : XLayout) (a b : Nat) (s : XSt) : ticks X (a + b) s = ticks X b (ticks X a s) := by
  induction a generalizing s with
  | zero => simp [ticks]
  | succ a ih =>
    rw [Nat.succ_add]
    simp only [ticks]
    exact ih _

/-- After the settle bound nothing changes. -/
theorem Settles.stable {L1 : Layout} {X : XLayout} {T : Nat} (h : Settles L1 X T) (x' x : Inputs) :
    ∀ k, T ≤ k → runX L1 X x' x k = runX L1 X x' x T := by
  intro k hk
  obtain ⟨d, rfl⟩ := Nat.exists_eq_add_of_le hk
  unfold runX
  rw [ticks_add]
  exact ticks_quiet X _ (h x' x).1 d

/-! #### From a finite check to all inputs -/

theorem leverStep_congr (L : XLayout) {x y : Inputs} (s : XSt) (k : Nat) (h : x k = y k) :
    setLevers.leverStep L x s k = setLevers.leverStep L y s k := by
  unfold setLevers.leverStep
  simp only [h]

theorem setLevers_congr (L : XLayout) (nIn : Nat) {x y : Inputs} (h : ∀ k, k < nIn → x k = y k)
    (s : XSt) : setLevers L nIn x s = setLevers L nIn y s := by
  unfold setLevers
  have : ∀ (l : List Nat) (s : XSt), (∀ k ∈ l, x k = y k) →
      l.foldl (setLevers.leverStep L x) s = l.foldl (setLevers.leverStep L y) s := by
    intro l
    induction l with
    | nil => intro s _; rfl
    | cons k l ih =>
      intro s hl
      simp only [List.foldl_cons]
      rw [leverStep_congr L s k (hl k (List.mem_cons_self ..))]
      exact ih _ (fun k hk => hl k (List.mem_cons_of_mem _ hk))
  exact this _ s (fun k hk => h k (List.mem_range.mp hk))

theorem topoEval_congr_wf {L1 : Layout} (hwf : L1.wf = true) {x y : Inputs}
    (h : ∀ k, k < L1.inputs.length → x k = y k) : topoEval x L1.nodes = topoEval y L1.nodes :=
  topoEval_congr_inputs (fun n hn k hk => h k (Layout.lever_lt hwf n hn k hk))

theorem runX_congr {L1 : Layout} (hwf : L1.wf = true) (X : XLayout) {x' y' x y : Inputs}
    (h' : ∀ k, k < L1.inputs.length → x' k = y' k) (h : ∀ k, k < L1.inputs.length → x k = y k)
    (k : Nat) : runX L1 X x' x k = runX L1 X y' y k := by
  unfold runX start
  rw [topoEval_congr_wf hwf h', setLevers_congr X _ h]

theorem steadyOuts_congr {L1 : Layout} (hwf : L1.wf = true) (X : XLayout) {x y : Inputs}
    (h : ∀ k, k < L1.inputs.length → x k = y k) : steadyOuts L1 X x = steadyOuts L1 X y := by
  unfold steadyOuts
  rw [topoEval_congr_wf hwf h]

/-- Executable settle check over all `2^n × 2^n` pairs of input vectors. -/
def checkSettle (L1 : Layout) (X : XLayout) (T : Nat) : Bool :=
  (allVecs L1.inputs.length).all fun f' => (allVecs L1.inputs.length).all fun f =>
    let s := runX L1 X f' f T
    s.q == emptyQ && s.outs == steadyOuts L1 X f

theorem settles_of_check {L1 : Layout} (hwf : L1.wf = true) {X : XLayout} {T : Nat}
    (hc : checkSettle L1 X T = true) : Settles L1 X T := by
  intro x' x
  obtain ⟨f', hf', e'⟩ := allVecs_complete x' L1.inputs.length
  obtain ⟨f, hf, e⟩ := allVecs_complete x L1.inputs.length
  have hrun : runX L1 X x' x T = runX L1 X f' f T :=
    runX_congr hwf X (fun k hk => (e' k hk).symm) (fun k hk => (e k hk).symm) T
  have hout : steadyOuts L1 X x = steadyOuts L1 X f := steadyOuts_congr hwf X (fun k hk => (e k hk).symm)
  simp only [checkSettle, List.all_eq_true] at hc
  have := hc f' hf' f hf
  simp only [Bool.and_eq_true, beq_iff_eq] at this
  rw [hrun, hout]
  exact this

/-- Executable glitch check of the lamp at position `p`. -/
def checkGlitchFree (L1 : Layout) (X : XLayout) (p T : Nat) : Bool :=
  (allVecs L1.inputs.length).all fun f' => (allVecs L1.inputs.length).all fun f =>
    Tick.monotone (lampTraceX L1 X f' f p T)

theorem lampTraceX_congr {L1 : Layout} (hwf : L1.wf = true) (X : XLayout) {x' y' x y : Inputs}
    (h' : ∀ k, k < L1.inputs.length → x' k = y' k) (h : ∀ k, k < L1.inputs.length → x k = y k)
    (p T : Nat) : lampTraceX L1 X x' x p T = lampTraceX L1 X y' y p T := by
  unfold lampTraceX
  have hs : start L1 X x' = start L1 X y' := by unfold start; rw [topoEval_congr_wf hwf h']
  rw [hs]
  congr 1
  apply List.map_congr_left
  intro k _
  rw [runX_congr hwf X h' h k]

theorem glitchFree_of_check {L1 : Layout} (hwf : L1.wf = true) {X : XLayout} {p T : Nat}
    (hc : checkGlitchFree L1 X p T = true) : GlitchFreeX L1 X p T := by
  intro x' x
  obtain ⟨f', hf', e'⟩ := allVecs_complete x' L1.inputs.length
  obtain ⟨f, hf, e⟩ := allVecs_complete x L1.inputs.length
  rw [lampTraceX_congr hwf X (fun k hk => (e' k hk).symm) (fun k hk => (e k hk).symm)]
  simp only [checkGlitchFree, List.all_eq_true] at hc
  exact hc f' hf' f hf

/-- A concrete run that glitches refutes glitch-freedom. -/
theorem not_glitchFreeX {L1 : Layout} {X : XLayout} {p T : Nat} (x' x : Inputs)
    (h : Tick.monotone (lampTraceX L1 X x' x p T) = false) : ¬ GlitchFreeX L1 X p T :=
  fun hg => by rw [hg x' x] at h; exact Bool.noConfusion h

/-- A concrete run that is not settled after `T` rt refutes the bound. -/
theorem not_settles {L1 : Layout} {X : XLayout} {T : Nat} (x' x : Inputs)
    (h : ((runX L1 X x' x T).q == emptyQ && (runX L1 X x' x T).outs == steadyOuts L1 X x) = false) :
    ¬ Settles L1 X T := by
  intro hs
  have ⟨h1, h2⟩ := hs x' x
  rw [h1, h2] at h
  simp at h

/-! #### Lamps after the settle bound show the spec -/

/-- The outputs (lamps `L1.outIds`) as the exact model shows them, `ns` = its node list. -/
def readX (L1 : Layout) (ns : List Node) (s : XSt) : List Bool :=
  L1.outIds.map (fun i => lit s (posOf ns i))

/-- `T` rt after any input change from any settled state, the lamps read what G1's steady state
reads (and so, with G1's certificate, what the spec says: `readX_spec`). -/
def SettlesRead (L1 : Layout) (ns : List Node) (X : XLayout) (T : Nat) : Prop :=
  ∀ x' x : Inputs, readX L1 ns (runX L1 X x' x T) = L1.read (topoEval x L1.nodes)

def checkRead (L1 : Layout) (ns : List Node) (X : XLayout) (T : Nat) : Bool :=
  (allVecs L1.inputs.length).all fun f' => (allVecs L1.inputs.length).all fun f =>
    readX L1 ns (runX L1 X f' f T) == L1.read (topoEval f L1.nodes)

theorem settlesRead_of_check {L1 : Layout} (hwf : L1.wf = true) {ns : List Node} {X : XLayout}
    {T : Nat} (hc : checkRead L1 ns X T = true) : SettlesRead L1 ns X T := by
  intro x' x
  obtain ⟨f', hf', e'⟩ := allVecs_complete x' L1.inputs.length
  obtain ⟨f, hf, e⟩ := allVecs_complete x L1.inputs.length
  rw [runX_congr hwf X (fun k hk => (e' k hk).symm) (fun k hk => (e k hk).symm) T,
    topoEval_congr_wf hwf (fun k hk => (e k hk).symm)]
  simp only [checkRead, List.all_eq_true] at hc
  exact beq_iff_eq.mp (hc f' hf' f hf)

/-- With G1's certificate: `T` rt after any change the lamps show the spec. -/
theorem readX_spec {L1 : Layout} {S : Spec} {ns : List Node} {X : XLayout} {T : Nat}
    (hS : Implements L1 S) (h : SettlesRead L1 ns X T) (x' x : Inputs) :
    readX L1 ns (runX L1 X x' x T) = S.eval x := by
  rw [h x' x]; exact hS.topoEval x

/-! #### Search helpers (executable; used by tools/lean_tick_exact.py to choose `T` and find
witnesses, never in proofs) -/

/-- First `k ≤ maxT` at which the run `x' → x` is quiet and settled, if any. -/
def settleTime (L1 : Layout) (X : XLayout) (x' x : Inputs) (maxT : Nat) : Option Nat :=
  let want := steadyOuts L1 X x
  let rec go (k : Nat) (s : XSt) : Nat → Option Nat
    | 0 => if s.q == emptyQ && s.outs == want then some k else none
    | fuel + 1 => if s.q == emptyQ && s.outs == want then some k else go (k + 1) (tick X s) fuel
  go 0 (setLevers X L1.inputs.length x (start L1 X x')) maxT

/-- Input vectors 0 … 2^n - 1 (bit k = input k). -/
def codes (n : Nat) : List Nat := List.range (2 ^ n)

/-- Input vector with bit `k` = bit `k` of `v`. -/
def vec (v : Nat) : Inputs := fun k => v.testBit k

/-- The node list is sorted by id (the engine's node order) and holds the G1 layout's nodes. -/
def engineOrder (L1 : Layout) (ns : List Node) : Bool :=
  (ns.map (·.id)).isPerm (L1.nodes.map (·.id)) && ns.isPerm L1.nodes &&
    decide ((ns.map (·.id)).Pairwise (· < ·))

end Redstone.Exact
