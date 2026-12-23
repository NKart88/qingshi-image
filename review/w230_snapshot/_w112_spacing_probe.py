# -*- coding: utf-8 -*-
"""W112 探针：Qt 富文本是否支持 letter-spacing（决定副标字距实现方式）。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402

app = QApplication([])


def w(html: str) -> int:
    l = QLabel()
    l.setTextFormat(Qt.TextFormat.RichText)
    l.setText(html)
    l.adjustSize()
    return l.width()


base = '<span style="color:#6b7392;font-size:11px">图片批量处理器</span>'
ls4 = '<span style="color:#6b7392;font-size:11px;letter-spacing:4px">图片批量处理器</span>'
plain = '<span style="color:#6b7392;font-size:11px">图片批量处理器</span>'
b, ls = w(base), w(ls4)
print("base=%d ls4px=%d supported=%s" % (b, ls, ls > b))
