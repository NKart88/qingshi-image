# -*- coding: utf-8 -*-
"""W105 离屏自检截图：步骤①（摘要行/底部输出栏/按钮主次）+ 步骤②（导航/卡片/阴影）。

用法：NKART_THEME=light python _shot_w105.py   （或 dark）
输出：review\\w105_{page}_{theme}.png
核对点：⑧a 摘要行仅一处链接 · ⑧b 导航图标可见 · ⑧c 卡片阴影层次 ·
        ⑧d 上一步 ghost/下一步 primary · ⑦ 底部输出栏 · ⑥ 改名与副标题
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
THEME = os.environ.get("NKART_THEME", "light")
os.environ["NKART_THEME"] = THEME
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication, QStackedWidget, QScrollArea  # noqa: E402
from PySide6.QtGui import QFontDatabase, QFont  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "review")
os.makedirs(OUT_DIR, exist_ok=True)
WORK = os.path.join(HERE, "_shot")
os.makedirs(WORK, exist_ok=True)


def make_src(name, size):
    p = os.path.join(WORK, name)
    im = Image.new("RGB", size, (40, 90, 170))
    for i in range(0, size[0], 60):
        for j in range(0, size[1], 60):
            im.putpixel((i, j), (255, 255, 255))
    im.save(p)
    return p


def _scroll_to(win, widget):
    p = widget.parentWidget()
    while p is not None:
        if isinstance(p, QScrollArea):
            p.ensureWidgetVisible(widget, 0, 24)
            break
        p = p.parentWidget()


def main():
    app = QApplication(sys.argv)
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
    ok = apply_global_theme(app)
    print("theme =", THEME, "apply_global_theme =", ok)

    win = MainWindow()
    srcs = [make_src("w105_a.png", (1200, 900)),
            make_src("w105_b.png", (600, 600))]
    win.add_paths(srcs)
    win.resize(1240, 900)
    win.show()
    for _ in range(6):
        app.processEvents()

    # --- 步骤①：摘要行（⑧a）+ 底部输出栏（⑦）+ 按钮主次（⑧d） ---
    out1 = os.path.join(OUT_DIR, f"w105_p1_{THEME}.png")
    win.grab().save(out1)
    print("SHOT1 =", out1)

    # --- W107⑨：⋯ 溢出菜单弹出态（黑底暗字修复核对） ---
    from PySide6.QtCore import QPoint
    menu = win.btn_more.menu()
    win._refresh_theme_action()
    menu.popup(win.btn_more.mapToGlobal(QPoint(0, win.btn_more.height())))
    for _ in range(6):
        app.processEvents()
    outm = os.path.join(OUT_DIR, f"w105_menu_{THEME}.png")
    menu.grab().save(outm)
    print("SHOT_MENU =", outm, "text =", win.act_theme.text())
    menu.hide()

    # --- 步骤②：导航 2 类（⑦）+ 图标（⑧b）+ 卡片阴影（⑧c） ---
    win._goto_page(1)          # 走真实路径：步骤条高亮与「上一步」随之更新
    for i in range(win.cmb_mode.count()):
        if win.cmb_mode.itemData(i) in (False, "false", 0):
            win.cmb_mode.setCurrentIndex(i)
            break
    win.resize(1240, 900)
    for _ in range(6):
        app.processEvents()
    if hasattr(win, "chk_fix_size"):
        _scroll_to(win, win.chk_fix_size)
        for _ in range(3):
            app.processEvents()
    out2 = os.path.join(OUT_DIR, f"w105_p2_{THEME}.png")
    win.grab().save(out2)
    print("SHOT2 =", out2)
    print("nav =", [win.nav.item(i).text().split("\n")[0]
                    for i in range(win.nav.count())])
    win.close()


if __name__ == "__main__":
    main()
