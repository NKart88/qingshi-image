import sys, os
sys.path.insert(0, os.getcwd())
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
from editor_ui import MediaWindow
w = MediaWindow(); w.show()
for _ in range(8): app.processEvents()
print("screen", w.screen().availableGeometry().width(), "win", w.width(), w.height(), "minHint", w.minimumSizeHint().width())
print("page", w.page.width(), "compact", w.page._bar_compact, "page minHint", w.page.minimumSizeHint().width())
w.set_mode("edit")
for _ in range(8): app.processEvents()
print("edit mode win", w.width(), "page", w.page.width(), "page minHint", w.page.minimumSizeHint().width(), "compact", w.page._bar_compact)
for tw in (746, 1280, 1920):
    w.resize(tw, 900)
    for _ in range(8): app.processEvents()
    print("resize", tw, "-> win", w.width(), "page", w.page.width(), "compact", w.page._bar_compact, "bar min", w.page._bar.minimumSize().width())
print("btn texts:", w.page.btn_undo.text(), w.page.btn_undo.width(), "| save", w.page.btn_save.width(), "| saveas", w.page.btn_saveas.width())
w.resize(1280, 900)
for _ in range(8): app.processEvents()
print("wide again compact", w.page._bar_compact, "page minHint", w.page.minimumSizeHint().width(), "btn_undo", w.page.btn_undo.width(), w.page.btn_undo.text())
