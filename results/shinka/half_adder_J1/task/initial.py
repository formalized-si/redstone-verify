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
