# -*- coding: utf-8 -*-
"""W100 离屏自检截图：锁比例 + 原图尺寸行在浅色/深色主题下的外观。

用法：NKART_THEME=light python _shot_w100.py   （或 dark）
输出：review\\w100_{theme}.png（image-tool\\review 下）
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
# 主题由命令行环境决定（NKART_THEME），缺省 light（新用户缺省主题）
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
    # 两张不同尺寸/比例的图 → 触发「另有 1 张不同尺寸」与「不拉伸」提示
    srcs = [make_src("w100_a.png", (1200, 900)),
            make_src("w100_b.png", (600, 600))]
    win.add_paths(srcs)
    # 指定输出分辨率 + 锁比例（默认开）→ 自动补全原图尺寸、输出提示可见
    win.chk_fix_size.setChecked(True)

    # 切步骤②设置页 →切「高级模式」（dim_row 在 _adv_wrap 内，简单模式整块隐藏）
    win.wizard.setCurrentIndex(1)
    for i in range(win.cmb_mode.count()):
        if win.cmb_mode.itemData(i) in (False, "false", 0):
            win.cmb_mode.setCurrentIndex(i)
            break
    w = win.chk_fix_size
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QStackedWidget) and p is not win.wizard:
            for i in range(p.count()):
                page = p.widget(i)
                if page is not None and page.isAncestorOf(w):
                    p.setCurrentIndex(i)
                    break
        p = p.parentWidget()
    win.resize(1240, 900)
    win.show()
    # 先跑一轮布局，再把「输出提示」行（info 行两标签中更靠下者）滚进可视区
    for _ in range(3):
        app.processEvents()
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QScrollArea):
            p.ensureWidgetVisible(win.lbl_dim_out, 0, 24)
            break
        p = p.parentWidget()
    for _ in range(5):
        app.processEvents()
    p = w.parentWidget()
    while p is not None:
        if isinstance(p, QScrollArea):
            p.ensureWidgetVisible(win.lbl_dim_out, 0, 24)
            break
        p = p.parentWidget()
    for _ in range(3):
        app.processEvents()

    out = os.path.join(OUT_DIR, f"w100_{THEME}.png")
    pm = win.grab()
    pm.save(out)
    print("SHOT =", out, pm.width(), "x", pm.height())
    print("src_size =", win.lbl_src_size.text())
    print("dim_out =", win.lbl_dim_out.text())
    print("lock =", win.chk_lock_ratio.isChecked(),
          "dims =", win.spin_width.value(), "x", win.spin_height.value())
    win.close()


if __name__ == "__main__":
    main()
