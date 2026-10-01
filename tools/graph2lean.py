#!/usr/bin/env python3
"""Redpiler CompileGraph (JSON from `rsv graph`) -> Lean certificate file.

  graph2lean.py graph.json --spec SPEC --name NAME [--source L.rsl] [-o out.lean]
  graph2lean.py graph.json --spec SPEC --name NAME --eval V1,V2,...   (evaluation file, no proof)

This is an independent second path to the Verilog model of tools/graph2v.py: it never reads or
writes Verilog. It only transcribes the graph into Lean data (lean/Redstone/Semantics.lean:
`Layout`, `Node`, `Edge`), dropping wire nodes (observers only), listing the other nodes in a
topological order and keeping their graph.json ids. All semantics lives in Lean; the emitted
theorem is `Implements layout Specs.SPEC`, proved by `decide` (ports, well-formedness,
topological order) and `bv_decide` (every steady state lights the lamps as the spec says).
For at most --kernel-max inputs (default 8) the same theorem is proved a second time without
bv_decide, by kernel evaluation over all input vectors (`implements_kernel`).

Gate mode (tools/verify.py, stage `lean`): --spec-ref NAME names the spec by its full Lean name
(e.g. `V2L.xor2.spec` from tools/v2lean.py), --prelude FILE inserts that file (the v2lean output)
after the header, --route kernel|bv_decide emits only one proof route and a theorem `certified`,
and --print-axioms appends `#print axioms certified`.

The subset checks below mirror graph2v.py (exit 2: unsupported component, exit 3: feedback
loop) so that a layout outside the subset is rejected before Lean. Lean re-checks the order
(`topoCheck`), levers, repeater side inputs and lamps itself.

Observer outputs (epoch 1, docs/DECISIONS.md; graph.json["observers"]): output o = strength of node
v > 0. A lamp is lit iff the max of its links is non-zero, so o is transcribed as one extra lamp
node (a fresh id): with the wire's links if v is a wire, else with one link of distance 0 from v.
The Lean semantics is unchanged; without observer outputs the output of this file is unchanged.
"""
import argparse
import hashlib
import json
import re
import sys

KINDS = {"lever", "constant", "torch", "repeater", "comparator", "lamp", "wire"}


def die(code, msg):
    print(msg, file=sys.stderr)
    sys.exit(code)


def lean_str(s):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", s or ""):
        die(2, f"bad port name {s!r}: use [A-Za-z_][A-Za-z0-9_]*")
    return f'"{s}"'


def check_subset(nodes):
    errs = []
    for n in nodes.values():
        t = n["type"]
        where = f"node {n['id']} ({t}) at {n['pos']}"
        if t not in KINDS:
            errs.append(f"{where}: unsupported component {n.get('params')}")
            continue
        if t == "repeater" and any(e["side"] for e in n["inputs"]):
            errs.append(f"{where}: locking repeater (side input) is sequential")
        if t == "comparator" and n["params"].get("far_input") is not None:
            errs.append(f"{where}: comparator far_input (container) unsupported")
        if t == "comparator" and n["params"].get("mode") not in ("compare", "subtract"):
            errs.append(f"{where}: comparator mode {n['params'].get('mode')!r}")
        if t == "constant" and not 0 <= n["state"]["output_strength"] <= 15:
            errs.append(f"{where}: constant strength {n['state']['output_strength']}")
        if t == "lever" and n["inputs"]:
            errs.append(f"{where}: lever with incoming links")
        if t == "wire":
            continue
        for e in n["inputs"]:
            if not (isinstance(e["ss"], int) and 0 <= e["ss"] <= 15):
                errs.append(f"{where}: link distance {e['ss']} outside 0..15")
            src = nodes.get(e["src"])
            if src is None:
                errs.append(f"{where}: link from missing node {e['src']}")
            elif src["type"] == "wire":
                errs.append(f"{where}: link from wire node {e['src']} (wires must be observers)")
    if errs:
        die(2, "\n".join("UNSUPPORTED: " + e for e in errs))


