# -*- coding: utf-8 -*-
"""W244 ⑥ 右缘防抖回归（独立脚本，跑 0c7715c 快照代码）。

信息面板开 + 增强内容加载后（demo_exif.jpg 的完整 image_info），
沿主图右缘来回移动鼠标 80 步，画布/面板 rect 全程逐拍不变。
"""
import os
import sys

os.environ.setdefault("NKART_NO_SETTINGS", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "w244_snapshot"))
DEMO = os.path.join(HERE, "w242_shots", "_src", "demo_exif.jpg")

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import viewer as V  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
    print("ok" if cond else "FAIL", msg)


# 渐变大图（像素读数内容随位置变化，逼出文本长度变化）
h, w = 1920, 1080
xx = np.linspace(0, 255, w, dtype=np.uint8)[None, :]
yy = np.linspace(0, 255, h, dtype=np.uint8)[:, None]
arr = np.dstack([np.broadcast_to(xx, (h, w)),
                 np.broadcast_to(yy, (h, w)),
                 ((np.arange(h)[:, None] + np.arange(w)[None, :]) * 7) % 256]
                ).astype(np.uint8)
src = os.path.join(HERE, "w244_smoke", "_src")
os.makedirs(src, exist_ok=True)
p = os.path.join(src, "debounce.png")
Image.fromarray(arr).save(p)

v = V.ImageViewer()
v.resize(1440, 900)
v.show()
try:
    assert v.open(p) and v.wait_loaded(), "打开样张失败"
    for _ in range(8):
        app.processEvents()
    cv = v.canvas
    cv.zoom_at(1.45, cv.rect().center())
    v.panel.setVisible(True)
    # 增强内容加载：用 demo_exif.jpg 的完整 info（格式/EXIF/ICC/主色调卡片全有）
    info = V.image_info(DEMO)
    v.panel.set_info(info)
    for _ in range(10):
        app.processEvents()
    check(v.panel.width() == 256, "面板固定 256：%d" % v.panel.width())
    check(v.panel._fmt_lines.text() not in ("", "—"),
          "增强内容已加载（格式卡）：%r" % v.panel._fmt_lines.text()[:40])
    check("ICC" in v.panel._color_lines.text(), "增强内容已加载（色彩卡）")
    geo0 = (cv.geometry().getRect(), v.panel.geometry().getRect())
    moved = 0
    y = cv.height() // 2
    for k in range(80):
        x = cv.width() - 12 - (k % 8) * 4
        ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(x, y),
                         Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier)
        cv.mouseMoveEvent(ev)
        moved += 1
        # 逐拍检查（不是只查首尾）
        g = (cv.geometry().getRect(), v.panel.geometry().getRect())
        if g != geo0:
            check(False, "第 %d 步几何跳动：%s → %s" % (moved, geo0, g))
            break
        if k % 10 == 0:
            for _ in range(2):
                app.processEvents()
    else:
        check(True, "80 步逐拍几何稳定")
    for _ in range(8):
        app.processEvents()
    geo1 = (cv.geometry().getRect(), v.panel.geometry().getRect())
    check(geo1 == geo0, "全程首尾一致：%s" % (geo1 == geo0,))
    check(v.panel.width() == 256, "结束时面板仍 256：%d" % v.panel.width())
    check("像素：" in v.panel._lines.text(), "悬停读数已追加但几何未变")
    # 截图存证
    out = os.path.join(HERE, "w244_smoke", "s_debounce_panel.png")
    v.grab().save(out)
    print("shot:", out)
finally:
    v.close()

print("W244_DEBOUNCE:", "PASS" if not fails else ("FAIL %d" % len(fails)))
for f in fails:
    print("  -", f)
sys.exit(0 if not fails else 1)
