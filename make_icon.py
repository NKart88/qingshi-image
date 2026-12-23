# -*- coding: utf-8 -*-
"""
生成 NKart Image 的应用图标。

设计说明
--------
- 圆角方形底板：深色渐变（#1b2440 → #0d1220），呼应应用深色 UI
- 主体：一个「取景框 / 图像」轮廓 —— 圆角矩形边框（亮青 #38e1c8），
  内部左上角一个小圆点代表太阳，底部一道斜向渐变代表山/波形
- 中央字母 N：由两条斜向亮青条构成，形成动感与「N」字形
- 右下角一枚小圆角方块（PDF/文档页角标），带折角

输出：
- icon.png         1024×1024 主图
- icon.ico         多尺寸 Windows 图标（16/24/32/48/64/128/256）
- icon_16..256.png  各尺寸 PNG（备用）
"""
from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFilter

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE = 1024
SS = 4  # 超采样倍数，绘制后缩小以获得平滑边缘


def lerp(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def rounded_rect_mask(size: int, radius: int) -> Image.Image:
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size - 1, size - 1),
                                        radius=radius, fill=255)
    return m


def vertical_gradient(size: int, top: tuple, bottom: tuple) -> Image.Image:
    img = Image.new("RGB", (1, size))
    px = img.load()
    for y in range(size):
        px[0, y] = lerp(top, bottom, y / max(1, size - 1))
    return img.resize((size, size), Image.Resampling.BILINEAR)


def diagonal_gradient(size: int, c1: tuple, c2: tuple) -> Image.Image:
    """对角渐变贴图。"""
    small = 64
    img = Image.new("RGB", (small, small))
    px = img.load()
    for y in range(small):
        for x in range(small):
            t = (x / (small - 1) * 0.45 + y / (small - 1) * 0.55)
            px[x, y] = lerp(c1, c2, min(1.0, max(0.0, t)))
    return img.resize((size, size), Image.Resampling.BILINEAR)


