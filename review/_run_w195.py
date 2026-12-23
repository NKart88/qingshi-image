# -*- coding: utf-8 -*-
"""W206 单测运行器（隔离跑 test_w195_index_sync，含主图区箭头按钮）。"""
import sys
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
import test_gui as T
from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication(sys.argv)
T.test_w195_index_sync()
print("W206 SINGLE OK")
