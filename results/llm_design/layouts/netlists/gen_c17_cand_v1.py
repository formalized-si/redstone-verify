import sys; sys.path.insert(0, '.')
from grid import *
c = {}
P = lambda x, z, t, L=1: c.__setitem__((L, x, z), t)
# core: d = ~N3 dust shared by Ce (N1 - ~N3 = N1&N3) and C36 (N6 - ~N3 = A36 = N3&N6)
P(0, 2, "#"); P(0, 2, "L:N3", 2); P(0, 1, "tN"); P(0, 0, "w")
P(-1, 1, "L:N1"); P(-1, 0, "sN"); P(-1, -1, "O:N22")
P(1, 1, "L:N6"); P(1, 0, "sN"); P(1, -1, "w"); P(1, -2, "w")      # DA
# N22 += N2 - A36 : R22 faces the lamp from the north, side lifted to 15 by a repeater
P(-1, -2, "sS"); P(0, -2, "r1W"); P(-1, -3, "w"); P(-1, -4, "L:N2")
# N23 = (N2|N7) - A36 : R23 reads DA at full strength, back via repeater from the N2|N7 net
P(2, -1, "sS"); P(2, 0, "O:N23"); P(2, -2, "r1S")
hrun(c, -4, 0, 2); P(2, -3, "w"); P(3, -3, "L:N7")
open(sys.argv[1], "w").write(emit("c17_cand", c, [
    "N22 = N1&N3 | N2&~(N3&N6);  N23 = (N2|N7)&~(N3&N6);  A36 = N3&N6 from one comparator",
    "all subtract comparators; repeaters lift side/back strengths"], layers=2))
