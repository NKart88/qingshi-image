import os, sys
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,HERE); os.chdir(HERE)
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint
app=QApplication.instance() or QApplication(sys.argv)
import test_gui, editor_ui as EU
from design import theme_manager as tm
mw=EU.MediaWindow(); mw.resize(1280,860); mw.show()
src=test_gui.make_src("w255b_probe.png",(320,240)); mw.open(src); mw.wait_loaded(60000)
for _ in range(10): app.processEvents()
mw.set_mode("edit")
for _ in range(10): app.processEvents()
p=mw.page
def R(w):
    q=w.mapTo(p, QPoint(0,0)); return (q.x(),q.y(),w.width(),w.height())
for theme in (tm.LIGHT,tm.DARK):
    tm.apply(app,theme)
    for _ in range(8): app.processEvents()
    for w in (746,1280,1920):
        mw.resize(w,900)
        for _ in range(10): app.processEvents()
        g=p._bar.geometry()
        print("BAR", theme, w, (g.x(),g.y(),g.width(),g.height()))
        for b in (p.btn_compare,p.btn_cancel,p.btn_saveas,p.btn_save):
            print("  ", b.text(), R(b))
mw.close(); print("DONE")
