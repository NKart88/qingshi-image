# -*- coding: utf-8 -*-
"""W198 单测运行器：隔离跑 test_w205_width_fit（746/1280/1920 × 8 面板）。"""
import sys
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
import test_gui as T
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)
T.test_w205_width_fit()
print("W205 WIDTH OK")
