# -*- coding: utf-8 -*-
"""W193 红灯排查：前缀测试期间 aboutToQuit 是否被触发（若触发会把 _OpenThread 取消掉）。"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")

from PySide6.QtWidgets import QApplication
import test_gui as T
import viewer as V

fired = []
orig_shutdown = V._shutdown_threads


def _dbg_shutdown(timeout_ms=5000):
    print("DBG_SHUTDOWN called: live=%d" % len(V._LIVE_THREADS), flush=True)
    return orig_shutdown(timeout_ms)


V._shutdown_threads = _dbg_shutdown
V._ensure_quit_hook.__globals__["_shutdown_threads"] = _dbg_shutdown
orig_cancel = V._OpenThread.request_cancel


def _dbg_cancel(self):
    print("DBG_CANCEL gen=%s path=%s" % (self._gen, os.path.basename(self._path)), flush=True)
    return orig_cancel(self)


V._OpenThread.request_cancel = _dbg_cancel

T.main()
app = QApplication.instance()
app.aboutToQuit.connect(lambda: fired.append("aboutToQuit"))
T.test_target_size()
T.test_format_labels()
T.test_target_dimensions()
T.test_pdf_merge()
T.test_transform()
print("ABOUT_TO_QUIT fired during prefix:", fired, flush=True)
print("hook=%s live=%d" % (V._QUIT_HOOKED, len(V._LIVE_THREADS)), flush=True)
print("DBG_QUIT DONE", flush=True)
