# -*- coding: utf-8 -*-
r"""W197 取证：裁剪/旋转面板统一 shell（浅/深）——
裁剪无选区（禁用）→ 选 16:9 分段 + 宽 800 高 450 → 主 CTA 启用（#primary 实心 brand）。
用法：C:\Python314\python.exe -X utf8 review\w197_shots.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w197_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)
INI = os.path.join(OUT, "w197_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

p = os.path.join(SRC, "w197-demo.png")
if not os.path.exists(p):
    im = Image.new("RGB", (1600, 1000), (52, 48, 86))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 520, 150), fill=(20, 20, 20))
    d.text((18, 30), "W197 CROP DEMO 1600x1000", fill=(255, 255, 255))
    d.ellipse((980, 120, 1380, 520), fill=(240, 220, 130))
    d.polygon([(160, 860), (760, 380), (1320, 860)], fill=(36, 44, 90))
    im.save(p)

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
    assert mw.open(p), "打开失败"
    assert mw.wait_loaded(60000), "加载超时"
    _pump(16)
    mw.btn_edit.click()
    _pump(20)
    QTest.qWait(160)
    assert mw._mode == "edit", "未进入编辑态"
    page = mw.page
    assert page.btn_apply_crop.objectName() == "primary", \
        ("裁剪 CTA 应为 #primary", page.btn_apply_crop.objectName())
    assert not page.btn_apply_crop.isEnabled(), "裁剪：无选区应禁用"
    shot(mw, "w197-裁剪-无选区-%s.png" % tag)
    seg = [b for _n, _r, b in page._crop_seg_btns if b.text() == "16:9"][0]
    seg.click()
    page.ed_crop_w.setText("800")
    page.ed_crop_w.setFocus()
    page.ed_crop_w.editingFinished.emit()
    _pump(16)
    QTest.qWait(120)
    assert page.btn_apply_crop.isEnabled(), "裁剪：有选区后主按钮应启用"
    assert page.ed_crop_h.text() == "450", \
        ("16:9 × 800 高应为 450", page.ed_crop_h.text())
    shot(mw, "w197-裁剪-有选区-%s.png" % tag)
    # 旋转面板
    page.tools.setCurrentRow(1)
    _pump(16)
    QTest.qWait(120)
    shot(mw, "w197-旋转-%s.png" % tag)
    print("[W197-%s] 裁剪(分段/胶囊/主CTA启用)+旋转 面板 OK" % tag)
    mw.close()
    _pump(10)

print("W197SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
