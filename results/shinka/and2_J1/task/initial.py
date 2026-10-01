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
