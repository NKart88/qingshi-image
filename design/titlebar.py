# -*- coding: utf-8 -*-
"""顶栏按钮样式单一来源（W259 / 样式基线收口 P1-4）。

批量页 ``batchTopBar`` 与看图/编辑 ``titleBar`` 共用这里的 QSS 生成函数：
- ``ghost``：返回/关于（ghost 小档 30 高 / r6 / padding 0 10 / fs13，同一值）；
- ``win``：最小化 / 最大化；
- ``close``：关闭（hover 走 danger 令牌，不再两页各写 #e81123 字面量）。

颜色全部从当前主题 ``COLORS`` 读取，字面量只留在 fallback 默认值上。
"""
from __future__ import annotations


def _pick(col: dict, *keys: str, default: str = "") -> str:
    for k in keys:
        v = col.get(k)
        if v:
            return v
    return default


def titlebar_button_qss(object_name: str, col: dict, role: str) -> str:
    """按角色返回顶栏按钮 QSS（``role`` ∈ ghost/win/close）。"""
    fg = _pick(col, "fg-strong", "fg-1", "fg", default="#e6e9ef")
    fg2 = _pick(col, "fg-2", default="#a0a6b2")
    hover_bg = _pick(col, "bg-input-hover", default="#232a36")
    line = _pick(col, "line", default="#2a3140")
    line_hover = _pick(col, "line-hover", default=line)
    sel = _pick(col, "bg-sel", default="#232a36")
    soft = _pick(col, "brand-ghost", "brand-soft", default="#1a2246")
    n = object_name
    if role == "ghost":
        # W259 P1-4：batchBack / batchAbout / titleAboutBtn 三处同值
        return (
            "QPushButton#%s{background:transparent; color:%s;"
            " border:1px solid %s; border-radius:6px; padding:0 10px;"
            " min-height:28px; max-height:28px; font-size:13px;}"
            "QPushButton#%s:hover{background:%s; color:%s; border-color:%s;}"
            "QPushButton#%s:pressed{background:%s;}"
            % (n, fg2, line, n, hover_bg, fg, line_hover, n, sel))
    if role == "close":
        danger = _pick(col, "danger", default="#e81123")
        ink = _pick(col, "ink", default="#ffffff")
        return (
            "QPushButton#%s{background:transparent; color:%s; border:none;"
            " font-size:13px;}"
            "QPushButton#%s:hover{background:%s; color:%s;}"
            % (n, fg2, n, danger, ink))
    # win：最小化 / 最大化
    return (
        "QPushButton#%s{background:transparent; color:%s; border:none;"
        " font-size:13px;}"
        "QPushButton#%s:hover{background:%s; color:%s;}"
        % (n, fg2, n, soft, fg))


def apply_titlebar_button(btn, col: dict, role: str) -> None:
    """给单个顶栏按钮挂 QSS，并统一 ghost 档高度 30（两页一致）。"""
    if role == "ghost":
        btn.setFixedHeight(30)
        btn.setFlat(True)
    btn.setStyleSheet(titlebar_button_qss(btn.objectName(), col, role))
