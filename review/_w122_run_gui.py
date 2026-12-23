# -*- coding: utf-8 -*-
"""跑单个 GUI 用例（W122 回归用）。用法：python review/_w122_run_gui.py <用例名>"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")
sys.path.insert(0, HERE)

from PySide6.QtWidgets import QApplication          # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

import test_gui                                    # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 else "test_viewer_w77_compress"
fn = getattr(test_gui, name)
fn()
print("[OK] %s" % name)
