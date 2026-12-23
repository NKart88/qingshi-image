"""W237 追加第 8 条：看图页右缘鼠标左右移动抖动探针（只读）。"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, QEvent, Qt, QPoint
from PySide6.QtGui import QMouseEvent, QPixmap
from PIL import Image

app = QApplication(sys.argv)
import viewer as V

d = tempfile.mkdtemp(prefix="w237edge_")
src = os.path.join(d, "tall.png")
Image.new("RGB", (900, 3000), (120, 140, 160)).save(src)

v = V.ImageViewer()
v.resize(1400, 900)
v.show()
app.processEvents()
assert v.open(src) and v.wait_loaded(60000)
app.processEvents()
v.actual_size()          # 1:1 竖长图
for _ in range(10):
    app.processEvents()
cv = v.canvas

def geom():
    g = cv.geometry()
    return (g.x(), g.y(), g.width(), g.height(),
            round(cv.scale, 4), cv._offset.x(), cv._offset.y(),
            v.panel.isVisible(), v.panel.width(),
            v.btn_edge_next.geometry().x(), v.btn_edge_next.geometry().y())

for panel_on in (False, True):
    v.panel.setVisible(panel_on)
    for _ in range(6):
        app.processEvents()
    seen = {}
    w = cv.width()
    xs = list(range(max(10, w - 45), w - 1, 3))
    for x in xs + xs[::-1]:
        y = cv.height() // 2
        ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(x, y),
                         Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier)
        cv.mouseMoveEvent(ev)
        for _ in range(2):
            app.processEvents()
        key = geom()
        seen.setdefault(key, []).append(x)
    print("PANEL_ON=%s distinct_geom=%d" % (panel_on, len(seen)))
    for k, xs_ in seen.items():
        print("   ", k, "n=%d" % len(xs_), "xs=%s" % (xs_[:3],))
    v.panel.setVisible(False)
    for _ in range(6):
        app.processEvents()
print("EDGE_PROBE_DONE")
v.close()
