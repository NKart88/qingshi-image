import sys, os
sys.path.insert(0, os.getcwd())
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSize
app = QApplication(sys.argv)
from editor_ui import MediaWindow
w = MediaWindow()
w.show()
for _ in range(5): app.processEvents()
print("screen", w.screen().availableGeometry().getRect())
print("win", w.width(), w.height(), "minSizeHint", w.minimumSizeHint().width(), "minSize", w.minimumSize().width())
lay = w.layout()
print("lay min", lay.minimumSize().width(), "hint", lay.sizeHint().width())
print("stack minHint", w.stack.minimumSizeHint().width(), "min", w.stack.minimumSize().width())
for i in range(w.stack.count()):
    pg = w.stack.widget(i)
    print(" page", i, type(pg).__name__, "minHint", pg.minimumSizeHint().width(), "min", pg.minimumSize().width(), "sizeHint", pg.sizeHint().width())
tb = w.findChild(type(w.seg_track.parentWidget()), "titleBar")
print("titleBar minHint", tb.minimumSizeHint().width() if tb else None)
page = w.page
print("page layout min", page.layout().minimumSize().width() if page.layout() else None)
# inspect page children min hints
def walk(parent, depth=0, out=None):
    if out is None: out=[]
    for ch in parent.children():
        if hasattr(ch, 'minimumSizeHint') and hasattr(ch, 'objectName'):
            mh = ch.minimumSizeHint().width()
            if mh >= 200:
                out.append((depth, type(ch).__name__, ch.objectName(), mh, ch.minimumSize().width()))
        if depth < 4:
            walk(ch, depth+1, out)
    return out
for item in walk(page):
    print("  ", item)

