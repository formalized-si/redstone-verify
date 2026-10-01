/-
Evaluator of the exact tick model (`Redstone.TickExact`), for tools/tick_exact.py:

  lake env lean --run Tools/TickExactRun.lean < cases.jsonl        (or the compiled `tickexact`)

One JSON object per input line:
  {"nodes": [{"id", "kind": "lever"|"const"|"torch"|"repeater"|"comparator"|"lamp",
              "idx", "strength", "mode": "compare"|"subtract", "delay", "fdiode",
              "inputs": [[src, ss, side], ...]}, ...],      -- node list, positions = this order
   "fwd": [[src, [consumer, ...]], ...] | null,             -- null: consumers in list order
   "nIn": n, "init": [strength per node], "seq": [v0, v1, ...], "hold": K}
One JSON line per case: {"trace": [[strength per node] per snapshot]}, snapshots = after the
levers take v0, after each of K ticks, after the levers take v1, ... (as `rsv trace`).
-/
import Lean.Data.Json
import Redstone.TickExact
open Lean Redstone Redstone.Exact

def parseNode (j : Json) : Except String Node := do
  let id ← j.getObjValAs? Nat "id"
  let k ← j.getObjValAs? String "kind"
  let kind ← match k with
    | "lever" => do pure (Kind.lever (← j.getObjValAs? Nat "idx"))
    | "const" => do pure (Kind.const (BitVec.ofNat 4 (← j.getObjValAs? Nat "strength")))
    | "torch" => pure Kind.torch
    | "repeater" => pure Kind.repeater
    | "comparator" => do
        let m ← j.getObjValAs? String "mode"
        pure (Kind.comparator (if m == "subtract" then .subtract else .compare))
    | "lamp" => pure Kind.lamp
    | other => throw s!"unknown kind {other}"
  let ins ← j.getObjValAs? (Array Json) "inputs"
  let inputs ← ins.toList.mapM fun e => do
    let a ← e.getArr?
    let src ← (a.getD 0 Json.null).getNat?
    let ss ← (a.getD 1 Json.null).getNat?
    let side ← (a.getD 2 Json.null).getBool?
    pure ({ src := src, ss := BitVec.ofNat 4 ss, side := side } : Edge)
  let delay := (j.getObjValAs? Nat "delay").toOption.getD 1
  let fd := (j.getObjValAs? Bool "fdiode").toOption.getD false
  pure { id := id, kind := kind, inputs := inputs, delay := BitVec.ofNat 3 delay, fdiode := fd }

/-- Entries appended to the queue between `q0` and `q1` (same slot numbering), as
[[node id, delay, priority], ...] ordered by (delay, priority) then FIFO: the order that matters. -/
def newEntries (L : XLayout) (q0 q1 : List (List (List Nat))) : List Json := Id.run do
  let mut out : List Json := []
  for d in [0:4] do
    for p in [0:4] do
      let a := (q0.getD d []).getD p []
      let b := (q1.getD d []).getD p []
      for i in b.drop a.length do
        out := out ++ [toJson [(L.getD i noNode).id, d + 1, p]]
  return out

/-- `setLevers` one lever at a time, recording what each change scheduled. -/
def loggedLevers (L : XLayout) (nIn : Nat) (x : Inputs) (s0 : XSt) : XSt × List Json := Id.run do
  let mut s := s0
  let mut ev : List Json := []
  for k in [0:nIn] do
    for i in [0:L.length] do
      match (L.getD i noNode).kind with
      | .lever k' =>
          if k' == k then
            let v : Sig := if x k then 15 else 0
            if (s.get i).out != v then
              let s' := setNode L s i v
              ev := ev ++ [Json.mkObj [("use", toJson (L.getD i noNode).id),
                                       ("sched", Json.arr (newEntries L s.q s'.q).toArray)]]
              s := s'
      | _ => pure ()
  return (s, ev)

/-- `tick` one due node at a time, recording what each scheduled. -/
def loggedTick (L : XLayout) (s0 : XSt) : XSt × List Json := Id.run do
  let slot := s0.q.headD emptySlot
  let mut s : XSt := ⟨s0.ns, s0.q.tail ++ [emptySlot]⟩
  let mut ev : List Json := []
  for p in [0:4] do
    for i in slot.getD p [] do
      let s' := tickNode L s i
      ev := ev ++ [Json.mkObj [("fire", toJson (L.getD i noNode).id), ("prio", toJson p),
                               ("sched", Json.arr (newEntries L s.q s'.q).toArray)]]
      s := s'
  return (s, ev)

def runCase (j : Json) : Except String Json := do
  let ns ← (← j.getObjValAs? (Array Json) "nodes").toList.mapM parseNode
  let table (key : String) : Except String Fwd := match j.getObjVal? key with
    | .ok (.arr a) => a.toList.mapM fun p => do
        let src ← (p.getArrVal? 0 >>= Json.getNat?)
        let cs ← (p.getArrVal? 1 >>= Json.getArr?)
        pure (src, ← cs.toList.mapM Json.getNat?)
    | _ => pure (ns.map fun n => (n.id, consumers ns n.id))
  let fw ← table "fwd"
  let fwDn ← match j.getObjVal? "fwdDn" with
    | .ok (.arr _) => table "fwdDn"
    | _ => pure fw
  unless Fwd.complete ns fw && Fwd.complete ns fwDn do throw "forward table does not match the links"
  let nIn ← j.getObjValAs? Nat "nIn"
  let init ← j.getObjValAs? (Array Nat) "init"
  let seq ← j.getObjValAs? (Array Nat) "seq"
  let hold ← j.getObjValAs? Nat "hold"
  let L := compile ns fw fwDn
  let val : Nat → Sig := fun i => BitVec.ofNat 4 (init.getD (posOf ns i) 0)
  let log := (j.getObjValAs? Bool "log").toOption.getD false
  let mut s := settledOf L val
  let mut snaps : Array Json := #[]
  let mut logs : Array Json := #[]
  for v in seq do
    let x : Inputs := fun k => v.testBit k
    if log then
      let (s', ev) := loggedLevers L nIn x s
      unless s' == setLevers L nIn x s do throw "logged lever run differs from setLevers"
      logs := logs.push (Json.arr ev.toArray)
    s := setLevers L nIn x s
    snaps := snaps.push (toJson (s.outs.map (·.toNat)))
    for _ in [0:hold] do
      if log then
        let (s', ev) := loggedTick L s
        unless s' == tick L s do throw "logged tick differs from tick"
        logs := logs.push (Json.arr ev.toArray)
      s := tick L s
      snaps := snaps.push (toJson (s.outs.map (·.toNat)))
  let ids := ns.map (·.id)
  pure (Json.mkObj ([("trace", Json.arr snaps)] ++
    (if log then [("events", Json.arr logs), ("ids", toJson ids)] else [])))

def main : IO UInt32 := do
  let stdin ← IO.getStdin
  let stdout ← IO.getStdout
  repeat
    let line ← stdin.getLine
    if line.isEmpty then break
    if line.all Char.isWhitespace then continue
    let out := match Json.parse line >>= runCase with
      | .ok r => r
      | .error e => Json.mkObj [("error", Json.str e)]
    stdout.putStrLn out.compress
    stdout.flush
  return 0
