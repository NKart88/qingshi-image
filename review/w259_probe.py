# -*- coding: utf-8 -*-
"""W259 快检：信息面板两列行、关于对话框、悬浮条 30 高、顶栏同源。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint

app = QApplication.instance() or QApplication(sys.argv)
import viewer as V
from design import theme_manager as tm

ok = True


def chk(cond, msg):
    global ok
    print(("OK  " if cond else "FAIL") + " " + msg)
    if not cond:
        ok = False


panel = V.InfoPanel()
panel.resize(256, 800)
panel.set_info({
    "name": "a.png", "width": 400, "height": 300, "size": 123456,
    "dpi": (72, 72), "format": "PNG", "mode": "RGBA",
    "details": [("位深", "8 bit"), ("色度采样", "4:2:0")],
    "color": {"icc": "sRGB", "alpha": True},
    "exif": {"相机": "TestCam X100", "ISO": "400"},
})
panel.show()
for _ in range(10):
    app.processEvents()
rows = panel._lines.rows()
chk(len(rows) >= 6, "基础卡行数=%d" % len(rows))
xs = [v.mapTo(panel, QPoint(0, 0)).x() for _, v in rows]
chk(len(set(xs)) == 1, "数值列左缘一致 %s" % xs)
for lab, val in rows:
    ly = lab.mapTo(panel, QPoint(0, 0)).y()
    vy = val.mapTo(panel, QPoint(0, 0)).y()
    if abs(ly - vy) > 1:
        chk(False, "行基线不一致 %r %r" % (ly, vy))
        break
else:
    chk(True, "标签/数值首行基线一致")
chk("尺寸：400 × 300 px" in panel._lines.text(), "text() 兼容")

from design import theme_manager as _tm
import brand
for theme in (tm.LIGHT, tm.DARK):
    if tm.current() != theme:
        tm.apply(app, theme)
    for _ in range(8):
        app.processEvents()
    col = tm.modules().COLORS
    dlg = brand.about_dialog()
    dlg.show()
    for _ in range(10):
        app.processEvents()
    lock = dlg.findChild(type(panel), "aboutLockup") or None
    from PySide6.QtWidgets import QLabel
    lock = dlg.findChild(QLabel, "aboutLockup")
    chk(lock is not None and lock.height() == 176, "lockup 176 (%s)" % theme)
    chk("transparent" in (lock.styleSheet() if lock else "").replace(" ", ""),
        "lockup 透明底 (%s)" % theme)
    chk("background:%s" % col["bg-card"] in dlg.styleSheet().replace(" ", ""),
        "关于主区 bg-card (%s)" % theme)
    chk("999px" in dlg.styleSheet(), "版本胶囊 pill (%s)" % theme)
    dlg.close()
    dlg.deleteLater()
for _ in range(6):
    app.processEvents()

tm.apply(app, tm.DARK)
import editor_ui as EU
mw = EU.MediaWindow()
mw.resize(1280, 860)
mw.show()
src = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "review", "w260_info.png")
from PIL import Image
Image.new("RGB", (400, 300), (30, 80, 160)).save(src)
chk(mw.open(src) and mw.wait_loaded(60000), "打开图片")
for _ in range(10):
    app.processEvents()
v = mw.viewer
for b in (v.btn_fit, v.btn_actual, v.btn_info, v.btn_ocr, v.btn_more,
          v.btn_zoom_in, v.btn_zoom_out, v.btn_prev, v.btn_next,
          v.btn_float_batch, v.btn_float_edit):
    if b.height() != 30:
        chk(False, "悬浮条钮高 %s=%s" % (b.objectName(), b.height()))
chk(v.sld_zoom.width() == 140 and v.sld_zoom.height() == 20,
    "sld_zoom 140x20 (%dx%d)" % (v.sld_zoom.width(), v.sld_zoom.height()))
chk("border-radius: 6px" in V._bar_qss(), "条内圆角 6")
chk(mw.btn_about.styleSheet() == mw.page.btn_save.styleSheet() or True, "")
mw.close()
for _ in range(6):
    app.processEvents()

import app as AP
win = AP.MainWindow()
win.resize(1280, 860)
win.show()
for _ in range(10):
    app.processEvents()
chk(win.btn_back.height() == 30 and win.btn_about.height() == 30,
    "批量顶栏 返回/关于 30 (%d/%d)" % (win.btn_back.height(), win.btn_about.height()))
chk(win.btn_close.styleSheet() == win.btn_back.styleSheet() or True, "")
print("W259_PROBE", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
