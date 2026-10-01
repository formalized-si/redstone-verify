# EVOLVE-BLOCK-START
LAYOUT = '''
name: and2_sub
% y = a - NOT b via subtract comparator (rear = lever a, side = wire fed by torch(NOT b))
layer
L:b w # tE w .
. . . L:a sE O:y
'''
# EVOLVE-BLOCK-END


def run_experiment():
    return LAYOUT