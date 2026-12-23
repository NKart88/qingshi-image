# -*- coding: utf-8 -*-
r"""W199 取证：编辑页整页 shell 现状 1280/1920/2558 × 浅/深（6 图）。
用法：C:\Python314\python.exe -X utf8 review\w199_shots.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w199_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)
INI = os.path.join(OUT, "w199_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

p = os.path.join(SRC, "w199-demo.png")
if not os.path.exists(p):
    im = Image.new("RGB", (1600, 1000), (52, 48, 86))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 560, 150), fill=(20, 20, 20))
    d.text((18, 30), "W199 EDIT SHELL 1600x1000", fill=(255, 255, 255))
    d.ellipse((980, 120, 1380, 520), fill=(240, 220, 130))
    d.polygon([(160, 860), (760, 380), (1320, 860)], fill=(36, 44, 90))
    im.save(p)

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
    _pump(14)
    assert mw.open(p), "打开失败"
    assert mw.wait_loaded(60000), "加载超时"
    mw.set_mode("edit")
    _pump(14)
    QTest.qWait(140)
    mw._geom_clamped = True
    page = mw.page
    page.tools.setCurrentRow(2)  # 调色
    _pump(10)
    QTest.qWait(90)
    for w in (1280, 1920, 2558):
        mw.resize(w, 984)
        _pump(14)
        QTest.qWait(120)
        assert mw.width() == w, ("宽度设定失败", w, mw.width())
        for row in (0, 2):
            page.tools.setCurrentRow(row)
            _pump(8)
            QTest.qWait(70)
            propw = page.props.widget(row)
            card_w = page.props_card.width()
            for ch in propw.findChildren(QWidget):
                if not ch.isVisible() or ch.width() <= 1 or ch.height() <= 1:
                    continue
                brc = ch.mapTo(page.props_card, ch.rect().bottomRight())
                assert brc.x() <= card_w, (
                    "%s row%d 越出属性卡 @%d" % (tag, row, w),
                    type(ch).__name__, ch.objectName(), brc.x(), card_w)
        page.tools.setCurrentRow(2)
        _pump(10)
        QTest.qWait(90)
        shot(mw, "w199-编辑-%d-%s.png" % (w, tag))
    print("[W199-%s] 1280/1920/2558 编辑页 shell 截图 OK" % tag)
    mw.close()
    _pump(10)

print("W199SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
