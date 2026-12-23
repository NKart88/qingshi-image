"""W237 第8条探针2：放大竖图、光标在画布右缘/›按钮之间来回，记录所有几何。"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, QEvent, Qt, QPoint
from PySide6.QtGui import QMouseEvent, QEnterEvent
from PIL import Image

app = QApplication(sys.argv)
import viewer as V

d = tempfile.mkdtemp(prefix="w237edge2_")
src = os.path.join(d, "tall.png")
Image.new("RGB", (1080, 1920), (120, 140, 160)).save(src)

v = V.ImageViewer()
v.resize(1440, 900)
v.show()
for _ in range(5):
    app.processEvents()
assert v.open(src) and v.wait_loaded(60000)
for _ in range(5):
    app.processEvents()
# 放大态：超过按宽铺满（fit_width 不触发手掌），用滚轮/zoom_in 到超过视口
for _ in range(6):
    v.zoom_in()
for _ in range(5):
    app.processEvents()
cv = v.canvas
print("STATE", "fit_mode", cv._fit_mode, "scale", round(cv.scale, 3),
      "disp", cv.displayed_size.width(), cv.displayed_size.height(),
      "canvas", cv.width(), cv.height(), "image_rect",
      cv._offset.x(), cv._offset.y())

def snap(tag):
    cg = cv.geometry()
    sp = cv.mapTo(v, QPoint(0, 0))
    eg = v.btn_edge_next.geometry()
    ep = v.btn_edge_next.mapTo(v, QPoint(0, 0))
    st = v._stage.geometry()
    return (tag, sp.x(), sp.y(), cg.width(), cg.height(),
            round(cv.scale, 4), cv._offset.x(), cv._offset.y(),
            v.panel.isVisible(), v.panel.width(),
            v.panel._lines.sizeHint().width(), v.panel._lines.sizeHint().height(),
            ep.x(), ep.y(), eg.width(), eg.height(),
            st.width(), st.height(),
            v.float_dock.isVisible(), v.float_dock.geometry().x(),
            v.float_dock.geometry().y(), v.float_dock.width(), v.float_dock.height(),
            v.size().width(), v.size().height())

states = {}
def record(tag):
    k = snap(tag)
    states.setdefault(k[1:], []).append(tag)
    return k

v.panel.setVisible(True)
for _ in range(5):
    app.processEvents()
print("PANEL_ON", v.panel.isVisible(), v.panel.width(), v.panel.geometry())
record("init")
w, h = cv.width(), cv.height()
y = h // 2
# 画布右缘内侧来回移动
for x in list(range(w - 45, w - 2, 4)) + list(range(w - 3, w - 45, -4)):
    ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(x, y),
                     Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier)
    cv.mouseMoveEvent(ev)
    for _ in range(3):
        app.processEvents()
    record("canvas_x=%d" % x)
# 跨到 › 按钮再回来（真实 Enter/Leave）
for i in range(4):
    ev = QEvent(QEvent.Type.Enter)
    QApplication.sendEvent(v.btn_edge_next, ev)
    # 按钮上的 Move
    for _ in range(3):
        app.processEvents()
    record("enter_btn%d" % i)
    QApplication.sendEvent(v.btn_edge_next, QEvent(QEvent.Type.Leave))
    for _ in range(3):
        app.processEvents()
    record("leave_btn%d" % i)
# 停 2.6s 看任务条淡出是否引起布局变化
import time
t0 = time.time()
while time.time() - t0 < 2.8:
    app.processEvents()
    time.sleep(0.02)
record("after_idle")
print("DISTINCT=%d" % len(states))
for k, tags in states.items():
    print("  ", k, "n=%d" % len(tags), "first=%s last=%s" % (tags[0], tags[-1]))
print("EDGE2_DONE")
v.close()
