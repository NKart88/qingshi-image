# -*- coding: utf-8 -*-
"""
编辑界面 + 「看图 / 编辑」同窗（第 2 阶段 W6）。

- ``EditorCanvas``  画布：显示 ``editor.Editor.preview()``，滚轮缩放、空格/中键平移，
                     并承载裁剪 / 画笔 / 马赛克 / 模糊 / 文字 / 形状的交互
- ``EditorPage``    左工具栏 + 画布 + 右属性面板 + 底部（撤销/重做/对比原图/保存）
- ``MediaWindow``   同一个窗口两种模式：右上角分段控件「看图 | 编辑」（设计 D1）。
                     切回看图保留视口（缩放/滚动/当前页），切回编辑保留撤销栈。

算法全部在 ``editor.py``（纯逻辑、可单测），本文件只做 Qt 交互与线程化保存；
大图导出走 ``SaveWorker`` 线程，UI 不卡死，可取消。
"""
from __future__ import annotations

import os
import sys
import traceback
from typing import Optional

from PySide6.QtCore import (QEasingCurve, QEvent, QPoint, QPointF, QRectF,
                            QSettings, QSize, Qt, QThread, QTimer,
                            QPropertyAnimation, Signal)
from PySide6.QtGui import (QColor, QCursor, QFont, QIcon, QImage, QIntValidator,
                           QKeySequence, QMouseEvent, QPainter, QPaintEvent,
                           QPainterPath, QPalette, QPen, QPixmap, QShortcut,
                           QWheelEvent)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox,
                               QColorDialog,
                               QComboBox, QDoubleSpinBox, QFileDialog,
                               QFontComboBox, QFormLayout, QFrame,
                               QGraphicsDropShadowEffect,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QMenu, QListWidget, QListWidgetItem,
                               QMessageBox, QProgressDialog, QPushButton,
                               QSizePolicy, QSlider, QSpinBox,
                               QStackedWidget, QToolTip, QVBoxLayout, QWidget)

import editor as ed_mod
from viewer import ImageViewer, recycle_path

__all__ = ["EditorCanvas", "EditorPage", "MediaWindow", "TOOLS"]


def _tm_register(cb):
    """延迟取 theme_manager 注册主题回调（避免模块级循环 import）。"""
    from design import theme_manager as _tm
    return _tm.register(cb)


def _tok(name: str, default: str = "#000000") -> str:
    """W199：当前主题令牌色（面板内嵌小图标/自绘控件取色，不写字面量）。"""
    try:
        from design import theme_manager
        return str(theme_manager.modules().COLORS.get(name, default))
    except Exception:  # noqa: BLE001 — 设计系统缺席时仍能起界面
        return default


def _stroke_icon(kind: str, size: int = 18, color: str | None = None) -> QIcon:
    """W197/W199：编辑页工具列 / 底栏小图标（QPainter 线稿，18 网格）。

    设计稿没有现成图标资源，全部用 1.6px 圆头线稿画在透明底上，
    颜色默认 @fg-2、随主题重画（EditorPage.restyle）。
    """
    col = color or _tok("fg-2", "#5a6270")
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        k = size / 18.0
        pen = QPen(QColor(col), max(1.0, 1.6 * k))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        def ln(x1, y1, x2, y2):
            p.drawLine(QPointF(x1 * k, y1 * k), QPointF(x2 * k, y2 * k))

        def rc(x, y, w, h):
            p.drawRect(QRectF(x * k, y * k, w * k, h * k))

        if kind == "crop":
            ln(5, 1, 5, 14); ln(5, 14, 17, 14)
            ln(1, 5, 14, 5); ln(14, 5, 14, 17)
        elif kind == "rotate":
            p.drawArc(QRectF(3 * k, 3 * k, 12 * k, 12 * k), 40 * 16, 280 * 16)
            ln(13.4, 4.2, 15.4, 6.4); ln(15.4, 6.4, 12.6, 7.2)
        elif kind == "adjust":
            for y, cx in ((4.5, 6.5), (9, 11.5), (13.5, 7.5)):
                ln(2, y, 16, y)
                p.setBrush(QColor(col))
                p.drawEllipse(QPointF(cx * k, y * k), 1.7 * k, 1.7 * k)
                p.setBrush(Qt.BrushStyle.NoBrush)
        elif kind == "brush":
            ln(4.5, 13.5, 12.5, 5.5); ln(11, 4, 14, 7)
            ln(3, 15, 6, 12)
        elif kind == "mosaic":
            rc(2, 2, 5, 5); rc(10, 2, 5, 5)
            rc(2, 10, 5, 5); rc(10, 10, 5, 5)
        elif kind == "blur":
            p.drawEllipse(QPointF(9 * k, 9 * k), 2.2 * k, 2.2 * k)
            p.drawEllipse(QPointF(9 * k, 9 * k), 4.6 * k, 4.6 * k)
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(9 * k, 9 * k), 0.9 * k, 0.9 * k)
            p.setBrush(Qt.BrushStyle.NoBrush)
        elif kind == "text":
            f = QFont("Segoe UI")
            f.setPixelSize(int(round(size * 0.72)))
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(0, 0, size, size),
                       Qt.AlignmentFlag.AlignCenter, "T")
        elif kind == "shape":
            rc(3, 3, 12, 12)
        elif kind == "undo":
            p.drawArc(QRectF(3.5 * k, 4.5 * k, 11 * k, 10 * k), 30 * 16, 220 * 16)
            ln(4.6, 9.9, 4.6, 6.2); ln(4.6, 9.9, 8.2, 9.9)
        elif kind == "redo":
            p.drawArc(QRectF(3.5 * k, 4.5 * k, 11 * k, 10 * k), -70 * 16, 220 * 16)
            ln(13.4, 9.9, 13.4, 6.2); ln(13.4, 9.9, 9.8, 9.9)
        elif kind == "fliph":
            ln(9, 2, 9, 16)
            p.drawPolygon([QPointF(7 * k, 4 * k), QPointF(7 * k, 14 * k),
                           QPointF(2 * k, 9 * k)])
            p.drawPolygon([QPointF(11 * k, 4 * k), QPointF(11 * k, 14 * k),
                           QPointF(16 * k, 9 * k)])
        elif kind == "flipv":
            ln(2, 9, 16, 9)
            p.drawPolygon([QPointF(4 * k, 7 * k), QPointF(14 * k, 7 * k),
                           QPointF(9 * k, 2 * k)])
            p.drawPolygon([QPointF(4 * k, 11 * k), QPointF(14 * k, 11 * k),
                           QPointF(9 * k, 16 * k)])
        elif kind == "compare":
            rc(2, 4, 6, 10); ln(11, 4, 16, 4); ln(11, 9, 16, 9); ln(11, 14, 16, 14)
        elif kind == "chevron":
            ln(5, 7, 9, 11); ln(9, 11, 13, 7)
        elif kind == "check":
            ln(4, 9.5, 7.6, 13); ln(7.6, 13, 14.2, 5)
        elif kind == "batch":
            # W224：顶栏「批量」入口的文件夹线稿
            p.drawRoundedRect(QRectF(2 * k, 5 * k, 14 * k, 9.5 * k),
                              1.6 * k, 1.6 * k)
            ln(2.8, 5.0, 7.4, 5.0); ln(7.4, 5.0, 8.8, 3.4)
            ln(8.8, 3.4, 15.2, 3.4); ln(15.2, 3.4, 15.2, 5.0)
    finally:
        p.end()
    return QIcon(pm)

# 工具清单：(id, 中文名)
TOOLS = [
    ("crop", "裁剪"),
    ("rotate", "旋转翻转"),
    ("adjust", "调色"),
    ("brush", "画笔"),
    ("mosaic", "马赛克"),
    ("blur", "模糊涂抹"),
    ("text", "文字"),
    ("shape", "形状"),
]

CROP_RATIOS = [("自由", 0.0), ("1:1", 1.0), ("4:3", 4 / 3),
               ("3:4", 3 / 4), ("3:2", 3 / 2), ("2:3", 2 / 3),
               ("16:9", 16 / 9), ("9:16", 9 / 16)]
# W197：裁剪面板的预设分段（设计稿四段：自由 / 16:9 / 4:3 / 1:1）
CROP_SEG_RATIOS = [("自由", 0.0), ("16:9", 16 / 9),
                   ("4:3", 4 / 3), ("1:1", 1.0)]
# W242：横/竖成对比例（两列三行，同组互斥；点另一侧即切换横竖）
CROP_PAIR_RATIOS = [("4:3", 4 / 3), ("3:4", 3 / 4),
                    ("3:2", 3 / 2), ("2:3", 2 / 3),
                    ("16:9", 16 / 9), ("9:16", 9 / 16)]

ADJUST_KEYS = [
    ("brightness", "亮度"), ("contrast", "对比度"), ("saturation", "饱和度"),
    ("temperature", "色温"), ("tint", "色调"), ("highlights", "高光"),
    ("shadows", "阴影"), ("sharpness", "锐度"),
]

SHAPE_KINDS = [("rect", "矩形"), ("ellipse", "椭圆"),
               ("line", "直线"), ("arrow", "箭头")]


class ZeroSlider(QSlider):
    """双击归零的滑杆（QSlider 本身没有 doubleClicked 信号）。

    W157 调色面板骨架：滑杆本体单击（按下→抬起位移 <4px）在双击间隔之外发
    ``menuRequested``，由编辑页在滑杆原位弹小面板（快速预览 / 重置）；拖动照常
    调值不弹面板，双击归零也不弹（双击的前一拍会起定时器，双击事件负责掐掉它）。
    """

    doubleClicked = Signal()
    menuRequested = Signal(object)        # 滑杆自身（编辑页用它定位面板）

    def __init__(self, parent=None):
        super().__init__(parent)
        self._press_pos: Optional[QPointF] = None
        self._suppress_menu = False
        self._menu_timer = QTimer(self)
        self._menu_timer.setSingleShot(True)
        # 双击间隔之外才弹面板，给「双击归零」让路（双击间隔≈400ms + 60ms 余量）
        self._menu_timer.setInterval(QApplication.doubleClickInterval() + 60)
        self._menu_timer.timeout.connect(self._emit_menu)

    def _emit_menu(self) -> None:
        if not self._suppress_menu:
            self.menuRequested.emit(self)
        self._suppress_menu = False

    def mousePressEvent(self, ev) -> None:            # noqa: N802
        self._menu_timer.stop()
        self._suppress_menu = False
        if ev.button() == Qt.MouseButton.LeftButton:
            self._press_pos = QPointF(ev.position())
        super().mousePressEvent(ev)
        self.update()

    def mouseDoubleClickEvent(self, ev) -> None:      # noqa: N802
        self._menu_timer.stop()
        self._suppress_menu = True    # 后一拍 release 不再起弹面板定时器
        self.setValue(0)
        self.doubleClicked.emit()
        ev.accept()

    def mouseReleaseEvent(self, ev) -> None:          # noqa: N802
        super().mouseReleaseEvent(ev)
        if (ev.button() == Qt.MouseButton.LeftButton
                and self._press_pos is not None
                and (QPointF(ev.position()) - self._press_pos).manhattanLength() < 4
                and not self._suppress_menu):
            self._menu_timer.start()
        self._press_pos = None
        self.update()

    def enterEvent(self, ev) -> None:                 # noqa: N802
        super().enterEvent(ev)
        self.update()

    def leaveEvent(self, ev) -> None:                 # noqa: N802
        super().leaveEvent(ev)
        self.update()

    @staticmethod
    def _ui_colors() -> dict:
        """W174：取当前主题令牌（切主题后重绘自动跟随）。"""
        try:
            from design import theme_manager as _tm
            return _tm.modules().COLORS or {}
        except Exception:                           # noqa: BLE001
            return {}

    def paintEvent(self, ev) -> None:                 # noqa: N802
        """W174 §B.4：-100~100 双极滑杆——从中心（值 0）向手柄填充品牌色。

        槽 4px 圆角 2px（底 @line）；手柄 16px 实心圆（hover/pressed 放大到
        18px）；禁用时全部走 fg-disabled。只重绘，不改 QSlider 的取值/信号。
        """
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            col = self._ui_colors()
            w = max(1, self.width())
            h = max(1, self.height())
            cy = h / 2.0
            span = self.maximum() - self.minimum()
            hot = self.underMouse() or self.isSliderDown()
            r_h = 9.0 if hot else 8.0
            x0 = r_h
            x1 = max(x0 + 1.0, w - r_h)
            usable = x1 - x0

            def x_of(v: float) -> float:
                if span <= 0:
                    return x0
                return x0 + usable * (v - self.minimum()) / span

            groove = QColor(col.get("line") or "#2a3140")
            fill = QColor(col.get("brand") or "#4553d6")
            handle = QColor(col.get("brand") or "#4553d6")
            if self.isSliderDown():
                handle = QColor(col.get("brand-pressed")
                                or col.get("brand") or "#4553d6")
            elif hot:
                handle = QColor(col.get("brand-hover")
                                or col.get("brand") or "#4553d6")
            if not self.isEnabled():
                groove = QColor(col.get("fg-disabled") or "#6b7488")
                fill = groove
                handle = groove
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(groove)
            p.drawRoundedRect(QRectF(x0, cy - 2.0, usable, 4.0), 2.0, 2.0)
            hv = self.value()
            xh = x_of(hv)
            xz = x_of(0)
            if span > 0 and hv != 0:
                left = min(xz, xh)
                p.setBrush(fill)
                p.drawRoundedRect(
                    QRectF(left, cy - 2.0, abs(xh - xz), 4.0), 2.0, 2.0)
            p.setBrush(handle)
            p.drawEllipse(QPointF(xh, cy), r_h, r_h)
        finally:
            p.end()


def _qimage_to_pixmap(arr) -> QPixmap:
    """HWC uint8 ndarray → QPixmap（copy，避免悬垂内存）。"""
    import numpy as np
    a = np.ascontiguousarray(arr)
    h, w = a.shape[:2]
    if a.ndim == 2:
        a = np.repeat(a[:, :, None], 3, axis=2)
    if a.shape[2] == 4:
        fmt = QImage.Format.Format_RGBA8888
    else:
        fmt = QImage.Format.Format_RGB888
    qimg = QImage(a.data, w, h, a.strides[0], fmt).copy()
    return QPixmap.fromImage(qimg)


class _InlineTextEdit(QLineEdit):
    """W238：画布就地文字输入框（回车确认 / Esc 取消 / 失焦提交）。"""

    commitRequested = Signal()
    cancelRequested = Signal()

    def keyPressEvent(self, ev) -> None:            # noqa: N802
        if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.commitRequested.emit()
            ev.accept()
            return
        if ev.key() == Qt.Key.Key_Escape:
            self.cancelRequested.emit()
            ev.accept()
            return
        super().keyPressEvent(ev)

    def focusOutEvent(self, ev) -> None:            # noqa: N802
        super().focusOutEvent(ev)
        # 提交由画布侧判重（关闭时 _inline 已置 None，不会二次提交）
        self.commitRequested.emit()


