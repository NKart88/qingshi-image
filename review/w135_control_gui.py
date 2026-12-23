# -*- coding: utf-8 -*-
"""W135 控制组：验证「隐藏桌面 + CreateProcess(lpDesktop) + 环境变量重定向」这条启动路径本身可用。

窗口标题固定为 W135-CONTROL，便于父脚本在隐藏桌面上枚举定位；20 秒后自动退出。
"""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

app = QApplication(sys.argv)
win = QWidget()
win.setWindowTitle("W135-CONTROL")
lay = QVBoxLayout(win)
lay.addWidget(QLabel("hidden desktop control window"))
win.resize(420, 260)
win.show()
QTimer.singleShot(20000, app.quit)
sys.exit(app.exec())
