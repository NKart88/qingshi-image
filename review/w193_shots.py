# -*- coding: utf-8 -*-
"""W193 批量页高级感（步骤② 左队列 + 右卡列）验证截图。

进程内 grab；QSettings 隔离到临时 ini（不污染注册表）。
用法：python -X utf8 review\\w193_shots.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import app as app_mod  # noqa: E402

OUT = HERE
DEMO = os.path.join(HERE, "_site_demo")
IMGS = [os.path.join(DEMO, n) for n in ("demo1.png", "demo2.png", "demo3.png")]
INI = os.path.join(tempfile.mkdtemp(prefix="w193_shots_"), "s.ini")
app_mod.QSettings = lambda *a, **k: QSettings(INI, QSettings.Format.IniFormat)


def _pump(n=16):
    for _ in range(n):
        app.processEvents()


def shot(w, name):
    path = os.path.join(OUT, name)
    img = w.grab().toImage()
    img.save(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    print("[%s] %dx%d %d bytes %s" % (name, img.width(), img.height(), size,
                                       "OK" if size > 8000 else "FAIL"))
    return size


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s)" % theme
    win = app_mod.MainWindow()
    win.resize(1600, 1000)
    win.show()
    win._goto_page(0)
    win.add_paths(IMGS)
    _pump(20)
    win._goto_page(1)
    _pump(24)
    shot(win, "w193_after-批量设置-简单-%s.png" % tag)
    # 高级模式
    win.cmb_mode.setCurrentIndex(1)
    _pump(24)
    shot(win, "w193_after-批量设置-高级-%s.png" % tag)
    win.cmb_mode.setCurrentIndex(0)
    _pump(10)
    win._goto_page(0)
    _pump(14)
    shot(win, "w193_after-批量添加-%s.png" % tag)
    win.close()
    _pump(8)
print("W193_SHOTS DONE")
