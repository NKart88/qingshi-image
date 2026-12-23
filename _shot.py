# -*- coding: utf-8 -*-
"""离屏截图：把新界面渲染成 PNG 供人工核对视觉效果。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# 截图脚本只看界面，不读写本机持久化设置：否则它演示用的旋转 90°、
# 裁剪边距会被写进注册表，反过来污染真实运行与 test_gui 的用例。
os.environ.setdefault("NKART_NO_SETTINGS", "1")
# W92 双主题：演示截图沿用旧现实=深色（与历史截图同款，几何可比）。
os.environ.setdefault("NKART_THEME", "dark")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

from PIL import Image
import core

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_shot")
os.makedirs(OUT, exist_ok=True)


def make_src(name, size=(1200, 900), color=(40, 90, 170)):
    from PIL import Image as PILImage
    p = os.path.join(OUT, name)
    im = PILImage.new("RGB", size, color)
    for i in range(0, size[0], 60):
        for j in range(0, size[1], 60):
            im.putpixel((i, j), (255, 255, 255))
    im.save(p)
    return p


def shot(win, name):
    win.resize(1240, 900)
    win.show()
    app = QApplication.instance()
    app.processEvents()
    pm = win.grab()
    path = os.path.join(OUT, name)
    pm.save(path)
    print("saved:", path)
    return path


def main():
    app = QApplication(sys.argv)
    # 与 app.main() 同源：先装中文字体，再挂全局 theme（design/theme.qss）。
    # 旧版 _shot.py 漏了这两步，截出来的是无样式的 Qt Fusion 浅色默认，
    # 跟用户真实看到的不是一回事——视觉评审必须以渲染后的真实界面为准。
    from PySide6.QtGui import QFontDatabase, QFont
    for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        fp = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(fp):
            try:
                QFontDatabase.addApplicationFont(fp)
            except Exception:
                pass
    fams = set(QFontDatabase.families())
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "DengXian"):
        if name in fams:
            app.setFont(QFont(name))
            break
    from app import MainWindow, apply_global_theme
    apply_global_theme(app)

    win = MainWindow()

    srcs = [make_src("a.png", (1200, 900)), make_src("b.jpg", (1600, 1200))]
    win.add_paths(srcs)

    # W80：原「设定变换展示示意图」段删除（变换 UI 与示意图已随分类删除）

    shot(win, "ui_main.png")

    # 目标体积模式
    win.chk_target_size.setChecked(True)
    win.chk_fix_size.setChecked(True)
    win.spin_width.setValue(1600)
    win.spin_height.setValue(1200)
    shot(win, "ui_target.png")

    win.close()
    print("done")


if __name__ == "__main__":
    main()
