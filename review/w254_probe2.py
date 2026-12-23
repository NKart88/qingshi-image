import os, sys
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,HERE); os.chdir(HERE)
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QPoint
app=QApplication.instance() or QApplication(sys.argv)
import test_gui, editor_ui as EU
from design import theme_manager as tm
def R(w, ref):
    p=w.mapTo(ref, QPoint(0,0)); return (p.x(),p.y(),w.width(),w.height())
mw=EU.MediaWindow(); mw.resize(1280,860); mw.show()
src=test_gui.make_src("w254_probe.png",(320,240)); mw.open(src); mw.wait_loaded(60000)
for _ in range(10): app.processEvents()
mw.set_mode("edit")
for _ in range(10): app.processEvents()
p=mw.page
for theme in (tm.LIGHT, tm.DARK):
    tm.apply(app, theme)
    for _ in range(8): app.processEvents()
    for w in (746,1280,1920):
        mw.resize(w,900)
        for _ in range(10): app.processEvents()
        rows=[(b.text() or b.objectName(), R(b,mw), R(b,mw)[1]+R(b,mw)[3]/2.0) for b in (p.btn_undo,p.btn_redo,p.btn_compare,p.btn_cancel,p.btn_saveas,p.btn_save)]
        print("BOTTOM", theme, w, rows)
mw.close()
import app as AP
win=AP.MainWindow(); win.resize(1280,860); win.show()
for _ in range(10): app.processEvents()
for theme in (tm.LIGHT, tm.DARK):
    tm.apply(app, theme)
    for _ in range(8): app.processEvents()
    for w in (746,1280,1920):
        win.resize(w,900)
        for _ in range(10): app.processEvents()
        tb=win.findChild(QWidget,'batchTopBar')
        print("BATCH", theme, w, "tb",R(tb,win), "cap",R(win.theme_switch,win), "about",R(win.btn_about,win), "autofill", tb.autoFillBackground())
win.close()
print("DONE")