def draw_icon() -> Image.Image:
    S = BASE * SS
    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # ---------- 底板 ----------
    plate = vertical_gradient(S, (30, 44, 78), (11, 15, 28)).convert("RGBA")

    # 顶部一抹高光（模拟玻璃质感）
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-S * 0.35, -S * 0.85, S * 0.95, S * 0.28),
               fill=(70, 120, 220, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.10))
    plate = Image.alpha_composite(plate, glow)

    # 右下角一点青色氛围光
    glow2 = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd2 = ImageDraw.Draw(glow2)
    gd2.ellipse((S * 0.45, S * 0.55, S * 1.30, S * 1.35),
                fill=(40, 200, 190, 55))
    glow2 = glow2.filter(ImageFilter.GaussianBlur(S * 0.11))
    plate = Image.alpha_composite(plate, glow2)

    # 圆角遮罩
    mask = rounded_rect_mask(S, int(S * 0.225))
    canvas.paste(plate, (0, 0), mask)

    d = ImageDraw.Draw(canvas)

    # ---------- 外框描边 ----------
    d.rounded_rectangle((int(S * 0.055), int(S * 0.055), S - int(S * 0.055) - 1,
                         S - int(S * 0.055) - 1),
                        radius=int(S * 0.225),
                        outline=(90, 255, 232, 60), width=int(S * 0.012))

    # ---------- 取景框（图像框）----------
    fx0, fy0 = S * 0.185, S * 0.205
    fx1, fy1 = S * 0.815, S * 0.745
    frame_w = int(S * 0.030)

    # 外框阴影
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((fx0, fy0 + S * 0.016, fx1, fy1 + S * 0.016),
                         radius=int(S * 0.075), outline=(0, 0, 0, 130),
                         width=frame_w)
    shadow = shadow.filter(ImageFilter.GaussianBlur(S * 0.018))
    canvas = Image.alpha_composite(canvas, shadow)
    d = ImageDraw.Draw(canvas)

    # 取景框本体：圆角矩形轮廓
    d.rounded_rectangle((fx0, fy0, fx1, fy1), radius=int(S * 0.075),
                        outline=(56, 225, 200, 255), width=frame_w)

    # ---------- 内部内容：太阳 + 山（经典"图片"符号）----------
    # 太阳放在左上角，不与字母 N 冲突
    sun_r = S * 0.044
    sun_cx, sun_cy = fx0 + S * 0.108, fy0 + S * 0.105
    d.ellipse((sun_cx - sun_r, sun_cy - sun_r, sun_cx + sun_r, sun_cy + sun_r),
              fill=(255, 214, 102, 255))

    # 山：只在取景框底部一条窄带，两座错落的山峰
    d.polygon([(fx0 + S * 0.030, fy1 - S * 0.028),
               (fx0 + S * 0.150, fy0 + S * 0.455),
               (fx0 + S * 0.265, fy1 - S * 0.028)],
              fill=(56, 225, 200, 175))
    d.polygon([(fx0 + S * 0.185, fy1 - S * 0.028),
               (fx0 + S * 0.330, fy0 + S * 0.490),
               (fx0 + S * 0.470, fy1 - S * 0.028)],
              fill=(140, 162, 255, 190))

    # ---------- 中央字母 N（亮青斜条）----------
    # N 由左竖、右竖、中间斜线三段构成，压在取景框正中
    n_cx, n_cy = S * 0.500, S * 0.462
    n_h = S * 0.245           # 字母高度
    n_w = S * 0.240           # 字母宽度
    stroke = S * 0.054        # 笔画粗细

    def bar(draw, x0, y0, x1, y1, color):
        draw.line((x0, y0, x1, y1), fill=color, width=int(stroke))
        r = stroke / 2
        for (cx, cy) in ((x0, y0), (x1, y1)):
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)

    top, bottom = n_cy - n_h / 2, n_cy + n_h / 2
    left, right = n_cx - n_w / 2, n_cx + n_w / 2

    # N 的整体发光
    neon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    nd = ImageDraw.Draw(neon)
    bar(nd, left, top, left, bottom, (56, 225, 200, 255))
    bar(nd, right, top, right, bottom, (56, 225, 200, 255))
    bar(nd, left, top, right, bottom, (56, 225, 200, 255))
    neon_blur = neon.filter(ImageFilter.GaussianBlur(S * 0.030))
    canvas = Image.alpha_composite(canvas, neon_blur)
    d = ImageDraw.Draw(canvas)

    # N 本体
    bar(d, left, top, left, bottom, (86, 255, 232, 255))
    bar(d, right, top, right, bottom, (86, 255, 232, 255))
    bar(d, left, top, right, bottom, (150, 255, 246, 255))

    # ---------- 右下角文档角标（PDF）----------
    doc_w = S * 0.195
    doc_h = S * 0.228
    dx1, dy1 = S * 0.850, S * 0.878
    dx0, dy0 = dx1 - doc_w, dy1 - doc_h
    fold = S * 0.062

    # 角标阴影
    d.rounded_rectangle((dx0 + S * 0.014, dy0 + S * 0.020, dx1 + S * 0.014, dy1 + S * 0.020),
                        radius=int(S * 0.028), fill=(0, 0, 0, 100))
    d.polygon([(dx0, dy0), (dx1 - fold, dy0), (dx1, dy0 + fold), (dx1, dy1), (dx0, dy1)],
              fill=(240, 245, 255, 255))
    # 折角
    d.polygon([(dx1 - fold, dy0), (dx1, dy0 + fold), (dx1 - fold, dy0 + fold)],
              fill=(150, 172, 214, 255))
    # 文档里的三条线
    line_color = (86, 130, 190, 255)
    for i in range(3):
        y = dy0 + S * 0.078 + i * S * 0.043
        d.line((dx0 + S * 0.034, y, dx1 - S * 0.048 - (i == 2) * S * 0.026, y),
               fill=line_color, width=int(S * 0.015))

    # ---------- 缩回 ----------
    out = canvas.resize((BASE, BASE), Image.Resampling.LANCZOS)
    return out


def main():
    icon = draw_icon()
    png = os.path.join(OUT_DIR, "icon.png")
    icon.save(png, "PNG")
    print("已生成", png, icon.size)

    # 多尺寸 ICO（Pillow 的 sizes 参数需要 (w, h) 元组）
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
    ico_path = os.path.join(OUT_DIR, "icon.ico")
    icon.save(ico_path, "ICO", sizes=sizes)
    print("已生成", ico_path)

    for s in (16, 24, 32, 48, 64, 128, 256, 512):
        p = os.path.join(OUT_DIR, f"icon_{s}.png")
        icon.resize((s, s), Image.Resampling.LANCZOS).save(p, "PNG")
    print("已生成各尺寸 PNG")


if __name__ == "__main__":
    main()
