/-
Steady-state semantics of the combinational redstone subset (epoch 0.1).

This file restates `tools/graph2v.py` in Lean, node function by node function. The graph is the
redpiler `CompileGraph` printed by `rsv graph` (IdentifyNodes + InputSearch + ClampWeights, no
optimising passes). Wire nodes are observers only (redpiler links sources straight to consumers),
so they are dropped; every other node keeps its `graph.json` id.

Signal strengths are `BitVec 4`, i.e. exactly the `[3:0]` wires of the Verilog model, with the
same unsigned comparisons and the same (never overflowing) subtraction.
-/
import Std.Tactic.BVDecide

namespace Redstone

/-- Signal strength 0..15 (a `[3:0]` wire in `graph2v.py`). A notation rather than a definition,
so that terms mention `BitVec 4` literally and `bv_decide` recognises every operation on them. -/
scoped notation "Sig" => BitVec 4

/-- graph2v: `sat(x, d) = (x > d) ? x - d : 4'd0`. A link of distance `d` delivers `sat x d`. -/
def sat (x d : Sig) : Sig := if x > d then x - d else 0

/-- graph2v: `mx(x, y) = (x > y) ? x : y`. -/
def mx (x y : Sig) : Sig := if x > y then x else y

inductive CmpMode where
  | compare
  | subtract
  deriving DecidableEq, Repr

/-- Node kinds of the subset. Wires are not nodes of the model (see the header). -/
inductive Kind where
  /-- lever driven by input bit `idx` (position in `graph.json` "inputs", i.e. sorted names) -/
  | lever (idx : Nat)
  /-- constant source (`state.output_strength`) -/
  | const (strength : Sig)
  | torch
  /-- repeater without side inputs (locking is sequential and is rejected) -/
  | repeater
  /-- comparator without `far_input` (container reading is rejected) -/
  | comparator (mode : CmpMode)
  | lamp
  deriving DecidableEq, Repr

/-- An incoming link: source node id, redstone distance `ss` (ClampWeights keeps `ss < 15`),
and whether it enters from the side. -/
structure Edge where
  src : Nat
  ss : Sig
  side : Bool
  deriving DecidableEq, Repr

/-- A node with its `graph.json` id and its incoming links in `graph.json` order.
`delay` (repeaters, 1..4 rt) and `fdiode` ("facing a diode": repeater/comparator whose output
feeds a repeater or comparator; decides MCHPRS tick priority) are used only by the tick-level
model (`Redstone.Tick`); the steady-state semantics ignores them. -/
structure Node where
  id : Nat
  kind : Kind
  inputs : List Edge
  delay : BitVec 3 := 1
  fdiode : Bool := false
  deriving DecidableEq, Repr

/-- Lever assignment: lever `k` is on iff `x k`. -/
abbrev Inputs := Nat → Bool

/-- A value for every node id. -/
abbrev State := Nat → Sig

/-- Strength delivered by a link in state `s`: graph2v `term(e)`. For `ss = 0` graph2v writes the
source itself instead of `sat(n, 0)`; the two agree because `sat x 0 = x`. -/
def deliver (s : State) (e : Edge) : Sig := sat (s e.src) e.ss

/-- graph2v `maxof`: `4'd0` for no links, otherwise `mx(...mx(mx(t0, t1), t2)..., tk)`. -/
def maxOf (s : State) : List Edge → Sig
  | [] => 0
  | e :: es => es.foldl (fun acc e' => mx acc (deliver s e')) (deliver s e)

/-- base (rear) links, in order. -/
def baseLinks (es : List Edge) : List Edge := es.filter (fun e => !e.side)

/-- side links, in order. -/
def sideLinks (es : List Edge) : List Edge := es.filter (fun e => e.side)

