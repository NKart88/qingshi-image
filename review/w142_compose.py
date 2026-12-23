# -*- coding: utf-8 -*-
"""W142 前后对比拼图：dock 条（深/浅）+ tooltip 整屏（深/浅）。

输出 review\\w142_shots\\cmp_*.png；标签用 arial（英文，规避无 CJK 字体）。
"""
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "review", "w142_shots")

LABEL_BG = (24, 28, 36)
LABEL_FG = (235, 240, 248)


def _font(size: int):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _label(img: Image.Image, text: str) -> Image.Image:
    """顶部加 36px 标签条。"""
    bar = 36
    out = Image.new("RGB", (img.width, img.height + bar), LABEL_BG)
    d = ImageDraw.Draw(out)
    d.text((10, 6), text, fill=LABEL_FG, font=_font(22))
    out.paste(img, (0, bar))
    return out


def side(by_name: str, a_tag: str, b_tag: str, out_name: str) -> None:
    a = Image.open(os.path.join(SHOTS, f"{a_tag}_{by_name}")).convert("RGB")
    b = Image.open(os.path.join(SHOTS, f"{b_tag}_{by_name}")).convert("RGB")
    h = max(a.height, b.height)
    a = _label(a, "BEFORE")
    b = _label(b, "AFTER")
    gap = 12
    out = Image.new("RGB", (a.width + b.width + gap, max(a.height, b.height)),
                    (60, 64, 72))
    out.paste(a, (0, 0))
    out.paste(b, (a.width + gap, 0))
    p = os.path.join(SHOTS, out_name)
    out.save(p)
    print(f"wrote {p} {out.width}x{out.height}")


def main() -> None:
    for theme in ("dark", "light"):
        side(f"{theme}_dock.png", "before", "after", f"cmp_dock_{theme}.png")
        side(f"{theme}_screen.png", "before", "after", f"cmp_tooltip_{theme}.png")
    # 说明条：before/after 关键数值
    notes = [
        "BEFORE: end caps L10/R10, gaps 6px, heights [15,25,28,30], slider h15,",
        "        bottom gap 20, tooltip = white system box (#ffffff, r6).",
        "AFTER : end caps L16/R16, gaps 8px, heights all 30, slider h30,",
        "        bottom gap 24, tooltip = dark token bubble (#171b23, r8).",
    ]
    img = Image.new("RGB", (960, 4 * 26 + 20), (14, 16, 22))
    d = ImageDraw.Draw(img)
    for i, line in enumerate(notes):
        d.text((10, 10 + i * 26), line, fill=(223, 229, 239), font=_font(18))
    p = os.path.join(SHOTS, "cmp_notes.png")
    img.save(p)
    print(f"wrote {p}")


if __name__ == "__main__":
    main()
