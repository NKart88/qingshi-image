# -*- coding: utf-8 -*-
"""W254/W255 定向测试：悬浮条/胶囊/关于/底栏基线。"""
import os, sys, traceback
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,HERE); os.chdir(HERE)
import test_gui
from PySide6.QtWidgets import QApplication
app=QApplication.instance() or QApplication(sys.argv)
names=("test_w254_float_capsule_about","test_w255_bar_baseline","test_w132_rev3_visual",
       "test_w238_theme_entries","test_w245_editor_cancel_button","test_w245_chip_follows_filename",
       "test_w250_float_icons","test_w134_titlebar")
fail=0
for name in names:
    try:
        getattr(test_gui,name)(); print("SEL OK",name)
    except Exception:
        fail+=1; print("SEL FAIL",name); traceback.print_exc()
print("SEL_RESULT FAIL=%d"%fail)
sys.exit(1 if fail else 0)