class EditorCanvas(QWidget):
    """编辑画布：显示预览 + 各工具的鼠标交互。"""

    edited = Signal(str)        # 一步操作已完成（参数是中文提示）
    inPlaceEdited = Signal()    # W238：就地改写已有文字（同样计入未保存）
    status = Signal(str)        # 状态栏文字
    cropChanged = Signal()      # W197：裁剪选区变化（面板宽/高输入与主按钮联动）

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ed: Optional[ed_mod.Editor] = None
        self.mode = "crop"
        self.scale = 1.0
        self.offset = QPointF(0, 0)
        self._pm: Optional[QPixmap] = None
        self._orig_pm: Optional[QPixmap] = None   # 对比原图（代理，避免解全图）
        self._img = QSize(0, 0)
        self.compare = False

        # 交互状态
        self._space = False
        self._panning = False
        self._pan_last = QPoint()
        self._drag_kind: Optional[str] = None     # crop / handle / stroke / shape / text
        self._handle: Optional[str] = None
        self._crop: Optional[QRectF] = None       # 图像坐标
        self._crop_ratio = 0.0                    # 0 = 自由
        self._stroke: list[tuple[float, float]] = []
        self._shape_a: Optional[QPointF] = None
        self._shape_b: Optional[QPointF] = None
        self._text_pos: Optional[QPointF] = None  # 悬停/待放置（图像坐标）
        self._text_moving = False
        self._inline = None             # W238：就地输入框（_InlineTextEdit）
        self._inline_op = None          # 正在改写的已有 text op（None=新建）
        self._inline_img: Optional[QPointF] = None
        self._pending_adjust: dict = {}           # 滑杆拖动中的实时预览（未入栈）
        self._hover_img: Optional[QPointF] = None

        # 工具参数（属性面板写、画布读）
        self.p = {
            "brush_size": 24, "hardness": 60, "opacity": 100,
            "color": "#FF3B30", "erase": False,
            "mosaic_size": 16, "blur_size": 32,
            "text": "", "font": "", "text_size": 48,
            "text_color": "#FFFFFF", "text_bold": False,
            "text_stroke": 0, "text_stroke_color": "#000000",
            "text_align": "left",
            "shape_kind": "rect", "shape_width": 4,
            "shape_color": "#FF3B30", "shape_fill": False,
            "shape_fill_color": "#FF3B3066",
        }

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(320, 240)

    # ---------------- 数据 ----------------
    def set_editor(self, ed: Optional[ed_mod.Editor]) -> None:
        self._close_inline()
        self.ed = ed
        self._crop = None
        self._orig_pm = None
        self.refresh(fit=True)
        self.cropChanged.emit()

    def refresh(self, *, fit: bool = False) -> None:
        if self.ed is None:
            self._pm = None
            self._img = QSize(0, 0)
            self.update()
            return
        if self.compare:
            if self._orig_pm is None:
                # 对比原图也走代理：30000×20000 的原图不能直接解成 QPixmap
                self._orig_pm = _qimage_to_pixmap(
                    ed_mod.to_ndarray(ed_mod.make_proxy(self.ed.full)[0]))
            self._pm = self._orig_pm
        else:
            arr = self.ed.preview()
            if self._pending_adjust:
                from PIL import Image
                base = Image.fromarray(arr)
                out = ed_mod.apply_op(
                    base, __import__("undo").Op("adjust", dict(self._pending_adjust)))
                arr = ed_mod.to_ndarray(out)
            self._pm = _qimage_to_pixmap(arr)
        self._img = QSize(self._pm.width(), self._pm.height())
        if fit:
            self.fit()
        self.update()

    # ---------------- 坐标 ----------------
    def to_image(self, pos: QPointF) -> QPointF:
        return QPointF((pos.x() - self.offset.x()) / self.scale,
                       (pos.y() - self.offset.y()) / self.scale)

    def to_widget(self, p: QPointF) -> QPointF:
        return QPointF(p.x() * self.scale + self.offset.x(),
                       p.y() * self.scale + self.offset.y())

    def fit(self) -> None:
        if self._img.width() <= 0:
            return
        sw = self.width() / self._img.width()
        sh = self.height() / self._img.height()
        self.scale = max(0.02, min(sw, sh))
        self._center()

    def _center(self) -> None:
        w = self._img.width() * self.scale
        h = self._img.height() * self.scale
        self.offset = QPointF((self.width() - w) / 2, (self.height() - h) / 2)

    def zoom_at(self, factor: float, pos: QPointF) -> None:
        if self._img.width() <= 0:
            return
        old = self.scale
        self.scale = max(0.02, min(32.0, self.scale * factor))
        k = self.scale / old
        self.offset = pos - (pos - self.offset) * k
        self.update()

    def image_size(self) -> QSize:
        """当前显示尺寸（含显示层旋转时的交换，这里只给原始预览尺寸）。"""
        return QSize(self._img)

    # ---------------- 事件 ----------------
    def wheelEvent(self, ev: QWheelEvent) -> None:      # noqa: N802
        if self._img.width() <= 0:
            return
        f = 1.25 if ev.angleDelta().y() > 0 else 1 / 1.25
        self.zoom_at(f, ev.position())

    def showEvent(self, ev) -> None:                    # noqa: N802
        super().showEvent(ev)
        # 首次显示时按窗口尺寸适配（打开时控件可能还是 0×0）
        if self._pm is not None and not getattr(self, "_fitted_once", False):
            self._fitted_once = True
            self.fit()

    def mouseDoubleClickEvent(self, ev: QMouseEvent) -> None:   # noqa: N802
        if self.mode == "text" and self.ed is not None:
            img = self.to_image(ev.position())
            op = self._last_text_op()
            self._drag_kind = None
            self._text_moving = False
            self._text_pos = None
            if op is not None and self._text_hit(img):
                # W238：双击已放置文字 → 就地再编辑最后一条 text op
                self.begin_text_edit(img, op)
            else:
                self.begin_text_edit(img)
            ev.accept()
            return
        self.fit()
        self.status.emit("已适应窗口（双击）")

    def keyPressEvent(self, ev) -> None:                # noqa: N802
        if ev.key() == Qt.Key.Key_Space and not ev.isAutoRepeat():
            self._space = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            ev.accept()
            return
        mods = ev.modifiers()
        if (ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and not (mods & (Qt.KeyboardModifier.ControlModifier
                                 | Qt.KeyboardModifier.ShiftModifier
                                 | Qt.KeyboardModifier.AltModifier))):
            if self.mode == "crop":
                self.apply_crop()
                ev.accept()
                return
        if (ev.key() == Qt.Key.Key_Escape
                and not (mods & (Qt.KeyboardModifier.ControlModifier
                                 | Qt.KeyboardModifier.ShiftModifier
                                 | Qt.KeyboardModifier.AltModifier))):
            # W224：Esc 第一段只取消选区/操作；无可取消内容时冒泡给 MediaWindow
            # （第二段退态 / 未保存守卫）。
            if self.cancel_selection():
                ev.accept()
                return
            ev.ignore()
            return
        super().keyPressEvent(ev)

    def cancel_selection(self) -> bool:
        """W224：取消画面上的选区/半成品操作（有则返回 True）。"""
        if self._inline is not None:
            self._cancel_inline()
            return True
        if self._crop is None and not self._stroke and self._shape_a is None:
            return False
        self._crop = None
        self._stroke = []
        self._shape_a = None
        self.update()
        self.cropChanged.emit()
        self.status.emit("已取消当前选区")
        return True

    def keyReleaseEvent(self, ev) -> None:              # noqa: N802
        if ev.key() == Qt.Key.Key_Space and not ev.isAutoRepeat():
            self._space = False
            self._panning = False
            self.unsetCursor()
            ev.accept()
            return
        super().keyReleaseEvent(ev)

    def mousePressEvent(self, ev: QMouseEvent) -> None:  # noqa: N802
        if self._img.width() <= 0 or self.ed is None:
            return
        if ev.button() == Qt.MouseButton.MiddleButton or self._space:
            self._panning = True
            self._pan_last = ev.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            ev.accept()
            return
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        if self._inline is not None:
            # W238：已有输入框时先提交当前文字，再响应本次点击
            self._commit_inline()
        img = self.to_image(ev.position())
        if self.mode == "crop":
            h = self._hit_handle(ev.position())
            if h:
                self._drag_kind, self._handle = "handle", h
            else:
                self._drag_kind = "crop"
                self._crop = QRectF(img, img)
                self.cropChanged.emit()
            self.update()
        elif self.mode in ("brush", "mosaic", "blur"):
            self._drag_kind = "stroke"
            self._stroke = [(img.x(), img.y())]
            self.update()
        elif self.mode == "shape":
            self._drag_kind = "shape"
            self._shape_a = img
            self._shape_b = img
            self.update()
        elif self.mode == "text":
            if self._text_hit(img):
                self._drag_kind = "text"
                self._text_moving = True
                self._text_pos = img
            else:
                # W238：选文字工具后直接点画布 → 就地出现输入框
                self.begin_text_edit(img)

    def mouseMoveEvent(self, ev: QMouseEvent) -> None:  # noqa: N802
        if self._img.width() <= 0:
            return
        pos = ev.position()
        img = self.to_image(pos)
        self._hover_img = img
        if self._panning:
            d = pos.toPoint() - self._pan_last
            self._pan_last = pos.toPoint()
            self.offset += QPointF(d)
            self.update()
            return
        if self._drag_kind == "crop":
            self._crop = QRectF(self._crop.topLeft(), img).normalized()
            self._apply_ratio()
            self.cropChanged.emit()
            self.update()
        elif self._drag_kind == "handle":
            self._drag_handle(img)
            self.update()
        elif self._drag_kind == "stroke":
            self._stroke.append((img.x(), img.y()))
            self.update()
        elif self._drag_kind == "shape":
            self._shape_b = img
            self.update()
        elif self._drag_kind == "text" and self._text_moving:
            # 拖动已放置的文字：直接改最后一条 text 参数（仍是同一步撤销）
            op = self._last_text_op()
            if op is not None and self._text_pos is not None:
                dx, dy = img.x() - self._text_pos.x(), img.y() - self._text_pos.y()
                op.params["x"] = float(op.params.get("x", 0)) + dx
                op.params["y"] = float(op.params.get("y", 0)) + dy
                self._text_pos = img
                self.refresh()
        elif self.mode in ("brush", "mosaic", "blur"):
            self.update()          # 光标圆环跟随
        elif self.mode == "text":
            self.update()

    def mouseReleaseEvent(self, ev: QMouseEvent) -> None:   # noqa: N802
        if self._panning and ev.button() in (Qt.MouseButton.LeftButton,
                                             Qt.MouseButton.MiddleButton):
            self._panning = False
            self.unsetCursor() if not self._space else None
            return
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        kind, self._drag_kind = self._drag_kind, None
        if kind == "stroke" and self.ed is not None:
            pts = self._simplify(self._stroke)
            self._stroke = []
            if pts:
                self._commit_stroke(pts)
        elif kind == "shape" and self.ed is not None:
            a, b = self._shape_a, self._shape_b
            self._shape_a = self._shape_b = None
            if a is not None and b is not None and (a - b).manhattanLength() > 3:
                self._commit_shape(a, b)
            else:
                self.update()
        elif kind == "text":
            self._text_moving = False
            self._text_pos = None
        else:
            self.update()

    def paintEvent(self, ev: QPaintEvent) -> None:      # noqa: N802
        p = QPainter(self)
        # W110④：编辑画布底/空态字随主题（原 24,24,26 / 150,150,150 字面量）
        from design import theme_manager as _tm
        _colors = _tm.modules().COLORS
        p.fillRect(self.rect(), QColor(_colors.get("canvas", "#18181a")))
        if self._pm is None:
            p.setPen(QColor(_colors.get("fg-2", "#969696")))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "没有打开的图像")
            p.end()
            return
        smooth = self.scale < 1.0
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, smooth)
        target = QRectF(self.offset.x(), self.offset.y(),
                        self._img.width() * self.scale,
                        self._img.height() * self.scale)
        p.drawPixmap(target, self._pm,
                     QRectF(0, 0, self._pm.width(), self._pm.height()))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self.mode == "crop" and self._crop is not None:
            self._paint_crop(p)
        if self.mode in ("brush", "mosaic", "blur") and self._hover_img is not None:
            r = {"brush": self.p["brush_size"], "mosaic": self.p["mosaic_size"],
                 "blur": self.p["blur_size"]}[self.mode] / 2.0 * self.scale
            c = self.to_widget(self._hover_img)
            pen = QPen(QColor(255, 255, 255, 200), 1)
            pen.setColor(QColor(0, 0, 0, 180))
            p.setPen(pen)
            p.drawEllipse(c, r, r)
        if self._drag_kind == "stroke" and len(self._stroke) > 1:
            pen = QPen(QColor(self.p["color"]), max(1.0, self.p["brush_size"]
                                                    * self.scale * 0.4))
            pen.setColor(QColor(255, 255, 255, 90))
            p.setPen(pen)
            pts = [self.to_widget(QPointF(x, y)) for x, y in self._stroke]
            for i in range(1, len(pts)):
                p.drawLine(pts[i - 1], pts[i])
        if self._drag_kind == "shape" and self._shape_a and self._shape_b:
            self._paint_shape_preview(p)
        if self.mode == "text" and self._hover_img is not None \
                and self._drag_kind is None:
            self._paint_text_ghost(p)
        p.end()

    # ---------------- 绘制辅助 ----------------
    def _paint_crop(self, p: QPainter) -> None:
        r = QRectF(self.to_widget(self._crop.topLeft()),
                   self.to_widget(self._crop.bottomRight())).normalized()
        dim = QColor(0, 0, 0, 120)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(dim)
        p.drawRect(QRectF(0, 0, self.width(), r.top()))
        p.drawRect(QRectF(0, r.bottom(), self.width(),
                          self.height() - r.bottom()))
        p.drawRect(QRectF(0, r.top(), r.left(), r.height()))
        p.drawRect(QRectF(r.right(), r.top(), self.width() - r.right(),
                          r.height()))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255), 1))
        p.drawRect(r)
        # 三分线
        p.setPen(QPen(QColor(255, 255, 255, 110), 1, Qt.PenStyle.DashLine))
        for i in (1, 2):
            x = r.left() + r.width() * i / 3
            y = r.top() + r.height() * i / 3
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        # 8 个手柄
        p.setPen(QPen(QColor(0, 0, 0), 1))
        p.setBrush(QColor(255, 255, 255))
        for hx, hy in self._handle_points(r):
            p.drawRect(QRectF(hx - 4, hy - 4, 8, 8))

    def _handle_points(self, r: QRectF) -> list[tuple[float, float]]:
        return [(r.left(), r.top()), (r.center().x(), r.top()),
                (r.right(), r.top()), (r.left(), r.center().y()),
                (r.right(), r.center().y()), (r.left(), r.bottom()),
                (r.center().x(), r.bottom()), (r.right(), r.bottom())]

    def _hit_handle(self, pos: QPointF) -> Optional[str]:
        if self._crop is None:
            return None
        r = QRectF(self.to_widget(self._crop.topLeft()),
                   self.to_widget(self._crop.bottomRight())).normalized()
        names = ["tl", "tc", "tr", "ml", "mr", "bl", "bc", "br"]
        for name, (hx, hy) in zip(names, self._handle_points(r)):
            if abs(pos.x() - hx) <= 7 and abs(pos.y() - hy) <= 7:
                return name
        if r.contains(pos):
            return "move"
        return None

    def _drag_handle(self, img: QPointF) -> None:
        if self._crop is None or self._handle is None:
            return
        r = QRectF(self._crop).normalized()
        x0, y0, x1, y1 = r.left(), r.top(), r.right(), r.bottom()
        x, y = img.x(), img.y()
        h = self._handle
        if h in ("tl", "ml", "bl"):
            x0 = x
        if h in ("tr", "mr", "br"):
            x1 = x
        if h in ("tl", "tc", "tr"):
            y0 = y
        if h in ("bl", "bc", "br"):
            y1 = y
        if h == "move":
            dx, dy = x - r.center().x(), y - r.center().y()
            x0, x1 = x0 + dx, x1 + dx
            y0, y1 = y0 + dy, y1 + dy
        self._crop = QRectF(QPointF(x0, y0), QPointF(x1, y1)).normalized()
        self._apply_ratio()
        self._crop = QRectF(
            QPointF(max(0, self._crop.left()), max(0, self._crop.top())),
            QPointF(min(self._img.width(), self._crop.right()),
                    min(self._img.height(), self._crop.bottom())))
        self.cropChanged.emit()

    def _apply_ratio(self) -> None:
        if self._crop is None or self._crop_ratio <= 0:
            return
        r = QRectF(self._crop).normalized()
        w, h = r.width(), r.height()
        if w <= 0 or h <= 0:
            return
        # 以长边为准把另一边拉到目标比例
        if w / h > self._crop_ratio:
            h = w / self._crop_ratio
        else:
            w = h * self._crop_ratio
        cx, cy = r.center().x(), r.center().y()
        self._crop = QRectF(cx - w / 2, cy - h / 2, w, h)

    def set_crop_ratio(self, ratio: float) -> None:
        self._crop_ratio = float(ratio)
        self._apply_ratio()
        self.update()
        self.cropChanged.emit()

    def set_crop_rect_size(self, w: int, h: int) -> None:
        """W197：面板宽/高胶囊 → 直接把选区改成给定尺寸（钳在图像内，居中锚定）。

        没有选区时从图像中心起一个 w×h 的框；已存在选区时保持其中心。
        与拖手柄一样只改 ``_crop``，入栈仍走「应用裁剪」。
        """
        if self.ed is None or self._img.width() <= 0:
            return
        iw, ih = self._img.width(), self._img.height()
        try:
            w = max(2, min(iw, int(round(float(w)))))
            h = max(2, min(ih, int(round(float(h)))))
        except (TypeError, ValueError):
            return
        if self._crop is None:
            cx, cy = iw / 2.0, ih / 2.0
        else:
            c = QRectF(self._crop).normalized().center()
            cx, cy = c.x(), c.y()
        x0 = min(max(0.0, cx - w / 2.0), iw - w)
        y0 = min(max(0.0, cy - h / 2.0), ih - h)
        self._crop = QRectF(float(x0), float(y0), float(w), float(h))
        self.update()
        self.cropChanged.emit()

    def _paint_shape_preview(self, p: QPainter) -> None:
        a = self.to_widget(self._shape_a)
        b = self.to_widget(self._shape_b)
        color = QColor(self.p["shape_color"])
        pen = QPen(color, max(1.0, self.p["shape_width"]))
        p.setPen(pen)
        fill = QColor(self.p["shape_fill_color"]) if self.p["shape_fill"] else None
        if fill:
            p.setBrush(fill)
        rect = QRectF(a, b).normalized()
        kind = self.p["shape_kind"]
        if kind == "rect":
            p.drawRect(rect)
        elif kind == "ellipse":
            p.drawEllipse(rect)
        else:
            p.drawLine(a, b)
            if kind == "arrow":
                import math
                ang = math.atan2(b.y() - a.y(), b.x() - a.x())
                head = max(8.0, self.p["shape_width"] * 4.0)
                for sign in (+1, -1):
                    aa = ang + sign * math.radians(24)
                    p.drawLine(b, QPointF(b.x() - head * math.cos(aa),
                                          b.y() - head * math.sin(aa)))
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_text_ghost(self, p: QPainter) -> None:
        # W238：不再用右栏预填文字；悬停只给一个「点击输入文字」提示。
        if self._inline is not None:
            return
        w = self.to_widget(self._hover_img)
        align = {"left": Qt.AlignmentFlag.AlignLeft,
                 "center": Qt.AlignmentFlag.AlignHCenter,
                 "right": Qt.AlignmentFlag.AlignRight}[self.p["text_align"]]
        p.setPen(QColor(255, 255, 255, 200))
        p.drawText(QRectF(w.x(), w.y() - 30, 600, 24),
                   Qt.AlignmentFlag.AlignTop | align, "点击输入文字")

    # ---------------- 提交操作 ----------------
    def _simplify(self, pts, min_dist: float = 2.0):
        if not pts:
            return []
        out = [pts[0]]
        for q in pts[1:]:
            if abs(q[0] - out[-1][0]) + abs(q[1] - out[-1][1]) >= min_dist:
                out.append(q)
        if len(out) == 1:
            out.append(pts[-1])
        return out

    def _commit_stroke(self, pts) -> None:
        kind = self.mode
        if kind == "brush":
            params = dict(points=[(round(x, 1), round(y, 1)) for x, y in pts],
                          size=int(self.p["brush_size"]),
                          hardness=int(self.p["hardness"]) / 100.0,
                          opacity=int(self.p["opacity"]) / 100.0,
                          color=self.p["color"], erase=bool(self.p["erase"]))
            label = "橡皮擦" if self.p["erase"] else "画笔"
        elif kind == "mosaic":
            params = dict(points=[(round(x, 1), round(y, 1)) for x, y in pts],
                          size=int(self.p["mosaic_size"]))
            label = "马赛克"
        else:
            params = dict(points=[(round(x, 1), round(y, 1)) for x, y in pts],
                          size=int(self.p["blur_size"]))
            label = "模糊涂抹"
            # W237：工具 id 是 blur，editor._OPS 注册键是 blur_brush；
            # 原来直接把 kind=blur 传 apply() 会抛「未知的编辑操作：blur」。
            kind = "blur_brush"
        self._apply(kind, label, **params)

    def _commit_shape(self, a: QPointF, b: QPointF) -> None:
        params = dict(x0=round(a.x(), 1), y0=round(a.y(), 1),
                      x1=round(b.x(), 1), y1=round(b.y(), 1),
                      kind=self.p["shape_kind"],
                      width=int(self.p["shape_width"]),
                      color=self.p["shape_color"])
        if self.p["shape_fill"]:
            params["fill"] = self.p["shape_fill_color"]
        name = dict(SHAPE_KINDS).get(self.p["shape_kind"], "形状")
        self._apply("shape", f"形状:{name}", **params)

    def _place_text(self, img: QPointF) -> None:
        """W238：保留旧入口名；点击画布改为就地输入（不再依赖右栏预填）。"""
        self.begin_text_edit(img)

    def _text_params(self, text: str, img: QPointF) -> dict:
        anchor = {"left": "lt", "center": "mt", "right": "rt"}[
            self.p["text_align"]]
        return dict(text=text, x=round(img.x(), 1),
                    y=round(img.y(), 1), size=int(self.p["text_size"]),
                    font=self.p["text_font"] if "text_font" in self.p
                    else self.p.get("font", ""),
                    color=self.p["text_color"], bold=bool(self.p["text_bold"]),
                    anchor=anchor, align=self.p["text_align"],
                    stroke_width=int(self.p["text_stroke"]),
                    stroke_color=self.p["text_stroke_color"])

    def begin_text_edit(self, img: QPointF, op=None) -> None:
        """W238：在画布上就地弹出输入框；op 为 None 表示新建，否则再编辑
        已放置的文字（当前只支持最后一条 text op）。"""
        if self.ed is None:
            return
        if self._inline is not None:
            self._commit_inline()
        pos = img
        if op is not None:
            pos = QPointF(float(op.params.get("x", img.x())),
                          float(op.params.get("y", img.y())))
        if op is not None:
            size = int(op.params.get("size", self.p["text_size"]))
            font = str(op.params.get("font", self.p.get("font", "")))
            color = str(op.params.get("color", self.p["text_color"]))
            bold = bool(op.params.get("bold", self.p["text_bold"]))
            align = str(op.params.get("align", self.p["text_align"]))
            text = str(op.params.get("text", ""))
        else:
            size = int(self.p["text_size"])
            font = str(self.p.get("font", ""))
            color = str(self.p["text_color"])
            bold = bool(self.p["text_bold"])
            align = str(self.p["text_align"])
            text = ""
        ed = _InlineTextEdit(self)
        ed.setObjectName("inlineTextEdit")
        f = QFont(font or "Sans Serif")
        f.setPixelSize(max(10, int(round(size * self.scale))))
        f.setBold(bold)
        ed.setFont(f)
        ed.setText(text)
        ed.setStyleSheet(
            "QLineEdit#inlineTextEdit{background:rgba(15,18,24,185);"
            "color:%s;border:1px dashed #8fa4ff;border-radius:4px;"
            "padding:1px 4px;}"
            "QLineEdit#inlineTextEdit:focus{border:1px solid #8fa4ff;}"
            % color)
        h = max(30, int(round(size * self.scale * 1.2)))
        w = max(180, min(420, int(round(
            len(text or "输入文字") * size * self.scale * 0.75)) + 48))
        w = min(w, max(180, self.width() - 8))
        wid = self.to_widget(pos)
        x = wid.x()
        if align == "center":
            x -= w / 2.0
        elif align == "right":
            x -= w
        x = max(4, min(int(round(x)), max(4, self.width() - w - 4)))
        y = max(4, min(int(round(wid.y() - 4)), max(4, self.height() - h - 4)))
        ed.setGeometry(x, y, w, h)
        ed.commitRequested.connect(self._commit_inline)
        ed.cancelRequested.connect(self._cancel_inline)
        self._inline = ed
        self._inline_op = op
        self._inline_img = pos
        ed.show()
        ed.raise_()
        ed.setFocus()
        ed.selectAll()
        self.update()

    def _commit_inline(self) -> None:
        ed = self._inline
        if ed is None:
            return
        text = ed.text().strip()
        op, img = self._inline_op, self._inline_img
        self._close_inline()
        if not text:
            self.status.emit("文字内容为空，已取消")
            return
        if op is not None and self.ed is not None \
                and any(o is op for o in self.ed.stack.ops):
            if str(op.params.get("text", "")) == text:
                self.status.emit("文字未修改")
                return
            # 就地改最后一条 text op 的参数（不新增图层/不动栈结构）
            op.params["text"] = text
            self.refresh()
            self.inPlaceEdited.emit()
            self.status.emit("已更新文字")
            return
        if self.ed is None or img is None:
            return
        self._apply("text", "文字", **self._text_params(text, img))

    def _cancel_inline(self) -> None:
        if self._inline is None:
            return
        self._close_inline()
        self.status.emit("已取消输入文字")

    def cancel_inline_text(self) -> bool:
        """W238：切工具等场景关闭就地文字输入框（取消，不落 op）。"""
        if self._inline is None:
            return False
        self._cancel_inline()
        return True

    def _close_inline(self) -> None:
        ed = self._inline
        self._inline = None
        self._inline_op = None
        self._inline_img = None
        if ed is not None:
            ed.setParent(None)
            ed.deleteLater()
        self.update()

    def _last_text_op(self):
        for op in reversed(self.ed.stack.ops):
            if op.kind == "text":
                return op
        return None

    def _text_hit(self, img: QPointF) -> bool:
        op = self._last_text_op()
        if op is None:
            return False
        x, y = float(op.params.get("x", 0)), float(op.params.get("y", 1e9))
        size = float(op.params.get("size", 32))
        text = str(op.params.get("text", ""))
        # 用粗略包围盒判定（够用，且不依赖字体度量）
        w = max(20.0, len(text) * size * 0.55)
        h = size * 1.3
        anchor = str(op.params.get("anchor", "lt"))
        x0 = x - (w / 2 if anchor[1] == "m" else (w if anchor[1] == "r" else 0))
        return QRectF(x0, y - 4, w, h).contains(img)

    def _apply(self, op_kind: str, label: str, **params) -> None:
        # 注意：形参不能叫 kind —— 形状操作的参数里有 kind=，会与位置参数撞名。
        try:
            got = self.ed.apply(op_kind, label, **params)
        except Exception as exc:                     # noqa: BLE001
            self.status.emit(f"操作失败：{exc}")
            return
        self.refresh()
        self.edited.emit(got or label)
        self.status.emit(f"已应用：{got or label}")

    def apply_crop(self) -> None:
        if self.ed is None or self._crop is None:
            self.status.emit("先用鼠标框选裁剪区域（回车应用）")
            return
        r = QRectF(self._crop).normalized()
        w, h = self._img.width(), self._img.height()
        left = max(0, min(w - 1, int(r.left())))
        top = max(0, min(h - 1, int(r.top())))
        right = max(left + 1, min(w, int(round(r.right()))))
        bottom = max(top + 1, min(h, int(round(r.bottom()))))
        if right - left < 2 or bottom - top < 2:
            self.status.emit("选区太小，无法裁剪")
            return
        self._crop = None
        self.cropChanged.emit()
        self._apply("crop", "裁剪", left=left, top=top, right=right, bottom=bottom)
        self.fit()

    # ---------------- 调色（滑杆实时预览，松手才入栈） ----------------
    def set_pending_adjust(self, params: dict) -> None:
        self._pending_adjust = {k: v for k, v in params.items() if v}
        self.refresh()

    def commit_adjust(self) -> None:
        if not self._pending_adjust:
            return
        params = dict(self._pending_adjust)
        self._pending_adjust = {}
        if any(params.values()):
            self._apply("adjust", "调色", **params)
        else:
            self.refresh()


