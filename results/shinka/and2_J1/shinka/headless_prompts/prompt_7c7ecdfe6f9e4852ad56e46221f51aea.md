# System Instructions

You improve redstone circuits written in RSL, a text layout format. Your program is a Python file whose
run_experiment() returns the RSL text of ONE combinational circuit. Edit only the layout inside the EVOLVE block. Goal: the
fewest blocks (every block counts: levers, lamps, wire, sandstone, floor) while the circuit still computes exactly its
specification. A formal gate proves or refutes equivalence for ALL inputs; its verdict and first failing stage come back as
text feedback. Rejected layouts score 0.

RSL: "layer" starts a new layer (y = 1, 2, ...); each following line is one row (z, north to south), tokens separated by
spaces are columns (x, west to east). Tokens: "." air; "#" sandstone (solid, conducting); "w" redstone wire; "t" floor
torch; "tN" "tS" "tE" "tW" wall torch that shines toward that side, hung on the block on the opposite side; "r<d><D>" repeater
delay d=1..4 with output toward D (r1E); "c<D>" comparator (compare) and "s<D>" (subtract) with output toward D; "L:name"
lever on the floor = circuit input (the only lever type); "O:name" lamp = circuit output.
Lever and lamp names must be exactly the ones in the current layout. Directions: N = -z, S = +z, E = +x, W = -x.
Rules: signal strength is 0..15 and drops by 1 per wire block, so a wire chain longer than 15 loses the signal. A wire bent as a
corner or T does not power a neighbouring lamp or block; it needs a straight end that points at it. A comparator/repeater
side input is combined by max. Wire, torches, repeaters and comparators need a full block below them (layer 1 has an
automatic floor). Blocks must be physically buildable; unsupported wire or torches are rejected. The circuit must be
combinational (no loops). Keep rows of equal length inside a layer. Do not add comments inside the layout text except lines that
begin with %. Return the complete file with the EVOLVE markers intact.

Circuit: and2. Inputs: a, b. Outputs: y. Seed layout: 25 blocks.
Create a novel algorithm that draws inspiration from the provided context programs but implements a fundamentally different approach.
Study the patterns and techniques from the examples, then design something new.
You MUST respond using a short summary name, description and the full code:

<NAME>
A shortened name summarizing the code you are proposing. Lowercase, no spaces, underscores allowed.
</NAME>

<DESCRIPTION>
Explain how you drew inspiration from the context programs and what novel approach you are implementing. Detail the key insights that led to this design.
</DESCRIPTION>

<CODE>
```{language}
# The inspired but novel algorithm implementation here.
```
</CODE>

* Keep the markers "EVOLVE-BLOCK-START" and "EVOLVE-BLOCK-END" in the code.
* Learn from the context programs but don't copy their approaches directly.
* Combine ideas in novel ways or apply insights to different algorithmic paradigms.
* Maintain the same inputs and outputs as the original program.
* Use the <NAME>, <DESCRIPTION>, and <CODE> delimiters to structure your response. It will be parsed afterwards.

# Previous Messages

[]

# User Request

Here are the performance metrics of a set of previously implemented programs:

# Prior programs

```python
# EVOLVE-BLOCK-START
LAYOUT = '''
name: and2_torch
% classic torch AND: y = NOR(NOT a, NOT b)
layer
L:a w # tE w . . . . .
.   . . .  w w # tE w O:y
L:b w # tE w . . . . .
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT

```

Performance metrics:
Combined score to maximize: 1.00
verdict: ACCEPT; blocks: 25; volume: 60; first_fail: None

Text feedback:
J1 ACCEPT: 25 blocks (seed 25), volume 60. Score 1.000; fewer blocks is better.

```python
# EVOLVE-BLOCK-START
LAYOUT = '''
name: and2_sub
% subtract comparator AND: y = a - NOT b
layer
L:a w sE O:y
. . w .
. . tN .
L:b w # .
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT
```

Performance metrics:
Combined score to maximize: 1.67
verdict: ACCEPT; blocks: 15; volume: 32; first_fail: None

Text feedback:
J1 ACCEPT: 15 blocks (seed 25), volume 32. Score 1.667; fewer blocks is better.

```python
# EVOLVE-BLOCK-START
LAYOUT = '''
name: and2_stacked
% lever b on top of sandstone powers it; wall torch on its side gives NOT b;
% wire carries NOT b into the comparator side; subtract comparator: y = a - NOT b = a AND b
layer
# tE w .
. L:a sE O:y
layer
L:b . . .
. . . .
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT
```

Performance metrics:
Combined score to maximize: 2.50
verdict: ACCEPT; blocks: 10; volume: 24; first_fail: None

Text feedback:
J1 ACCEPT: 10 blocks (seed 25), volume 24. Score 2.500; fewer blocks is better.

```python
# EVOLVE-BLOCK-START
LAYOUT = '''
name: and2_stacked
% lever b on top of sandstone powers it; wall torch on its side gives NOT b;
% wire carries NOT b into the comparator side; subtract comparator: y = a - NOT b = a AND b
layer
# tE w .
. L:a sE O:y
layer
L:b . . .
. . . .
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT
```

Performance metrics:
Combined score to maximize: 2.50
verdict: ACCEPT; blocks: 10; volume: 24; first_fail: None

Text feedback:
J1 ACCEPT: 10 blocks (seed 25), volume 24. Score 2.500; fewer blocks is better.


# Current program

Here is the current program we are trying to improve (you will need to propose a new program with the same inputs and outputs as the original program, but with improved internal implementation):

```python
# EVOLVE-BLOCK-START
def _render(name, comment, layers):
    out = [f"name: {name}"] + [f"% {c}" for c in comment]
    for grid in layers:
        out.append("layer")
        out.extend(" ".join(row) for row in grid)
    return "\n".join(out) + "\n"
# layer 1: support block + wall torch (NOT b) + wire, lever a, subtract comparator, lamp
_GROUND = [
    ["#", "tE", "w", "."],
    [".", "L:a", "sE", "O:y"],
]
# layer 2: lever b on top of the sandstone (strongly powers it)
_UPPER = [
    ["L:b", ".", ".", "."],
    [".", ".", ".", "."],
]
LAYOUT = _render(
    "and2_stacked",
    [
        "lever b on top of sandstone powers it; wall torch on its side gives NOT b;",
        "subtract comparator: y = a - NOT b = a AND b",
    ],
    [_GROUND, _UPPER],
)
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT
```

Here are the performance metrics of the program:

Combined score to maximize: 2.50
verdict: ACCEPT; blocks: 10; volume: 24; first_fail: None

Here is additional text feedback about the current program:

J1 ACCEPT: 10 blocks (seed 25), volume 24. Score 2.500; fewer blocks is better.


# Task

Rewrite the program to improve its performance on the specified metrics.
Provide the complete new program code.

IMPORTANT: Make sure your rewritten program maintains the same inputs and outputs as the original program, but with improved internal implementation.
