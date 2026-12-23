# -*- coding: utf-8 -*-
"""一次性探针：1366×768 下哪个 QScrollArea 的内容比视口宽（F3 定位用）。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")

from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402
from PySide6.QtCore import QSize  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import MainWindow  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.resize(1366, 768)
    win.show()
    app.processEvents()
    print("window:", win.size().width(), "x", win.size().height())

    # ---- 复现 _w14_check 的 F3 前置状态：选预设 + 存自定义预设 ----
    win.add_paths([os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "_test", "_fit_src_43_800x600.png")])
    act = None
    for a in win.btn_platform.menu().actions():
        if a.data() == "amazon_main_2000":
            act = a
            break
    if act is None and win.btn_platform.menu().actions():
        act = win.btn_platform.menu().actions()[0]
    if act is not None:
        act.setChecked(True)
        win._on_platform_action(act.data() or "")
    win._custom["custom_probe"] = {
        "format": "jpeg", "width": 1234, "height": 567, "max_bytes": 2 * 1024 * 1024,
        "min_edge": 0, "white_bg": True, "tip": "t", "source": "", "updated": "2026-12-13",
        "scene": "", "platform": "通用",
    }
    win._rebuild_platform_menu()
    app.processEvents()

    bad = 0
    for sa in win.findChildren(QScrollArea):
        vp = sa.viewport()
        w = sa.widget()
        if w is None:
            continue
        vw, vh = vp.width(), vp.height()
        ww, wh = w.width(), w.height()
        chain = []
        p = sa.parent()
        while p is not None and len(chain) < 5:
            chain.append(f"{p.__class__.__name__}({getattr(p, 'objectName', lambda: '')()})")
            p = p.parent()
        flag = "OVER" if ww > vw or wh > vh else "ok  "
        if flag == "OVER":
            bad += 1
        print(f"  {flag} sa={sa.objectName() or '-'} vp={vw}x{vh} widget={ww}x{wh} "
              f"hpol={sa.horizontalScrollBarPolicy()} vpol={sa.verticalScrollBarPolicy()} "
              f"widgetResizable={sa.widgetResizable()} :: {' < '.join(chain)}")
    print("overflow count:", bad)

    # ---- 找撑宽的元凶：右栏 scroll 内最小宽度 > 视口的子控件 ----
    for sa in win.findChildren(QScrollArea):
        w = sa.widget()
        if w is None:
            continue
        vw = sa.viewport().width()
        print(f"-- children with minimumSizeHint width > {vw} --")
        for c in w.findChildren(object.__class__) if False else w.findChildren(
                __import__("PySide6.QtWidgets", fromlist=["QWidget"]).QWidget):
            msw = c.minimumSizeHint().width()
            if msw > vw:
                txt = ""
                if hasattr(c, "text"):
                    try:
                        txt = repr(c.text())[:60]
                    except Exception:
                        txt = ""
                print(f"   {c.__class__.__name__}({c.objectName() or '-'}) minW={msw} {txt}")
        print(f"   [self] {w.__class__.__name__} minW={w.minimumSizeHint().width()} "
              f"sizeHint={w.sizeHint().width()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
