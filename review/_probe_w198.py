# -*- coding: utf-8 -*-
"""W198 探针：746 真宽下逐面板检查是否有控件越出属性卡/窗口。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402
from PIL import Image  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

tm.apply(app, "light")
INI = os.path.join(HERE, "w213_shots", "w198_probe.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

d = os.path.join(HERE, "w198_shots", "_src")
os.makedirs(d, exist_ok=True)
p = os.path.join(d, "w198-demo.png")
if not os.path.exists(p):
    Image.new("RGB", (640, 480), (90, 140, 200)).save(p)

mw = EU.MediaWindow()
mw._geom_clamped = True
mw.resize(746, 984)
mw.show()
for _ in range(12):
    app.processEvents()
assert mw.minimumWidth() <= 746, mw.minimumWidth()
mw.open(p)
assert mw.wait_loaded(60000)
mw.set_mode("edit")
for _ in range(12):
    app.processEvents()
page = mw.page
mw.resize(746, 984)
for _ in range(12):
    app.processEvents()
print("window", mw.width(), mw.height(), "min", mw.minimumWidth(),
      "props_card", page.props_card.geometry(), "tools", page.tools.width())
bad = []
for row in range(page.props.count()):
    page.tools.setCurrentRow(row)
    for _ in range(8):
        app.processEvents()
    pw = page.props.widget(row)
    pr = page.props_card.rect()
    maxr = 0
    worst = None
    for ch in pw.findChildren(QWidget):
        if not ch.isVisible():
            continue
        if ch.width() <= 0 or ch.height() <= 0:
            continue
        tl = ch.mapTo(page.props_card, ch.rect().topLeft())
        br = ch.mapTo(page.props_card, ch.rect().bottomRight())
        if br.x() > maxr:
            maxr = br.x()
            worst = (type(ch).__name__, getattr(ch, "objectName", lambda: "")(),
                     getattr(ch, "text", lambda: "")() if hasattr(ch, "text") else "",
                     tl.x(), br.x(), ch.width())
        if br.x() > pr.width():
            bad.append((row, type(ch).__name__, tl.x(), br.x(), pr.width()))
    mw_r = mw.mapFromGlobal(page.props_card.mapToGlobal(page.props_card.rect().bottomRight()))
    print("row", row, "panel_w", pw.width(), "card_w", pr.width(),
          "max_child_right", maxr, "worst", worst, "win_right", mw_r.x())
print("BAD:", bad)
mw.close()
for _ in range(8):
    app.processEvents()
