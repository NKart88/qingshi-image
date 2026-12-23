# -*- coding: utf-8 -*-
"""W144 VI 一致性：关键界面 前/后 截图（进程内 grab，零桌面渗色）。

用法：python review\\w144_shots.py before|after
产出：review\\w144_{mode}-调色面板.png / -按钮态浅.png / -按钮态深.png / -批量首屏.png
按钮态用 WA_UnderMouse+polish 强制 :hover、setDown 强制 :pressed，
让前后图能直接对比状态色（P0/P1 改的正是这些）。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

MODE = sys.argv[1] if len(sys.argv) > 1 else "before"
assert MODE in ("before", "after"), MODE

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
OUT = HERE
IMG = os.path.join(ROOT, "pi_test", "ocr_sample.png")
ok = []


def _pump(n=12):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    path = os.path.join(OUT, "w144_%s-%s.png" % (MODE, name))
    widget.grab().toImage().save(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 8000
    ok.append(good)
    print("[%s] %d bytes %s" % (os.path.basename(path), size, "OK" if good else "FAIL"))
    return good


def force_hover(btn):
    btn.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, True)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


def force_normal(btn):
    btn.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, False)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


# ---- 1/2 按钮状态色 swatch（浅/深各一）：P0 secondary + P1 通用/ghost ----
def swatch(theme, name):
    assert tm.apply(app, theme), "apply(%s)" % theme
    w = QWidget()
    w.setFixedSize(760, 300)
    lay = QVBoxLayout(w)
    lay.setContentsMargins(24, 24, 24, 24)
    lay.setSpacing(16)

    def row(label, build):
        r = QHBoxLayout()
        r.setSpacing(12)
        r.addWidget(QLabel(label), 0, Qt.AlignmentFlag.AlignVCenter)
        build(r)
        lay.addLayout(r)

    def mk(txt, obj, state):
        b = QPushButton(txt)
        if obj:
            b.setObjectName(obj)
        if state == "hover":
            force_hover(b)
        elif state == "press":
            b.setDown(True)
        return b

    for state, sname in (("normal", "常态"), ("hover", "悬停"), ("press", "按下")):
        r = QHBoxLayout()
        r.setSpacing(12)
        r.addWidget(QLabel(sname), 0, Qt.AlignmentFlag.AlignVCenter)
        r.addWidget(mk("查看 / 编辑", "secondary", state))
        r.addWidget(mk("通用按钮", None, state))
        r.addWidget(mk("上一步", "ghost", state))
        r.addWidget(mk("主按钮", "primary", state))
        r.addStretch(1)
        lay.addLayout(r)
    lay.addStretch(1)
    w.show()
    _pump(8)
    shot(w, "按钮态%s" % ("浅" if theme == "light" else "深"))
    w.close()
    _pump(4)


swatch("light", "light")
swatch("dark", "dark")

# ---- 3 调色面板（编辑页属性栏第 3 行）----
assert tm.apply(app, "light"), "apply(light)"
import editor_ui as EU  # noqa: E402

mw = EU.MediaWindow(IMG)
mw.resize(1280, 860)
mw.show()
mw.set_mode("edit")
page, props = mw.page, mw.page.props
page.tools.setCurrentRow(2)
props.setCurrentIndex(2)
_pump(16)
shot(props, "调色面板")
mw.close()
_pump(6)

# ---- 4 批量首屏（MainWindow 空态：磁贴/ghost/primary）----
from app import MainWindow  # noqa: E402

win = MainWindow()
win.resize(1280, 860)
win.show()
_pump(12)
shot(win, "批量首屏")
win.close()
_pump(6)

print("W144_SHOTS %s %s (%d/%d)" % (
    MODE.upper(), "PASS" if all(ok) else "FAIL", sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
