import sys; sys.path.insert(0, '.')
from grid import *
c = {}
def nand_inv(x_blk, z):          # input wire arrives from the west at (x_blk-1,z); block + tE torch
    c[(1, x_blk, z)] = "#"; c[(1, x_blk + 1, z)] = "tE"
# stage 1: N10 = NAND(N1,N3) rows 0,2 ; N11 = NAND(N3,N6) rows 4,6 ; blocks at x=3
c[(1,0,0)] = "L:N1"; hrun(c, 0, 1, 2)
c[(1,0,3)] = "L:N3"; vrun(c, 1, 2, 4); hrun(c, 2, 1, 2); hrun(c, 4, 1, 2)
c[(1,0,6)] = "L:N6"; hrun(c, 6, 1, 2)
for z in (0, 2, 4, 6): nand_inv(3, z)
vrun(c, 5, 0, 2); vrun(c, 5, 4, 6)          # merge: N10 on (5,0..2), N11 on (5,4..6)
# N10 passes along row 1 to stage 3 (block at x=17)
hrun(c, 1, 6, 16)
# stage 2: N16 = NAND(N2,N11) rows 3,5 ; N19 = NAND(N11,N7) rows 7,9 ; blocks at x=10
hrun(c, 5, 6, 9); vrun(c, 7, 5, 7); hrun(c, 7, 7, 9)   # N11 fan-out
c[(1,8,3)] = "L:N2"; c[(1,9,3)] = "w"
c[(1,8,9)] = "L:N7"; c[(1,9,9)] = "w"
for z in (3, 5, 7, 9): nand_inv(10, z)
vrun(c, 12, 3, 5); vrun(c, 12, 7, 9)       # N16 on (12,3..5), N19 on (12,7..9)
# stage 3: N22 = NAND(N10,N16) rows 1,3 ; N23 = NAND(N16,N19) rows 5,7 ; blocks at x=17
hrun(c, 4, 13, 14); vrun(c, 14, 3, 5); hrun(c, 3, 14, 16); hrun(c, 5, 14, 16)   # N16 fan-out
hrun(c, 8, 13, 14); vrun(c, 14, 7, 8); hrun(c, 7, 14, 16)                       # N19
for z in (1, 3, 5, 7): nand_inv(17, z)
vrun(c, 19, 1, 3); vrun(c, 19, 5, 7)
c[(1,20,2)] = "w"; c[(1,21,2)] = "O:N22"
c[(1,20,6)] = "w"; c[(1,21,6)] = "O:N23"
open(sys.argv[1], "w").write(emit("c17_seed", c, ["textbook: every NAND = two block+torch inverters whose outputs wire-OR",
    "stages left->right: (N10,N11) (N16,N19) (N22,N23); N2/N7 levers sit mid-layout, N10 runs along row 1"]))
