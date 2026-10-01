import Lean.Meta.Tactic.Simp.RegisterCommand
/-- Simp set that unfolds a concrete layout's steady-state condition into one bit-vector
equation per node (see `Redstone.Cert`). -/
register_simp_attr rs_simp

/-- Simp set that unfolds the tick model's relational run (see `Redstone.Tick`). -/
register_simp_attr tick_simp
