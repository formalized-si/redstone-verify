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

Circuit: half_adder. Inputs: a, b. Outputs: s, c. Seed layout: 96 blocks.
You MUST respond using an edit name, description, and the exact SEARCH/REPLACE diff format shown below to indicate changes:

<NAME>
A shortened name summarizing the edit you are proposing. Lowercase, no spaces, underscores allowed.
</NAME>

<DESCRIPTION>
A description and argumentation process of the edit you are proposing.
</DESCRIPTION>

<DIFF>
<<<<<<< SEARCH
# Original code to find and replace (must match exactly including indentation)
=======
# New replacement code
>>>>>>> REPLACE

</DIFF>


Example of a valid diff format:
<DIFF>
<<<<<<< SEARCH
for i in range(m):
    for j in range(p):
        for k in range(n):
            C[i, j] += A[i, k] * B[k, j]
=======
# Reorder loops for better memory access pattern
for i in range(m):
    for k in range(n):
        for j in range(p):
            C[i, j] += A[i, k] * B[k, j]
>>>>>>> REPLACE

</DIFF>

* You may only modify text that lies below a line containing "EVOLVE-BLOCK-START" and above the next "EVOLVE-BLOCK-END". Everything outside those markers is read-only.
* Do not repeat the markers "EVOLVE-BLOCK-START" and "EVOLVE-BLOCK-END" in the SEARCH/REPLACE blocks.  
* Every block’s SEARCH section must be copied **verbatim** from the current file, including indentation.
* You can propose multiple independent edits. SEARCH/REPLACE blocks follow one after another. DO NOT ADD ANY OTHER TEXT BETWEEN THESE BLOCKS.
* Make sure the file still runs after your changes.

# Previous Messages

[]

# User Request

Here are the performance metrics of a set of previously implemented programs:

# Prior programs

```python
# EVOLVE-BLOCK-START
LAYOUT = '''
name: half_adder_seed
% textbook cells: XOR = 3-torch (m=NOR(a,b), p=NOR(a,m), q=NOR(b,m), s=p|q); AND = NOR(NOT a, NOT b)
layer
w    w    w    w    #    tE   w    .    .    .    .
w    .    .    .    w    .    w    .    .    .    .
L:a  w    #    tE   w    .    w    .    .    .    .
w    .    w    .    w    .    w    w    O:s  .    .
w    .    w    .    w    .    w    .    .    .    .
w    .    L:b  w    #    tE   w    .    .    .    .
w    .    w    .    .    .    .    .    .    .    .
w    .    w    .    .    .    .    .    .    .    .
w    .    w    w    #    tE   w    .    .    .    .
w    .    .    .    .    .    w    w    #    tE   O:c
w    w    w    w    #    tE   w    .    .    .    .
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT

```

Performance metrics:
Combined score to maximize: 1.00
verdict: ACCEPT; blocks: 96; volume: 242; first_fail: None

Text feedback:
J1 ACCEPT: 96 blocks (seed 96), volume 242. Score 1.000; fewer blocks is better.

```python
# EVOLVE-BLOCK-START
LAYOUT = '''
name: ha_cand_v4
% XOR: C1=a-b, C2=b-a strongly power block X; hops use repeater -> via block -> dust.
% V dust on X exports s at L2 through two repeaters: N -> lamp s, S -> side of C3 (c = b - s).
layer
.    .    .    .    .
L:a  r1E  #    w    .
w    sE   #    sW   w
.    w    #    r1W  #
.    .    #    #    #
layer
.    .    O:s  .    .
.    .    r1N  .    .
.    .    w    .    .
.    .    r1S  .    L:b
.    O:c  sW   w    w
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT

```

Performance metrics:
Combined score to maximize: 2.82
verdict: ACCEPT; blocks: 34; volume: 75; first_fail: None

Text feedback:
J1 ACCEPT: 34 blocks (seed 96), volume 75. Score 2.824; fewer blocks is better.

```python
# EVOLVE-BLOCK-START
LAYOUT = '''
name: ha_cand_v4
% XOR: C1=a-b, C2=b-a strongly power block X; hops use repeater -> via block -> dust.
% V dust on X exports s at L2 through two repeaters: N -> lamp s, S -> side of C3 (c = b - s).
layer
.    .    .    .    .
L:a  r1E  #    w    .
w    sE   #    sW   w
.    w    #    r1W  #
.    .    #    #    #
layer
.    .    O:s  .    .
.    .    r1N  .    .
.    .    w    .    .
.    .    r1S  .    L:b
.    O:c  sW   w    w
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT

```

Performance metrics:
Combined score to maximize: 2.82
verdict: ACCEPT; blocks: 34; volume: 75; first_fail: None

Text feedback:
J1 ACCEPT: 34 blocks (seed 96), volume 75. Score 2.824; fewer blocks is better.

```python
# EVOLVE-BLOCK-START
LAYOUT = '''
name: ha_cand_v4
% XOR: C1=a-b, C2=b-a strongly power block X; hops use repeater -> via block -> dust.
% V dust on X exports s at L2 through two repeaters: N -> lamp s, S -> side of C3 (c = b - s).
layer
.    .    .    .    .
L:a  r1E  #    w    .
w    sE   #    sW   w
.    w    #    r1W  #
.    .    #    #    #
layer
.    .    O:s  .    .
.    .    r1N  .    .
.    .    w    .    .
.    .    r1S  .    L:b
.    O:c  sW   w    w
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT
```

Performance metrics:
Combined score to maximize: 2.82
verdict: ACCEPT; blocks: 34; volume: 75; first_fail: None

Text feedback:
J1 ACCEPT: 34 blocks (seed 96), volume 75. Score 2.824; fewer blocks is better.


# Current program

Here is the current program we are trying to improve (you will need to propose a modification to it below):

```python
# EVOLVE-BLOCK-START
LAYOUT = '''
name: ha_cand_v4
% XOR: C1=a-b, C2=b-a strongly power block X; hops use repeater -> via block -> dust.
% V dust on X exports s at L2 through two repeaters: N -> lamp s, S -> side of C3 (c = b - s).
layer
.    .    .    .    .
L:a  r1E  #    w    .
w    sE   #    sW   w
.    w    #    r1W  #
.    .    #    #    #
layer
.    .    O:s  .    .
.    .    r1N  .    .
.    .    w    .    .
.    .    r1S  .    L:b
.    O:c  sW   w    w
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT
```

Here are the performance metrics of the program:

Combined score to maximize: 2.82
verdict: ACCEPT; blocks: 34; volume: 75; first_fail: None

Here is additional text feedback about the current program:

J1 ACCEPT: 34 blocks (seed 96), volume 75. Score 2.824; fewer blocks is better.


# Instructions

Make sure that the changes you propose are consistent with each other. For example, if you refer to a new config variable somewhere, you should also propose a change to add that variable.

Note that the changes you propose will be applied sequentially, so you should assume that the previous changes have already been applied when writing the SEARCH block.

# Task

Suggest a new idea to improve the performance of the code that is inspired by your expert knowledge of the considered subject.
Your goal is to maximize the `combined_score` of the program.
Describe each change with a SEARCH/REPLACE block.

IMPORTANT: Do not rewrite the entire program - focus on targeted improvements.
