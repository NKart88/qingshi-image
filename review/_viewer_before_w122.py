# -*- coding: utf-8 -*-
"""
看图模块（第 2 阶段 W6）——「查看器 + 编辑器」里的**看图**部分。

结构（全部可离屏实例化，方便 ``test_gui.py`` 用 QTest 直接点）：

- ``load_frames(path)``   纯函数：读图 / GIF 多帧，返回 PIL 帧列表
- ``image_info(path)``    纯函数：尺寸、格式、模式、DPI、大小、EXIF 摘要、页数
- ``histogram(arr)``      纯函数：RGB + Luma 直方图（256 桶）
- ``ImageCanvas``         画布：滚轮以光标为中心缩放、空格/中键平移、双击适应窗口、
                          1:1、显示层面的旋转/翻转（不动文件）
- ``HistogramWidget``     直方图绘制
- ``InfoPanel``           信息面板
- ``FilmStrip``           同目录缩略图胶片条（←/→ 切换）
- ``ImageViewer``         把上面几块拼成一个完整查看器（含 PDF 多页 / GIF 帧切换）

不依赖任何新库：Pillow + numpy + PySide6。
"""
from __future__ import annotations

import math
import os
import threading
from typing import Optional

from PIL import Image, ImageSequence

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QContextMenuEvent, QImage, QKeyEvent,
                           QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap,
                           QWheelEvent)
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QMenu, QPushButton,
                               QScrollArea, QSizePolicy, QSlider, QSpinBox,
                               QToolButton, QVBoxLayout, QWidget)

__all__ = [
    "load_frames", "image_info", "histogram", "to_qimage",
    "ImageCanvas", "HistogramWidget", "InfoPanel", "FilmStrip", "ImageViewer",
    "CompressDialog",
]

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp", ".avif",
              ".bmp", ".tif", ".tiff", ".gif", ".jxl", ".jp2", ".pdf"}


# ==========================================================================
# 纯函数层（无 Qt，可直接单测）
# ==========================================================================

def load_frames(path: str) -> list[Image.Image]:
    """
    打开图片，返回帧列表（GIF/WebP 动图是多帧，其余是 1 帧）。

    JPEG 走 ``draft()`` 低内存快解；PDF 由 QtPdf 处理，这里会抛 ValueError。
    """
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    if os.path.splitext(path)[1].lower() == ".pdf":
        raise ValueError("PDF 由 QtPdf 打开，不走 Pillow")
    im = Image.open(path)
    if os.path.splitext(path)[1].lower() in (".jpg", ".jpeg", ".jpe", ".jfif"):
        try:
            im.draft("RGB", (4096, 4096))
        except Exception:                     # noqa: BLE001
            pass
    frames = []
    n = getattr(im, "n_frames", 1)
    if n > 1:
        for i in range(n):
            im.seek(i)
            frames.append(im.convert("RGBA").copy())
    else:
        im.load()
        frames.append(im.convert("RGBA") if im.mode in ("RGBA", "LA", "P")
                      else im.convert("RGB"))
    return frames


def _exif_summary(im: Image.Image) -> dict:
    """EXIF 摘要：相机 / 镜头 / 光圈 / 快门 / ISO / GPS。"""
    out: dict = {}
    try:
        exif = im.getexif()
    except Exception:                         # noqa: BLE001
        return out
    if not exif:
        return out
    tags = {}
    try:
        from PIL.ExifTags import Base as BaseTags
        for k, v in exif.items():
            name = BaseTags(k).name if k in BaseTags._value2member_map_ \
                else str(k)
            tags[name] = v
    except Exception:                         # noqa: BLE001
        for k, v in exif.items():
            tags[str(k)] = v
    for key, alias in (("Make", "相机"), ("Model", "型号"),
                       ("LensModel", "镜头"), ("FNumber", "光圈"),
                       ("ExposureTime", "快门"), ("ISOSpeedRatings", "ISO"),
                       ("PhotographicSensitivity", "ISO"),
                       ("FocalLength", "焦距")):
        if key in tags and alias not in out:
            out[alias] = tags[key]
    gps = tags.get("GPSInfo")
    if gps:
        out["GPS"] = str(gps)[:80]
    return out


def image_info(path: str, im: Optional[Image.Image] = None) -> dict:
    """
    文件信息：``{path, name, size, format, mode, width, height, dpi,
    frames, pages, exif}``。PDF 的 pages 由调用方（QtPdf）补。
    """
    if im is None:
        im = Image.open(path)
    info = {
        "path": path,
        "name": os.path.basename(path),
        "size": os.path.getsize(path) if os.path.exists(path) else 0,
        "format": (im.format or os.path.splitext(path)[1].lstrip(".")).upper(),
        "mode": im.mode,
        "width": im.width,
        "height": im.height,
        "dpi": im.info.get("dpi"),
        "frames": int(getattr(im, "n_frames", 1) or 1),
        "exif": _exif_summary(im),
    }
    return info


def histogram(arr: np.ndarray, bins: int = 256) -> dict:
    """
    RGB + Luma 直方图。输入 HWC uint8（或 HW 灰度），输出
    ``{r, g, b, luma}``，每个是长度 ``bins`` 的 list[int]。
    """
    import numpy as np  # 惰性 import：模块导入不依赖 numpy

    a = np.asarray(arr)
    if a.ndim == 2:
        a = np.dstack([a, a, a])
    a = a[:, :, :3].astype(np.uint8, copy=False)
    out = {}
    for i, key in enumerate(("r", "g", "b")):
        out[key] = np.bincount(a[:, :, i].ravel(), minlength=bins)[:bins].tolist()
    luma = (a[:, :, 0].astype(np.uint32) * 299
            + a[:, :, 1].astype(np.uint32) * 587
            + a[:, :, 2].astype(np.uint32) * 114) // 1000
    out["luma"] = np.bincount(luma.ravel().astype(np.uint8),
                              minlength=bins)[:bins].tolist()
    return out


def to_qimage(im: Image.Image) -> QImage:
    """PIL → QImage（不复制多余通道；带 alpha 的保留透明）。"""
    if im.mode not in ("RGB", "RGBA", "L", "LA"):
        im = im.convert("RGBA" if "A" in im.mode else "RGB")
    data = im.tobytes("raw", im.mode)
    if im.mode == "L":
        return QImage(data, im.width, im.height, im.width,
                      QImage.Format.Format_Grayscale8)
    fmt = QImage.Format.Format_RGBA8888 if im.mode in ("RGBA", "LA") \
        else QImage.Format.Format_RGB888
    if im.mode == "LA":
        im = im.convert("RGBA")
        data = im.tobytes("raw", "RGBA")
    bpl = len(data) // max(1, im.height)
    return QImage(data, im.width, im.height, bpl, fmt)


# ==========================================================================
# 画布
# ==========================================================================

