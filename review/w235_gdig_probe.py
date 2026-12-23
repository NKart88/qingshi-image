# -*- coding: utf-8 -*-
"""W235 探针：确认 ffmpeg gdigrab 在 DPR 2 下 offset/video_size 的像素口径。"""
import os
import sys
import time
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest

app = QApplication.instance() or QApplication(sys.argv)
from design import theme_manager as tm
import app as app_mod

tm.apply(app, "dark")
win = app_mod.MainWindow()
win.move(0, 0)
win.resize(1440, 810)
win.show()
QTest.qWait(600)
print("win size", win.width(), win.height(), "dpr", win.devicePixelRatioF())
print("win pos", win.x(), win.y())
tl = win.mapToGlobal(QPoint(0, 0))
print("client top-left global", tl.x(), tl.y())
print("screen", app.primaryScreen().size(), app.primaryScreen().devicePixelRatio())
win.raise_()
win.activateWindow()
QTest.qWait(300)

for tag, (ox, oy, vw, vh) in {
    "2x": (0, 0, 2880, 1620),
    "1x": (0, 0, 1440, 810),
}.items():
    out = os.path.join(HERE, "w235_gdig_%s.png" % tag)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "gdigrab",
           "-framerate", "10", "-draw_mouse", "0",
           "-offset_x", str(ox), "-offset_y", str(oy),
           "-video_size", "%dx%d" % (vw, vh), "-i", "desktop",
           "-frames:v", "1", out]
    p = subprocess.run(cmd, capture_output=True)
    print("[%s]" % tag, "rc", p.returncode, "exists", os.path.exists(out),
          "err", p.stderr.decode("utf-8", "replace")[-400:])
    if os.path.exists(out):
        from PIL import Image
        im = Image.open(out)
        print("   ->", im.size)
win.close()
QTest.qWait(200)
