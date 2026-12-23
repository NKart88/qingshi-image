# -*- coding: utf-8 -*-
"""
Nkart 浅色设计令牌（双主题之默认 · 2026-12-16）
======================================

照用户贴的「看图界面参考」做的一套浅色版：纯白底 / 大留白 / 悬浮圆角卡 /
暖色单一点缀 / 双语 eyebrow。结构镜像 tokens.py，只有 COLORS 不同；
字号 / 间距 / 圆角 / 控件尺寸与深色完全共用，便于两套主题来回切。

定位：双主题并存，浅色为默认（用户拍板），深色保留可切。theme.qss+tokens.py
与 theme_light.qss+tokens_light.py 是对称的两套真相来源，运行时由
design/theme_manager.py 选装载；接线见 design/双主题接线清单.md。

用法
----
    from design.tokens_light import build_qss
    app.setStyleSheet(build_qss())      # 读 theme_light.qss + 浅色色板
"""

from __future__ import annotations

import os
import re

from design import tokens as _base   # 共用 FONTS/SPACING/SIZES + render 逻辑

THEME_DIR = os.path.dirname(os.path.abspath(__file__))

# ==========================================================================
# 1. 浅色色板（命名与 tokens.py 一一对应，QSS 里仍写 @同名令牌）
# ==========================================================================
COLORS: dict[str, str] = {
    # ---- 底层：浅底，卡片用纯白「浮」在灰底上 ----
    "bg-base": "#eef0f4",        # 窗口底（冷调浅灰，给白卡让出对比）
    "bg-sunken": "#eceef3",      # 凹陷处（滑槽、内嵌区）
    "bg-table": "#fbfcfd",       # 表格底
    "bg-card": "#ffffff",        # 卡片、面板（悬浮白卡）
    "bg-card-hi": "#ffffff",     # 卡片顶受光面（浅色靠投影而非上亮渐变）
    "bg-raise": "#f4f6f9",       # 表头、次级面板、悬浮层底
    "bg-overlay": "#ffffff",     # 下拉弹层 / toast（飘起的白卡）
    # W142 ⑤（1.3.4 项 D）：tooltip 深色气泡，与深主题同值（白框弃用）
    "bg-tooltip": "#171b23",
    "fg-tooltip": "#dfe5ef",
    "bg-input": "#ffffff",       # 输入框底（白，靠边框勾勒）
    "bg-input-hover": "#f5f7fb",
    # 夸克极简：输入控件改为「填充式灰胶囊」——无边框、淡灰底、全圆角
    "field-bg": "#f4f5f7",       # 输入 / 下拉 / 数字框填充底（无边框胶囊）
    "field-bg-hover": "#eceef2",
    "field-bg-focus": "#ffffff", # 聚焦时转白 + brand 环，从灰海里浮起
    "bg-sel": "#e7ecfc",         # 列表 / 表格选中（brand 浅洗，深字 11.6:1）

    # 径向纵深用值：中心提亮到近白，向边缘 bg-base 过渡，让白卡「坐」住
    "bg-canvas-hi": "#f7f8fb",

    # ---- 边框（浅色里靠极细线 + 投影拉层次，线色克制）----
    "line-subtle": "#edeff2",    # 表格网格线（近乎不可见）
    "line": "#e3e6ec",           # 卡片外边框（发丝线）
    "line-hi": "#ffffff",        # 受光顶边（白）
    "line-lo": "#dde1e8",        # 下缘略压暗（配合投影做浮起）
    "line-input": "#c9cfd9",     # 输入框 / 按钮边框（对白底可辨识，非文字色）
    "line-hover": "#aab2c0",
    "line-focus": "#4553d6",     # 键盘焦点环（brand 同族）

    # ---- 文本（深字，全部对白底 ≥4.5）----
    "fg-strong": "#14161c",      # 标题、主数值
    "fg": "#242a35",             # 正文、按钮文字
    "fg-2": "#4f5869",           # 次要正文、单位
    "fg-muted": "#6b7488",       # 说明文字
    "fg-disabled": "#aab1be",    # 禁用态（有意低于 4.5）

    # ---- 品牌主色：靛紫，浅色下分「CTA 底」与「brand 文字」两支 ----
    "brand": "#4553d6",          # 主按钮底：白字 4.65:1（过线）
    "brand-hover": "#4d5ade",    # hover（白字略松，13px 大控件按 3:1 即可）
    "brand-pressed": "#3a48bd",  # 按下（白字 6.0:1）
    "brand-ink": "#3a48c2",      # 浅底上的 brand 文字 / 图标 / 选中边（白底 6.5:1）
    "brand-soft": "#eef0fd",     # brand 浅洗底（hover 行、信息条、分段 hover）

    # ---- 品牌渐变：取自 Nkart 官方 logo SVG（minimax 交付，nkart-logo.svg，斜向 135°），仅用于 app 图标 / 顶栏品牌标 ----
    # 硬规则：渐变**不得**用于 CTA 实心、正文文字、整页背景（那是 AI slop）；CTA 仍用上面 solid brand。
    "brand-grad-a": "#6e7cff",   # logo 渐变 0%（浅 periwinkle，官方 SVG stop）
    "brand-grad-b": "#4655db",   # logo 渐变 52%（官方品牌锚点色 = 现有主色）
    "brand-grad-c": "#2f37b4",   # logo 渐变 100%（深 indigo，官方 SVG stop）
    "logo-band": "#bcc4ff",      # logo 斜带渐变尾（white→此色）
    "logo-ink": "#1c2438",       # logo「kart」字色（navy-black，顶栏字标 ink，与官方 lockup TXT1 一致）
    "logo-n": "#4655db",         # 字标「N」800（官方品牌锚点色，深浅同值）
    "logo-sub": "#6b7392",       # 副标「图片批量处理器」（浅底，DESIGN §2.4.1；W113 裁决：app 内小字标轻字距 ~1px，+10px 只给 lockup 资源）

    # ---- 语义色：浅色下 fg 一律压深到 ≥4.5 ----
    "success": "#1a7f37",
    "success-fg": "#116329",
    "danger": "#cf222e",
    "danger-hover": "#a01b26",
    "danger-fg": "#a40e26",
    "warning": "#9a6700",
    "warning-fg": "#7a5c00",
    "info": "#0969da",
    "purple": "#8250df",
    "orange": "#bc4c00",
    "ink": "#ffffff",
    "ink-warn": "#1a1200",

    # ---- 状态胶囊（浅色版：浅底 + 深字）----
    "chip-ok-bg": "#dafbe1",
    "chip-ok-fg": "#116329",
    "chip-err-bg": "#ffebe9",
    "chip-err-fg": "#a40e26",
    "chip-warn-bg": "#fff8c5",
    "chip-warn-fg": "#7a5c00",
    "chip-info-bg": "#e7effd",
    "chip-info-fg": "#0a5bd3",

    # ---- 品质感组件：面板内指标卡 / 单位标签 ----
    "metric-bg": "#f7f9fc",
    "metric-border": "#e3e8f0",
    "unit-bg": "#eef1f6",
    "unit-border": "#d9dfe9",
    "unit-fg": "#5a6577",

    # ---- 画布 / 遮罩 ----
    "canvas": "#f4f5f8",         # 看图区底（浅，贴合参考图）
    "scrim": "#66000000",
}

