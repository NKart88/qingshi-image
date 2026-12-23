# -*- coding: utf-8 -*-
r"""W229 取证：看图态悬浮条四钮收进 ⋯ 菜单（方案 A）。

产出（review\w229_shots\）：
- w229-看图-{746,1280,1920}-{浅,深}.png  （新悬浮条：条上只剩看图控件）
- w229-菜单-{浅,深}.png                  （⋯ 菜单单独抓图）
- w229-看图-菜单展开-{浅,深}.png          （窗口 + ⋯ 菜单叠在 ⋯ 钮下方）
用法：C:\Python314\python.exe -X utf8 review\w229_shots.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w229_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)
INI = os.path.join(OUT, "w229_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

files = []
for i in range(6):
    p = os.path.join(SRC, "c%02d.png" % (i + 1))
    if not os.path.exists(p):
        im = Image.new("RGB", (1600, 1000),
                       (34 + i * 16, 74 + i * 7, 148 - i * 6))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 560, 150), fill=(20, 20, 20))
        d.text((18, 30), "W229 DEMO #%02d  1600x1000" % (i + 1),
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


def _to_pil(qimg):
    return Image.frombytes("RGBA", (qimg.width(), qimg.height()),
                           qimg.constBits().tobytes(), "raw", "BGRA")


def _save(pil, name):
    p = os.path.join(OUT, name)
    pil.save(p)
    good = os.path.getsize(p) > 8000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (name, pil.width, pil.height,
                                      os.path.getsize(p),
                                      "OK" if good else "FAIL"))


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme)
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.show()
    _pump(12)
    assert mw.open(files[0]), "打开失败"
    assert mw.wait_loaded(60000), "加载超时"
    _pump(10)
    QTest.qWait(140)
    v = mw.viewer
    for w in (746, 1280, 1920):
        mw.resize(w, 900)
        _pump(12)
        QTest.qWait(100)
        assert mw.width() == w, ("宽度设定失败", w, mw.width())
        v._wake_dock()
        v._dock_timer.stop()
        _pump(4)
        _save(_to_pil(mw.grab().toImage()), "w229-看图-%d-%s.png" % (w, tag))

    # ⋯ 菜单展开（1280 宽）
    mw.resize(1280, 900)
    _pump(10)
    QTest.qWait(100)
    v._wake_dock()
    v._dock_timer.stop()
    _pump(4)
    win_img = _to_pil(mw.grab().toImage())
    menu = v.btn_more.menu()
    btn = v.btn_more
    menu.popup(btn.mapToGlobal(QPoint(0, btn.height())))
    _pump(24)
    mp = _to_pil(menu.grab().toImage())
    _save(mp, "w229-菜单-%s.png" % tag)
    bx, by = btn.mapTo(mw, QPoint(0, 0)).x(), \
        btn.mapTo(mw, QPoint(0, 0)).y() + btn.height()
    comp = Image.new("RGB", (win_img.width, win_img.height), (250, 251, 253))
    comp.paste(win_img.convert("RGB"), (0, 0))
    comp.paste(mp, (bx, by), mp)
    _save(comp, "w229-看图-菜单展开-%s.png" % tag)
    # 菜单文本核对（证据：四钮确实在 ⋯ 里）
    texts = [a.text() for a in menu.actions() if a.text()]
    for t in ("转格式", "压缩…", "打印…"):
        assert t in texts, ("⋯ 菜单缺 %s：%s" % (t, texts))
    menu.close()
    _pump(6)
    mw.close()
    _pump(10)
    print("[W229-%s] 看图三档 + ⋯ 菜单截图 OK" % tag)

print("W229SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
