# -*- coding: utf-8 -*-
r"""W196 取证：10 张列表点第 7 张 → 点「编辑」= 当前第 7 张（浅/深各一张）。
用法：C:\Python314\python.exe -X utf8 review\w196_shots.py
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

OUT = os.path.join(HERE, "w196_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)
INI = os.path.join(OUT, "w196_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

files = []
for i in range(10):
    p = os.path.join(SRC, "img%02d.png" % (i + 1))
    if not os.path.exists(p):
        im = Image.new("RGB", (420, 300), (60 + i * 14, 110 + i * 6, 160))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 200, 46), fill=(20, 20, 20))
        d.text((10, 12), "IMG #%02d" % (i + 1), fill=(255, 255, 255))
        im.save(p)
    files.append(p)

ok = []


def _pump(n=16):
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
    mw.resize(1820, 1024)
    mw.show()
    _pump(18)
    assert mw.open(files[0]), "打开首图失败"
    assert mw.wait_loaded(60000), "等待首图加载失败"
    _pump(16)
    strip = mw.viewer.strip
    assert strip.set_directory(files[0]) == 10, "胶片条目录数量不符"
    _pump(16)
    QTest.qWait(120)
    # 点第 7 张缩略图
    QTest.mouseClick(strip._labels[6], Qt.MouseButton.LeftButton)
    assert mw.wait_loaded(60000), "点第 7 张后打开超时"
    _pump(16)
    QTest.qWait(140)
    assert strip.current_index == 6, ("索引不符", strip.current_index)
    assert os.path.abspath(mw.path) == os.path.abspath(files[6]), \
        ("主图未同步到第 7 张", mw.path)
    # 点顶栏「编辑」分段
    mw.btn_edit.click()
    _pump(20)
    QTest.qWait(160)
    assert mw._mode == "edit", "未进入编辑态"
    assert os.path.abspath(mw.page.ed.path) == os.path.abspath(files[6]), \
        ("W196：编辑页应为第 7 张", mw.page.ed.path)
    shot(mw, "w196-编辑-第7张-%s.png" % tag)
    print("[W196-%s] 第 7 张 → 编辑页=当前图 OK" % tag)
    mw.close()
    _pump(10)

print("W196SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
