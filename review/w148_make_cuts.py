# -*- coding: utf-8 -*-
r"""W148 切图：从 assets\logo_nk_final.png 出 B（图标+NK 无副标）与 C（NK 单色字标白/深两版）。
版面实测（review\w148_logo_analyze*.py）：
  icon x0..235 全高 | NK x294..502 y42..143 | image x562..939 y69..177 | 副标 x285..776 y180..224
擦除带：y>=178 且 x>=240（副标唯一居住区，image 降部止于 177，NK 止于 143）。
输出（assets\brand\，已被 image_tool.spec datas 打进冻结包）：
  nkart-lockup-b.png   B：图标+NK（横向 lockup，无副标、无 image 白字）→ 浅主题品牌位/关于页
  nkart-nk-white.png   C 白版（纯白 NK 字标，深底用）
  nkart-nk-dark.png    C 深版（@fg-strong #14161c，浅底用）
"""
from PIL import Image
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "logo_nk_final.png")
OUT = os.path.join(ROOT, "assets", "brand")

im = Image.open(SRC).convert("RGBA")
W, H = im.size
px = im.load()

# ---- B：擦副标带（y>=178, x>=240 全部置透明），再裁 icon+NK ----
b = im.copy()
bp = b.load()
for x in range(240, W):
    for y in range(178, H):
        bp[x, y] = (0, 0, 0, 0)
# 裁 icon+NK：x0..508（NK 止于 502，留 6px 呼吸），全高
B = b.crop((0, 0, 509, H))
# 修边：去掉副标带擦除后右侧/底部可能的残余（按 alpha bbox 紧裁水平方向）
bb = B.getbbox()          # 含透明区的实内容 bbox
B = B.crop((bb[0], 0, bb[2], H))   # 纵向保持 icon 全高（0..H）
b_path = os.path.join(OUT, "nkart-lockup-b.png")
B.save(b_path, "PNG")
print("B:", b_path, B.size)

# ---- C：NK 字标裁剪（x294..502, y42..143），双单色版 ----
nk = im.crop((292, 40, 504, 145))
nkpx = nk.load()
nw, nh = nk.size


def mono(color, path):
    out = Image.new("RGBA", (nw, nh), (0, 0, 0, 0))
    op = out.load()
    for x in range(nw):
        for y in range(nh):
            a = nkpx[x, y][3]
            if a > 0:
                op[x, y] = (color[0], color[1], color[2], a)
    out.save(path, "PNG")
    print("C:", path, out.size)


mono((255, 255, 255), os.path.join(OUT, "nkart-nk-white.png"))
mono((0x14, 0x16, 0x1c), os.path.join(OUT, "nkart-nk-dark.png"))
