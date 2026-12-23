# -*- coding: utf-8 -*-
r"""W193 官网批量页图重截（新批量页 UI，1820x1024@2x，进程内 grab）。

产出/覆盖：site_assets\01-批量首屏.png（浅）、01-批量首屏-深色.png（新）、
12-设置-浅.png、13-设置-深.png；并复制到 site_assets\1.4.1-2026-12-22\。
用法：C:\Python314\python.exe -X utf8 review\w193_site_batch.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import app as app_mod  # noqa: E402

OUT = os.path.join(ROOT, "site_assets")
ARCH = os.path.join(OUT, "1.4.1-2026-12-22")
os.makedirs(ARCH, exist_ok=True)
DEMO = os.path.join(HERE, "_site_demo")
IMGS = [os.path.join(DEMO, n) for n in ("demo1.png", "demo2.png", "demo3.png")]
INI = os.path.join(tempfile.mkdtemp(prefix="w193_site_"), "s.ini")
app_mod.QSettings = lambda *a, **k: QSettings(INI, QSettings.Format.IniFormat)
W, H = 1820, 1024
ok = []


def _pump(n=16):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    path = os.path.join(OUT, name)
    img = widget.grab().toImage()
    img.save(path)
    shutil.copyfile(path, os.path.join(ARCH, name))
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 8000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (name, img.width(), img.height(), size,
                                       "OK" if good else "FAIL"))


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s)" % theme
    if os.path.exists(INI):
        os.remove(INI)
    win = app_mod.MainWindow()
    win.resize(W, H)
    win.show()
    win._goto_page(0)
    _pump(18)
    # 01 添加步骤：空队列 + 预设磁贴（新步骤条）
    shot(win, "01-批量首屏.png" if theme == "light"
         else "01-批量首屏-深色.png")
    # 12/13 设置步骤：左侧队列 + 右侧卡列（新批量页）
    win.add_paths(IMGS)
    _pump(16)
    win._goto_page(1)
    _pump(24)
    shot(win, "12-设置-浅.png" if theme == "light" else "13-设置-深.png")
    win.close()
    _pump(8)

print("W193 SITE %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                 sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
