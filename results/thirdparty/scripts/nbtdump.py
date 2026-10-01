#!/usr/bin/env python3
"""Dump a vanilla structure .nbt / .litematic: blocks with properties, layer by layer."""
import gzip, struct, sys, collections, json


def rd(data):
    try:
        data = gzip.decompress(data)
    except Exception:
        pass
    pos = [0]

    def u(fmt):
        s = struct.calcsize(fmt)
        v = struct.unpack_from('>' + fmt, data, pos[0])
        pos[0] += s
        return v[0]

    def string():
        n = u('H')
        s = data[pos[0]:pos[0] + n].decode('utf-8', 'replace')
        pos[0] += n
        return s

    def payload(t):
        if t == 1: return u('b')
        if t == 2: return u('h')
        if t == 3: return u('i')
        if t == 4: return u('q')
        if t == 5: return u('f')
        if t == 6: return u('d')
        if t == 7:
            n = u('i'); b = data[pos[0]:pos[0] + n]; pos[0] += n; return list(b)
        if t == 8: return string()
        if t == 9:
            et = u('b'); n = u('i'); return [payload(et) for _ in range(n)]
        if t == 10:
            d = {}
            while True:
                tt = u('b')
                if tt == 0: return d
                name = string(); d[name] = payload(tt)
        if t == 11:
            n = u('i'); return [u('i') for _ in range(n)]
        if t == 12:
            n = u('i'); return [u('q') for _ in range(n)]
        raise ValueError(t)
    t = u('b'); string(); return payload(t)


def state_str(p):
    props = p.get('Properties', {})
    n = p['Name'].replace('minecraft:', '')
    return n + ('[' + ','.join(f'{k}={v}' for k, v in sorted(props.items())) + ']' if props else '')


def structure_blocks(root):
    """-> (size, {(x,y,z): state string}) for a vanilla structure file."""
    pal = root['palette'] if 'palette' in root else root['palettes'][0]
    out = {}
    for b in root['blocks']:
        s = state_str(pal[b['state']])
        if s == 'air':
            continue
        out[tuple(b['pos'])] = s
    return root['size'], out


def litematic_blocks(root):
    out = {}
    size = None
    for rname, reg in root['Regions'].items():
        pal = reg['BlockStatePalette']
        sx, sy, sz = (abs(reg['Size'][k]) for k in 'xyz')
        size = [sx, sy, sz]
        bits = max(2, (len(pal) - 1).bit_length())
        longs = [v & (2**64 - 1) for v in reg['BlockStates']]
        mask = (1 << bits) - 1
        for i in range(sx * sy * sz):
            bit = i * bits
            li, off = bit >> 6, bit & 63
            v = longs[li] >> off
            if off + bits > 64:
                v |= longs[li + 1] << (64 - off)
            v &= mask
            s = state_str(pal[v])
            if s == 'air':
                continue
            y, rem = divmod(i, sx * sz)
            z, x = divmod(rem, sx)
            out[(x, y, z)] = s
    return size, out


if __name__ == '__main__':
    fn = sys.argv[1]
    root = rd(open(fn, 'rb').read())
    size, blocks = litematic_blocks(root) if 'Regions' in root else structure_blocks(root)
    print('size', size, 'blocks', len(blocks))
    print(dict(collections.Counter(s.split('[')[0] for s in blocks.values())))
    for p in sorted(blocks, key=lambda p: (p[1], p[2], p[0])):
        print(p, blocks[p])
