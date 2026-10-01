/-
Lists every theorem declared in the given modules together with the axioms it depends on, one
tab-separated line per theorem (`MODULE THEOREM AX,AX,...`, axioms sorted as `#print axioms`
prints them):

  lake env lean --run Tools/AxiomDump.lean Redstone.Steady Generated.xor2__seed ...

Used by tools/lean_axioms.py to generate lean/Audit/*.lean (`#guard_msgs in #print axioms X` for
every theorem) and results/lean_axioms.json. Auxiliary declarations (`match_`, `proof_`, `eq_`,
`_private`, ... : `Name.isInternalDetail`) are skipped; the theorems that use them are listed and
their axioms include everything the auxiliaries need.
-/
import Lean
open Lean

def dump (mods : List String) : CoreM Nat := do
  let env ← getEnv
  let want : NameSet := mods.foldl (fun s m => s.insert m.toName) {}
  let mut n := 0
  for i in [0:env.header.moduleNames.size] do
    let mod := env.header.moduleNames[i]!
    unless want.contains mod do continue
    let md := env.header.moduleData[i]!
    for ci in md.constants do
      match ci with
      | .thmInfo _ =>
        if ci.name.isInternalDetail then continue
        let axs ← collectAxioms ci.name
        IO.println s!"{mod}\t{ci.name}\t{",".intercalate (axs.toList.map toString)}"
        n := n + 1
      | _ => pure ()
  return n

def main (mods : List String) : IO UInt32 := do
  initSearchPath (← findSysroot)
  let env ← importModules (mods.toArray.map fun m => { module := m.toName }) {}
  let ctx : Core.Context := { fileName := "<AxiomDump>", fileMap := default }
  let (n, _) ← (dump mods).toIO ctx { env }
  IO.eprintln s!"{n} theorems in {mods.length} modules"
  return 0
