# -*- coding: utf-8 -*-
"""W121 双主题截图：main（②设置·压缩与格式）+ setup（②设置·高级 PDF 空态）。

产 4 张 1240x900 离屏图（沿 w112 命名）：
    review\\w121_light_main.png / w121_dark_main.png
    review\\w121_light_setup.png / w121_dark_setup.png
NKART_NO_SETTINGS=1，不碰用户设置；结束复原深色、不写注册表。
"""
import os
import sys

os.environ.setdefault("NKART_NO_SETTINGS", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image                                 # noqa: E402
from PySide6.QtWidgets import QApplication            # noqa: E402

import app as appmod                                  # noqa: E402
from design import theme_manager as tm                # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(os.path.dirname(HERE), "_test_gui")
W, H = 1240, 900


def make_src(name, size=(320, 240)):
    p = os.path.join(WORK, name)
    os.makedirs(WORK, exist_ok=True)
    Image.new("RGB", size, (120, 60, 200)).save(p)
    return p


def main():
    qapp = QApplication(sys.argv)
    appmod.apply_global_theme(qapp)
    srcs = [make_src("w121_shot_a.png"), make_src("w121_shot_b.png")]
    fails = []
    try:
        for theme in ("light", "dark"):
            if not tm.apply(qapp, theme):
                fails.append(f"tm.apply({theme})")
                continue
            win = appmod.MainWindow()
            win.resize(W, H)
            win.show()
            qapp.processEvents()
            win.add_paths(srcs)
            qapp.processEvents()
            win._goto_page(1)                 # ②设置
            win.nav.setCurrentRow(0)          # 压缩与格式
            qapp.processEvents()
            win.grab().save(os.path.join(HERE, f"w121_{theme}_main.png"))
            win.nav.setCurrentRow(1)          # 高级 PDF·长图分割（空态）
            qapp.processEvents()
            win.grab().save(os.path.join(HERE, f"w121_{theme}_setup.png"))
            win.close()
            qapp.processEvents()
        print("SHOT_FAILS:", fails)
        print("W121_SHOTS", "PASS" if not fails else "FAIL")
    finally:
        tm.apply(qapp, "dark")                # 复原深色，不持久化


if __name__ == "__main__":
    main()
