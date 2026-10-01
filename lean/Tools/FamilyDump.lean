/-
Prints the graph that a Lean generator family produces for size n, as JSON (one line per request):
  lake env lean --run Tools/FamilyDump.lean or 24 and 32 add 15 ...
Used by tools/lean_family.py to compare the Lean generators with `rsv graph` node for node.
-/
import Redstone.FamilyBus
import Redstone.FamilyAdder
import Redstone.FamilyEq
open Redstone Redstone.Family

def kindStr : Kind → String
  | .lever k => s!"lever {k}"
  | .const c => s!"const {c.toNat}"
  | .torch => "torch"
  | .repeater => "repeater"
  | .comparator .compare => "comparator compare"
  | .comparator .subtract => "comparator subtract"
  | .lamp => "lamp"

def jstr (s : String) : String := "\"" ++ s ++ "\""

def nodeJson (m : Node) : String :=
  let es := ", ".intercalate (m.inputs.map fun e => s!"[{e.src}, {e.ss.toNat}, {e.side}]")
  s!"\{\"id\": {m.id}, \"kind\": {jstr (kindStr m.kind)}, \"delay\": {m.delay.toNat}, " ++
    s!"\"fdiode\": {m.fdiode}, \"inputs\": [{es}]}"

def layoutJson (L : Layout) : String :=
  let ns := ", ".intercalate (L.nodes.map nodeJson)
  s!"\{\"inputs\": [{", ".intercalate (L.inputs.map jstr)}], " ++
    s!"\"outputs\": [{", ".intercalate (L.outputs.map jstr)}], " ++
    s!"\"outIds\": [{", ".intercalate (L.outIds.map toString)}], \"nodes\": [{ns}]}"

def gen : String → Nat → Option Layout
  | "or", n => some (OrBus.layout n)
  | "and", n => some (AndBus.layout n)
  | "add", n => some (Adder.layout n)
  | "eq", n => some (EqCmp.layout n)
  | _, _ => none

partial def loop : List String → IO Unit
  | f :: n :: rest => do
    match gen f n.toNat! with
    | some L => IO.println s!"\{\"family\": {jstr f}, \"n\": {n}, \"layout\": {layoutJson L}}"
    | none => throw (IO.userError s!"unknown family {f}")
    loop rest
  | [] => pure ()
  | _ => throw (IO.userError "usage: FamilyDump.lean FAMILY N [FAMILY N ...]")

def main (args : List String) : IO Unit := loop args
