# -*- coding: utf-8 -*-
import os, sys, tempfile
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE); sys.path.insert(0, ROOT)
os.environ["NKART_NO_SETTINGS"]="1"; os.environ.pop("NKART_THEME", None)
os.environ.pop("QT_QPA_PLATFORM", None)
from PIL import Image, ImageDraw
from PySide6.QtCore import QCoreApplication, QPoint, QSettings, Qt, QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
app=QApplication.instance() or QApplication(sys.argv)
TMP=tempfile.mkdtemp(prefix="w254_real_")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, os.path.join(TMP,"qs"))
QCoreApplication.setOrganizationName("NkartW254"); QCoreApplication.setApplicationName("NkartW254")
from design import theme_manager as tm
import editor_ui as EU
EU.MediaWindow._recent_settings=staticmethod(lambda: QSettings(os.path.join(TMP,"recent.ini"), QSettings.Format.IniFormat))
src=os.path.join(TMP,"a.png"); Image.new("RGB",(1200,800),(40,90,140)).save(src)
tm.apply(app, tm.LIGHT)
mw=EU.MediaWindow(); mw._geom_clamped=True; mw.resize(1000,700); mw.move(100,100); mw.show()
for _ in range(20): app.processEvents()
assert mw.open(src); assert mw.wait_loaded(30000)
QTest.qWait(700)
for _ in range(20): app.processEvents()
print("platform", QApplication.platformName(), "DPR", mw.devicePixelRatio(), "screen DPR", app.primaryScreen().devicePixelRatio())
tb=mw.findChild(type(mw.theme_switch).__mro__[1], "titleBar")
bar=None
for w in mw.findChildren(object):
    try:
        if w.objectName()=="titleBar": bar=w; break
    except Exception: pass
print("window geo", mw.geometry().getRect(), "frame", mw.frameGeometry().getRect())
print("titleBar", bar.geometry().getRect(), bar.mapTo(mw, QPoint(0,0)))
print("about", mw.btn_about.geometry().getRect(), "map", mw.btn_about.mapTo(mw, QPoint(0,0)), "h", mw.btn_about.height(), "w", mw.btn_about.width())
print("capsule", mw.theme_switch.geometry().getRect(), mw.theme_switch.size(), "map", mw.theme_switch.mapTo(mw, QPoint(0,0)))
print("about style", repr(mw.btn_about.styleSheet()[:120]))
print("autoFill", mw.btn_about.autoFillBackground(), "flat", mw.btn_about.isFlat())
gw=mw.mapToGlobal(QPoint(0,0))
print("global", gw.x(), gw.y())
scr=app.primaryScreen()
pm=scr.grabWindow(int(mw.winId()))
pm.save(os.path.join(HERE,"_w254_realwin.png"))
print("grab", pm.width(), pm.height())
# region slightly above window
pm2=scr.grabWindow(0, max(0,gw.x()-10), max(0,gw.y()-20), 600, 100)
pm2.save(os.path.join(HERE,"_w254_real_strip.png"))
mw.close()
for _ in range(10): app.processEvents()
print("DONE")
