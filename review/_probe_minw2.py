import sys, os
sys.path.insert(0, os.getcwd())
from PySide6.QtWidgets import QApplication, QPushButton
app = QApplication(sys.argv)
from editor_ui import MediaWindow
w = MediaWindow(); w.show()
for _ in range(5): app.processEvents()
p = w.page
print("EditorPage minHint", p.minimumSizeHint().width())
print("canvas minHint", p.canvas.minimumSizeHint().width(), "min", p.canvas.minimumSize().width(), "sizeHint", p.canvas.sizeHint().width())
for name in ("btn_undo","btn_redo","lbl_hist","status_lbl","btn_compare","_bar_sep","btn_save","btn_saveas"):
    b = getattr(p, name)
    print(name, "minHint", b.minimumSizeHint().width(), "min", b.minimumSize().width(), "sizeHint", b.sizeHint().width(), "visible", b.isVisible())
print("props minHint", p.props.minimumSizeHint().width(), "props_card", p.props_card.minimumSizeHint().width())
print("tools", p.tools.minimumSizeHint().width())
