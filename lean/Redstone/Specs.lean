/-
Benchmark specifications (circuits/*/spec.v) restated in Lean.

Port convention, the one `rsv graph` uses for levers and lamps: inputs and outputs are sorted by
name as strings (so `i10` comes before `i2`), and input `k` of the list is bit `x k`. `eval x`
lists the outputs in the order of `outputs`.

These definitions are part of the trusted base. tools/check_lean_specs.py cross-checks each one
against its frozen Verilog module (Icarus): exhaustively for ≤ 16 inputs; for the wide OR/AND
specs by a structural comparison plus corner-case and random vectors (see that script).
This file does not depend on the redstone model.
-/
import Redstone.SimpAttr

namespace Redstone

structure Spec where
  /-- module name in `circuits/*/spec.v` -/
  name : String
  /-- input port names, sorted as strings; input `k` is `x k` -/
  inputs : List String
  /-- output port names, sorted as strings -/
  outputs : List String
  eval : (Nat → Bool) → List Bool

namespace Specs

/-- `x 0 || x 1 || … || x (n-1)`. -/
@[rs_simp] def anyN : Nat → (Nat → Bool) → Bool
  | 0, _ => false
  | n + 1, x => anyN n x || x n

/-- `x 0 && x 1 && … && x (n-1)`. -/
@[rs_simp] def allN : Nat → (Nat → Bool) → Bool
  | 0, _ => true
  | n + 1, x => allN n x && x n

def not1 : Spec where
  name := "not1"
  inputs := ["a"]
  outputs := ["y"]
  eval x := let a := x 0; [!a]

def and2 : Spec where
  name := "and2"
  inputs := ["a", "b"]
  outputs := ["y"]
  eval x := let a := x 0; let b := x 1; [a && b]

def nand2 : Spec where
  name := "nand2"
  inputs := ["a", "b"]
  outputs := ["y"]
  eval x := let a := x 0; let b := x 1; [!(a && b)]

def xor2 : Spec where
  name := "xor2"
  inputs := ["a", "b"]
  outputs := ["y"]
  eval x := let a := x 0; let b := x 1; [a ^^ b]

def xnor2 : Spec where
  name := "xnor2"
  inputs := ["a", "b"]
  outputs := ["y"]
  eval x := let a := x 0; let b := x 1; [!(a ^^ b)]

def imply2 : Spec where
  name := "imply2"
  inputs := ["a", "b"]
  outputs := ["y"]
  eval x := let a := x 0; let b := x 1; [!a || b]

/-- `y = s ? b : a` -/
def mux2 : Spec where
  name := "mux2"
  inputs := ["a", "b", "s"]
  outputs := ["y"]
  eval x := let a := x 0; let b := x 1; let s := x 2; [bif s then b else a]

def maj3 : Spec where
  name := "maj3"
  inputs := ["a", "b", "c"]
  outputs := ["y"]
  eval x := let a := x 0; let b := x 1; let c := x 2; [(a && b) || (a && c) || (b && c)]

/-- outputs sorted: `c` (carry), `s` (sum) -/
def half_adder : Spec where
  name := "half_adder"
  inputs := ["a", "b"]
  outputs := ["c", "s"]
  eval x := let a := x 0; let b := x 1; [a && b, a ^^ b]

/-- outputs sorted: `cout`, `s` -/
def full_adder : Spec where
  name := "full_adder"
  inputs := ["a", "b", "cin"]
  outputs := ["cout", "s"]
  eval x :=
    let a := x 0; let b := x 1; let cin := x 2
    [(a && b) || (a && cin) || (b && cin), a ^^ b ^^ cin]

def dec2to4 : Spec where
  name := "dec2to4"
  inputs := ["a0", "a1"]
  outputs := ["y0", "y1", "y2", "y3"]
  eval x :=
    let a0 := x 0; let a1 := x 1
    [!a1 && !a0, !a1 && a0, a1 && !a0, a1 && a0]

/-- ISCAS-85 c17: six 2-input NAND gates. -/
def c17 : Spec where
  name := "c17"
  inputs := ["N1", "N2", "N3", "N6", "N7"]
  outputs := ["N22", "N23"]
  eval x :=
    let N1 := x 0; let N2 := x 1; let N3 := x 2; let N6 := x 3; let N7 := x 4
    let N10 := !(N1 && N3)
    let N11 := !(N3 && N6)
    let N16 := !(N2 && N11)
    let N19 := !(N11 && N7)
    [!(N10 && N16), !(N16 && N19)]

/-! Wide gates. `y` is the OR (AND) of *all* inputs, so the position ↔ name permutation made by
string sorting does not matter: `anyN n x` ranges over every position `0 … n-1`. -/

def or17 : Spec where
  name := "or17"
  inputs := ["i0", "i1", "i10", "i11", "i12", "i13", "i14", "i15", "i16", "i2", "i3", "i4",
    "i5", "i6", "i7", "i8", "i9"]
  outputs := ["y"]
  eval x := [anyN 17 x]

def or24 : Spec where
  name := "or24"
  inputs := ["i0", "i1", "i10", "i11", "i12", "i13", "i14", "i15", "i16", "i17", "i18", "i19",
    "i2", "i20", "i21", "i22", "i23", "i3", "i4", "i5", "i6", "i7", "i8", "i9"]
  outputs := ["y"]
  eval x := [anyN 24 x]

def or32 : Spec where
  name := "or32"
  inputs := ["i0", "i1", "i10", "i11", "i12", "i13", "i14", "i15", "i16", "i17", "i18", "i19",
    "i2", "i20", "i21", "i22", "i23", "i24", "i25", "i26", "i27", "i28", "i29", "i3", "i30",
    "i31", "i4", "i5", "i6", "i7", "i8", "i9"]
  outputs := ["y"]
  eval x := [anyN 32 x]

def and24 : Spec where
  name := "and24"
  inputs := ["i0", "i1", "i10", "i11", "i12", "i13", "i14", "i15", "i16", "i17", "i18", "i19",
    "i2", "i20", "i21", "i22", "i23", "i3", "i4", "i5", "i6", "i7", "i8", "i9"]
  outputs := ["y"]
  eval x := [allN 24 x]

def and32 : Spec where
  name := "and32"
  inputs := ["i0", "i1", "i10", "i11", "i12", "i13", "i14", "i15", "i16", "i17", "i18", "i19",
    "i2", "i20", "i21", "i22", "i23", "i24", "i25", "i26", "i27", "i28", "i29", "i3", "i30",
    "i31", "i4", "i5", "i6", "i7", "i8", "i9"]
  outputs := ["y"]
  eval x := [allN 32 x]

/-! ### Arithmetic specs (circuits added in commit 4aa2b46)

`spec.v` states them on words, e.g. `assign {cout, s14, …, s0} = {a14, …, a0} + {b14, …, b0} + cin`.
The Lean spec is the same `BitVec` expression. `aPos`/`bPos` give the input position of bit `i` of
`a`/`b` (inputs are sorted as strings, so `a10` precedes `a2`), and `outBits` gives the result bit
shown by each output. `Arith.portsOK`, checked by `decide`, ties every position to its port name
(`a<i>`, `b<i>`, `cin`; `s<k>`/`cout`, `eq`, `p<k>`), so the index lists are not trusted. -/

inductive ArithOp where
  | add
  | eq
  | mul
  deriving DecidableEq, Repr

structure Arith where
  name : String
  inputs : List String
  outputs : List String
  op : ArithOp
  /-- operand width -/
  n : Nat
  aPos : List Nat
  bPos : List Nat
  cinPos : Nat := 0
  /-- result bit shown by each output (`cout` = bit `n` of the sum) -/
  outBits : List Nat

/-- The `n`-bit word whose bit `j` is `x (pos[i + j])`. -/
@[rs_simp] def word (x : Nat → Bool) (pos : List Nat) (i : Nat) : (n : Nat) → BitVec n
  | 0 => 0#0
  | n + 1 => (word x pos (i + 1) n).concat (x (pos.getD i 0))

/-- `{cout, s} = a + b + cin` (n + 1 result bits). -/
@[rs_simp] def adder (n : Nat) (aPos bPos : List Nat) (cinPos : Nat) (outBits : List Nat)
    (x : Nat → Bool) : List Bool :=
  let s := (word x aPos 0 n).zeroExtend (n + 1) + (word x bPos 0 n).zeroExtend (n + 1) +
    (BitVec.ofBool (x cinPos)).zeroExtend (n + 1)
  outBits.map s.getLsbD

/-- `eq = (a == b)`. -/
@[rs_simp] def equal (n : Nat) (aPos bPos : List Nat) (x : Nat → Bool) : List Bool :=
  [decide (word x aPos 0 n = word x bPos 0 n)]

/-- `p = a * b` (2n result bits). -/
@[rs_simp] def multiplier (n : Nat) (aPos bPos : List Nat) (outBits : List Nat)
    (x : Nat → Bool) : List Bool :=
  let p := (word x aPos 0 n).zeroExtend (2 * n) * (word x bPos 0 n).zeroExtend (2 * n)
  outBits.map p.getLsbD

@[rs_simp] def Arith.eval (A : Arith) : (Nat → Bool) → List Bool :=
  match A.op with
  | .add => adder A.n A.aPos A.bPos A.cinPos A.outBits
  | .eq => equal A.n A.aPos A.bPos
  | .mul => multiplier A.n A.aPos A.bPos A.outBits

@[rs_simp] def Arith.toSpec (A : Arith) : Spec :=
  { name := A.name, inputs := A.inputs, outputs := A.outputs, eval := A.eval }

/-- `p0 … p(n-1)` -/
def bitNames (p : String) (n : Nat) : List String := (List.range n).map (fun i => p ++ toString i)

def Arith.outName (A : Arith) (k : Nat) : String :=
  match A.op with
  | .add => if k = A.n then "cout" else "s" ++ toString k
  | .eq => "eq"
  | .mul => "p" ++ toString k

/-- Positions ↔ port names: `inputs[aPos[i]] = "a<i>"`, `inputs[bPos[i]] = "b<i>"`,
`inputs[cinPos] = "cin"` (adders), `outputs[k]` names result bit `outBits[k]`, and there are no
other inputs. -/
def Arith.portsOK (A : Arith) : Bool :=
  A.aPos.map (A.inputs.getD · "") == bitNames "a" A.n &&
  A.bPos.map (A.inputs.getD · "") == bitNames "b" A.n &&
  (A.op != .add || A.inputs.getD A.cinPos "" == "cin") &&
  A.inputs.length == 2 * A.n + (if A.op = .add then 1 else 0) &&
  A.outputs == A.outBits.map A.outName &&
  (A.op != .eq || A.outBits == [0])

/-- `{cout, s} = a + b + cin`, 4-bit words. -/
@[rs_simp] def add4A : Arith where
  name := "add4"
  inputs := ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3", "cin"]
  outputs := ["cout", "s0", "s1", "s2", "s3"]
  op := .add
  n := 4
  aPos := [0, 1, 2, 3]
  bPos := [4, 5, 6, 7]
  cinPos := 8
  outBits := [4, 0, 1, 2, 3]

def add4 : Spec := add4A.toSpec
theorem add4A_ports : add4A.portsOK = true := by decide

/-- `{cout, s} = a + b + cin`, 8-bit words. -/
@[rs_simp] def add8A : Arith where
  name := "add8"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "b0", "b1", "b2", "b3", "b4", "b5",
    "b6", "b7", "cin"]
  outputs := ["cout", "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7"]
  op := .add
  n := 8
  aPos := [0, 1, 2, 3, 4, 5, 6, 7]
  bPos := [8, 9, 10, 11, 12, 13, 14, 15]
  cinPos := 16
  outBits := [8, 0, 1, 2, 3, 4, 5, 6, 7]

def add8 : Spec := add8A.toSpec
theorem add8A_ports : add8A.portsOK = true := by decide

/-- `{cout, s} = a + b + cin`, 12-bit words. -/
@[rs_simp] def add12A : Arith where
  name := "add12"
  inputs := ["a0", "a1", "a10", "a11", "a2", "a3", "a4", "a5", "a6", "a7", "a8", "a9", "b0", "b1",
    "b10", "b11", "b2", "b3", "b4", "b5", "b6", "b7", "b8", "b9", "cin"]
  outputs := ["cout", "s0", "s1", "s10", "s11", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9"]
  op := .add
  n := 12
  aPos := [0, 1, 4, 5, 6, 7, 8, 9, 10, 11, 2, 3]
  bPos := [12, 13, 16, 17, 18, 19, 20, 21, 22, 23, 14, 15]
  cinPos := 24
  outBits := [12, 0, 1, 10, 11, 2, 3, 4, 5, 6, 7, 8, 9]

def add12 : Spec := add12A.toSpec
theorem add12A_ports : add12A.portsOK = true := by decide

/-- `{cout, s} = a + b + cin`, 15-bit words. -/
@[rs_simp] def add15A : Arith where
  name := "add15"
  inputs := ["a0", "a1", "a10", "a11", "a12", "a13", "a14", "a2", "a3", "a4", "a5", "a6", "a7", "a8",
    "a9", "b0", "b1", "b10", "b11", "b12", "b13", "b14", "b2", "b3", "b4", "b5", "b6",
    "b7", "b8", "b9", "cin"]
  outputs := ["cout", "s0", "s1", "s10", "s11", "s12", "s13", "s14", "s2", "s3", "s4", "s5", "s6",
    "s7", "s8", "s9"]
  op := .add
  n := 15
  aPos := [0, 1, 7, 8, 9, 10, 11, 12, 13, 14, 2, 3, 4, 5, 6]
  bPos := [15, 16, 22, 23, 24, 25, 26, 27, 28, 29, 17, 18, 19, 20, 21]
  cinPos := 30
  outBits := [15, 0, 1, 10, 11, 12, 13, 14, 2, 3, 4, 5, 6, 7, 8, 9]

def add15 : Spec := add15A.toSpec
theorem add15A_ports : add15A.portsOK = true := by decide

/-- `eq = (a == b)`, 8-bit words. -/
@[rs_simp] def eq8A : Arith where
  name := "eq8"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "b0", "b1", "b2", "b3", "b4", "b5",
    "b6", "b7"]
  outputs := ["eq"]
  op := .eq
  n := 8
  aPos := [0, 1, 2, 3, 4, 5, 6, 7]
  bPos := [8, 9, 10, 11, 12, 13, 14, 15]
  outBits := [0]

def eq8 : Spec := eq8A.toSpec
theorem eq8A_ports : eq8A.portsOK = true := by decide

/-- `eq = (a == b)`, 12-bit words. -/
@[rs_simp] def eq12A : Arith where
  name := "eq12"
  inputs := ["a0", "a1", "a10", "a11", "a2", "a3", "a4", "a5", "a6", "a7", "a8", "a9", "b0", "b1",
    "b10", "b11", "b2", "b3", "b4", "b5", "b6", "b7", "b8", "b9"]
  outputs := ["eq"]
  op := .eq
  n := 12
  aPos := [0, 1, 4, 5, 6, 7, 8, 9, 10, 11, 2, 3]
  bPos := [12, 13, 16, 17, 18, 19, 20, 21, 22, 23, 14, 15]
  outBits := [0]

def eq12 : Spec := eq12A.toSpec
theorem eq12A_ports : eq12A.portsOK = true := by decide

/-- `eq = (a == b)`, 16-bit words. -/
@[rs_simp] def eq16A : Arith where
  name := "eq16"
  inputs := ["a0", "a1", "a10", "a11", "a12", "a13", "a14", "a15", "a2", "a3", "a4", "a5", "a6",
    "a7", "a8", "a9", "b0", "b1", "b10", "b11", "b12", "b13", "b14", "b15", "b2", "b3",
    "b4", "b5", "b6", "b7", "b8", "b9"]
  outputs := ["eq"]
  op := .eq
  n := 16
  aPos := [0, 1, 8, 9, 10, 11, 12, 13, 14, 15, 2, 3, 4, 5, 6, 7]
  bPos := [16, 17, 24, 25, 26, 27, 28, 29, 30, 31, 18, 19, 20, 21, 22, 23]
  outBits := [0]

def eq16 : Spec := eq16A.toSpec
theorem eq16A_ports : eq16A.portsOK = true := by decide

/-- `p = a * b`, 2-bit words, 4-bit product. -/
@[rs_simp] def mul2A : Arith where
  name := "mul2"
  inputs := ["a0", "a1", "b0", "b1"]
  outputs := ["p0", "p1", "p2", "p3"]
  op := .mul
  n := 2
  aPos := [0, 1]
  bPos := [2, 3]
  outBits := [0, 1, 2, 3]

def mul2 : Spec := mul2A.toSpec
theorem mul2A_ports : mul2A.portsOK = true := by decide

/-- `p = a * b`, 3-bit words, 6-bit product. -/
@[rs_simp] def mul3A : Arith where
  name := "mul3"
  inputs := ["a0", "a1", "a2", "b0", "b1", "b2"]
  outputs := ["p0", "p1", "p2", "p3", "p4", "p5"]
  op := .mul
  n := 3
  aPos := [0, 1, 2]
  bPos := [3, 4, 5]
  outBits := [0, 1, 2, 3, 4, 5]

def mul3 : Spec := mul3A.toSpec
theorem mul3A_ports : mul3A.portsOK = true := by decide

/-! Locality: a spec reads only its `inputs.length` input bits. Needed to turn a finite check
over all input vectors (`Redstone.implements_of_check`) into a statement about all `x`. -/

/-- `S.eval` depends only on the bits `x 0 … x (n-1)`, `n = S.inputs.length`. -/
def _root_.Redstone.Spec.Local (S : Spec) : Prop :=
  ∀ x y : Nat → Bool, (∀ k, k < S.inputs.length → x k = y k) → S.eval x = S.eval y

/-- `spec_local S`: rewrite every `x k` (literal `k < n`) of `S.eval x` into `y k`. -/
macro "spec_local " s:ident : tactic => `(tactic| (
  unfold Redstone.Spec.Local
  intro x y h
  simp only [$s:ident, rs_simp, List.getD_cons_zero, List.getD_cons_succ, BitVec.concat] at h ⊢
  simp (disch := decide) only [h]))

/-- All benchmark specs (used by tools/check_lean_specs.py). -/
def all : List Spec :=
  [not1, and2, nand2, xor2, xnor2, imply2, mux2, maj3, half_adder, full_adder, dec2to4, c17,
    or17, or24, or32, and24, and32, add4, add8, add12, add15, eq8, eq12, eq16, mul2, mul3]

theorem not1_local : not1.Local := by spec_local not1
theorem and2_local : and2.Local := by spec_local and2
theorem nand2_local : nand2.Local := by spec_local nand2
theorem xor2_local : xor2.Local := by spec_local xor2
theorem xnor2_local : xnor2.Local := by spec_local xnor2
theorem imply2_local : imply2.Local := by spec_local imply2
theorem mux2_local : mux2.Local := by spec_local mux2
theorem maj3_local : maj3.Local := by spec_local maj3
theorem half_adder_local : half_adder.Local := by spec_local half_adder
theorem full_adder_local : full_adder.Local := by spec_local full_adder
theorem dec2to4_local : dec2to4.Local := by spec_local dec2to4
theorem c17_local : c17.Local := by spec_local c17
theorem or17_local : or17.Local := by spec_local or17
theorem or24_local : or24.Local := by spec_local or24
theorem or32_local : or32.Local := by spec_local or32
theorem and24_local : and24.Local := by spec_local and24
theorem and32_local : and32.Local := by spec_local and32
theorem add4_local : add4.Local := by spec_local add4
theorem eq8_local : eq8.Local := by spec_local eq8
theorem mul2_local : mul2.Local := by spec_local mul2
theorem mul3_local : mul3.Local := by spec_local mul3

/-! Sanity facts about the wide specs, proved (not tested): -/

theorem anyN_iff (n : Nat) (x : Nat → Bool) : anyN n x = true ↔ ∃ k, k < n ∧ x k = true := by
  induction n with
  | zero => simp [anyN]
  | succ n ih =>
    simp only [anyN, Bool.or_eq_true, ih]
    constructor
    · rintro (⟨k, hk, hx⟩ | hx)
      · exact ⟨k, Nat.lt_succ_of_lt hk, hx⟩
      · exact ⟨n, Nat.lt_succ_self n, hx⟩
    · rintro ⟨k, hk, hx⟩
      rcases Nat.lt_succ_iff_lt_or_eq.mp hk with hk | rfl
      · exact Or.inl ⟨k, hk, hx⟩
      · exact Or.inr hx

theorem allN_iff (n : Nat) (x : Nat → Bool) : allN n x = true ↔ ∀ k, k < n → x k = true := by
  induction n with
  | zero => simp [allN]
  | succ n ih =>
    simp only [allN, Bool.and_eq_true, ih]
    constructor
    · rintro ⟨h, hx⟩ k hk
      rcases Nat.lt_succ_iff_lt_or_eq.mp hk with hk | rfl
      · exact h k hk
      · exact hx
    · intro h
      exact ⟨fun k hk => h k (Nat.lt_succ_of_lt hk), h n (Nat.lt_succ_self n)⟩

/-- Each wide spec has as many distinct input names as its gate width. -/
theorem wide_ports :
    or17.inputs.length = 17 ∧ or24.inputs.length = 24 ∧ or32.inputs.length = 32 ∧
    and24.inputs.length = 24 ∧ and32.inputs.length = 32 := by
  simp [or17, or24, or32, and24, and32]

end Specs
end Redstone

/-! ## Hard-miter specs (appended; generated by `tools/gen_hard.py lean`)

Specs whose architecture differs from the layouts they are checked against (carry-lookahead and
Kogge-Stone adders against the ripple layouts, Wallace-tree multipliers against the array layouts),
the `*` specs mul4..mul8 in the `Arith` form of `mul3`, and the array-structured control specs. Each
non-`Arith` definition mirrors its `circuits/<name>/spec.v` wire by wire (one `let` per Verilog wire,
same operators), so that `bv_decide` faces the same architecture as the Yosys path.
`tools/check_lean_specs.py` compares them with the Verilog (exhaustive up to 16 inputs, sampled above).
-/

namespace Redstone
namespace Specs

/-- `p = a * b`, 4-bit words, 8-bit product. -/
@[rs_simp] def mul4A : Arith where
  name := "mul4"
  inputs := ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3"]
  outputs := ["p0", "p1", "p2", "p3", "p4", "p5", "p6", "p7"]
  op := .mul
  n := 4
  aPos := [0, 1, 2, 3]
  bPos := [4, 5, 6, 7]
  outBits := [0, 1, 2, 3, 4, 5, 6, 7]

def mul4 : Spec := mul4A.toSpec
theorem mul4A_ports : mul4A.portsOK = true := by decide

/-- `p = a * b`, 5-bit words, 10-bit product. -/
@[rs_simp] def mul5A : Arith where
  name := "mul5"
  inputs := ["a0", "a1", "a2", "a3", "a4", "b0", "b1", "b2", "b3", "b4"]
  outputs := ["p0", "p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"]
  op := .mul
  n := 5
  aPos := [0, 1, 2, 3, 4]
  bPos := [5, 6, 7, 8, 9]
  outBits := [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]

def mul5 : Spec := mul5A.toSpec
theorem mul5A_ports : mul5A.portsOK = true := by decide

/-- `p = a * b`, 6-bit words, 12-bit product. -/
@[rs_simp] def mul6A : Arith where
  name := "mul6"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "b0", "b1", "b2", "b3", "b4", "b5"]
  outputs := ["p0", "p1", "p10", "p11", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"]
  op := .mul
  n := 6
  aPos := [0, 1, 2, 3, 4, 5]
  bPos := [6, 7, 8, 9, 10, 11]
  outBits := [0, 1, 10, 11, 2, 3, 4, 5, 6, 7, 8, 9]

def mul6 : Spec := mul6A.toSpec
theorem mul6A_ports : mul6A.portsOK = true := by decide

/-- `p = a * b`, 7-bit words, 14-bit product. -/
@[rs_simp] def mul7A : Arith where
  name := "mul7"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "b0", "b1", "b2", "b3", "b4", "b5", "b6"]
  outputs := ["p0", "p1", "p10", "p11", "p12", "p13", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"]
  op := .mul
  n := 7
  aPos := [0, 1, 2, 3, 4, 5, 6]
  bPos := [7, 8, 9, 10, 11, 12, 13]
  outBits := [0, 1, 10, 11, 12, 13, 2, 3, 4, 5, 6, 7, 8, 9]

def mul7 : Spec := mul7A.toSpec
theorem mul7A_ports : mul7A.portsOK = true := by decide

/-- `p = a * b`, 8-bit words, 16-bit product. -/
@[rs_simp] def mul8A : Arith where
  name := "mul8"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "b0", "b1", "b2", "b3", "b4", "b5", "b6", "b7"]
  outputs := ["p0", "p1", "p10", "p11", "p12", "p13", "p14", "p15", "p2", "p3", "p4", "p5", "p6", "p7",
    "p8", "p9"]
  op := .mul
  n := 8
  aPos := [0, 1, 2, 3, 4, 5, 6, 7]
  bPos := [8, 9, 10, 11, 12, 13, 14, 15]
  outBits := [0, 1, 10, 11, 12, 13, 14, 15, 2, 3, 4, 5, 6, 7, 8, 9]

