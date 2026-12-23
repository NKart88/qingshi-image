# -*- coding: utf-8 -*-
r"""W148：按列区分区测 logo_nk_final.png 行带与字色（定切图 B/C 边界）。
版面假设（由列间隙得出）：图标 x0..235 | NK x284..553 | image x562..856+。
对每个列区单独做行剖面，找区内的行间隙 = 上下行带边界。"""
from PIL import Image
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "logo_nk_final.png")

im = Image.open(SRC).convert("RGBA")
W, H = im.size
px = im.load()


def row_gaps(x_from, x_to, min_alpha=8, gap_min=4):
    rows = [sum(1 for x in range(x_from, x_to) if px[x, y][3] >= min_alpha)
            for y in range(H)]
    out, run = [], 0
    for y, c in enumerate(rows):
        if c == 0:
            run += 1
        else:
            if run >= gap_min:
                out.append((y - run, y - 1))
            run = 0
    if run >= gap_min:
        out.append((H - run, H - 1))
    bands, prev = [], 0
    for g0, g1 in out:
        if g0 > prev:
            bands.append((prev, g0 - 1))
        prev = g1 + 1
    if prev < H:
        bands.append((prev, H - 1))
    return out, bands


def dominant(x_from, x_to, y_from, y_to, min_alpha=160):
    rs = gs = bs = n = 0
    for x in range(x_from, min(x_to, W)):
        for y in range(y_from, min(y_to, H)):
            r, g, b, a = px[x, y]
            if a >= min_alpha:
                rs += r; gs += g; bs += b; n += 1
    return None if n == 0 else (rs // n, gs // n, bs // n, n)


for name, a, b in (("icon", 0, 236), ("NK", 284, 554),
                   ("image", 562, 864), ("tail", 864, W)):
    gaps, bands = row_gaps(a, b)
    print(f"{name} x[{a},{b}) row_gaps={gaps} bands={bands}")
    for (y0, y1) in bands:
        d = dominant(a, b, y0, y1 + 1)
        print(f"    band y[{y0},{y1}] dominant={d}")
