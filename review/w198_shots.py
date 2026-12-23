# -*- coding: utf-8 -*-
r"""W198 取证：746 真宽（与用户实拍 746×984 同视角）逐面板截图 + 越界断言。
浅/深 × 8 面板（裁剪/旋转/调色/画笔/马赛克/模糊/文字/形状）= 16 张；
另加 1280/1920 宽 × 调色/裁剪 各 1 张（浅）。
用法：C:\Python314\python.exe -X utf8 review\w198_shots.py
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

OUT = os.path.join(HERE, "w198_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)
INI = os.path.join(OUT, "w198_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

p = os.path.join(SRC, "w198-demo.png")
if not os.path.exists(p):
    im = Image.new("RGB", (1600, 1000), (52, 48, 86))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 520, 150), fill=(20, 20, 20))
    d.text((18, 30), "W198 NARROW 746x984", fill=(255, 255, 255))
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


def _assert_no_clip(mw, page, row, panel_name, w, tag):
    propw = page.props.widget(row)
    assert propw is not None and propw.isVisible(), (tag, panel_name)
    card_w = page.props_card.width()
    for ch in propw.findChildren(QWidget):
        if not ch.isVisible() or ch.width() <= 1 or ch.height() <= 1:
            continue
        brc = ch.mapTo(page.props_card, ch.rect().bottomRight())
        assert brc.x() <= card_w, (
            "%s %s 控件越出属性卡 @%d" % (tag, panel_name, w),
            type(ch).__name__, ch.objectName(), brc.x(), card_w)
        brw = ch.mapTo(mw, ch.rect().bottomRight())
        assert brw.x() <= mw.width(), (
            "%s %s 控件越出窗口 @%d" % (tag, panel_name, w),
            type(ch).__name__, ch.objectName(), brw.x(), mw.width())


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s) 失败" % theme
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.resize(746, 984)
    mw.show()
    _pump(14)
    assert mw.open(p), "打开失败"
    assert mw.wait_loaded(60000), "加载超时"
    mw.set_mode("edit")
    _pump(14)
    QTest.qWait(140)
    mw._geom_clamped = True
    mw.resize(746, 984)
    _pump(14)
    QTest.qWait(120)
    assert mw.width() == 746, ("窗口未到 746 真宽", mw.width())
    assert mw.minimumWidth() <= 746, ("最小宽应 ≤746", mw.minimumWidth())
    page = mw.page
    for row, (tid, pname) in enumerate(EU.TOOLS):
        page.tools.setCurrentRow(row)
        _pump(10)
        QTest.qWait(90)
        _assert_no_clip(mw, page, row, pname, 746, tag)
        shot(mw, "w198-746-%s-%s.png" % (pname, tag))
    page.tools.setCurrentRow(2)
    _pump(10)
    QTest.qWait(90)
    shot(mw, "w198-746-调色-预览-%s.png" % tag)  # 末张留 746 调色
    print("[W198-%s] 746 真宽 8 面板无越界 OK" % tag)
    mw.close()
    _pump(10)

# 1280 / 1920（浅）：调色 + 裁剪
assert tm.apply(app, "light"), "apply(light) 失败"
mw = EU.MediaWindow()
mw._geom_clamped = True
mw.show()
_pump(12)
assert mw.open(p) and mw.wait_loaded(60000), "打开失败"
mw.set_mode("edit")
_pump(12)
mw._geom_clamped = True
for w in (1280, 1920):
    mw.resize(w, 984)
    _pump(12)
    QTest.qWait(120)
    assert mw.width() == w, ("宽度设定失败", w, mw.width())
    for row in (0, 2):
        pname = EU.TOOLS[row][1]
        mw.page.tools.setCurrentRow(row)
        _pump(10)
        QTest.qWait(90)
        _assert_no_clip(mw, mw.page, row, pname, w, "浅")
        shot(mw, "w198-%d-%s-浅.png" % (w, pname))
mw.close()
_pump(10)

print("W198SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
