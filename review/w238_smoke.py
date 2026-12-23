import os, sys
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import tempfile
from PIL import Image
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as A
from editor_ui import MediaWindow

qa = QApplication.instance() or QApplication(sys.argv)
d = tempfile.mkdtemp(prefix="w238_smoke_")
p = os.path.join(d, "a.png")
Image.new("RGB", (400, 300), (40, 120, 200)).save(p)

mw = MediaWindow()
mw.resize(1100, 760)
mw.show()
for _ in range(20):
    qa.processEvents()
print("media widgets:", hasattr(mw, "theme_switch"), hasattr(mw, "btn_batch"),
      hasattr(mw, "btn_view"))
print("open:", mw.open(p), mw.wait_loaded(15000))
for _ in range(20):
    qa.processEvents()
print("float batch/edit visible:", mw.viewer.btn_float_batch.isVisible(),
      mw.viewer.btn_float_edit.isVisible(),
      "enabled:", mw.viewer.btn_float_batch.isEnabled(),
      mw.viewer.btn_float_edit.isEnabled())
print("bar geom:", mw.viewer.float_dock.geometry().width(),
      mw.viewer.float_dock.geometry().height())
print("more actions:", [a.text() for a in mw.viewer.btn_more.menu().actions()])
print("theme current:", __import__("design.theme_manager", fromlist=["current"]).current())

w = A.MainWindow()
w.resize(1100, 760)
w.show()
for _ in range(20):
    qa.processEvents()
print("main topbar:", w.findChild(type(w.centralWidget()), "batchTopBar") is not None)
print("main widgets:", hasattr(w, "btn_back"), hasattr(w, "theme_switch"),
      hasattr(w, "btn_about"), hasattr(w, "btn_min"), hasattr(w, "btn_max"),
      hasattr(w, "btn_close"))
print("main back visible:", w.btn_back.isVisible(), w.btn_back.geometry())
print("hit test title:", w._hit_test(QPoint(500, 20)),
      "btn_back:", w._hit_test(w.btn_back.mapTo(w, QPoint(5, 5))))
print("main theme current:", __import__("design.theme_manager", fromlist=["current"]).current())
w.theme_switch.click()
for _ in range(5):
    qa.processEvents()
print("after switch:", __import__("design.theme_manager", fromlist=["current"]).current())
w.theme_switch.click()
for _ in range(5):
    qa.processEvents()
print("after switch back:", __import__("design.theme_manager", fromlist=["current"]).current())
w.close(); mw.close()
print("SMOKE_OK")