class ImageCanvas(QWidget):
    """显示画布：缩放 / 平移 / 显示层面旋转翻转。"""

    scaleChanged = Signal(float)
    cursorMoved = Signal(int, int)            # 悬停像素坐标

    def __init__(self, parent=None):
        super().__init__(parent)
        self._image: Optional[QImage] = None
        self._scale = 1.0
        self._fit_mode: Optional[str] = None   # W105③ "window"/"width"/None(手动)
        self._offset = QPoint(0, 0)
        self._rot = 0                          # 显示旋转 0/90/180/270
        self._flip_h = False
        self._flip_v = False
        self._panning = False
        self._pan_start = QPoint()
        self._space = False
        self._dark = True
        # W110①：画布底色起步即随主题（令牌键是 "canvas"：看图区底）
        self._bg = QColor(_tok("canvas", "#0b0d12"))
        # W77 批4：右键菜单由宿主 ImageViewer 提供（默认 None，画布不自建菜单）
        self.context_menu_provider = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)
        self.setMinimumSize(200, 150)

    # ---- 属性 ----
    @property
    def scale(self) -> float:
        return self._scale

    @property
    def image_size(self) -> QSize:
        return self._image.size() if self._image else QSize()

    @property
    def displayed_size(self) -> QSize:
        """旋转/翻转后的显示尺寸（90°/270° 时宽高互换）。"""
        return self._displayed_size()

    def has_image(self) -> bool:
        return self._image is not None

    def set_dark(self, dark: bool) -> None:
        self._dark = dark
        # W110①：底色随主题令牌（原 24,24,26 / 240,240,242 字面量）
        self._bg = QColor(_tok("canvas", "#0b0d12") if dark
                          else _tok("canvas", "#f4f5f8"))
        self.update()

    def set_image(self, im: Optional[Image.Image], *, keep_view: bool = False):
        """换图；``keep_view=True`` 时保留缩放/平移（多页翻页用）。"""
        self._image = to_qimage(im) if im is not None else None
        if not keep_view:
            self._rot = 0
            self._flip_h = self._flip_v = False
            self.fit_initial()                 # W105③：首屏长图按宽铺满
        else:
            self.update()

    def set_qimage(self, qimg: Optional[QImage], *, keep_view: bool = False):
        """直接喂 QImage（PDF 页、编辑器导出的合成结果）。"""
        self._image = qimg.copy() if qimg is not None else None
        if not keep_view:
            self._rot = 0
            self._flip_h = self._flip_v = False
            self.fit_initial()
        else:
            self.update()

    # ---- 视图操作 ----
    def _displayed_size(self) -> QSize:
        """旋转/翻转后的显示尺寸。"""
        if not self._image:
            return QSize()
        s = self._image.size()
        if self._rot in (90, 270):
            return QSize(s.height(), s.width())
        return s

    def fit_window(self) -> None:
        if not self._image:
            return
        self._fit_mode = "window"              # W105③：记录适应模式供 resize 重 fit
        disp = self._displayed_size()
        if disp.width() <= 0 or disp.height() <= 0:
            return
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        self._scale = min(w / disp.width(), h / disp.height())
        self._scale = max(self._scale, 1e-4)
        self._offset = QPoint(0, 0)
        self.scaleChanged.emit(self._scale)
        self.update()

    def fit_width(self) -> None:
        if not self._image:
            return
        self._fit_mode = "width"               # W105③：长图首屏模式
        disp = self._displayed_size()
        if disp.width() <= 0:
            return
        self._scale = max(1e-4, self.width() / disp.width())
        self._offset = QPoint(0, 0)
        self.scaleChanged.emit(self._scale)
        self.update()

    def is_long_image(self) -> bool:
        """W105③ 长图判定：显示尺寸 高/宽 > 2.5。"""
        if not self._image:
            return False
        disp = self._displayed_size()
        if disp.width() <= 0 or disp.height() <= 0:
            return False
        return (disp.height() / disp.width()) > 2.5

    def fit_initial(self) -> None:
        """W105③ 首屏：长图按宽度铺满（纵向可滚），普通图整图适应窗口。"""
        if self.is_long_image():
            self.fit_width()
        else:
            self.fit_window()

    def resizeEvent(self, event) -> None:      # noqa: N802
        """W105③ 窗口缩放/最大化/还原后按当前适应模式重新 fit。"""
        super().resizeEvent(event)
        if self._fit_mode == "width":
            self.fit_width()
        elif self._fit_mode == "window":
            self.fit_window()

    def actual_size(self) -> None:
        """1:1。"""
        self._fit_mode = None                  # W105③：进入手动缩放，resize 不再重 fit
        self._scale = 1.0
        self._offset = QPoint(0, 0)
        self.scaleChanged.emit(1.0)
        self.update()

    def zoom_at(self, factor: float, anchor: QPoint) -> None:
        """以锚点（光标）为中心缩放，光标下的像素不动。"""
        if not self._image:
            return
        import numpy as np  # 惰性 import：模块导入不依赖 numpy

        new_scale = float(np.clip(self._scale * factor, 0.02, 32.0))
        if abs(new_scale - self._scale) < 1e-9:
            return
        self._fit_mode = None                  # W105③：手动缩放后 resize 不重 fit
        disp = self._displayed_size()
        center = QPoint(self.width() // 2, self.height() // 2)
        # 锚点对应的图像坐标
        img_pt = QPointF((anchor.x() - center.x() - self._offset.x())
                         / self._scale,
                         (anchor.y() - center.y() - self._offset.y())
                         / self._scale)
        self._scale = new_scale
        self._offset = QPoint(int(round(anchor.x() - center.x()
                                        - img_pt.x() * self._scale)),
                              int(round(anchor.y() - center.y()
                                        - img_pt.y() * self._scale)))
        self.scaleChanged.emit(self._scale)
        self.update()

    def rotate_view(self, angle: int = 90) -> None:
        """显示层面旋转（不动文件）。"""
        self._rot = (self._rot + int(angle)) % 360
        self.fit_initial()                     # W105③：旋转后宽高可能互换

    def reset_view(self) -> None:
        self._rot = 0
        self._flip_h = self._flip_v = False
        self.fit_initial()

    def flip_view(self, horizontal: bool = True) -> None:
        if horizontal:
            self._flip_h = not self._flip_h
        else:
            self._flip_v = not self._flip_v
        self.fit_initial()

    def _transformed(self) -> Optional[QImage]:
        if not self._image:
            return None
        img = self._image
        if self._flip_h:
            img = img.mirrored(True, False)
        if self._flip_v:
            img = img.mirrored(False, True)
        if self._rot:
            from PySide6.QtGui import QTransform
            img = img.transformed(QTransform().rotate(self._rot),
                                  Qt.TransformationMode.SmoothTransformation)
        return img

    # ---- 事件 ----
    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        """画布右键：空白/图片上均可弹当前文件菜单（菜单由宿主提供）。"""
        provider = self.context_menu_provider
        if provider is None:
            return
        menu = provider()
        if menu is None:
            return
        self._exec_menu(menu, event.globalPos())

    def _exec_menu(self, menu, pos) -> None:
        """弹出右键菜单（独立成方法便于离线测试注入，不真开模态循环）。"""
        menu.exec(pos)

    def wheelEvent(self, event: QWheelEvent) -> None:        # noqa: N802
        if not self._image:
            return
        steps = event.angleDelta().y() / 120.0
        if steps == 0:
            return
        factor = 1.25 ** steps
        # Ctrl+滚轮与普通滚轮都是缩放（Chief #W6 要求两者都支持）
        self.zoom_at(factor, event.position().toPoint())
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:   # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.fit_initial()                 # W105③：长图双击=按宽铺满
            event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:    # noqa: N802
        if (event.button() == Qt.MouseButton.MiddleButton) or \
                (event.button() == Qt.MouseButton.LeftButton and self._space):
            self._panning = True
            self._pan_start = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:     # noqa: N802
        pos = event.position().toPoint()
        if self._panning:
            delta = pos - self._pan_start
            self._pan_start = pos
            self._offset += delta
            self.update()
            event.accept()
            return
        # 悬停像素坐标
        disp = self._displayed_size()
        center = QPoint(self.width() // 2, self.height() // 2)
        ix = (pos.x() - center.x() - self._offset.x()) / self._scale
        iy = (pos.y() - center.y() - self._offset.y()) / self._scale
        if 0 <= ix < disp.width() and 0 <= iy < disp.height():
            self.cursorMoved.emit(int(ix), int(iy))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._panning and event.button() in (
                Qt.MouseButton.MiddleButton, Qt.MouseButton.LeftButton):
            self._panning = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:        # noqa: N802
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:      # noqa: N802
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = False
            if not self._panning:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        super().keyReleaseEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:         # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), self._bg)
        img = self._transformed()
        if img is None:
            # W110④：空态文字随主题（原 150,150,150 字面量）
            p.setPen(QColor(_tok("fg-2", "#aab3c5")))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "双击「打开」选择图片，或把图片拖进来")
            p.end()
            return
        disp = img.size()
        center = QPoint(self.width() // 2, self.height() // 2)
        target_w = disp.width() * self._scale
        target_h = disp.height() * self._scale
        target = QRectF(center.x() - target_w / 2 + self._offset.x(),
                        center.y() - target_h / 2 + self._offset.y(),
                        target_w, target_h)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,
                        self._scale < 1.0)
        p.drawImage(target, img)
        # 1:1 以上时画一圈边框，避免白图看不出边界
        if self._scale >= 1.0:
            # W110④：边框随主题（原 120,120,150 字面量 → line-input 两主题可辨）
            p.setPen(QPen(QColor(_tok("line-input", "#5a6478")), 1))
            p.drawRect(target)
        p.end()


# ==========================================================================
# 直方图 / 信息面板
# ==========================================================================


class HistogramWidget(QWidget):
    """RGB + Luma 直方图（叠加绘制，暗色底）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data: dict = {}
        self.setMinimumHeight(84)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)

    def set_data(self, data: dict) -> None:
        self._data = data or {}
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:         # noqa: N802
        p = QPainter(self)
        # W110④：直方图底/占位字随主题（原 18,18,20 / 140,140,140 字面量）
        p.fillRect(self.rect(), QColor(_tok("bg-table", "#12151b")))
        if not self._data:
            p.setPen(QColor(_tok("fg-2", "#aab3c5")))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "直方图")
            p.end()
            return
        w, h = self.width(), self.height()
        colors = {"r": QColor(235, 80, 80), "g": QColor(90, 210, 120),
                  "b": QColor(90, 140, 240), "luma": QColor(235, 235, 235)}
        peak = 1
        for key in colors:
            arr = self._data.get(key) or []
            if arr:
                peak = max(peak, max(arr))
        for key in ("r", "g", "b", "luma"):
            arr = self._data.get(key)
            if not arr:
                continue
            pen = QPen(colors[key], 1 if key != "luma" else 1)
            if key == "luma":
                # W110④：luma 线随主题字色（原纯白 110 透明，浅色底上隐形）
                _lc = QColor(_tok("fg", "#dfe5ef"))
                _lc.setAlpha(110)
                pen.setColor(_lc)
            p.setPen(pen)
            n = len(arr)
            prev = None
            for i, v in enumerate(arr):
                x = i * (w - 1) / max(1, n - 1)
                y = (h - 2) * (1.0 - v / float(peak))
                pt = (x, y)
                if prev is not None:
                    p.drawLine(QPointF(*prev), QPointF(*pt))
                prev = pt
        p.end()


class InfoPanel(QWidget):
    """右侧信息面板：基本属性 + EXIF 摘要 + 直方图。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lines = QLabel("")
        self._lines.setWordWrap(True)
        self._lines.setAlignment(Qt.AlignmentFlag.AlignTop
                                 | Qt.AlignmentFlag.AlignLeft)
        self._hist = HistogramWidget()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)
        title = QLabel("信息")
        title.setStyleSheet("font-weight:600;")
        lay.addWidget(title)
        lay.addWidget(self._lines, 1)
        lay.addWidget(QLabel("直方图（R/G/B + 亮度）"))
        lay.addWidget(self._hist)
        self.setMinimumWidth(220)

    def set_info(self, info: dict, arr: Optional[np.ndarray] = None) -> None:
        rows = []
        size = info.get("size", 0)
        for u in ("B", "KB", "MB", "GB"):
            if size < 1024:
                break
            size /= 1024.0
        rows.append(f"文件：{info.get('name', '')}")
        rows.append(f"尺寸：{info.get('width', 0)} × {info.get('height', 0)} px")
        rows.append(f"格式：{info.get('format', '')}    模式：{info.get('mode', '')}")
        dpi = info.get("dpi")
        rows.append(f"DPI：{dpi if dpi else '未知'}    大小：{size:.1f} {u}")
        if info.get("frames", 1) > 1:
            rows.append(f"帧数：{info['frames']}")
        if info.get("pages"):
            rows.append(f"页数：{info['pages']}")
        for k, v in (info.get("exif") or {}).items():
            rows.append(f"{k}：{v}")
        self._lines.setText("\n".join(rows))
        if arr is not None:
            self._hist.set_data(histogram(arr))
        else:
            self._hist.set_data({})


