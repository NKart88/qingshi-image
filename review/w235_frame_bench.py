# -*- coding: utf-8 -*-
"""W235 探针：量 QWidget.render / pixmap 保存 / processEvents 的每帧耗时。"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QColor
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
win._goto_page(1)
QTest.qWait(300)
prods = os.path.join(HERE, "_w235_demo", "products")
files = [os.path.join(prods, n) for n in sorted(os.listdir(prods))[:8]]
win.add_paths(files)
QTest.qWait(500)

pm = QPixmap(1440, 810)
out = os.path.join(HERE, "w235_bench.jpg")

def bench(fn, n=20):
    t = time.perf_counter()
    for _ in range(n):
        fn()
    return (time.perf_counter() - t) / n * 1000.0

def do_render():
    pm.fill(QColor(0, 0, 0))
    win.render(pm)

def do_save():
    pm.save(out, "JPG", 92)

def do_grab():
    img = win.grab()
    img.save(out, "JPG", 92)

def do_proc():
    app.processEvents()

print("render  ms/frame %.1f" % bench(do_render))
print("save    ms/frame %.1f" % bench(do_save))
print("grab    ms/frame %.1f" % bench(do_grab))
print("proc    ms/call  %.2f" % bench(do_proc, 50))
print("widget size", win.width(), win.height(), "dpr", win.devicePixelRatioF())

from PySide6.QtGui import QImage
t = time.perf_counter()
n = 30
for _ in range(n):
    pm2 = QPixmap(1440, 810)
    win.render(pm2)
    im = pm2.toImage().convertToFormat(QImage.Format_RGBA8888)
    buf = im.constBits().tobytes()
el = time.perf_counter() - t
print("loop render+toImage+bytes ms/frame %.1f -> %.1f fps (buf %d)" % (
    el / n * 1000.0, n / el, len(buf)))
win.close()
QTest.qWait(200)
