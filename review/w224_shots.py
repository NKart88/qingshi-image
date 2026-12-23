# -*- coding: utf-8 -*-
r"""W224 取证：B 单画布动线（顶栏方案③/胶片条常驻/未保存浮条）
浅/深 × 746/1280/1920 看图+编辑态截图 + 浮条截图。
用法：C:\Python314\python.exe -X utf8 review\w224_shots.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w224_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)
INI = os.path.join(OUT, "w224_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

# 10 张示例图（同一文件夹，胶片条多张可滚）
files = []
for i in range(10):
    p = os.path.join(SRC, "b%02d.png" % (i + 1))
    if not os.path.exists(p):
        im = Image.new("RGB", (1600, 1000),
                       (30 + i * 14, 70 + i * 6, 150 - i * 5))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 560, 150), fill=(20, 20, 20))
        d.text((18, 30), "W224 DEMO #%02d  1600x1000" % (i + 1),
               fill=(255, 255, 255))
        d.ellipse((980, 120, 1380, 520), fill=(240, 220, 130))
        d.polygon([(160, 860), (760, 380), (1320, 860)],
                  fill=(36, 44, 90))
        im.save(p)
    files.append(p)

ok = []


def _pump(n=14):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    path = os.path.join(OUT, name)
    img = widget.grab().toImage()
    img.save(path)
    good = os.path.getsize(path) > 8000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (
        name, img.width(), img.height(), os.path.getsize(path),
        "OK" if good else "FAIL"))


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s) 失败" % theme
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.show()
    _pump(12)
    assert mw.open(files[0]), "打开失败"
    assert mw.wait_loaded(60000), "加载超时"
    _pump(10)
    QTest.qWait(140)
    mw._geom_clamped = True
    for w in (746, 1280, 1920):
        mw.resize(w, 900)
        _pump(12)
        QTest.qWait(100)
        assert mw.width() == w, ("宽度设定失败", w, mw.width())
        shot(mw, "w224-看图-%d-%s.png" % (w, tag))
    mw.resize(1280, 900)
    _pump(10)
    mw.set_mode("edit")
    _pump(12)
    QTest.qWait(120)
    page = mw.page
    page.tools.setCurrentRow(2)   # 调色
    _pump(10)
    QTest.qWait(90)
    for w in (746, 1280, 1920):
        mw.resize(w, 900)
        _pump(12)
        QTest.qWait(100)
        assert mw.width() == w, ("宽度设定失败", w, mw.width())
        shot(mw, "w224-编辑-%d-%s.png" % (w, tag))
    # 脏状态 + 浮条（Ctrl+E 拦截）
    mw.resize(1280, 900)
    _pump(10)
    page.ed.apply("adjust", brightness=20)
    page.canvas.refresh()
    page._sync_history()
    _pump(8)
    QTest.keyClick(mw, Qt.Key.Key_E, Qt.KeyboardModifier.ControlModifier)
    _pump(10)
    QTest.qWait(80)
    assert mw._guard.isVisible(), "浮条应可见"
    shot(mw, "w224-浮条-%s.png" % tag)
    # 收尾：放弃修改回看图
    for b, _cb in list(mw._guard._btns):
        if b.text() == "放弃并退出":
            b.click()
    _pump(8)
    print("[W224-%s] 746/1280/1920 看图+编辑态、浮条截图 OK" % tag)
    mw.close()
    _pump(10)

print("W224SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                               sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
