# -*- coding: utf-8 -*-
"""W245 定向测试：编辑底栏取消钮 + chip 紧跟文件名。"""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)

import test_gui
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)
fail = 0
for name in ("test_w245_editor_cancel_button",
             "test_w245_chip_follows_filename"):
    try:
        getattr(test_gui, name)()
        print("SEL OK", name)
    except Exception:
        fail += 1
        print("SEL FAIL", name)
        traceback.print_exc()
print("SEL_RESULT FAIL=%d" % fail)
sys.exit(1 if fail else 0)
