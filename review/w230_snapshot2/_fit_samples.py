# -*- coding: utf-8 -*-
"""
W14 五：三模式样张 _test/fit_*.png 6 组对比 + 尺寸断言。
6 组 = 2 个不同比例的源图（4:3、16:9）× 3 种适配模式（edge/blur/crop）。
每组断言：输出与目标等比（±1%）、补边/模糊 ≥ 目标、裁切 ≤ 源、绝不非等比拉伸。
用法：python _fit_samples.py   （退出码 0 = 全过）
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

import fit

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_test")
os.makedirs(OUT, exist_ok=True)

TARGETS = {"34": (600, 800), "11": (800, 800)}   # 3:4 与 1:1 目标


def _src_43(w=800, h=600):
    """4:3 源：对角渐变 + 几何标记（能看出是否被拉伸/裁切）。"""
    yy, xx = np.mgrid[0:h, 0:w]
    r = (xx * 255 // max(1, w - 1)).astype(np.uint8)
    g = (yy * 255 // max(1, h - 1)).astype(np.uint8)
    b = np.full((h, w), 96, np.uint8)
    im = Image.fromarray(np.dstack([r, g, b]))
    d = ImageDraw.Draw(im)
    d.ellipse((w // 4, h // 4, w * 3 // 4, h * 3 // 4), outline=(255, 255, 255), width=6)
    d.rectangle((8, 8, w - 9, h - 9), outline=(0, 0, 0), width=3)
    return im


def _src_169(w=1280, h=720):
    """16:9 源：横条纹 + 圆，裁切方向一眼可辨。"""
    im = Image.new("RGB", (w, h), (30, 40, 60))
    d = ImageDraw.Draw(im)
    for y in range(0, h, 40):
        d.line((0, y, w, y), fill=(200, 160, 60), width=14)
    d.ellipse((w // 3, h // 4, w * 2 // 3, h * 3 // 4), fill=(60, 160, 90),
              outline=(255, 255, 255), width=8)
    return im


def main() -> int:
    ok = True
    cases = [("43", _src_43()), ("169", _src_169())]
    rows = []
    for name, im in cases:
        for tname, (tw, th) in TARGETS.items():
            for mode in ("edge", "blur", "crop"):
                out = fit.apply_fit(mode, im, tw, th)
                w, h = out.size
                tag = f"fit_{name}_{tname}_{mode}"
                path = os.path.join(OUT, f"{tag}.png")
                out.save(path)
                # 断言
                checks = []
                checks.append(("等比", fit.ratio_close(w, h, tw, th)))
                if mode in ("edge", "blur"):
                    checks.append(("≥目标", w >= tw and h >= th))
                    checks.append(("≥源边", w >= im.width or h >= im.height))
                else:
                    checks.append(("≤源", w <= im.width and h <= im.height))
                # 与 fit_size 几何一致（core 定 out 尺寸用同一套）
                checks.append(("fit_size一致", (w, h) == fit.fit_size(
                    im.width, im.height, tw, th, mode)))
                bad = [n for n, c in checks if not c]
                ok &= not bad
                rows.append((tag, f"{im.width}×{im.height}->{tw}×{th}",
                             f"{w}×{h}", "OK" if not bad else "FAIL:" + ",".join(bad)))
    print(f"{'样张':28} {'源→目标':22} {'输出':12} 结果")
    for r in rows:
        print(f"{r[0]:28} {r[1]:22} {r[2]:12} {r[3]}")
    n_ok = sum(1 for r in rows if r[3] == "OK")
    print(f"\n{n_ok}/{len(rows)} 组通过；样张在 {OUT}\\fit_*.png")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
