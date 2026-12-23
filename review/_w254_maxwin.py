# -*- coding: utf-8 -*-
import os, sys, tempfile
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE); sys.path.insert(0, ROOT)
os.environ["NKART_NO_SETTINGS"]="1"; os.environ.pop("NKART_THEME", None); os.environ.pop("QT_QPA_PLATFORM", None)
from PIL import Image
from PySide6.QtCore import QCoreApplication, QPoint, QSettings, Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
app=QApplication.instance() or QApplication(sys.argv)
TMP=tempfile.mkdtemp(prefix="w254_max_")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, os.path.join(TMP,"qs"))
QCoreApplication.setOrganizationName("NkartW254b"); QCoreApplication.setApplicationName("NkartW254b")
from design import theme_manager as tm
import editor_ui as EU
EU.MediaWindow._recent_settings=staticmethod(lambda: QSettings(os.path.join(TMP,"recent.ini"), QSettings.Format.IniFormat))
src=os.path.join(TMP,"a.png"); Image.new("RGB",(1200,800),(40,90,140)).save(src)
tm.apply(app, tm.LIGHT)
mw=EU.MediaWindow(); mw._geom_clamped=True; mw.resize(1000,700); mw.show()
for _ in range(20): app.processEvents()
assert mw.open(src); assert mw.wait_loaded(30000)
QTest.qWait(300)
mw.showMaximized(); QTest.qWait(600)
for _ in range(20): app.processEvents()
print("platform", QApplication.platformName(), "DPR", mw.devicePixelRatio())
print("max", mw.isMaximized(), "window geo", mw.geometry().getRect(), "frame", mw.frameGeometry().getRect())
print("custom frame", mw._custom_frame)
gw=mw.mapToGlobal(QPoint(0,0)); print("global", gw.x(), gw.y())
scr=app.primaryScreen()
pm=scr.grabWindow(int(mw.winId())); pm.save(os.path.join(HERE,"_w254_maxwin.png")); print("grab", pm.width(), pm.height())
x=gw.x(); y=max(0,gw.y()-14)
pm2=scr.grabWindow(0, x, y, 520, 90); pm2.save(os.path.join(HERE,"_w254_max_strip.png")); print("strip", pm2.width(), pm2.height(), "at", x, y)
mw.close()
for _ in range(10): app.processEvents()
print("DONE")
