# -*- coding: utf-8 -*-
"""W185 尺寸探针：空态页最小尺寸 vs offscreen 屏。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from editor_ui import MediaWindow  # noqa: E402

scr = app.primaryScreen().availableGeometry()
print("screen", scr.width(), scr.height())
mw = MediaWindow()
print("mw sizeHint", mw.sizeHint().width(), mw.sizeHint().height())
print("mw minSizeHint", mw.minimumSizeHint().width(), mw.minimumSizeHint().height())
print("empty minSizeHint", mw._empty.minimumSizeHint().width(),
      mw._empty.minimumSizeHint().height())
mw.show()
for _ in range(5):
    app.processEvents()
print("after show", mw.width(), mw.height())
print("root min", mw._empty_root.minimumSizeHint().width(),
      mw._empty_root.minimumSizeHint().height())
print("root size", mw._empty_root.width(), mw._empty_root.height())
mw.close()
mw = None
app.processEvents()
