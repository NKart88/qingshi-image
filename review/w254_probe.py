# -*- coding: utf-8 -*-
import os, sys
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,HERE); os.chdir(HERE)
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QPoint, QSize
from PySide6.QtGui import QColor
app=QApplication.instance() or QApplication(sys.argv)
import test_gui, editor_ui as EU
from design import theme_manager as tm

def R(w, ref):
    p=w.mapTo(ref, QPoint(0,0)); return (p.x(),p.y(),w.width(),w.height())

mw=EU.MediaWindow(); mw.resize(1280,860); mw.show()
src=test_gui.make_src("w254_probe.png",(320,240))
assert mw.open(src) and mw.wait_loaded(60000)
for _ in range(10): app.processEvents()
v=mw.viewer; dock=v.float_dock
old=tm.current()
try:
  for theme in (tm.LIGHT, tm.DARK):
    tm.apply(app, theme)
    for _ in range(8): app.processEvents()
    for w in (746,1280,1920):
      mw.resize(w,900)
      for _ in range(10): app.processEvents()
      v._wake_dock()
      for _ in range(4): app.processEvents()
      d=R(dock,mw)
      b=R(v.btn_float_batch,mw); e=R(v.btn_float_edit,mw)
      bar=R(v.tool_bar,mw); ct=R(v.ctl_bar,mw)
      print("FLOAT", theme, w, "dock",d,"bar",bar,"ctl",ct,"batch",b,"edit",e, "dockH", dock.height(), "m", dock.layout().contentsMargins().top(), dock.layout().contentsMargins().bottom())
  mw.set_mode("edit")
  for _ in range(10): app.processEvents()
  p=mw.page
  for theme in (tm.LIGHT, tm.DARK):
    tm.apply(app, theme)
    for _ in range(8): app.processEvents()
    for w in (746,1280,1920):
      mw.resize(w,900)
      for _ in range(10): app.processEvents()
      rows=[]
      for b in (p.btn_undo,p.btn_redo,p.btn_compare,p.btn_cancel,p.btn_saveas,p.btn_save):
        r=R(b,mw); rows.append((b.text(), r, r[1]+r[3]/2.0))
      print("BOTTOM", theme, w, rows)
      tb=mw.findChild(QWidget,'titleBar'); ts=R(mw.theme_switch,mw); ab=R(mw.btn_about,mw)
      print("  TOP", theme, w, "tb",R(tb,mw), "cap",ts,"about",ab, "about_style", mw.btn_about.styleSheet()[:60], "tb_autofill", tb.autoFillBackground(), "tb_pal", tb.palette().color(tb.palette().ColorRole.Window).name())
  # batch window
  import app as AP
  W=AP.MainWindow() if hasattr(AP,'MainWindow') else None
  print("WinCls", type(W))
finally:
  mw.close()
  tm.apply(app, old)
print("DONE")
