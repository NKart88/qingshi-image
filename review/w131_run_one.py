# -*- coding: utf-8 -*-
"""只跑 test_gui 的某一个用例：python review/w131_run_one.py test_w131_empty_usable"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")

import test_gui  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
fn = getattr(test_gui, sys.argv[1])
fn()
print("SINGLE_TEST_PASS", sys.argv[1])
