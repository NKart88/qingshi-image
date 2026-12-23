# -*- coding: utf-8 -*-
"""W165 网站素材（进程内真渲染版）：QWidget.grab() 直接取窗口像素，
不碰屏幕合成 → 零桌面渗色（W164 屏抓法被桌面 IM/DS Bot 压住作废）。
产出 site_assets\\：01-批量首屏 / 02-看图页 / 03-关于页-浅色 / 04-关于页-深色。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
OUT = os.path.join(ROOT, "site_assets")
os.makedirs(OUT, exist_ok=True)
IMG = os.path.join(ROOT, "pi_test", "ocr_sample.png")

ok = []


def _pump(n=12):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    path = os.path.join(OUT, name)
    widget.grab().toImage().save(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 8000
    ok.append(good)
    print("[%s] %d bytes %s" % (name, size, "OK" if good else "FAIL"))
    return good


# ---- 01 批量首屏（MainWindow，浅色）----
assert tm.apply(app, "light"), "apply(light) 失败"
from app import MainWindow  # noqa: E402

win = MainWindow()
win.resize(1280, 860)
win.show()
_pump()
shot(win, "01-批量首屏.png")
win.close()
_pump(6)

# ---- 02 看图页（MediaWindow + viewer 打开样张）----
from editor_ui import MediaWindow  # noqa: E402

mw = MediaWindow()
mw.resize(1280, 860)
mw.show()
_pump()
v = getattr(mw, "viewer", None)
assert v is not None, "MediaWindow 无 viewer 属性"
assert v.open(IMG), "打开样张失败"
v.wait_loaded()
_pump(16)
shot(mw, "02-看图页.png")
mw.close()
_pump(6)

# ---- 03/04 关于页双主题（brand.about_dialog，包内同源）----
import brand  # noqa: E402

for theme, name in (("light", "03-关于页-浅色.png"),
                    ("dark", "04-关于页-深色.png")):
    assert tm.apply(app, theme), f"apply({theme}) 失败"
    dlg = brand.about_dialog(None)
    dlg.show()
    _pump(10)
    shot(dlg, name)
    dlg.close()
    _pump(4)

print("SITE_INPROC %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                  sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
