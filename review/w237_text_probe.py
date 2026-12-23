"""W237 文字工具现状探针：验证双击放置是否会入栈两条文字 op。只读不改产品码。"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, QEvent, Qt
from PySide6.QtGui import QMouseEvent
from PIL import Image

app = QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import editor_ui as EU

d = tempfile.mkdtemp(prefix="w237text_")
src = os.path.join(d, "w.png")
Image.new("RGB", (400, 300), (255, 255, 255)).save(src)
mw = EU.MediaWindow()
mw.resize(1280, 860)
mw.show()
assert mw.open(src) and mw.wait_loaded(60000)
mw.set_mode("edit")
for _ in range(10):
    app.processEvents()
page, cv = mw.page, mw.page.canvas
row = [i for i, (tid, _n) in enumerate(EU.TOOLS) if tid == "text"][0]
page.tools.setCurrentRow(row)
for _ in range(6):
    app.processEvents()
page.ed_text.setText("探头文字")
for _ in range(4):
    app.processEvents()
wpt = cv.to_widget(QPointF(150, 100))
L = Qt.MouseButton.LeftButton
NM = Qt.KeyboardModifier.NoModifier
ev = QMouseEvent(QEvent.Type.MouseButtonPress, wpt, L, L, NM)
cv.mousePressEvent(ev)
ev = QMouseEvent(QEvent.Type.MouseButtonRelease, wpt, L, Qt.MouseButton.NoButton, NM)
cv.mouseReleaseEvent(ev)
for _ in range(6):
    app.processEvents()
n1 = len([o for o in cv.ed.stack.ops if o.kind == "text"])
print("SINGLE_CLICK text_ops=%d history=%s" % (n1, cv.ed.history))
# 双击：Qt 实际序列 press → release → DblClick → release
ev = QMouseEvent(QEvent.Type.MouseButtonPress, wpt, L, L, NM)
cv.mousePressEvent(ev)
ev = QMouseEvent(QEvent.Type.MouseButtonRelease, wpt, L, Qt.MouseButton.NoButton, NM)
cv.mouseReleaseEvent(ev)
ev = QMouseEvent(QEvent.Type.MouseButtonDblClick, wpt, L, L, NM)
cv.mouseDoubleClickEvent(ev)
ev = QMouseEvent(QEvent.Type.MouseButtonRelease, wpt, L, Qt.MouseButton.NoButton, NM)
cv.mouseReleaseEvent(ev)
for _ in range(6):
    app.processEvents()
n2 = len([o for o in cv.ed.stack.ops if o.kind == "text"])
print("DOUBLE_CLICK text_ops=%d history=%s" % (n2, cv.ed.history))
print("DOUBLE_CLICK_PLACES_TWO=%s" % (n2 - n1 == 2,))
# 干净态（空栈）直接双击空白处：真机 Qt 序列 press→release→DblClick→release
while cv.ed.history:
    page.btn_undo.click()
    for _ in range(3):
        app.processEvents()
wpt2 = cv.to_widget(QPointF(250, 200))
ev = QMouseEvent(QEvent.Type.MouseButtonPress, wpt2, L, L, NM)
cv.mousePressEvent(ev)
ev = QMouseEvent(QEvent.Type.MouseButtonRelease, wpt2, L, Qt.MouseButton.NoButton, NM)
cv.mouseReleaseEvent(ev)
ev = QMouseEvent(QEvent.Type.MouseButtonDblClick, wpt2, L, L, NM)
cv.mouseDoubleClickEvent(ev)
ev = QMouseEvent(QEvent.Type.MouseButtonRelease, wpt2, L, Qt.MouseButton.NoButton, NM)
cv.mouseReleaseEvent(ev)
for _ in range(6):
    app.processEvents()
n3 = len([o for o in cv.ed.stack.ops if o.kind == "text"])
print("FRESH_DOUBLE_CLICK text_ops=%d history_len=%d" % (n3, len(cv.ed.history)))
print("FRESH_DOUBLE_PLACES_TWO=%s" % (n3 == 2,))
mw.close()
