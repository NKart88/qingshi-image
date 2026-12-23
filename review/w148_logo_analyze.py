# -*- coding: utf-8 -*-
"""W148：分析 assets\logo_nk_final.png 版面，为切图 B/C 定裁剪边界。
输出：图标列边界、副标行边界、各文字区主色（判断深浅主题可用性）。"""
from PIL import Image
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "logo_nk_final.png")

im = Image.open(SRC).convert("RGBA")
W, H = im.size
px = im.load()
print(f"size={W}x{H}")

# 列 alpha 剖面（>=8 视为有内容）
cols = [sum(1 for y in range(H) if px[x, y][3] >= 8) for x in range(W)]
# 找列间隙（连续 0 列）
gaps = []
run = 0
for x, c in enumerate(cols):
    if c == 0:
        run += 1
    else:
        if run >= 6:
            gaps.append((x - run, x - 1, run))
        run = 0
if run >= 6:
    gaps.append((W - run, W - 1, run))
print("col_gaps>=6:", gaps)

# 图标右边界 = 第一个大间隙（图标是实心块，其后到字标有间距）
icon_end = gaps[0][1] if gaps else None
print("icon_end候选:", icon_end)

# 字标区（icon_end 之后）行 alpha 剖面
x0 = (icon_end + 1) if icon_end is not None else 0
rows = [sum(1 for x in range(x0, W) if px[x, y][3] >= 8) for y in range(H)]
rgaps = []
run = 0
for y, c in enumerate(rows):
    if c == 0:
        run += 1
    else:
        if run >= 4:
            rgaps.append((y - run, y - 1, run))
        run = 0
if run >= 4:
    rgaps.append((H - run, H - 1, run))
print("row_gaps>=4 (x>icon_end):", rgaps)


def dominant(x_from, x_to, y_from, y_to, min_alpha=128):
    """区域内不透明像素的平均 RGB 与数量。"""
    rs = gs = bs = n = 0
    for x in range(x_from, min(x_to, W)):
        for y in range(y_from, min(y_to, H)):
            r, g, b, a = px[x, y]
            if a >= min_alpha:
                rs += r; gs += g; bs += b; n += 1
    if n == 0:
        return None
    return (rs // n, gs // n, bs // n, n)


# 分区取色：图标 / NK / image / 副标（按已知版面粗分，间隙校正）
# 从预览版面：图标≈0-210，NK≈240-470，image≈480-930，副标在下方
print("icon  rgb:", dominant(0, min(210, W), 0, H))
if icon_end is not None:
    # 字标带 = 第一个 row gap 之前的行
    band_end = rgaps[0][0] if rgaps else H
    print("wordmark band y:", 0, "-", band_end)
    print("NK  rgb:", dominant(icon_end + 20, icon_end + 260, 0, band_end))
    print("img rgb:", dominant(icon_end + 280, W, 0, band_end))
    if rgaps:
        print("subtitle band y:", rgaps[0][1] + 1, "-", H)
        print("subtitle rgb:", dominant(x0, W, rgaps[0][1] + 1, H))
