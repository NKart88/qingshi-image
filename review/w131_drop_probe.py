# -*- coding: utf-8 -*-
"""W131 补充验证：拖放路由（dragEnterEvent/dropEvent 收到本地图片 URL 后真的打开图）。

说明：真 OLE 拖放无法用 SendInput 合成，这里用 Qt 合成 QDragEnterEvent/QDropEvent
打进真实 MediaWindow；鼠标命中路径（WM_NCHITTEST）由 w131_real_check.py 真鼠标覆盖。
用法：python review/w131_drop_probe.py（offscreen 即可）
输出：review/w131_drop_probe.txt
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QPointF, QUrl, Qt          # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDropEvent          # noqa: E402
from PySide6.QtWidgets import QApplication                     # noqa: E402
from PIL import Image                                         # noqa: E402

app = QApplication(sys.argv)
from editor_ui import MediaWindow                             # noqa: E402

sample = os.path.join(HERE, "w131_drop_sample.png")
Image.new("RGB", (64, 48), (10, 120, 200)).save(sample)

lines = []
fails = []


def log(s):
    lines.append(str(s))
    print(s, flush=True)


mw = MediaWindow()
try:
    mw.resize(1280, 860)
    mw.show()
    for _ in range(10):
        app.processEvents()
    log("before drop: stack=%s mode=%s" % (mw.stack.currentIndex(), mw._mode))
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(sample)])
    pos = QPointF(mw.rect().center())
    de = QDragEnterEvent(pos.toPoint(), Qt.DropAction.CopyAction, md,
                         Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
    mw.dragEnterEvent(de)
    log("dragEnter accepted=%s" % de.isAccepted())
    if not de.isAccepted():
        fails.append("拖入图片 dragEnter 未接受")
    dr = QDropEvent(pos, Qt.DropAction.CopyAction, md,
                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    mw.dropEvent(dr)
    log("drop accepted=%s" % dr.isAccepted())
    if not dr.isAccepted():
        fails.append("dropEvent 未接受图片")
    loaded = False
    for _ in range(80):
        app.processEvents()
        if mw.wait_loaded(150):
            loaded = True
            break
    log("after drop: stack=%s mode=%s loaded=%s image=%s"
        % (mw.stack.currentIndex(), mw._mode, loaded,
           mw.viewer.canvas._image is not None))
    if not (loaded and mw.viewer.canvas._image is not None
            and mw.stack.currentWidget() is mw.viewer):
        fails.append("拖入后未打开图片/未切到看图页")
finally:
    mw = None
    app.processEvents()

log("RESULT: %s" % ("PASS" if not fails else "FAILS=%s" % fails))
with open(os.path.join(HERE, "w131_drop_probe.txt"), "w",
          encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
sys.exit(0 if not fails else 2)