/-- The node function of a non-lever node, applied to the strengths its links deliver in `s`.
One line per `rhs` case of graph2v.py. (A lever's value comes from the inputs, see `step`.) -/
def nodeFn (s : State) : Kind → List Edge → Sig
  | .lever _, _ => 0
  | .const c, _ => c
  | .torch, es => if maxOf s es = 0 then 15 else 0
  | .repeater, es => if maxOf s (baseLinks es) ≠ 0 then 15 else 0
  | .comparator .compare, es =>
      if maxOf s (baseLinks es) ≥ maxOf s (sideLinks es) then maxOf s (baseLinks es) else 0
  | .comparator .subtract, es => sat (maxOf s (baseLinks es)) (maxOf s (sideLinks es))
  | .lamp, es => if maxOf s es ≠ 0 then 15 else 0

/-- Value a node must have given the inputs and the values of the other nodes: a lever is
`15 * input`, every other node its node function of its delivered inputs. -/
def step (x : Inputs) (s : State) (n : Node) : Sig :=
  match n.kind with
  | .lever k => if x k then 15 else 0
  | k => nodeFn s k n.inputs

/-- `s` is a steady state of the node list under inputs `x`: every node's value is what its
node function computes from the values it receives. -/
def Steady (x : Inputs) (ns : List Node) (s : State) : Prop :=
  ∀ n ∈ ns, s n.id = step x s n

/-- Ids of a node list. -/
def ids (ns : List Node) : List Nat := ns.map (·.id)

/-- `s` with node `i` set to `v`. -/
def upd (s : State) (i : Nat) (v : Sig) : State := fun j => if j = i then v else s j

/-- Evaluation in the order of the list: start from all zeros, compute each node from the
values computed so far. For a topologically sorted list this is the steady state. -/
def topoEval (x : Inputs) (ns : List Node) : State :=
  ns.foldl (fun s n => upd s n.id (step x s n)) (fun _ => 0)

/-! `#eval` of `topoEval` (used only to replay counterexamples and in differential tests, never
in proofs) would be exponential: the compiler turns the function-valued accumulator into nested
closures that recompute every node on each read. `topoEvalFast` keeps the values in a list
instead; the `csimp` lemma below proves the two equal, so compiled code uses the fast one. -/

/-- Value of node `j` in an (id, value) list, most recent first; 0 if absent. -/
def lookupD (vals : List (Nat × Sig)) (j : Nat) : Sig :=
  match vals.find? (fun p => p.1 == j) with
  | some p => p.2
  | none => 0

def topoEvalFast (x : Inputs) (ns : List Node) : State :=
  lookupD (ns.foldl (fun vals n => (n.id, step x (lookupD vals) n) :: vals) [])

theorem foldl_upd_lookupD (x : Inputs) :
    ∀ (ns : List Node) (vals : List (Nat × Sig)),
      ns.foldl (fun s n => upd s n.id (step x s n)) (lookupD vals) =
        lookupD (ns.foldl (fun vals n => (n.id, step x (lookupD vals) n) :: vals) vals)
  | [], _ => rfl
  | n :: ns, vals => by
    have h : upd (lookupD vals) n.id (step x (lookupD vals) n) =
        lookupD ((n.id, step x (lookupD vals) n) :: vals) := by
      funext j
      simp only [upd, lookupD, List.find?_cons]
      by_cases hj : j = n.id
      · simp [hj]
      · have hb : (n.id == j) = false := by simpa using fun e => hj e.symm
        simp only [hj, hb, if_false]
    simp only [List.foldl_cons, h]
    exact foldl_upd_lookupD x ns _

@[csimp] theorem topoEval_eq_topoEvalFast : @topoEval = @topoEvalFast := by
  funext x ns
  have h0 : (fun _ => (0 : Sig)) = lookupD [] := by funext j; rfl
  simp only [topoEval, topoEvalFast, h0]
  exact foldl_upd_lookupD x ns []

/-- The list is a topological order: ids are distinct and every link comes from a node that
appears earlier. (A graph has such an order iff it is acyclic; `rsv graph` output with a
feedback loop has none, and graph2lean.py rejects it before Lean, like graph2v.py's exit 3.) -/
inductive TopoSorted : List Node → Prop
  | nil : TopoSorted []
  | snoc {ns : List Node} {n : Node} :
      TopoSorted ns → n.id ∉ ids ns → (∀ e ∈ n.inputs, e.src ∈ ids ns) → TopoSorted (ns ++ [n])

/-- Executable check of `TopoSorted` (proved sound in `Redstone.Steady`). `seen` = ids so far. -/
def topoCheck (seen : List Nat) : List Node → Bool
  | [] => true
  | n :: ns =>
      !seen.contains n.id && n.inputs.all (fun e => seen.contains e.src) &&
        topoCheck (n.id :: seen) ns

/-- A concrete layout: the node list (in topological order), the port names as `rsv graph`
prints them (levers and lamps sorted by name) and the lamp node of each output. -/
structure Layout where
  nodes : List Node
  inputs : List String
  outputs : List String
  outIds : List Nat
  deriving Repr

/-- Output `k` is lit iff its lamp node is non-zero (graph2v: `assign o = n<lamp> != 4'd0`). -/
def Layout.read (L : Layout) (s : State) : List Bool := L.outIds.map (fun i => s i != 0)

/-- Structural side conditions (checked by `decide` per layout): levers read an existing input
bit and have no links, repeaters have no side links, each output is a lamp of the graph. -/
def Layout.wf (L : Layout) : Bool :=
  L.nodes.all (fun n =>
    match n.kind with
    | .lever k => decide (k < L.inputs.length) && n.inputs.isEmpty
    | .repeater => n.inputs.all (fun e => !e.side)
    | _ => true) &&
  L.outIds.length == L.outputs.length &&
  L.outIds.all (fun i => L.nodes.any (fun n => n.id == i && n.kind == .lamp))

end Redstone
