# -*- coding: utf-8 -*-
r"""W259 取证截图（1.4.3 重打 / 样式基线收口）。

产出在 review\w259_shots\（浅/深 × 746/1280/1920）：
  w259-悬浮条-看图-{w}-{tag}.png     看图态悬浮条放大（整条 docker）
  w259-悬浮条-编辑态-{w}-{tag}.png   编辑态整窗（悬浮条隐藏，两态取证）
  w259-底栏-{w}-{tag}.png            编辑底栏整排放大
  w259-信息卡-{w}-{tag}.png          图片信息面板放大（两列 k：v 行）
  w259-顶栏胶囊-{w}-{tag}.png        顶栏主题胶囊 + 关于放大
  w259-关于页-{tag}.png              关于对话框
用法：C:\Python314\python.exe -X utf8 review\w259_shots.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NKART_NO_SETTINGS"] = "1"
os.environ.pop("NKART_THEME", None)

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QCoreApplication, QPoint, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

TMP = tempfile.mkdtemp(prefix="w259_shots_")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  os.path.join(TMP, "qs"))
QCoreApplication.setOrganizationName("NkartW259Shots")
QCoreApplication.setApplicationName("NkartW259Shots")

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402
import brand  # noqa: E402

OUT = os.path.join(HERE, "w259_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)
EXIF_SRC = os.path.join(HERE, "w242_shots", "demo_exif.jpg")

EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(os.path.join(TMP, "recent.ini"),
                      QSettings.Format.IniFormat))

src = os.path.join(SRC, "w259.png")
if not os.path.exists(src):
    im = Image.new("RGB", (1400, 900), (36, 92, 150))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 420, 100), fill=(18, 18, 24))
    d.text((20, 30), "W259 DEMO  1400x900", fill=(255, 255, 255))
    d.ellipse((880, 120, 1280, 520), fill=(242, 220, 130))
    im.save(src)

ok = []


def _pump(n=12):
    for _ in range(n):
        app.processEvents()


def _to_pil(qimg):
    return Image.frombytes("RGBA", (qimg.width(), qimg.height()),
                           qimg.constBits().tobytes(), "raw", "BGRA")


def _save(pil, name):
    p = os.path.join(OUT, name)
    pil.save(p)
    good = os.path.getsize(p) > 2000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (name, pil.width, pil.height,
                                      os.path.getsize(p),
                                      "OK" if good else "FAIL"))


def _crop_zoom(pil, x, y, w, h, scale=2, margin=8, min_px=0):
    x0 = max(0, x - margin)
    y0 = max(0, y - margin)
    x1 = min(pil.width, x + w + margin)
    y1 = min(pil.height, y + h + margin)
    c = pil.crop((x0, y0, x1, y1))
    if min_px > 0:
        scale = max(scale, int(min_px / max(1, c.width)) + 1)
    return c.resize((c.width * scale, c.height * scale), Image.LANCZOS)


for theme, tag in ((tm.LIGHT, "浅"), (tm.DARK, "深")):
    assert tm.apply(app, theme), "切主题失败：%s" % theme
    _pump(6)

    # —— 关于页（每主题一张）——
    dlg = brand.about_dialog()
    dlg.show()
    _pump(12)
    _save(_to_pil(dlg.grab().toImage()).convert("RGB"),
          "w259-关于页-%s.png" % tag)
    dlg.close()
    dlg.deleteLater()
    _pump(4)

    for width in (746, 1280, 1920):
        mw = EU.MediaWindow()
        mw._geom_clamped = True
        mw.resize(width, 900)
        mw.show()
        _pump(12)
        open_src = EXIF_SRC if os.path.exists(EXIF_SRC) else src
        assert mw.open(open_src), "打开失败"
        assert mw.wait_loaded(60000), "加载超时"
        _pump(12)
        QTest.qWait(120)
        v = mw.viewer
        v._wake_dock()
        v._dock_timer.stop()
        _pump(8)

        full = _to_pil(mw.grab().toImage())
        dock = v.float_dock
        dp = dock.mapTo(mw, QPoint(0, 0))
        _save(_crop_zoom(full, dp.x(), dp.y(), dock.width(), dock.height(),
                         2, 8),
              "w259-悬浮条-看图-%d-%s.png" % (width, tag))

        # 顶栏胶囊 + 关于
        pcap = mw.theme_switch.mapTo(mw, QPoint(0, 0))
        pab = mw.btn_about.mapTo(mw, QPoint(0, 0))
        x0 = pcap.x()
        x1 = pab.x() + mw.btn_about.width()
        y0 = max(0, pcap.y() - 4)
        h = (pab.y() + mw.btn_about.height()) - y0
        _save(_crop_zoom(full, x0, y0, x1 - x0, h, 3, 8),
              "w259-顶栏胶囊-%d-%s.png" % (width, tag))

        # 图片信息面板（打开信息卡）
        if not v.btn_info.isChecked():
            v.btn_info.click()
            _pump(12)
        pnl = v.panel
        pp = pnl.mapTo(mw, QPoint(0, 0))
        full_info = _to_pil(mw.grab().toImage())
        _save(_crop_zoom(full_info, pp.x(), pp.y(), pnl.width(),
                         min(pnl.height(), 700), 2, 6),
              "w259-信息卡-%d-%s.png" % (width, tag))
        # 关掉信息面板再进编辑态
        if v.btn_info.isChecked():
            v.btn_info.click()
            _pump(8)

        mw.set_mode("edit")
        _pump(20)
        QTest.qWait(120)
        page = mw.page
        assert v.float_dock is None or not v.float_dock.isVisible(), \
            ("W259：编辑态悬浮条应隐藏", tag, width)
        _save(_to_pil(mw.grab().toImage()),
              "w259-悬浮条-编辑态-%d-%s.png" % (width, tag))
        btns = [page.btn_undo, page.btn_redo, page.btn_compare,
                page.btn_cancel, page.btn_saveas, page.btn_save]
        full2 = _to_pil(mw.grab().toImage())
        pts = [b.mapTo(mw, QPoint(0, 0)) for b in btns]
        x0 = min(p.x() for p in pts)
        y0 = min(p.y() for p in pts)
        x1 = max(p.x() + b.width() for p, b in zip(pts, btns))
        y1 = max(p.y() + b.height() for p, b in zip(pts, btns))
        _save(_crop_zoom(full2, x0, y0, x1 - x0, y1 - y0, 2, 8),
              "w259-底栏-%d-%s.png" % (width, tag))
        mw.close()
        _pump(8)

print("W259SHOTS PASS %d/%d" % (sum(ok), len(ok)))
assert all(ok), "存在截图失败"