# ==========================================================================
# 胶片条
# ==========================================================================

class FilmStrip(QFrame):
    """同一目录的缩略图；点击 / ←→ 切换，发 ``fileSelected(str)``。"""

    fileSelected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._files: list[str] = []
        self._index = -1
        # W105③：缩略图行放进水平滚动区——最小宽度不再随缩略图数量/
        # 图片像素膨胀，顶层窗口尺寸不会被布局最小值撑出屏幕。
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._inner = QWidget()
        self._row = QHBoxLayout(self._inner)
        self._row.setContentsMargins(6, 6, 6, 6)
        self._row.setSpacing(6)
        self._row.addStretch(1)
        self._hint = QLabel("同一目录的图片会显示在这里")
        # W110①：说明文字随主题令牌（原 #888 字面量，浅色主题下几乎看不见）
        self._hint.setStyleSheet("color:%s;" % _tok("fg-2"))
        self._row.insertWidget(0, self._hint)
        self._scroll.setWidget(self._inner)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._scroll)
        self.setMaximumHeight(116)

    def set_directory(self, path: str, *, exts=None) -> int:
        """收集同目录图片，返回数量。"""
        exts = exts or IMAGE_EXTS
        folder = os.path.dirname(os.path.abspath(path))
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            names = []
        files = [os.path.join(folder, n) for n in names
                 if os.path.splitext(n)[1].lower() in exts]
        self.set_files(files, select=path)
        return len(files)

    def set_files(self, files: list[str], *, select: Optional[str] = None):
        self._files = list(files)
        # W121 B4：只回收**缩略图 QLabel**（带 index property），保留常驻
        # _hint 与尾部 stretch。旧循环 `takeAt(0)` 会把排在最前的 _hint
        # 一并 deleteLater——第一次调用后 _hint 的 C++ 对象随事件循环销毁，
        # 第二张图（next_frame → open → set_files）再碰它就抛
        # `libshiboken: Internal C++ object (QLabel) already deleted`
        # （22:17:29 / 22:18:33 看图窗崩溃根因）。
        i = 0
        while i < self._row.count():
            item = self._row.itemAt(i)
            w = item.widget() if item is not None else None
            if w is None or w is self._hint:
                i += 1
                continue
            self._row.takeAt(i)
            w.deleteLater()
        if _sb_alive(self._hint):
            self._hint.setVisible(not self._files)
        for i, f in enumerate(self._files):
            lbl = QLabel()
            lbl.setFixedSize(84, 84)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet("border:2px solid transparent; border-radius:4px;")
            lbl.setProperty("index", i)
            lbl.setToolTip(os.path.basename(f))
            try:
                with Image.open(f) as im:
                    im.thumbnail((80, 80))
                    pm = QPixmap.fromImage(to_qimage(im.convert("RGBA")))
                    lbl.setPixmap(pm.scaled(
                        80, 80, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation))
            except Exception:                 # noqa: BLE001 — 缩略图失败不挡路
                lbl.setText("✗")
            lbl.mousePressEvent = lambda ev, i=i: self._pick(i)   # type: ignore
            self._row.insertWidget(self._row.count() - 1, lbl)
        if select:
            self.select(select)
        elif self._files:
            self._highlight(0)

    def _pick(self, i: int):
        if 0 <= i < len(self._files):
            self._highlight(i)
            self.fileSelected.emit(self._files[i])

    def _highlight(self, i: int):
        self._index = i
        for idx in range(self._row.count()):
            item = self._row.itemAt(idx)
            w = item.widget() if item else None
            if isinstance(w, QLabel) and w.property("index") is not None:
                on = int(w.property("index")) == i
                # W110①：选中框颜色随主题（原 #4a9eff 字面量）
                w.setStyleSheet(
                    f"border:2px solid {_tok('line-focus') if on else 'transparent'};"
                    "border-radius:4px;")

    def refresh_theme(self) -> None:
        """W110①：主题切换后刷新提示色与选中边框色（令牌值随主题变）。"""
        self._hint.setStyleSheet("color:%s;" % _tok("fg-2"))
        if self._index >= 0:
            self._highlight(self._index)

    def select(self, path: str):
        try:
            i = self._files.index(os.path.abspath(path))
        except ValueError:
            i = -1
        if i >= 0:
            self._highlight(i)

    @property
    def current_index(self) -> int:
        return self._index

    def step(self, delta: int) -> Optional[str]:
        """←/→ 切换，返回新路径（没有则 None）。"""
        if not self._files:
            return None
        i = self._index if self._index >= 0 else 0
        i = (i + delta) % len(self._files)
        self._highlight(i)
        return self._files[i]


# ==========================================================================
# 查看器
# ==========================================================================

# ==========================================================================
# W77 批1：浮动控制层样式 + 缩放滑块映射
# ==========================================================================
def _sb_alive(w) -> bool:
    """W121 B4：shiboken 对象存活检查——C++ 侧已 delete 的控件（如被
    deleteLater 的 QLabel）访问会抛 `libshiboken: Internal C++ object ...
    already deleted` 崩溃，先查再用。查不到 shiboken 时保守放行。"""
    if w is None:
        return False
    try:
        from shiboken6 import isValid
        return bool(isValid(w))
    except Exception:                       # noqa: BLE001
        return True


def _tok(name: str, default: str = "#000000") -> str:
    """当前主题令牌值（W110①：widget 级 QSS 按主题取色，不再写字面量）。

    design.theme_manager.modules() 按 current() 返回深/浅 tokens 模块；
    取不到时回落 default（调用处选的令牌名在两套 tokens 里都存在）。
    """
    try:
        from design import theme_manager
        return str(theme_manager.modules().COLORS.get(name, default))
    except Exception:  # noqa: BLE001 — 设计系统缺席时控件仍要能起来
        return default


def _bar_qss() -> str:
    """浮动控制条/工具条 QSS（W110①：原白底黑字字面量 → 主题令牌）。"""
    return """
QWidget#ctlBar, QWidget#toolBar {
    background: %s;
    border: 1px solid %s;
    border-radius: 16px;
}
QWidget#ctlBar QPushButton, QWidget#toolBar QPushButton,
QWidget#toolBar QToolButton {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 5px 9px;
    color: %s;
    font-size: 13px;
}
QWidget#ctlBar QPushButton:hover, QWidget#toolBar QPushButton:hover,
QWidget#toolBar QToolButton:hover {
    background: %s;
}
QWidget#ctlBar QPushButton#ctlArrow, QWidget#ctlBar QPushButton#ctlStep {
    padding: 0;
    font-size: 16px;
}
QWidget#ctlBar QSlider#sldZoom::groove:horizontal {
    height: 4px;
    background: %s;
    border-radius: 2px;
}
QWidget#ctlBar QSlider#sldZoom::sub-page:horizontal {
    background: %s; /* W110①：随主题品牌色（原字面量 #4553d6 只对浅色） */
    border-radius: 2px;
}
QWidget#ctlBar QSlider#sldZoom::handle:horizontal {
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
    background: %s;
    border: 1px solid %s;
}
QWidget#ctlBar QPushButton#ctlChip,
QWidget#toolBar QToolButton#toolBtn, QWidget#toolBar QPushButton#toolBtn {
    background: %s;
    border: 1px solid %s;
    border-radius: 8px;
    padding: 5px 10px;
}
""" % (
        _tok("bg-card"), _tok("line"), _tok("fg"), _tok("bg-input-hover"),
        _tok("line-input"), _tok("brand"), _tok("bg-card"),
        _tok("line-input"), _tok("bg-sunken"), _tok("line"),
    )


def _edge_qss() -> str:
    """画布左右翻页圆钮 QSS（W110①：原深色半透明字面量 → 主题令牌）。"""
    return """
QPushButton#edgeNav {
    background: %s;
    color: %s;
    border: 1px solid %s;
    border-radius: 20px;
    font-size: 22px;
}
QPushButton#edgeNav:hover {
    background: %s;
}
QPushButton#edgeNav:disabled {
    color: %s;
}
""" % (
        _tok("bg-overlay"), _tok("fg"), _tok("line-input"),
        _tok("bg-input-hover"), _tok("fg-disabled"),
    )


def _viewer_hint_qss() -> str:
    """W89 非模态提示条 QSS（W110①：rgba(0,0,0,.78)+白字 → 主题令牌）。"""
    return ("QLabel#viewerHint{background:%s; color:%s; border:1px solid %s;"
            " padding:6px 14px; border-radius:6px; font-size:13px;}"
            % (_tok("bg-overlay"), _tok("fg"), _tok("line-input")))


