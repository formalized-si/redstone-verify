#!/usr/bin/env python3
"""Crop and compress the in-game screenshots (tools/mcshots/run/screenshots) for the paper.

  prep_shots.py NAME ...   -> paper/figs/mc/NAME.jpg, 1200 px wide, aspect 5:3

The crop box is found from the content: sandstone, redstone and lamps are the only warm pixels
(red clearly above blue); grass and the smooth-stone platform are not.
"""
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "tools", "mcshots", "run", "screenshots")
DST = os.path.join(ROOT, "paper", "figs", "mc")
ASPECT = 5 / 3
os.makedirs(DST, exist_ok=True)
for name in sys.argv[1:]:
    im = Image.open(os.path.join(SRC, name + ".png")).convert("RGB")
    a = np.asarray(im).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mask = (r - b > 45) & (r > 120)
    ys, xs = np.nonzero(mask)
    # the big central cluster only: ignore stray warm pixels of neighbouring platforms at the border
    x0, x1 = np.percentile(xs, [0.5, 99.5])
    y0, y1 = np.percentile(ys, [0.5, 99.5])
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = (x1 - x0) * 1.18, (y1 - y0) * 1.18
    if w / h < ASPECT:
        w = h * ASPECT
    else:
        h = w / ASPECT
    W, H = im.size
    w, h = min(w, W), min(h, H)
    left = min(max(cx - w / 2, 0), W - w)
    top = min(max(cy - h / 2, 0), H - h)
    im = im.crop((int(left), int(top), int(left + w), int(top + h)))
    im = im.resize((1200, int(1200 / ASPECT)), Image.LANCZOS)
    im.save(os.path.join(DST, name + ".jpg"), quality=85, optimize=True)
    print(name, im.size)
