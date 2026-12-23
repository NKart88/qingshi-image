# -*- coding: utf-8 -*-
"""W132 rev3 视觉精修：修前/修后同场景截图（viewer 底部条 + 翻页圆钮 + 顶栏分段）。

用法（offscreen）：
  $env:QT_QPA_PLATFORM='offscreen'; $env:NKART_NO_SETTINGS='1'
  $env:PYTHONIOENCODING='utf-8'
  python review\w133\shot.py before|after

输出到 review\w133\{tag}_*.png：
  {tag}_viewer.png     整窗看图（浅色，含悬浮任务条 + 左右圆钮）
  {tag}_dock.png       任务条区域 2x 放大
  {tag}_arrow.png      左翻页圆钮 4x 放大
  {tag}_title.png      顶栏 3x 放大（含看图|编辑 分段）
  {tag}_viewer_dark.png 深色主题整窗
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QFont, QImage, QPainter, QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


def _sample() -> str:
    p = os.path.join(HERE, "sample.png")
    if os.path.exists(p):
        return p
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1400, 2100
    im = Image.new("RGB", (W, H), "#f7f5ef")
    d = ImageDraw.Draw(im)
    fp = r"C:\Windows\Fonts\msyh.ttc"
    try:
        f1 = ImageFont.truetype(fp, 64)
        f2 = ImageFont.truetype(fp, 34)
    except Exception:
        f1 = f2 = ImageFont.load_default()
    d.text((140, 90), "玛拉OK 15 沉香线香 | 规格：200g", fill="#1a1a1a", font=f1)
    d.text((280, 190), "产品多视图与工艺细节展示", fill="#333333", font=f2)
    for i, (x, y, w, h, c) in enumerate([
            (150, 420, 420, 560, "#c8a06a"), (640, 420, 420, 560, "#b58b52"),
            (150, 1080, 420, 560, "#d6b689"), (640, 1080, 420, 560, "#9c7a45")]):
        d.rectangle([x, y, x + w, y + h], fill=c, outline="#5c4a30", width=4)
        d.text((x + 30, y + 30), f"产品组合拆解 {i + 1}", fill="#2b2118", font=f2)
    im.save(p)
    return p


def _zoom(img: QImage, factor: int) -> QImage:
    return img.scaled(img.width() * factor, img.height() * factor,
                      Qt.AspectRatioMode.KeepAspectRatio,
                      Qt.TransformationMode.FastTransformation)


def main() -> int:
    tag = sys.argv[1] if len(sys.argv) > 1 else "before"
    app = QApplication.instance() or QApplication(sys.argv)
    from design import theme_manager as tm
    import viewer as V
    import editor_ui as EU

    tm.apply(app, tm.LIGHT)
    src = _sample()
    out = os.path.join(HERE, tag + "_viewer.png")

    v = V.ImageViewer()
    v.resize(1280, 860)
    v.show()
    v.open(src)
    if not v.wait_loaded():
        print("LOAD_TIMEOUT")
        return 2
    for _ in range(8):
        app.processEvents()
    v._set_dock_visible(True)
    v._dock_timer.stop()
    for _ in range(8):
        app.processEvents()
    assert v.float_dock.isVisible()
    pm = v.grab()
    pm.save(out)

    # 任务条区域（2x）
    dock = v.float_dock
    tl = dock.mapTo(v, QPoint(0, 0))
    dr = QRect(max(0, tl.x() - 12), max(0, tl.y() - 6), dock.width() + 24,
               dock.height() + 12)
    _zoom(pm.toImage().copy(dr), 2).save(os.path.join(HERE, tag + "_dock.png"))
    # 左翻页圆钮（4x）
    b = v.btn_edge_prev
    bp = b.mapTo(v, QPoint(0, 0))
    br = QRect(max(0, bp.x() - 6), max(0, bp.y() - 6), b.width() + 12,
               b.height() + 12)
    _zoom(pm.toImage().copy(br), 4).save(os.path.join(HERE, tag + "_arrow.png"))
    print("arrow size:", b.width(), b.height(), "geom:", b.geometry())

    # ---- 顶栏（MediaWindow） ----
    mw = EU.MediaWindow(src)
    mw.resize(1280, 860)
    mw.show()
    for _ in range(30):
        app.processEvents()
    mw.grab().save(os.path.join(HERE, tag + "_window.png"))
    bar = mw.findChild(type(mw).mro()[0], "titleBar")
    from PySide6.QtWidgets import QWidget
    bar = mw.findChild(QWidget, "titleBar")
    bar_img = mw.grab().toImage().copy(
        QRect(0, 0, mw.width(), 40))
    _zoom(bar_img, 3).save(os.path.join(HERE, tag + "_title.png"))
    print("seg view:", mw.btn_view.size(), "edit:", mw.btn_edit.size(),
          "dock:", dock.width(), dock.height())

    # ---- 深色主题 ----
    tm.apply(app, tm.DARK)
    for _ in range(10):
        app.processEvents()
    v._set_dock_visible(True)
    v._dock_timer.stop()
    for _ in range(8):
        app.processEvents()
    v.grab().save(os.path.join(HERE, tag + "_viewer_dark.png"))
    mw.grab().save(os.path.join(HERE, tag + "_window_dark.png"))

    print("SAVED", tag)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
