# -*- coding: utf-8 -*-
"""W187 关于页优化 验证截图 + 断言（浅/深）。

进程内 grab 零桌面渗色；产出 review\\w187_after-关于页-浅.png / -深.png。
用法：C:\\Python314\\python.exe -X utf8 review\\w187_shots.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtWidgets import (QApplication, QLabel, QPushButton)  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import brand  # noqa: E402

OUT = HERE
ok = []


def _pump(n=16):
    for _ in range(n):
        app.processEvents()


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s)" % theme
    dlg = brand.about_dialog(None)
    dlg.show()
    _pump(16)
    img = dlg.grab().toImage()
    path = os.path.join(OUT, "w187_after-关于页-%s.png" % tag)
    img.save(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 2000
    ok.append(good)
    print("[%s] %d bytes %s  dialog=%dx%d" % (
        os.path.basename(path), size, "OK" if good else "FAIL",
        dlg.width(), dlg.height()))

    # ---- 断言：尺寸 420 宽；客户区高 + 原生标题栏 34 ≈ 452（实测 ~457）----
    assert dlg.width() == 420, dlg.width()
    assert 412 <= dlg.height() <= 440, dlg.height()

    # 版本胶囊：只写 v1.4.0、26 高
    vers = dlg.findChildren(QLabel, "aboutVer")
    assert len(vers) == 1, len(vers)
    ver = vers[0]
    assert ver.text() == "v" + brand.VERSION, ver.text()
    assert ver.height() == 26, ver.height()
    assert "轻识" not in ver.text()

    # lockup 136×176 且是 pixmap（非文本退化）
    lock = dlg.findChild(QLabel, "aboutLockup")
    assert lock is not None and not lock.pixmap().isNull()
    assert lock.height() == 176, lock.height()
    assert (lock.pixmap().width(), lock.pixmap().height()) == (136, 176), \
        (lock.pixmap().width(), lock.pixmap().height())

    # 不再有「轻识 v1.4.0」文本行：所有 QLabel 文本均不含「轻识」
    for lb in dlg.findChildren(QLabel):
        assert "轻识" not in lb.text(), ("残留文本", lb.text())
    assert dlg.findChild(QLabel, "aboutName") is None

    # 链接：两个 QPushButton#aboutLink，26 高，无富文本
    links = dlg.findChildren(QPushButton, "aboutLink")
    assert len(links) == 2, len(links)
    texts = sorted(b.text() for b in links)
    assert texts == sorted([brand.EMAIL, brand.URL]), texts
    for b in links:
        assert b.height() == 26, b.height()
        assert b.isFlat()
        assert b.focusPolicy() == Qt.FocusPolicy.TabFocus

    # 底栏：© NK 左 + 知道了 88×36 默认钮
    cp = dlg.findChild(QLabel, "aboutCopy")
    assert cp is not None and cp.text() == brand.COPYRIGHT, cp and cp.text()
    btn = dlg.findChild(QPushButton, "aboutClose")
    assert btn is not None and (btn.width(), btn.height()) == (88, 36), \
        btn and (btn.width(), btn.height())
    assert btn.isDefault()
    assert btn.text() == "知道了"

    # 标题栏文案未动
    assert dlg.windowTitle() == "关于 " + brand.PRODUCT_NAME

    # 水平关系：© NK 在左、知道了在右，且底栏同一行
    p_cp = cp.mapTo(dlg, cp.rect().topLeft())
    p_ok = btn.mapTo(dlg, btn.rect().topLeft())
    assert p_cp.x() < p_ok.x()
    assert abs(p_cp.y() - p_ok.y()) <= 12, (p_cp.y(), p_ok.y())

    dlg.close()
    dlg = None
    _pump(6)

print("W187_SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                 sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
