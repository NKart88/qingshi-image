# -*- coding: utf-8 -*-
r"""W148 分析3：副标(薰衣草)像素 bbox 与 image(白)降部 bbox，定切图 B 无损擦除边界。"""
from PIL import Image
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "logo_nk_final.png")
im = Image.open(SRC).convert("RGBA")
W, H = im.size
px = im.load()

lav = []   # 副标候选：y>=160 且偏薰衣草（b-r>25 且 r>90 且非纯白）
white = []  # image 白字：x>=554 且接近白
blue = []   # NK 蓝字：x284..553 y<160
for x in range(W):
    for y in range(H):
        r, g, b, a = px[x, y]
        if a < 100:
            continue
        if y >= 160 and x >= 240 and (b - r) > 25 and r > 90 and not (r > 200 and g > 200 and b > 200):
            lav.append((x, y))
        if x >= 554 and r > 195 and g > 195 and b > 195:
            white.append((x, y))
        if 284 <= x < 554 and y < 160 and (b - r) > 60 and a > 150:
            blue.append((x, y))


def bbox(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys), len(pts)) if pts else None


print("subtitle(lavender) bbox:", bbox(lav))
print("image(white) bbox     :", bbox(white))
print("NK(blue) bbox         :", bbox(blue))

# 副标 top 之下、image 列内的白字（g 降部）行范围
desc = [(x, y) for (x, y) in white if y >= 170]
print("white y>=170 (降部?)  :", bbox(desc))
# 副标是否延伸进 image 列（x>=562）
lav_right = [(x, y) for (x, y) in lav if x >= 562]
print("subtitle in image cols:", bbox(lav_right))
