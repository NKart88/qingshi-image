"""#W143 §3.4：Tier1 hover 动效单一入口（状态色走 QSS，本模块管 lift+柔影）。

所有 Tier1 控件（功能卡 / 缩略图 / 悬浮任务条按钮 / 空态最近项 / 预设 tile）
调用 ``apply_feature_hover()``，禁止复制粘贴 viewer 里那套 lift 代码。

口径（design\\全局交互态规范-2026-12-21.md §3.4）：
- hover = 状态色（QSS :hover 负责）+ 140ms OutCubic 上浮 ≤1px + _SHADOW[tier] 柔影；
- press 落回（位移回 0），不加位移；leave 归位并撤影；
- 时长沿用 rev6 viewer 基准 _LIFT_MS=140（MOTION_MS 表里 fast=120 是
  另一套已登记值，规范原文写的是 "duration≈140ms"，照基准不新增数字）。

**口径偏差（2026-12-21 实测，待 #W158/设计复核）**：Tier1 控件级「柔影」暂不实装。
QGraphicsDropShadowEffect 挂到悬浮条按钮上后，按钮在窗口级渲染中整体消失
（A/B/C 隔离：无影 #ff0000 → 挂影 #ffffff 空白 → 摘影恢复；offscreen 与真机
windows 平台、DPR2 修正采样后均复现；伴随 QPainter 重入报错
`QWidgetEffectSourcePrivate::pixmap: Painter not active`，疑似与祖先控件已挂
QGraphicsOpacityEffect 的嵌套 effect 冲突）。挂影的 hover 截图实测 0 色差，
即「按钮被吞」而非「影没画」。故本模块只做 状态色 + 1px 抬升；柔影待改为
paintEvent 直绘或去掉嵌套依赖后再补。
"""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QObject, QEvent, QVariantAnimation
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

from design import theme_manager as _tm

#: hover lift 时长（rev6 viewer.py _LIFT_MS=140 为已实现基准）
LIFT_MS = 140


def _shadow_spec(tier: str):
    """取当前主题 _SHADOW[tier] = (blur, (dx, dy), (r, g, b, a))。"""
    table = _tm._SHADOW.get(_tm.current(), _tm._SHADOW[_tm.LIGHT])
    return table.get(tier) or table.get("lg")


class _HoverLift(QObject):
    """给一个 widget 挂 hover lift + 柔影（eventFilter 单实例）。"""

    def __init__(self, widget: QWidget, lift_px: float, tier: str):
        super().__init__(widget)
        self._w = widget
        self._lift_px = float(lift_px)
        self._tier = str(tier)
        self._v = 0.0            # 当前 lift 进度 0..1
        self._base = None        # 归位基准（enter 时捕获）
        self._anim: QVariantAnimation | None = None
        self._shadow = False

    # -- 动画 ------------------------------------------------------------
    def _to(self, target: float) -> None:
        # 柔影暂不挂（见模块 docstring「口径偏差」：挂影按钮会被 effect 吞掉）
        if self._anim is not None:
            self._anim.stop()
        a = QVariantAnimation(self)
        a.setDuration(LIFT_MS)
        a.setEasingCurve(QEasingCurve.Type.OutCubic)
        a.setStartValue(self._v)
        a.setEndValue(target)
        a.valueChanged.connect(self._apply)
        a.finished.connect(self._settled)
        self._anim = a
        a.start()

    def _apply(self, v) -> None:
        self._v = float(v)
        w = self._w
        if self._base is None:
            self._base = w.pos()          # 首次 enter 捕获布局给的原位
        w.move(self._base.x(),
               round(self._base.y() - self._lift_px * self._v))

    def _settled(self) -> None:
        if self._v <= 0.001:
            # 完全落回：还原原位
            if self._base is not None:
                self._w.move(self._base)

    # -- 影（暂禁用，保留实现备查；见模块 docstring「口径偏差」） --------
    def _add_shadow(self) -> None:
        return
        # pragma: no cover —— 下列为原始柔影实现，挂影会触发渲染空白缺陷
        if self._shadow:
            return
        spec = _shadow_spec(self._tier)
        if spec is None:
            return
        blur, off, rgba = spec
        eff = QGraphicsDropShadowEffect(self._w)
        eff.setBlurRadius(blur)
        eff.setOffset(off[0], off[1])
        eff.setColor(QColor(*rgba))
        self._w.setGraphicsEffect(eff)
        self._shadow = True

    def _drop_shadow(self) -> None:
        return
        # pragma: no cover —— 见 _add_shadow
        if not self._shadow:
            return
        self._w.setGraphicsEffect(None)
        self._shadow = False

    # -- 事件 ------------------------------------------------------------
    def eventFilter(self, obj, ev):         # noqa: N802
        t = ev.type()
        if t == QEvent.Type.Enter:
            self._to(1.0)
        elif t == QEvent.Type.Leave:
            self._to(0.0)
        elif t == QEvent.Type.MouseButtonPress:
            self._to(0.0)                   # press 落回，不加位移
        elif t == QEvent.Type.MouseButtonRelease:
            if self._w.underMouse():
                self._to(1.0)
        return super().eventFilter(obj, ev)


def apply_feature_hover(widget: QWidget, lift_px: float = 1.0,
                        shadow_tier: str = "lg") -> None:
    """给 Tier1 控件挂统一 hover 动效；重复调用幂等。"""
    if getattr(widget, "_w143_hover_lift", None) is not None:
        return
    f = _HoverLift(widget, lift_px, shadow_tier)
    widget._w143_hover_lift = f            # noqa: SLF001（保活引用，防 GC）
    widget.installEventFilter(f)
