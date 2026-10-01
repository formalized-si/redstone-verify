# EVOLVE-BLOCK-START
LAYOUT = '''
name: and2_stacked
% lever b sits on top of sandstone (strongly powers it); wall torch on its side gives NOT b;
% subtract comparator: y = a - NOT b
layer
# tE w .
. L:a sE O:y
layer
L:b . . .
. . . .
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT