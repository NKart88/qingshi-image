# -*- coding: utf-8 -*-
r"""W243 对照裁图：设计稿 vs 实拍，5 组放大对照（Chief 验收规 2）。

组：
  G1 主题胶囊（顶栏）   设计=方案④-看图态   实拍=w238-看图
  G2 状态 chip（顶栏）  设计=方案④-编辑态   实拍=w238-编辑-chip
  G3 编辑底栏三钮       设计=方案④-编辑态   实拍=w238-编辑-chip
  G4 悬浮条双钮         设计=方案④-看图态   实拍=w238-看图
  G5 裁剪成对切换钮     设计=口径卡（无独立设计稿） 实拍=w242-裁剪-成对比例
产出 review\w243_crops\g{1..5}-*.png（每组：浅/深 × 设计|实拍）。
用法：C:\Python314\python.exe -X utf8 review\w243_crops.py
"""
import math
import os
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
DES = os.path.join(ROOT, "design", "方案④-顶栏主题胶囊-2026-12-23")
W238 = os.path.join(ROOT, "review", "w238_shots")
W242 = os.path.join(ROOT, "review", "w242_shots")
OUT = os.path.join(ROOT, "review", "w243_crops")
os.makedirs(OUT, exist_ok=True)

F_BOLD = "C:/Windows/Fonts/msyhbd.ttc"
F_REG = "C:/Windows/Fonts/msyh.ttc"
BG = (16, 18, 22)
FG = (230, 233, 240)
FG2 = (150, 156, 170)


def load(p):
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    return Image.open(p).convert("RGB")


def brand_mask(arr):
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    return (b > 150) & ((b - r) > 60) & ((b - g) > 60)


def chip_predicates(arr):
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    return [
        ("amber_bg_l", (r > 246) & (g > 236) & (g < 251) & (b > 222) & (b < 244)),
        ("amber_bg_d", (r > 46) & (r < 78) & (g > 32) & (g < 58) & (b < 48)),
        ("mock_dark_bg", (r > 38) & (r < 58) & (g > 22) & (g < 40) & (b > 10) & (b < 32)),
        ("orange_fg", (r > 215) & (g > 110) & (g < 180) & (b < 130)),
        ("amber_fg_l", (r > 150) & (r < 205) & (g > 58) & (g < 108) & (b < 48)),
        ("amber_fg_d", (r > 236) & (g > 170) & (g < 210) & (b < 66)),
        ("green_fg", (g > 195) & (r > 95) & (r < 165) & (b > 115) & (b < 195)),
        ("green_bg_l", (g > 228) & (r > 215) & (r < 246) & (b > 222) & (b < 250)),
    ]


def largest_component(mask, ox=0, oy=0):
    """mask: bool ndarray. 返回最大连通域 (area, x0, y0, x1, y1) 全局坐标。"""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    seen = np.zeros(mask.shape, dtype=bool)
    best = (0, 0, 0, 0, 0)
    pts = set(zip(ys.tolist(), xs.tolist()))
    while pts:
        sy, sx = pts.pop()
        if seen[sy, sx]:
            continue
        q = deque([(sy, sx)])
        seen[sy, sx] = True
        miny = maxy = sy
        minx = maxx = sx
        area = 0
        while q:
            y, x = q.popleft()
            area += 1
            if y < miny: miny = y
            if y > maxy: maxy = y
            if x < minx: minx = x
            if x > maxx: maxx = x
            for ny, nx in ((y-1, x), (y+1, x), (y, x-1), (y, x+1)):
                if 0 <= ny < mask.shape[0] and 0 <= nx < mask.shape[1] \
                        and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    q.append((ny, nx))
        if area > best[0]:
            best = (area, minx, miny, maxx, maxy)
    a, x0, y0, x1, y1 = best
    return (a, x0 + ox, y0 + oy, x1 + ox, y1 + oy)


def crop_box(img, box, pad=0):
    W, H = img.size
    x0 = max(0, box[0] - pad)
    y0 = max(0, box[1] - pad)
    x1 = min(W, box[2] + pad)
    y1 = min(H, box[3] + pad)
    if x1 <= x0 or y1 <= y0:
        raise ValueError("bad box %s" % (box,))
    return img.crop((x0, y0, x1, y1))


def find_brand(img, region):
    """region=(x0,y0,x1,y1)。返回最大品牌色连通域 bbox（全局，4元组）。"""
    arr = np.asarray(img)
    rx0, ry0, rx1, ry1 = region
    sub = arr[ry0:ry1, rx0:rx1]
    m = brand_mask(sub)
    res = largest_component(m, rx0, ry0)
    return res[1:] if res else None


def find_chip(img, region):
    arr = np.asarray(img)
    rx0, ry0, rx1, ry1 = region
    sub = arr[ry0:ry1, rx0:rx1]
    for name, m in chip_predicates(sub):
        res = largest_component(m, rx0, ry0)
        if res and res[0] >= 60:  # 胶囊 pill 面积下限
            return name, res[1:]
    # 兜底：深色稿 chip 以琥珀文字为主、笔画碎片化 → 取谓词全体像素 bbox
    for name, m in chip_predicates(sub):
        ys, xs = np.nonzero(m)
        if len(xs) >= 60:
            return name + "_bbox", (int(xs.min()) + rx0, int(ys.min()) + ry0,
                                    int(xs.max()) + rx0, int(ys.max()) + ry0)
    return None, None


def fit(img, target=440):
    w, h = img.size
    if w >= target:
        return img, 1
    f = min(3, int(math.ceil(target / w)))
    if f <= 1:
        return img, 1
    return img.resize((w * f, h * f), Image.NEAREST), f


def compose(path, title, rows):
    """rows: [(row_label, [(cell_label, PIL.Image), ...]), ...]"""
    fitted = []
    for rlabel, cells in rows:
        fc = []
        for clabel, im in cells:
            fi, f = fit(im)
            fc.append((clabel, fi, f))
        fitted.append((rlabel, fc))
    ncol = max(len(c) for _, c in fitted)
    colw = [0] * ncol
    for _, fc in fitted:
        for i, (_, im, _f) in enumerate(fc):
            colw[i] = max(colw[i], im.size[0])
    label_h, title_h, row_gap, col_gap, margin = 30, 46, 34, 26, 18
    rowh = []
    for _, fc in fitted:
        h = max(im.size[1] for _, im, _ in fc)
        rowh.append(h + label_h)
    W = margin * 2 + sum(colw) + col_gap * (ncol - 1)
    H = title_h + sum(rowh) + row_gap * (len(fitted) - 1) + margin
    canvas = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(canvas)
    f_title = ImageFont.truetype(F_BOLD, 18)
    f_label = ImageFont.truetype(F_REG, 13)
    d.text((margin, 12), title, font=f_title, fill=FG)
    y = title_h
    for ri, (rlabel, fc) in enumerate(fitted):
        d.text((margin, y), rlabel, font=f_label, fill=FG2)
        y += label_h - 14
        x = margin
        for ci in range(ncol):
            if ci >= len(fc):
                x += colw[ci] + col_gap
                continue
            clabel, im, f = fc[ci]
            d.text((x, y), clabel, font=f_label, fill=FG2)
            canvas.paste(im, (x, y + 16))
            x += colw[ci] + col_gap
        y += rowh[ri] - (label_h - 14) + row_gap
    canvas.save(path)
    print("saved %s  %dx%d" % (path, W, H))


def spec_card(theme):
    """G5 设计侧口径卡（浅/深两版）。"""
    light = theme == "浅"
    bg = (245, 246, 248) if light else (23, 26, 33)
    fg = (30, 34, 44) if light else (230, 233, 240)
    fg2 = (110, 116, 130) if light else (150, 156, 170)
    acc = (79, 95, 214)
    lines = [
        ("t", "裁剪比例成对切换 · 设计口径（无独立设计稿，以口径卡代）"),
        ("b", "台账#18 状态行：02:14 追加 bb814db/0c7715c「信息面板增强卡片 +"),
        ("b", "裁剪比例成对切换」，3 连 46✔（design\\已确认设计稿台账-2026-12-22.md:23）"),
        ("n", ""),
        ("b", "文案口径：比例分段文案「任意 原图 1:1 4:3 16:9 3:4 9:16」"),
        ("n", "design\\文案对照表.md:198"),
        ("n", ""),
        ("b", "分段样式口径：预设分段选中段实心 @brand（design\\批量页高级感-2026-12-22\\"),
        ("n", "编辑页剩余面板规格.md:26）；线框比例项 16:9/3:4/9:16（wireframes\\编辑器.md:17）"),
        ("n", ""),
        ("b", "网格 3 行 × 2 列横竖成对（4:3|3:4、3:2|2:3、16:9|9:16）为 Coder 按"),
        ("n", "Chief 02:14 口径实施；设计侧无独立稿 → 对照以本口径卡 + 实拍为准。"),
        ("n", ""),
        ("g", "验收点：① 6 颗成对钮齐全可见 ② 选中态实心 @brand 白字 ③ 浅/深同配"),
    ]
    W = 560
    line_h = [26, 34, 34, 10, 34, 24, 10, 34, 34, 10, 34, 34, 10, 26]
    H = 24 + sum(line_h) + 16
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    f_t = ImageFont.truetype(F_BOLD, 15)
    f_b = ImageFont.truetype(F_REG, 13)
    y = 14
    for (kind, text), lh in zip(lines, line_h):
        if text:
            font = f_t if kind == "t" else f_b
            color = fg if kind in ("t", "b") else (fg2 if kind == "n" else acc)
            d.text((16, y), text, font=font, fill=color)
        y += lh
    return im


def main():
    print("== G1 主题胶囊 ==")
    g1_rows = []
    for th, de, ac in (("浅", "方案④-看图态-浅色.png", "w238-看图-浅.png"),
                       ("深", "方案④-看图态-深色.png", "w238-看图-深.png")):
        di, ai = load(os.path.join(DES, de)), load(os.path.join(W238, ac))
        db = find_brand(di, (0, 48, di.size[0], 116))  # 设计稿顶部有注释带，跳过
        ab = find_brand(ai, (0, 0, ai.size[0], 96))
        print("  %s design=%s actual=%s" % (th, db, ab))
        if not db:
            db = (di.size[0] - 500, 48, di.size[0] - 100, 110)
        if not ab:
            ab = (780, 0, 1130, 60)
        dc = crop_box(di, db, pad=0)
        # 扩展：胶囊整体 + 上下文（设计稿 y 从注释带底起）
        dc = crop_box(di, (db[0] - 170, max(48, db[1] - 16), db[2] + 120, db[3] + 30))
        ac = crop_box(ai, (ab[0] - 170, 0, ab[2] + 120, ab[3] + 30))
        g1_rows.append(("主题胶囊 · %s色" % th,
                        [("设计稿 · %s" % th, dc), ("实拍 · %s" % th, ac)]))
    compose(os.path.join(OUT, "g1-主题胶囊.png"),
            "G1 顶栏主题胶囊：设计稿 vs 实拍（宽 1636 vs 1280）", g1_rows)

    print("== G2 状态 chip ==")
    g2_rows = []
    for th, de, ac in (("浅", "方案④-编辑态-浅色.png", "w238-编辑-chip-浅.png"),
                       ("深", "方案④-编辑态-深色.png", "w238-编辑-chip-深.png")):
        di, ai = load(os.path.join(DES, de)), load(os.path.join(W238, ac))
        dn, db = find_chip(di, (0, 48, di.size[0], 116))  # 跳过注释带
        an, ab = find_chip(ai, (0, 0, ai.size[0], 96))
        print("  %s design=%s:%s actual=%s:%s" % (th, dn, db, an, ab))
        if not db:
            db = (di.size[0] - 900, 48, di.size[0] - 760, 110)
        if not ab:
            ab = (ai.size[0] - 420, 0, ai.size[0] - 300, 60)
        dc = crop_box(di, (db[0] - 26, max(48, db[1] - 14), db[2] + 26, db[3] + 14))
        ac = crop_box(ai, (ab[0] - 26, max(0, ab[1] - 14), ab[2] + 26, ab[3] + 14))
        g2_rows.append(("状态 chip · %s色" % th,
                        [("设计稿 · %s" % th, dc), ("实拍 · %s" % th, ac)]))
    compose(os.path.join(OUT, "g2-状态chip.png"),
            "G2 顶栏状态 chip（编辑态）：设计稿 vs 实拍", g2_rows)

    print("== G3 编辑底栏三钮 ==")
    g3_rows = []
    for th, de, ac in (("浅", "方案④-编辑态-浅色.png", "w238-编辑-chip-浅.png"),
                       ("深", "方案④-编辑态-深色.png", "w238-编辑-chip-深.png")):
        di, ai = load(os.path.join(DES, de)), load(os.path.join(W238, ac))
        db = find_brand(di, (0, di.size[1] - 170, di.size[0], di.size[1]))
        ab = find_brand(ai, (0, ai.size[1] - 170, ai.size[0], ai.size[1]))
        print("  %s design=%s actual=%s" % (th, db, ab))
        if not db:
            db = (di.size[0] - 400, di.size[1] - 44, di.size[0] - 300, di.size[1] - 8)
        if not ab:
            ab = (ai.size[0] - 400, ai.size[1] - 44, ai.size[0] - 300, ai.size[1] - 8)
        dc = crop_box(di, (db[0] - 380, max(0, db[1] - 36), min(di.size[0], db[2] + 28),
                           min(di.size[1], db[3] + 16)))
        ac = crop_box(ai, (ab[0] - 380, max(0, ab[1] - 36), min(ai.size[0], ab[2] + 28),
                           min(ai.size[1], ab[3] + 16)))
        g3_rows.append(("编辑底栏 · %s色" % th,
                        [("设计稿 · %s" % th, dc), ("实拍 · %s" % th, ac)]))
    compose(os.path.join(OUT, "g3-编辑底栏三钮.png"),
            "G3 编辑态底栏「取消 · 另存为 · 完成」：设计稿 vs 实拍（实拍缺取消）", g3_rows)

    print("== G4 悬浮条双钮 ==")
    g4_rows = []
    for th, de, ac in (("浅", "方案④-看图态-浅色.png", "w238-看图-浅.png"),
                       ("深", "方案④-看图态-深色.png", "w238-看图-深.png")):
        di, ai = load(os.path.join(DES, de)), load(os.path.join(W238, ac))
        dh, dw = di.size[1], di.size[0]
        ah, aw = ai.size[1], ai.size[0]
        db = find_brand(di, (int(dw * 0.55), int(dh * 0.58), dw, int(dh * 0.97)))
        ab = find_brand(ai, (int(aw * 0.55), int(ah * 0.58), aw, int(ah * 0.97)))
        print("  %s design=%s actual=%s" % (th, db, ab))
        if not db:
            db = (int(dw * 0.5), int(dh * 0.82), int(dw * 0.75), int(dh * 0.9))
        if not ab:
            ab = (int(aw * 0.6), int(ah * 0.66), int(aw * 0.8), int(ah * 0.78))
        dc = crop_box(di, (max(0, db[0] - 330), max(0, db[1] - 32),
                           min(dw, db[2] + 30), min(dh, db[3] + 32)))
        ac = crop_box(ai, (max(0, ab[0] - 330), max(0, ab[1] - 32),
                           min(aw, ab[2] + 30), min(ah, ab[3] + 32)))
        g4_rows.append(("悬浮条 · %s色" % th,
                        [("设计稿 · %s" % th, dc), ("实拍 · %s" % th, ac)]))
    compose(os.path.join(OUT, "g4-悬浮条双钮.png"),
            "G4 看图态悬浮条右端「批量 | 编辑」：设计稿 vs 实拍", g4_rows)

    print("== G5 成对切换钮 ==")
    g5_rows = []
    for th, ac in (("浅", "w242-裁剪-成对比例-浅.png"),
                   ("深", "w242-裁剪-成对比例-深.png")):
        ai = load(os.path.join(W242, ac))
        ac_crop = ai.crop((1016, 116, min(ai.size[0], 1268), 274))
        card = spec_card(th)
        g5_rows.append(("成对切换 · %s色" % th,
                        [("设计口径卡 · %s" % th, card), ("实拍 · %s" % th, ac_crop)]))
    compose(os.path.join(OUT, "g5-成对切换钮.png"),
            "G5 裁剪比例成对切换：设计口径卡 vs 实拍（右侧参数栏）", g5_rows)

    print("W243CROPS DONE")


if __name__ == "__main__":
    sys.exit(main())
