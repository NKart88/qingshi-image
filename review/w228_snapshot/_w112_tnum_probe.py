# -*- coding: utf-8 -*-
"""W112 §6 探针：QSS 主题应用（polish）之后 tnum 特性是否还在 widget 字体上。"""
import os
import sys

os.environ.setdefault("NKART_NO_SETTINGS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication          # noqa: E402
from PySide6.QtGui import QFont                    # noqa: E402
import app as appmod                                # noqa: E402

qapp = QApplication(sys.argv)
appmod.apply_global_theme(qapp)
win = appmod.MainWindow()
win.show()
qapp.processEvents()

TAG = QFont.Tag("tnum")
targets = [
    ("spin_quality", getattr(win, "spin_quality", None)),
    ("spin_target_mb", getattr(win, "spin_target_mb", None)),
    ("spin_width", getattr(win, "spin_width", None)),
    ("spin_height", getattr(win, "spin_height", None)),
    ("spin_qfloor", getattr(win, "spin_qfloor", None)),
    ("lbl_queue_brief", getattr(win, "lbl_queue_brief", None)),
    ("lbl_quality", getattr(win, "lbl_quality", None)),
    ("lbl_src_size", getattr(win, "lbl_src_size", None)),
]
bad = []
for name, w in targets:
    if w is None:
        print(f"MISSING {name}")
        bad.append(name)
        continue
    try:
        v = w.font().featureValue(TAG)
    except Exception as e:                          # noqa: BLE001
        v = f"ERR {e}"
    print(f"{name}: tnum={v}")
    if v != 1:
        bad.append(name)

head = win.findChild(type(win.lbl_cap), "title") if False else None
# 头部 title 文本核验
from PySide6.QtWidgets import QLabel               # noqa: E402
title = win.findChild(QLabel, "title")
print("title text:", repr(title.text()) if title else None)
# W113②：字标字距轻字距裁决——app 内副标 1px、不得残留 10px（lockup 资源才用 +10px）
if title is None:
    bad.append("title")
else:
    _t = title.text()
    if "letter-spacing:1px" not in _t:
        bad.append("副标缺 letter-spacing:1px")
    if "letter-spacing:10px" in _t:
        bad.append("副标残留 letter-spacing:10px")
logo = win.findChild(QLabel, "brandLogo")
print("brandLogo pixmap:", None if logo is None else
      (logo.pixmap().width(), logo.pixmap().height()) if logo.pixmap() else None)
print("RESULT:", "PASS" if not bad else f"FAIL {bad}")
win.close()
