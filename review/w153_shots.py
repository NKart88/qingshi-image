# -*- coding: utf-8 -*-
"""W153 批量页真机截图：浅/深双主题 + 简单|高级分段两态（1920×1080 ≥1820 宽）。

用法：python review\\w153_shots.py [out_dir]
输出：batch_light.png / batch_dark.png / batch_light_adv.png（高级态）
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SAMPLE = os.path.join(ROOT, "design", "wireframes", "nkart-icon.png")


def main() -> int:
    out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "w153_shots")
    os.makedirs(out_dir, exist_ok=True)

    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QFont, QFontDatabase
    import app as appmod
    from design import theme_manager as tm

    a = QApplication(sys.argv[:1])
    for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        fp = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(fp):
            try:
                QFontDatabase.addApplicationFont(fp)
            except Exception:
                pass
    fams = list(QFontDatabase.families())
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Segoe UI"):
        if name in fams:
            a.setFont(QFont(name))
            break

    tm.apply(a, "light")
    appmod.apply_global_theme(a)
    win = appmod.MainWindow()
    win.resize(1920, 1080)
    win.show()
    win.add_paths([SAMPLE])
    win._goto_page(1)          # 步骤②设置页（三卡所在）
    for _ in range(8):
        a.processEvents()

    def snap(name: str) -> None:
        for _ in range(4):
            a.processEvents()
        img = win.grab().toImage()
        p = os.path.join(out_dir, name)
        img.save(p)
        print("saved", p, img.width(), "x", img.height())

    # 1) 浅色 · 简单模式（默认）
    snap("batch_light.png")
    # 2) 浅色 · 高级模式（简单|高级分段第二态）
    win.seg_mode[1].click()
    for _ in range(6):
        a.processEvents()
    snap("batch_light_adv.png")
    win.seg_mode[0].click()
    for _ in range(4):
        a.processEvents()
    # 3) 深色 · 简单模式
    assert tm.apply(a, "dark"), "apply(dark) 失败"
    for _ in range(6):
        a.processEvents()
    snap("batch_dark.png")
    # 4) 深色 · 高级（补一态，验收双主题下的分段选中色）
    win.seg_mode[1].click()
    for _ in range(6):
        a.processEvents()
    snap("batch_dark_adv.png")

    win.close()
    print("SHOTS_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
