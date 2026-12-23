# -*- coding: utf-8 -*-
"""把两套 theme.qss 渲染成 Qt 可直接使用的完整样式表，并生成勾号资源。

输出：design/theme.generated.qss        （深色，app.py 旧回退路径）
      design/theme_light.generated.qss  （浅色，W92 §6 新增，app.py 主题回退路径）
      design/icons/check.svg / check.png（复选框勾号）

运行：python design/build_theme.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

try:
    from design import tokens, tokens_light
except ImportError:
    sys.path.insert(0, HERE)
    import tokens  # type: ignore
    import tokens_light  # type: ignore

OUT_QSS = os.path.join(HERE, "theme.generated.qss")
OUT_QSS_LIGHT = os.path.join(HERE, "theme_light.generated.qss")
ICON_DIR = os.path.join(HERE, "icons")


CHECK_SVG = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
  <path d="M3.4 8.4 L6.4 11.4 L12.6 5.0" fill="none" stroke="{color}"
        stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""

# W174 §A：下拉/步进箭头真 chevron（替掉 CSS border 三角——Qt 子控件箭头
# 优先走 image:，border 三角会回退成实心黑方块）。16×16 视窗细线 V，
# 颜色随主题（浅 fg-2 #4f5869 / 深 fg-2 #aab3c5），QSS 用 image: 引用。
CHEVRON_DOWN = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
  <path d="M3.6 6.2 L8.0 10.6 L12.4 6.2" fill="none" stroke="{color}"
        stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""
CHEVRON_UP = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
  <path d="M3.6 9.8 L8.0 5.4 L12.4 9.8" fill="none" stroke="{color}"
        stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
"""


def write_chevron_icons() -> list[str]:
    """W174 §A：生成 chevron-down/up 的浅色与深色两枚（QSS image: 用）。"""
    os.makedirs(ICON_DIR, exist_ok=True)
    made: list[str] = []
    for name, tpl, color in (
            ("chevron-down-light", CHEVRON_DOWN, "#4f5869"),
            ("chevron-up-light", CHEVRON_UP, "#4f5869"),
            ("chevron-down-dark", CHEVRON_DOWN, "#aab3c5"),
            ("chevron-up-dark", CHEVRON_UP, "#aab3c5")):
        p = os.path.join(ICON_DIR, f"{name}.svg")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(tpl.format(color=color))
        made.append(p)
    return made


def write_check_icons() -> list[str]:
    """勾号用白色；同时给一张 2x PNG 供高 DPI 使用（若装了 Pillow）。"""
    os.makedirs(ICON_DIR, exist_ok=True)
    made: list[str] = []
    for name, color in (("check", "#ffffff"), ("check_2x", "#ffffff")):
        size = 16 if not name.endswith("_2x") else 32
        svg = CHECK_SVG.format(color=color).replace('width="16"', f'width="{size}"') \
            .replace('height="16"', f'height="{size}"').replace('viewBox="0 0 16 16"',
                                                                f'viewBox="0 0 {size} {size}"')
        p = os.path.join(ICON_DIR, f"{name}.svg")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(svg)
        made.append(p)
    return made


def _render(mod) -> str:
    """渲染一套 theme.qss；url(nkart://icon/check) Qt 不认，替换为真实相对路径。
    app.py 加载时会再按 _MEIPASS 校正一次（见 DESIGN.md §10）。"""
    qss = mod.build_qss()
    return qss.replace("url(nkart://icon/check)", "url(design/icons/check.svg)")


def main() -> int:
    dark = _render(tokens)
    light = _render(tokens_light)
    icons = write_check_icons()
    icons += write_chevron_icons()

    with open(OUT_QSS, "w", encoding="utf-8") as fh:
        fh.write(dark)
    print(f"wrote {OUT_QSS} ({len(dark)} chars)")
    with open(OUT_QSS_LIGHT, "w", encoding="utf-8") as fh:
        fh.write(light)
    print(f"wrote {OUT_QSS_LIGHT} ({len(light)} chars)")
    for p in icons:
        print("wrote", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