def _scale_to_slider(scale: float) -> int:
    """ImageCanvas.scale（0.02–32，对数）→ 滑块值（0–1000）。"""
    s = min(max(scale, 0.02), 32.0)
    return int(round(math.log(s / 0.02) / math.log(32.0 / 0.02) * 1000.0))


def _slider_to_scale(value: int) -> float:
    """滑块值（0–1000）→ ImageCanvas.scale（0.02–32，对数）。"""
    v = min(max(int(value), 0), 1000)
    return 0.02 * (32.0 / 0.02) ** (v / 1000.0)


class ImageViewer(QWidget):
    """完整查看器：画布 + 信息面板 + 胶片条 + 键盘快捷键。"""

    fileOpened = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path: str = ""
        self.frames: list[Image.Image] = []
        self.frame_index = 0
        self.pages: list = []                 # PDF 页（QPdfDocument 页图）
        self.page_index = 0
        self.info: dict = {}

        self.canvas = ImageCanvas()
        self.canvas.context_menu_provider = self._build_ctx_menu  # 批4：画布右键菜单
        self.panel = InfoPanel()
        self.strip = FilmStrip()

        # ---- W77 批1：浮动控制层（参考图复刻）----
        # A. 顶部信息由 MediaWindow 顶栏负责；此处只做 B/C：底部居中控制条、
        #    画布左右半透明切图钮、右下工具条；InfoPanel 默认隐藏（图片信息钮切换）。
        self.panel.setVisible(False)

        self.ctl_bar = QWidget()
        self.ctl_bar.setObjectName("ctlBar")
        ctl = QHBoxLayout(self.ctl_bar)
        ctl.setContentsMargins(10, 6, 10, 6)
        ctl.setSpacing(6)

        self.btn_prev = QPushButton("‹")
        self.btn_prev.setObjectName("ctlArrow")
        self.btn_prev.setFixedSize(30, 30)
        self.btn_prev.setToolTip("上一张")
        self.btn_next = QPushButton("›")
        self.btn_next.setObjectName("ctlArrow")
        self.btn_next.setFixedSize(30, 30)
        self.btn_next.setToolTip("下一张")
        self.btn_prev.clicked.connect(self.prev_frame)
        self.btn_next.clicked.connect(self.next_frame)

        self.btn_zoom_out = QPushButton("−")
        self.btn_zoom_out.setObjectName("ctlStep")
        self.btn_zoom_out.setFixedSize(30, 30)
        self.btn_zoom_out.setToolTip("缩小")
        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setObjectName("ctlStep")
        self.btn_zoom_in.setFixedSize(30, 30)
        self.btn_zoom_in.setToolTip("放大")

        self.sld_zoom = QSlider(Qt.Orientation.Horizontal)
        self.sld_zoom.setObjectName("sldZoom")
        self.sld_zoom.setFixedWidth(160)
        self.sld_zoom.setRange(0, 1000)
        self.sld_zoom.setValue(_scale_to_slider(1.0))
        self.sld_zoom.setToolTip("缩放（与画布 scale 同步）")

        self.btn_fit = QPushButton("适应窗口")
        self.btn_fit.setObjectName("ctlChip")
        self.btn_actual = QPushButton("1:1")
        self.btn_actual.setObjectName("ctlChip")
        self.btn_rotate = QPushButton("旋转")
        self.btn_rotate.setObjectName("ctlChip")
        self.btn_fit.clicked.connect(self.fit_initial)
        self.btn_actual.clicked.connect(self.actual_size)
        self.btn_rotate.clicked.connect(lambda: self.rotate_view(90))
        # W105③：长图模式的 muted 提示（仅长图时可见）
        self.lbl_fit_hint = QLabel("长图已按宽度铺满，可上下滚动")
        # W110①：胶囊内说明文字随主题（白胶囊 → 浅色 fg-muted 对比度够）
        self.lbl_fit_hint.setStyleSheet(
            "QLabel{color:%s; background:transparent; font-size:12px;}"
            % _tok("fg-muted"))
        self.lbl_fit_hint.setVisible(False)

        for w in (self.btn_prev, self.btn_next, self.btn_zoom_out,
                  self.sld_zoom, self.btn_zoom_in, self.btn_fit):
            ctl.addWidget(w)
        ctl.addWidget(self.lbl_fit_hint)
        for w in (self.btn_actual, self.btn_rotate):
            ctl.addWidget(w)

        # 画布左右半透明 ‹ ›（垂直居中）
        self.btn_edge_prev = QPushButton("‹")
        self.btn_edge_prev.setObjectName("edgeNav")
        self.btn_edge_prev.setFixedSize(40, 40)
        self.btn_edge_prev.setToolTip("上一张")
        self.btn_edge_next = QPushButton("›")
        self.btn_edge_next.setObjectName("edgeNav")
        self.btn_edge_next.setFixedSize(40, 40)
        self.btn_edge_next.setToolTip("下一张")
        self.btn_edge_prev.clicked.connect(self.prev_frame)
        self.btn_edge_next.clicked.connect(self.next_frame)

        # 右下工具条：转格式 / 压缩 / 打印 / 图片信息 / ⋯
        self.tool_bar = QWidget()
        self.tool_bar.setObjectName("toolBar")
        tb = QHBoxLayout(self.tool_bar)
        tb.setContentsMargins(8, 6, 8, 6)
        tb.setSpacing(6)
        self.btn_convert = QToolButton()
        self.btn_convert.setObjectName("toolBtn")
        self.btn_convert.setText("转格式 ▾")
        self.btn_convert.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_convert.setMenu(self._build_convert_menu())
        self.btn_convert.setEnabled(False)      # open() 有图后启用
        self.btn_convert.setToolTip("转格式：PDF / Word / Excel")
        self.btn_compress = QPushButton("压缩")
        self.btn_compress.setObjectName("toolBtn")
        self.btn_compress.setEnabled(False)     # open() 有图后启用
        self.btn_compress.setToolTip("压缩：目标体积 / 分辨率")
        self.btn_compress.clicked.connect(self._open_compress)
        self.btn_print = QPushButton("打印")
        self.btn_print.setObjectName("toolBtn")
        self.btn_print.setEnabled(False)        # open()/open_pdf() 有图后启用（批4）
        self.btn_print.setToolTip("打印当前图片")
        self.btn_info = QPushButton("图片信息")
        self.btn_info.setObjectName("toolBtn")
        self.btn_info.setCheckable(True)
        self.btn_info.setChecked(False)
        self.btn_info.setToolTip("显示/隐藏图片信息面板")
        self.btn_info.toggled.connect(self._toggle_info)
        self.btn_more = QToolButton()
        self.btn_more.setObjectName("toolBtn")
        self.btn_more.setText("⋯")
        self.btn_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_more.setMenu(self._build_more_menu())
        for w in (self.btn_convert, self.btn_compress, self.btn_print,
                  self.btn_info, self.btn_more):
            tb.addWidget(w)

        # 浮动控件样式（widget 级局部 QSS，不外溢到信息面板/胶片条）
        # W110①：原 _BAR_QSS/_EDGE_QSS 常量 → 按当前主题令牌构建的函数
        self.ctl_bar.setStyleSheet(_bar_qss())
        self.tool_bar.setStyleSheet(_bar_qss())
        self.btn_edge_prev.setStyleSheet(_edge_qss())
        self.btn_edge_next.setStyleSheet(_edge_qss())

        # 滑块 ↔ 画布 scale 双向同步
        self.sld_zoom.valueChanged.connect(self._on_slider)
        self.canvas.scaleChanged.connect(self._on_canvas_scale)

        # W110②2b：底栏入布局——控制条/工具条移到画布下方独立行，
        # 画布可视区（grid 行0）与底栏（grid 行1）不再同格叠放：
        #   ① fit_window/fit_width 用画布 widget 自身尺寸 = 纯画布可视区，
        #      图适配后底边不被工具条遮住；② 行高不重叠（setRowStretch
        #      0 拉伸/1 固定），画布底边 ≤ 底栏顶边；③ 左右翻页圆钮与
        #      顶部提示仍在画布格内叠放（Chief 允许的"画布边缘"悬浮）。
        stage = QWidget()
        grid = QGridLayout(stage)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        # W110②（对齐参考图）：翻页圆钮放画布左右侧列、垂直居中——不再与
        # 画布同格叠放，任何缩放（含长图按宽铺满）下都不压在图片上。
        grid.addWidget(self.btn_edge_prev, 0, 0,
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(self.canvas, 0, 1)
        grid.addWidget(self.btn_edge_next, 0, 2,
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        grid.setColumnStretch(1, 1)

        # W89：非模态提示（压缩导出成功后顶部居中短暂显示，不打断操作）
        self._hint_lbl = QLabel("")
        self._hint_lbl.setObjectName("viewerHint")
        self._hint_lbl.setStyleSheet(_viewer_hint_qss())
        self._hint_lbl.hide()
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.timeout.connect(self._hint_lbl.hide)
        grid.addWidget(self._hint_lbl, 0, 1,
                       Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        # 底栏入布局（W110②）：控制条行（居中）+ 工具条行（右对齐）分两行——
        # 单行时两栏最小宽相加 935（ctl 525 + tool 390，离屏实测）会把窗口
        # 最小宽撑爆，800 宽屏的夹屏（0.9×800=720）失效；分两行后最小宽 =
        # max(525,390)+边距 ≈ 540，窄屏可夹进。两行也彻底消除旧悬浮设计里
        # 控制条与工具条在 <1300px 窗口下的同带重叠。
        bar_row = QWidget()
        bar_row.setObjectName("viewerBarRow")
        bar_lay = QHBoxLayout(bar_row)
        bar_lay.setContentsMargins(6, 2, 6, 0)
        bar_lay.setSpacing(8)
        bar_lay.addStretch(1)
        bar_lay.addWidget(self.ctl_bar, 0)
        bar_lay.addStretch(1)
        grid.addWidget(bar_row, 1, 0, 1, 3)      # 跨全部三列（不占列宽）

        tool_row = QWidget()
        tool_row.setObjectName("viewerToolRow")
        tool_lay = QHBoxLayout(tool_row)
        tool_lay.setContentsMargins(6, 2, 6, 4)
        tool_lay.setSpacing(8)
        tool_lay.addStretch(1)
        tool_lay.addWidget(self.tool_bar, 0)
        grid.addWidget(tool_row, 2, 0, 1, 3)     # 跨全部三列（不占列宽）

        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 0)
        grid.setRowStretch(2, 0)

        for floating in (self.btn_edge_prev, self.btn_edge_next,
                         self._hint_lbl):
            floating.raise_()

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(stage, 1)
        body.addWidget(self.panel, 0)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addLayout(body, 1)
        root.addWidget(self.strip, 0)

        self.canvas.cursorMoved.connect(self._on_hover)
        self.strip.fileSelected.connect(self.open)

        # W110①：主题切换后重建本窗 widget 级 QSS（QApplication 级样式表
        # Qt 自动换，widget 级的不换）；窗口销毁时注销，避免回调打到已删对象。
        from design import theme_manager as _tm
        self._unreg_theme = _tm.register(self._on_theme_changed)
        self.destroyed.connect(lambda *_: self._unreg_theme())

    def _on_theme_changed(self) -> None:
        """W110①：主题切换 → 重建控件级样式 + 刷新胶片条选中色。"""
        from design import theme_manager as _tm
        # 画布底是 paintEvent 用的 QColor（widget 级），必须手动随主题重取
        self.canvas.set_dark(_tm.current() == _tm.DARK)
        self.ctl_bar.setStyleSheet(_bar_qss())
        self.tool_bar.setStyleSheet(_bar_qss())
        self.btn_edge_prev.setStyleSheet(_edge_qss())
        self.btn_edge_next.setStyleSheet(_edge_qss())
        self._hint_lbl.setStyleSheet(_viewer_hint_qss())
        self.lbl_fit_hint.setStyleSheet(
            "QLabel{color:%s; background:transparent; font-size:12px;}"
            % _tok("fg-muted"))
        self.strip.refresh_theme()

    # ---- W77 批1：浮动控件动作 ----
    def _toggle_info(self, checked: bool) -> None:
        """图片信息钮：显示/隐藏 InfoPanel。"""
        self.panel.setVisible(checked)

    def _on_canvas_scale(self, s: float) -> None:
        """画布 scaleChanged → 回写滑块（阻断信号防回环）。"""
        self.sld_zoom.blockSignals(True)
        self.sld_zoom.setValue(_scale_to_slider(s))
        self.sld_zoom.blockSignals(False)

    def _on_slider(self, v: int) -> None:
        """滑块 → 画布缩放（以画布中心为锚点）。"""
        if not self.canvas.has_image():
            return
        cur = self.canvas.scale
        if cur <= 0:
            return
        target = _slider_to_scale(v)
        if abs(target - cur) < 1e-9:
            return
        self.canvas.zoom_at(
            target / cur,
            QPoint(self.canvas.width() // 2, self.canvas.height() // 2),
        )

    def _build_more_menu(self) -> QMenu:
        """右下 ⋯ 菜单：旋转/翻转/全屏/另存为/在文件夹中显示。"""
        m = QMenu(self)
        m.addAction("左转 90°", lambda: self.rotate_view(-90))
        m.addAction("右转 90°", lambda: self.rotate_view(90))
        m.addAction("水平翻转", lambda: self.flip_view(True))
        m.addAction("垂直翻转", lambda: self.flip_view(False))
        m.addAction("全屏", self._toggle_fullscreen)
        m.addSeparator()
        m.addAction("另存为…", self._save_as)
        m.addAction("在文件夹中显示", self._reveal_in_folder)
        return m

    def _save_as(self, default_name: Optional[str] = None) -> None:
        """另存为：文件对话框 → _save_as_to。

        default_name=None：默认名带 _converted（⋯菜单口径）；
        给定 default_name：默认存到源目录且用该文件名（右键「图片另存为」，
        红线仍由 _save_as_to 兜底——选中原文件名时改写 _converted 不覆盖）。
        """
        if not self.canvas.has_image():
            return
        from PySide6.QtWidgets import QFileDialog
        base = os.path.basename(self.path) if self.path else "image.png"
        root, ext = os.path.splitext(base)
        if not ext:
            ext = ".png"
        if default_name:
            initial = (os.path.join(os.path.dirname(self.path), default_name)
                       if self.path else default_name)
        else:
            initial = f"{root}_converted{ext}"
        dst, _ = QFileDialog.getSaveFileName(
            self, "另存为", initial,
            "图片 (*.png *.jpg *.jpeg *.webp *.bmp);;所有文件 (*.*)",
        )
        if dst:
            if self._save_as_to(dst) is None:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(self, "另存为", "写入失败，请检查路径与格式。")

    def _save_as_to(self, dst: str) -> Optional[str]:
        """把当前显示画面（含显示层旋转/翻转）写到 dst。

        红线：dst 与原图同路径时改写为 _converted 名，绝不覆盖原图。
        返回实际写入路径；失败返回 None。
        """
        if not self.canvas.has_image():
            return None
        if self.path and os.path.abspath(dst) == os.path.abspath(self.path):
            r, e = os.path.splitext(self.path)
            dst = f"{r}_converted{e}"
        qimg = self.canvas._transformed()
        if qimg is None or qimg.isNull():
            return None
        if dst.lower().endswith((".jpg", ".jpeg")) and qimg.hasAlphaChannel():
            bg = QImage(qimg.size(), QImage.Format.Format_RGB32)
            bg.fill(QColor("white"))
            p = QPainter(bg)
            p.drawImage(0, 0, qimg)
            p.end()
            qimg = bg
        if not qimg.save(dst):
            return None
        return dst

    # ---- W77 批2：转格式 ----
    def _build_convert_menu(self) -> QMenu:
        """转格式 ▾ 菜单：转为 PDF / Word / Excel + 更多工具。"""
        m = QMenu(self)
        m.addAction("转为 PDF", lambda: self._convert_to("pdf"))
        m.addAction("转为 Word", lambda: self._convert_to("docx"))
        m.addAction("转为 Excel", lambda: self._convert_to("xlsx"))
        m.addSeparator()
        m.addAction("更多工具", self._open_more_tools)
        return m

    def _convert_run(self, kind: str) -> str:
        """执行一次转格式（无对话框，可测）：返回产物路径。

        kind ∈ {"pdf", "docx", "xlsx"}；源=当前打开的源文件（不改源），
        产物名走 core.convert_output_path（不覆盖原图/不覆盖已有文件）。
        """
        import core
        if not self.path or not os.path.exists(self.path):
            raise RuntimeError("没有打开的图片")
        if os.path.splitext(self.path)[1].lower() == ".pdf":
            raise RuntimeError("PDF 源暂不支持转格式")
        ext = {"pdf": ".pdf", "docx": ".docx", "xlsx": ".xlsx"}[kind]
        dst = core.convert_output_path(self.path, ext)
        if kind == "pdf":
            core.images_to_pdf([self.path], dst)
        elif kind == "docx":
            core.images_to_docx([self.path], dst)
        else:
            core.images_to_xlsx([self.path], dst)
        return dst

    def _convert_to(self, kind: str) -> None:
        """转格式（带等待光标与结果框）。"""
        if not self.canvas.has_image():
            return
        from PySide6.QtWidgets import QApplication, QMessageBox
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            dst = self._convert_run(kind)
        except Exception as e:                # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "转格式", f"转换失败：{e}")
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "转格式", f"已生成：{dst}")

    def _open_more_tools(self) -> None:
        """更多工具 → 主窗口「更多工具」钮（进编辑页）。"""
        win = self.window()
        btn = getattr(win, "btn_edit", None) if win is not None else None
        if btn is not None:
            btn.click()

    def _reveal_in_folder(self) -> None:
        """在系统文件管理器中定位当前文件（Windows explorer /select）。"""
        if not self.path or not os.path.exists(self.path):
            return
        if os.name == "nt":
            import subprocess
            subprocess.Popen(f'explorer /select,"{self.path}"')

    # ---- W77 批4：打印 / 复制 / 画布右键菜单 ----
    def _copy_image(self) -> None:
        """复制图片：当前显示画面（含视角旋转/翻转）→ 剪贴板。"""
        if not self.canvas.has_image():
            return
        qimg = self.canvas._transformed()
        if qimg is None or qimg.isNull():
            return
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setImage(qimg)

    def _copy_image_addr(self) -> None:
        """复制图片地址：file:/// 形式的绝对路径（tooltip 已说明）。"""
        if not self.path:
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(
            QUrl.fromLocalFile(self.path).toString())

    def _print(self) -> None:
        """打印：QtPrintSupport 打印对话框 → 当前显示画面等比上页。"""
        if not self.canvas.has_image():
            return
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        dlg = QPrintDialog(printer, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._print_to(printer)
        except Exception as e:                # noqa: BLE001
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "打印", f"打印失败：{e}")

    def _print_to(self, printer) -> None:
        """把当前显示画面等比画到 printer（打印与「打印到 PDF」共用，可离线测）。"""
        qimg = self.canvas._transformed()
        if qimg is None or qimg.isNull():
            return
        from PySide6.QtPrintSupport import QPrinter
        page = printer.pageRect(QPrinter.Unit.DevicePixel)
        if page.width() <= 0 or page.height() <= 0:
            return
        iw, ih = qimg.width(), qimg.height()
        if iw <= 0 or ih <= 0:
            return
        scale = min(page.width() / iw, page.height() / ih)
        w, h = iw * scale, ih * scale
        x = page.x() + (page.width() - w) / 2.0
        y = page.y() + (page.height() - h) / 2.0
        painter = QPainter(printer)
        try:
            painter.drawImage(QRectF(x, y, w, h), qimg)
        finally:
            painter.end()

    def _build_ctx_menu(self) -> QMenu:
        """画布右键菜单（复刻看图软件截图顺序；每右键现建、状态现算）。"""
        has = self.canvas.has_image()
        has_path = bool(self.path) and os.path.exists(self.path)
        m = QMenu(self)
        a_all = m.addAction("全选文字")
        a_all.setEnabled(False)       # 本地图片无文字层：保留菜单项但禁用
        a_all.setToolTip("本地图片没有可选文字层")
        a_save = m.addAction(
            "图片另存为",
            lambda: self._save_as(os.path.basename(self.path)
                                  if self.path else "image.png"))
        a_copy = m.addAction("复制图片", self._copy_image)
        a_addr = m.addAction("复制图片地址", self._copy_image_addr)
        a_addr.setToolTip("复制图片地址（file:/// 形式的绝对路径）")
        a_print = m.addAction("打印", self._print)
        a_save.setEnabled(has)
        a_copy.setEnabled(has)
        a_print.setEnabled(has)
        a_addr.setEnabled(has_path)
        m.addSeparator()
        a_rot = m.addAction("逆时针旋转", lambda: self.rotate_view(-90))
        a_rot.setEnabled(has)
        m.addSeparator()
        a_folder = m.addAction("打开所在文件夹", self._reveal_in_folder)
        a_folder.setEnabled(has_path)
        return m

    # ---- W77 批3：压缩弹窗 ----
    def _show_hint(self, text: str) -> None:
        """非模态提示（W89）：顶部居中显示 3 秒后自动隐藏，不打断操作。"""
        self._hint_lbl.setText(text)
        self._hint_lbl.adjustSize()
        self._hint_lbl.show()
        self._hint_lbl.raise_()
        self._hint_timer.start(3000)

    def _open_compress(self) -> None:
        """压缩钮：有图时开模态压缩弹窗；用户改过的目标值跨重开保留。"""
        if not self.canvas.has_image() or not self.path:
            return
        if os.path.splitext(self.path)[1].lower() == ".pdf":
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "压缩", "PDF 源暂不支持压缩")
            return
        w = int(self.info.get("width") or 0)
        h = int(self.info.get("height") or 0)
        if w <= 0 or h <= 0:
            import core
            w, h = core.read_size(self.path)
        dlg = CompressDialog(self.path, w, h,
                             preset_mb=getattr(self, "_compress_mb_cache", None),
                             parent=self)
        dlg.exec()
        # 关弹窗后记住当前数值：用户手改过的目标值在切换/重开源图时不被覆盖
        # （只有点「智能」才重算，见 CompressDialog.smart_target）。
        self._compress_mb_cache = dlg.spin_mb.value()
        # W89：导出成功 → 看图页非模态提示（对话框已自行关闭）
        exported = (dlg.result or {}).get("exported")
        if exported:
            self._show_hint(f"已导出：{exported}")

    # ---- 打开 ----
    def open(self, path: str) -> bool:
        path = os.path.abspath(path)
        if os.path.splitext(path)[1].lower() == ".pdf":
            return self.open_pdf(path)
        try:
            frames = load_frames(path)
        except Exception as e:                # noqa: BLE001
            raise RuntimeError(f"打开失败：{type(e).__name__}: {e}") from e
        self.path = path
        self.frames = frames
        self.pages = []
        self.frame_index = 0
        self.info = image_info(path)
        self._show_frame(0, keep_view=False)
        self.strip.set_directory(path)
        self.btn_convert.setEnabled(True)
        self.btn_convert.setToolTip("转格式：PDF / Word / Excel")
        self.btn_compress.setEnabled(True)
        self.btn_compress.setToolTip("压缩：目标体积 / 分辨率")
        self.btn_print.setEnabled(True)       # 批4：有图即可打印
        self.btn_print.setToolTip("打印当前图片")
        self.fileOpened.emit(path)
        return True

    def open_pdf(self, path: str) -> bool:
        """PDF 多页：用 QtPdf 渲染每页成 QImage。"""
        try:
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtGui import QImage as _QImage
        except Exception as e:                # noqa: BLE001
            raise RuntimeError(f"当前 PySide6 没有 QtPdf 模块：{e}") from e
        doc = QPdfDocument(self)
        status = doc.load(path)
        if status != QPdfDocument.Error.None_:   # noqa: N805
            raise RuntimeError(f"PDF 打开失败：{doc.error()}")
        self.path = path
        self.frames = []
        self.pages = [doc.page(i) for i in range(doc.pageCount())]
        self.page_index = 0
        self.info = {
            "path": path, "name": os.path.basename(path),
            "size": os.path.getsize(path) if os.path.exists(path) else 0,
            "format": "PDF", "mode": "-",
            "width": 0, "height": 0, "dpi": None, "frames": 1, "exif": {},
            "pages": doc.pageCount(),
        }
        self._pdf_doc = doc
        self._show_page(0)
        self.btn_convert.setEnabled(False)
        self.btn_convert.setToolTip("PDF 源暂不支持转格式")
        self.btn_compress.setEnabled(False)
        self.btn_compress.setToolTip("PDF 源暂不支持压缩")
        self.btn_print.setEnabled(True)       # 批4：PDF 页也可打印当前页
        self.btn_print.setToolTip("打印当前页")
        self.fileOpened.emit(path)
        return True

    # ---- 显示 ----
    def _show_frame(self, i: int, *, keep_view: bool = True):
        if not self.frames:
            return
        self.frame_index = i % len(self.frames)
        self.canvas.set_image(self.frames[self.frame_index],
                              keep_view=keep_view)
        self._refresh_info()
        self._sync_fit_ui()                    # W105③：切图后同步适应按钮

    def _show_page(self, i: int):
        if not self.pages:
            return
        self.page_index = i % len(self.pages)
        qimg: QImage = self.pages[self.page_index]
        if isinstance(qimg, QImage):
            self.canvas.set_qimage(qimg)
        self._refresh_info()
        self._sync_fit_ui()

    def _refresh_info(self):
        import numpy as np  # 惰性 import：模块导入不依赖 numpy

        arr = None
        if self.frames:
            arr = np.asarray(self.frames[self.frame_index])
        self.panel.set_info(self.info, arr)

    def _on_hover(self, x: int, y: int):
        if not self.frames:
            return
        import numpy as np  # 惰性 import：模块导入不依赖 numpy

        arr = np.asarray(self.frames[self.frame_index])
        if 0 <= y < arr.shape[0] and 0 <= x < arr.shape[1]:
            px = arr[y, x]
            self.panel._lines.setText(  # noqa: SLF001
                self.panel._lines.text().split("\n像素：")[0]
                + f"\n像素：({x}, {y}) RGB=({px[0]}, {px[1]}, {px[2]})")

    # ---- 公共动作（给菜单 / 工具栏 / 测试调用）----
    def zoom_in(self):
        from PySide6.QtCore import QPoint as _Q
        self.canvas.zoom_at(1.25, _Q(self.canvas.width() // 2,
                                     self.canvas.height() // 2))

    def zoom_out(self):
        from PySide6.QtCore import QPoint as _Q
        self.canvas.zoom_at(1 / 1.25, _Q(self.canvas.width() // 2,
                                         self.canvas.height() // 2))

    def fit_window(self):
        self.canvas.fit_window()
        self._sync_fit_ui()

    def fit_width(self):
        self.canvas.fit_width()
        self._sync_fit_ui()

    def fit_initial(self):
        """W105③ 首屏适应：长图按宽度铺满，普通图整图适应。"""
        self.canvas.fit_initial()
        self._sync_fit_ui()

    def _sync_fit_ui(self):
        """W105③：长图时工具栏「适应窗口」→「适应宽度」并显示 muted 提示。"""
        try:
            long_img = self.canvas.is_long_image()
            self.btn_fit.setText("适应宽度" if long_img else "适应窗口")
            self.lbl_fit_hint.setVisible(long_img)
        except Exception:                       # noqa: BLE001 测试期半初始化容错
            pass

    def actual_size(self):
        self.canvas.actual_size()
        self._sync_fit_ui()

    def rotate_view(self, angle: int = 90):
        self.canvas.rotate_view(angle)
        self._sync_fit_ui()

    def flip_view(self, horizontal: bool = True):
        self.canvas.flip_view(horizontal)
        self._sync_fit_ui()

    def reset_view(self):
        self.canvas.reset_view()
        self._sync_fit_ui()

    def set_dark(self, dark: bool):
        self.canvas.set_dark(dark)

    def next_frame(self) -> Optional[str]:
        if self.pages:
            self.page_index = (self.page_index + 1) % len(self.pages)
            self._show_page(self.page_index)
            return f"第 {self.page_index + 1}/{len(self.pages)} 页"
        if len(self.frames) > 1:
            self._show_frame(self.frame_index + 1, keep_view=True)
            return f"第 {self.frame_index + 1}/{len(self.frames)} 帧"
        # 单帧：切同目录下一张
        p = self.strip.step(+1)
        if p:
            self.open(p)
            return os.path.basename(p)
        return None

    def prev_frame(self) -> Optional[str]:
        if self.pages:
            self.page_index = (self.page_index - 1) % len(self.pages)
            self._show_page(self.page_index)
            return f"第 {self.page_index + 1}/{len(self.pages)} 页"
        if len(self.frames) > 1:
            self._show_frame(self.frame_index - 1, keep_view=True)
            return f"第 {self.frame_index + 1}/{len(self.frames)} 帧"
        p = self.strip.step(-1)
        if p:
            self.open(p)
            return os.path.basename(p)
        return None

    # ---- 键盘 ----
    def keyPressEvent(self, event: QKeyEvent) -> None:        # noqa: N802
        k = event.key()
        mod = event.modifiers()
        if k in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self.prev_frame()
            event.accept()
            return
        if k in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self.next_frame()
            event.accept()
            return
        if k == Qt.Key.Key_F11:
            self._toggle_fullscreen()
            event.accept()
            return
        if k == Qt.Key.Key_0 and mod & Qt.KeyboardModifier.ControlModifier:
            self.actual_size()
            event.accept()
            return
        if k == Qt.Key.Key_0:
            self.actual_size()
            event.accept()
            return
        if k in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_in()
            event.accept()
            return
        if k in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore):
            self.zoom_out()
            event.accept()
            return
        if k == Qt.Key.Key_F:
            self.fit_window()
            event.accept()
            return
        if k == Qt.Key.Key_W:
            self.fit_width()
            event.accept()
            return
        super().keyPressEvent(event)

    def _toggle_fullscreen(self):
        w = self.window()
        if w.isFullScreen():
            w.showNormal()
        else:
            w.showFullScreen()


# ==========================================================================
# W77 批3：压缩弹窗（复刻参考截图）
# ==========================================================================

# 源文件扩展名 → core.FORMATS 目标键：压缩保持源格式，只在源格式没有
# 对应压缩目标时（ppm/ico 等）落到 jpeg；jxl/jp2 走 ffmpeg 路径（无
# ffmpeg 时 core 会如实报错，不静默换格式）。
_COMP_FMT = {
    ".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".jpe": "jpeg",
    ".jfif": "jpeg", ".webp": "webp", ".avif": "avif", ".bmp": "bmp",
    ".tif": "tiff", ".tiff": "tiff", ".gif": "gif",
    ".jxl": "jxl", ".jp2": "jp2", ".j2k": "jp2",
    ".ppm": "png", ".pgm": "png", ".pbm": "png", ".dib": "bmp",
    ".ico": "png",
}


def _fmt_mb(mb: float) -> str:
    """MB 显示（W89）：1 位小数，整数去尾零——73.0→「73」、9.46→「9.5」。

    参考截图「73MB→9MB」按实际字节 /10^6 换算后走此格式。
    """
    s = f"{mb:.1f}"
    return s[:-2] if s.endswith(".0") else s


# 成功态主按钮「导出」（蓝色主样式；widget 级局部 QSS，随按钮文案一起换）
# W110①：原 #2f6fed/#3f7dff/#8fb1f7 字面量 → theme brand 令牌（hover 用
# brand-hover，禁用态自调深浅，避免浅色主题下浅蓝底白字）。
def _export_qss() -> str:
    return ("QPushButton{background:%s; color:%s; border:none;"
            " border-radius:4px; padding:6px 18px; font-weight:bold;}"
            " QPushButton:hover{background:%s;}"
            " QPushButton:disabled{background:%s; color:%s;}"
            % (_tok("brand"), _tok("ink", "#ffffff"), _tok("brand-hover"),
               _tok("brand-hover"), _tok("ink", "#ffffff")))


def _make_compress_tmp(prefix: str = "nkart_compress_") -> str:
    """W121 B5：可写兜底链建临时目录——系统 TEMP → %LOCALAPPDATA%\\Nkart\\tmp
    → exe 目录（frozen）/ cwd。逐级实建，回退记 warning（不再像旧版
    tempfile.mkdtemp 那样静默落到 exe 目录，只读 Program Files 直接失败）；
    全链失败抛 RuntimeError（消息带各级原因），由 _run 捕获显示。"""
    import logging
    import sys
    import tempfile
    log = logging.getLogger("nkart")
    cands: list[str] = []
    for k in ("TEMP", "TMP"):
        v = os.environ.get(k)
        if v and v not in cands:
            cands.append(v)
    la = os.environ.get("LOCALAPPDATA")
    if la:
        cands.append(os.path.join(la, "Nkart", "tmp"))
    if getattr(sys, "frozen", False):
        cands.append(os.path.dirname(os.path.abspath(sys.executable)))
    else:
        cands.append(os.getcwd())
    errs: list[str] = []
    for i, c in enumerate(cands):
        try:
            os.makedirs(c, exist_ok=True)
            d = tempfile.mkdtemp(prefix=prefix, dir=c)
            if i:
                log.warning("压缩临时目录回退到 %s（前序候选不可写：%s）",
                            d, "; ".join(errs))
            return d
        except OSError as e:
            errs.append(f"{c}: {e}")
    raise RuntimeError("无法创建压缩临时目录，已尝试：" + "; ".join(errs))


class CompressDialog(QDialog):
    """压缩弹窗（W77 批3，W89 按参考截图优化）：目标大小（MB，10^6 字节）
    + 分辨率联动 + 进度/取消 + 成功态导出。

    行1「大小」：数值 + MB 单位下拉 + 「智能」钮（按原图 50% 向下取整到
    0.1MB、下限 0.1MB 写入数值框，tooltip「按原图自动建议」，旁边小字
    显示来源「原图 X MB → 建议 Y MB」）。数值只在点「智能」时重算，
    用户手改过的值跨重开保留（ImageViewer._compress_mb_cache）。

    行2「分辨率」：宽 × 高，锁链钮锁比例联动，初始 = 当前图尺寸；与原图
    相同时不传显式宽高（core 规则 A 下显式尺寸会锁死不许缩，反而压不
    到预算）。

    行3：状态行 + 「压缩…/导出」主钮 + 「取消」。
    - 压缩中：大小/单位/智能/分辨率/锁链全部禁用，主钮禁用，状态行滚动
      显示「压缩中…N%」；取消置标志中止（core 清理 .part/探测目录）。
    - 成功态（不弹 QMessageBox）：状态行绿色「✓ 已成功从 X MB 压缩至
      Y MB」（按实际字节换算），主钮变蓝色「导出」——QFileDialog 选位置
      （默认名走 core.convert_output_path 红线：源目录+<stem>_converted，
      不覆盖原图/已有），确认后把临时文件写到所选路径并关闭弹窗，看图页
      给非模态提示；导出前取消/关闭 → 删除临时文件，不留半成品。
    - 结果先落在系统临时目录（不写源目录），只有「导出」才落盘。
    """

    def __init__(self, src: str, src_w: int, src_h: int,
                 preset_mb: Optional[float] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("图片压缩")
        self.setModal(True)
        self.src = src
        self.src_w = max(1, int(src_w))
        self.src_h = max(1, int(src_h))
        self._cancelled = False
        self._running = False
        self._block_link = False
        self.result: dict = {}
        self._progress_log: list[str] = []
        self._tmp_dir: Optional[str] = None   # W89：压缩结果临时目录（导出才落盘）
        self._tmp_path: Optional[str] = None

        root = QVBoxLayout(self)

        # 行1：大小 [数值] [MB] [智能] + 来源提示
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("大小"))
        self.spin_mb = QDoubleSpinBox()
        self.spin_mb.setRange(0.1, 10240.0)
        self.spin_mb.setDecimals(1)
        self.spin_mb.setSingleStep(0.1)
        self.spin_mb.setKeyboardTracking(False)
        self.spin_mb.setToolTip("目标体积（MB = 10^6 字节）")
        row1.addWidget(self.spin_mb)
        self.combo_unit = QComboBox()          # W89：单位下拉（对齐参考图）
        self.combo_unit.addItem("MB")
        self.combo_unit.setMaximumWidth(72)
        self.combo_unit.setToolTip("体积单位（MB = 10^6 字节）")
        row1.addWidget(self.combo_unit)
        self.btn_smart = QPushButton("智能")
        self.btn_smart.setToolTip("按原图自动建议")
        self.btn_smart.clicked.connect(self.smart_target)
        row1.addWidget(self.btn_smart)
        self.lbl_hint = QLabel("")
        row1.addWidget(self.lbl_hint, 1)
        root.addLayout(row1)

        # 行2：分辨率 宽 × 高（🔒 锁比例联动，初始 = 原图尺寸）
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("分辨率"))
        self.spin_w = QSpinBox()
        self.spin_w.setRange(1, 65535)
        self.spin_w.setKeyboardTracking(False)
        self.spin_w.setToolTip("输出宽度（像素）")
        self.spin_h = QSpinBox()
        self.spin_h.setRange(1, 65535)
        self.spin_h.setKeyboardTracking(False)
        self.spin_h.setToolTip("输出高度（像素）")
        self.btn_lock = QToolButton()
        self.btn_lock.setCheckable(True)
        self.btn_lock.setChecked(True)
        self.btn_lock.setText("\U0001F517")
        self.btn_lock.setToolTip("锁定宽高比例")
        row2.addWidget(self.spin_w)
        row2.addWidget(QLabel("×"))
        row2.addWidget(self.spin_h)
        row2.addWidget(self.btn_lock)
        row2.addWidget(QLabel(f"原图 {self.src_w}×{self.src_h}"))
        row2.addStretch(1)
        root.addLayout(row2)

        # 行3：压缩… / 取消 + 状态行
        row3 = QHBoxLayout()
        self.btn_go = QPushButton("压缩…")
        self.btn_go.clicked.connect(self._on_go)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.clicked.connect(self._on_cancel)
        self.lbl_progress = QLabel("")
        row3.addWidget(self.btn_go)
        row3.addWidget(self.btn_cancel)
        row3.addWidget(self.lbl_progress, 1)
        root.addLayout(row3)

        # 联动（先接信号再设初值：初值与原图一致，联动结果自洽）
        self.spin_w.valueChanged.connect(self._on_w_changed)
        self.spin_h.valueChanged.connect(self._on_h_changed)
        self.spin_w.setValue(self.src_w)
        self.spin_h.setValue(self.src_h)

        # 目标体积初值：用户上次输入优先，否则按原图给建议
        try:
            self._src_mb = os.path.getsize(src) / 1_000_000.0
        except OSError:
            self._src_mb = 0.0
        if preset_mb and preset_mb > 0:
            self.spin_mb.setValue(min(float(preset_mb), 10240.0))
            self.lbl_hint.setText(f"上次目标 {preset_mb:.1f} MB")
        else:
            self.smart_target()

    # ---- 智能建议 ----
    def smart_target(self) -> None:
        """智能：原图体积的 50%，向下取整到 0.1MB，下限 0.1MB。"""
        sug = math.floor(self._src_mb * 0.5 * 10.0) / 10.0
        sug = max(0.1, sug)
        self.spin_mb.setValue(sug)
        self.lbl_hint.setText(
            f"原图 {self._src_mb:.1f} MB → 建议 {sug:.1f} MB")

    # ---- 分辨率联动 ----
    def _on_w_changed(self, w: int) -> None:
        if self._block_link or not self.btn_lock.isChecked():
            return
        self._block_link = True
        self.spin_h.setValue(
            max(1, int(round(w * self.src_h / float(self.src_w)))))
        self._block_link = False

    def _on_h_changed(self, h: int) -> None:
        if self._block_link or not self.btn_lock.isChecked():
            return
        self._block_link = True
        self.spin_w.setValue(
            max(1, int(round(h * self.src_w / float(self.src_h)))))
        self._block_link = False

    # ---- 执行 ----
    def _target_key(self) -> str:
        ext = os.path.splitext(self.src)[1].lower()
        return _COMP_FMT.get(ext, "jpeg")

    def _run(self) -> dict:
        """执行压缩（不弹任何框，可测）：写 self.result 并返回。

        result = {"ok": bool, "cancelled": bool, "dst": str | None,
                  "dst_size": int, "message": str}
        取消 / 失败路径不留半成品（core 清理 .part 与探测目录）。
        """
        import core
        import tempfile
        self._cancelled = False
        key = self._target_key()
        # W89：先压到系统临时目录（不写源目录），「导出」时才落盘；
        # 取消/关闭即删，不留半成品。W121 B5：改走可写兜底链（不再静默
        # 落到 exe 目录）。
        self._cleanup_tmp()
        self._tmp_dir = _make_compress_tmp()
        dst = os.path.join(self._tmp_dir, f"result{core.format_ext(key)}")
        tw, th = self.spin_w.value(), self.spin_h.value()
        explicit = (tw != self.src_w or th != self.src_h)
        job = core.JobSpec(
            src=self.src, dst=dst, target=key,
            # MB = 10^6（口径与主界面「压到指定大小」一致）
            target_bytes=int(round(self.spin_mb.value() * 1_000_000)),
            target_width=tw if explicit else 0,
            target_height=th if explicit else 0,
            keep_ratio=True, strategy="balanced", quality=92,
        )

        def on_progress(pct: float, stage: str) -> None:
            text = f"压缩中…{int(pct)}%"
            self._progress_log.append(text)
            # W89：进度上状态行；按钮保持「压缩…」文案并置灰（参考图 A）
            self.lbl_progress.setText(text)
            from PySide6.QtWidgets import QApplication
            QApplication.processEvents()    # 让「取消」随时可点

        def should_cancel() -> bool:
            from PySide6.QtWidgets import QApplication
            QApplication.processEvents()    # 搜索循环里也能响应取消
            return self._cancelled

        self._running = True
        self.lbl_progress.setStyleSheet("")    # 清成功态绿色
        self.btn_go.setStyleSheet("")          # 清导出态蓝样式
        self.btn_go.setText("压缩…")
        self.btn_go.setEnabled(False)
        self._set_inputs_enabled(False)        # W89：压缩中输入项整体置灰
        try:
            res = core.compress_to_size(job, progress=on_progress,
                                        should_cancel=should_cancel)
        except core.Cancelled:
            self.result = {"ok": False, "cancelled": True, "dst": None,
                           "dst_size": 0, "message": "已取消，未生成文件"}
            self.lbl_progress.setText("已取消（未生成文件）")
            self._cleanup_tmp()
            return self.result
        except Exception as e:                # noqa: BLE001
            self.result = {"ok": False, "cancelled": False, "dst": None,
                           "dst_size": 0, "message": str(e)}
            self.lbl_progress.setText(f"失败：{e}")
            self._cleanup_tmp()
            return self.result
        finally:
            self._running = False
            self.btn_go.setEnabled(True)
            self.btn_go.setText("压缩…")
            self._set_inputs_enabled(True)

        self.result = {"ok": bool(res.ok), "cancelled": False,
                       "dst": res.dst if res.ok else None,
                       "dst_size": int(res.dst_size), "message": res.message}
        if res.ok:
            self._tmp_path = res.dst
            self._enter_success()             # W89：成功态，不弹 QMessageBox
        else:
            self._cleanup_tmp()
            self.lbl_progress.setText(res.message)
        return self.result

    # ---- 按钮 ----
    def _on_go(self) -> None:
        if self._running:
            return
        if self.result.get("ok") and self._tmp_path:
            self._export()                   # 成功态：主钮 =「导出」
            return
        r = self._run()
        if r.get("cancelled"):
            return                          # 留在弹窗里，可改参数重试
        if not r.get("ok"):
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "压缩失败",
                                r.get("message") or "未知错误")
        # 成功不弹框：_run 已切到成功态（绿色成功行 +「导出」主钮）

    def _enter_success(self) -> None:
        """成功态（W89）：绿色成功行按实际字节换算 + 主钮变「导出」。"""
        res_mb = self.result["dst_size"] / 1_000_000.0
        self.lbl_progress.setStyleSheet(
            "color:%s; font-weight:bold;" % _tok("success-fg", "#3fb950"))
        self.lbl_progress.setText(
            f"✓ 已成功从 {_fmt_mb(self._src_mb)}MB 压缩至 "
            f"{_fmt_mb(res_mb)}MB")
        self.btn_go.setText("导出")
        self.btn_go.setEnabled(True)
        self.btn_go.setStyleSheet(_export_qss())

    def _export(self) -> None:
        """导出（W89）：QFileDialog 选位置（默认名走 convert_output_path
        红线），把临时结果写到所选路径，成功后关弹窗（看图页给提示）。"""
        import core
        import shutil
        from PySide6.QtWidgets import QFileDialog
        ext = core.format_ext(self._target_key())
        default = core.convert_output_path(self.src, ext)
        chosen, _ = QFileDialog.getSaveFileName(
            self, "导出压缩结果", default, f"图片 (*{ext})")
        if not chosen:
            return                          # 未选：留在成功态，可再点导出/取消
        chosen = os.path.abspath(chosen)
        if os.path.normcase(chosen) == os.path.normcase(
                os.path.abspath(self.src)):
            # 红线：用户选中原图 → 改写 _converted 名，绝不覆盖原图
            chosen = core.convert_output_path(self.src, ext)
        try:
            shutil.copyfile(self._tmp_path, chosen)
        except Exception as e:              # noqa: BLE001
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "导出", f"写入失败：{e}")
            return
        self.result["exported"] = chosen
        self._cleanup_tmp()
        self.accept()

    def _cleanup_tmp(self) -> None:
        """删临时压缩结果（W89）：取消/关闭/导出后不留半成品。"""
        if self._tmp_dir:
            import shutil
            shutil.rmtree(self._tmp_dir, ignore_errors=True)
        self._tmp_dir = None
        self._tmp_path = None

    def _set_inputs_enabled(self, on: bool) -> None:
        """压缩中输入项整体置灰（W89 参考图 A）：大小/单位/智能/分辨率/锁链。"""
        for w in (self.spin_mb, self.combo_unit, self.btn_smart,
                  self.spin_w, self.spin_h, self.btn_lock):
            w.setEnabled(on)

    def done(self, result) -> None:         # noqa: A003
        # 关闭/取消/导出完成统一收口：未导出的临时结果一律删除
        if not self.result.get("exported"):
            self._cleanup_tmp()
        super().done(result)

    def _on_cancel(self) -> None:
        if self._running:
            self._cancelled = True          # 下一个取消点中止，不留半成品
            self.lbl_progress.setText("正在取消…")
            return
        self.reject()

    def closeEvent(self, event) -> None:    # noqa: N802
        # 运行中点 ×：先请求中止，不直接关（避免半途弹框挂在已关窗口上）
        if self._running:
            self._cancelled = True
            self.lbl_progress.setText("正在取消…")
            event.ignore()
            return
        if not self.result.get("exported"):
            self._cleanup_tmp()             # W89：关闭即删临时结果，不留半成品
        super().closeEvent(event)
