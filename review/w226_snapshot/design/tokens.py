# -*- coding: utf-8 -*-
"""
Nkart 设计令牌（唯一数值来源）
==============================

theme.qss 里的所有颜色都在这里定义，QSS 里只写 @令牌名，渲染时替换。
新增控件样式时：先在这里加令牌，再在 theme.qss 里用 @名称 引用，
禁止在 QSS 里直接写 #RRGGBB —— design/test_tokens.py 会检查这一点。

与 DESIGN.md 的对应：§2 色板、§3 字阶、§4 间距、§5 圆角、§6 控件高度。
改任何一个数值都要同步改 DESIGN.md 的表格。

用法
----
    import sys; sys.path.insert(0, r"...\\image-tool")
    from design.tokens import build_qss
    app.setStyleSheet(build_qss())
"""

from __future__ import annotations

import os
import re

THEME_DIR = os.path.dirname(os.path.abspath(__file__))

# ==========================================================================
# 1. 色板（DESIGN.md §2）—— 命名约定：类别-层级-用途
# ==========================================================================
COLORS: dict[str, str] = {
    # ---- 底层：从深到浅，边缘更暗、内容区稍亮 ----
    "bg-base": "#0b0e15",      # 窗口底（2026-12-16 略压深，给径向中心提亮留出层次）
    "bg-sunken": "#0d1016",    # 输入框、滑槽等凹陷处
    "bg-table": "#12151b",     # 表格底
    "bg-card": "#14171e",      # 卡片、面板
    "bg-card-hi": "#1e2531",   # 卡片顶部受光面（渐变起点，营造浮起）
    "bg-raise": "#161a22",     # 统计卡、表头、悬浮层
    "bg-overlay": "#171b23",   # 下拉弹层、tooltip、toast
    # W142 ⑤（1.3.4 项 D，用户 12:42「别留系统白框」）：tooltip 统一深色
    # 气泡——浅色主题 bg-overlay=白底会出白框，故单独给双主题**同值**的一对。
    "bg-tooltip": "#171b23",   # tooltip 气泡底（深浅同值）
    "fg-tooltip": "#dfe5ef",   # tooltip 气泡字（深浅同值，对底 13.6:1）
    "bg-input": "#1a1f28",     # 次级按钮底
    "bg-input-hover": "#232a36",
    "bg-sel": "#26306a",       # 列表 / 表格选中（2026-12-16 随品牌色转靛紫调，白字 12.3:1）

    # 径向纵深用值（2026-12-16 B 档）：窗口底由中心 bg-canvas-hi 向边缘 bg-base 过渡
    "bg-canvas-hi": "#12161f",  # qradialgradient 中心提亮（极淡），让卡片「坐」住

    # ---- 边框 ----
    "line-subtle": "#1e232c",  # 表格网格线
    "line": "#232936",         # 卡片外边框
    "line-hi": "#3a4658",      # 受光顶边（立体感：卡片/按钮上缘提亮）
    "line-lo": "#0a0c11",      # 投影底边（立体感：下缘压暗，等效 1px 硬阴影）
    "line-input": "#5a6478",   # 输入框 / 按钮边框（对底 ≥3:1，可辨识）
    "line-hover": "#6b7689",   # hover 态边框（≥3.8:1）
    "line-focus": "#8a9bff",   # 键盘焦点环（2026-12-16 随品牌转靛，与 brand-soft 同族 7.0:1）

    # ---- 文本 ----
    "fg-strong": "#f2f5fa",    # 标题、主数值         16.4:1
    "fg": "#dfe5ef",           # 正文、按钮文字       14.2:1
    "fg-2": "#aab3c5",         # 次要正文、单位        8.5:1
    "fg-muted": "#8b93a7",     # 说明文字             5.8:1
    "fg-disabled": "#667085",  # 禁用态（有意低于 4.5，见 §2.6）

    # ---- 品牌主色（2026-12-16 品质感 B 档：系统蓝 → 靛紫签名色）----
    # 旧 #2d6be0 是「系统默认蓝」，正是界面显普通的第一主因。换成 Linear 系的
    # 靛紫（hue≈234），更有辨识度；CTA 底白字仍 5.3:1，深底文字 7.8:1。
    "brand": "#4f5fd6",        # 主按钮底：白字 5.33:1
    "brand-hover": "#5566e0",
    "brand-pressed": "#4251c2",
    "brand-soft": "#97a5ff",   # 深底上的主色文字 / 图标 / 选中边：7.8:1
    "brand-ghost": "#1a2246",  # 主色浅底（hover 行、信息条、分段 hover）

    # ---- 顶栏字标 lockup（W112 / DESIGN §2.4.1）----
    "logo-n": "#4655db",       # 字标「N」800（官方品牌锚点色，深浅同值）
    "logo-ink": "#ffffff",     # 字标「kart」（深底 ink #ffffff）
    "logo-sub": "#9aa3c7",     # 副标「图片批量处理器」（深底，W113 裁决：app 内小字标轻字距 ~1px；+10px/-3px 只给 lockup 资源，见 DESIGN §2.4.1）

    # ---- 语义色：* 作底配 @ink；*-fg 作深底上的文字 ----
    "success": "#1f883d",
    "success-fg": "#3fb950",
    "danger": "#da3633",
    "danger-fg": "#e5534b",
    "warning": "#d29922",
    "warning-fg": "#d29922",
    "info": "#6ea8ff",
    "purple": "#8957e5",
    "orange": "#f0883e",
    "ink": "#ffffff",
    "ink-warn": "#1a1200",     # 警告黄底上的字

    # ---- 状态胶囊浅底 ----
    "chip-ok-bg": "#10281a",
    "chip-ok-fg": "#7ee89a",
    "chip-err-bg": "#3a1416",
    "chip-err-fg": "#ffb3b0",
    "chip-warn-bg": "#3d2b00",
    "chip-warn-fg": "#ffd76a",
    "chip-info-bg": "#161f3d",
    "chip-info-fg": "#a9c8ff",

    # ---- 品质感 B 档新增（2026-12-16）：面板内指标卡 / 单位标签 ----
    "metric-bg": "#0e141e",      # 卡内大数字指标卡底（比卡片再凹一档）
    "metric-border": "#222d42",
    "unit-bg": "#141b28",        # 输入框内 PX/MB 单位小标签
    "unit-border": "#283248",
    "unit-fg": "#7d93b3",

    # ---- 画布 / 遮罩 ----
    "canvas": "#0b0d12",
    "scrim": "#99000000",
}