def mul8 : Spec := mul8A.toSpec
theorem mul8A_ports : mul8A.portsOK = true := by decide

/-- `{cout, s} = a + b + cin` as a 4-bit carry-lookahead adder (4-bit groups, two-level lookahead), explicit gates (tools/gen_hard.py; mirrors `circuits/add4_cla/spec.v`). -/
def add4_cla : Spec where
  name := "add4_cla"
  inputs := ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3", "cin"]
  outputs := ["cout", "s0", "s1", "s2", "s3"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let b0 := x 4
    let b1 := x 5
    let b2 := x 6
    let b3 := x 7
    let cin := x 8
    let g0 := a0 && b0
    let p0 := a0 ^^ b0
    let g1 := a1 && b1
    let p1 := a1 ^^ b1
    let g2 := a2 && b2
    let p2 := a2 ^^ b2
    let g3 := a3 && b3
    let p3 := a3 ^^ b3
    let GG0 := (g0 && p1 && p2 && p3) || (g1 && p2 && p3) || (g2 && p3) || g3
    let PG0 := p0 && p1 && p2 && p3
    let CG1 := GG0 || (PG0 && cin)
    let c1 := g0 || (p0 && cin)
    let c2 := (g0 && p1) || g1 || (p0 && p1 && cin)
    let c3 := (g0 && p1 && p2) || (g1 && p2) || g2 || (p0 && p1 && p2 && cin)
    [CG1, p0 ^^ cin, p1 ^^ c1, p2 ^^ c2, p3 ^^ c3]

/-- `{cout, s} = a + b + cin` as a 4-bit Kogge-Stone parallel-prefix adder, explicit gates (tools/gen_hard.py; mirrors `circuits/add4_ks/spec.v`). -/
def add4_ks : Spec where
  name := "add4_ks"
  inputs := ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3", "cin"]
  outputs := ["cout", "s0", "s1", "s2", "s3"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let b0 := x 4
    let b1 := x 5
    let b2 := x 6
    let b3 := x 7
    let cin := x 8
    let g0 := a0 && b0
    let p0 := a0 ^^ b0
    let g1 := a1 && b1
    let p1 := a1 ^^ b1
    let g2 := a2 && b2
    let p2 := a2 ^^ b2
    let g3 := a3 && b3
    let p3 := a3 ^^ b3
    let gc0 := p0 && cin
    let G0_0 := g0 || gc0
    let t1_1 := p1 && G0_0
    let G1_1 := g1 || t1_1
    let t1_2 := p2 && g1
    let G1_2 := g2 || t1_2
    let P1_2 := p2 && p1
    let t1_3 := p3 && g2
    let G1_3 := g3 || t1_3
    let P1_3 := p3 && p2
    let t2_2 := P1_2 && G0_0
    let G2_2 := G1_2 || t2_2
    let t2_3 := P1_3 && G1_1
    let G2_3 := G1_3 || t2_3
    [G2_3, p0 ^^ cin, p1 ^^ G0_0, p2 ^^ G1_1, p3 ^^ G2_2]

/-- `{cout, s} = a + b + cin` as a 8-bit carry-lookahead adder (4-bit groups, two-level lookahead), explicit gates (tools/gen_hard.py; mirrors `circuits/add8_cla/spec.v`). -/
def add8_cla : Spec where
  name := "add8_cla"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "b0", "b1", "b2", "b3", "b4", "b5", "b6",
    "b7", "cin"]
  outputs := ["cout", "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let a5 := x 5
    let a6 := x 6
    let a7 := x 7
    let b0 := x 8
    let b1 := x 9
    let b2 := x 10
    let b3 := x 11
    let b4 := x 12
    let b5 := x 13
    let b6 := x 14
    let b7 := x 15
    let cin := x 16
    let g0 := a0 && b0
    let p0 := a0 ^^ b0
    let g1 := a1 && b1
    let p1 := a1 ^^ b1
    let g2 := a2 && b2
    let p2 := a2 ^^ b2
    let g3 := a3 && b3
    let p3 := a3 ^^ b3
    let g4 := a4 && b4
    let p4 := a4 ^^ b4
    let g5 := a5 && b5
    let p5 := a5 ^^ b5
    let g6 := a6 && b6
    let p6 := a6 ^^ b6
    let g7 := a7 && b7
    let p7 := a7 ^^ b7
    let GG0 := (g0 && p1 && p2 && p3) || (g1 && p2 && p3) || (g2 && p3) || g3
    let PG0 := p0 && p1 && p2 && p3
    let GG1 := (g4 && p5 && p6 && p7) || (g5 && p6 && p7) || (g6 && p7) || g7
    let PG1 := p4 && p5 && p6 && p7
    let CG1 := GG0 || (PG0 && cin)
    let CG2 := (GG0 && PG1) || GG1 || (PG0 && PG1 && cin)
    let c1 := g0 || (p0 && cin)
    let c2 := (g0 && p1) || g1 || (p0 && p1 && cin)
    let c3 := (g0 && p1 && p2) || (g1 && p2) || g2 || (p0 && p1 && p2 && cin)
    let c5 := g4 || (p4 && CG1)
    let c6 := (g4 && p5) || g5 || (p4 && p5 && CG1)
    let c7 := (g4 && p5 && p6) || (g5 && p6) || g6 || (p4 && p5 && p6 && CG1)
    [CG2, p0 ^^ cin, p1 ^^ c1, p2 ^^ c2, p3 ^^ c3, p4 ^^ CG1, p5 ^^ c5, p6 ^^ c6, p7 ^^ c7]

/-- `{cout, s} = a + b + cin` as a 8-bit Kogge-Stone parallel-prefix adder, explicit gates (tools/gen_hard.py; mirrors `circuits/add8_ks/spec.v`). -/
def add8_ks : Spec where
  name := "add8_ks"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "b0", "b1", "b2", "b3", "b4", "b5", "b6",
    "b7", "cin"]
  outputs := ["cout", "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let a5 := x 5
    let a6 := x 6
    let a7 := x 7
    let b0 := x 8
    let b1 := x 9
    let b2 := x 10
    let b3 := x 11
    let b4 := x 12
    let b5 := x 13
    let b6 := x 14
    let b7 := x 15
    let cin := x 16
    let g0 := a0 && b0
    let p0 := a0 ^^ b0
    let g1 := a1 && b1
    let p1 := a1 ^^ b1
    let g2 := a2 && b2
    let p2 := a2 ^^ b2
    let g3 := a3 && b3
    let p3 := a3 ^^ b3
    let g4 := a4 && b4
    let p4 := a4 ^^ b4
    let g5 := a5 && b5
    let p5 := a5 ^^ b5
    let g6 := a6 && b6
    let p6 := a6 ^^ b6
    let g7 := a7 && b7
    let p7 := a7 ^^ b7
    let gc0 := p0 && cin
    let G0_0 := g0 || gc0
    let t1_1 := p1 && G0_0
    let G1_1 := g1 || t1_1
    let t1_2 := p2 && g1
    let G1_2 := g2 || t1_2
    let P1_2 := p2 && p1
    let t1_3 := p3 && g2
    let G1_3 := g3 || t1_3
    let P1_3 := p3 && p2
    let t1_4 := p4 && g3
    let G1_4 := g4 || t1_4
    let P1_4 := p4 && p3
    let t1_5 := p5 && g4
    let G1_5 := g5 || t1_5
    let P1_5 := p5 && p4
    let t1_6 := p6 && g5
    let G1_6 := g6 || t1_6
    let P1_6 := p6 && p5
    let t1_7 := p7 && g6
    let G1_7 := g7 || t1_7
    let P1_7 := p7 && p6
    let t2_2 := P1_2 && G0_0
    let G2_2 := G1_2 || t2_2
    let t2_3 := P1_3 && G1_1
    let G2_3 := G1_3 || t2_3
    let t2_4 := P1_4 && G1_2
    let G2_4 := G1_4 || t2_4
    let P2_4 := P1_4 && P1_2
    let t2_5 := P1_5 && G1_3
    let G2_5 := G1_5 || t2_5
    let P2_5 := P1_5 && P1_3
    let t2_6 := P1_6 && G1_4
    let G2_6 := G1_6 || t2_6
    let P2_6 := P1_6 && P1_4
    let t2_7 := P1_7 && G1_5
    let G2_7 := G1_7 || t2_7
    let P2_7 := P1_7 && P1_5
    let t3_4 := P2_4 && G0_0
    let G3_4 := G2_4 || t3_4
    let t3_5 := P2_5 && G1_1
    let G3_5 := G2_5 || t3_5
    let t3_6 := P2_6 && G2_2
    let G3_6 := G2_6 || t3_6
    let t3_7 := P2_7 && G2_3
    let G3_7 := G2_7 || t3_7
    [G3_7, p0 ^^ cin, p1 ^^ G0_0, p2 ^^ G1_1, p3 ^^ G2_2, p4 ^^ G2_3, p5 ^^ G3_4, p6 ^^ G3_5, p7 ^^ G3_6]

/-- `{cout, s} = a + b + cin` as a 12-bit carry-lookahead adder (4-bit groups, two-level lookahead), explicit gates (tools/gen_hard.py; mirrors `circuits/add12_cla/spec.v`). -/
def add12_cla : Spec where
  name := "add12_cla"
  inputs := ["a0", "a1", "a10", "a11", "a2", "a3", "a4", "a5", "a6", "a7", "a8", "a9", "b0", "b1", "b10",
    "b11", "b2", "b3", "b4", "b5", "b6", "b7", "b8", "b9", "cin"]
  outputs := ["cout", "s0", "s1", "s10", "s11", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a10 := x 2
    let a11 := x 3
    let a2 := x 4
    let a3 := x 5
    let a4 := x 6
    let a5 := x 7
    let a6 := x 8
    let a7 := x 9
    let a8 := x 10
    let a9 := x 11
    let b0 := x 12
    let b1 := x 13
    let b10 := x 14
    let b11 := x 15
    let b2 := x 16
    let b3 := x 17
    let b4 := x 18
    let b5 := x 19
    let b6 := x 20
    let b7 := x 21
    let b8 := x 22
    let b9 := x 23
    let cin := x 24
    let g0 := a0 && b0
    let p0 := a0 ^^ b0
    let g1 := a1 && b1
    let p1 := a1 ^^ b1
    let g2 := a2 && b2
    let p2 := a2 ^^ b2
    let g3 := a3 && b3
    let p3 := a3 ^^ b3
    let g4 := a4 && b4
    let p4 := a4 ^^ b4
    let g5 := a5 && b5
    let p5 := a5 ^^ b5
    let g6 := a6 && b6
    let p6 := a6 ^^ b6
    let g7 := a7 && b7
    let p7 := a7 ^^ b7
    let g8 := a8 && b8
    let p8 := a8 ^^ b8
    let g9 := a9 && b9
    let p9 := a9 ^^ b9
    let g10 := a10 && b10
    let p10 := a10 ^^ b10
    let g11 := a11 && b11
    let p11 := a11 ^^ b11
    let GG0 := (g0 && p1 && p2 && p3) || (g1 && p2 && p3) || (g2 && p3) || g3
    let PG0 := p0 && p1 && p2 && p3
    let GG1 := (g4 && p5 && p6 && p7) || (g5 && p6 && p7) || (g6 && p7) || g7
    let PG1 := p4 && p5 && p6 && p7
    let GG2 := (g8 && p9 && p10 && p11) || (g9 && p10 && p11) || (g10 && p11) || g11
    let PG2 := p8 && p9 && p10 && p11
    let CG1 := GG0 || (PG0 && cin)
    let CG2 := (GG0 && PG1) || GG1 || (PG0 && PG1 && cin)
    let CG3 := (GG0 && PG1 && PG2) || (GG1 && PG2) || GG2 || (PG0 && PG1 && PG2 && cin)
    let c1 := g0 || (p0 && cin)
    let c2 := (g0 && p1) || g1 || (p0 && p1 && cin)
    let c3 := (g0 && p1 && p2) || (g1 && p2) || g2 || (p0 && p1 && p2 && cin)
    let c5 := g4 || (p4 && CG1)
    let c6 := (g4 && p5) || g5 || (p4 && p5 && CG1)
    let c7 := (g4 && p5 && p6) || (g5 && p6) || g6 || (p4 && p5 && p6 && CG1)
    let c9 := g8 || (p8 && CG2)
    let c10 := (g8 && p9) || g9 || (p8 && p9 && CG2)
    let c11 := (g8 && p9 && p10) || (g9 && p10) || g10 || (p8 && p9 && p10 && CG2)
    [CG3, p0 ^^ cin, p1 ^^ c1, p10 ^^ c10, p11 ^^ c11, p2 ^^ c2, p3 ^^ c3, p4 ^^ CG1, p5 ^^ c5, p6 ^^ c6, p7 ^^ c7, p8 ^^ CG2, p9 ^^ c9]

/-- `{cout, s} = a + b + cin` as a 12-bit Kogge-Stone parallel-prefix adder, explicit gates (tools/gen_hard.py; mirrors `circuits/add12_ks/spec.v`). -/
def add12_ks : Spec where
  name := "add12_ks"
  inputs := ["a0", "a1", "a10", "a11", "a2", "a3", "a4", "a5", "a6", "a7", "a8", "a9", "b0", "b1", "b10",
    "b11", "b2", "b3", "b4", "b5", "b6", "b7", "b8", "b9", "cin"]
  outputs := ["cout", "s0", "s1", "s10", "s11", "s2", "s3", "s4", "s5", "s6", "s7", "s8", "s9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a10 := x 2
    let a11 := x 3
    let a2 := x 4
    let a3 := x 5
    let a4 := x 6
    let a5 := x 7
    let a6 := x 8
    let a7 := x 9
    let a8 := x 10
    let a9 := x 11
    let b0 := x 12
    let b1 := x 13
    let b10 := x 14
    let b11 := x 15
    let b2 := x 16
    let b3 := x 17
    let b4 := x 18
    let b5 := x 19
    let b6 := x 20
    let b7 := x 21
    let b8 := x 22
    let b9 := x 23
    let cin := x 24
    let g0 := a0 && b0
    let p0 := a0 ^^ b0
    let g1 := a1 && b1
    let p1 := a1 ^^ b1
    let g2 := a2 && b2
    let p2 := a2 ^^ b2
    let g3 := a3 && b3
    let p3 := a3 ^^ b3
    let g4 := a4 && b4
    let p4 := a4 ^^ b4
    let g5 := a5 && b5
    let p5 := a5 ^^ b5
    let g6 := a6 && b6
    let p6 := a6 ^^ b6
    let g7 := a7 && b7
    let p7 := a7 ^^ b7
    let g8 := a8 && b8
    let p8 := a8 ^^ b8
    let g9 := a9 && b9
    let p9 := a9 ^^ b9
    let g10 := a10 && b10
    let p10 := a10 ^^ b10
    let g11 := a11 && b11
    let p11 := a11 ^^ b11
    let gc0 := p0 && cin
    let G0_0 := g0 || gc0
    let t1_1 := p1 && G0_0
    let G1_1 := g1 || t1_1
    let t1_2 := p2 && g1
    let G1_2 := g2 || t1_2
    let P1_2 := p2 && p1
    let t1_3 := p3 && g2
    let G1_3 := g3 || t1_3
    let P1_3 := p3 && p2
    let t1_4 := p4 && g3
    let G1_4 := g4 || t1_4
    let P1_4 := p4 && p3
    let t1_5 := p5 && g4
    let G1_5 := g5 || t1_5
    let P1_5 := p5 && p4
    let t1_6 := p6 && g5
    let G1_6 := g6 || t1_6
    let P1_6 := p6 && p5
    let t1_7 := p7 && g6
    let G1_7 := g7 || t1_7
    let P1_7 := p7 && p6
    let t1_8 := p8 && g7
    let G1_8 := g8 || t1_8
    let P1_8 := p8 && p7
    let t1_9 := p9 && g8
    let G1_9 := g9 || t1_9
    let P1_9 := p9 && p8
    let t1_10 := p10 && g9
    let G1_10 := g10 || t1_10
    let P1_10 := p10 && p9
    let t1_11 := p11 && g10
    let G1_11 := g11 || t1_11
    let P1_11 := p11 && p10
    let t2_2 := P1_2 && G0_0
    let G2_2 := G1_2 || t2_2
    let t2_3 := P1_3 && G1_1
    let G2_3 := G1_3 || t2_3
    let t2_4 := P1_4 && G1_2
    let G2_4 := G1_4 || t2_4
    let P2_4 := P1_4 && P1_2
    let t2_5 := P1_5 && G1_3
    let G2_5 := G1_5 || t2_5
    let P2_5 := P1_5 && P1_3
    let t2_6 := P1_6 && G1_4
    let G2_6 := G1_6 || t2_6
    let P2_6 := P1_6 && P1_4
    let t2_7 := P1_7 && G1_5
    let G2_7 := G1_7 || t2_7
    let P2_7 := P1_7 && P1_5
    let t2_8 := P1_8 && G1_6
    let G2_8 := G1_8 || t2_8
    let P2_8 := P1_8 && P1_6
    let t2_9 := P1_9 && G1_7
    let G2_9 := G1_9 || t2_9
    let P2_9 := P1_9 && P1_7
    let t2_10 := P1_10 && G1_8
    let G2_10 := G1_10 || t2_10
    let P2_10 := P1_10 && P1_8
    let t2_11 := P1_11 && G1_9
    let G2_11 := G1_11 || t2_11
    let P2_11 := P1_11 && P1_9
    let t3_4 := P2_4 && G0_0
    let G3_4 := G2_4 || t3_4
    let t3_5 := P2_5 && G1_1
    let G3_5 := G2_5 || t3_5
    let t3_6 := P2_6 && G2_2
    let G3_6 := G2_6 || t3_6
    let t3_7 := P2_7 && G2_3
    let G3_7 := G2_7 || t3_7
    let t3_8 := P2_8 && G2_4
    let G3_8 := G2_8 || t3_8
    let P3_8 := P2_8 && P2_4
    let t3_9 := P2_9 && G2_5
    let G3_9 := G2_9 || t3_9
    let P3_9 := P2_9 && P2_5
    let t3_10 := P2_10 && G2_6
    let G3_10 := G2_10 || t3_10
    let P3_10 := P2_10 && P2_6
    let t3_11 := P2_11 && G2_7
    let G3_11 := G2_11 || t3_11
    let P3_11 := P2_11 && P2_7
    let t4_8 := P3_8 && G0_0
    let G4_8 := G3_8 || t4_8
    let t4_9 := P3_9 && G1_1
    let G4_9 := G3_9 || t4_9
    let t4_10 := P3_10 && G2_2
    let G4_10 := G3_10 || t4_10
    let t4_11 := P3_11 && G2_3
    let G4_11 := G3_11 || t4_11
    [G4_11, p0 ^^ cin, p1 ^^ G0_0, p10 ^^ G4_9, p11 ^^ G4_10, p2 ^^ G1_1, p3 ^^ G2_2, p4 ^^ G2_3, p5 ^^ G3_4, p6 ^^ G3_5, p7 ^^ G3_6, p8 ^^ G3_7, p9 ^^ G4_8]

/-- `{cout, s} = a + b + cin` as a 15-bit carry-lookahead adder (4-bit groups, two-level lookahead), explicit gates (tools/gen_hard.py; mirrors `circuits/add15_cla/spec.v`). -/
def add15_cla : Spec where
  name := "add15_cla"
  inputs := ["a0", "a1", "a10", "a11", "a12", "a13", "a14", "a2", "a3", "a4", "a5", "a6", "a7", "a8", "a9",
    "b0", "b1", "b10", "b11", "b12", "b13", "b14", "b2", "b3", "b4", "b5", "b6", "b7", "b8",
    "b9", "cin"]
  outputs := ["cout", "s0", "s1", "s10", "s11", "s12", "s13", "s14", "s2", "s3", "s4", "s5", "s6", "s7",
    "s8", "s9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a10 := x 2
    let a11 := x 3
    let a12 := x 4
    let a13 := x 5
    let a14 := x 6
    let a2 := x 7
    let a3 := x 8
    let a4 := x 9
    let a5 := x 10
    let a6 := x 11
    let a7 := x 12
    let a8 := x 13
    let a9 := x 14
    let b0 := x 15
    let b1 := x 16
    let b10 := x 17
    let b11 := x 18
    let b12 := x 19
    let b13 := x 20
    let b14 := x 21
    let b2 := x 22
    let b3 := x 23
    let b4 := x 24
    let b5 := x 25
    let b6 := x 26
    let b7 := x 27
    let b8 := x 28
    let b9 := x 29
    let cin := x 30
    let g0 := a0 && b0
    let p0 := a0 ^^ b0
    let g1 := a1 && b1
    let p1 := a1 ^^ b1
    let g2 := a2 && b2
    let p2 := a2 ^^ b2
    let g3 := a3 && b3
    let p3 := a3 ^^ b3
    let g4 := a4 && b4
    let p4 := a4 ^^ b4
    let g5 := a5 && b5
    let p5 := a5 ^^ b5
    let g6 := a6 && b6
    let p6 := a6 ^^ b6
    let g7 := a7 && b7
    let p7 := a7 ^^ b7
    let g8 := a8 && b8
    let p8 := a8 ^^ b8
    let g9 := a9 && b9
    let p9 := a9 ^^ b9
    let g10 := a10 && b10
    let p10 := a10 ^^ b10
    let g11 := a11 && b11
    let p11 := a11 ^^ b11
    let g12 := a12 && b12
    let p12 := a12 ^^ b12
    let g13 := a13 && b13
    let p13 := a13 ^^ b13
    let g14 := a14 && b14
    let p14 := a14 ^^ b14
    let GG0 := (g0 && p1 && p2 && p3) || (g1 && p2 && p3) || (g2 && p3) || g3
    let PG0 := p0 && p1 && p2 && p3
    let GG1 := (g4 && p5 && p6 && p7) || (g5 && p6 && p7) || (g6 && p7) || g7
    let PG1 := p4 && p5 && p6 && p7
    let GG2 := (g8 && p9 && p10 && p11) || (g9 && p10 && p11) || (g10 && p11) || g11
    let PG2 := p8 && p9 && p10 && p11
    let GG3 := (g12 && p13 && p14) || (g13 && p14) || g14
    let PG3 := p12 && p13 && p14
    let CG1 := GG0 || (PG0 && cin)
    let CG2 := (GG0 && PG1) || GG1 || (PG0 && PG1 && cin)
    let CG3 := (GG0 && PG1 && PG2) || (GG1 && PG2) || GG2 || (PG0 && PG1 && PG2 && cin)
    let CG4 := (GG0 && PG1 && PG2 && PG3) || (GG1 && PG2 && PG3) || (GG2 && PG3) || GG3 || (PG0 && PG1 && PG2 && PG3 && cin)
    let c1 := g0 || (p0 && cin)
    let c2 := (g0 && p1) || g1 || (p0 && p1 && cin)
    let c3 := (g0 && p1 && p2) || (g1 && p2) || g2 || (p0 && p1 && p2 && cin)
    let c5 := g4 || (p4 && CG1)
    let c6 := (g4 && p5) || g5 || (p4 && p5 && CG1)
    let c7 := (g4 && p5 && p6) || (g5 && p6) || g6 || (p4 && p5 && p6 && CG1)
    let c9 := g8 || (p8 && CG2)
    let c10 := (g8 && p9) || g9 || (p8 && p9 && CG2)
    let c11 := (g8 && p9 && p10) || (g9 && p10) || g10 || (p8 && p9 && p10 && CG2)
    let c13 := g12 || (p12 && CG3)
    let c14 := (g12 && p13) || g13 || (p12 && p13 && CG3)
    [CG4, p0 ^^ cin, p1 ^^ c1, p10 ^^ c10, p11 ^^ c11, p12 ^^ CG3, p13 ^^ c13, p14 ^^ c14, p2 ^^ c2, p3 ^^ c3, p4 ^^ CG1, p5 ^^ c5, p6 ^^ c6, p7 ^^ c7, p8 ^^ CG2, p9 ^^ c9]

/-- `{cout, s} = a + b + cin` as a 15-bit Kogge-Stone parallel-prefix adder, explicit gates (tools/gen_hard.py; mirrors `circuits/add15_ks/spec.v`). -/
def add15_ks : Spec where
  name := "add15_ks"
  inputs := ["a0", "a1", "a10", "a11", "a12", "a13", "a14", "a2", "a3", "a4", "a5", "a6", "a7", "a8", "a9",
    "b0", "b1", "b10", "b11", "b12", "b13", "b14", "b2", "b3", "b4", "b5", "b6", "b7", "b8",
    "b9", "cin"]
  outputs := ["cout", "s0", "s1", "s10", "s11", "s12", "s13", "s14", "s2", "s3", "s4", "s5", "s6", "s7",
    "s8", "s9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a10 := x 2
    let a11 := x 3
    let a12 := x 4
    let a13 := x 5
    let a14 := x 6
    let a2 := x 7
    let a3 := x 8
    let a4 := x 9
    let a5 := x 10
    let a6 := x 11
    let a7 := x 12
    let a8 := x 13
    let a9 := x 14
    let b0 := x 15
    let b1 := x 16
    let b10 := x 17
    let b11 := x 18
    let b12 := x 19
    let b13 := x 20
    let b14 := x 21
    let b2 := x 22
    let b3 := x 23
    let b4 := x 24
    let b5 := x 25
    let b6 := x 26
    let b7 := x 27
    let b8 := x 28
    let b9 := x 29
    let cin := x 30
    let g0 := a0 && b0
    let p0 := a0 ^^ b0
    let g1 := a1 && b1
    let p1 := a1 ^^ b1
    let g2 := a2 && b2
    let p2 := a2 ^^ b2
    let g3 := a3 && b3
    let p3 := a3 ^^ b3
    let g4 := a4 && b4
    let p4 := a4 ^^ b4
    let g5 := a5 && b5
    let p5 := a5 ^^ b5
    let g6 := a6 && b6
    let p6 := a6 ^^ b6
    let g7 := a7 && b7
    let p7 := a7 ^^ b7
    let g8 := a8 && b8
    let p8 := a8 ^^ b8
    let g9 := a9 && b9
    let p9 := a9 ^^ b9
    let g10 := a10 && b10
    let p10 := a10 ^^ b10
    let g11 := a11 && b11
    let p11 := a11 ^^ b11
    let g12 := a12 && b12
    let p12 := a12 ^^ b12
    let g13 := a13 && b13
    let p13 := a13 ^^ b13
    let g14 := a14 && b14
    let p14 := a14 ^^ b14
    let gc0 := p0 && cin
    let G0_0 := g0 || gc0
    let t1_1 := p1 && G0_0
    let G1_1 := g1 || t1_1
    let t1_2 := p2 && g1
    let G1_2 := g2 || t1_2
    let P1_2 := p2 && p1
    let t1_3 := p3 && g2
    let G1_3 := g3 || t1_3
    let P1_3 := p3 && p2
    let t1_4 := p4 && g3
    let G1_4 := g4 || t1_4
    let P1_4 := p4 && p3
    let t1_5 := p5 && g4
    let G1_5 := g5 || t1_5
    let P1_5 := p5 && p4
    let t1_6 := p6 && g5
    let G1_6 := g6 || t1_6
    let P1_6 := p6 && p5
    let t1_7 := p7 && g6
    let G1_7 := g7 || t1_7
    let P1_7 := p7 && p6
    let t1_8 := p8 && g7
    let G1_8 := g8 || t1_8
    let P1_8 := p8 && p7
    let t1_9 := p9 && g8
    let G1_9 := g9 || t1_9
    let P1_9 := p9 && p8
    let t1_10 := p10 && g9
    let G1_10 := g10 || t1_10
    let P1_10 := p10 && p9
    let t1_11 := p11 && g10
    let G1_11 := g11 || t1_11
    let P1_11 := p11 && p10
    let t1_12 := p12 && g11
    let G1_12 := g12 || t1_12
    let P1_12 := p12 && p11
    let t1_13 := p13 && g12
    let G1_13 := g13 || t1_13
    let P1_13 := p13 && p12
    let t1_14 := p14 && g13
    let G1_14 := g14 || t1_14
    let P1_14 := p14 && p13
    let t2_2 := P1_2 && G0_0
    let G2_2 := G1_2 || t2_2
    let t2_3 := P1_3 && G1_1
    let G2_3 := G1_3 || t2_3
    let t2_4 := P1_4 && G1_2
    let G2_4 := G1_4 || t2_4
    let P2_4 := P1_4 && P1_2
    let t2_5 := P1_5 && G1_3
    let G2_5 := G1_5 || t2_5
    let P2_5 := P1_5 && P1_3
    let t2_6 := P1_6 && G1_4
    let G2_6 := G1_6 || t2_6
    let P2_6 := P1_6 && P1_4
    let t2_7 := P1_7 && G1_5
    let G2_7 := G1_7 || t2_7
    let P2_7 := P1_7 && P1_5
    let t2_8 := P1_8 && G1_6
    let G2_8 := G1_8 || t2_8
    let P2_8 := P1_8 && P1_6
    let t2_9 := P1_9 && G1_7
    let G2_9 := G1_9 || t2_9
    let P2_9 := P1_9 && P1_7
    let t2_10 := P1_10 && G1_8
    let G2_10 := G1_10 || t2_10
    let P2_10 := P1_10 && P1_8
    let t2_11 := P1_11 && G1_9
    let G2_11 := G1_11 || t2_11
    let P2_11 := P1_11 && P1_9
    let t2_12 := P1_12 && G1_10
    let G2_12 := G1_12 || t2_12
    let P2_12 := P1_12 && P1_10
    let t2_13 := P1_13 && G1_11
    let G2_13 := G1_13 || t2_13
    let P2_13 := P1_13 && P1_11
    let t2_14 := P1_14 && G1_12
    let G2_14 := G1_14 || t2_14
    let P2_14 := P1_14 && P1_12
    let t3_4 := P2_4 && G0_0
    let G3_4 := G2_4 || t3_4
    let t3_5 := P2_5 && G1_1
    let G3_5 := G2_5 || t3_5
    let t3_6 := P2_6 && G2_2
    let G3_6 := G2_6 || t3_6
    let t3_7 := P2_7 && G2_3
    let G3_7 := G2_7 || t3_7
    let t3_8 := P2_8 && G2_4
    let G3_8 := G2_8 || t3_8
    let P3_8 := P2_8 && P2_4
    let t3_9 := P2_9 && G2_5
    let G3_9 := G2_9 || t3_9
    let P3_9 := P2_9 && P2_5
    let t3_10 := P2_10 && G2_6
    let G3_10 := G2_10 || t3_10
    let P3_10 := P2_10 && P2_6
    let t3_11 := P2_11 && G2_7
    let G3_11 := G2_11 || t3_11
    let P3_11 := P2_11 && P2_7
    let t3_12 := P2_12 && G2_8
    let G3_12 := G2_12 || t3_12
    let P3_12 := P2_12 && P2_8
    let t3_13 := P2_13 && G2_9
    let G3_13 := G2_13 || t3_13
    let P3_13 := P2_13 && P2_9
    let t3_14 := P2_14 && G2_10
    let G3_14 := G2_14 || t3_14
    let P3_14 := P2_14 && P2_10
    let t4_8 := P3_8 && G0_0
    let G4_8 := G3_8 || t4_8
    let t4_9 := P3_9 && G1_1
    let G4_9 := G3_9 || t4_9
    let t4_10 := P3_10 && G2_2
    let G4_10 := G3_10 || t4_10
    let t4_11 := P3_11 && G2_3
    let G4_11 := G3_11 || t4_11
    let t4_12 := P3_12 && G3_4
    let G4_12 := G3_12 || t4_12
    let t4_13 := P3_13 && G3_5
    let G4_13 := G3_13 || t4_13
    let t4_14 := P3_14 && G3_6
    let G4_14 := G3_14 || t4_14
    [G4_14, p0 ^^ cin, p1 ^^ G0_0, p10 ^^ G4_9, p11 ^^ G4_10, p12 ^^ G4_11, p13 ^^ G4_12, p14 ^^ G4_13, p2 ^^ G1_1, p3 ^^ G2_2, p4 ^^ G2_3, p5 ^^ G3_4, p6 ^^ G3_5, p7 ^^ G3_6, p8 ^^ G3_7, p9 ^^ G4_8]

/-- `p = a * b` as a 3x3 Wallace-tree multiplier: word-level 3:2 carry-save compressors, Kogge-Stone final adder, no * and no + (tools/gen_hard.py; mirrors `circuits/mul3_wallace/spec.v`). -/
def mul3_wallace : Spec where
  name := "mul3_wallace"
  inputs := ["a0", "a1", "a2", "b0", "b1", "b2"]
  outputs := ["p0", "p1", "p2", "p3", "p4", "p5"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let b0 := x 3
    let b1 := x 4
    let b2 := x 5
    let A : BitVec 6 := (BitVec.ofBool a2 ++ BitVec.ofBool a1 ++ BitVec.ofBool a0).zeroExtend 6
    let r0 : BitVec 6 := (A <<< 0) &&& (BitVec.ofBool b0).signExtend 6
    let r1 : BitVec 6 := (A <<< 1) &&& (BitVec.ofBool b1).signExtend 6
    let r2 : BitVec 6 := (A <<< 2) &&& (BitVec.ofBool b2).signExtend 6
    let s0 : BitVec 6 := r0 ^^^ r1 ^^^ r2
    let m0 : BitVec 6 := (r0 &&& r1) ||| (r0 &&& r2) ||| (r1 &&& r2)
    let c0 : BitVec 6 := m0 <<< 1
    let G0 : BitVec 6 := s0 &&& c0
    let T0 : BitVec 6 := s0 ^^^ c0
    let G1 : BitVec 6 := G0 ||| (T0 &&& (G0 <<< 1))
    let T1 : BitVec 6 := T0 &&& (T0 <<< 1)
    let G2 : BitVec 6 := G1 ||| (T1 &&& (G1 <<< 2))
    let T2 : BitVec 6 := T1 &&& (T1 <<< 2)
    let G3 : BitVec 6 := G2 ||| (T2 &&& (G2 <<< 4))
    let P : BitVec 6 := T0 ^^^ (G3 <<< 1)
    [P.getLsbD 0, P.getLsbD 1, P.getLsbD 2, P.getLsbD 3, P.getLsbD 4, P.getLsbD 5]

/-- `p = a * b` as a 3x3 array multiplier with the structure of the gen_mul.py layout (rows of ripple full adders in the tile's gate form), explicit gates (tools/gen_hard.py; mirrors `circuits/mul3_array/spec.v`). -/
def mul3_array : Spec where
  name := "mul3_array"
  inputs := ["a0", "a1", "a2", "b0", "b1", "b2"]
  outputs := ["p0", "p1", "p2", "p3", "p4", "p5"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let b0 := x 3
    let b1 := x 4
    let b2 := x 5
    let pp0_0 := a0 && b0
    let pp1_0 := a1 && b0
    let pp2_0 := a2 && b0
    let pp0_1 := a0 && b1
    let pp1_1 := a1 && b1
    let pp2_1 := a2 && b1
    let pp0_2 := a0 && b2
    let pp1_2 := a1 && b2
    let pp2_2 := a2 && b2
    let x0_1 := pp0_1 ^^ pp1_0
    let s0_1 := x0_1
    let nx0_1 := !x0_1
    let k0_1 := nx0_1 && pp0_1
    let x1_1 := pp1_1 ^^ pp2_0
    let s1_1 := x1_1 ^^ k0_1
    let nx1_1 := !x1_1
    let k1_1 := (x1_1 && k0_1) || (nx1_1 && pp1_1)
    let x2_1 := pp2_1
    let s2_1 := x2_1 ^^ k1_1
    let nx2_1 := !x2_1
    let k2_1 := (x2_1 && k1_1) || (nx2_1 && pp2_1)
    let x0_2 := pp0_2 ^^ s1_1
    let s0_2 := x0_2
    let nx0_2 := !x0_2
    let k0_2 := nx0_2 && pp0_2
    let x1_2 := pp1_2 ^^ s2_1
    let s1_2 := x1_2 ^^ k0_2
    let nx1_2 := !x1_2
    let k1_2 := (x1_2 && k0_2) || (nx1_2 && pp1_2)
    let x2_2 := pp2_2 ^^ k2_1
    let s2_2 := x2_2 ^^ k1_2
    let nx2_2 := !x2_2
    let k2_2 := (x2_2 && k1_2) || (nx2_2 && pp2_2)
    [pp0_0, s0_1, s0_2, s1_2, s2_2, k2_2]

/-- `p = a * b` as a 4x4 Wallace-tree multiplier: word-level 3:2 carry-save compressors, Kogge-Stone final adder, no * and no + (tools/gen_hard.py; mirrors `circuits/mul4_wallace/spec.v`). -/
def mul4_wallace : Spec where
  name := "mul4_wallace"
  inputs := ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3"]
  outputs := ["p0", "p1", "p2", "p3", "p4", "p5", "p6", "p7"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let b0 := x 4
    let b1 := x 5
    let b2 := x 6
    let b3 := x 7
    let A : BitVec 8 := (BitVec.ofBool a3 ++ BitVec.ofBool a2 ++ BitVec.ofBool a1 ++ BitVec.ofBool a0).zeroExtend 8
    let r0 : BitVec 8 := (A <<< 0) &&& (BitVec.ofBool b0).signExtend 8
    let r1 : BitVec 8 := (A <<< 1) &&& (BitVec.ofBool b1).signExtend 8
    let r2 : BitVec 8 := (A <<< 2) &&& (BitVec.ofBool b2).signExtend 8
    let r3 : BitVec 8 := (A <<< 3) &&& (BitVec.ofBool b3).signExtend 8
    let s0 : BitVec 8 := r0 ^^^ r1 ^^^ r2
    let m0 : BitVec 8 := (r0 &&& r1) ||| (r0 &&& r2) ||| (r1 &&& r2)
    let c0 : BitVec 8 := m0 <<< 1
    let s1 : BitVec 8 := s0 ^^^ c0 ^^^ r3
    let m1 : BitVec 8 := (s0 &&& c0) ||| (s0 &&& r3) ||| (c0 &&& r3)
    let c1 : BitVec 8 := m1 <<< 1
    let G0 : BitVec 8 := s1 &&& c1
    let T0 : BitVec 8 := s1 ^^^ c1
    let G1 : BitVec 8 := G0 ||| (T0 &&& (G0 <<< 1))
    let T1 : BitVec 8 := T0 &&& (T0 <<< 1)
    let G2 : BitVec 8 := G1 ||| (T1 &&& (G1 <<< 2))
    let T2 : BitVec 8 := T1 &&& (T1 <<< 2)
    let G3 : BitVec 8 := G2 ||| (T2 &&& (G2 <<< 4))
    let P : BitVec 8 := T0 ^^^ (G3 <<< 1)
    [P.getLsbD 0, P.getLsbD 1, P.getLsbD 2, P.getLsbD 3, P.getLsbD 4, P.getLsbD 5, P.getLsbD 6, P.getLsbD 7]

/-- `p = a * b` as a 4x4 array multiplier with the structure of the gen_mul.py layout (rows of ripple full adders in the tile's gate form), explicit gates (tools/gen_hard.py; mirrors `circuits/mul4_array/spec.v`). -/
def mul4_array : Spec where
  name := "mul4_array"
  inputs := ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3"]
  outputs := ["p0", "p1", "p2", "p3", "p4", "p5", "p6", "p7"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let b0 := x 4
    let b1 := x 5
    let b2 := x 6
    let b3 := x 7
    let pp0_0 := a0 && b0
    let pp1_0 := a1 && b0
    let pp2_0 := a2 && b0
    let pp3_0 := a3 && b0
    let pp0_1 := a0 && b1
    let pp1_1 := a1 && b1
    let pp2_1 := a2 && b1
    let pp3_1 := a3 && b1
    let pp0_2 := a0 && b2
    let pp1_2 := a1 && b2
    let pp2_2 := a2 && b2
    let pp3_2 := a3 && b2
    let pp0_3 := a0 && b3
    let pp1_3 := a1 && b3
    let pp2_3 := a2 && b3
    let pp3_3 := a3 && b3
    let x0_1 := pp0_1 ^^ pp1_0
    let s0_1 := x0_1
    let nx0_1 := !x0_1
    let k0_1 := nx0_1 && pp0_1
    let x1_1 := pp1_1 ^^ pp2_0
    let s1_1 := x1_1 ^^ k0_1
    let nx1_1 := !x1_1
    let k1_1 := (x1_1 && k0_1) || (nx1_1 && pp1_1)
    let x2_1 := pp2_1 ^^ pp3_0
    let s2_1 := x2_1 ^^ k1_1
    let nx2_1 := !x2_1
    let k2_1 := (x2_1 && k1_1) || (nx2_1 && pp2_1)
    let x3_1 := pp3_1
    let s3_1 := x3_1 ^^ k2_1
    let nx3_1 := !x3_1
    let k3_1 := (x3_1 && k2_1) || (nx3_1 && pp3_1)
    let x0_2 := pp0_2 ^^ s1_1
    let s0_2 := x0_2
    let nx0_2 := !x0_2
    let k0_2 := nx0_2 && pp0_2
    let x1_2 := pp1_2 ^^ s2_1
    let s1_2 := x1_2 ^^ k0_2
    let nx1_2 := !x1_2
    let k1_2 := (x1_2 && k0_2) || (nx1_2 && pp1_2)
    let x2_2 := pp2_2 ^^ s3_1
    let s2_2 := x2_2 ^^ k1_2
    let nx2_2 := !x2_2
    let k2_2 := (x2_2 && k1_2) || (nx2_2 && pp2_2)
    let x3_2 := pp3_2 ^^ k3_1
    let s3_2 := x3_2 ^^ k2_2
    let nx3_2 := !x3_2
    let k3_2 := (x3_2 && k2_2) || (nx3_2 && pp3_2)
    let x0_3 := pp0_3 ^^ s1_2
    let s0_3 := x0_3
    let nx0_3 := !x0_3
    let k0_3 := nx0_3 && pp0_3
    let x1_3 := pp1_3 ^^ s2_2
    let s1_3 := x1_3 ^^ k0_3
    let nx1_3 := !x1_3
    let k1_3 := (x1_3 && k0_3) || (nx1_3 && pp1_3)
    let x2_3 := pp2_3 ^^ s3_2
    let s2_3 := x2_3 ^^ k1_3
    let nx2_3 := !x2_3
    let k2_3 := (x2_3 && k1_3) || (nx2_3 && pp2_3)
    let x3_3 := pp3_3 ^^ k3_2
    let s3_3 := x3_3 ^^ k2_3
    let nx3_3 := !x3_3
    let k3_3 := (x3_3 && k2_3) || (nx3_3 && pp3_3)
    [pp0_0, s0_1, s0_2, s0_3, s1_3, s2_3, s3_3, k3_3]

/-- `p = a * b` as a 5x5 Wallace-tree multiplier: word-level 3:2 carry-save compressors, Kogge-Stone final adder, no * and no + (tools/gen_hard.py; mirrors `circuits/mul5_wallace/spec.v`). -/
def mul5_wallace : Spec where
  name := "mul5_wallace"
  inputs := ["a0", "a1", "a2", "a3", "a4", "b0", "b1", "b2", "b3", "b4"]
  outputs := ["p0", "p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let b0 := x 5
    let b1 := x 6
    let b2 := x 7
    let b3 := x 8
    let b4 := x 9
    let A : BitVec 10 := (BitVec.ofBool a4 ++ BitVec.ofBool a3 ++ BitVec.ofBool a2 ++ BitVec.ofBool a1 ++ BitVec.ofBool a0).zeroExtend 10
    let r0 : BitVec 10 := (A <<< 0) &&& (BitVec.ofBool b0).signExtend 10
    let r1 : BitVec 10 := (A <<< 1) &&& (BitVec.ofBool b1).signExtend 10
    let r2 : BitVec 10 := (A <<< 2) &&& (BitVec.ofBool b2).signExtend 10
    let r3 : BitVec 10 := (A <<< 3) &&& (BitVec.ofBool b3).signExtend 10
    let r4 : BitVec 10 := (A <<< 4) &&& (BitVec.ofBool b4).signExtend 10
    let s0 : BitVec 10 := r0 ^^^ r1 ^^^ r2
    let m0 : BitVec 10 := (r0 &&& r1) ||| (r0 &&& r2) ||| (r1 &&& r2)
    let c0 : BitVec 10 := m0 <<< 1
    let s1 : BitVec 10 := s0 ^^^ c0 ^^^ r3
    let m1 : BitVec 10 := (s0 &&& c0) ||| (s0 &&& r3) ||| (c0 &&& r3)
    let c1 : BitVec 10 := m1 <<< 1
    let s2 : BitVec 10 := s1 ^^^ c1 ^^^ r4
    let m2 : BitVec 10 := (s1 &&& c1) ||| (s1 &&& r4) ||| (c1 &&& r4)
    let c2 : BitVec 10 := m2 <<< 1
    let G0 : BitVec 10 := s2 &&& c2
    let T0 : BitVec 10 := s2 ^^^ c2
    let G1 : BitVec 10 := G0 ||| (T0 &&& (G0 <<< 1))
    let T1 : BitVec 10 := T0 &&& (T0 <<< 1)
    let G2 : BitVec 10 := G1 ||| (T1 &&& (G1 <<< 2))
    let T2 : BitVec 10 := T1 &&& (T1 <<< 2)
    let G3 : BitVec 10 := G2 ||| (T2 &&& (G2 <<< 4))
    let T3 : BitVec 10 := T2 &&& (T2 <<< 4)
    let G4 : BitVec 10 := G3 ||| (T3 &&& (G3 <<< 8))
    let P : BitVec 10 := T0 ^^^ (G4 <<< 1)
    [P.getLsbD 0, P.getLsbD 1, P.getLsbD 2, P.getLsbD 3, P.getLsbD 4, P.getLsbD 5, P.getLsbD 6, P.getLsbD 7, P.getLsbD 8, P.getLsbD 9]

/-- `p = a * b` as a 5x5 array multiplier with the structure of the gen_mul.py layout (rows of ripple full adders in the tile's gate form), explicit gates (tools/gen_hard.py; mirrors `circuits/mul5_array/spec.v`). -/
def mul5_array : Spec where
  name := "mul5_array"
  inputs := ["a0", "a1", "a2", "a3", "a4", "b0", "b1", "b2", "b3", "b4"]
  outputs := ["p0", "p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let b0 := x 5
    let b1 := x 6
    let b2 := x 7
    let b3 := x 8
    let b4 := x 9
    let pp0_0 := a0 && b0
    let pp1_0 := a1 && b0
    let pp2_0 := a2 && b0
    let pp3_0 := a3 && b0
    let pp4_0 := a4 && b0
    let pp0_1 := a0 && b1
    let pp1_1 := a1 && b1
    let pp2_1 := a2 && b1
    let pp3_1 := a3 && b1
    let pp4_1 := a4 && b1
    let pp0_2 := a0 && b2
    let pp1_2 := a1 && b2
    let pp2_2 := a2 && b2
    let pp3_2 := a3 && b2
    let pp4_2 := a4 && b2
    let pp0_3 := a0 && b3
    let pp1_3 := a1 && b3
    let pp2_3 := a2 && b3
    let pp3_3 := a3 && b3
    let pp4_3 := a4 && b3
    let pp0_4 := a0 && b4
    let pp1_4 := a1 && b4
    let pp2_4 := a2 && b4
    let pp3_4 := a3 && b4
    let pp4_4 := a4 && b4
    let x0_1 := pp0_1 ^^ pp1_0
    let s0_1 := x0_1
    let nx0_1 := !x0_1
    let k0_1 := nx0_1 && pp0_1
    let x1_1 := pp1_1 ^^ pp2_0
    let s1_1 := x1_1 ^^ k0_1
    let nx1_1 := !x1_1
    let k1_1 := (x1_1 && k0_1) || (nx1_1 && pp1_1)
    let x2_1 := pp2_1 ^^ pp3_0
    let s2_1 := x2_1 ^^ k1_1
    let nx2_1 := !x2_1
    let k2_1 := (x2_1 && k1_1) || (nx2_1 && pp2_1)
    let x3_1 := pp3_1 ^^ pp4_0
    let s3_1 := x3_1 ^^ k2_1
    let nx3_1 := !x3_1
    let k3_1 := (x3_1 && k2_1) || (nx3_1 && pp3_1)
    let x4_1 := pp4_1
    let s4_1 := x4_1 ^^ k3_1
    let nx4_1 := !x4_1
    let k4_1 := (x4_1 && k3_1) || (nx4_1 && pp4_1)
    let x0_2 := pp0_2 ^^ s1_1
    let s0_2 := x0_2
    let nx0_2 := !x0_2
    let k0_2 := nx0_2 && pp0_2
    let x1_2 := pp1_2 ^^ s2_1
    let s1_2 := x1_2 ^^ k0_2
    let nx1_2 := !x1_2
    let k1_2 := (x1_2 && k0_2) || (nx1_2 && pp1_2)
    let x2_2 := pp2_2 ^^ s3_1
    let s2_2 := x2_2 ^^ k1_2
    let nx2_2 := !x2_2
    let k2_2 := (x2_2 && k1_2) || (nx2_2 && pp2_2)
    let x3_2 := pp3_2 ^^ s4_1
    let s3_2 := x3_2 ^^ k2_2
    let nx3_2 := !x3_2
    let k3_2 := (x3_2 && k2_2) || (nx3_2 && pp3_2)
    let x4_2 := pp4_2 ^^ k4_1
    let s4_2 := x4_2 ^^ k3_2
    let nx4_2 := !x4_2
    let k4_2 := (x4_2 && k3_2) || (nx4_2 && pp4_2)
    let x0_3 := pp0_3 ^^ s1_2
    let s0_3 := x0_3
    let nx0_3 := !x0_3
    let k0_3 := nx0_3 && pp0_3
    let x1_3 := pp1_3 ^^ s2_2
    let s1_3 := x1_3 ^^ k0_3
    let nx1_3 := !x1_3
    let k1_3 := (x1_3 && k0_3) || (nx1_3 && pp1_3)
    let x2_3 := pp2_3 ^^ s3_2
    let s2_3 := x2_3 ^^ k1_3
    let nx2_3 := !x2_3
    let k2_3 := (x2_3 && k1_3) || (nx2_3 && pp2_3)
    let x3_3 := pp3_3 ^^ s4_2
    let s3_3 := x3_3 ^^ k2_3
    let nx3_3 := !x3_3
    let k3_3 := (x3_3 && k2_3) || (nx3_3 && pp3_3)
    let x4_3 := pp4_3 ^^ k4_2
    let s4_3 := x4_3 ^^ k3_3
    let nx4_3 := !x4_3
    let k4_3 := (x4_3 && k3_3) || (nx4_3 && pp4_3)
    let x0_4 := pp0_4 ^^ s1_3
    let s0_4 := x0_4
    let nx0_4 := !x0_4
    let k0_4 := nx0_4 && pp0_4
    let x1_4 := pp1_4 ^^ s2_3
    let s1_4 := x1_4 ^^ k0_4
    let nx1_4 := !x1_4
    let k1_4 := (x1_4 && k0_4) || (nx1_4 && pp1_4)
    let x2_4 := pp2_4 ^^ s3_3
    let s2_4 := x2_4 ^^ k1_4
    let nx2_4 := !x2_4
    let k2_4 := (x2_4 && k1_4) || (nx2_4 && pp2_4)
    let x3_4 := pp3_4 ^^ s4_3
    let s3_4 := x3_4 ^^ k2_4
    let nx3_4 := !x3_4
    let k3_4 := (x3_4 && k2_4) || (nx3_4 && pp3_4)
    let x4_4 := pp4_4 ^^ k4_3
    let s4_4 := x4_4 ^^ k3_4
    let nx4_4 := !x4_4
    let k4_4 := (x4_4 && k3_4) || (nx4_4 && pp4_4)
    [pp0_0, s0_1, s0_2, s0_3, s0_4, s1_4, s2_4, s3_4, s4_4, k4_4]

/-- `p = a * b` as a 6x6 Wallace-tree multiplier: word-level 3:2 carry-save compressors, Kogge-Stone final adder, no * and no + (tools/gen_hard.py; mirrors `circuits/mul6_wallace/spec.v`). -/
def mul6_wallace : Spec where
  name := "mul6_wallace"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "b0", "b1", "b2", "b3", "b4", "b5"]
  outputs := ["p0", "p1", "p10", "p11", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let a5 := x 5
    let b0 := x 6
    let b1 := x 7
    let b2 := x 8
    let b3 := x 9
    let b4 := x 10
    let b5 := x 11
    let A : BitVec 12 := (BitVec.ofBool a5 ++ BitVec.ofBool a4 ++ BitVec.ofBool a3 ++ BitVec.ofBool a2 ++ BitVec.ofBool a1 ++ BitVec.ofBool a0).zeroExtend 12
    let r0 : BitVec 12 := (A <<< 0) &&& (BitVec.ofBool b0).signExtend 12
    let r1 : BitVec 12 := (A <<< 1) &&& (BitVec.ofBool b1).signExtend 12
    let r2 : BitVec 12 := (A <<< 2) &&& (BitVec.ofBool b2).signExtend 12
    let r3 : BitVec 12 := (A <<< 3) &&& (BitVec.ofBool b3).signExtend 12
    let r4 : BitVec 12 := (A <<< 4) &&& (BitVec.ofBool b4).signExtend 12
    let r5 : BitVec 12 := (A <<< 5) &&& (BitVec.ofBool b5).signExtend 12
    let s0 : BitVec 12 := r0 ^^^ r1 ^^^ r2
    let m0 : BitVec 12 := (r0 &&& r1) ||| (r0 &&& r2) ||| (r1 &&& r2)
    let c0 : BitVec 12 := m0 <<< 1
    let s1 : BitVec 12 := r3 ^^^ r4 ^^^ r5
    let m1 : BitVec 12 := (r3 &&& r4) ||| (r3 &&& r5) ||| (r4 &&& r5)
    let c1 : BitVec 12 := m1 <<< 1
    let s2 : BitVec 12 := s0 ^^^ c0 ^^^ s1
    let m2 : BitVec 12 := (s0 &&& c0) ||| (s0 &&& s1) ||| (c0 &&& s1)
    let c2 : BitVec 12 := m2 <<< 1
    let s3 : BitVec 12 := s2 ^^^ c2 ^^^ c1
    let m3 : BitVec 12 := (s2 &&& c2) ||| (s2 &&& c1) ||| (c2 &&& c1)
    let c3 : BitVec 12 := m3 <<< 1
    let G0 : BitVec 12 := s3 &&& c3
    let T0 : BitVec 12 := s3 ^^^ c3
    let G1 : BitVec 12 := G0 ||| (T0 &&& (G0 <<< 1))
    let T1 : BitVec 12 := T0 &&& (T0 <<< 1)
    let G2 : BitVec 12 := G1 ||| (T1 &&& (G1 <<< 2))
    let T2 : BitVec 12 := T1 &&& (T1 <<< 2)
    let G3 : BitVec 12 := G2 ||| (T2 &&& (G2 <<< 4))
    let T3 : BitVec 12 := T2 &&& (T2 <<< 4)
    let G4 : BitVec 12 := G3 ||| (T3 &&& (G3 <<< 8))
    let P : BitVec 12 := T0 ^^^ (G4 <<< 1)
    [P.getLsbD 0, P.getLsbD 1, P.getLsbD 10, P.getLsbD 11, P.getLsbD 2, P.getLsbD 3, P.getLsbD 4, P.getLsbD 5, P.getLsbD 6, P.getLsbD 7, P.getLsbD 8, P.getLsbD 9]

/-- `p = a * b` as a 6x6 array multiplier with the structure of the gen_mul.py layout (rows of ripple full adders in the tile's gate form), explicit gates (tools/gen_hard.py; mirrors `circuits/mul6_array/spec.v`). -/
def mul6_array : Spec where
  name := "mul6_array"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "b0", "b1", "b2", "b3", "b4", "b5"]
  outputs := ["p0", "p1", "p10", "p11", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let a5 := x 5
    let b0 := x 6
    let b1 := x 7
    let b2 := x 8
    let b3 := x 9
    let b4 := x 10
    let b5 := x 11
    let pp0_0 := a0 && b0
    let pp1_0 := a1 && b0
    let pp2_0 := a2 && b0
    let pp3_0 := a3 && b0
    let pp4_0 := a4 && b0
    let pp5_0 := a5 && b0
    let pp0_1 := a0 && b1
    let pp1_1 := a1 && b1
    let pp2_1 := a2 && b1
    let pp3_1 := a3 && b1
    let pp4_1 := a4 && b1
    let pp5_1 := a5 && b1
    let pp0_2 := a0 && b2
    let pp1_2 := a1 && b2
    let pp2_2 := a2 && b2
    let pp3_2 := a3 && b2
    let pp4_2 := a4 && b2
    let pp5_2 := a5 && b2
    let pp0_3 := a0 && b3
    let pp1_3 := a1 && b3
    let pp2_3 := a2 && b3
    let pp3_3 := a3 && b3
    let pp4_3 := a4 && b3
    let pp5_3 := a5 && b3
    let pp0_4 := a0 && b4
    let pp1_4 := a1 && b4
    let pp2_4 := a2 && b4
    let pp3_4 := a3 && b4
    let pp4_4 := a4 && b4
    let pp5_4 := a5 && b4
    let pp0_5 := a0 && b5
    let pp1_5 := a1 && b5
    let pp2_5 := a2 && b5
    let pp3_5 := a3 && b5
    let pp4_5 := a4 && b5
    let pp5_5 := a5 && b5
    let x0_1 := pp0_1 ^^ pp1_0
    let s0_1 := x0_1
    let nx0_1 := !x0_1
    let k0_1 := nx0_1 && pp0_1
    let x1_1 := pp1_1 ^^ pp2_0
    let s1_1 := x1_1 ^^ k0_1
    let nx1_1 := !x1_1
    let k1_1 := (x1_1 && k0_1) || (nx1_1 && pp1_1)
    let x2_1 := pp2_1 ^^ pp3_0
    let s2_1 := x2_1 ^^ k1_1
    let nx2_1 := !x2_1
    let k2_1 := (x2_1 && k1_1) || (nx2_1 && pp2_1)
    let x3_1 := pp3_1 ^^ pp4_0
    let s3_1 := x3_1 ^^ k2_1
    let nx3_1 := !x3_1
    let k3_1 := (x3_1 && k2_1) || (nx3_1 && pp3_1)
    let x4_1 := pp4_1 ^^ pp5_0
    let s4_1 := x4_1 ^^ k3_1
    let nx4_1 := !x4_1
    let k4_1 := (x4_1 && k3_1) || (nx4_1 && pp4_1)
    let x5_1 := pp5_1
    let s5_1 := x5_1 ^^ k4_1
    let nx5_1 := !x5_1
    let k5_1 := (x5_1 && k4_1) || (nx5_1 && pp5_1)
    let x0_2 := pp0_2 ^^ s1_1
    let s0_2 := x0_2
    let nx0_2 := !x0_2
    let k0_2 := nx0_2 && pp0_2
    let x1_2 := pp1_2 ^^ s2_1
    let s1_2 := x1_2 ^^ k0_2
    let nx1_2 := !x1_2
    let k1_2 := (x1_2 && k0_2) || (nx1_2 && pp1_2)
    let x2_2 := pp2_2 ^^ s3_1
    let s2_2 := x2_2 ^^ k1_2
    let nx2_2 := !x2_2
    let k2_2 := (x2_2 && k1_2) || (nx2_2 && pp2_2)
    let x3_2 := pp3_2 ^^ s4_1
    let s3_2 := x3_2 ^^ k2_2
    let nx3_2 := !x3_2
    let k3_2 := (x3_2 && k2_2) || (nx3_2 && pp3_2)
    let x4_2 := pp4_2 ^^ s5_1
    let s4_2 := x4_2 ^^ k3_2
    let nx4_2 := !x4_2
    let k4_2 := (x4_2 && k3_2) || (nx4_2 && pp4_2)
    let x5_2 := pp5_2 ^^ k5_1
    let s5_2 := x5_2 ^^ k4_2
    let nx5_2 := !x5_2
    let k5_2 := (x5_2 && k4_2) || (nx5_2 && pp5_2)
    let x0_3 := pp0_3 ^^ s1_2
    let s0_3 := x0_3
    let nx0_3 := !x0_3
    let k0_3 := nx0_3 && pp0_3
    let x1_3 := pp1_3 ^^ s2_2
    let s1_3 := x1_3 ^^ k0_3
    let nx1_3 := !x1_3
    let k1_3 := (x1_3 && k0_3) || (nx1_3 && pp1_3)
    let x2_3 := pp2_3 ^^ s3_2
    let s2_3 := x2_3 ^^ k1_3
    let nx2_3 := !x2_3
    let k2_3 := (x2_3 && k1_3) || (nx2_3 && pp2_3)
    let x3_3 := pp3_3 ^^ s4_2
    let s3_3 := x3_3 ^^ k2_3
    let nx3_3 := !x3_3
    let k3_3 := (x3_3 && k2_3) || (nx3_3 && pp3_3)
    let x4_3 := pp4_3 ^^ s5_2
    let s4_3 := x4_3 ^^ k3_3
    let nx4_3 := !x4_3
    let k4_3 := (x4_3 && k3_3) || (nx4_3 && pp4_3)
    let x5_3 := pp5_3 ^^ k5_2
    let s5_3 := x5_3 ^^ k4_3
    let nx5_3 := !x5_3
    let k5_3 := (x5_3 && k4_3) || (nx5_3 && pp5_3)
    let x0_4 := pp0_4 ^^ s1_3
    let s0_4 := x0_4
    let nx0_4 := !x0_4
    let k0_4 := nx0_4 && pp0_4
    let x1_4 := pp1_4 ^^ s2_3
    let s1_4 := x1_4 ^^ k0_4
    let nx1_4 := !x1_4
    let k1_4 := (x1_4 && k0_4) || (nx1_4 && pp1_4)
    let x2_4 := pp2_4 ^^ s3_3
    let s2_4 := x2_4 ^^ k1_4
    let nx2_4 := !x2_4
    let k2_4 := (x2_4 && k1_4) || (nx2_4 && pp2_4)
    let x3_4 := pp3_4 ^^ s4_3
    let s3_4 := x3_4 ^^ k2_4
    let nx3_4 := !x3_4
    let k3_4 := (x3_4 && k2_4) || (nx3_4 && pp3_4)
    let x4_4 := pp4_4 ^^ s5_3
    let s4_4 := x4_4 ^^ k3_4
    let nx4_4 := !x4_4
    let k4_4 := (x4_4 && k3_4) || (nx4_4 && pp4_4)
    let x5_4 := pp5_4 ^^ k5_3
    let s5_4 := x5_4 ^^ k4_4
    let nx5_4 := !x5_4
    let k5_4 := (x5_4 && k4_4) || (nx5_4 && pp5_4)
    let x0_5 := pp0_5 ^^ s1_4
    let s0_5 := x0_5
    let nx0_5 := !x0_5
    let k0_5 := nx0_5 && pp0_5
    let x1_5 := pp1_5 ^^ s2_4
    let s1_5 := x1_5 ^^ k0_5
    let nx1_5 := !x1_5
    let k1_5 := (x1_5 && k0_5) || (nx1_5 && pp1_5)
    let x2_5 := pp2_5 ^^ s3_4
    let s2_5 := x2_5 ^^ k1_5
    let nx2_5 := !x2_5
    let k2_5 := (x2_5 && k1_5) || (nx2_5 && pp2_5)
    let x3_5 := pp3_5 ^^ s4_4
    let s3_5 := x3_5 ^^ k2_5
    let nx3_5 := !x3_5
    let k3_5 := (x3_5 && k2_5) || (nx3_5 && pp3_5)
    let x4_5 := pp4_5 ^^ s5_4
    let s4_5 := x4_5 ^^ k3_5
    let nx4_5 := !x4_5
    let k4_5 := (x4_5 && k3_5) || (nx4_5 && pp4_5)
    let x5_5 := pp5_5 ^^ k5_4
    let s5_5 := x5_5 ^^ k4_5
    let nx5_5 := !x5_5
    let k5_5 := (x5_5 && k4_5) || (nx5_5 && pp5_5)
    [pp0_0, s0_1, s5_5, k5_5, s0_2, s0_3, s0_4, s0_5, s1_5, s2_5, s3_5, s4_5]

/-- `p = a * b` as a 7x7 Wallace-tree multiplier: word-level 3:2 carry-save compressors, Kogge-Stone final adder, no * and no + (tools/gen_hard.py; mirrors `circuits/mul7_wallace/spec.v`). -/
def mul7_wallace : Spec where
  name := "mul7_wallace"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "b0", "b1", "b2", "b3", "b4", "b5", "b6"]
  outputs := ["p0", "p1", "p10", "p11", "p12", "p13", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let a5 := x 5
    let a6 := x 6
    let b0 := x 7
    let b1 := x 8
    let b2 := x 9
    let b3 := x 10
    let b4 := x 11
    let b5 := x 12
    let b6 := x 13
    let A : BitVec 14 := (BitVec.ofBool a6 ++ BitVec.ofBool a5 ++ BitVec.ofBool a4 ++ BitVec.ofBool a3 ++ BitVec.ofBool a2 ++ BitVec.ofBool a1 ++ BitVec.ofBool a0).zeroExtend 14
    let r0 : BitVec 14 := (A <<< 0) &&& (BitVec.ofBool b0).signExtend 14
    let r1 : BitVec 14 := (A <<< 1) &&& (BitVec.ofBool b1).signExtend 14
    let r2 : BitVec 14 := (A <<< 2) &&& (BitVec.ofBool b2).signExtend 14
    let r3 : BitVec 14 := (A <<< 3) &&& (BitVec.ofBool b3).signExtend 14
    let r4 : BitVec 14 := (A <<< 4) &&& (BitVec.ofBool b4).signExtend 14
    let r5 : BitVec 14 := (A <<< 5) &&& (BitVec.ofBool b5).signExtend 14
    let r6 : BitVec 14 := (A <<< 6) &&& (BitVec.ofBool b6).signExtend 14
    let s0 : BitVec 14 := r0 ^^^ r1 ^^^ r2
    let m0 : BitVec 14 := (r0 &&& r1) ||| (r0 &&& r2) ||| (r1 &&& r2)
    let c0 : BitVec 14 := m0 <<< 1
    let s1 : BitVec 14 := r3 ^^^ r4 ^^^ r5
    let m1 : BitVec 14 := (r3 &&& r4) ||| (r3 &&& r5) ||| (r4 &&& r5)
    let c1 : BitVec 14 := m1 <<< 1
    let s2 : BitVec 14 := s0 ^^^ c0 ^^^ s1
    let m2 : BitVec 14 := (s0 &&& c0) ||| (s0 &&& s1) ||| (c0 &&& s1)
    let c2 : BitVec 14 := m2 <<< 1
    let s3 : BitVec 14 := s2 ^^^ c2 ^^^ c1
    let m3 : BitVec 14 := (s2 &&& c2) ||| (s2 &&& c1) ||| (c2 &&& c1)
    let c3 : BitVec 14 := m3 <<< 1
    let s4 : BitVec 14 := s3 ^^^ c3 ^^^ r6
    let m4 : BitVec 14 := (s3 &&& c3) ||| (s3 &&& r6) ||| (c3 &&& r6)
    let c4 : BitVec 14 := m4 <<< 1
    let G0 : BitVec 14 := s4 &&& c4
    let T0 : BitVec 14 := s4 ^^^ c4
    let G1 : BitVec 14 := G0 ||| (T0 &&& (G0 <<< 1))
    let T1 : BitVec 14 := T0 &&& (T0 <<< 1)
    let G2 : BitVec 14 := G1 ||| (T1 &&& (G1 <<< 2))
    let T2 : BitVec 14 := T1 &&& (T1 <<< 2)
    let G3 : BitVec 14 := G2 ||| (T2 &&& (G2 <<< 4))
    let T3 : BitVec 14 := T2 &&& (T2 <<< 4)
    let G4 : BitVec 14 := G3 ||| (T3 &&& (G3 <<< 8))
    let P : BitVec 14 := T0 ^^^ (G4 <<< 1)
    [P.getLsbD 0, P.getLsbD 1, P.getLsbD 10, P.getLsbD 11, P.getLsbD 12, P.getLsbD 13, P.getLsbD 2, P.getLsbD 3, P.getLsbD 4, P.getLsbD 5, P.getLsbD 6, P.getLsbD 7, P.getLsbD 8, P.getLsbD 9]

/-- `p = a * b` as a 7x7 array multiplier with the structure of the gen_mul.py layout (rows of ripple full adders in the tile's gate form), explicit gates (tools/gen_hard.py; mirrors `circuits/mul7_array/spec.v`). -/
def mul7_array : Spec where
  name := "mul7_array"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "b0", "b1", "b2", "b3", "b4", "b5", "b6"]
  outputs := ["p0", "p1", "p10", "p11", "p12", "p13", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let a5 := x 5
    let a6 := x 6
    let b0 := x 7
    let b1 := x 8
    let b2 := x 9
    let b3 := x 10
    let b4 := x 11
    let b5 := x 12
    let b6 := x 13
    let pp0_0 := a0 && b0
    let pp1_0 := a1 && b0
    let pp2_0 := a2 && b0
    let pp3_0 := a3 && b0
    let pp4_0 := a4 && b0
    let pp5_0 := a5 && b0
    let pp6_0 := a6 && b0
    let pp0_1 := a0 && b1
    let pp1_1 := a1 && b1
    let pp2_1 := a2 && b1
    let pp3_1 := a3 && b1
    let pp4_1 := a4 && b1
    let pp5_1 := a5 && b1
    let pp6_1 := a6 && b1
    let pp0_2 := a0 && b2
    let pp1_2 := a1 && b2
    let pp2_2 := a2 && b2
    let pp3_2 := a3 && b2
    let pp4_2 := a4 && b2
    let pp5_2 := a5 && b2
    let pp6_2 := a6 && b2
    let pp0_3 := a0 && b3
    let pp1_3 := a1 && b3
    let pp2_3 := a2 && b3
    let pp3_3 := a3 && b3
    let pp4_3 := a4 && b3
    let pp5_3 := a5 && b3
    let pp6_3 := a6 && b3
    let pp0_4 := a0 && b4
    let pp1_4 := a1 && b4
    let pp2_4 := a2 && b4
    let pp3_4 := a3 && b4
    let pp4_4 := a4 && b4
    let pp5_4 := a5 && b4
    let pp6_4 := a6 && b4
    let pp0_5 := a0 && b5
    let pp1_5 := a1 && b5
    let pp2_5 := a2 && b5
    let pp3_5 := a3 && b5
    let pp4_5 := a4 && b5
    let pp5_5 := a5 && b5
    let pp6_5 := a6 && b5
    let pp0_6 := a0 && b6
    let pp1_6 := a1 && b6
    let pp2_6 := a2 && b6
    let pp3_6 := a3 && b6
    let pp4_6 := a4 && b6
    let pp5_6 := a5 && b6
    let pp6_6 := a6 && b6
    let x0_1 := pp0_1 ^^ pp1_0
    let s0_1 := x0_1
    let nx0_1 := !x0_1
    let k0_1 := nx0_1 && pp0_1
    let x1_1 := pp1_1 ^^ pp2_0
    let s1_1 := x1_1 ^^ k0_1
    let nx1_1 := !x1_1
    let k1_1 := (x1_1 && k0_1) || (nx1_1 && pp1_1)
    let x2_1 := pp2_1 ^^ pp3_0
    let s2_1 := x2_1 ^^ k1_1
    let nx2_1 := !x2_1
    let k2_1 := (x2_1 && k1_1) || (nx2_1 && pp2_1)
    let x3_1 := pp3_1 ^^ pp4_0
    let s3_1 := x3_1 ^^ k2_1
    let nx3_1 := !x3_1
    let k3_1 := (x3_1 && k2_1) || (nx3_1 && pp3_1)
    let x4_1 := pp4_1 ^^ pp5_0
    let s4_1 := x4_1 ^^ k3_1
    let nx4_1 := !x4_1
    let k4_1 := (x4_1 && k3_1) || (nx4_1 && pp4_1)
    let x5_1 := pp5_1 ^^ pp6_0
    let s5_1 := x5_1 ^^ k4_1
    let nx5_1 := !x5_1
    let k5_1 := (x5_1 && k4_1) || (nx5_1 && pp5_1)
    let x6_1 := pp6_1
    let s6_1 := x6_1 ^^ k5_1
    let nx6_1 := !x6_1
    let k6_1 := (x6_1 && k5_1) || (nx6_1 && pp6_1)
    let x0_2 := pp0_2 ^^ s1_1
    let s0_2 := x0_2
    let nx0_2 := !x0_2
    let k0_2 := nx0_2 && pp0_2
    let x1_2 := pp1_2 ^^ s2_1
    let s1_2 := x1_2 ^^ k0_2
    let nx1_2 := !x1_2
    let k1_2 := (x1_2 && k0_2) || (nx1_2 && pp1_2)
    let x2_2 := pp2_2 ^^ s3_1
    let s2_2 := x2_2 ^^ k1_2
    let nx2_2 := !x2_2
    let k2_2 := (x2_2 && k1_2) || (nx2_2 && pp2_2)
    let x3_2 := pp3_2 ^^ s4_1
    let s3_2 := x3_2 ^^ k2_2
    let nx3_2 := !x3_2
    let k3_2 := (x3_2 && k2_2) || (nx3_2 && pp3_2)
    let x4_2 := pp4_2 ^^ s5_1
    let s4_2 := x4_2 ^^ k3_2
    let nx4_2 := !x4_2
    let k4_2 := (x4_2 && k3_2) || (nx4_2 && pp4_2)
    let x5_2 := pp5_2 ^^ s6_1
    let s5_2 := x5_2 ^^ k4_2
    let nx5_2 := !x5_2
    let k5_2 := (x5_2 && k4_2) || (nx5_2 && pp5_2)
    let x6_2 := pp6_2 ^^ k6_1
    let s6_2 := x6_2 ^^ k5_2
    let nx6_2 := !x6_2
    let k6_2 := (x6_2 && k5_2) || (nx6_2 && pp6_2)
    let x0_3 := pp0_3 ^^ s1_2
    let s0_3 := x0_3
    let nx0_3 := !x0_3
    let k0_3 := nx0_3 && pp0_3
    let x1_3 := pp1_3 ^^ s2_2
    let s1_3 := x1_3 ^^ k0_3
    let nx1_3 := !x1_3
    let k1_3 := (x1_3 && k0_3) || (nx1_3 && pp1_3)
    let x2_3 := pp2_3 ^^ s3_2
    let s2_3 := x2_3 ^^ k1_3
    let nx2_3 := !x2_3
    let k2_3 := (x2_3 && k1_3) || (nx2_3 && pp2_3)
    let x3_3 := pp3_3 ^^ s4_2
    let s3_3 := x3_3 ^^ k2_3
    let nx3_3 := !x3_3
    let k3_3 := (x3_3 && k2_3) || (nx3_3 && pp3_3)
    let x4_3 := pp4_3 ^^ s5_2
    let s4_3 := x4_3 ^^ k3_3
    let nx4_3 := !x4_3
    let k4_3 := (x4_3 && k3_3) || (nx4_3 && pp4_3)
    let x5_3 := pp5_3 ^^ s6_2
    let s5_3 := x5_3 ^^ k4_3
    let nx5_3 := !x5_3
    let k5_3 := (x5_3 && k4_3) || (nx5_3 && pp5_3)
    let x6_3 := pp6_3 ^^ k6_2
    let s6_3 := x6_3 ^^ k5_3
    let nx6_3 := !x6_3
    let k6_3 := (x6_3 && k5_3) || (nx6_3 && pp6_3)
    let x0_4 := pp0_4 ^^ s1_3
    let s0_4 := x0_4
    let nx0_4 := !x0_4
    let k0_4 := nx0_4 && pp0_4
    let x1_4 := pp1_4 ^^ s2_3
    let s1_4 := x1_4 ^^ k0_4
    let nx1_4 := !x1_4
    let k1_4 := (x1_4 && k0_4) || (nx1_4 && pp1_4)
    let x2_4 := pp2_4 ^^ s3_3
    let s2_4 := x2_4 ^^ k1_4
    let nx2_4 := !x2_4
    let k2_4 := (x2_4 && k1_4) || (nx2_4 && pp2_4)
    let x3_4 := pp3_4 ^^ s4_3
    let s3_4 := x3_4 ^^ k2_4
    let nx3_4 := !x3_4
    let k3_4 := (x3_4 && k2_4) || (nx3_4 && pp3_4)
    let x4_4 := pp4_4 ^^ s5_3
    let s4_4 := x4_4 ^^ k3_4
    let nx4_4 := !x4_4
    let k4_4 := (x4_4 && k3_4) || (nx4_4 && pp4_4)
    let x5_4 := pp5_4 ^^ s6_3
    let s5_4 := x5_4 ^^ k4_4
    let nx5_4 := !x5_4
    let k5_4 := (x5_4 && k4_4) || (nx5_4 && pp5_4)
    let x6_4 := pp6_4 ^^ k6_3
    let s6_4 := x6_4 ^^ k5_4
    let nx6_4 := !x6_4
    let k6_4 := (x6_4 && k5_4) || (nx6_4 && pp6_4)
    let x0_5 := pp0_5 ^^ s1_4
    let s0_5 := x0_5
    let nx0_5 := !x0_5
    let k0_5 := nx0_5 && pp0_5
    let x1_5 := pp1_5 ^^ s2_4
    let s1_5 := x1_5 ^^ k0_5
    let nx1_5 := !x1_5
    let k1_5 := (x1_5 && k0_5) || (nx1_5 && pp1_5)
    let x2_5 := pp2_5 ^^ s3_4
    let s2_5 := x2_5 ^^ k1_5
    let nx2_5 := !x2_5
    let k2_5 := (x2_5 && k1_5) || (nx2_5 && pp2_5)
    let x3_5 := pp3_5 ^^ s4_4
    let s3_5 := x3_5 ^^ k2_5
    let nx3_5 := !x3_5
    let k3_5 := (x3_5 && k2_5) || (nx3_5 && pp3_5)
    let x4_5 := pp4_5 ^^ s5_4
    let s4_5 := x4_5 ^^ k3_5
    let nx4_5 := !x4_5
    let k4_5 := (x4_5 && k3_5) || (nx4_5 && pp4_5)
    let x5_5 := pp5_5 ^^ s6_4
    let s5_5 := x5_5 ^^ k4_5
    let nx5_5 := !x5_5
    let k5_5 := (x5_5 && k4_5) || (nx5_5 && pp5_5)
    let x6_5 := pp6_5 ^^ k6_4
    let s6_5 := x6_5 ^^ k5_5
    let nx6_5 := !x6_5
    let k6_5 := (x6_5 && k5_5) || (nx6_5 && pp6_5)
    let x0_6 := pp0_6 ^^ s1_5
    let s0_6 := x0_6
    let nx0_6 := !x0_6
    let k0_6 := nx0_6 && pp0_6
    let x1_6 := pp1_6 ^^ s2_5
    let s1_6 := x1_6 ^^ k0_6
    let nx1_6 := !x1_6
    let k1_6 := (x1_6 && k0_6) || (nx1_6 && pp1_6)
    let x2_6 := pp2_6 ^^ s3_5
    let s2_6 := x2_6 ^^ k1_6
    let nx2_6 := !x2_6
    let k2_6 := (x2_6 && k1_6) || (nx2_6 && pp2_6)
    let x3_6 := pp3_6 ^^ s4_5
    let s3_6 := x3_6 ^^ k2_6
    let nx3_6 := !x3_6
    let k3_6 := (x3_6 && k2_6) || (nx3_6 && pp3_6)
    let x4_6 := pp4_6 ^^ s5_5
    let s4_6 := x4_6 ^^ k3_6
    let nx4_6 := !x4_6
    let k4_6 := (x4_6 && k3_6) || (nx4_6 && pp4_6)
    let x5_6 := pp5_6 ^^ s6_5
    let s5_6 := x5_6 ^^ k4_6
    let nx5_6 := !x5_6
    let k5_6 := (x5_6 && k4_6) || (nx5_6 && pp5_6)
    let x6_6 := pp6_6 ^^ k6_5
    let s6_6 := x6_6 ^^ k5_6
    let nx6_6 := !x6_6
    let k6_6 := (x6_6 && k5_6) || (nx6_6 && pp6_6)
    [pp0_0, s0_1, s4_6, s5_6, s6_6, k6_6, s0_2, s0_3, s0_4, s0_5, s0_6, s1_6, s2_6, s3_6]

/-- `p = a * b` as a 8x8 Wallace-tree multiplier: word-level 3:2 carry-save compressors, Kogge-Stone final adder, no * and no + (tools/gen_hard.py; mirrors `circuits/mul8_wallace/spec.v`). -/
def mul8_wallace : Spec where
  name := "mul8_wallace"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "b0", "b1", "b2", "b3", "b4", "b5", "b6", "b7"]
  outputs := ["p0", "p1", "p10", "p11", "p12", "p13", "p14", "p15", "p2", "p3", "p4", "p5", "p6", "p7",
    "p8", "p9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let a5 := x 5
    let a6 := x 6
    let a7 := x 7
    let b0 := x 8
    let b1 := x 9
    let b2 := x 10
    let b3 := x 11
    let b4 := x 12
    let b5 := x 13
    let b6 := x 14
    let b7 := x 15
    let A : BitVec 16 := (BitVec.ofBool a7 ++ BitVec.ofBool a6 ++ BitVec.ofBool a5 ++ BitVec.ofBool a4 ++ BitVec.ofBool a3 ++ BitVec.ofBool a2 ++ BitVec.ofBool a1 ++ BitVec.ofBool a0).zeroExtend 16
    let r0 : BitVec 16 := (A <<< 0) &&& (BitVec.ofBool b0).signExtend 16
    let r1 : BitVec 16 := (A <<< 1) &&& (BitVec.ofBool b1).signExtend 16
    let r2 : BitVec 16 := (A <<< 2) &&& (BitVec.ofBool b2).signExtend 16
    let r3 : BitVec 16 := (A <<< 3) &&& (BitVec.ofBool b3).signExtend 16
    let r4 : BitVec 16 := (A <<< 4) &&& (BitVec.ofBool b4).signExtend 16
    let r5 : BitVec 16 := (A <<< 5) &&& (BitVec.ofBool b5).signExtend 16
    let r6 : BitVec 16 := (A <<< 6) &&& (BitVec.ofBool b6).signExtend 16
    let r7 : BitVec 16 := (A <<< 7) &&& (BitVec.ofBool b7).signExtend 16
    let s0 : BitVec 16 := r0 ^^^ r1 ^^^ r2
    let m0 : BitVec 16 := (r0 &&& r1) ||| (r0 &&& r2) ||| (r1 &&& r2)
    let c0 : BitVec 16 := m0 <<< 1
    let s1 : BitVec 16 := r3 ^^^ r4 ^^^ r5
    let m1 : BitVec 16 := (r3 &&& r4) ||| (r3 &&& r5) ||| (r4 &&& r5)
    let c1 : BitVec 16 := m1 <<< 1
    let s2 : BitVec 16 := s0 ^^^ c0 ^^^ s1
    let m2 : BitVec 16 := (s0 &&& c0) ||| (s0 &&& s1) ||| (c0 &&& s1)
    let c2 : BitVec 16 := m2 <<< 1
    let s3 : BitVec 16 := c1 ^^^ r6 ^^^ r7
    let m3 : BitVec 16 := (c1 &&& r6) ||| (c1 &&& r7) ||| (r6 &&& r7)
    let c3 : BitVec 16 := m3 <<< 1
    let s4 : BitVec 16 := s2 ^^^ c2 ^^^ s3
    let m4 : BitVec 16 := (s2 &&& c2) ||| (s2 &&& s3) ||| (c2 &&& s3)
    let c4 : BitVec 16 := m4 <<< 1
    let s5 : BitVec 16 := s4 ^^^ c4 ^^^ c3
    let m5 : BitVec 16 := (s4 &&& c4) ||| (s4 &&& c3) ||| (c4 &&& c3)
    let c5 : BitVec 16 := m5 <<< 1
    let G0 : BitVec 16 := s5 &&& c5
    let T0 : BitVec 16 := s5 ^^^ c5
    let G1 : BitVec 16 := G0 ||| (T0 &&& (G0 <<< 1))
    let T1 : BitVec 16 := T0 &&& (T0 <<< 1)
    let G2 : BitVec 16 := G1 ||| (T1 &&& (G1 <<< 2))
    let T2 : BitVec 16 := T1 &&& (T1 <<< 2)
    let G3 : BitVec 16 := G2 ||| (T2 &&& (G2 <<< 4))
    let T3 : BitVec 16 := T2 &&& (T2 <<< 4)
    let G4 : BitVec 16 := G3 ||| (T3 &&& (G3 <<< 8))
    let P : BitVec 16 := T0 ^^^ (G4 <<< 1)
    [P.getLsbD 0, P.getLsbD 1, P.getLsbD 10, P.getLsbD 11, P.getLsbD 12, P.getLsbD 13, P.getLsbD 14, P.getLsbD 15, P.getLsbD 2, P.getLsbD 3, P.getLsbD 4, P.getLsbD 5, P.getLsbD 6, P.getLsbD 7, P.getLsbD 8, P.getLsbD 9]

/-- `p = a * b` as a 8x8 array multiplier with the structure of the gen_mul.py layout (rows of ripple full adders in the tile's gate form), explicit gates (tools/gen_hard.py; mirrors `circuits/mul8_array/spec.v`). -/
def mul8_array : Spec where
  name := "mul8_array"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "b0", "b1", "b2", "b3", "b4", "b5", "b6", "b7"]
  outputs := ["p0", "p1", "p10", "p11", "p12", "p13", "p14", "p15", "p2", "p3", "p4", "p5", "p6", "p7",
    "p8", "p9"]
  eval x :=
    let a0 := x 0
    let a1 := x 1
    let a2 := x 2
    let a3 := x 3
    let a4 := x 4
    let a5 := x 5
    let a6 := x 6
    let a7 := x 7
    let b0 := x 8
    let b1 := x 9
    let b2 := x 10
    let b3 := x 11
    let b4 := x 12
    let b5 := x 13
    let b6 := x 14
    let b7 := x 15
    let pp0_0 := a0 && b0
    let pp1_0 := a1 && b0
    let pp2_0 := a2 && b0
    let pp3_0 := a3 && b0
    let pp4_0 := a4 && b0
    let pp5_0 := a5 && b0
    let pp6_0 := a6 && b0
    let pp7_0 := a7 && b0
    let pp0_1 := a0 && b1
    let pp1_1 := a1 && b1
    let pp2_1 := a2 && b1
    let pp3_1 := a3 && b1
    let pp4_1 := a4 && b1
    let pp5_1 := a5 && b1
    let pp6_1 := a6 && b1
    let pp7_1 := a7 && b1
    let pp0_2 := a0 && b2
    let pp1_2 := a1 && b2
    let pp2_2 := a2 && b2
    let pp3_2 := a3 && b2
    let pp4_2 := a4 && b2
    let pp5_2 := a5 && b2
    let pp6_2 := a6 && b2
    let pp7_2 := a7 && b2
    let pp0_3 := a0 && b3
    let pp1_3 := a1 && b3
    let pp2_3 := a2 && b3
    let pp3_3 := a3 && b3
    let pp4_3 := a4 && b3
    let pp5_3 := a5 && b3
    let pp6_3 := a6 && b3
    let pp7_3 := a7 && b3
    let pp0_4 := a0 && b4
    let pp1_4 := a1 && b4
    let pp2_4 := a2 && b4
    let pp3_4 := a3 && b4
    let pp4_4 := a4 && b4
    let pp5_4 := a5 && b4
    let pp6_4 := a6 && b4
    let pp7_4 := a7 && b4
    let pp0_5 := a0 && b5
    let pp1_5 := a1 && b5
    let pp2_5 := a2 && b5
    let pp3_5 := a3 && b5
    let pp4_5 := a4 && b5
    let pp5_5 := a5 && b5
    let pp6_5 := a6 && b5
    let pp7_5 := a7 && b5
    let pp0_6 := a0 && b6
    let pp1_6 := a1 && b6
    let pp2_6 := a2 && b6
    let pp3_6 := a3 && b6
    let pp4_6 := a4 && b6
    let pp5_6 := a5 && b6
    let pp6_6 := a6 && b6
    let pp7_6 := a7 && b6
    let pp0_7 := a0 && b7
    let pp1_7 := a1 && b7
    let pp2_7 := a2 && b7
    let pp3_7 := a3 && b7
    let pp4_7 := a4 && b7
    let pp5_7 := a5 && b7
    let pp6_7 := a6 && b7
    let pp7_7 := a7 && b7
    let x0_1 := pp0_1 ^^ pp1_0
    let s0_1 := x0_1
    let nx0_1 := !x0_1
    let k0_1 := nx0_1 && pp0_1
    let x1_1 := pp1_1 ^^ pp2_0
    let s1_1 := x1_1 ^^ k0_1
    let nx1_1 := !x1_1
    let k1_1 := (x1_1 && k0_1) || (nx1_1 && pp1_1)
    let x2_1 := pp2_1 ^^ pp3_0
    let s2_1 := x2_1 ^^ k1_1
    let nx2_1 := !x2_1
    let k2_1 := (x2_1 && k1_1) || (nx2_1 && pp2_1)
    let x3_1 := pp3_1 ^^ pp4_0
    let s3_1 := x3_1 ^^ k2_1
    let nx3_1 := !x3_1
    let k3_1 := (x3_1 && k2_1) || (nx3_1 && pp3_1)
    let x4_1 := pp4_1 ^^ pp5_0
    let s4_1 := x4_1 ^^ k3_1
    let nx4_1 := !x4_1
    let k4_1 := (x4_1 && k3_1) || (nx4_1 && pp4_1)
    let x5_1 := pp5_1 ^^ pp6_0
    let s5_1 := x5_1 ^^ k4_1
    let nx5_1 := !x5_1
    let k5_1 := (x5_1 && k4_1) || (nx5_1 && pp5_1)
    let x6_1 := pp6_1 ^^ pp7_0
    let s6_1 := x6_1 ^^ k5_1
    let nx6_1 := !x6_1
    let k6_1 := (x6_1 && k5_1) || (nx6_1 && pp6_1)
    let x7_1 := pp7_1
    let s7_1 := x7_1 ^^ k6_1
    let nx7_1 := !x7_1
    let k7_1 := (x7_1 && k6_1) || (nx7_1 && pp7_1)
    let x0_2 := pp0_2 ^^ s1_1
    let s0_2 := x0_2
    let nx0_2 := !x0_2
    let k0_2 := nx0_2 && pp0_2
    let x1_2 := pp1_2 ^^ s2_1
    let s1_2 := x1_2 ^^ k0_2
    let nx1_2 := !x1_2
    let k1_2 := (x1_2 && k0_2) || (nx1_2 && pp1_2)
    let x2_2 := pp2_2 ^^ s3_1
    let s2_2 := x2_2 ^^ k1_2
    let nx2_2 := !x2_2
    let k2_2 := (x2_2 && k1_2) || (nx2_2 && pp2_2)
    let x3_2 := pp3_2 ^^ s4_1
    let s3_2 := x3_2 ^^ k2_2
    let nx3_2 := !x3_2
    let k3_2 := (x3_2 && k2_2) || (nx3_2 && pp3_2)
    let x4_2 := pp4_2 ^^ s5_1
    let s4_2 := x4_2 ^^ k3_2
    let nx4_2 := !x4_2
    let k4_2 := (x4_2 && k3_2) || (nx4_2 && pp4_2)
    let x5_2 := pp5_2 ^^ s6_1
    let s5_2 := x5_2 ^^ k4_2
    let nx5_2 := !x5_2
    let k5_2 := (x5_2 && k4_2) || (nx5_2 && pp5_2)
    let x6_2 := pp6_2 ^^ s7_1
    let s6_2 := x6_2 ^^ k5_2
    let nx6_2 := !x6_2
    let k6_2 := (x6_2 && k5_2) || (nx6_2 && pp6_2)
    let x7_2 := pp7_2 ^^ k7_1
    let s7_2 := x7_2 ^^ k6_2
    let nx7_2 := !x7_2
    let k7_2 := (x7_2 && k6_2) || (nx7_2 && pp7_2)
    let x0_3 := pp0_3 ^^ s1_2
    let s0_3 := x0_3
    let nx0_3 := !x0_3
    let k0_3 := nx0_3 && pp0_3
    let x1_3 := pp1_3 ^^ s2_2
    let s1_3 := x1_3 ^^ k0_3
    let nx1_3 := !x1_3
    let k1_3 := (x1_3 && k0_3) || (nx1_3 && pp1_3)
    let x2_3 := pp2_3 ^^ s3_2
    let s2_3 := x2_3 ^^ k1_3
    let nx2_3 := !x2_3
    let k2_3 := (x2_3 && k1_3) || (nx2_3 && pp2_3)
    let x3_3 := pp3_3 ^^ s4_2
    let s3_3 := x3_3 ^^ k2_3
    let nx3_3 := !x3_3
    let k3_3 := (x3_3 && k2_3) || (nx3_3 && pp3_3)
    let x4_3 := pp4_3 ^^ s5_2
    let s4_3 := x4_3 ^^ k3_3
    let nx4_3 := !x4_3
    let k4_3 := (x4_3 && k3_3) || (nx4_3 && pp4_3)
    let x5_3 := pp5_3 ^^ s6_2
    let s5_3 := x5_3 ^^ k4_3
    let nx5_3 := !x5_3
    let k5_3 := (x5_3 && k4_3) || (nx5_3 && pp5_3)
    let x6_3 := pp6_3 ^^ s7_2
    let s6_3 := x6_3 ^^ k5_3
    let nx6_3 := !x6_3
    let k6_3 := (x6_3 && k5_3) || (nx6_3 && pp6_3)
    let x7_3 := pp7_3 ^^ k7_2
    let s7_3 := x7_3 ^^ k6_3
    let nx7_3 := !x7_3
    let k7_3 := (x7_3 && k6_3) || (nx7_3 && pp7_3)
    let x0_4 := pp0_4 ^^ s1_3
    let s0_4 := x0_4
    let nx0_4 := !x0_4
    let k0_4 := nx0_4 && pp0_4
    let x1_4 := pp1_4 ^^ s2_3
    let s1_4 := x1_4 ^^ k0_4
    let nx1_4 := !x1_4
    let k1_4 := (x1_4 && k0_4) || (nx1_4 && pp1_4)
    let x2_4 := pp2_4 ^^ s3_3
    let s2_4 := x2_4 ^^ k1_4
    let nx2_4 := !x2_4
    let k2_4 := (x2_4 && k1_4) || (nx2_4 && pp2_4)
    let x3_4 := pp3_4 ^^ s4_3
    let s3_4 := x3_4 ^^ k2_4
    let nx3_4 := !x3_4
    let k3_4 := (x3_4 && k2_4) || (nx3_4 && pp3_4)
    let x4_4 := pp4_4 ^^ s5_3
    let s4_4 := x4_4 ^^ k3_4
    let nx4_4 := !x4_4
    let k4_4 := (x4_4 && k3_4) || (nx4_4 && pp4_4)
    let x5_4 := pp5_4 ^^ s6_3
    let s5_4 := x5_4 ^^ k4_4
    let nx5_4 := !x5_4
    let k5_4 := (x5_4 && k4_4) || (nx5_4 && pp5_4)
    let x6_4 := pp6_4 ^^ s7_3
    let s6_4 := x6_4 ^^ k5_4
    let nx6_4 := !x6_4
    let k6_4 := (x6_4 && k5_4) || (nx6_4 && pp6_4)
    let x7_4 := pp7_4 ^^ k7_3
    let s7_4 := x7_4 ^^ k6_4
    let nx7_4 := !x7_4
    let k7_4 := (x7_4 && k6_4) || (nx7_4 && pp7_4)
    let x0_5 := pp0_5 ^^ s1_4
    let s0_5 := x0_5
    let nx0_5 := !x0_5
    let k0_5 := nx0_5 && pp0_5
    let x1_5 := pp1_5 ^^ s2_4
    let s1_5 := x1_5 ^^ k0_5
    let nx1_5 := !x1_5
    let k1_5 := (x1_5 && k0_5) || (nx1_5 && pp1_5)
    let x2_5 := pp2_5 ^^ s3_4
    let s2_5 := x2_5 ^^ k1_5
    let nx2_5 := !x2_5
    let k2_5 := (x2_5 && k1_5) || (nx2_5 && pp2_5)
    let x3_5 := pp3_5 ^^ s4_4
    let s3_5 := x3_5 ^^ k2_5
    let nx3_5 := !x3_5
    let k3_5 := (x3_5 && k2_5) || (nx3_5 && pp3_5)
    let x4_5 := pp4_5 ^^ s5_4
    let s4_5 := x4_5 ^^ k3_5
    let nx4_5 := !x4_5
    let k4_5 := (x4_5 && k3_5) || (nx4_5 && pp4_5)
    let x5_5 := pp5_5 ^^ s6_4
    let s5_5 := x5_5 ^^ k4_5
    let nx5_5 := !x5_5
    let k5_5 := (x5_5 && k4_5) || (nx5_5 && pp5_5)
    let x6_5 := pp6_5 ^^ s7_4
    let s6_5 := x6_5 ^^ k5_5
    let nx6_5 := !x6_5
    let k6_5 := (x6_5 && k5_5) || (nx6_5 && pp6_5)
    let x7_5 := pp7_5 ^^ k7_4
    let s7_5 := x7_5 ^^ k6_5
    let nx7_5 := !x7_5
    let k7_5 := (x7_5 && k6_5) || (nx7_5 && pp7_5)
    let x0_6 := pp0_6 ^^ s1_5
    let s0_6 := x0_6
    let nx0_6 := !x0_6
    let k0_6 := nx0_6 && pp0_6
    let x1_6 := pp1_6 ^^ s2_5
    let s1_6 := x1_6 ^^ k0_6
    let nx1_6 := !x1_6
    let k1_6 := (x1_6 && k0_6) || (nx1_6 && pp1_6)
    let x2_6 := pp2_6 ^^ s3_5
    let s2_6 := x2_6 ^^ k1_6
    let nx2_6 := !x2_6
    let k2_6 := (x2_6 && k1_6) || (nx2_6 && pp2_6)
    let x3_6 := pp3_6 ^^ s4_5
    let s3_6 := x3_6 ^^ k2_6
    let nx3_6 := !x3_6
    let k3_6 := (x3_6 && k2_6) || (nx3_6 && pp3_6)
    let x4_6 := pp4_6 ^^ s5_5
    let s4_6 := x4_6 ^^ k3_6
    let nx4_6 := !x4_6
    let k4_6 := (x4_6 && k3_6) || (nx4_6 && pp4_6)
    let x5_6 := pp5_6 ^^ s6_5
    let s5_6 := x5_6 ^^ k4_6
    let nx5_6 := !x5_6
    let k5_6 := (x5_6 && k4_6) || (nx5_6 && pp5_6)
    let x6_6 := pp6_6 ^^ s7_5
    let s6_6 := x6_6 ^^ k5_6
    let nx6_6 := !x6_6
    let k6_6 := (x6_6 && k5_6) || (nx6_6 && pp6_6)
    let x7_6 := pp7_6 ^^ k7_5
    let s7_6 := x7_6 ^^ k6_6
    let nx7_6 := !x7_6
    let k7_6 := (x7_6 && k6_6) || (nx7_6 && pp7_6)
    let x0_7 := pp0_7 ^^ s1_6
    let s0_7 := x0_7
    let nx0_7 := !x0_7
    let k0_7 := nx0_7 && pp0_7
    let x1_7 := pp1_7 ^^ s2_6
    let s1_7 := x1_7 ^^ k0_7
    let nx1_7 := !x1_7
    let k1_7 := (x1_7 && k0_7) || (nx1_7 && pp1_7)
    let x2_7 := pp2_7 ^^ s3_6
    let s2_7 := x2_7 ^^ k1_7
    let nx2_7 := !x2_7
    let k2_7 := (x2_7 && k1_7) || (nx2_7 && pp2_7)
    let x3_7 := pp3_7 ^^ s4_6
    let s3_7 := x3_7 ^^ k2_7
    let nx3_7 := !x3_7
    let k3_7 := (x3_7 && k2_7) || (nx3_7 && pp3_7)
    let x4_7 := pp4_7 ^^ s5_6
    let s4_7 := x4_7 ^^ k3_7
    let nx4_7 := !x4_7
    let k4_7 := (x4_7 && k3_7) || (nx4_7 && pp4_7)
    let x5_7 := pp5_7 ^^ s6_6
    let s5_7 := x5_7 ^^ k4_7
    let nx5_7 := !x5_7
    let k5_7 := (x5_7 && k4_7) || (nx5_7 && pp5_7)
    let x6_7 := pp6_7 ^^ s7_6
    let s6_7 := x6_7 ^^ k5_7
    let nx6_7 := !x6_7
    let k6_7 := (x6_7 && k5_7) || (nx6_7 && pp6_7)
    let x7_7 := pp7_7 ^^ k7_6
    let s7_7 := x7_7 ^^ k6_7
    let nx7_7 := !x7_7
    let k7_7 := (x7_7 && k6_7) || (nx7_7 && pp7_7)
    [pp0_0, s0_1, s3_7, s4_7, s5_7, s6_7, s7_7, k7_7, s0_2, s0_3, s0_4, s0_5, s0_6, s0_7, s1_7, s2_7]

/-- The specs of tools/gen_hard.py (hard miters); `Tools/SpecTableHard.lean` prints them. -/
def hard : List Spec :=
  [mul4, mul5, mul6, mul7, mul8, add4_cla, add4_ks, add8_cla, add8_ks, add12_cla, add12_ks,
    add15_cla, add15_ks, mul3_wallace, mul3_array, mul4_wallace, mul4_array, mul5_wallace,
    mul5_array, mul6_wallace, mul6_array, mul7_wallace, mul7_array, mul8_wallace, mul8_array]

/-! Locality, needed by the kernel-only route of layouts with at most 8 inputs. -/

theorem mul4_local : mul4.Local := by spec_local mul4
theorem mul3_wallace_local : mul3_wallace.Local := by spec_local mul3_wallace
theorem mul3_array_local : mul3_array.Local := by spec_local mul3_array
theorem mul4_wallace_local : mul4_wallace.Local := by spec_local mul4_wallace
theorem mul4_array_local : mul4_array.Local := by spec_local mul4_array

end Specs
end Redstone

/-! ### Computer parts: ALUs and hex seven-segment decoders

Specs of `circuits/alu4`, `alu8`, `sevenseg`, `sevenseg2` (appended after the benchmark; they are
collected in `Specs.parts`, not in `Specs.all`). Positions are tied to port names by `decide`. -/

namespace Redstone.Specs

/-- `n`-bit ALU of tools/gen_alu.py, op = {op1, op0}: 00 `a + b`, 01 `a + ~b + 1` (= a - b; the carry
is 1 iff there is no borrow), 10 `a AND b`, 11 `a XOR b` (carry 0). Output `k` of `outBits` shows result
bit `k` (bit `n` = cout). -/
@[rs_simp] def alu (n : Nat) (aPos bPos : List Nat) (op0Pos op1Pos : Nat) (outBits : List Nat)
    (x : Nat → Bool) : List Bool :=
  let a := word x aPos 0 n
  let b := word x bPos 0 n
  let sum := a.zeroExtend (n + 1) + b.zeroExtend (n + 1)
  let dif := a.zeroExtend (n + 1) + (~~~b).zeroExtend (n + 1) + 1#(n + 1)
  let andW := (a &&& b).zeroExtend (n + 1)
  let xorW := (a ^^^ b).zeroExtend (n + 1)
  outBits.map fun k =>
    bif x op1Pos then (bif x op0Pos then xorW.getLsbD k else andW.getLsbD k)
    else (bif x op0Pos then dif.getLsbD k else sum.getLsbD k)

/-- Positions ↔ port names of an ALU spec: `a<i>`, `b<i>`, `op0`, `op1`, nothing else; outputs
`cout` (bit `n`) and `y<k>`. -/
def aluPortsOK (S : Spec) (n : Nat) (aPos bPos : List Nat) (op0Pos op1Pos : Nat) (outBits : List Nat) :
    Bool :=
  aPos.map (S.inputs.getD · "") == bitNames "a" n && bPos.map (S.inputs.getD · "") == bitNames "b" n &&
  S.inputs.getD op0Pos "" == "op0" && S.inputs.getD op1Pos "" == "op1" &&
  S.inputs.length == 2 * n + 2 &&
  S.outputs == outBits.map (fun k => if k = n then "cout" else "y" ++ toString k)

def alu4 : Spec where
  name := "alu4"
  inputs := ["a0", "a1", "a2", "a3", "b0", "b1", "b2", "b3", "op0", "op1"]
  outputs := ["cout", "y0", "y1", "y2", "y3"]
  eval := alu 4 [0, 1, 2, 3] [4, 5, 6, 7] 8 9 [4, 0, 1, 2, 3]

theorem alu4_ports : aluPortsOK alu4 4 [0, 1, 2, 3] [4, 5, 6, 7] 8 9 [4, 0, 1, 2, 3] = true := by decide

def alu8 : Spec where
  name := "alu8"
  inputs := ["a0", "a1", "a2", "a3", "a4", "a5", "a6", "a7", "b0", "b1", "b2", "b3", "b4", "b5", "b6",
    "b7", "op0", "op1"]
  outputs := ["cout", "y0", "y1", "y2", "y3", "y4", "y5", "y6", "y7"]
  eval := alu 8 [0, 1, 2, 3, 4, 5, 6, 7] [8, 9, 10, 11, 12, 13, 14, 15] 16 17 [8, 0, 1, 2, 3, 4, 5, 6, 7]

theorem alu8_ports : aluPortsOK alu8 8 [0, 1, 2, 3, 4, 5, 6, 7] [8, 9, 10, 11, 12, 13, 14, 15] 16 17
    [8, 0, 1, 2, 3, 4, 5, 6, 7] = true := by decide

/-- Segment of a hex digit `v`: bit `v` of the 16-bit mask `m` (bit `k` = digit `k`). -/
@[rs_simp] def segOf (m : BitVec 16) (v : BitVec 4) : Bool := (m >>> v.zeroExtend 16).getLsbD 0

/-- Segments a … g of the hex digit `v`; glyphs 0-9 A b C d E F as in the spec.v files (6 with its top
bar, 7 = a b c, 9 with its bottom bar). -/
@[rs_simp] def hex7 (v : BitVec 4) : List Bool :=
  [segOf 0xD7ED#16 v, segOf 0x279F#16 v, segOf 0x2FFB#16 v, segOf 0x7B6D#16 v, segOf 0xFD45#16 v,
    segOf 0xDF71#16 v, segOf 0xEF7C#16 v]

/-- `[p0, q0, p1, q1, …]` -/
@[rs_simp] def interleave : List Bool → List Bool → List Bool
  | p :: ps, q :: qs => p :: q :: interleave ps qs
  | _, _ => []

def sevenseg : Spec where
  name := "sevenseg"
  inputs := ["d0", "d1", "d2", "d3"]
  outputs := ["a", "b", "c", "d", "e", "f", "g"]
  eval x := hex7 (word x [0, 1, 2, 3] 0 4)

/-- Outputs sorted by name: `a0 a1 b0 b1 …`; `<s>0` shows the low digit `x3..x0`, `<s>1` the high
digit `x7..x4`. -/
def sevenseg2 : Spec where
  name := "sevenseg2"
  inputs := ["x0", "x1", "x2", "x3", "x4", "x5", "x6", "x7"]
  outputs := ["a0", "a1", "b0", "b1", "c0", "c1", "d0", "d1", "e0", "e1", "f0", "f1", "g0", "g1"]
  eval x := interleave (hex7 (word x [0, 1, 2, 3] 0 4)) (hex7 (word x [4, 5, 6, 7] 0 4))

/-- The glyph table, digit by digit (a … g): the masks above spell 0-9 A b C d E F. -/
theorem hex7_table :
    (List.range 16).map (fun v => hex7 (BitVec.ofNat 4 v)) =
      [[true, true, true, true, true, true, false], [false, true, true, false, false, false, false],
       [true, true, false, true, true, false, true], [true, true, true, true, false, false, true],
       [false, true, true, false, false, true, true], [true, false, true, true, false, true, true],
       [true, false, true, true, true, true, true], [true, true, true, false, false, false, false],
       [true, true, true, true, true, true, true], [true, true, true, true, false, true, true],
       [true, true, true, false, true, true, true], [false, false, true, true, true, true, true],
       [true, false, false, true, true, true, false], [false, true, true, true, true, false, true],
       [true, false, false, true, true, true, true], [true, false, false, false, true, true, true]] := by
  decide

/-- The four computer parts (cross-checked against their spec.v like `Specs.all`, see
results/computer_parts/README.md). -/
def parts : List Spec := [alu4, alu8, sevenseg, sevenseg2]

theorem alu4_local : alu4.Local := by spec_local alu4
theorem alu8_local : alu8.Local := by spec_local alu8
theorem sevenseg_local : sevenseg.Local := by spec_local sevenseg
theorem sevenseg2_local : sevenseg2.Local := by spec_local sevenseg2

end Redstone.Specs
