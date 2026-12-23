# -*- coding: utf-8 -*-
"""W193 红灯复现 2：测 _OpenThread 各步骤耗时（GIL 争用定位）。"""
import os, sys, time
T0 = time.monotonic()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")


def log(msg):
    print("DBG %7.2f %s" % (time.monotonic() - T0, msg), flush=True)


from PySide6.QtWidgets import QApplication
import test_gui as T
import viewer as V

T.main()
app = QApplication.instance()

for name in ("load_frames", "image_info", "to_qimage", "histogram"):
    fn = getattr(V, name)

    def make(fn=fn, name=name):
        def wrapper(*a, **k):
            t = time.monotonic()
            log("  -> %s start" % name)
            r = fn(*a, **k)
            log("  <- %s dt=%.3f" % (name, time.monotonic() - t))
            return r
        return wrapper

    setattr(V, name, make())

orig_wait = V.ImageViewer.wait_loaded


def _wait(self, timeout_ms=15000):
    log("WAIT start pending=%s" % self._load_pending)
    r = orig_wait(self, timeout_ms)
    log("WAIT end ret=%s" % r)
    return r


V.ImageViewer.wait_loaded = _wait

for fn in (T.test_target_size, T.test_format_labels, T.test_target_dimensions,
           T.test_pdf_merge, T.test_transform):
    fn()
log("PREFIX done")
T.test_viewer_gui()
log("VIEWER PASS")
