# -*- coding: utf-8 -*-
"""W238 / W241：顶栏主题胶囊（浅深互切，全圆角）。

视觉基准：design/方案④-顶栏主题胶囊-2026-12-23/主题胶囊-速览.html
W254（用户 12-23 10:56 实拍「胶囊要稍微缩小一点」）：整体 76×32 → 68×28，
滑块 34×26 → 30×22，图标 14 → 13px，动画 220 → 200ms。
- 高 28，全圆角；☀ / 🌙 各占 30×22 槽，字号 13px；
- 品牌色滑块 30×22，切换时 0.2s QPropertyAnimation 滑动；
- 点击或空格/回车切换当前主题：走 theme_manager.toggle（互斥、持久化、
  免重启刷新其余窗口），并靠 theme_manager.register 保持多个入口同步。
"""
from __future__ import annotations

from PySide6.QtCore import (QEasingCurve, QPropertyAnimation, Property, QRectF,
                            Qt)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

from design import theme_manager as _theme

_WIDTH = 68
_HEIGHT = 28
_KNOB_W = 30
_KNOB_H = 22
_KNOB_L = 3
_KNOB_R = 35
_STEP = 32


class ThemeSwitch(QWidget):
    """顶栏主题胶囊；左右两个槽：左 ☀ 浅色、右 🌙 深色。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("themeSwitch")
        self.setFixedSize(_WIDTH, _HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("切换主题")
        self._pressed = False
        self._knob = float(_KNOB_R if _theme.current() == _theme.DARK else _KNOB_L)
        self._anim = QPropertyAnimation(self, b"knobPos", self)
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._unreg = _theme.register(self._sync)
        self.destroyed.connect(lambda *_: self._unreg())
        self._sync_tooltip()
        self.setToolTip(self.toolTip())

    # ---- 动画属性 ----
    def _get_knob(self):
        return self._knob

    def _set_knob(self, value):
        self._knob = float(value)
        self.update()

    knobPos = Property(float, _get_knob, _set_knob)

    def _target(self) -> float:
        return float(_KNOB_R if _theme.current() == _theme.DARK else _KNOB_L)

    def _sync(self):
        target = self._target()
        if abs(self._knob - target) > 0.01:
            self._anim.stop()
            self._anim.setStartValue(float(self._knob))
            self._anim.setEndValue(float(target))
            self._anim.start()
        self._sync_tooltip()
        self.update()

    def _sync_tooltip(self):
        nxt = "深色" if _theme.current() == _theme.LIGHT else "浅色"
        self.setToolTip(f"切换{nxt}主题")
        self.setAccessibleDescription(f"当前{'浅色' if _theme.current() == _theme.LIGHT else '深色'}主题，点击切换为{nxt}")

    # ---- 交互 ----
    def toggle(self):
        _theme.toggle(QApplication.instance())

    def click(self):
        """编程式点击（测试用，等价于鼠标左键点一下）。"""
        self.toggle()

    def mousePressEvent(self, ev):               # noqa: N802
        if ev.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
            ev.accept()
            return
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):             # noqa: N802
        if ev.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            self.update()
            if self.rect().contains(ev.position().toPoint()):
                self.toggle()
            ev.accept()
            return
        super().mouseReleaseEvent(ev)

    def keyPressEvent(self, ev):                 # noqa: N802
        if ev.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.toggle()
            ev.accept()
            return
        super().keyPressEvent(ev)

    # ---- 绘制 ----
    def paintEvent(self, ev):                    # noqa: N802
        del ev
        tok = _theme.modules().COLORS
        light = _theme.current() == _theme.LIGHT
        track_bg = QColor(tok.get("bg-sunken", "#eceef3"))
        border = QColor(tok.get("line", "#e3e6ec"))
        brand = QColor(tok.get("brand-pressed" if self._pressed else "brand", "#4553d6"))
        active_fg = QColor("#ffffff")
        idle_fg = QColor(tok.get("fg-2", "#4f5869"))

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.setPen(QPen(border, 1.0))
        p.setBrush(track_bg)
        p.drawRoundedRect(r, r.height() / 2.0, r.height() / 2.0)

        # 滑块：左浅右深；拖动中随属性动画移动
        knob = QRectF(self._knob, 3.0, _KNOB_W, _KNOB_H)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(brand)
        p.drawRoundedRect(knob, _KNOB_H / 2.0, _KNOB_H / 2.0)

        f = QFont(self.font())
        f.setPixelSize(13)
        p.setFont(f)
        # 左槽 ☀，右槽 🌙；当前主题一侧的图标落在滑块上（白色）
        center_l = QRectF(_KNOB_L, 3.0, _KNOB_W, _KNOB_H)
        center_r = QRectF(_KNOB_R, 3.0, _KNOB_W, _KNOB_H)
        p.setPen(active_fg if light else idle_fg)
        p.drawText(center_l, Qt.AlignmentFlag.AlignCenter, "\u2600")
        p.setPen(idle_fg if light else active_fg)
        p.drawText(center_r, Qt.AlignmentFlag.AlignCenter, "\U0001f319")

        if self.hasFocus():
            p.setPen(QPen(QColor(tok.get("line-focus", "#4553d6")), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(1.5, 1.5, self.width() - 3.0, self.height() - 3.0),
                              (self.height() - 3.0) / 2.0, (self.height() - 3.0) / 2.0)
        p.end()
