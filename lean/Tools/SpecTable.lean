/-
Truth table of a Lean spec, for tools/check_lean_specs.py:

  lake env lean --run Tools/SpecTable.lean <spec> all          -- every vector 0 … 2^n - 1
  lake env lean --run Tools/SpecTable.lean <spec> <file>       -- vectors listed in <file>, one per line

Prints `PORTS <inputs> -> <outputs>`, then one line `<vector> <out0> <out1> …` per vector, where
bit `k` of the vector is input `k` (the `inputs` order of the spec).
-/
import Redstone.Specs
open Redstone

def main (args : List String) : IO UInt32 := do
  match args with
  | [name, src] =>
    match (Specs.all ++ Specs.parts).find? (·.name == name) with
    | none => IO.eprintln s!"unknown spec {name}"; return 2
    | some S =>
      IO.println s!"PORTS {" ".intercalate S.inputs} -> {" ".intercalate S.outputs}"
      let vs : List Nat ←
        if src == "all" then pure (List.range (2 ^ S.inputs.length))
        else do
          let txt ← IO.FS.readFile src
          pure ((txt.splitOn "\n").filterMap fun l => (String.ofList (l.toList.filter Char.isDigit)).toNat?)
      for v in vs do
        let o := S.eval (fun k => v.testBit k)
        IO.println s!"{v} {" ".intercalate (o.map fun b => if b then "1" else "0")}"
      return 0
  | [] =>
    IO.println s!"SPECS {" ".intercalate ((Specs.all ++ Specs.parts).map (·.name))}"
    return 0
  | _ => IO.eprintln "usage: SpecTable <spec> (all | <file>)"; return 2
