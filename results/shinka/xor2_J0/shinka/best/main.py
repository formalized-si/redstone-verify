# EVOLVE-BLOCK-START
LAYOUT = '''
name: xor2_comparators_hillclimb
% y = (a - b) | (b - a): two subtract comparators face one lamp; repeaters lift the side inputs to 15
layer
.    w    w    w    #    .
.    w    .    .    r1S  .
.    L:a  sE   O:y  sW   L:b
.    .    r1N  .    .    w
.    .    #    w    w    w
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT