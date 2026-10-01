# EVOLVE-BLOCK-START
LAYOUT = '''
name: xor2_torch3
% m = NOR(a,b); p = NOR(a,m) = b&!a; q = NOR(b,m) = a&!b; y = p | q
layer
w    w    w    w    #    tE   w    .    .
w    .    .    .    w    .    w    .    .
L:a  w    #    tE   w    .    w    .    .
.    .    w    .    w    .    w    w    O:y
.    .    w    .    w    .    w    .    .
.    .    L:b  w    #    tE   w    .    .
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT
