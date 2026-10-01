"""Test-bench adapters for tool outputs whose inputs are wire endpoints or blocks (no lever).

Wire input W: a lever in an air cell L horizontally next to W, either
  (1) a floor lever on a new support block S = L - y, or
  (2) a wall lever on a new block B = L + (L - W) (the lever points at W),
such that the lever drives W and nothing else: every neighbour of L other than W and its own block
is air or a plain block (a lever weakly powers adjacent components only), and every neighbour of
the lever's block other than L is air or a plain block (strong power does not pass from block to
block, but powers adjacent wires, torches, repeaters, comparators, lamps).
Block input P (the tool expects the driver to power the block): a lever mounted on P itself, on
top (floor lever) or on a side (wall lever), in an air cell whose other neighbours are not
components. W may gain a connection towards the lever, which powers nothing."""

H = [(1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)]
N6 = H + [(0, 1, 0), (0, -1, 0)]
COMPONENTS = ("redstone_wire", "redstone_torch", "redstone_wall_torch", "repeater", "comparator", "lever",
              "redstone_lamp")
FACING = {(1, 0, 0): "east", (-1, 0, 0): "west", (0, 0, 1): "south", (0, 0, -1): "north"}


def add(p, d):
    return (p[0] + d[0], p[1] + d[1], p[2] + d[2])


def sub(p, q):
    return (p[0] - q[0], p[1] - q[1], p[2] - q[2])


def is_component(state):
    return state is not None and state.split("[")[0] in COMPONENTS


def _clear(occ, cell, allowed):
    return not any(is_component(occ.get(add(cell, e))) for e in N6 if add(cell, e) not in allowed)


def lever_for(wire, blocks, taken=()):
    """Wire input -> list of add_blocks entries [[x, y, z, state], ...] and the lever position, or None."""
    occ = dict(blocks)
    for t in taken:
        occ[t] = "test_bench"  # occupied, and not a circuit component (adapters may touch)
    for d in H:  # (1) floor lever on a support block
        L = add(wire, d)
        S = add(L, (0, -1, 0))
        if L in occ or S in occ:
            continue
        if _clear(occ, L, (wire, S)) and _clear(occ, S, (L,)):
            return [[*S, "minecraft:sandstone"], [*L, "minecraft:lever[face=floor,facing=north,powered=false]"]], L
    for d in H:  # (2) wall lever on a block behind it, pointing at the wire
        L = add(wire, d)
        B = add(L, d)
        if L in occ or B in occ:
            continue
        if _clear(occ, L, (wire, B)) and _clear(occ, B, (L,)):
            facing = FACING[sub(wire, L)]
            return [[*B, "minecraft:sandstone"],
                    [*L, f"minecraft:lever[face=wall,facing={facing},powered=false]"]], L
    return None


def lever_on_block(block, blocks, taken=()):
    """Block input -> ([[x, y, z, lever state]], lever position) or None: a lever mounted on the block."""
    occ = dict(blocks)
    for t in taken:
        occ[t] = "test_bench"  # occupied, and not a circuit component (adapters may touch)
    top = add(block, (0, 1, 0))
    if top not in occ and _clear(occ, top, (block,)):
        return [[*top, "minecraft:lever[face=floor,facing=north,powered=false]"]], top
    for d in H:
        L = add(block, d)
        if L not in occ and _clear(occ, L, (block,)):
            return [[*L, f"minecraft:lever[face=wall,facing={FACING[d]},powered=false]"]], L
    return None