# ==========================================================================
# 2. 字号 / 字重（§3）—— 单位 px，96 DPI 下 1px = 1 物理像素
# ==========================================================================
FONTS: dict[str, str] = {
    # W186（看图细节优化）：字族与定稿 mock 一致——拉丁/数字走 Segoe UI，中文回落雅黑
    "font-family": '"Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei", sans-serif',
    "fs-11": "11px",
    "fs-12": "12px",
    "fs-13": "13px",
    "fs-15": "15px",
    "fs-18": "18px",
    "fs-20": "20px",
    "fw-regular": "400",
    # W186（DESIGN.md §3.1）：雅黑无真 500，Qt 合成加粗会发糊；定稿浏览器 500 实落 400
    "fw-medium": "400",
    "fw-semibold": "600",
    "fw-bold": "700",
}

# ==========================================================================
# 3. 间距（§4）—— 4 的倍数；12 / 14 为既有值，保留兼容
# ==========================================================================
SPACING: dict[str, str] = {
    "sp-1": "2px",
    "sp-2": "4px",
    "sp-3": "6px",
    "sp-4": "8px",
    "sp-5": "10px",
    "sp-6": "12px",
    "sp-7": "14px",
    "sp-8": "16px",
    "sp-10": "20px",
    "sp-12": "24px",
}

