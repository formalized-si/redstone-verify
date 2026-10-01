# RSL — the circuit layout format

A text format convenient for both humans and LLMs. `rsv` builds an MCHPRS world from it
(as if a player had placed the blocks), then exports the redpiler graph and `.schem`.

```
name: and2_comparator
floor: auto          % default: sandstone at y=0 under the layer-1 components; `floor: none` — no floor
% comment — everything after %
layer                % y = 1
L:a w sE w O:y       % a row = z (north to south), a token = x (west to east)
.   . w  . .
layer                % y = 2 (subsequent layers are higher)
...
```

| Token | Block |
|---|---|
| `.` | air |
| `#` | sandstone (a conducting full block) |
| `w` | redstone wire (its shape is computed as when a player places it) |
| `t` | floor torch |
| `tN` `tS` `tE` `tW` | wall torch, **shining** in the given direction (attached to the block on the opposite side) |
| `r<d><D>` | repeater, delay d = 1..4, **output** towards direction D (`r1E`) |
| `c<D>` / `s<D>` | comparator compare / subtract, output towards direction D |
| `L:name` | floor lever = circuit input `name` |
| `LN:name` `LS:name` `LE:name` `LW:name` | wall lever (epoch 1): faces the given direction, hangs on the block on the opposite side |
| `O:name` | lamp = circuit output `name` |
| `<token>@name` | (epoch 1) a wire, torch, repeater or comparator as observer output `name`: 1 if its strength > 0 (`w@y`, `tN@y`, `r1E@y`) |

A file that starts with `{` is not RSL but an import manifest `.rsi` (epoch 1): the structure of a third-party
compiler (`.nbt`, `.schem`, `.litematic`) in base64 and an input/output map; it is assembled by
`tools/import_pack.py` and read by `rsv` (rsv/src/import.rs). The block rules are in docs/DECISIONS.md, epoch 1.

Input and output names must match the ports of the module in `spec.v`.
Directions: N = −z, S = +z, E = +x, W = −x (as in Minecraft).

Common mistakes (caught by `verify.py`):

- a wire turned as a "corner" or a T does **not** power the neighbouring lamp or block: you need a straight end that points into it;
- signal strength drops by 1 for every block of wire: after 15 blocks the signal dies out;
- the comparator's side input is combined by max; the comparison works on signal strength 0..15, not on bits.
