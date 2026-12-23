import sys, os, tempfile
sys.path.insert(0, os.getcwd())
from PySide6.QtWidgets import QApplication
from PIL import Image
app = QApplication(sys.argv)
from editor_ui import MediaWindow
d = tempfile.mkdtemp()
src = os.path.join(d, "t.png"); Image.new("RGB", (400,300), (10,20,30)).save(src)
w = MediaWindow(src); w.show()
for _ in range(8): app.processEvents()
print("screen", w.screen().availableGeometry().width(), "win", w.width(), w.height(), "minHint", w.minimumSizeHint().width())
w.set_mode("edit")
for _ in range(8): app.processEvents()
print("edit mode win", w.width(), "page", w.page.width(), "minHint", w.page.minimumSizeHint().width(), "compact", w.page._bar_compact, "btn_save", w.page.btn_save.width(), "saveas", w.page.btn_saveas.width())
for tw in (746, 1280, 1920, 746):
    w.resize(tw, 900)
    for _ in range(10): app.processEvents()
    pg = w.page
    print("resize", tw, "-> win", w.width(), "page", pg.width(), "compact", pg._bar_compact, "minHint", pg.minimumSizeHint().width(), "btn_save", pg.btn_save.width(), "saveas", pg.btn_saveas.width(), "undo", pg.btn_undo.width(), repr(pg.btn_undo.text()))
    # check props panel inside page
    pr = pg.props; tl = pr.mapTo(w, pr.rect().topLeft()); print("   props right", tl.x()+pr.width(), "win", w.width())