def topo_order(nodes):
    """Kahn's algorithm over non-wire nodes, smallest ready id first (deterministic)."""
    import heapq
    live = {i: n for i, n in nodes.items() if n["type"] != "wire"}
    indeg = {i: 0 for i in live}
    users = {i: [] for i in live}
    for i, n in live.items():
        for e in n["inputs"]:
            indeg[i] += 1
            users[e["src"]].append(i)
    ready = [i for i, d in indeg.items() if d == 0]
    heapq.heapify(ready)
    order = []
    while ready:
        i = heapq.heappop(ready)
        order.append(i)
        for u in users[i]:
            indeg[u] -= 1
            if indeg[u] == 0:
                heapq.heappush(ready, u)
    if len(order) != len(live):
        stuck = sorted(i for i in live if indeg[i] > 0)
        die(3, "SEQUENTIAL: feedback loop among nodes " + ", ".join(
            f"{live[i]['type']}{live[i]['pos'][0]}" for i in stuck[:8]))
    return order


def kind(n, inputs):
    t = n["type"]
    if t == "lever":
        if n["name"] not in inputs:
            die(2, f"lever {n['id']} named {n['name']!r} is not an input")
        return f".lever {inputs.index(n['name'])}"
    if t == "constant":
        return f".const {n['state']['output_strength']}"
    if t == "comparator":
        return f".comparator .{n['params']['mode']}"
    return {"torch": ".torch", "repeater": ".repeater", "lamp": ".lamp"}[t]


