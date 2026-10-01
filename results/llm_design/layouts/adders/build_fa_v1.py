from comp3d import *
# half-adder v4 cell, local coords (x, layer, z); lever a at (0,1,1), lever b on # at (4,*,3)
V4 = parse("""layer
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
.    O:c  sW   w    w""")
W = World()
I = ((1, 0), (0, 1))
# HA1: XOR(a,b) center X1; lamp s -> S1B block; south carry removed; lever a lifted onto a block
ha1 = dict(V4)
for k in [(2,2,3), (1,2,4), (2,2,4), (3,2,4), (4,2,4), (2,1,4), (3,1,4), (4,1,4), (4,1,3), (4,2,3), (0,1,1)]:
    ha1.pop(k)
ha1[(2,2,0)] = "#"          # S1B, strongly powered by E1
ha1[(0,1,1)] = "#"; ha1[(0,2,1)] = "L:a"
ha1[(4,1,3)] = "L:b"        # floor lever b
place(W, ha1, (0, 0), I)
# c1 = a - s1 : comparator on L2 at (0,0) facing N, back = lever a, E side = dust fed by S1B
W.put(0,1,0,"#"); W.put(0,2,0,"sN")
W.put(1,1,0,"#"); W.put(1,2,0,"w")
W.put(0,2,-1,"O:cout")
# HA2: XOR(s1,cin) lifted by one layer; source = S1B at global (2,0); M: local E->E, local N->S
M = ((1, 0), (0, -1))
ha2 = dict(V4)
ha2.pop((0,1,1))            # lever a replaced by S1B
ha2[(4,2,3)] = "L:cin"
ha2[(1,2,4)] = "#"          # carry c2 into a via block instead of a lamp
for (lx, ly, lz), t in list(ha2.items()):
    pass
place(W, ha2, (2, 1), M, dy=1)   # local (0,1)->(2,0)
# supports under HA2's layer-2 components
for (x, y, z), t in list(W.c.items()):
    if y == 2 and t not in ("#",) and not t.startswith("O:") and (x, 1, z) not in W.c:
        W.put(x, 1, z, "#")
# c2 route at L3 from the via block (3,-3) to a block beside the cout lamp
for (x, z) in [(2,-3), (1,-3), (0,-3), (0,-2)]:
    W.put(x, 2, z, "#"); W.put(x, 3, z, "w")
W.write("fa_cand_v1.rsl", "fa_cand_v1",
        "HA1: comparator XOR(a,b) -> block X1, V dust exports s1 via repeater into block S1B\n"
        "c1 = a - s1 (L2). HA2 = same XOR cell lifted one layer, fed by S1B, s lamp on L3\n"
        "c2 = cin - s (L3) -> via block -> dust route -> block beside cout lamp")
print(open("fa_cand_v1.rsl").read())
