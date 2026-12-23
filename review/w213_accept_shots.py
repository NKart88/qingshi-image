# -*- coding: utf-8 -*-
r"""W213 界面验收单取证：进程内 QWidget.grab（禁真实鼠标键盘）。

产出 review\w213_shots\：
- 浅/深 × 8 个编辑页面板（裁剪/旋转/调色/画笔/马赛克/模糊/文字/形状）
- 浅色 调色/文字 面板在 746/1280/1920 三档窗口宽度下的数值列可见性
用法：C:\Python314\python.exe -X utf8 review\w213_accept_shots.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w213_shots")
os.makedirs(OUT, exist_ok=True)
DEMO = os.path.join(HERE, "_site_demo")
IMG = os.path.join(DEMO, "demo1.png")
INI = os.path.join(OUT, "w213_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

PANELS = [
    (0, "裁剪"), (1, "旋转"), (2, "调色"), (3, "画笔"),
    (4, "马赛克"), (5, "模糊"), (6, "文字"), (7, "形状"),
]
ok = []


def _pump(n=14):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    path = os.path.join(OUT, name)
    img = widget.grab().toImage()
    img.save(path)
    good = os.path.getsize(path) > 6000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (
        name, img.width(), img.height(), os.path.getsize(path),
        "OK" if good else "FAIL"))


def _new_media(w, h):
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.resize(w, h)
    mw.show()
    _pump(18)
    assert mw.open(IMG), "打开样张失败"
    assert mw.wait_loaded(), "等待图片加载失败"
    _pump(16)
    return mw


def _select_tool(mw, row):
    page = mw.page
    page.tools.setCurrentRow(row)
    page.props.setCurrentIndex(row)
    _pump(14)


def _fill_values(mw, row):
    page = mw.page
    if row == 2:
        for key, val in (("brightness", 38), ("contrast", -22),
                         ("highlights", -10), ("saturation", 15)):
            s = page.adj_sliders.get(key)
            if s is not None:
                s.setValue(val)
    elif row == 3:
        page.spn_brush.setValue(36)
    _pump(10)


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s) 失败" % theme
    for row, name in PANELS:
        mw = _new_media(1820, 1024)
        mw.set_mode("edit")
        _pump(12)
        _select_tool(mw, row)
        _fill_values(mw, row)
        shot(mw, "panel-%02d-%s-%s.png" % (row + 1, name, tag))
        mw.close()
        _pump(8)

# 三档窗口宽度（浅色）：调色/文字 数值列完整可见
assert tm.apply(app, "light")
for w, h in ((746, 900), (1280, 900), (1920, 1080)):
    for row, name in ((2, "调色"), (6, "文字")):
        mw = _new_media(w, h)
        mw.set_mode("edit")
        _pump(12)
        _select_tool(mw, row)
        _fill_values(mw, row)
        shot(mw, "width-%d-%s.png" % (w, name))
        mw.close()
        _pump(8)

print("W213SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
