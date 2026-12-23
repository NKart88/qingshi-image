# -*- coding: utf-8 -*-
"""W193 红灯复现：前缀 + test_viewer_gui，带时间线埋点（aboutToQuit / 取消 / 打开线程）。"""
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
app.aboutToQuit.connect(lambda: log("ABOUT_TO_QUIT_FIRED"))

orig_cancel = V._OpenThread.request_cancel


def _cancel(self):
    log("CANCEL gen=%s path=%s" % (self._gen, os.path.basename(self._path)))
    return orig_cancel(self)


V._OpenThread.request_cancel = _cancel

orig_shutdown = V._shutdown_threads


def _shutdown(timeout_ms=5000):
    log("SHUTDOWN_CALLED live=%d" % len(V._LIVE_THREADS))
    return orig_shutdown(timeout_ms)


V._shutdown_threads = _shutdown

orig_open = V.ImageViewer.open


def _open(self, path):
    log("OPEN -> %s gen_before=%d" % (os.path.basename(path), self._load_gen))
    return orig_open(self, path)


V.ImageViewer.open = _open

orig_loaded = V.ImageViewer._on_open_loaded


def _loaded(self, gen, path, frames, info, q0, hist0):
    log("LOADED gen=%s path=%s curgen=%d" % (gen, os.path.basename(path), self._load_gen))
    return orig_loaded(self, gen, path, frames, info, q0, hist0)


V.ImageViewer._on_open_loaded = _loaded

orig_failed = V.ImageViewer._on_open_failed


def _failed(self, gen, path, msg):
    log("FAILED gen=%s path=%s msg=%s" % (gen, os.path.basename(path), msg))
    return orig_failed(self, gen, path, msg)


V.ImageViewer._on_open_failed = _failed

orig_wait = V.ImageViewer.wait_loaded


def _wait(self, timeout_ms=15000):
    log("WAIT start pending=%s path=%s" % (self._load_pending, os.path.basename(self.path or "")))
    r = orig_wait(self, timeout_ms)
    log("WAIT end ret=%s pending=%s path=%s" % (r, self._load_pending, os.path.basename(self.path or "")))
    if not r:
        for th in list(self._open_threads):
            log("  thread gen=%s path=%s finished=%s stale=%s" % (
                getattr(th, "_gen", "?"), os.path.basename(getattr(th, "_path", "?")),
                th.isFinished(), th._cancel.is_set()))
    return r


V.ImageViewer.wait_loaded = _wait

for fn in (T.test_target_size, T.test_format_labels, T.test_target_dimensions,
           T.test_pdf_merge, T.test_transform):
    log("PREFIX %s" % fn.__name__)
    fn()
log("PREFIX done")
try:
    T.test_viewer_gui()
    log("VIEWER PASS")
except Exception as e:
    log("VIEWER FAIL %s: %s" % (type(e).__name__, e))
    log("DONE")
    sys.exit(1)
log("DONE")
