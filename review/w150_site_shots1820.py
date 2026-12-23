# -*- coding: utf-8 -*-
"""W150 网站素材 · 1820 宽深浅双主题核心页（进程内 QWidget.grab，零桌面背景）。
产出 site_assets\\11-15 系列：空态 / 看图+悬浮条 / 编辑页 / 批量页 / 关于页。
现有 01-05 系列保持不动。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402

OUT = os.path.join(ROOT, "site_assets")
os.makedirs(OUT, exist_ok=True)
IMG = os.path.join(HERE, "_site_demo", "demo1.png")
W, H = 1820, 1024

ok = []


def _pump(n=12):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    path = os.path.join(OUT, name)
    widget.grab().toImage().save(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 8000
    ok.append(good)
    print("[%s] %d bytes %s" % (name, size, "OK" if good else "FAIL"))
    return good


for theme, tag in (("light", "浅色"), ("dark", "深色")):
    assert tm.apply(app, theme), f"apply({theme}) 失败"

    # ---- 空态（看图窗无文件启动 = 第一界面）----
    from editor_ui import MediaWindow  # noqa: E402

    mw = MediaWindow()
    mw.resize(W, H)
    mw.show()
    _pump()
    shot(mw, f"11-空态-{tag}.png")

    # ---- 看图 + 悬浮条（MediaWindow.open 才会翻 stack；v.open 只解数据）----
    v = getattr(mw, "viewer", None)
    assert v is not None, "MediaWindow 无 viewer 属性"
    assert mw.open(IMG), "打开样张失败"
    assert mw.wait_loaded(), "等待图片加载失败"
    _pump(16)
    canvas = getattr(v, "canvas", None)
    if canvas is not None:
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtTest import QTest

        QTest.mouseMove(canvas, canvas.rect().center())
        for et in (QEvent.Type.Enter, QEvent.Type.HoverMove):
            ev = QMouseEvent(et, QPointF(canvas.rect().center()),
                             QPointF(canvas.rect().center()),
                             QPointF(canvas.rect().center()),
                             Qt.MouseButton.NoButton,
                             Qt.MouseButton.NoButton,
                             Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(canvas, ev)
        _pump(10)
    shot(mw, f"12-看图-{tag}.png")

    # ---- 编辑页（set_mode 直达；btn_edit 是 segBtn，点按可能只切选中态）----
    mw.set_mode("edit")
    _pump(14)
    shot(mw, f"13-编辑-{tag}.png")
    mw.close()
    _pump(6)

    # ---- 批量页（MainWindow 空队列磁贴态）----
    from app import MainWindow  # noqa: E402

    win = MainWindow()
    win.resize(W, H)
    win.show()
    _pump()
    shot(win, f"14-批量-{tag}.png")
    win.close()
    _pump(6)

    # ---- 关于页 ----
    import brand  # noqa: E402

    dlg = brand.about_dialog(None)
    dlg.show()
    _pump(10)
    shot(dlg, f"15-关于-{tag}.png")
    dlg.close()
    _pump(4)

print("SITE1820 %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                               sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
