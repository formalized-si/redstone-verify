#!/usr/bin/env python3
"""Tick-level model of the redstone subset, on the redpiler graph (`rsv graph` JSON).

Two executable models, both stepping once per redstone tick (rt):

  SyncModel   the synchronous model formalised in lean/Redstone/Tick.lean. Every component is a
              small state machine (output strength + one countdown timer). In a tick, all due
              components fire at once and read the outputs *before* the tick; then every component
              without a pending timer compares itself with its inputs and schedules (the "update"
              pass). Wires are instant (the graph's link distances).
  EventModel  a mirror of MCHPRS' scheduling: due ticks are processed one at a time in priority
              order (Highest, Higher, High, Normal) and FIFO within a priority, and a component's
              change is seen at once by everything processed after it in the same tick. Used to
              explain where the synchronous model and the engine differ. Superseded by the Lean
              exact model (lean/Redstone/TickExact.lean, run by tools/tick_exact.py), which also
              takes redpiler's per-run forward-link order, per-link inputs and the initial
              comparator strengths from graph.json (lean/README.md, G3).

Component rules (both models; from mchprs_redstone / redpiler direct backend at a056d7f3):
  lever       output = 15 * input, changes between ticks.
  torch       if output != (max input == 0 ? 15 : 0) and no tick pending: tick in 1 rt;
              the tick recomputes from the inputs at that moment.
  comparator  if output != f(base, side) and no tick pending: tick in 1 rt; the tick recomputes.
  repeater    (delay d, no side inputs) if (base > 0) != powered and no tick pending: tick in d rt.
              Tick: powered and input off -> off; unpowered -> on, and if the input is already
              off, another tick in d rt (pulse extension: every output pulse lasts >= d rt).
              A pending tick masks input changes (pulses shorter than d are stretched or eaten).
  lamp        turns on at once when an input is > 0; when lit and all inputs are 0: tick in 2 rt
              (vanilla schedules on every such update, without a pending check), the tick turns
              it off if the inputs are still 0.
  constant    fixed strength.

  tickmodel.py L.rsl --seq 1,0,1 [--model sync|event]   # per-rt trace of the model
  tickmodel.py L.rsl --seq 1,0,1 --compare [--backend redstone|redpiler]
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RSV = os.environ.get("RSV", os.path.join(ROOT, "rsv", "target", "release", "rsv"))
HIGHEST, HIGHER, HIGH, NORMAL = range(4)


def sat(x, d):
    return x - d if x > d else 0


def cmp_out(mode, b, s):
    if mode == "subtract":
        return sat(b, s)
    return b if b >= s else 0


class Graph:
    def __init__(self, g):
        self.g = g
        self.nodes = {n["id"]: n for n in g["nodes"] if n["type"] != "wire"}
        for n in self.nodes.values():
            if n["type"] not in ("lever", "constant", "torch", "repeater", "comparator", "lamp"):
                raise ValueError(f"unsupported node {n['type']}")
            if n["type"] == "repeater" and any(e["side"] for e in n["inputs"]):
                raise ValueError("locking repeater (side input) is not modelled")
            if n["type"] == "comparator" and n["params"].get("far_input") is not None:
                raise ValueError("comparator far_input is not modelled")
        self.lever_idx = {n["id"]: g["inputs"].index(n["name"]) for n in self.nodes.values() if n["type"] == "lever"}
        self.lamp_of = {n["name"]: n["id"] for n in self.nodes.values() if n["type"] == "lamp"}
        self.outs = [self.lamp_of[o] for o in g["outputs"]]
        self.users = {i: [] for i in self.nodes}
        for i, n in self.nodes.items():
            for e in n["inputs"]:
                self.users[e["src"]].append(i)

    def inputs(self, out, i):
        """(max base, max side, max all) delivered to node i."""
        b = s = 0
        for e in self.nodes[i]["inputs"]:
            v = sat(out[e["src"]], e["ss"])
            if e["side"]:
                s = max(s, v)
            else:
                b = max(b, v)
        return b, s, max(b, s)


class SyncModel:
    """staged=False: all due components fire together. staged=True: they fire in four
    synchronous stages by MCHPRS tick priority (repeater facing a diode; repeater turning off;
    repeater turning on or comparator facing a diode; everything else), each stage seeing the
    outputs of the earlier ones, with an update pass after each stage."""

    def __init__(self, graph, init_out, staged=True):
        self.G = graph
        self.out = dict(init_out)
        self.timer = {i: 0 for i in graph.nodes}
        self.staged = staged

    def prio(self, i):
        n = self.G.nodes[i]
        fd = bool(n["params"].get("facing_diode"))
        if n["type"] == "repeater":
            return HIGHEST if fd else (HIGHER if self.out[i] else HIGH)
        if n["type"] == "comparator":
            return HIGH if fd else NORMAL
        return NORMAL

    def target(self, i, out):
        n = self.G.nodes[i]
        b, s, a = self.G.inputs(out, i)
        t = n["type"]
        if t == "torch":
            return 15 if a == 0 else 0
        if t == "comparator":
            return cmp_out(n["params"]["mode"], b, s)
        if t == "repeater":
            return 15 if b > 0 else 0
        if t == "lamp":
            return 15 if a > 0 else 0
        return out[i]

    def update(self):
        out = self.out
        for i, n in self.G.nodes.items():
            t = n["type"]
            if t in ("lever", "constant"):
                continue
            want = self.target(i, out)
            if t == "lamp":
                if out[i] == 0 and want:
                    out[i] = 15
                elif out[i] and not want and self.timer[i] == 0:
                    self.timer[i] = 2
            elif self.timer[i] == 0 and want != out[i]:
                self.timer[i] = n["params"].get("delay", 1) if t == "repeater" else 1

    def set_inputs(self, vec, sequential=True):
        """Atomic input change, or (sequential=True, what `rsv trace` and a player do) one lever
        at a time in input order, with an update pass after each: a lamp can see the
        intermediate lever state and schedule a turn-off from it."""
        for k in range(len(self.G.g["inputs"])):
            for i, kk in self.G.lever_idx.items():
                if kk == k and self.out[i] != (15 if vec >> k & 1 else 0):
                    self.out[i] = 15 if vec >> k & 1 else 0
                    if sequential:
                        self.update()
        self.update()

    def tick(self):
        # a due component stays "pending" (timer 1) until it fires in its stage, so the update
        # passes of earlier stages cannot reschedule it (MCHPRS removes the entry when it runs)
        due = []
        for i in self.G.nodes:
            if self.timer[i] == 1:
                due.append(i)
            elif self.timer[i] > 1:
                self.timer[i] -= 1
        if not self.staged:
            self.fire(due)
            return
        stages = [[], [], [], []]
        for i in due:
            stages[self.prio(i)].append(i)
        for st in stages:
            self.fire(st)

    def fire(self, due):
        old = dict(self.out)
        for i in due:
            self.timer[i] = 0
        for i in due:
            n = self.G.nodes[i]
            t = n["type"]
            want = self.target(i, old)
            if t in ("torch", "comparator"):
                self.out[i] = want
            elif t == "repeater":
                if old[i] and not want:
                    self.out[i] = 0
                elif not old[i]:
                    self.out[i] = 15
                    if not want:
                        self.timer[i] = n["params"]["delay"]
            elif t == "lamp":
                if old[i] and not want:
                    self.out[i] = 0
        self.update()

    def lamps(self):
        return [1 if self.out[i] else 0 for i in self.G.outs]


class EventModel:
    """Priority + FIFO event queue, updates propagate immediately (redpiler direct backend)."""

    def __init__(self, graph, init_out):
        self.G = graph
        self.out = dict(init_out)
        self.pending = {i: False for i in graph.nodes}
        self.now = 0
        self.queue = {}  # time -> [list per priority]

    def schedule(self, i, delay, prio):
        self.pending[i] = True
        self.queue.setdefault(self.now + delay, [[], [], [], []])[prio].append(i)

    def facing_diode(self, i):
        return bool(self.G.nodes[i]["params"].get("facing_diode"))

    def update_node(self, i):
        n = self.G.nodes[i]
        t = n["type"]
        b, s, a = self.G.inputs(self.out, i)
        if t == "repeater":
            if self.pending[i]:
                return
            should = b > 0
            if should != (self.out[i] > 0):
                prio = HIGHEST if self.facing_diode(i) else (HIGH if should else HIGHER)
                self.schedule(i, n["params"]["delay"], prio)
        elif t == "torch":
            if not self.pending[i] and (self.out[i] > 0) != (a == 0):
                self.schedule(i, 1, NORMAL)
        elif t == "comparator":
            if not self.pending[i] and cmp_out(n["params"]["mode"], b, s) != self.out[i]:
                self.schedule(i, 1, HIGH if self.facing_diode(i) else NORMAL)
        elif t == "lamp":
            if self.out[i] and a == 0:
                self.schedule(i, 2, NORMAL)
            elif not self.out[i] and a > 0:
                self.out[i] = 15

    def set_node(self, i, v):
        old = self.out[i]
        self.out[i] = v
        for e_user in self.G.users[i]:
            for e in self.G.nodes[e_user]["inputs"]:
                if e["src"] == i and sat(old, e["ss"]) != sat(v, e["ss"]):
                    self.update_node(e_user)
                    break

    def tick_node(self, i):
        n = self.G.nodes[i]
        self.pending[i] = False
        t = n["type"]
        b, s, a = self.G.inputs(self.out, i)
        if t == "repeater":
            if self.out[i] and b == 0:
                self.set_node(i, 0)
            elif not self.out[i]:
                if b == 0:
                    self.schedule(i, n["params"]["delay"], HIGHER)
                self.set_node(i, 15)
        elif t == "torch":
            want = 15 if a == 0 else 0
            if want != self.out[i]:
                self.set_node(i, want)
        elif t == "comparator":
            want = cmp_out(n["params"]["mode"], b, s)
            if want != self.out[i]:
                self.set_node(i, want)
        elif t == "lamp":
            if self.out[i] and a == 0:
                self.set_node(i, 0)

    def set_inputs(self, vec, sequential=True):
        for k in range(len(self.G.g["inputs"])):
            for i, kk in self.G.lever_idx.items():
                v = 15 if vec >> k & 1 else 0
                if kk == k and v != self.out[i]:
                    self.set_node(i, v)

    def tick(self):
        self.now += 1
        qs = self.queue.pop(self.now, [[], [], [], []])
        for q in qs:
            for i in q:
                self.tick_node(i)

    def lamps(self):
        return [1 if self.out[i] else 0 for i in self.G.outs]


def settle_bound(g):
    """Critical path in rt: arrival(n) = max over sources + delay(n), with torch/comparator 1,
    repeater its delay, lamp 2 (turn-off delay), levers/constants 0. Longest over all nodes."""
    G = Graph(g)
    memo = {}

    def arr(i, stack=()):
        if i in memo:
            return memo[i]
        if i in stack:
            raise ValueError("feedback loop")
        n = G.nodes[i]
        d = {"torch": 1, "comparator": 1, "lamp": 2, "lever": 0, "constant": 0}.get(n["type"])
        if d is None:
            d = n["params"]["delay"]
        memo[i] = d + max([arr(e["src"], stack + (i,)) for e in n["inputs"]], default=0)
        return memo[i]
    return max(arr(i) for i in G.nodes)


def make_model(kind, G, init):
    return {"sync": lambda: SyncModel(G, init, staged=False), "staged": lambda: SyncModel(G, init, staged=True),
            "event": lambda: EventModel(G, init)}[kind]()


def run_model(model, seq):
    """Per input vector: state after applying it, then after one tick (as `rsv trace --hold 1`)."""
    rows = []
    for v in seq:
        model.set_inputs(v)
        a = (model.lamps(), dict(model.out))
        model.tick()
        rows.append((a, (model.lamps(), dict(model.out))))
    return rows


def engine_trace(layout, seq, backend="redstone"):
    r = subprocess.run([RSV, "trace", layout, "--seq", ",".join(map(str, seq)), "--hold", "1",
                        "--backend", backend], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-300:])
    return json.loads(r.stdout)


def init_state(graph, trace):
    """Model state = the engine's settled state before the first input (all levers off)."""
    first = trace["segments"][0]["ticks"][0]
    ids = [n["id"] for n in trace["nodes"]]
    out = dict(zip(ids, first["ss"]))
    for i, n in graph.nodes.items():
        if n["type"] == "constant":
            out[i] = n["state"]["output_strength"]
        out.setdefault(i, 0)
    return out