# ==========================================================================
# 4. 圆角（§5）—— 同一层级只许用同一个值，全套最多 5 个圆角
# ==========================================================================
RADIUS: dict[str, str] = {
    "r-1": "4px",     # 复选框、徽标
    "r-2": "6px",     # 输入框、按钮、分段按钮
    "r-3": "8px",     # 小组、下拉弹层、进度条
    "r-4": "10px",    # 卡片、表格外框
    "r-5": "12px",    # 投放区
    "r-pill": "999px",
    # W134 rev5：QSlider 子控件（groove/handle）在 Qt QSS 里不接受超半宽的
    # 半径——@r-pill(999px) 画在 16px 手柄上会退化成直角方块（实测见
    # review\w134_rev5_slidetest_a_999.png），必须写「外框半宽」的精确值。
    "r-groove": "2px",        # 4px 滑槽的半高，胶囊圆头
    # W157 ⑤ 滑杆去白底（悬浮条整改稿 §3「画掉 theme 里白描边」）：手柄改
    # 16×16 border:none 实心圆点，半宽 = 8；hover 18×18 半宽 = 9。
    # 旧口径（14+2px 白描边=18 外框 → r 9/10）随 @handle-ring 一并移除。
    "r-handle": "8px",        # 16px 实心圆点半宽
    "r-handle-hover": "9px",  # hover 18px 实心圆点半宽
    # 顶栏分段统一-2026-12-21（用户 18:35 确认）：分段槽底 track 圆角 9；
    # 段本身 6px 走既有 @r-2。DESIGN.md §5 同步。
    "r-seg": "9px",           # 分段按钮组槽底 track
}

# ==========================================================================
# 5. 控件尺寸（§6）—— 一屏内控件高度只许三档
# ==========================================================================
SIZES: dict[str, str] = {
    "h-sm": "24px",
    "h-md": "30px",
    "h-lg": "36px",
    # 顶栏分段统一-2026-12-21（用户 18:35 确认，数值表⑥逐行直抄）：
    # 分段按钮段高 28px——spec 明确 28，位于 24/30/36 三档之外，spec 优先；
    # DESIGN.md §6 同步。
    "h-seg": "28px",
    "bar-h": "22px",
    "icon-16": "16px",
    "icon-20": "20px",
    "icon-32": "32px",
}

# ==========================================================================
# 6. 动效（§7）—— QSS 不支持 transition，供 Python 侧 QPropertyAnimation 使用
# ==========================================================================
MOTION_MS: dict[str, int] = {
    "instant": 0,
    "fast": 120,
    "base": 200,
    "slow": 320,
    "toast": 2600,
    "loading-delay": 300,
}


def _vars() -> dict[str, str]:
    v: dict[str, str] = {}
    v.update(COLORS)
    v.update(FONTS)
    v.update(SPACING)
    v.update(RADIUS)
    v.update(SIZES)
    return v


_TOKEN_RE = re.compile(r"@([a-zA-Z0-9_-]+)")
_DEF_RE = re.compile(r"^\s*@([a-zA-Z0-9_-]+)\s*:\s*.+?;\s*$", re.M)


def render(src: str) -> str:
    """把 @令牌名 替换成真实值；未定义的令牌直接抛错，避免 QSS 静默失效。"""
    src = _DEF_RE.sub("", src)
    table = _vars()

    def sub(m: re.Match) -> str:
        key = m.group(1)
        if key not in table:
            raise KeyError(f"未定义的设计令牌：@{key}")
        return table[key]

    return _TOKEN_RE.sub(sub, src)


def build_qss(path: str | None = None) -> str:
    """读取 theme.qss（带 @令牌）并渲染成 Qt 可直接使用的完整样式表。"""
    p = path or os.path.join(THEME_DIR, "theme.qss")
    with open(p, "r", encoding="utf-8") as fh:
        return render(fh.read())


if __name__ == "__main__":
    try:
        out = build_qss()
        print(f"rendered {len(out)} chars from theme.qss")
    except FileNotFoundError:
        print("theme.qss 尚未创建")