# 探测：本会话能否创建真实 GUI 窗口（非 offscreen）
import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
print("SESSIONNAME=", os.environ.get("SESSIONNAME"), "USERNAME=", os.environ.get("USERNAME"))
try:
    from PySide6.QtWidgets import QApplication, QWidget
    app = QApplication(sys.argv)
    w = QWidget()
    w.resize(220, 120)
    w.show()
    app.processEvents()
    print("GUI_OK visible=%s screen=%s" % (w.isVisible(), app.primaryScreen().geometry()))
    w.close()
except Exception as exc:  # noqa: BLE001
    print("GUI_FAIL", type(exc).__name__, exc)
    sys.exit(2)