class SaveWorker(QThread):
    """保存线程：全分辨率重放 + 落盘，可取消（渲染完、写盘前那次检查）。"""

    progressed = Signal(int, str)
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, ed, path: str, quality: int, parent=None):
        super().__init__(parent)
        self.ed = ed
        self.path = path
        self.quality = quality
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:                            # noqa: C901
        try:
            self.progressed.emit(10, "正在全分辨率重放…")
            if self._cancel:
                self.failed.emit("已取消")
                return
            img = self.ed.render()
            self.progressed.emit(55, "正在写盘…")
            if self._cancel:
                self.failed.emit("已取消")
                return
            ext = os.path.splitext(self.path)[1].lower()
            fmt = {"jpg": "JPEG", ".jpeg": "JPEG"}.get(
                ext.lstrip("."), None) or \
                Image_registry(ext)
            kw = {"quality": int(self.quality), "optimize": True}
            if fmt == "PNG":
                kw = {"optimize": True}
            if fmt == "JPEG" and img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGB")
            os.makedirs(os.path.dirname(os.path.abspath(self.path)) or ".",
                        exist_ok=True)
            img.save(self.path, format=fmt, **kw)
            self.progressed.emit(100, "完成")
            self.finished_ok.emit({
                "path": self.path, "size": os.path.getsize(self.path),
                "width": img.width, "height": img.height, "format": fmt})
        except Exception as exc:                       # noqa: BLE001
            self.failed.emit(f"{exc}\n{traceback.format_exc(limit=3)}")


def Image_registry(ext: str) -> str:
    from PIL import Image
    return Image.registered_extensions().get(ext, "PNG").upper()


class _RotatePage(QWidget):
    """W135：旋转 / 翻转页——字体 / 主题 / 尺寸变化时重排按钮列数。

    属性侧栏固定 250px，`_fit_btn_text` 必须按 polish 之后的生效字体量宽度，而
    生效字体只有在 widget 挂进父级并 polish 之后才准，所以这里在 show / resize /
    字体变化 / 主题变化时回调 `EditorPage._relayout_rotate`（列数不变时早退）。
    """

    def __init__(self, owner):
        super().__init__()
        self._owner = owner

    def showEvent(self, ev):        # noqa: N802 Qt 命名
        super().showEvent(ev)
        self._owner._relayout_rotate()

    def resizeEvent(self, ev):      # noqa: N802 Qt 命名
        super().resizeEvent(ev)
        self._owner._relayout_rotate()

    def changeEvent(self, ev):      # noqa: N802 Qt 命名
        super().changeEvent(ev)
        if ev.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._owner._relayout_rotate()


