# -*- coding: utf-8 -*-
"""W150 网站素材样张：生成无品牌文字的中性演示图（日落山峦渐变），供看图/编辑页截图用。
产出 review\\_site_demo\\demo1.png（主）+ demo2.png / demo3.png（胶片条邻居）。
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_site_demo")
os.makedirs(OUT, exist_ok=True)

from PIL import Image, ImageDraw  # noqa: E402

W, H = 1600, 1000


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def sky(top, bottom):
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        c = lerp(top, bottom, y / (H - 1))
        for x in range(W):
            px[x, y] = c
    return img


def demo_sunset():
    img = sky((18, 22, 60), (250, 160, 90))
    d = ImageDraw.Draw(img, "RGBA")
    # 太阳
    d.ellipse((W - 640, 140, W - 280, 500), fill=(255, 236, 170, 255))
    # 远山
    d.polygon([(0, 760), (380, 430), (760, 760)], fill=(52, 58, 96, 255))
    d.polygon([(520, 780), (980, 380), (1440, 780)], fill=(38, 44, 82, 255))
    # 近山
    d.polygon([(0, 1000), (0, 830), (560, 640), (1180, 900), (1600, 780),
               (1600, 1000)], fill=(22, 26, 48, 255))
    # 飞鸟
    for cx, cy, s in ((520, 250, 26), (610, 300, 18), (450, 320, 14)):
        d.arc((cx - s, cy - s // 2, cx, cy + s // 2), 200, 340,
              fill=(20, 20, 30, 255), width=4)
        d.arc((cx, cy - s // 2, cx + s, cy + s // 2), 200, 340,
              fill=(20, 20, 30, 255), width=4)
    return img


def demo_dawn():
    img = sky((240, 224, 200), (120, 170, 200))
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse((200, 180, 560, 540), fill=(255, 255, 255, 235))
    d.polygon([(0, 720), (500, 500), (1050, 730), (1600, 560), (1600, 1000),
               (0, 1000)], fill=(150, 175, 150, 255))
    d.polygon([(0, 1000), (0, 860), (700, 700), (1600, 880), (1600, 1000)],
              fill=(96, 124, 104, 255))
    return img


def demo_aurora():
    img = sky((6, 10, 34), (14, 40, 66))
    d = ImageDraw.Draw(img, "RGBA")
    for i in range(7):
        x0 = 120 + i * 210
        d.polygon([(x0, 0), (x0 + 120, 0), (x0 + 60 + 40 * math.sin(i), 620),
                   (x0 - 20 + 30 * math.cos(i), 640)],
                  fill=(60 + i * 12, 220 - i * 14, 160, 46))
    for sx, sy in ((240, 160), (720, 90), (1180, 210), (1420, 120), (980, 300)):
        d.ellipse((sx - 3, sy - 3, sx + 3, sy + 3), fill=(255, 255, 255, 255))
    d.polygon([(0, 1000), (0, 820), (520, 660), (1040, 860), (1600, 720),
               (1600, 1000)], fill=(8, 12, 26, 255))
    return img


for name, fn in (("demo1.png", demo_sunset),
                 ("demo2.png", demo_dawn),
                 ("demo3.png", demo_aurora)):
    path = os.path.join(OUT, name)
    fn().save(path, "PNG")
    print("[%s] %d bytes" % (name, os.path.getsize(path)))

print("DEMO PASS")
sys.exit(0)
