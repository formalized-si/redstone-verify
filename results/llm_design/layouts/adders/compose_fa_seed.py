# compose the full-adder seed from two copies of the half-adder cell + routing
HA = """w w w w # tE w . . . .
w . . . w . w . . . .
X w # tE w . w . . . .
w . w . w . w w S . .
w . w . w . w . . . .
w . Y w # tE w . . . .
w . w . . . . . . . .
w . w . . . . . . . .
w . w w # tE w . . . .
w . . . . . w w # tE C
w w w w # tE w . . . ."""
W, H = 24, 15
g = [["." for _ in range(W)] for _ in range(H)]
def put(x, z, t):
    assert g[z][x] == "." or g[z][x] == t, (x, z, g[z][x], t)
    g[z][x] = t
def cell(ox, oz, X, Y, S, C):
    for r, line in enumerate(HA.split("\n")):
        for c, t in enumerate(line.split()):
            if t == ".": continue
            t = {"X": X, "Y": Y, "S": S, "C": C}.get(t, t)
            put(ox + c, oz + r, t)
cell(0, 0, "L:a", "L:b", "w", "w")        # HA1: s1 -> dust, c1 -> dust
cell(12, 1, "w", "L:cin", "O:s", "w")     # HA2: X = s1, Y = cin
for x in (8, 9, 10): put(x, 3, "w")        # s1 to HA2 with a repeater
put(11, 3, "r1E")
for z in range(10, 14): put(10, z, "w")    # c1 down and east
for x in range(11, 22): put(x, 13, "r1E" if x == 15 else "w")
for z in (11, 12): put(22, z, "w")         # c2 down
put(22, 13, "O:cout")
out = ["name: full_adder_seed", "% two textbook half-adder cells (3-torch XOR + 3-torch AND) + wire-OR for cout", "layer"]
for row in g:
    out.append(" ".join(f"{t:<6}" for t in row).rstrip())
open("fa_seed_v1.rsl", "w").write("\n".join(out) + "\n")
print("\n".join(out))