def edge(e):
    return f"⟨{e['src']}, {e['ss']}, {'true' if e['side'] else 'false'}⟩"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("graph")
    ap.add_argument("--spec", required=True, help="Lean spec name in Redstone.Specs (= Verilog module); "
                    "'none' with --eval evaluates the model only")
    ap.add_argument("--name", required=True, help="namespace suffix: Generated.<name>")
    ap.add_argument("--source", default=None, help="layout file, for the header only")
    ap.add_argument("-o", "--out")
    ap.add_argument("--eval", help="comma-separated input vectors: emit #eval lines instead of theorems")
    ap.add_argument("--tick", type=int, help="emit a tick-level settle certificate with this many ticks instead")
    ap.add_argument("--kernel-max", type=int, default=8,
                    help="also emit a kernel-only proof (decide over all input vectors) up to this many inputs")
    ap.add_argument("--spec-ref", help="full Lean name of the spec (instead of Specs.<--spec>)")
    ap.add_argument("--prelude", help="Lean text inserted after the header (e.g. tools/v2lean.py --no-header output)")
    ap.add_argument("--route", choices=["both", "kernel", "bv_decide"], default="both",
                    help="kernel: only implements_kernel; bv_decide: only the bv_decide proof; both (default): "
                         "bv_decide, plus the kernel route up to --kernel-max inputs")
    ap.add_argument("--print-axioms", action="store_true", help="append #print axioms certified")
    a = ap.parse_args()
    if a.spec_ref is not None and not re.fullmatch(r"(?:[A-Za-z_][A-Za-z0-9_]*|«[A-Za-z_][A-Za-z0-9_]*»)(\.(?:[A-Za-z_][A-Za-z0-9_]*|«[A-Za-z_][A-Za-z0-9_]*»))*", a.spec_ref):
        die(1, f"bad --spec-ref {a.spec_ref!r}")
    if (a.route != "both" or a.print_axioms) and (a.tick is not None or a.eval is not None):
        die(1, "--route/--print-axioms apply to the certificate only")

    raw = open(a.graph, "rb").read()
    g = json.loads(raw)
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", a.name) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", a.spec):
        die(1, f"bad --name {a.name!r} or --spec {a.spec!r}")
    nodes = {n["id"]: n for n in g["nodes"]}
    if len(nodes) != len(g["nodes"]):
        die(2, "duplicate node ids")
    fresh = max(nodes, default=-1) + 1
    for o, i in sorted(g.get("observers", {}).items()):  # epoch 1: one virtual lamp per observer output
        v = nodes.get(i)
        if v is None or v["type"] not in ("wire", "torch", "repeater", "comparator", "lever", "constant"):
            die(2, f"observer output {o!r}: node {i} is not a wire/torch/repeater/comparator/lever/constant")
        links = v["inputs"] if v["type"] == "wire" else [{"src": i, "ss": 0, "side": False}]
        nodes[fresh] = {"id": fresh, "type": "lamp", "name": o, "pos": v["pos"], "params": {},
                        "state": {}, "inputs": links, "observer_of": i}
        fresh += 1
    check_subset(nodes)
    inputs, outputs = list(g["inputs"]), list(g["outputs"])
    ins = [lean_str(s) for s in inputs]
    outs = [lean_str(s) for s in outputs]
    lamps = {}
    for n in nodes.values():
        if n["type"] == "lamp":
            if n["name"] in lamps:
                die(2, f"two lamps named {n['name']!r}")
            lamps[n["name"]] = n["id"]
    missing = [o for o in outputs if o not in lamps]
    if missing:
        die(2, f"outputs without a lamp: {missing}")
    order = topo_order(nodes)

    src = a.source or a.graph
    src = src.replace("\n", " ")
    ns = f"GeneratedTick.{a.name}" if a.tick is not None else f"Generated.{a.name}"
    L = [f"-- generated by tools/graph2lean.py from {src} -- do not edit",
         f"-- graph.json sha256 {hashlib.sha256(raw).hexdigest()}",
         f"-- {len(order)} nodes ({len(nodes) - len(order)} wire nodes dropped), "
         f"{sum(len(nodes[i]['inputs']) for i in order)} links",
         "import Redstone" + ("\nimport Redstone.Tick" + (f"\nimport Generated.{a.name}" if a.spec != "none" else "")
                              if a.tick is not None else ""),
         "open Redstone" + (" Redstone.Tick" if a.tick is not None else ""), "",
         *([open(a.prelude).read()] if a.prelude else []),
         "-- deep list literals / long conjunctions (large layouts need more than the default 512)",
         "set_option maxRecDepth 100000", "set_option maxHeartbeats 4000000", "",
         f"namespace {ns}", "",
         "/-- Non-wire nodes of the redpiler graph, graph.json ids, in topological order. -/",
         "def layout : Layout where", "  nodes := ["]
    for k, i in enumerate(order):
        n = nodes[i]
        ed = ", ".join(edge(e) for e in n["inputs"])
        tag = f"{n['type']}{' ' + n['name'] if n.get('name') else ''} @{tuple(n['pos'][0])}"
        if "observer_of" in n:
            tag += f" (observer output: strength of node {n['observer_of']} > 0)"
        sep = "," if k + 1 < len(order) else ""
        extra = ""
        if n["type"] == "repeater":
            extra += f", delay := {n['params']['delay']}"
        if n["type"] in ("repeater", "comparator") and n["params"].get("facing_diode"):
            extra += ", fdiode := true"
        L.append(f"    {{ id := {i}, kind := {kind(n, inputs)}, inputs := [{ed}]{extra} }}{sep}  -- {tag}")
    L += ["  ]",
          f"  inputs := [{', '.join(ins)}]",
          f"  outputs := [{', '.join(outs)}]",
          f"  outIds := [{', '.join(str(lamps[o]) for o in outputs)}]", ""]
    S = a.spec_ref or f"Specs.{a.spec}"
    if a.tick is not None:
        T = a.tick
        if a.spec != "none":  # reuse the G1 certificate's data: one transcription, one trusted copy
            L = L[:L.index("def layout : Layout where")] + [
                f"abbrev layout : Layout := Generated.{a.name}.layout", ""]
        L += [f"/-- From the settled state of any old input, {T} redstone ticks after the levers change to",
              "any new input every node holds the new steady state (tick model `Redstone.Tick`). -/",
              f"theorem settle : SettlesWithin layout.nodes {T} := by",
              "  intro x' x sOld sNew ss mm hOld hNew h0 hrun",
              f"  simp (config := {{ maxSteps := 100000000 }}) only [tick_simp, rs_simp, layout"
              f"{', Generated.' + a.name + '.layout' if a.spec != 'none' else ''}] at hOld hNew h0 hrun ⊢",
              "  bv_decide (config := { timeout := 600, embeddedConstraintSubst := false })", "",
              f"theorem settle_topoEval (x' x : Inputs) : ∀ n ∈ layout.nodes,",
              f"    (cycles x layout.nodes {T} (settled x' layout.nodes)).out n.id = topoEval x layout.nodes n.id :=",
              "  settles (topoCheck_sound (by decide)) settle x' x"]
        if a.spec != "none":
            L += ["", f"/-- ... so the lamps show the spec {T} ticks after any input change (with G1's certificate). -/",
                  f"theorem settle_spec (x' x : Inputs) :",
                  f"    layout.read (cycles x layout.nodes {T} (settled x' layout.nodes)).out = {S}.eval x := by",
                  f"  rw [← (Generated.{a.name}.implements).topoEval x]",
                  "  unfold Layout.read",
                  "  apply List.map_congr_left",
                  "  intro i hi",
                  "  obtain ⟨n, hn, rfl⟩ := List.mem_map.mp (Layout.outIds_mem (by decide) i hi)",
                  "  rw [settle_topoEval x' x n hn]"]
    elif a.eval is not None:
        vecs = [int(v, 0) for v in a.eval.split(",") if v.strip()]
        L.append("def bits (v : Nat) : Inputs := fun k => v.testBit k")
        L.append("def show01 (bs : List Bool) : String := \" \".intercalate (bs.map fun b => if b then \"1\" else \"0\")")
        spec = f"{S}.eval (bits v)" if a.spec != "none" else "[]"
        L.append(f"#eval for v in {vecs} do")
        L.append(f"  IO.println s!\"EVAL {{v}} model {{show01 (layout.read (topoEval (bits v) layout.nodes))}}"
                 f" spec {{show01 ({spec})}}\"")
    else:
        if a.route in ("both", "bv_decide"):
            L += ["/-- Every steady state, under every lever assignment, lights the lamps as the spec says. -/",
                  f"theorem steady_correct : ∀ (x : Inputs) (s : State), Steady x layout.nodes s →",
                  f"    layout.read s = {S}.eval x := by",
                  "  intro x s h",
                  f"  simp only [rs_simp, layout, {S}] at h ⊢",
                  "  bv_decide", "",
                  f"theorem implements : Implements layout {S} :=",
                  "  ⟨rfl, rfl, by decide, topoCheck_sound (by decide), steady_correct⟩", "",
                  "/-- For every lever assignment the settled lamps (topological evaluation = the unique",
                  "steady state, `Redstone.steady_iff_topoEval`) equal the spec. -/",
                  f"theorem correct : ∀ x : Inputs, layout.read (topoEval x layout.nodes) = {S}.eval x :=",
                  "  implements.topoEval"]
        if a.route == "kernel" or (a.route == "both" and len(inputs) <= a.kernel_max):
            L += ["",
                  f"/-- The same statement without `bv_decide` (no native-code axiom): the kernel evaluates",
                  f"`topoEval` on all 2^{len(inputs)} input vectors (`Redstone.implements_of_check`). -/",
                  f"theorem implements_kernel : Implements layout {S} :=",
                  f"  implements_of_check rfl rfl (by decide) (topoCheck_sound (by decide)) {S}_local",
                  "    (by decide +kernel)"]
        if a.route != "both":
            L += ["", f"/-- The gate's theorem ({a.route} route). -/",
                  f"theorem certified : Implements layout {S} := "
                  + ("implements_kernel" if a.route == "kernel" else "implements")]
    L += ["", f"end {ns}", ""]
    if a.print_axioms:
        L += [f"#print axioms {ns}.certified", ""]
    text = "\n".join(L)
    if a.out:
        open(a.out, "w").write(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
