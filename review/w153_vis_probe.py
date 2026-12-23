# W153 可见性链探针：三卡与祖先逐级 isVisible
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication, QWidget
app = QApplication(sys.argv)
from app import MainWindow
win = MainWindow()
win.show()
app.processEvents()
_img = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "design", "wireframes", "nkart-icon.png")
win.add_paths([_img])
app.processEvents()


def chain(w, depth=8):
    parts = []
    p = w
    for _ in range(depth):
        if p is None:
            break
        parts.append(f"{type(p).__name__}(vis={p.isVisible()},obj={p.objectName() or '-'})")
        p = p.parentWidget()
    return " < ".join(parts)


for name in ("w_platform", "w_output", "w_dims", "w_adv"):
    w = getattr(win, name, None)
    print(f"{name}: {chain(w)}")

# 找 QStackedWidget / nav 当前页
from PySide6.QtWidgets import QStackedWidget, QListView
for w in win.findChildren(QStackedWidget):
    print("QStackedWidget", w.objectName() or "-", "count=", w.count(),
          "current=", w.currentIndex(), "vis=", w.isVisible())
for w in win.findChildren(QListView):
    print("QListView", w.objectName() or "-", "currentRow=", w.currentIndex().row()
          if w.currentIndex().isValid() else -1, "vis=", w.isVisible())

# _cat_lays 各页
for i, lay in enumerate(getattr(win, "_cat_lays", [])):
    item = lay.itemAt(0)
    pg = item.widget() if item else None
    print(f"cat_lay[{i}] first widget={type(pg).__name__ if pg else None} "
          f"vis={pg.isVisible() if pg else None} children={lay.count()}")
