# -*- coding: utf-8 -*-
"""W224 单项回归运行器：python review\\_run_w224_sel.py [testFn ...]（离屏）。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
import test_gui as T  # noqa: E402

names = sys.argv[1:] or [
    "test_w105_primary_window", "test_w134_titlebar",
    "test_w195_index_sync", "test_w196_edit_from_current",
    "test_w205_width_fit",
]
bad = 0
for n in names:
    print("=== RUN", n, flush=True)
    try:
        getattr(T, n)()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("=== FAIL", n, type(e).__name__, str(e)[:400], flush=True)
        bad += 1
    else:
        print("=== OK", n, flush=True)
print("SEL_RESULT", "FAIL=%d" % bad, flush=True)
sys.exit(1 if bad else 0)
