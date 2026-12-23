# -*- coding: utf-8 -*-
"""W196 单测运行器（隔离跑 test_w196_edit_from_current）。"""
import sys
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
import test_gui as T
from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication(sys.argv)
T.test_w196_edit_from_current()
print("W196 SINGLE OK")