FONTS = _base.FONTS
SPACING = _base.SPACING
SIZES = _base.SIZES
# 浅色悬浮卡用更大圆角（夸克参考图卡片圆润 ~16px），其余沿用深色值
RADIUS = {**_base.RADIUS, "r-card": "16px", "r-field": "12px"}


def _vars() -> dict[str, str]:
    v: dict[str, str] = {}
    v.update(COLORS)
    v.update(FONTS)
    v.update(SPACING)
    v.update(RADIUS)
    v.update(SIZES)
    return v


_MERGED: dict[str, str] = {}
_MERGED.update(COLORS)
_MERGED.update(FONTS)
_MERGED.update(SPACING)
_MERGED.update(RADIUS)
_MERGED.update(SIZES)

_TOKEN_RE = re.compile(r"@([a-zA-Z0-9_-]+)")
_DEF_RE = re.compile(r"^\s*@([a-zA-Z0-9_-]+)\s*:\s*.+?;\s*$", re.M)


def render(src: str) -> str:
    """浅色版令牌替换（未定义令牌抛错）。"""
    src = _DEF_RE.sub("", src)

    def sub(m: "re.Match") -> str:
        key = m.group(1)
        if key not in _MERGED:
            raise KeyError(f"未定义的设计令牌：@{key}")
        return _MERGED[key]

    return _TOKEN_RE.sub(sub, src)


def build_qss(path: str | None = None) -> str:
    """读取 theme_light.qss 并渲染成 Qt 可直接使用的完整样式表。"""
    p = path or os.path.join(THEME_DIR, "theme_light.qss")
    with open(p, "r", encoding="utf-8") as fh:
        return render(fh.read())


if __name__ == "__main__":
    try:
        out = build_qss()
        print(f"light rendered {len(out)} chars from theme_light.qss")
    except FileNotFoundError:
        print("theme_light.qss 尚未创建")
