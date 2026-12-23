# -*- coding: utf-8 -*-
"""W237 追加 3/5/6/8 断言定向单跑。"""
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import test_gui as T

names = [
    "test_w237_hover_more_menu",
    "test_w237_pan_cursor",
    "test_w237_batch_default_simple",
    "test_w237_info_panel_no_jitter",
    "test_w229_floatbar_more",
    "test_w233_pdf_open",
]
fails = []
for n in names:
    try:
        getattr(T, n)()
    except Exception:
        fails.append(n)
        traceback.print_exc()
print("W237_SEL_FAILS=%d %s" % (len(fails), fails))
sys.exit(1 if fails else 0)
