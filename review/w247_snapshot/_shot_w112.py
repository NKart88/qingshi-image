# -*- coding: utf-8 -*-
"""W112 截图：步骤②设置页浅色/深色整窗，供真机视觉验收。

用法：python _shot_w112.py <light|dark> <输出png>
基线（before）与改后（after）共用本脚本，只换输出路径。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
theme = sys.argv[1] if len(sys.argv) > 1 else "light"
os.environ["NKART_THEME"] = theme
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase, QFont
from PIL import Image

import os.path as osp

HERE = osp.dirname(osp.abspath(__file__))
OUT = sys.argv[2] if len(sys.argv) > 2 else osp.join(
    HERE, "review", f"w112_{theme}.png")


def make_src(name, size=(1200, 900), color=(40, 90, 170)):
    p = osp.join(HERE, "_shot", name)
    im = Image.new("RGB", size, color)
    for i in range(0, size[0], 60):
        for j in range(0, size[1], 60):
            im.putpixel((i, j), (255, 255, 255))
    im.save(p)
    return p


def main():
    app = QApplication(sys.argv)
    for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        fp = osp.join(r"C:\Windows\Fonts", fn)
        if osp.exists(fp):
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

    # 步骤②设置页（默认类目=压缩与格式）
    win._goto_page(1)
    win.resize(1240, 900)
    win.show()
    app.processEvents()
    pm = win.grab()
    os.makedirs(osp.dirname(OUT), exist_ok=True)
    pm.save(OUT)
    print("saved:", OUT, "theme=", theme)

    # 第二类目（高级 PDF·长图分割）
    if len(sys.argv) > 3:
        win.nav.setCurrentRow(1)
        app.processEvents()
        out2 = sys.argv[3]
        win.grab().save(out2)
        print("saved:", out2)

    win.close()
    print("done")


if __name__ == "__main__":
    main()
