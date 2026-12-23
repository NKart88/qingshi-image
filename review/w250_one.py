# -*- coding: utf-8 -*-
import os, sys, traceback
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE); os.chdir(HERE)
import test_gui
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)
try:
    test_gui.test_w245_editor_cancel_button()
    print("ONE OK")
except Exception:
    traceback.print_exc(); print("ONE FAIL"); sys.exit(1)