class EditorPage(QWidget):
    """编辑页：工具栏 + 画布 + 属性面板 + 底部操作条。"""

    requestSave = Signal(str, int)     # 另存为路径、质量（MediaWindow 接管）
    # W224：未保存状态变化（MediaWindow 顶栏 chip + 切态/切批量拦截用）
    dirtyChanged = Signal(bool)
    # W224：「✓ 完成」= 保存并退出编辑（MediaWindow 接管收尾流程）
    doneClicked = Signal()
    # W245：底栏「取消」= 退出编辑回看图（MediaWindow 接管未保存守卫）
    cancelClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ed: Optional[ed_mod.Editor] = None
        self._adj_preview = True     # W157 调色面板「快速预览」开关（默认开=现行为）
        self._ed_mark = 0            # W224：上次保存/载入时的历史步数（脏判断基准）
        self._dirty_last = False
        self._ed_inplace = False     # W238：就地改写已有文字（栈长度不变也算脏）
        self._after_save = None      # W224：保存成功后的续行动作（guard / 完成）
        self._save_quiet = False     # W224：guard 续行保存失败不弹模态框
        self._strip_host = None      # W224：编辑态胶片条宿主（同一实例移入常驻）
        self._build()

    # ---------------- UI ----------------
    def _build(self) -> None:
        """W199：编辑页 shell——白底图标工具列 / 白卡属性面板 / 分组底栏。"""
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 左：工具列（图标 18 + 文案，选中 brand-soft / brand-ink 600）
        self.tools = QListWidget()
        self.tools.setObjectName("toolList")
        self.tools.setFixedWidth(132)
        self.tools.setIconSize(QSize(18, 18))
        self.tools.setSpacing(2)
        self.tools.setFrameShape(QFrame.Shape.NoFrame)
        self.tools.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for tid, name in TOOLS:
            it = QListWidgetItem(_stroke_icon(tid, 18), name)
            it.setData(Qt.ItemDataRole.UserRole, tid)
            it.setSizeHint(QSize(116, 36))
            self.tools.addItem(it)
        self.tools.currentRowChanged.connect(self._on_tool)
        root.addWidget(self.tools)

        # 中：画布 + 底栏（撤销/重做胶囊 + 一行历史·当前工具 + 对比/保存/另存为）
        mid = QVBoxLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(0)
        self.canvas = EditorCanvas()
        mid.addWidget(self.canvas, 1)

        # W224（方案 B 单画布）：编辑态胶片条常驻——同一个 FilmStrip 实例
        # 从看图页移入这里（MediaWindow 负责搬运），紧凑 64 高，不重建。
        self._strip_host = QWidget()
        self._strip_host.setObjectName("stripHost")
        self._strip_lay = QHBoxLayout(self._strip_host)
        self._strip_lay.setContentsMargins(10, 3, 10, 3)
        self._strip_lay.setSpacing(0)
        self._strip_host.setFixedHeight(68)
        self._strip_host.setVisible(False)
        mid.addWidget(self._strip_host, 0)

        self._bar_compact = None      # W199/W198：窄窗底栏紧凑态（None=未判定）
        self._bar = bar = QHBoxLayout()
        bar.setContentsMargins(10, 8, 10, 8)
        bar.setSpacing(8)
        self.btn_undo = QPushButton("撤销")
        self.btn_redo = QPushButton("重做")
        for b, kind, tip in (
                (self.btn_undo, "undo", "撤销上一步（Ctrl+Z）"),
                (self.btn_redo, "redo", "重做（Ctrl+Shift+Z）")):
            b.setObjectName("editBtn")
            b.setIcon(_stroke_icon(kind, 14))
            b.setIconSize(QSize(14, 14))
            # W255：与右侧 34 高 取消/另存为/完成 同高，整排中线对齐
            b.setFixedHeight(34)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
        self.lbl_hist = QLabel("—")
        self.lbl_hist.setObjectName("barInfo")
        # W199：文字随历史变长（已做 N 步 · 当前：工具），不能反过来撑大窗口最小宽
        self.lbl_hist.setSizePolicy(QSizePolicy.Policy.Ignored,
                                    QSizePolicy.Policy.Preferred)
        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("barInfo")
        self.status_lbl.setSizePolicy(QSizePolicy.Policy.Ignored,
                                      QSizePolicy.Policy.Preferred)
        bar.addWidget(self.btn_undo)
        bar.addWidget(self.btn_redo)
        bar.addSpacing(2)
        bar.addWidget(self.lbl_hist)
        bar.addWidget(self.status_lbl, 1)
        self.btn_compare = QPushButton("对比原图")
        self.btn_compare.setObjectName("editBtn")
        self.btn_compare.setIcon(_stroke_icon("compare", 14))
        self.btn_compare.setIconSize(QSize(14, 14))
        self.btn_compare.setCheckable(True)
        # W255：30→34，与其他底栏钮同排同中线
        self.btn_compare.setFixedHeight(34)
        self.btn_compare.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_compare.setToolTip("勾选查看原图（不修改图像）")
        self.chk_compare = self.btn_compare      # 旧名兼容
        # W245（用户拍板三钮「取消 · 另存为 · 完成」）：取消=文字钮（ghost），
        # 位置在「另存为…」左侧；行为=退出编辑回看图，有脏走未保存守卫。
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setObjectName("ghostBtn")
        self.btn_cancel.setFixedHeight(34)
        # 样式基线 §1：ghost 钮最小宽 56（文字 26 + 左右 padding 14×2 = 54 的兜底）
        self.btn_cancel.setMinimumWidth(56)
        self.btn_cancel.setFlat(True)
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.setToolTip("取消：退出编辑回看图（Esc）")
        self._style_ghost_button()
        # W224（合并 #W199）：「完成」= 保存并退出编辑（回看图态），主 CTA 实心
        self.btn_save = QPushButton("完成")
        self.btn_save.setObjectName("primary")
        self.btn_save.setFixedHeight(34)
        self.btn_save.setIcon(_stroke_icon("check", 14, "#ffffff"))
        self.btn_save.setIconSize(QSize(14, 14))
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.setToolTip("完成：保存并退出编辑（Ctrl+Enter）")
        self.btn_done = self.btn_save        # 语义别名（W224）
        self.btn_saveas = QPushButton("另存为…")
        self.btn_saveas.setObjectName("secondary")
        self.btn_saveas.setFixedHeight(34)
        self.btn_saveas.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bar_sep = QFrame()
        self._bar_sep.setObjectName("barSep")
        self._bar_sep.setFixedSize(1, 20)
        bar.addWidget(self.btn_compare)
        bar.addSpacing(4)
        bar.addWidget(self._bar_sep)
        bar.addSpacing(4)
        bar.addWidget(self.btn_cancel)
        bar.addWidget(self.btn_saveas)
        bar.addWidget(self.btn_save)
        mid.addLayout(bar)
        root.addLayout(mid, 1)

        # 右：属性面板（W199：白卡容器；props 本体仍固定 250，W135 断言不变）
        self.props_card = QFrame()
        self.props_card.setObjectName("propsRoot")
        self.props_card.setFixedWidth(274)
        card_lay = QVBoxLayout(self.props_card)
        card_lay.setContentsMargins(12, 10, 12, 10)
        card_lay.setSpacing(0)
        self.props = QStackedWidget()
        self.props.setFixedWidth(250)
        self.props.addWidget(self._page_crop())
        self.props.addWidget(self._page_rotate())
        self.props.addWidget(self._page_adjust())
        self.props.addWidget(self._page_brush())
        self.props.addWidget(self._page_mosaic())
        self.props.addWidget(self._page_blur())
        self.props.addWidget(self._page_text())
        self.props.addWidget(self._page_shape())
        card_lay.addWidget(self.props)
        root.addWidget(self.props_card)

        # 信号
        self.tools.setCurrentRow(0)
        self.btn_undo.clicked.connect(self.undo)
        self.btn_redo.clicked.connect(self.redo)
        self.btn_save.clicked.connect(self.doneClicked.emit)
        self.btn_cancel.clicked.connect(self.cancelClicked.emit)
        self.btn_saveas.clicked.connect(lambda: self._save(overwrite=False))
        self.btn_compare.toggled.connect(self._on_compare)
        self.canvas.edited.connect(self._sync_history)
        self.canvas.inPlaceEdited.connect(self._on_inplace_edited)
        self.canvas.status.connect(self.status_lbl.setText)

    def _style_ghost_button(self) -> None:
        """W245：底栏「取消」= 文字钮（ghost，弱于描边「另存为…」）。"""
        try:
            from design import theme_manager as _tm
            col = _tm.modules().COLORS
            fg2 = col.get("fg-2", "#a0a6b2")
            fg = col.get("fg-strong") or col.get("fg-1") or "#e6e9ef"
            hover = col.get("bg-input-hover", "#232a36")
            # W255：padding 的纵向 8px 会被 Qt 计入控件最小高，setFixedHeight(34)
            # 实际被撑到 46 → 「取消」比同排按钮偏高 6px 中心（用户实拍「不在
            # 同一水平线」）。纵向 padding 归零，高固定 34，文字靠布局居中。
            self.btn_cancel.setStyleSheet(
                "QPushButton#ghostBtn{background:transparent; color:%s;"
                " border:none; border-radius:8px; padding:0 14px;"
                " font-size:13px;}"
                "QPushButton#ghostBtn:hover{background:%s; color:%s;}"
                % (fg2, hover, fg))
        except Exception:             # noqa: BLE001
            pass

    def restyle(self) -> None:
        """W199：切主题后重画图标（线稿颜色随 @fg-2 变化）。"""
        try:
            self._style_ghost_button()
            for i, (tid, _name) in enumerate(TOOLS):
                self.tools.item(i).setIcon(_stroke_icon(tid, 18))
            self.btn_undo.setIcon(_stroke_icon("undo", 14))
            self.btn_redo.setIcon(_stroke_icon("redo", 14))
            self.btn_compare.setIcon(_stroke_icon("compare", 14))
            self.btn_save.setIcon(_stroke_icon("check", 14, "#ffffff"))
            self._restyle_rotate_icons()
            self._sync_history()
        except Exception:             # noqa: BLE001
            pass

    def _restyle_rotate_icons(self) -> None:
        btns = getattr(self, "_rot_btns", None) or []
        for b in btns:
            kind = getattr(b, "_w197_icon", None)
            if kind:
                b.setIcon(_stroke_icon(kind, 14))

    # ---- W199/W198：底栏窄窗紧凑态（746 窄窗不得把窗口最小宽撑到屏幕外）----
    _BAR_COMPACT_W = 915        # 页面宽 < 此值时切紧凑底栏（正常态布局最小宽 905）
    _BAR_COMPACT_MIN = 726      # 页面最小宽（工具 132 + 面板 274 + 画布 320）

    def minimumSizeHint(self) -> QSize:      # noqa: N802
        """W199/W198：对父级只报 726，不把正常态 905 的底栏最小宽传出去。

        否则 W105③ 夹屏时窗口被 905 顶住（off-screen 800 屏撑出屏幕），
        也进不了紧凑态；内部由 resizeEvent 按实际宽切紧凑/正常。
        """
        return QSize(self._BAR_COMPACT_MIN, 240)

    def resizeEvent(self, ev) -> None:       # noqa: N802
        super().resizeEvent(ev)
        if getattr(self, "btn_undo", None) is None:
            return
        self._apply_bar_compact(self.width() < self._BAR_COMPACT_W)

    def _apply_bar_compact(self, on: bool) -> None:
        """窄窗底栏：撤销/重做/对比原图标钮（icon-only），隐藏历史行文案。"""
        if getattr(self, "_bar_compact", None) == on:
            return
        self._bar_compact = on
        for b, txt in ((self.btn_undo, "撤销"), (self.btn_redo, "重做"),
                       (self.btn_compare, "对比原图")):
            b.setText("" if on else txt)
            if on:
                b.setFixedWidth(32)
            else:
                b.setMinimumWidth(0)
                b.setMaximumWidth(16777215)
        self.lbl_hist.setVisible(not on)
        self._bar.setSpacing(4 if on else 8)

    def _slider(self, lo, hi, val, on_change=None, on_release=None) -> QSlider:
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(lo, hi)
        s.setValue(val)
        if on_change:
            s.valueChanged.connect(on_change)
        if on_release:
            s.sliderReleased.connect(on_release)
        return s

    def _value_row(self, slider: QSlider) -> tuple[QWidget, QLabel]:
        """W174 §B.3：滑杆 + 右对齐数值列（定宽 40）封装，右侧各面板复用。"""
        lbl = QLabel("0")
        lbl.setObjectName("sliderValue")
        lbl.setFixedWidth(40)
        lbl.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row = QWidget()
        row.setObjectName("sliderRow")
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(slider, 1)
        h.addWidget(lbl, 0)
        return row, lbl

    def _panel_head(self, title: str, tip: str = "", reset=None) -> QHBoxLayout:
        """W174 §D：右侧面板统一标题行——标题 + ⓘ(tooltip) + 右侧 ghost/link 动作。"""
        head = QHBoxLayout()
        head.setSpacing(6)
        ttl = QLabel(title)
        ttl.setObjectName("panelTitle")
        head.addWidget(ttl)
        if tip:
            info = QLabel("ⓘ")
            info.setObjectName("panelInfo")
            info.setToolTip(tip)
            head.addWidget(info)
        head.addStretch(1)
        if reset is not None:
            btn = QPushButton(reset[0])
            btn.setObjectName("link")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(reset[1])
            head.addWidget(btn)
        return head

    def _panel_form(self) -> QFormLayout:
        """W174 §D：面板表单统一——标签列固定 72、行列距 12、左/上对齐。"""
        f = QFormLayout()
        f.setContentsMargins(0, 0, 0, 0)
        f.setHorizontalSpacing(12)
        f.setVerticalSpacing(12)
        f.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        f.setFormAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        f.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return f

    def _form_add(self, form: QFormLayout, text: str, field) -> None:
        """W174 §D：加一行——标签统一最小宽 72（对齐调色面板的标签列）。"""
        lbl = QLabel(text)
        lbl.setObjectName("formLabel")
        lbl.setMinimumWidth(72)
        lbl.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.addRow(lbl, field)

    def _swatch_icon(self, color_hex: str) -> QIcon:
        """W174 §C.3：16×16 色块图标（当前色 + 1px 浅描边）。"""
        pm = QPixmap(16, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setPen(QPen(QColor(128, 128, 128, 110), 1))
            p.setBrush(QColor(color_hex))
            p.drawRoundedRect(1, 1, 14, 14, 3, 3)
        finally:
            p.end()
        return QIcon(pm)

    def _swatch_btn(self, key: str, text: str) -> QPushButton:
        """W174 §C.3：颜色字段——色块 icon + 文案的次级描边按钮（#fieldBtn）。"""
        btn = QPushButton(text)
        btn.setObjectName("fieldBtn")
        btn.setIcon(self._swatch_icon(self.canvas.p.get(key, "#FFFFFF")))
        btn.setIconSize(QSize(16, 16))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: self._pick_color(key, btn))
        return btn

    def _page_crop(self) -> QWidget:
        """W197：裁剪面板——标题+ⓘ / 比例分段+下拉 / 宽高胶囊 / 实心主 CTA。"""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addLayout(self._panel_head(
            "裁剪",
            "在画布上框选区域，拖动 8 个手柄调整；\n"
            "回车应用，Esc 取消，双击适应窗口。"))
        card = QFrame()
        card.setObjectName("groupCard")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(12, 10, 12, 12)
        cv.setSpacing(10)

        seg = QWidget()
        seg.setObjectName("segTrack")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self._crop_seg_group = QButtonGroup(self)
        self._crop_seg_group.setExclusive(True)
        self._crop_seg_btns: list[tuple[str, float, QPushButton]] = []
        for idx, (label, ratio) in enumerate(CROP_SEG_RATIOS):
            b = QPushButton(label)
            b.setProperty("seg", "true")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Policy.Expanding,
                            QSizePolicy.Policy.Fixed)
            b.setChecked(ratio <= 0.0)
            self._crop_seg_group.addButton(b, idx)
            self._crop_seg_btns.append((label, ratio, b))
            sl.addWidget(b, 1)
        self._crop_seg_group.idToggled.connect(self._on_crop_seg_toggled)
        cv.addWidget(seg)

        # W242：横/竖成对切换（3:4↔4:3、2:3↔3:2、9:16↔16:9），沿用分段控件语言
        pair_cap = QLabel("横 / 竖 成对切换")
        pair_cap.setObjectName("barInfo")
        cv.addWidget(pair_cap)
        pair = QWidget()
        pair.setObjectName("segTrack")
        pl = QGridLayout(pair)
        pl.setContentsMargins(3, 3, 3, 3)
        pl.setHorizontalSpacing(2)
        pl.setVerticalSpacing(2)
        self._crop_pair_group = QButtonGroup(self)
        self._crop_pair_group.setExclusive(True)
        self._crop_pair_btns: list[tuple[str, float, QPushButton]] = []
        for idx, (label, ratio) in enumerate(CROP_PAIR_RATIOS):
            b = QPushButton(label)
            b.setProperty("seg", "true")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Policy.Expanding,
                            QSizePolicy.Policy.Fixed)
            b.setChecked(False)
            self._crop_pair_group.addButton(b, idx)
            self._crop_pair_btns.append((label, ratio, b))
            pl.addWidget(b, idx // 2, idx % 2)
        self._crop_pair_group.idToggled.connect(self._on_crop_pair_toggled)
        cv.addWidget(pair)

        f = self._panel_form()
        self.cmb_ratio = QComboBox()
        for name, _ in CROP_RATIOS:
            self.cmb_ratio.addItem(name)
        self.cmb_ratio.currentIndexChanged.connect(
            self._on_crop_combo_changed)
        self._form_add(f, "比例", self.cmb_ratio)
        self.ed_crop_w = QLineEdit()
        self.ed_crop_h = QLineEdit()
        for ed in (self.ed_crop_w, self.ed_crop_h):
            ed.setObjectName("capsule")
            ed.setValidator(QIntValidator(2, 99999, self))
            ed.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ed.setFixedSize(74, 30)
            ed.editingFinished.connect(self._on_crop_size_edited)
        size_row = QWidget()
        sh = QHBoxLayout(size_row)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(6)
        sh.addWidget(self.ed_crop_w)
        mul = QLabel("×")
        mul.setObjectName("barInfo")
        sh.addWidget(mul)
        sh.addWidget(self.ed_crop_h)
        sh.addStretch(1)
        self._form_add(f, "宽 / 高", size_row)
        cv.addLayout(f)

        self.btn_apply_crop = QPushButton("应用裁剪（回车）")
        self.btn_apply_crop.setObjectName("primary")
        self.btn_apply_crop.setFixedHeight(34)
        self.btn_apply_crop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply_crop.clicked.connect(self.canvas.apply_crop)
        cv.addWidget(self.btn_apply_crop)
        v.addWidget(card)
        tip = QLabel("回车应用 · Esc 取消 · 双击适应窗口")
        tip.setObjectName("panelTip")
        v.addWidget(tip)
        v.addStretch(1)
        self.canvas.cropChanged.connect(self._sync_crop_fields)
        self._sync_crop_fields()
        return w

    def _on_crop_seg_toggled(self, idx: int, checked: bool) -> None:
        if not checked or not (0 <= idx < len(self._crop_seg_btns)):
            return
        ratio = self._crop_seg_btns[idx][1]
        self.canvas.set_crop_ratio(ratio)
        self._sync_crop_ratio_controls(ratio)

    def _on_crop_pair_toggled(self, idx: int, checked: bool) -> None:
        if not checked or not (0 <= idx < len(self._crop_pair_btns)):
            return
        ratio = self._crop_pair_btns[idx][1]
        self.canvas.set_crop_ratio(ratio)
        self._sync_crop_ratio_controls(ratio)

    def _on_crop_combo_changed(self, i: int) -> None:
        if i < 0:
            return
        ratio = CROP_RATIOS[i][1]
        self.canvas.set_crop_ratio(ratio)
        self._sync_crop_ratio_controls(ratio)

    def _sync_crop_ratio_controls(self, ratio: float) -> None:
        """W242：把当前比例同步到分段 / 成对切换 / 下拉三套控件，不触发回环。"""
        ratio = float(ratio or 0.0)
        if hasattr(self, "cmb_ratio"):
            for i, (_name, r) in enumerate(CROP_RATIOS):
                if abs(r - ratio) < 1e-9:
                    self.cmb_ratio.blockSignals(True)
                    self.cmb_ratio.setCurrentIndex(i)
                    self.cmb_ratio.blockSignals(False)
                    break
        for group_name, btns in (
                ("_crop_seg_group", getattr(self, "_crop_seg_btns", [])),
                ("_crop_pair_group", getattr(self, "_crop_pair_btns", []))):
            group = getattr(self, group_name, None)
            if group is not None:
                group.setExclusive(False)
            for _label, r, b in btns:
                b.blockSignals(True)
                b.setChecked(abs(r - ratio) < 1e-9)
                b.blockSignals(False)
            if group is not None:
                group.setExclusive(True)

    def _on_crop_size_edited(self) -> None:
        try:
            w = int(self.ed_crop_w.text())
            h = int(self.ed_crop_h.text())
        except ValueError:
            self._sync_crop_fields()
            return
        # W197：选了固定比例时，改一边自动按比例算另一边
        ratio = float(getattr(self.canvas, "_crop_ratio", 0.0) or 0.0)
        if ratio > 0:
            if self.ed_crop_h.hasFocus() and not self.ed_crop_w.hasFocus():
                w = max(2, int(round(h * ratio)))
            else:
                h = max(2, int(round(w / ratio)))
        self.canvas.set_crop_rect_size(w, h)

    def _sync_crop_fields(self) -> None:
        """W197：选区变化 → 宽/高胶囊与主按钮禁用态同步。"""
        c = self.canvas
        if c._crop is not None:
            r = QRectF(c._crop).normalized()
            w, h = int(round(r.width())), int(round(r.height()))
        elif c.ed is not None and c._img.width() > 0:
            w, h = c._img.width(), c._img.height()
        else:
            w, h = 0, 0
        for ed, val in ((self.ed_crop_w, w), (self.ed_crop_h, h)):
            ed.blockSignals(True)
            ed.setText(str(val) if val > 0 else "")
            ed.blockSignals(False)
        self.btn_apply_crop.setEnabled(c._crop is not None)
        self._sync_crop_ratio_controls(
            float(getattr(c, "_crop_ratio", 0.0) or 0.0))

    @staticmethod
    def _fit_btn_text(btn: QPushButton) -> None:
        """W134 rev5 / W135：按钮最小宽按「生效字体文字像素 + padding + 边框」兜底。

        属性侧栏固定 250px，旋转/翻转组原先 3 列各约 65px，而「顺时针 180°」
        的 sizeHint 是 98px，布局把按钮压到 65px 后 Qt 直接截字（用户截图
        「时针 9 / K平翻车」）。这里锁 minimumWidth 并让按钮横向伸展。

        W135：`ensurePolished()` 是必须的——QSS 给 QPushButton 固定 px 字号
        （@fs-13），未 polish 时 `fontMetrics()` 量到的是 app 字体；系统「文本
        大小」放大到 150% 后最小宽会被撑到 161px，把按钮挤出 250px 侧栏并再次
        截字。量 polish 之后的字体，默认字号下最小宽稳定在 102px。"""
        btn.ensurePolished()
        fm = btn.fontMetrics()
        icon = 18 if not btn.icon().isNull() else 0
        pad = 8 if btn.objectName() in ("rotBtn", "editBtn") else 12
        need = fm.horizontalAdvance(btn.text()) + 2 * pad + 2 + 4 + icon
        btn.setMinimumWidth(max(need, btn.sizeHint().width()))
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def _rot_avail(self) -> int:
        """W135：旋转组网格可用宽度 = 组框内宽 + 组框右侧到侧栏边的余量 − 4px 安全边。"""
        lay, g = self._rot_lay, self._rot_group
        m = lay.contentsMargins()
        panel = self.props.width() or 250
        if g.width() > 0:
            inner = g.width() - m.left() - m.right()
            slack = max(0, panel - (g.x() + g.width()))
        else:
            inner = panel - 2 * 9 - m.left() - m.right()
            slack = 0
        return max(0, inner + slack - 4)

    def _relayout_rotate(self) -> None:
        """W135：按「生效字体」重排「旋转 / 翻转」组——两列放不下就退一列。

        1) `_fit_btn_text` 量 polish 之后的字体，系统「文本大小」放大不再撑爆最小宽；
        2) 列数按实际可用宽度决定：默认 13px 字号两列（5 钮等最小宽），字号变大到
           两列放不下时自动退成一列，任何 DPI / 主题 / 字号都不截字。
        """
        lay = getattr(self, "_rot_lay", None)
        btns = getattr(self, "_rot_btns", None)
        if lay is None or not btns or getattr(self, "_rot_busy", False):
            return
        self._rot_busy = True
        try:
            for b in btns:
                self._fit_btn_text(b)
            w_min = max(b.minimumWidth() for b in btns)
            for b in btns:
                b.setMinimumWidth(w_min)
            cols = 2 if (2 * w_min + lay.horizontalSpacing()) <= self._rot_avail() else 1
            if cols == getattr(self, "_rot_cols", 0):
                return
            self._rot_cols = cols
            while lay.count():
                lay.takeAt(0)
            for i, b in enumerate(btns):
                if cols == 2 and i == len(btns) - 1:
                    lay.addWidget(b, 2, 0, 1, 2)      # 垂直翻转跨两列
                else:
                    lay.addWidget(b, i // cols, i % cols)
            lay.setColumnStretch(0, 1)
            lay.setColumnStretch(1, 1 if cols == 2 else 0)
        finally:
            self._rot_busy = False

    def _page_rotate(self) -> QWidget:
        """W197：旋转/翻转——标题+ⓘ / 图标方向钮 / 角度滑杆+数值 + 主 CTA。"""
        w = _RotatePage(self)
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addLayout(self._panel_head(
            "旋转 / 翻转",
            "方向钮点击立即应用一步撤销；\n"
            "任意角度 −180° ~ 180°，点「旋转」应用。"))
        g = QFrame()
        g.setObjectName("groupCard")
        lay = QGridLayout0(g)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setHorizontalSpacing(8)
        lay.setVerticalSpacing(8)
        btns = []
        for ang, kind in ((90, "rotate"), (180, "rotate"), (270, "rotate")):
            b = QPushButton(f"{ang}°")
            b.setObjectName("rotBtn")
            b.setIcon(_stroke_icon(kind, 14))
            b.setIconSize(QSize(14, 14))
            b._w197_icon = kind
            b.setToolTip(f"顺时针旋转 {ang}°")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, a=ang: self._rot90(a))
            btns.append(b)
        for label, kind, tip in (
                ("水平翻转", "fliph", "水平镜像翻转"),
                ("垂直翻转", "flipv", "垂直镜像翻转")):
            b = QPushButton(label)
            b.setObjectName("rotBtn")
            b.setIcon(_stroke_icon(kind, 14))
            b.setIconSize(QSize(14, 14))
            b._w197_icon = kind
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            op = "flip_h" if kind == "fliph" else "flip_v"
            b.clicked.connect(lambda _=False, o=op, l=label:
                              self.canvas._apply(o, l))
            btns.append(b)
        # W135：最小宽统一 + 列数交给 _relayout_rotate（构造时先估一次，
        # show / 字体变化 / 主题变化时按真实几何重排）
        self._rot_group, self._rot_lay, self._rot_btns = g, lay, btns
        self._rot_cols = 0
        self._relayout_rotate()
        v.addWidget(g)

        g2 = QFrame()
        g2.setObjectName("groupCard")
        f = QFormLayout()
        f.setContentsMargins(12, 10, 12, 12)
        f.setHorizontalSpacing(12)
        f.setVerticalSpacing(10)
        f.setLabelAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        g2.setLayout(f)
        self.spn_angle = QDoubleSpinBox()
        self.spn_angle.setRange(-180, 180)
        self.spn_angle.setSingleStep(1.0)
        self.spn_angle.setSuffix(" °")
        self.ang_slider = QSlider(Qt.Orientation.Horizontal)
        self.ang_slider.setRange(-180, 180)
        self.ang_slider.setValue(0)
        row, lbl = self._value_row(self.ang_slider)
        lbl.setText("0°")
        self._ang_lbl = lbl
        f.addRow("角度", row)
        self.spn_angle.valueChanged.connect(self._on_angle_spin)
        self.ang_slider.valueChanged.connect(self._on_angle_slider)
        f.addRow(self.spn_angle)
        b = QPushButton("旋转")
        b.setObjectName("primary")
        b.setFixedHeight(34)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: self.canvas._apply(
            "rotate", "任意旋转", angle=float(self.spn_angle.value())))
        f.addRow(b)
        v.addWidget(g2)
        v.addStretch(1)
        return w

    def _on_angle_spin(self, v: float) -> None:
        self.ang_slider.blockSignals(True)
        self.ang_slider.setValue(int(round(v)))
        self.ang_slider.blockSignals(False)
        self._ang_lbl.setText(f"{int(round(v))}°")

    def _on_angle_slider(self, v: int) -> None:
        self.spn_angle.blockSignals(True)
        self.spn_angle.setValue(float(v))
        self.spn_angle.blockSignals(False)
        self._ang_lbl.setText(f"{v}°")

    def _page_adjust(self) -> QWidget:
        """W174 §B / W199：调色——三组白卡（影调/色彩/细节）+ 数值列 + 双极滑杆。"""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addLayout(self._panel_head(
            "调色",
            "范围 −100 ~ 100；双击滑杆归零；\n"
            "拖动实时预览，松手记一步撤销。",
            reset=("重置全部", self._adj_reset)))

        self.adj_sliders: dict[str, QSlider] = {}
        self._adj_value_lbls: dict[str, QLabel] = {}
        names = dict(ADJUST_KEYS)
        groups = (
            ("影调", ("brightness", "contrast", "highlights", "shadows")),
            ("色彩", ("saturation", "temperature", "tint")),
            ("细节", ("sharpness",)),
        )
        for gname, keys in groups:
            gl = QLabel(gname)
            gl.setObjectName("panelGroup")
            v.addWidget(gl)
            card = QFrame()
            card.setObjectName("groupCard")
            form = QFormLayout()
            form.setContentsMargins(10, 8, 10, 10)
            form.setHorizontalSpacing(8)
            form.setVerticalSpacing(8)
            form.setLabelAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            form.setFormAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            card.setLayout(form)
            for key in keys:
                s = ZeroSlider(Qt.Orientation.Horizontal)
                s.setRange(-100, 100)
                s.setValue(0)
                row, lbl = self._value_row(s)
                form.addRow(names[key], row)
                self.adj_sliders[key] = s
                self._adj_value_lbls[key] = lbl
                s.valueChanged.connect(self._adj_changed)
                s.valueChanged.connect(
                    lambda _v, k=key: self._adjust_value_text(k))
                s.sliderReleased.connect(self._commit_adj)
                s.doubleClicked.connect(self._commit_adj)
                s.menuRequested.connect(self._open_adjust_menu)   # W157 调色面板
            v.addWidget(card)
        tip = QLabel("拖动实时预览，松手记一步撤销。")
        tip.setObjectName("panelTip")
        tip.setWordWrap(True)
        v.addWidget(tip)
        v.addStretch(1)
        return w

    def _page_brush(self) -> QWidget:
        """W174 §E / W197：画笔/橡皮擦——数值列 + 色块字段 + 模式分段 + ⓘ。"""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addLayout(self._panel_head(
            "画笔 / 橡皮擦",
            "在画布上按下并拖动绘制，松开即记一步撤销。\n"
            "「橡皮擦」模式擦成透明（白底图显示为白）。"))
        card = QFrame()
        card.setObjectName("groupCard")
        f = self._panel_form()
        f.setContentsMargins(12, 10, 12, 12)
        card.setLayout(f)
        self.spn_brush = self._slider(2, 300, 24)
        row, lbl = self._value_row(self.spn_brush)
        self.spn_brush.valueChanged.connect(
            lambda x: self.canvas.p.__setitem__("brush_size", x))
        self.spn_brush.valueChanged.connect(lambda x, l=lbl: l.setText(str(x)))
        lbl.setText(str(self.spn_brush.value()))
        self._form_add(f, "大小", row)
        s = self._slider(0, 100, 60)
        row, lbl = self._value_row(s)
        s.valueChanged.connect(lambda x: self.canvas.p.__setitem__("hardness", x))
        s.valueChanged.connect(lambda x, l=lbl: l.setText(str(x)))
        lbl.setText(str(s.value()))
        self._form_add(f, "硬度", row)
        s = self._slider(1, 100, 100)
        row, lbl = self._value_row(s)
        s.valueChanged.connect(lambda x: self.canvas.p.__setitem__("opacity", x))
        s.valueChanged.connect(lambda x, l=lbl: l.setText(str(x)))
        lbl.setText(str(s.value()))
        self._form_add(f, "不透明度", row)
        self._form_add(f, "颜色", self._swatch_btn("color", "颜色"))
        # W197：橡皮擦孤行复选框 → 「模式」分段（画笔 / 橡皮擦）
        seg = QWidget()
        seg.setObjectName("segTrack")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        self._brush_mode_group = QButtonGroup(self)
        self._brush_mode_group.setExclusive(True)
        erase = bool(self.canvas.p.get("erase", False))
        self._brush_mode_btns: dict[str, QPushButton] = {}
        for idx, (key, label) in enumerate((("paint", "画笔"),
                                            ("erase", "橡皮擦"))):
            b = QPushButton(label)
            b.setProperty("seg", "true")
            b.setProperty("compact", "true")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Policy.Expanding,
                            QSizePolicy.Policy.Fixed)
            b.setChecked((key == "erase") == erase)
            self._brush_mode_group.addButton(b, idx)
            self._brush_mode_btns[key] = b
            sl.addWidget(b, 1)
        self._brush_mode_group.idToggled.connect(self._on_brush_mode)
        self._form_add(f, "模式", seg)
        v.addWidget(card)
        tip = QLabel("按住拖动绘制，松开记一步撤销")
        tip.setObjectName("panelTip")
        tip.setWordWrap(True)
        v.addWidget(tip)
        v.addStretch(1)
        return w

    def _on_brush_mode(self, idx: int, checked: bool) -> None:
        if not checked:
            return
        self.canvas.p["erase"] = (idx == 1)

    def _page_mosaic(self) -> QWidget:
        """W174 §E / W197：马赛克——标题+ⓘ / 白卡 / 块大小数值列（px）。"""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addLayout(self._panel_head("马赛克", "沿轨迹把区域像素化（打码）。"))
        card = QFrame()
        card.setObjectName("groupCard")
        f = self._panel_form()
        f.setContentsMargins(12, 10, 12, 12)
        card.setLayout(f)
        s = self._slider(4, 64, 16)
        row, lbl = self._value_row(s)
        s.valueChanged.connect(lambda x: self.canvas.p.__setitem__("mosaic_size", x))
        s.valueChanged.connect(lambda x, l=lbl: l.setText(str(x)))
        lbl.setText(str(s.value()))
        self._form_add(f, "块大小", row)
        v.addWidget(card)
        v.addStretch(1)
        return w

    def _page_blur(self) -> QWidget:
        """W174 §E / W197：模糊涂抹——标题+ⓘ / 白卡 / 笔刷大小数值列（px）。"""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addLayout(self._panel_head("模糊涂抹", "沿轨迹局部高斯模糊（画笔式打码）。"))
        card = QFrame()
        card.setObjectName("groupCard")
        f = self._panel_form()
        f.setContentsMargins(12, 10, 12, 12)
        card.setLayout(f)
        s = self._slider(4, 200, 32)
        row, lbl = self._value_row(s)
        s.valueChanged.connect(lambda x: self.canvas.p.__setitem__("blur_size", x))
        s.valueChanged.connect(lambda x, l=lbl: l.setText(str(x)))
        lbl.setText(str(s.value()))
        self._form_add(f, "笔刷大小", row)
        v.addWidget(card)
        v.addStretch(1)
        return w

    def _page_text(self) -> QWidget:
        """W174 §C / W199：文字——网格对齐 + 色块字段 + 对齐分段 + ⓘ 说明。"""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addLayout(self._panel_head(
            "文字",
            "选文字工具后直接点画布，就地输入文字：回车确认 / Esc 取消。\n"
            "双击已放置的文字可再编辑（最后一条）；按住拖动可调位置。"))
        card = QFrame()
        card.setObjectName("groupCard")
        f = self._panel_form()
        f.setContentsMargins(12, 10, 12, 12)
        card.setLayout(f)
        self.cmb_font = QFontComboBox()
        self.cmb_font.setCurrentFont(QFont(self.canvas.p["font"] or "Sans Serif"))
        self.cmb_font.currentFontChanged.connect(
            lambda fnt: self.canvas.p.__setitem__("font", fnt.family()))
        self._form_add(f, "字体", self.cmb_font)
        sp = QSpinBox()
        sp.setRange(6, 400)
        sp.setValue(self.canvas.p["text_size"])
        sp.valueChanged.connect(lambda x: self.canvas.p.__setitem__("text_size", x))
        self._form_add(f, "字号", sp)
        self._form_add(f, "颜色", self._swatch_btn("text_color", "颜色"))
        self.chk_bold = QCheckBox("粗体")
        self.chk_bold.toggled.connect(
            lambda x: self.canvas.p.__setitem__("text_bold", x))
        self._form_add(f, "样式", self.chk_bold)
        sp2 = QSpinBox()
        sp2.setRange(0, 20)
        sp2.valueChanged.connect(
            lambda x: self.canvas.p.__setitem__("text_stroke", x))
        self._form_add(f, "描边宽度", sp2)
        self._form_add(f, "描边颜色",
                       self._swatch_btn("text_stroke_color", "描边色"))
        # 对齐 → 复用顶栏分段样式（QPushButton[seg="true"] + QButtonGroup 互斥）
        self._align_group = QButtonGroup(self)
        self._align_group.setExclusive(True)
        self._align_btns: dict[str, QPushButton] = {}
        seg = QWidget()
        seg.setObjectName("segTrack")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        cur_align = self.canvas.p.get("text_align", "left")
        for idx, (name, key) in enumerate((
                ("左", "left"), ("居中", "center"), ("右", "right"))):
            b = QPushButton(name)
            b.setProperty("seg", "true")
            b.setProperty("compact", "true")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Policy.Expanding,
                            QSizePolicy.Policy.Fixed)
            b.setChecked(key == cur_align)
            self._align_group.addButton(b, idx)
            self._align_btns[key] = b
            sl.addWidget(b, 1)
        self._align_group.idToggled.connect(self._on_align_toggled)
        self._form_add(f, "对齐", seg)
        v.addWidget(card)
        tip = QLabel("点画布输入文字 · 回车确认 / Esc 取消 · 双击已放置文字再编辑")
        tip.setObjectName("panelTip")
        tip.setWordWrap(True)
        v.addWidget(tip)
        v.addStretch(1)
        return w

    def _on_align_toggled(self, idx: int, checked: bool) -> None:
        """W174 §C.4：对齐分段按钮写回 text_align（left/center/right）。"""
        if not checked:
            return
        keys = ("left", "center", "right")
        if 0 <= idx < len(keys):
            self.canvas.p["text_align"] = keys[idx]
            self.canvas.update()

    def _page_shape(self) -> QWidget:
        """W174 §E / W197：形状——类型 / 线宽滑杆+数值列 / 色块字段 / 填充开关。"""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addLayout(self._panel_head(
            "形状",
            "在画布上按下拖出图形，松开即完成。\n"
            "开启「填充」后按填充色填充内部。"))
        card = QFrame()
        card.setObjectName("groupCard")
        f = self._panel_form()
        f.setContentsMargins(12, 10, 12, 12)
        card.setLayout(f)
        self.cmb_shape = QComboBox()
        for key, name in SHAPE_KINDS:
            self.cmb_shape.addItem(name, key)
        self.cmb_shape.currentIndexChanged.connect(
            lambda i: self.canvas.p.__setitem__(
                "shape_kind", self.cmb_shape.itemData(i)))
        self._form_add(f, "类型", self.cmb_shape)
        # W197：线宽 QSpinBox → 滑杆 + 数值列（px）
        self.spn_shape_width = self._slider(
            1, 60, int(self.canvas.p.get("shape_width", 3)))
        row, lbl = self._value_row(self.spn_shape_width)
        self.spn_shape_width.valueChanged.connect(
            lambda x: self.canvas.p.__setitem__("shape_width", x))
        self.spn_shape_width.valueChanged.connect(lambda x, l=lbl: l.setText(str(x)))
        lbl.setText(str(self.spn_shape_width.value()))
        self._form_add(f, "线宽", row)
        self._form_add(f, "描边颜色", self._swatch_btn("shape_color", "描边色"))
        # W197：填充 QCheckBox → 开关（行标签「填充」在左）
        self.chk_fill = QPushButton("")
        self.chk_fill.setAccessibleName("填充")
        self.chk_fill.setProperty("switch", "true")
        self.chk_fill.setCheckable(True)
        self.chk_fill.setChecked(bool(self.canvas.p.get("shape_fill", False)))
        self.chk_fill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_fill.toggled.connect(
            lambda x: self.canvas.p.__setitem__("shape_fill", x))
        self._form_add(f, "填充", self.chk_fill)
        self._form_add(f, "填充颜色",
                       self._swatch_btn("shape_fill_color", "填充色"))
        v.addWidget(card)
        tip = QLabel("按下拖出图形，松开完成")
        tip.setObjectName("panelTip")
        tip.setWordWrap(True)
        v.addWidget(tip)
        v.addStretch(1)
        return w

    # ---------------- 行为 ----------------
    def _pick_color(self, key: str, btn: QPushButton) -> None:
        cur = QColor(self.canvas.p.get(key, "#FFFFFF"))
        c = QColorDialog.getColor(cur, self, "选择颜色")
        if c.isValid():
            self.canvas.p[key] = c.name()
            if btn.objectName() == "fieldBtn":
                # W174 §C.3：色块字段选色后重绘色块 icon（不再整钮刷底色）
                btn.setIcon(self._swatch_icon(c.name()))
            else:
                btn.setStyleSheet(f"background:{c.name()};")

    def _on_tool(self, row: int) -> None:
        if row < 0:
            return
        tid = self.tools.item(row).data(Qt.ItemDataRole.UserRole)
        if self.canvas.cancel_inline_text():
            self.status_lbl.setText("已取消输入文字")
        self.canvas.mode = tid
        self.props.setCurrentIndex(row)
        if tid == "crop":
            self.canvas.set_crop_ratio(
                CROP_RATIOS[self.cmb_ratio.currentIndex()][1])
        self.canvas.update()
        self._tool_name = dict(TOOLS)[tid]
        self._sync_history()

    def _rot90(self, ang: int) -> None:
        self.canvas._apply("rotate90", f"旋转 {ang}°", angle=ang)

    def _adj_params(self) -> dict:
        return {k: s.value() for k, s in self.adj_sliders.items() if s.value()}

    def _adjust_value_text(self, key: str) -> None:
        """W174 §B.3：数值列——0 → fg-2；±N → 品牌文字色（浅 brand-ink / 深 brand-soft）。"""
        s = self.adj_sliders.get(key)
        lbl = self._adj_value_lbls.get(key)
        if s is None or lbl is None:
            return
        val = int(s.value())
        if val > 0:
            lbl.setText("+%d" % val)
        elif val < 0:
            lbl.setText("\u2212%d" % abs(val))
        else:
            lbl.setText("0")
        from design import theme_manager as _tm
        col = _tm.modules().COLORS or {}
        color = ((col.get("fg-2") or "#aab3c5") if val == 0
                 else (col.get("brand-ink") or col.get("brand-soft")
                       or col.get("brand") or "#4553d6"))
        lbl.setStyleSheet("color: %s; background: transparent;" % color)

    def _sync_adjust_value_labels(self) -> None:
        for key in list(getattr(self, "_adj_value_lbls", {})):
            self._adjust_value_text(key)

    def _adj_changed(self) -> None:
        if not self._adj_preview:
            return        # W157 快速预览关：拖动不进预览（松手也不入栈，画面还原原值）
        self.canvas.set_pending_adjust(self._adj_params())

    def _open_adjust_menu(self, slider) -> None:
        """W157 调色面板骨架：滑杆本体单击 → 原位小面板（快速预览 / 重置）。"""
        menu = QMenu(self)
        act_prev = menu.addAction("快速预览")
        act_prev.setCheckable(True)
        act_prev.setChecked(self._adj_preview)
        act_reset = menu.addAction("重置")
        # 原位：滑杆左下角（悬浮条整改稿 §3「面板挂滑杆下方」）
        chosen = menu.exec(slider.mapToGlobal(QPoint(0, slider.height())))
        if chosen is act_prev:
            self._adj_preview = act_prev.isChecked()
            if not self._adj_preview:
                # 关预览 = 取消：丢掉未提交的预览值，滑杆归零，画面还原原值
                self.canvas._pending_adjust = {}
                self.canvas.refresh()
                for s in self.adj_sliders.values():
                    s.blockSignals(True)
                    s.setValue(0)
                    s.blockSignals(False)
                self._sync_adjust_value_labels()
        elif chosen is act_reset:
            self._adj_reset()

    def _commit_adj(self) -> None:
        """松手 / 双击归零：把当前滑杆值记成一步撤销，然后全部归零。

        调色是「增量入栈」——不归零的话下一次拖动会在已生效的结果上再叠一遍。
        """
        self.canvas.commit_adjust()
        for s in self.adj_sliders.values():
            s.blockSignals(True)
            s.setValue(0)
            s.blockSignals(False)
        self._sync_adjust_value_labels()

    def _adj_reset(self) -> None:
        for s in self.adj_sliders.values():
            s.blockSignals(True)
            s.setValue(0)
            s.blockSignals(False)
        self._sync_adjust_value_labels()
        self.canvas._pending_adjust = {}
        self.canvas.refresh()

    def _on_compare(self, on: bool) -> None:
        self.canvas.compare = on
        self.canvas.refresh()

    # ---------------- 打开 / 历史 / 保存 ----------------
    def open(self, path: str) -> bool:
        try:
            same = (self.ed is not None and self.ed.path
                    and os.path.abspath(path) == os.path.abspath(self.ed.path))
            if same:
                return True          # 同一张图：保留撤销栈（设计 D1）
            if self.ed is not None:
                self.ed.close()
            self.ed = ed_mod.Editor(path)
        except Exception as exc:                       # noqa: BLE001
            QMessageBox.warning(self, "打不开图像", str(exc))
            return False
        self.canvas.set_editor(self.ed)
        self._ed_mark = self._hist_len()     # W224：新载入的图 = 未修改
        self._ed_inplace = False
        self._after_save = None
        self._sync_history()
        self.status_lbl.setText(f"已载入：{os.path.basename(path)}"
                                + ("（大图已用代理预览）"
                                   if self.ed.is_proxied else ""))
        return True

    # ---------------- W224：未保存状态 / 单画布编辑态协作 ----------------
    def _hist_len(self) -> int:
        try:
            return len(self.ed.history) if self.ed is not None else 0
        except Exception:                     # noqa: BLE001
            return 0

    def is_dirty(self) -> bool:
        """W224：当前图是否有未保存修改（与上次保存/载入相比历史步数变了）。
        W238：就地改最后一条文字不改栈长度，额外用 _ed_inplace 标记。"""
        return self.ed is not None and (
            self._hist_len() != self._ed_mark or self._ed_inplace)

    def _on_inplace_edited(self) -> None:
        """W238：就地改已有文字后标脏（栈不变）。"""
        self._ed_inplace = True
        self._emit_dirty()

    def _emit_dirty(self) -> None:
        d = self.is_dirty()
        if d != self._dirty_last:
            self._dirty_last = d
            self.dirtyChanged.emit(d)

    def attach_strip(self, strip) -> None:
        """W224：编辑态接手同一胶片条实例（常驻，不重建、不丢滚动/选中）。"""
        if self._strip_lay.indexOf(strip) < 0:
            self._strip_lay.addWidget(strip, 1)
        self._strip_host.setVisible(True)

    def detach_strip(self) -> None:
        """W224：离开编辑态——把胶片条交还看图页（MediaWindow 调）。"""
        while self._strip_lay.count():
            self._strip_lay.takeAt(0)
        self._strip_host.setVisible(False)

    def save_then(self, then=None) -> None:
        """W224：保存当前图，写盘成功后执行 then()（guard 浮条 / 完成共用）。

        已存在的文件直接覆盖（不弹覆盖确认——「保存并XX/完成」是用户已确认动作）；
        写入失败不执行 then，留在编辑态。
        """
        ed = self.ed
        if ed is None:
            return
        self._after_save = then
        path = getattr(ed, "path", "") or ""
        if not path:
            self._after_save = None
            if callable(then):
                then()
            return
        self._save_quiet = True
        self._run_save(path, 95)

    def save_quick(self) -> None:
        """W224：Ctrl+S —— 保存当前图但不退出编辑态。"""
        ed = self.ed
        if ed is None:
            self.status_lbl.setText("先打开一张图")
            return
        path = getattr(ed, "path", "") or ""
        if path and os.path.isfile(path):
            self.save_then(None)
        else:
            self._save(overwrite=False)

    def discard_changes(self) -> bool:
        """W224：放弃未保存修改——从磁盘重新载入当前图（撤销栈清空）。"""
        ed = self.ed
        path = getattr(ed, "path", "") if ed is not None else ""
        if not path or not os.path.isfile(path):
            return False
        try:
            ed.close()
            self.ed = ed_mod.Editor(path)
        except Exception:                     # noqa: BLE001
            return False
        self.canvas.set_editor(self.ed)
        try:
            self.btn_compare.setChecked(False)
        except Exception:                     # noqa: BLE001
            pass
        self._ed_mark = 0
        self._ed_inplace = False
        self._after_save = None
        self._sync_history()
        self.canvas.refresh()
        self.status_lbl.setText(f"已放弃未保存修改：{os.path.basename(path)}")
        return True

    def cancel_active_operation(self) -> bool:
        """W224：Esc 第一段——取消画布上正在进行的选区/操作（有则返回 True）。"""
        canvas = getattr(self, "canvas", None)
        if canvas is None:
            return False
        try:
            return bool(canvas.cancel_selection())
        except Exception:                     # noqa: BLE001
            return False

    @property
    def editor(self):
        return self.ed

    def undo(self) -> None:
        if self.ed is None:
            return
        msg = self.ed.undo()
        self.canvas.refresh()
        self._sync_history()
        self.status_lbl.setText(msg or "没有可撤销的操作")

    def redo(self) -> None:
        if self.ed is None:
            return
        msg = self.ed.redo()
        self.canvas.refresh()
        self._sync_history()
        self.status_lbl.setText(msg or "没有可重做的操作")

    def _sync_history(self) -> None:
        if self.ed is None:
            self.btn_undo.setEnabled(False)
            self.btn_redo.setEnabled(False)
            self.lbl_hist.setText("—")
            self._emit_dirty()
            return
        self.btn_undo.setEnabled(self.ed.can_undo)
        self.btn_redo.setEnabled(self.ed.can_redo)
        hist = self.ed.history
        tool = getattr(self, "_tool_name", "裁剪")
        self.lbl_hist.setText(f"已做 {len(hist)} 步 · 当前：{tool}")
        self._emit_dirty()

    def _save(self, *, overwrite: bool) -> None:
        if self.ed is None:
            self.status_lbl.setText("先打开一张图")
            return
        src = self.ed.path or ""
        if overwrite and src:
            path = src
            if not os.path.exists(path):
                path = self._ask_path(save_as=True)
        else:
            path = self._ask_path(save_as=True)
        if not path:
            return
        if os.path.abspath(path) == os.path.abspath(src or "\0"):
            ret = QMessageBox.question(
                self, "覆盖原文件", f"确定覆盖原文件吗？\n{path}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ret != QMessageBox.StandardButton.Yes:
                return
        quality = 95
        self._save_quiet = False
        self._after_save = None
        self._run_save(path, quality)

    def _ask_path(self, *, save_as: bool) -> str:
        src = self.ed.path if self.ed else ""
        base = os.path.basename(src) if src else "image.png"
        stem, ext = os.path.splitext(base)
        ext = ext or ".png"
        path, _ = QFileDialog.getSaveFileName(
            self, "另存为", os.path.join(os.path.dirname(src) or "",
                                        f"{stem}_edited{ext}"),
            "PNG (*.png);;JPEG (*.jpg *.jpeg);;WebP (*.webp);;所有文件 (*)")
        return path

    def _run_save(self, path: str, quality: int) -> None:
        self._worker = SaveWorker(self.ed, path, quality, self)
        self._prog = QProgressDialog("正在保存…", "取消", 0, 100, self)
        self._prog.setWindowTitle("保存")
        self._prog.setWindowModality(Qt.WindowModality.WindowModal)
        self._prog.setAutoClose(False)
        self._worker.progressed.connect(
            lambda n, t: (self._prog.setValue(n), self._prog.setLabelText(t)))
        self._worker.failed.connect(self._on_save_fail)
        self._worker.finished_ok.connect(self._on_save_ok)
        self._prog.canceled.connect(self._worker.cancel)
        self._prog.show()
        self._worker.start()

    def _on_save_ok(self, info: dict) -> None:
        self._prog.setValue(100)
        self._prog.close()
        self._save_quiet = False
        # W224：保存成功 = 新的基线（清脏）；guard/完成 的续行动作在此触发
        self._ed_mark = self._hist_len()
        self._ed_inplace = False
        self._emit_dirty()
        cb = self._after_save
        self._after_save = None
        if callable(cb):
            try:
                cb()
            except Exception:                 # noqa: BLE001
                traceback.print_exc()
        self.status_lbl.setText(
            f"已保存：{info['path']}（{info['width']}×{info['height']}，"
            f"{info['size'] / 1024:.0f} KB）")

    def _on_save_fail(self, msg: str) -> None:
        quiet = getattr(self, "_save_quiet", False)
        self._save_quiet = False
        self._after_save = None
        self._prog.close()
        self.status_lbl.setText("保存失败")
        if not quiet:
            QMessageBox.critical(self, "保存失败", msg)


def QGridLayout0(parent):
    """小工具：返回一个 2 行 3 列的网格布局。"""
    lay = QGridLayout(parent)
    lay.setSpacing(6)
    return lay


class _TitleLabel(QLabel):
    """W134 ③：顶栏标题文本 = **只显示文件名**，中间省略保扩展名。

    用户 15:28 参考图要求标题栏极简：左侧只有文件名（不再带「模式 · 」
    前缀）；``text()`` 返回完整文件名（测试/脚本断言用），画面显示按当前
    宽度中间省略后的文本；tooltip 恒为完整文件名。
    """

    def __init__(self, text: str = ""):
        super().__init__()
        self._file = str(text or "")
        self._full = ""
        self.setObjectName("fileLabel")
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(80)
        self.setToolTip(self._file)
        self._refresh()

    def set_mode_text(self, mode: str) -> None:
        """兼容旧调用：模式已下沉为顶栏分段按钮，标题不再带模式前缀。"""
        return

    def setText(self, text: str) -> None:        # noqa: N802 Qt 命名
        self._file = str(text or "")
        self._refresh()

    def text(self) -> str:
        return self._full

    def _refresh(self) -> None:
        self._full = self._file or "未打开图片"   # W142⑦ §5：空态占位
        self.setToolTip(self._full)
        self._elide()

    def _elide(self) -> None:
        fm = self.fontMetrics()
        avail = max(40, self.width() - 2)
        super().setText(fm.elidedText(
            self._full, Qt.TextElideMode.ElideMiddle, avail))

    def resizeEvent(self, e):                   # noqa: N802
        self._elide()
        super().resizeEvent(e)


class _RecentItem(QFrame):
    """W185：最近打开项（38 缩略图 + 名称 + 元信息；点击打开，hover 高亮）。

    设计真相：design\看图空态优化-2026-12-22\接线清单.md §6。
    hover 用动态属性 hot（QFrame:hover 在子控件铺满时不可靠，沿用空态卡
    eventFilter 的同一思路，只是这里直接由 enter/leave 驱动）。
    """

    def __init__(self, path: str, kind: str, name: str, meta: str,
                 thumb: QPixmap, cb, parent=None):
        super().__init__(parent)
        self._path = path
        self._kind = kind
        self._cb = cb
        self.setObjectName("emptyRecentItem")
        # 3 项 = 760 宽 - 2×12 间距 = 245 上限；小屏（W185 窄屏兜底）可收缩
        self.setFixedHeight(56)
        self.setMinimumWidth(150)
        self.setMaximumWidth(245)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("hot", False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(11, 9, 11, 9)    # 规格 padding 9 11
        lay.setSpacing(10)

        th = QLabel()
        th.setObjectName("emptyRecentThumb")
        th.setFixedSize(38, 38)                 # 缩略图 38×38 r8（圆角在绘制时裁）
        th.setAlignment(Qt.AlignmentFlag.AlignCenter)
        th.setPixmap(thumb)
        lay.addWidget(th)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        nm = QLabel()
        nm.setObjectName("emptyRecentName")
        nm.setMinimumWidth(0)
        nm.setToolTip(path)
        nm.setText(nm.fontMetrics().elidedText(
            name, Qt.TextElideMode.ElideRight, 150))
        mt = QLabel(meta)
        mt.setObjectName("emptyRecentMeta")
        col.addWidget(nm)
        col.addWidget(mt)
        lay.addLayout(col, 1)

    def enterEvent(self, e):                    # noqa: N802
        self._set_hot(True)
        super().enterEvent(e)

    def leaveEvent(self, e):                    # noqa: N802
        self._set_hot(False)
        super().leaveEvent(e)

    def _set_hot(self, on: bool) -> None:
        if self.property("hot") == bool(on):
            return
        self.setProperty("hot", bool(on))
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mouseReleaseEvent(self, e):             # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            try:
                self._cb(self._path, self._kind)
            except Exception:                   # noqa: BLE001
                pass
            e.accept()
            return
        super().mouseReleaseEvent(e)


class _PendingBar(QFrame):
    """W224：未保存守卫浮条（非模态，不抢焦点，不弹模态框）。

    形态：[提示文字] .................. [保存并XX] [放弃并XX] [取消]
    按钮回调由下发方给；点任一按钮后由回调/调用方决定是否 cancel()。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("pendingBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 10, 8)
        lay.setSpacing(8)
        self.lbl = QLabel("")
        self.lbl.setObjectName("pendingLabel")
        lay.addWidget(self.lbl)
        lay.addStretch(1)
        self._btns = []          # [(QPushButton, cb)]
        self._cb = None
        parent_style = parent

    def ask(self, text: str, actions) -> None:
        lay = self.layout()
        while lay.count() > 2:                       # 清掉旧按钮（保留 lbl/stretch）
            it = lay.takeAt(2)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._btns = []
        self._cb = None
        self.lbl.setText(text)
        for label, cb, kind in actions:
            b = QPushButton(label)
            if kind == "primary":
                b.setObjectName("pendingPrimary")
            else:
                b.setObjectName("pendingGhost")
            b.setFixedHeight(30)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(cb)
            lay.addWidget(b)
            self._btns.append((b, cb))
        self.adjustSize()
        self.show()
        self.raise_()
        self._place()

    def cancel(self) -> None:
        self._btns = []
        self.hide()

    def _place(self) -> None:
        par = self.parentWidget()
        if par is None:
            return
        w = min(max(self.sizeHint().width(), 380), max(260, par.width() - 32))
        self.setFixedWidth(w)
        self.adjustSize()
        y = max(44, par.height() - self.height() - 104)
        self.move((par.width() - self.width()) // 2, y)


class MediaWindow(QWidget):
    """「看图 | 编辑」同窗（设计 D1）：右上角分段控件切换，状态互不丢失。

    W105④：无文件启动时它是第一界面（空态 + 「批量处理…」懒加载入口）；
    W105③：初始尺寸夹在屏幕可用区域内，sizeHint 不随图片像素膨胀。
    """

    _IMG_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif",
                ".tiff", ".pdf")

    def __init__(self, path: Optional[str] = None, parent=None,
                 on_batch=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)  # 关闭即销毁，主窗口好回收
        # W109/W110①：普通顶层 QWidget 无窗口底规则会露黑（QWidget 默认
        # 透明 + 窗口 backing 黑），命名后由两套 qss 的 QWidget#mediaWindow
        # 规则给同 QMainWindow 主题底。
        self.setObjectName("mediaWindow")
        self.setWindowTitle("看图 / 编辑")
        self.resize(1280, 860)
        self._geom_clamped = False             # W105③：首次 show 夹屏一次
        self.on_batch = on_batch               # W105④：「批量处理…」懒加载回调
        # W224（方案 B 单画布）：脏状态守卫 / 批量返回恢复 / 胶片条搬运
        self._guard = None
        self._resume = None
        self._restoring = False
        self._strip_edit_bound = False
        self._close_ok = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # W134 ③：顶栏合一（40px 自绘标题栏：logo+模式·文件名 / 看图|编辑 /
        # 批量处理… / ─ □ ✕）。提示文字下沉为首次切换的轻量 toast。
        root.addWidget(self._build_title_bar())
        self._hint_shown = False
        self._custom_frame = False
        self._unreg_theme = _tm_register(self._on_theme_changed)
        self.destroyed.connect(lambda *_: self._unreg_theme())
        self._style_title_bar()

        self.stack = QStackedWidget()
        self.viewer = ImageViewer()
        self.page = EditorPage()
        # W224：编辑态「完成/保存」与脏状态（顶栏 chip）接线
        self.page.dirtyChanged.connect(self._on_dirty_changed)
        self.page.doneClicked.connect(self._done_edit)
        self.page.cancelClicked.connect(self._cancel_edit)
        self.stack.addWidget(self.viewer)      # index 0 = 看图
        self.stack.addWidget(self.page)        # index 1 = 编辑
        self._empty = self._build_empty()      # W105④②：空态（index 2）
        self.stack.addWidget(self._empty)
        root.addWidget(self.stack, 1)
        # W224：未保存守卫（非模态底栏浮条）
        self._guard = _PendingBar(self)
        self._guard.hide()

        # W224：键位收口（窗口级 QShortcut——焦点在面板控件/滑杆里也生效；
        # keyPressEvent 保留同套分支兜底，两处只调同一个方法）
        for _seq, _slot in (
                ("Ctrl+E", self._shortcut_toggle_mode),
                ("Ctrl+B", self._open_batch),
                ("Ctrl+S", self._shortcut_save),
                ("Ctrl+Return", self._done_edit),
                ("Ctrl+Enter", self._done_edit),
                ("Esc", self._escape_key)):
            _sc = QShortcut(QKeySequence(_seq), self)
            _sc.setContext(Qt.ShortcutContext.WindowShortcut)
            _sc.activated.connect(_slot)
            setattr(self, "_sc_" + _seq.replace("+", "_"), _sc)

        self.viewer.openFailed.connect(
            lambda msg: self.lbl_file.setText("打开失败：" + msg))
        # W193：看图窗 Delete 删除到回收站后——同步标题/最近打开/空态
        self.viewer.fileDeleted.connect(self._on_viewer_file_deleted)
        # W196/W206：看图窗内换图（点缩略图 / ←→ / 编辑切回）后路径与标题同步
        self.viewer.fileOpened.connect(self._on_viewer_file_opened)
        self._mode = "view"
        self.path: Optional[str] = None
        self.setAcceptDrops(True)              # W105④②：拖入提示可真拖
        if path:
            self.open(path)
        else:
            self.stack.setCurrentWidget(self._empty)

    # ---- W134 ③：顶栏合一（自绘标题栏 + DWM 扩展帧 + native 兜底） ----

    def _build_title_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("titleBar")
        bar.setFixedHeight(40)
        tb = QHBoxLayout(bar)
        # W186（看图细节优化 §3.1）：40-6=34 正好放分段槽
        tb.setContentsMargins(10, 3, 0, 3)
        tb.setSpacing(0)
        # W134 ③（用户 15:28 参考图）：左侧只有文件名；logo 去掉。
        self.lbl_file = _TitleLabel("未打开图片")   # W142⑦ §5：空态顶栏占位
        tb.addWidget(self.lbl_file)
        # W245/G2：●已保存 / ●未保存 chip 移到顶栏左区、紧跟文件名之后
        # （速览稿 ②③ 布局，不再与文件名分居两端）；间距固定 8px。
        self.lbl_dirty = QLabel("")
        self.lbl_dirty.setObjectName("dirtyChip")
        self.lbl_dirty.setFixedHeight(22)
        self.lbl_dirty.hide()
        tb.addSpacing(8)
        tb.addWidget(self.lbl_dirty)
        tb.addStretch(1)
        # W238/W241：撤掉顶栏「看图|编辑」分段槽与独立「批量」钮——
        # 主题胶囊常驻顶栏；批量 / 编辑入口在看图悬浮条右端（批量 / 编辑），
        # 退出编辑仍走编辑底栏「取消 / 完成」或 Esc。
        from design.theme_switch import ThemeSwitch
        self.theme_switch = ThemeSwitch(self)
        tb.addWidget(self.theme_switch)
        tb.addSpacing(8)
        # W148：关于（品牌单一来源 brand.about_dialog；齿轮菜单同款）
        from brand import PRODUCT_NAME as _PRODUCT_NAME
        self.btn_about = QPushButton("关于")
        self.btn_about.setObjectName("titleAboutBtn")
        # W186：关于不进分段槽，独立动作钮，与分段同一垂直中线
        # W254：用户实拍「关于的白色部分超出到边框」——高 34→30，40 高顶栏里
        # 上下各留 5px，任何主题下都不碰顶栏上缘；背景保持透明（无白块）。
        self.btn_about.setFixedHeight(30)
        self.btn_about.setFlat(True)
        self.btn_about.setToolTip("关于 " + _PRODUCT_NAME)
        self.btn_about.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_about.clicked.connect(self._show_about)
        tb.addWidget(self.btn_about)
        tb.addSpacing(16)              # W186：关于到窗口三键留 16
        # 最右：自绘系统三键（Win11 吸附浮层不做——可选增强，非首版必须）
        self.btn_min = QPushButton("─")
        self.btn_max = QPushButton("□")
        self.btn_close = QPushButton("✕")
        for b, name, tip in (
                (self.btn_min, "titleMinBtn", "最小化"),
                (self.btn_max, "titleMaxBtn", "最大化 / 还原"),
                (self.btn_close, "titleCloseBtn", "关闭")):
            b.setObjectName(name)
            b.setFixedSize(46, 32)
            b.setFlat(True)
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.addWidget(b)
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max)
        self.btn_close.clicked.connect(self.close)
        return bar

    def _show_about(self) -> None:
        """W148：关于页（品牌单一来源 brand.about_dialog）。"""
        from brand import about_dialog
        about_dialog(self).exec()

    def _toggle_max(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, e):                    # noqa: N802
        if e.type() == QEvent.Type.WindowStateChange:
            self.btn_max.setText("❐" if self.isMaximized() else "□")
        elif e.type() == QEvent.Type.WindowActivate:
            # W224：从批量页返回（主窗关掉或切回本窗）→ 恢复离开前状态
            if self._resume and not self._restoring and self.isVisible():
                QTimer.singleShot(0, self._restore_after_batch)
        super().changeEvent(e)

    def closeEvent(self, e) -> None:            # noqa: N802
        """W224：关窗也是未保存守卫的一条路径（脏→浮条，不静默丢修改）。"""
        guard = getattr(self, "_guard", None)
        if (not self._close_ok and guard is not None
                and self._mode == "edit" and self.page.is_dirty()):
            e.ignore()

            def _save_close():
                guard.cancel()
                self.page.save_then(self._do_close)

            def _discard_close():
                guard.cancel()
                self.page.discard_changes()
                self._do_close()

            guard.ask("当前图有未保存修改", [
                ("保存并关闭", _save_close, "primary"),
                ("放弃并关闭", _discard_close, "ghost"),
                ("取消", guard.cancel, "ghost"),
            ])
            self._place_guard()
            return
        super().closeEvent(e)

    def _do_close(self) -> None:
        self._close_ok = True
        self.close()

    def resizeEvent(self, ev) -> None:          # noqa: N802
        super().resizeEvent(ev)
        self._place_guard()
        if self._guard is not None and not self._guard.isVisible():
            try:
                self._guard.adjustSize()
            except Exception:                   # noqa: BLE001
                pass

    def _custom_frame_enabled(self) -> bool:
        try:
            v = QSettings("NkartImageEditor", "NkartImageEditor").value(
                "viewer/custom_titlebar", True)
            return str(v).lower() not in ("0", "false", "no", "off", "")
        except Exception:                       # noqa: BLE001
            return True

    def _apply_custom_frame(self) -> None:
        """showEvent 首次：去掉系统标题栏（自绘单行）；失败静默。"""
        if self._custom_frame or sys.platform != "win32":
            return
        if not self._custom_frame_enabled():
            return
        from PySide6.QtWidgets import QApplication
        if QApplication.platformName() in ("offscreen", "minimal"):
            return                              # 离屏测试不动真实窗口样式
        try:
            import title_frame
            from design import theme_manager as _tm
            col = _tm.modules().COLORS
            bg = col.get("bg-card") or col.get("bg-base") or "#161a22"
            ok = title_frame.enable(int(self.winId()), bg,
                                    _tm.current() != _tm.LIGHT)
            self._custom_frame = bool(ok)
        except Exception:                       # noqa: BLE001
            self._custom_frame = False

    def _hit_test(self, pt) -> int:
        """窗口内坐标 → HT*（按钮区 HTCLIENT，其他标题区 HTCAPTION）。"""
        import title_frame
        rects = []
        for b in (self.theme_switch,
                  self.btn_min, self.btn_max, self.btn_close,
                  # W162 修（Chief 方案1）：关于按钮曾漏出透传名单，标题区
                  # y<40 被判 HTCAPTION → 光标进按钮只收 WM_NCMOUSEMOVE，
                  # Qt 客户区零事件（hover/点击全死，点下去变成拖窗口）。
                  self.btn_about):
            if not b.isVisible():
                continue
            p = b.mapTo(self, QPoint(0, 0))
            rects.append((p.x(), p.y(), b.width(), b.height()))
        ht = title_frame.hit_test_rect(
            pt.x(), pt.y(), self.width(), self.height(),
            self.isMaximized(), rects)
        return ht

    def nativeEvent(self, eventType, message):   # noqa: N802
        if sys.platform == "win32" and self._custom_frame \
                and bytes(eventType) == b"windows_generic_MSG":
            try:
                import ctypes.wintypes as wt
                import title_frame
                msg = wt.MSG.from_address(int(message))
                if msg.message == title_frame.WM_NCCALCSIZE and msg.wParam:
                    if title_frame.nccalc_maximized(int(self.winId()),
                                                    msg.lParam):
                        return True, 0
                elif msg.message == title_frame.WM_NCHITTEST:
                    # W131 修复：lParam 是物理屏幕像素，必须先按 DPI 换算成
                    # 客户区逻辑坐标；旧代码把它当 Qt 逻辑坐标喂给 mapFromGlobal，
                    # 在 150%/200% 缩放下坐标被放大 → 整个窗被误判成缩放边框/标题栏，
                    # 鼠标点击与拖拽全部失灵（用户反馈「根本无法使用」）。
                    x, y = title_frame.client_point(int(self.winId()), msg.lParam)
                    return True, self._hit_test(QPoint(x, y))
            except Exception:                   # noqa: BLE001
                pass
        return super().nativeEvent(eventType, message)

    def _on_theme_changed(self) -> None:
        """W134 ③：主题切换 → 标题栏令牌 + DWM 配色 + 分段选中态重建。"""
        try:
            self._style_title_bar()
            # W238：切主题后重刷保存状态 chip（避免沿用上一主题的 warn 色）
            self._update_dirty_chip()
            # W142⑦：空态卡/图标随主题重建（原三竖排按钮也是静态 QSS，
            # 新版把色板集中到 _style_empty，切换时必须重挂）
            if getattr(self, "_empty_root", None) is not None:
                self._style_empty()
                self._paint_empty_icons()
                self._paint_empty_brand()      # W185：浅/深定稿竖版 lockup 配对
            # W174：调色面板数值列的颜色是内联样式，切主题后须按新令牌重刷
            if getattr(self.page, "_adj_value_lbls", None):
                self.page._sync_adjust_value_labels()
            # W197：工具列/方向钮图标按新主题令牌重画
            self.page.restyle()
            if self._custom_frame and sys.platform == "win32":
                import title_frame
                from design import theme_manager as _tm
                col = _tm.modules().COLORS
                title_frame.set_colors(
                    int(self.winId()),
                    col.get("bg-card") or col.get("bg-base") or "#161a22",
                    _tm.current() != _tm.LIGHT)
        except Exception:                       # noqa: BLE001
            pass

    def _style_title_bar(self) -> None:
        from design import theme_manager as _tm
        col = _tm.modules().COLORS
        card = col.get("bg-card", "#161a22")
        fg = col.get("fg-strong") or col.get("fg-1") or "#e6e9ef"
        fg2 = col.get("fg-2", "#a0a6b2")
        brand = col.get("brand", "#4a9eff")
        # W186（看图细节优化 §2）：统一分段模板的令牌——浅灰槽底 + 实心 brand 白字
        sunken = col.get("bg-sunken", "#0d1016")
        fg_muted = col.get("fg-muted", fg2)
        input_hover = col.get("bg-input-hover", "#232a36")
        brand_hover = col.get("brand-hover", brand)
        brand_pressed = col.get("brand-pressed", brand_hover)
        # 深色：brand-soft 是浅色文字、brand-ghost 是浅洗底；浅色相反
        soft = col.get("brand-ghost") or col.get("brand-soft") or "#1a2246"
        line = col.get("line", "#2a3140")
        _tb = self.findChild(QWidget, "titleBar")
        _tb.setStyleSheet(
            "QWidget#titleBar{background:%s; border:none;}"
            % card)
        # W254（用户实拍顶栏上缘出现灰条 + 关于白底像「溢出」）：顶栏背景不能
        # 只靠 QSS —— 同时用 WA_StyledBackground + 调色板 Window 色 + 自动填充
        # 兜底，保证 40px 整块（含顶边）都是 bg-card，子控件不再被误看成越界。
        _tb.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        _tb.setAutoFillBackground(True)
        _pal = _tb.palette()
        _pal.setColor(QPalette.ColorRole.Window, QColor(card))
        _tb.setPalette(_pal)
        self.lbl_file.setStyleSheet(
            "QLabel#fileLabel{color:%s; background:transparent;"
            " font-size:13px;}" % fg)
        # W238：顶栏主题胶囊（自绘，随 theme_manager 监听刷新，无需在此设 QSS）
        # W238：编辑态 ●未保存 / ●已保存 chip —— 对齐设计稿：小圆角矩形 r8
        # （不再是全圆胶囊），未保存橙系 / 已保存绿系，浅深双主题按稿取色。
        chip_bg = col.get("chip-warn-bg", sunken)
        chip_fg = col.get("chip-warn-fg", fg2)
        chip_ok_bg = col.get("chip-ok-bg", sunken)
        chip_ok_fg = col.get("chip-ok-fg", fg2)
        light = _tm.current() == _tm.LIGHT
        if light:
            chip_bg, chip_fg = "#fff3e6", "#b45309"
            chip_border = "#f5d9b8"
        else:
            chip_bg, chip_fg = "#3a2c17", "#fbbf24"
            chip_border = "#57401f"
        self.lbl_dirty.setStyleSheet(
            "QLabel#dirtyChip{color:%s; background:%s; border:1px solid %s;"
            " border-radius:8px; padding:1px 9px; font-size:11px;}"
            % (chip_fg, chip_bg, chip_border))
        self._chip_ok_qss = (
            "QLabel#dirtyChip{color:%s; background:%s; border:1px solid %s;"
            " border-radius:8px; padding:1px 9px; font-size:11px;}"
            % (chip_ok_fg, chip_ok_bg, line))
        # W259 P1-4：顶栏钮样式收口到 design.titlebar（与批量页同一套函数；
        # 关于钮用 ghost 小档 30/r6/padding 0 10/fs13，底色透明，不再白块）
        from design.titlebar import apply_titlebar_button
        apply_titlebar_button(self.btn_about, col, "ghost")
        # W186：最小化/最大化保持 46×32 不动（窗口三键）
        for b in (self.btn_min, self.btn_max):
            apply_titlebar_button(b, col, "win")
        apply_titlebar_button(self.btn_close, col, "close")

    @staticmethod
    def _seg_qss(sunken: str, fg_muted: str, fg: str, input_hover: str,
                 brand: str, brand_hover: str, brand_pressed: str) -> str:
        # W186（看图细节优化 §2/§5.1）：统一分段模板——浅灰槽底 + 选中实心
        # brand 白字 + 去描边；槽高 34、段 54×28、13px（未选 400 / 选中 700）。
        # QSS 的 min/max 宽高优先于 setFixedSize，这里直接锁尺寸。
        return (
            "QFrame#segTrack{background:%s; border:none; border-radius:9px;}"
            "QPushButton#segBtn{background:transparent; color:%s; border:none;"
            " border-radius:6px; padding:0px; font-size:13px; font-weight:400;"
            " min-width:54px; max-width:54px;"
            " min-height:28px; max-height:28px;}"
            "QPushButton#segBtn:hover{background:%s; color:%s;}"
            "QPushButton#segBtn:checked{background:%s; color:#ffffff;"
            " font-weight:700;}"
            "QPushButton#segBtn:checked:hover{background:%s;}"
            "QPushButton#segBtn:checked:pressed{background:%s;}"
            % (sunken, fg_muted, input_hover, fg, brand,
               brand_hover, brand_pressed))

    def _maybe_show_mode_hint(self) -> None:
        """提示文字移出顶栏：首次切换模式时轻量 toast 一次。"""
        if self._hint_shown:
            return
        self._hint_shown = True
        try:
            QToolTip.showText(
                self.theme_switch.mapToGlobal(QPoint(0, self.theme_switch.height())),
                "看图保留视口 · 编辑保留撤销栈", self.theme_switch)
        except Exception:                       # noqa: BLE001
            pass

    # ---- W105④：空态 / 批量入口 / 拖放 ----
    # W185（看图空态方案 A · 用户 09:56 确认「方案A」+ 做最近打开 + 绑 3 快捷键）：
    # 竖版 lockup 140px → 标题 22/700 → 760 宽拖放卡（唯一实心主 CTA「选择图片」）
    # → 两个幽灵次入口（打开文件夹 / 批量处理，各占半行）→ 最近打开（无历史整块隐藏）。
    # 设计真相：design\看图空态优化-2026-12-22\（总览.md / 接线清单.md / 看图空态.html）。
    # 只改空态页：不碰拖放/打开回调、不新增色板（全部 theme_manager 既有令牌）。
    _RECENT_KEY = "recent/open"
    _RECENT_MAX = 5          # 存储条数上限
    _RECENT_SHOW = 3         # 空态展示条数（设计稿 3 项）

    @staticmethod
    def _recent_settings() -> QSettings:
        """W185：最近打开存储（与 _custom_frame_enabled 同一 QSettings 作用域）。"""
        return QSettings("NkartImageEditor", "NkartImageEditor")

    def _recent_load(self) -> list:
        """W185：读最近打开（JSON 列表 [{path, kind, ts}]），过滤已不存在的路径。"""
        import json
        try:
            raw = self._recent_settings().value(self._RECENT_KEY, "")
        except Exception:                       # noqa: BLE001
            return []
        items = []
        try:
            data = json.loads(str(raw)) if raw else []
        except Exception:                       # noqa: BLE001
            data = []
        for it in data if isinstance(data, list) else []:
            if not isinstance(it, dict):
                continue
            p = str(it.get("path", ""))
            if not p or not os.path.exists(p):
                continue
            items.append({"path": p, "kind": str(it.get("kind", "file")),
                          "ts": it.get("ts", 0)})
        return items

    def _recent_save(self, items: list) -> None:
        """W185：写最近打开（JSON 字符串，最多 _RECENT_MAX 条）。"""
        import json
        try:
            s = self._recent_settings()
            s.setValue(self._RECENT_KEY, json.dumps(
                items[:self._RECENT_MAX], ensure_ascii=False))
            s.sync()
        except Exception:                       # noqa: BLE001
            pass

    def _recent_record(self, path: str, kind: str = "file") -> None:
        """W185：记录一次打开（去重置顶，上限 5；只存路径/类型/时间戳）。"""
        import time
        if not path:
            return
        try:
            p = os.path.abspath(path)
        except Exception:                       # noqa: BLE001
            return
        items = [it for it in self._recent_load() if it.get("path") != p]
        items.insert(0, {"path": p, "kind": kind, "ts": int(time.time())})
        self._recent_save(items)

    def _recent_remove(self, path: str) -> None:
        """W193：删除到回收站后把该路径从最近打开里剔除。"""
        if not path:
            return
        try:
            p = os.path.abspath(path)
        except Exception:                       # noqa: BLE001
            return
        items = [it for it in self._recent_load() if it.get("path") != p]
        self._recent_save(items)

    @staticmethod
    def _recent_meta(path: str, kind: str) -> str:
        """W185：元信息 11px @fg-muted——文件夹=张数 · 日期；文件=修改日期。"""
        import datetime
        try:
            day = datetime.datetime.fromtimestamp(
                os.path.getmtime(path)).strftime("%Y-%m-%d")
        except OSError:
            day = ""
        if kind == "folder":
            try:
                exts = MediaWindow._IMG_EXT
                n = sum(1 for x in os.listdir(path)
                        if os.path.splitext(x)[1].lower() in exts)
                return ("%d 张 · %s" % (n, day)) if day else ("%d 张" % n)
            except OSError:
                return "文件夹"
        return day or "图片"

    @staticmethod
    def _recent_thumb(path: str, kind: str, size: int = 38) -> QPixmap:
        """W185：38×38 圆角缩略图；文件夹用线性 folder 图标；读不出给纯底色块。"""
        from design import theme_manager as _tm
        col = _tm.modules().COLORS
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, size, size), 8, 8)
        p.setClipPath(clip)
        if kind == "folder":
            c = QColor(col.get("fg-muted", "#6b7488"))
            p.translate((size - 20) / 2, (size - 20) / 2)
            p.scale(20 / 24, 20 / 24)
            p.setPen(QPen(c, 1.7, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            fp = QPainterPath()
            fp.moveTo(3, 7)
            fp.quadTo(3, 5, 5, 5)
            fp.lineTo(9, 5)
            fp.lineTo(11, 7)
            fp.lineTo(19, 7)
            fp.quadTo(21, 7, 21, 9)
            fp.lineTo(21, 17)
            fp.quadTo(21, 19, 19, 19)
            fp.lineTo(5, 19)
            fp.quadTo(3, 19, 3, 17)
            fp.closeSubpath()
            p.drawPath(fp)
        else:
            src = QPixmap(path)
            if not src.isNull():
                src = src.scaled(
                    size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation)
                p.drawPixmap(0, 0, src.copy(max(0, (src.width() - size) // 2),
                                            max(0, (src.height() - size) // 2),
                                            size, size))
            else:
                p.fillRect(0, 0, size, size,
                           QColor(col.get("brand-ghost", "#eef0fd")))
        p.end()
        return pm

    def _on_recent_activated(self, path: str, kind: str) -> None:
        """W185：最近项点击——文件走 open()，文件夹走 _open_folder()（复用既有）。"""
        if not os.path.exists(path):
            QMessageBox.information(self, "文件已不存在",
                                    "「%s」已不存在。" % path)
            return
        if kind == "folder":
            self._open_folder(path)
        else:
            self.open(path)

    def _build_empty_recent(self) -> Optional[QWidget]:
        """W185：最近打开块（无历史返回 None → 整块隐藏、不留空位）。"""
        items = self._recent_load()[:self._RECENT_SHOW]
        if not items:
            return None
        box = QWidget()
        box.setObjectName("emptyRecentBlock")
        box.setFixedWidth(760)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(10)
        h = QLabel("最近打开")
        h.setObjectName("emptyRecentTitle")
        head.addWidget(h)
        ln = QFrame()
        ln.setObjectName("emptyRecentLine")
        ln.setFixedHeight(1)
        ln.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        head.addWidget(ln, 1, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(head)
        lay.addSpacing(10)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        for it in items:
            p = it["path"]
            kind = it.get("kind", "file")
            name = os.path.basename(os.path.normpath(p)) or p
            row.addWidget(_RecentItem(
                p, kind, name, self._recent_meta(p, kind),
                self._recent_thumb(p, kind), self._on_recent_activated), 1)
        row.addStretch(1)
        lay.addLayout(row)
        return box

    def _empty_btn(self, name: str, text: str, kbd: str, cb,
                   primary: bool = False, icon: str = "") -> QPushButton:
        """W185：空态入口按钮（内嵌 文本 / 18px 图标 / kbd 芯片）。

        子控件一律 WA_TransparentForMouseEvents，点击/悬停落到按钮本体。
        QPushButton 的 sizeHint 只认自己的 text()，不认自定义子布局——这里
        text 为空，主钮会被压到 80px 宽把「选择图片」截断，故最终最小宽在
        _style_empty 里按布局 sizeHint 回填（见 _refit_empty_btns）。
        """
        btn = QPushButton()
        btn.setObjectName(name)
        btn.setProperty("emptyBtnText", text)     # 测试取文案（子 QLabel 无 text() 聚合）
        btn.setToolTip("%s（%s）" % (text, kbd))
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(btn)
        pad = 24 if primary else 16
        lay.setContentsMargins(pad, 0, pad, 0)
        lay.setSpacing(10)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if icon:
            ic = QLabel()
            ic.setObjectName("emptyBtnIcon")
            ic.setFixedSize(18, 18)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ic.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self._empty_icon_labels.append((ic, icon, 18, 18))
            lay.addWidget(ic)
        tx = QLabel(text)
        tx.setObjectName("emptyBtnText")
        tx.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(tx)
        kb = QLabel(kbd)
        kb.setObjectName("emptyBtnKbd")
        kb.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(kb)
        btn.clicked.connect(cb)
        return btn

    def _build_empty(self) -> QWidget:
        from design import theme_manager as _tm
        col = _tm.modules().COLORS
        root = QFrame()
        root.setObjectName("emptyRoot")
        root.setProperty("dropActive", False)
        self._empty_root = root
        v = QVBoxLayout(root)
        v.setContentsMargins(40, 34, 40, 34)   # 规格 padding 34 40
        v.setSpacing(0)
        v.addStretch(1)                         # 垂直居中

        # 1) 品牌锚点：定稿竖版 lockup（浅/深配对），副标在图内不再排文本行
        self._empty_brand = QLabel()
        self._empty_brand.setObjectName("emptyBrand")
        self._empty_brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_brand.setStyleSheet("background:transparent;")
        v.addWidget(self._empty_brand, 0, Qt.AlignmentFlag.AlignHCenter)
        v.addSpacing(14)

        # 2) 页面标题 22/700 + 副标 13（上距 6）
        t = QLabel("开始处理图片")
        t.setObjectName("emptyHeadT")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)
        v.addSpacing(6)
        s = QLabel("看图、编辑、批量处理，都从这里开始")
        s.setObjectName("emptyHeadS")
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(s)
        v.addSpacing(22)

        # 3) 唯一拖放卡：760 宽 / r16 / 2px 虚线 @line-input + 柔影
        self._empty_icon_labels = []
        drop = QFrame()
        drop.setObjectName("emptyDropFrame")
        drop.setProperty("hot", False)
        drop.setProperty("dropActive", False)
        drop.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        drop.setFixedWidth(760)
        self._empty_drop = drop
        lay = QVBoxLayout(drop)
        lay.setContentsMargins(28, 22, 28, 24)  # 规格内距 22 28 24
        lay.setSpacing(0)
        lay.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        ico = QLabel()
        ico.setObjectName("emptyDropIcon")
        ico.setFixedSize(56, 56)
        ico.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_icon_labels.append((ico, "upload", 56, 28))
        lay.addWidget(ico, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(12)

        brand_ink = col.get("brand-ink") or col.get("brand-soft") or "#3a48c2"
        muted_c = col.get("fg-muted", "#6b7488")
        eyebrow = QLabel(
            '<span style="color:%s; font-weight:600;">打开图片</span>'
            ' <span style="color:%s;">支持 JPG · PNG · WebP · PDF</span>'
            % (brand_ink, muted_c))
        eyebrow.setObjectName("emptyDropEyebrow")
        eyebrow.setTextFormat(Qt.TextFormat.RichText)
        eyebrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(eyebrow)
        lay.addSpacing(4)

        dt = QLabel("拖放图片或文件夹到这里")
        dt.setObjectName("emptyDropTitle")
        dt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(dt)
        lay.addSpacing(6)

        dsub = QLabel(
            '把图片或文件夹 <span style="color:%s; font-weight:600;">'
            '拖到窗口任意位置</span>，松开鼠标即可' % brand_ink)
        dsub.setObjectName("emptyDropSub")
        dsub.setTextFormat(Qt.TextFormat.RichText)
        dsub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(dsub)
        lay.addSpacing(16)

        primary = self._empty_btn(
            "emptyCardBtnPrimary", "选择图片", "Ctrl O", self._pick_file,
            primary=True)
        lay.addWidget(primary, 0, Qt.AlignmentFlag.AlignHCenter)
        drop.installEventFilter(self)
        # 设计稿柔影（浅 34/0,10/16,24,40,38；深 26/0,8/黑150）在 _style_empty 按主题调
        self._empty_shadow = QGraphicsDropShadowEffect(drop)
        drop.setGraphicsEffect(self._empty_shadow)
        v.addWidget(drop, 0, Qt.AlignmentFlag.AlignHCenter)
        v.addSpacing(14)

        # 4) 两个幽灵次入口（各占一半，间距 14，整行 760 宽）
        alt = QWidget()
        alt.setObjectName("emptyAltRow")
        alt.setFixedWidth(760)
        alt_lay = QHBoxLayout(alt)
        alt_lay.setContentsMargins(0, 0, 0, 0)
        alt_lay.setSpacing(14)
        b_folder = self._empty_btn(
            "emptyCardBtn", "打开文件夹", "Ctrl Shift O", self._pick_folder,
            icon="folder")
        b_batch = self._empty_btn(
            "emptyCardBtn", "批量处理", "Ctrl B", self._open_batch,
            icon="sliders")
        alt_lay.addWidget(b_folder, 1)
        alt_lay.addWidget(b_batch, 1)
        self._empty_alt = alt
        # W131 入口接线保留：review\w131_red_green.py 静态断言 "btn_empty_batch"
        self.btn_empty_batch = b_batch
        v.addWidget(alt, 0, Qt.AlignmentFlag.AlignHCenter)

        # 5) 最近打开（用户 09:56 确认要做）：无历史整块隐藏（不建标题不留空位）
        recent = self._build_empty_recent()
        self._empty_recent_block = recent
        if recent is not None:
            v.addSpacing(20)
            v.addWidget(recent, 0, Qt.AlignmentFlag.AlignHCenter)

        v.addStretch(1)

        # 6) 快捷键（用户 09:56 确认绑定 3 键）：挂空态页，页面切走即不触发
        self._empty_shortcuts = {}
        for key, cb in (("Ctrl+O", self._pick_file),
                        ("Ctrl+Shift+O", self._pick_folder),
                        ("Ctrl+B", self._open_batch)):
            sc = QShortcut(QKeySequence(key), root)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(cb)
            self._empty_shortcuts[key] = sc

        self._style_empty()
        self._paint_empty_brand()
        self._paint_empty_icons()
        return root

    def eventFilter(self, obj, event):          # noqa: N802
        if isinstance(obj, QFrame) and obj.objectName() == "emptyDropFrame":
            et = event.type()
            if et == QEvent.Type.Enter:
                self._set_drop_hot(obj, True)
            elif et == QEvent.Type.Leave:
                # 指针移入卡内子控件（按钮等）也会触发父卡 Leave——
                # 此时不落回，避免悬浮抖动；离开整卡才落回。
                from PySide6.QtWidgets import QApplication
                w = QApplication.widgetAt(QCursor.pos())
                if w is None or not (w is obj or obj.isAncestorOf(w)):
                    self._set_drop_hot(obj, False)
        return super().eventFilter(obj, event)

    def _set_drop_hot(self, drop: QFrame, on: bool) -> None:
        """W185：拖放卡 hover 高亮（动态属性 hot + polish）。"""
        if drop.property("hot") == bool(on):
            return
        drop.setProperty("hot", bool(on))
        drop.style().unpolish(drop)
        drop.style().polish(drop)
        drop.update()

    def _paint_empty_brand(self) -> None:
        """W185：空态品牌锚点——定稿竖版 lockup（浅/深配对图），高 140。"""
        lbl = getattr(self, "_empty_brand", None)
        if lbl is None:
            return
        from design import theme_manager as _tm
        from brand import asset_path
        light = _tm.current() == _tm.LIGHT
        name = "lockup-v-light.png" if light else "lockup-v-dark.png"
        pm = QPixmap(asset_path("assets", "brand", name))
        if pm.isNull():
            lbl.setPixmap(QPixmap())
            lbl.setText("轻识")
            return
        pm = pm.scaledToHeight(140, Qt.TransformationMode.SmoothTransformation)
        lbl.setPixmap(pm)
        lbl.setFixedSize(pm.width(), pm.height())

    def _style_empty(self) -> None:
        """W185：空态方案 A QSS——令牌全走 theme_manager，深浅双主题随切。"""
        from design import theme_manager as _tm
        col = _tm.modules().COLORS
        light = _tm.current() == _tm.LIGHT
        fg_s = col.get("fg-strong", "#14161c")
        fg2 = col.get("fg-2", "#4f5869")
        muted = col.get("fg-muted", "#6b7488")
        fg = col.get("fg", "#242a35")
        card_bg = col.get("bg-card", "#ffffff")
        line = col.get("line", "#e3e6ec")
        line_in = col.get("line-input", "#c9cfd9")
        raise_ = col.get("bg-raise", "#f4f6f9")
        sel = col.get("bg-sel") or col.get("field-bg") or raise_
        brand = col.get("brand", "#4553d6")
        brand_h = col.get("brand-hover", brand)
        brand_p = col.get("brand-pressed", brand_h)
        brand_ink = col.get("brand-ink") or col.get("brand-soft") or "#3a48c2"
        field_bg = col.get("field-bg") or raise_
        # 浅 brand-soft / 深 brand-ghost（深色 brand-soft 是亮色文字令牌，做底过曝）
        soft = (col.get("brand-soft") or "#eef0fd") if light else \
            (col.get("brand-ghost") or col.get("brand-raise") or raise_)
        base = col.get("bg-base", "#eef0f4")
        canvas_hi = col.get("bg-canvas-hi")
        if light and canvas_hi:
            bg_rule = ("QFrame#emptyRoot{background:qradialgradient("
                       "cx:0.5, cy:0.14, radius:0.9, stop:0 %s, stop:1 %s);}"
                       % (canvas_hi, base))
        else:
            bg_rule = "QFrame#emptyRoot{background:%s;}" % base
        root = getattr(self, "_empty_root", None)
        if root is None:
            return
        # 注：Qt 盒模型——min-height 是内容盒；主钮无边框 44 写 44，次钮
        # 带 1px 边框 → min-height 写 40 实高 42（沿用旧空态 QSS 实测注释）。
        root.setStyleSheet(
            bg_rule + """
QLabel#emptyBrand{background:transparent;}
QLabel#emptyHeadT{font-size:22px; font-weight:700; color:%(fg_s)s; background:transparent;}
QLabel#emptyHeadS{font-size:13px; color:%(fg2)s; background:transparent;}
QFrame#emptyDropFrame{background:%(card_bg)s; border:2px dashed %(line_in)s; border-radius:16px;}
QLabel#emptyDropIcon{background:%(soft)s; border-radius:16px;}
QLabel#emptyDropEyebrow{font-size:11.5px; background:transparent;}
QLabel#emptyDropTitle{font-size:19px; font-weight:600; color:%(fg_s)s; background:transparent;}
QLabel#emptyDropSub{font-size:12.5px; color:%(fg2)s; background:transparent;}
QFrame#emptyDropFrame[hot="true"], QFrame#emptyDropFrame[dropActive="true"]{border:2px solid %(brand)s; background:%(soft)s;}
QFrame#emptyDropFrame[hot="true"] QLabel#emptyDropIcon, QFrame#emptyDropFrame[dropActive="true"] QLabel#emptyDropIcon{background:%(card_bg)s;}
QPushButton#emptyCardBtnPrimary{min-height:44px; padding:0 24px; border:none; border-radius:12px; background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 %(brand_h)s, stop:1 %(brand)s);}
QPushButton#emptyCardBtnPrimary:hover{background:qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 %(brand)s, stop:1 %(brand_h)s);}
QPushButton#emptyCardBtnPrimary:pressed{background:%(brand_p)s;}
QLabel#emptyBtnText{background:transparent;}
QPushButton#emptyCardBtnPrimary QLabel#emptyBtnText{color:#ffffff; font-size:14px; font-weight:600;}
QPushButton#emptyCardBtnPrimary QLabel#emptyBtnKbd{background:rgba(255,255,255,46); color:#ffffff; font-size:11px; font-weight:500; border-radius:6px; padding:4px 6px;}
QPushButton#emptyCardBtn{min-height:40px; padding:0 16px; border:1px solid %(line)s; border-radius:12px; background:transparent;}
QPushButton#emptyCardBtn:hover{background:%(soft)s; border-color:%(brand_ink)s;}
QPushButton#emptyCardBtn:pressed{background:%(sel)s;}
QPushButton#emptyCardBtn QLabel#emptyBtnText{background:transparent; color:%(fg)s; font-size:13.5px; font-weight:500;}
QPushButton#emptyCardBtn:hover QLabel#emptyBtnText{color:%(brand_ink)s;}
QPushButton#emptyCardBtn QLabel#emptyBtnKbd{background:%(field_bg)s; color:%(muted)s; font-size:11px; font-weight:500; border-radius:6px; padding:4px 6px;}
QWidget#emptyAltRow{background:transparent;}
QWidget#emptyRecentBlock{background:transparent;}
QLabel#emptyRecentTitle{font-size:12px; font-weight:500; color:%(muted)s; background:transparent;}
QFrame#emptyRecentLine{background:%(line)s; border:none;}
QFrame#emptyRecentItem{background:%(card_bg)s; border:1px solid %(line)s; border-radius:12px;}
QFrame#emptyRecentItem[hot="true"]{border-color:%(brand_ink)s; background:%(soft)s;}
QLabel#emptyRecentName{font-size:12.5px; color:%(fg)s; background:transparent;}
QLabel#emptyRecentMeta{font-size:11px; color:%(muted)s; background:transparent;}
""" % {"fg_s": fg_s, "fg2": fg2, "muted": muted, "fg": fg,
           "card_bg": card_bg, "line": line, "line_in": line_in,
           "sel": sel, "brand": brand, "brand_h": brand_h,
           "brand_p": brand_p, "brand_ink": brand_ink,
           "soft": soft, "field_bg": field_bg})
        # 拖放卡柔影按主题（浅 34/0,10/16,24,40,38；深 26/0,8/黑 150）
        sh = getattr(self, "_empty_shadow", None)
        if sh is not None:
            if light:
                sh.setBlurRadius(34)
                sh.setOffset(0, 10)
                sh.setColor(QColor(16, 24, 40, 38))
            else:
                sh.setBlurRadius(26)
                sh.setOffset(0, 8)
                sh.setColor(QColor(0, 0, 0, 150))
        self._refit_empty_btns()

    def _refit_empty_btns(self) -> None:
        """W185：按子布局提示回填空态按钮最小宽（抗「选择图片」被截断）。

        QPushButton::sizeHint 只看 text()（这里为空 → 80px），不认自定义布局。
        字体由 QSS 给，必须先 ensurePolished 再量，主题切换时重算。
        """
        root = getattr(self, "_empty_root", None)
        if root is None:
            return
        for b in root.findChildren(QPushButton):
            if b.objectName() not in ("emptyCardBtnPrimary", "emptyCardBtn"):
                continue
            b.ensurePolished()
            for lb in b.findChildren(QLabel):
                lb.ensurePolished()
            lay = b.layout()
            if lay is not None:
                b.setMinimumWidth(lay.sizeHint().width())

    def _paint_empty_icons(self) -> None:
        """W185：线性图标（禁 emoji、非 Unicode 字符）——56px 拖放图标 / 18px 入口图标。"""
        from design import theme_manager as _tm
        col = _tm.modules().COLORS
        light = _tm.current() == _tm.LIGHT
        if light:
            ink = col.get("brand-ink") or col.get("brand-soft") or "#3a48c2"
            btn_ink = col.get("fg-muted", "#6b7488")
        else:
            ink = col.get("brand-soft") or "#97a5ff"
            btn_ink = col.get("fg-muted", "#8b93a5")
        for entry in getattr(self, "_empty_icon_labels", []):
            try:
                ico, kind, box, glyph = entry
            except (ValueError, TypeError):
                continue
            c = QColor(btn_ink if box <= 20 else ink)
            pm = QPixmap(box, box)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.setPen(QPen(c, 1.7, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.translate((box - glyph) / 2, (box - glyph) / 2)
            p.scale(glyph / 24, glyph / 24)     # viewBox 24 → glyph px
            path = QPainterPath()
            if kind == "image":
                path.addRoundedRect(QRectF(3, 4, 18, 16), 2, 2)
                path.addEllipse(QPointF(8.5, 9.5), 1.5, 1.5)
                path.moveTo(21, 16)
                path.lineTo(16, 11)
                path.lineTo(10, 17)
            elif kind == "upload":
                path.moveTo(12, 15)
                path.lineTo(12, 4)
                path.moveTo(7, 9)
                path.lineTo(12, 4)
                path.lineTo(17, 9)
                path.moveTo(5, 16)
                path.lineTo(5, 19)
                path.lineTo(19, 19)
                path.lineTo(19, 16)
            elif kind == "folder":
                path.moveTo(3, 7)
                path.quadTo(3, 5, 5, 5)
                path.lineTo(9, 5)
                path.lineTo(11, 7)
                path.lineTo(19, 7)
                path.quadTo(21, 7, 21, 9)
                path.lineTo(21, 17)
                path.quadTo(21, 19, 19, 19)
                path.lineTo(5, 19)
                path.quadTo(3, 19, 3, 17)
                path.closeSubpath()
            else:                               # sliders
                path.moveTo(4, 7)
                path.lineTo(20, 7)
                path.moveTo(4, 12)
                path.lineTo(20, 12)
                path.moveTo(4, 17)
                path.lineTo(14, 17)
                path.addEllipse(QPointF(18, 17), 2.4, 2.4)
            p.drawPath(path)
            p.end()
            ico.setPixmap(pm)

    def _pick_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "打开图片", "",
            "图片 (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff)"
            ";;PDF (*.pdf);;所有文件 (*.*)")
        if path:
            self.open(path)

    def _pick_folder(self):
        """W123-④：空态次按钮——选整个文件夹。"""
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if folder:
            self._open_folder(folder)

    def _open_folder(self, folder: str):
        """W123-④：打开文件夹——取第一张图片交给看图窗。

        看图窗的胶片条本来就是「同目录全图」，所以这里只要打开第一张，
        用户就能用胶片条 / ←→ 在整个文件夹里翻。
        """
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            names = []
        imgs = [os.path.join(folder, n) for n in names
                if os.path.splitext(n)[1].lower() in self._IMG_EXT]
        if not imgs:
            QMessageBox.information(
                self, "这个文件夹里没有图片",
                "「%s」里没有找到可打开的图片。" % folder)
            return
        self.open(imgs[0], record=False)
        self._recent_record(folder, "folder")   # W185：最近打开记文件夹（不记首张图）

    def _accept_url(self, path: str) -> bool:
        """W123-④：拖放目标可以是图片，也可以是整个文件夹。"""
        if not path:
            return False
        if os.path.isdir(path):
            return True
        return os.path.splitext(path)[1].lower() in self._IMG_EXT

    def _open_batch(self):
        """W224：批量入口（顶栏描边钮 / Ctrl+B）——编辑态有未保存改动先拦截。"""
        if self._mode == "edit" and self.page.is_dirty():
            self._ask_save_guard("当前图有未保存修改", "保存并批量",
                                 "放弃并批量", self._enter_batch)
            return
        self._enter_batch()

    def _enter_batch(self):
        """W224：记下离开前状态 → 调 on_batch；返回（窗口激活/显示）时恢复。"""
        self._guard.cancel() if self._guard is not None else None
        self._resume = {
            "mode": self._mode,
            "path": self._current_path(),
            "scroll": self._strip_scroll_value(),
        }
        if callable(self.on_batch):
            self.on_batch()

    def _strip_scroll_value(self) -> int:
        try:
            return int(self.viewer.strip._scroll.horizontalScrollBar().value())
        except Exception:                         # noqa: BLE001
            return 0

    def _restore_after_batch(self) -> None:
        """W224：从批量页返回时回到离开前的状态（看图/编辑 + 当前图 + 胶片条位置）。"""
        r = self._resume
        if not r or self._restoring:
            return
        self._resume = None
        self._restoring = True
        try:
            p = r.get("path")
            if p and os.path.isfile(p) and self._current_path() != os.path.abspath(p):
                self.open(p, record=False)
            mode = r.get("mode") or "view"
            if mode == "edit" and self._current_path():
                self._apply_mode("edit")
            else:
                self._apply_mode("view")
            scroll = int(r.get("scroll") or 0)

            def _later() -> None:
                try:
                    self.viewer.strip._scroll.horizontalScrollBar().setValue(scroll)
                except Exception:                 # noqa: BLE001
                    pass
                self._update_dirty_chip()

            QTimer.singleShot(0, _later)
        finally:
            self._restoring = False

    # ---- W224：未保存守卫 / 完成 / 单画布状态切换 ----
    def _ask_save_guard(self, text: str, save_label: str,
                        discard_label: str, then, *args) -> None:
        """四条路径统一的未保存守卫：底栏非模态浮条（不弹模态框）。"""
        if self._guard is None:
            return

        def _do_save():
            self._guard.cancel()
            self.page.save_then(lambda: then(*args))

        def _do_discard():
            self._guard.cancel()
            self.page.discard_changes()
            then(*args)

        self._guard.ask(text, [
            (save_label, _do_save, "primary"),
            (discard_label, _do_discard, "ghost"),
            ("取消", self._guard.cancel, "ghost"),
        ])
        self._place_guard()

    def _place_guard(self) -> None:
        if self._guard is not None and self._guard.isVisible():
            self._guard._place()

    def _on_dirty_changed(self, _flag: bool) -> None:
        self._update_dirty_chip()

    def _update_dirty_chip(self) -> None:
        """W224：编辑态文件名旁 chip（●未保存 / ●已保存；非编辑态隐藏）。"""
        lbl = getattr(self, "lbl_dirty", None)
        if lbl is None:
            return
        if self._mode != "edit" or not self._current_path():
            lbl.hide()
            return
        dirty = False
        try:
            dirty = self.page.is_dirty()
        except Exception:                         # noqa: BLE001
            dirty = False
        if dirty:
            lbl.setText("● 未保存")
            lbl.setStyleSheet(
                "QLabel#dirtyChip{color:%s; background:%s; border:1px solid %s;"
                " border-radius:8px; padding:1px 9px; font-size:11px;}"
                % (self._chip_bad_fg(), self._chip_bad_bg(),
                   self._chip_bad_border()))
        else:
            lbl.setText("● 已保存")
            lbl.setStyleSheet(getattr(self, "_chip_ok_qss", ""))
        lbl.show()

    def _chip_bad_fg(self) -> str:
        """W238：未保存 chip 橙系文字——对齐设计稿浅/深两套明确色值。"""
        try:
            from design import theme_manager as _tm
            return "#b45309" if _tm.current() == _tm.LIGHT else "#fbbf24"
        except Exception:                         # noqa: BLE001
            return "#b45309"

    def _chip_bad_bg(self) -> str:
        try:
            from design import theme_manager as _tm
            return "#fff3e6" if _tm.current() == _tm.LIGHT else "#3a2c17"
        except Exception:                         # noqa: BLE001
            return "#fff3e6"

    def _chip_bad_border(self) -> str:
        try:
            from design import theme_manager as _tm
            return "#f5d9b8" if _tm.current() == _tm.LIGHT else "#57401f"
        except Exception:                         # noqa: BLE001
            return "#f5d9b8"

    def _cancel_edit(self) -> None:
        """W245：底栏「取消」= 退出编辑回看图；有脏走现有未保存守卫。"""
        if self._mode != "edit":
            return
        if self._guard is not None and self._guard.isVisible():
            self._guard.cancel()
        self.set_mode("view")

    def _done_edit(self) -> None:
        """W224：底栏「完成」（Ctrl+Enter）= 保存并退出到看图态。"""
        if self._mode != "edit":
            return
        if self._guard is not None:
            self._guard.cancel()
        if self.page.is_dirty():
            self.page.save_then(self._leave_edit_to_view)
        else:
            self._leave_edit_to_view()

    def _leave_edit_to_view(self) -> None:
        self._apply_mode("view")

    def request_mode(self, mode: str) -> None:
        self.set_mode(mode)

    # ---- W224：键位助手（QShortcut 与 keyPressEvent 共用） ----
    def _shortcut_toggle_mode(self) -> None:
        if self._mode == "edit":
            self.set_mode("view")
        else:
            self.set_mode("edit")

    def _shortcut_save(self) -> None:
        if self._mode == "edit":
            self.page.save_quick()

    def _escape_key(self) -> None:
        """Esc：先取消画布选区/操作 → 再收浮条 → 有脏走守卫 → 否则退回看图。"""
        if self._mode != "edit":
            return
        if self.page.cancel_active_operation():
            return
        if self._guard is not None and self._guard.isVisible():
            self._guard.cancel()
            return
        if self.page.is_dirty():
            # W250②：Esc 与底栏「取消」统一文案（保存并看图/放弃并看图）
            self._ask_save_guard("当前图有未保存修改", "保存并看图",
                                 "放弃并看图", self._apply_mode, "view")
            return
        self._apply_mode("view")

    def _bind_strip_to_page(self, edit: bool) -> None:
        """W224：编辑态胶片条点击 → 切编辑页当前图（带脏拦截）；看图态还原。"""
        strip = getattr(self.viewer, "strip", None)
        if strip is None:
            return
        try:
            if edit and not self._strip_edit_bound:
                strip.fileSelected.disconnect(self.viewer.open)
                strip.fileSelected.connect(self._on_edit_strip_clicked)
                self._strip_edit_bound = True
            elif not edit and self._strip_edit_bound:
                strip.fileSelected.disconnect(self._on_edit_strip_clicked)
                strip.fileSelected.connect(self.viewer.open)
                self._strip_edit_bound = False
        except Exception:                         # noqa: BLE001
            pass

    def _on_edit_strip_clicked(self, path: str) -> None:
        if not path or self._mode != "edit":
            return
        ap = os.path.abspath(path)
        cur = self._current_path()
        if cur and ap == cur:
            return
        if self.page.is_dirty():
            self._ask_save_guard("当前图有未保存修改", "保存并切换",
                                 "放弃并切换", self._switch_edit_image, ap)
            try:
                if cur:
                    self.viewer.strip.sync_current(cur)
            except Exception:                     # noqa: BLE001
                pass
            return
        self._switch_edit_image(ap)

    def _switch_edit_image(self, ap: str) -> None:
        if not ap or not os.path.isfile(ap):
            return
        self.path = ap
        self.lbl_file.setText(os.path.basename(ap))
        self.viewer.open(ap)
        self.page.open(ap)
        try:
            self.viewer.strip.sync_current(ap)
        except Exception:                         # noqa: BLE001
            pass
        self._update_dirty_chip()

    def _move_strip_to_page(self, edit: bool) -> None:
        """W224：同一个 FilmStrip 实例在看图/编辑之间搬运（常驻，不重建）。"""
        strip = getattr(self.viewer, "strip", None)
        if strip is None:
            return
        try:
            if edit:
                if hasattr(self.viewer, "take_strip"):
                    self.viewer.take_strip()
                self.page.attach_strip(strip)
                if hasattr(strip, "set_compact"):
                    strip.set_compact(True)
            else:
                self.page.detach_strip()
                if hasattr(self.viewer, "restore_strip"):
                    self.viewer.restore_strip()
                if hasattr(strip, "set_compact"):
                    strip.set_compact(False)
        except Exception:                         # noqa: BLE001
            traceback.print_exc()
        self._bind_strip_to_page(edit)
        if not edit and self.path:
            try:
                strip.sync_current(self.path)
            except Exception:                     # noqa: BLE001
                pass

    def dragEnterEvent(self, event) -> None:    # noqa: N802
        md = event.mimeData()
        if md and md.hasUrls() and any(
                self._accept_url(u.toLocalFile()) for u in md.urls()):
            event.acceptProposedAction()
            self._set_drop_active(True)         # W142⑦：整窗 drag-over 反馈

    def dragLeaveEvent(self, event) -> None:    # noqa: N802
        # W142⑦：原先缺失——拖到一半移出窗口，虚线反馈会一直挂着。
        self._set_drop_active(False)
        super().dragLeaveEvent(event)

    def _set_drop_active(self, on: bool) -> None:
        """W185：拖放卡拖入反馈（实线 brand 描边 + 浅洗底；属性变更需手动 polish）。"""
        drop = getattr(self, "_empty_drop", None) or getattr(self, "_empty_root", None)
        if drop is None or drop.property("dropActive") == bool(on):
            return
        drop.setProperty("dropActive", bool(on))
        drop.style().unpolish(drop)
        drop.style().polish(drop)
        drop.update()

    def dropEvent(self, event) -> None:         # noqa: N802
        self._set_drop_active(False)
        for u in event.mimeData().urls():
            p = u.toLocalFile()
            if not p:
                continue
            if os.path.isdir(p):          # W123-④：拖文件夹 → 打开整个文件夹
                self._open_folder(p)
                event.acceptProposedAction()
                return
            if os.path.splitext(p)[1].lower() in self._IMG_EXT:
                self.open(p)
                event.acceptProposedAction()
                return

    # ---- W105③：窗口尺寸夹屏 ----
    def sizeHint(self) -> QSize:                # noqa: N802
        """基准尺寸固定，不随图片像素膨胀。"""
        return QSize(1280, 860)

    def _fit_empty_width(self) -> None:
        """W185：窄屏兜底——拖放卡/次入口行随屏幕收窄（宽屏固定 760）。

        760 固定宽 + 左右 40 边距 = 最小宽 840，在 800 宽 offscreen/小屏上
        会把窗口撑出屏幕（W105③ 夹屏断言判红）；按可用宽收窄到 ≥320 即可。
        """
        scr = self.screen() if self.screen() else None
        avail = scr.availableGeometry().width() if scr else 1280
        w = min(760, max(320, int(avail * 0.9) - 84))
        for x in (getattr(self, "_empty_drop", None),
                  getattr(self, "_empty_alt", None),
                  getattr(self, "_empty_recent_block", None)):
            if x is not None and x.width() != w:
                x.setFixedWidth(w)
        # 布局最小宽是懒更新的：立即激活，否则随后的 resize() 仍被旧最小宽
        # （760+80=840）钳住，窗口在小屏上依旧撑出屏幕
        lay = self.layout()
        if lay is not None:
            lay.invalidate()
            lay.activate()

    def showEvent(self, ev) -> None:            # noqa: N802
        super().showEvent(ev)
        self._apply_custom_frame()              # W134 ③：首次显示去掉系统标题栏
        self._fit_empty_width()                 # W185：小屏收窄空态卡宽，防窗口撑屏
        if self._resume and not self._restoring:
            QTimer.singleShot(0, self._restore_after_batch)
        if self._geom_clamped or self.isMaximized():
            return
        self._geom_clamped = True
        scr = self.screen().availableGeometry() if self.screen() else None
        if scr is None or scr.width() <= 0 or scr.height() <= 0:
            return
        w = min(self.width(), int(scr.width() * 0.9))
        h = min(self.height(), int(scr.height() * 0.9))
        w = max(w, min(640, scr.width()))       # 极小屏兜底
        h = max(h, min(480, scr.height()))
        self.resize(w, h)
        self.move(scr.x() + (scr.width() - w) // 2,
                  scr.y() + (scr.height() - h) // 2)

    def open(self, path: str, record: bool = True) -> bool:
        if not os.path.exists(path):
            self.lbl_file.setText(f"文件不存在：{path}")
            return False
        if not self._restoring:
            self._resume = None                # W224：显式打开新图 = 不再回批量前状态
        self.path = path
        self.lbl_file.setText(os.path.basename(path))
        ok = self.viewer.open(path)
        if ok and record:
            self._recent_record(path, "file")   # W185：最近打开（去重置顶，上限 5）
        # 1.3.3-④：打开时只解「看图」这一份（后台线程）；编辑页等真正切到
        # 编辑模式再解，避免打开一张大图在 UI 线程同步解两遍卡「未响应」。
        if self._mode == "edit" and self.path:
            self.page.open(path)
        # W105④②：从空态切入看图
        if self.stack.currentWidget() is self._empty:
            self.stack.setCurrentWidget(self.viewer)
            self._mode = "view"
            self.lbl_file.set_mode_text("看图")
        self._update_dirty_chip()
        return ok

    def wait_loaded(self, timeout_ms: int = 15000) -> bool:
        """等看图页异步打开完成（测试/脚本用；UI 不依赖它）。"""
        return self.viewer.wait_loaded(timeout_ms)

    def _on_viewer_file_opened(self, path: str) -> None:
        """W196/W206：看图窗内换图（点缩略图 / ←→ / 编辑切回）后同步路径与标题。

        编辑模式不跟随（编辑页自己驱动打开），避免正在编辑的图被看图层覆盖。
        """
        if not path or self._mode == "edit":
            return
        ap = os.path.abspath(path)
        if self.path and ap == os.path.abspath(self.path):
            # 本次打开就是 MediaWindow.open 发起的：标题/已由 open() 或命令行提示写入，
            # 迟到的 fileOpened 不能再覆盖（W98 提示「忽略无法打开的参数」回归）。
            return
        self.path = ap
        self.lbl_file.setText(os.path.basename(path))

    def _current_path(self) -> Optional[str]:
        """当前图唯一来源：看图窗已加载的路径优先，其次 MediaWindow.path。"""
        vp = getattr(self.viewer, "path", None)
        if vp:
            return os.path.abspath(vp)
        return os.path.abspath(self.path) if self.path else None

    def set_mode(self, mode: str) -> None:
        """公开入口：编辑→看图有未保存改动时先走底栏浮条守卫（W224）。"""
        if mode == self._mode:
            return
        if mode == "view" and self._mode == "edit" and self.page.is_dirty():
            self._ask_save_guard("当前图有未保存修改", "保存并看图",
                                 "放弃并看图", self._apply_mode, "view")
            return
        self._apply_mode(mode)

    def _apply_mode(self, mode: str) -> None:
        """W224：真正的状态切换（看图 ↔ 编辑 = 同一画布两种状态）。

        顶栏分段选中态、文件名 chip、胶片条常驻（紧凑 64）、
        编辑页工具列/参数面板展开都在这里统一收口。
        """
        if mode == self._mode:
            self._update_dirty_chip()
            return
        if mode == "edit":
            # W196：以看图窗当前图为准（点缩略图/←→ 后 self.path 可能还是旧图）
            cur = self._current_path()
            if not cur:
                return                         # W105④②：空态没有图，不进编辑
            self.path = cur
            if not self.page.open(cur):
                mode = "view"
        self._mode = mode
        if self._guard is not None:
            self._guard.cancel()
        self.lbl_file.set_mode_text("编辑" if mode == "edit" else "看图")
        self._maybe_show_mode_hint()
        self._move_strip_to_page(mode == "edit")
        self.stack.setCurrentIndex(0 if mode == "view" else 1)
        if mode == "view":
            # W206：编辑切回看图时缩略图条仍停在当前图
            if self.path:
                try:
                    self.viewer.strip.sync_current(self.path)
                except Exception:                   # noqa: BLE001
                    pass
            self.viewer.canvas.update()
        else:
            self.page.canvas.update()
        self._update_dirty_chip()

    # ---- W193：Delete 删除到回收站（看图窗在 viewer.delete_current；编辑页在此接） ----
    def keyPressEvent(self, event) -> None:        # noqa: N802
        """编辑页按 Delete：走同一套回收站确认+跳转（看图页键在 ImageViewer 里）。

        W224：键位收口——Ctrl+E 切态 / Ctrl+B 批量 / Ctrl+S 保存 /
        Ctrl+Enter 完成 / Esc 先取消再退态（有脏先走底栏守卫）。
        """
        if event.key() == Qt.Key.Key_Delete and self._mode == "edit" \
                and self.path:
            self._delete_current_in_edit()
            event.accept()
            return
        mods = event.modifiers()
        key = event.key()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        alt = bool(mods & Qt.KeyboardModifier.AltModifier)
        if ctrl and not shift and not alt:
            if key == Qt.Key.Key_E:
                self._shortcut_toggle_mode()
                event.accept()
                return
            if key == Qt.Key.Key_B:
                self._open_batch()
                event.accept()
                return
            if key == Qt.Key.Key_S and self._mode == "edit":
                self._shortcut_save()
                event.accept()
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) \
                    and self._mode == "edit":
                self._done_edit()
                event.accept()
                return
        if key == Qt.Key.Key_Escape \
                and mods == Qt.KeyboardModifier.NoModifier:
            self._escape_key()
            event.accept()
            return
        super().keyPressEvent(event)

    def _delete_current_in_edit(self) -> bool:
        path = self.path
        if not path or not os.path.isfile(path):
            return False
        dirty = False
        try:
            dirty = bool(self.page.is_dirty())
        except Exception:                       # noqa: BLE001
            dirty = False
        msg = "删除到回收站？\n可在回收站恢复。"
        if dirty:
            msg += "\n\n当前图片有未保存的修改，删除后这些修改将丢失。"
        ret = QMessageBox.question(
            self, "删除到回收站", msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if ret != QMessageBox.StandardButton.Yes:
            return False
        if not recycle_path(path):
            QMessageBox.warning(self, "删除失败",
                                "无法把文件移入回收站：\n%s" % path)
            return False
        self._recent_remove(path)
        files = list(getattr(self.viewer.strip, "_files", []) or [])
        ap = os.path.abspath(path)
        idx = next((i for i, f in enumerate(files)
                    if os.path.abspath(f) == ap), 0)
        remain = [f for f in files if os.path.abspath(f) != ap]
        self.viewer.strip.set_files(remain)
        if remain:
            nxt = remain[min(idx, len(remain) - 1)]
            self.open(nxt)                      # 编辑模式：page.open + viewer.open 都走
        else:
            self._enter_empty_state_after_delete()
        return True

    def _on_viewer_file_deleted(self, path: str, next_path: str) -> None:
        """看图窗删除后：清最近打开；有下一张更新标题，删空回空态。"""
        self._recent_remove(path)
        if next_path:
            self.path = next_path
            self.lbl_file.setText(os.path.basename(next_path))
            if self._mode == "edit":
                self.page.open(next_path)
        else:
            self._enter_empty_state_after_delete(clear_viewer=False)

    def _enter_empty_state_after_delete(self, *, clear_viewer: bool = True) -> None:
        """W193：删空后回空态页（编辑模式退回看图、清画布、刷新最近打开）。"""
        self.path = None
        if clear_viewer:
            try:
                self.viewer._clear_current()
            except Exception:                   # noqa: BLE001
                pass
        self._mode = "view"
        self.lbl_file.setText("未打开图片")
        self.stack.setCurrentWidget(self._empty)
        self._refresh_empty_recent()
        self._fit_empty_width()

    def _refresh_empty_recent(self) -> None:
        """W193：重建空态页「最近打开」块（删掉最后一张后不能留旧项）。"""
        root = getattr(self, "_empty_root", None)
        if root is None:
            return
        v = root.layout()
        alt = getattr(self, "_empty_alt", None)
        i0 = v.indexOf(alt) if alt is not None else -1
        if i0 < 0:
            return
        while v.count() > i0 + 1:               # 清掉 alt 之后的旧 recent/spacer/stretch
            it = v.takeAt(i0 + 1)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        new = self._build_empty_recent()
        self._empty_recent_block = new
        if new is not None:
            v.addSpacing(20)
            v.addWidget(new, 0, Qt.AlignmentFlag.AlignHCenter)
        v.addStretch(1)
        self._fit_empty_width()
