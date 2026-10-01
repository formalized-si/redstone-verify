#!/usr/bin/env python3
"""Figure: verification time vs number of inputs (results/scaling.json -> paper/figs/scaling.pdf)."""
import json
import os
import statistics

import matplotlib
import matplotlib.ticker
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = json.load(open(os.path.join(ROOT, "results", "scaling.json")))
PROOF, SIM, MODEL = "#2a78d6", "#eb6834", "#1baf7a"   # categorical slots 1-3 (validated, light mode)
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"

plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.edgecolor": INK2, "axes.labelcolor": INK,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.linewidth": 0.6})
fig, ax = plt.subplots(figsize=(3.45, 2.2))
MK = dict(ms=3.2, mec="#fcfcfb", mew=0.6)
for fam, marker in (("and", "o"), ("or", "s")):
    rs = sorted((r for r in rows if r["circuit"].startswith(fam)), key=lambda r: r["n"])
    xs = [r["n"] for r in rs]
    ax.plot(xs, [statistics.median(r["prove_certify_s_all"]) for r in rs], color=PROOF, lw=1.2, marker=marker, **MK)
    ex = [r for r in rs if r.get("exhaustive_sim_s")]
    ax.plot([r["n"] for r in ex], [r["exhaustive_sim_s"] for r in ex], color=SIM, lw=1.2, marker=marker, **MK)
    last = ex[-1]
    xe = list(range(last["n"], 33))
    ax.plot(xe, [last["exhaustive_sim_s"] * 2 ** (x - last["n"]) for x in xe], color=SIM, lw=0.8, ls=(0, (3, 2)))
# exhaustive bit-parallel enumeration of the extracted model (tools/baselines.py, median of 5 runs)
bit = {}
for x in json.load(open(os.path.join(ROOT, "results", "scaling_bitsim.json"))):
    fam = "and" if "/and" in x["layout"] else "or"
    assert x["verdicts"]["bitsim"] == ["pass"] and x["stats"]["bitsim"]["n"] == 5
    assert x["last"]["bitsim"]["vectors_enumerated"] == 2 ** x["n_inputs"]
    bit.setdefault(fam, {})[x["n_inputs"]] = x["stats"]["bitsim"]["median"]
for fam, marker in (("and", "o"), ("or", "s")):
    pts = sorted(bit.get(fam, {}).items())
    if pts:
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=MODEL, lw=1.2, marker=marker, **MK)
ax.set_yscale("log")
ax.set_ylim(0.0005, 2e6)
ax.set_xlim(3, 33)
ax.set_xlabel("inputs $N$")
ax.set_ylabel("time (s)")
ax.set_xticks([4, 8, 12, 16, 20, 24, 28, 32])
ax.set_yticks([10.0 ** k for k in range(-3, 7)])
ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
ax.grid(True, which="major", color=GRID, lw=0.5)
ax.set_axisbelow(True)
for s_ in ("top", "right"):
    ax.spines[s_].set_visible(False)
# same axis in familiar units, for reading the extrapolation
sec = ax.secondary_yaxis("right")
sec.set_yscale("log")
sec.set_yticks([1, 60, 3600, 86400])
sec.set_yticklabels(["1 s", "1 min", "1 h", "1 day"])
sec.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
sec.tick_params(labelsize=6.5, length=2, color=INK2, labelcolor=INK2)
sec.spines["right"].set_color(INK2)
sec.spines["right"].set_linewidth(0.6)
ax.text(4.2, 0.8, "proof + LRAT\ncertificate", color=INK, fontsize=7, ha="left", va="bottom")
ax.text(17.4, 250, "exhaustive engine\nsimulation", color=INK, fontsize=7, ha="right", va="bottom")
ax.text(31.5, 60, "exhaustive\nmodel\nenumeration", color=INK, fontsize=7, ha="right", va="bottom", linespacing=1.1)
ax.text(27, 2.5e5, "extrapolated", color=INK2, ha="center", va="bottom", fontsize=6.5)
from matplotlib.lines import Line2D
ax.legend(handles=[Line2D([], [], color=INK2, marker="o", lw=0, ms=3.2, label="AND-$N$"),
                   Line2D([], [], color=INK2, marker="s", lw=0, ms=3.2, label="OR-$N$")],
          loc="upper left", bbox_to_anchor=(0.0, 1.03), frameon=False, fontsize=7, handletextpad=0.2)
fig.tight_layout(pad=0.3)
os.makedirs(os.path.join(ROOT, "paper", "figs"), exist_ok=True)
fig.savefig(os.path.join(ROOT, "paper", "figs", "scaling.pdf"))
fig.savefig(os.path.join(ROOT, "paper", "figs", "scaling.png"), dpi=200)