def compare(layout, graph_json, seq, backend="redstone", kind="sync", strengths=True):
    """Tick-by-tick comparison; returns list of (step, phase, what, model, engine)."""
    G = Graph(graph_json)
    tr = engine_trace(layout, [0] + list(seq), backend)
    init = init_state(G, tr)
    model = make_model(kind, G, init)
    rows = run_model(model, [0] + list(seq))
    ids = [n["id"] for n in tr["nodes"]]
    # comparator strengths are not observable on redpiler (block entity is not flushed)
    cmp_ids = {n["id"] for n in tr["nodes"] if n["type"] == "comparator"}
    diffs = []
    for k, (seg, (ma, mb)) in enumerate(zip(tr["segments"], rows)):
        for phase, snap, (ml, mo) in (("input", seg["ticks"][0], ma), ("tick", seg["ticks"][1], mb)):
            if snap["lamps"] != ml:
                diffs.append((k, phase, "lamps", ml, snap["lamps"]))
            elif strengths:
                for i, v in zip(ids, snap["ss"]):
                    mv = mo.get(i, 0)
                    if backend == "redpiler" and i in cmp_ids:
                        mv, v = mv > 0, v > 0
                    if mv != v:
                        diffs.append((k, phase, f"node {i} {G.nodes[i]['type']}", mo.get(i), v))
                        break
    return diffs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("layout")
    ap.add_argument("--seq", required=True, help="one input vector per redstone tick")
    ap.add_argument("--model", default="sync", choices=["sync", "staged", "event"])
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--backend", default="redstone")
    a = ap.parse_args()
    seq = [int(v) for v in a.seq.split(",")]
    g = json.loads(subprocess.run([RSV, "graph", a.layout], capture_output=True, text=True, check=True).stdout)
    if a.compare:
        d = compare(a.layout, g, seq, a.backend, a.model)
        print(json.dumps({"layout": a.layout, "model": a.model, "backend": a.backend, "diffs": d[:20],
                          "agree": not d}))
        sys.exit(0 if not d else 1)
    G = Graph(g)
    tr = engine_trace(a.layout, [0], a.backend)
    model = make_model(a.model, G, init_state(G, tr))
    for k, ((la, _), (lb, _)) in enumerate(run_model(model, seq)):
        print(k, seq[k], la, lb)


if __name__ == "__main__":
    main()
