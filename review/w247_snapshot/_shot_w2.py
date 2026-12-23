# -*- coding: utf-8 -*-
"""W2 界面重构的离屏截图：简单模式 / 高级模式 / 格式门禁。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtGui import QFontDatabase  # noqa: E402
from PIL import Image  # noqa: E402

import core  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_shot")
os.makedirs(OUT, exist_ok=True)


def make_src(name, size=(1200, 900), color=(40, 90, 170)):
    p = os.path.join(OUT, name)
    im = Image.new("RGB", size, color)
    for i in range(0, size[0], 60):
        for j in range(0, size[1], 60):
            im.putpixel((i, j), (255, 255, 255))
    im.save(p)
    return p


def shot(app, win, name):
    win.resize(1240, 900)
    win.show()
    app.processEvents()
    path = os.path.join(OUT, name)
    win.grab().save(path)
    print("saved:", path)


def main():
    app = QApplication(sys.argv)
    for f in ("msyh.ttc", "msyhbd.ttc"):
        QFontDatabase.addApplicationFont(os.path.join(r"C:\Windows\Fonts", f))
    from app import MainWindow

    win = MainWindow()
    win.add_paths([make_src("a.png", (1200, 900)), make_src("b.jpg", (1600, 1200))])

    # 1) 默认简单模式 + 勾上「压到指定大小」
    win.chk_target_size.setChecked(True)
    win.spin_target_mb.setValue(9.00)
    shot(app, win, "w2_simple.png")

    # 2) 高级模式：全部控件 + 预设按钮
    win.cmb_mode.setCurrentIndex(1)
    win.chk_fix_size.setChecked(True)
    win.spin_width.setValue(1600)
    win.spin_height.setValue(1200)
    shot(app, win, "w2_advanced.png")

    # 3) 格式门禁：模拟本机没有 ffmpeg，选中 JPEG XL
    real = core.find_ffmpeg
    core.find_ffmpeg = lambda *a, **k: None
    try:
        win.cmb_format.setCurrentIndex(win.cmb_format.findData("jxl"))
        shot(app, win, "w2_gate.png")
    finally:
        core.find_ffmpeg = real

    win.close()
    print("done")


if __name__ == "__main__":
    main()
