# -*- coding: utf-8 -*-
"""W193 红灯定位：复现 test_viewer_gui 切图等待超时，并打印 _OpenThread 状态。"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_THEME", "dark")
os.environ.setdefault("NKART_NO_SETTINGS", "1")

import test_gui as T  # noqa: E402
import viewer as V  # noqa: E402

for fn in (T.main, T.test_target_size, T.test_format_labels,
           T.test_target_dimensions, T.test_pdf_merge, T.test_transform):
    t0 = time.time()
    try:
        fn()
    except SystemExit as e:
        print("EARLY EXIT in", fn.__name__, e, flush=True)
        raise
    print("PRE", fn.__name__, "%.1fs" % (time.time() - t0), flush=True)

_orig_open = V.ImageViewer.open
_orig_loaded = V.ImageViewer._on_open_loaded
_orig_failed = V.ImageViewer._on_open_failed
_orig_wait = V.ImageViewer.wait_loaded


def dbg_open(self, path):
    r = _orig_open(self, path)
    print("DBG open ->", os.path.basename(path), "gen", self._load_gen,
          "pending", self._load_pending, "stripidx", self.strip._index,
          "stripfiles", len(self.strip._files), flush=True)
    return r


def dbg_loaded(self, gen, path, frames, info, q0, hist0):
    print("DBG loaded gen", gen, os.path.basename(path),
          "cur", self._load_gen, "thread", time.gmtime().tm_sec, flush=True)
    return _orig_loaded(self, gen, path, frames, info, q0, hist0)


def dbg_failed(self, gen, path, msg):
    print("DBG failed gen", gen, os.path.basename(path),
          "cur", self._load_gen, msg, flush=True)
    return _orig_failed(self, gen, path, msg)


def dbg_wait(self, timeout_ms=15000):
    ok = _orig_wait(self, timeout_ms)
    if not ok:
        print("DBG WAIT FAIL gen", self._load_gen, "pending", self._load_pending,
              "path", self.path, flush=True)
        for t in list(getattr(self, "_open_threads", [])):
            try:
                print("  thread gen", t._gen, os.path.basename(t._path),
                      "running", t.isRunning(), "finished", t.isFinished(),
                      "cancel", t._cancel.is_set(), flush=True)
            except Exception as e:
                print("  thread err", e, flush=True)
        print("  live threads", len(V._LIVE_THREADS), flush=True)
    return ok


V.ImageViewer.open = dbg_open
V.ImageViewer._on_open_loaded = dbg_loaded
V.ImageViewer._on_open_failed = dbg_failed
V.ImageViewer.wait_loaded = dbg_wait
T.test_viewer_gui()
print("DBG DONE", flush=True)
