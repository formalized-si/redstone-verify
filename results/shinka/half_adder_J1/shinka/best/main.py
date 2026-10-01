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
