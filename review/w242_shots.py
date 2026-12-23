# -*- coding: utf-8 -*-
r"""W242 取证截图：信息面板增强（卡片/格式/色彩/EXIF/主色调）+ 裁剪横竖比例成对切换。

产出 review\w242_shots\：
  w242-信息面板-{浅,深}.png     看图页打开信息面板（EXIF JPEG）
  w242-裁剪-成对比例-{浅,深}.png  编辑页裁剪面板（3:4 选中）
用法：C:\Python314\python.exe -X utf8 review\w242_shots.py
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
TMP = tempfile.mkdtemp(prefix="w242_shots_")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  os.path.join(TMP, "qs"))
QCoreApplication.setOrganizationName("NkartW242Shots")
QCoreApplication.setApplicationName("NkartW242Shots")

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w242_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)

EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(os.path.join(TMP, "recent.ini"),
                      QSettings.Format.IniFormat))

# —— 造一张带 EXIF/GPS 的彩色演示图（假数据，无真实客户内容）——
jp = os.path.join(SRC, "demo_exif.jpg")
if not os.path.exists(jp):
    im = Image.new("RGB", (1600, 1000), (32, 44, 78))
    dr = ImageDraw.Draw(im)
    for y in range(1000):
        r = int(30 + 120 * (y / 1000))
        g = int(40 + 80 * (1 - y / 1000))
        b = int(90 + 100 * (y / 1000))
        dr.line((0, y, 1600, y), fill=(r, g, b))
    dr.rectangle((0, 0, 620, 150), fill=(18, 18, 24))
    dr.text((24, 36), "W242 DEMO  1600x1000", fill=(255, 255, 255))
    dr.ellipse((900, 80, 1450, 630), fill=(242, 190, 90))
    dr.ellipse((1050, 220, 1300, 470), fill=(230, 110, 80))
    dr.polygon([(100, 900), (650, 330), (1200, 900)], fill=(40, 120, 100))
    dr.rectangle((1180, 640, 1540, 920), fill=(160, 70, 140))
    ex = Image.Exif()
    ex[271] = "NKart"
    ex[272] = "Demo Cam"
    ex[305] = "Stable Diffusion WebUI"
    ifd = ex.get_ifd(0x8769)
    ifd[36867] = "2026:12:23 01:30:00"
    ifd[42036] = "NK 35mm f/1.8"
    ifd[33437] = 2.8
    ifd[33434] = 0.004
    ifd[34855] = 400
    ifd[37386] = 35.0
    gps = ex.get_ifd(0x8825)
    gps[1] = "N"
    gps[2] = (39.0, 54.0, 26.0)
    gps[3] = "E"
    gps[4] = (116.0, 23.0, 29.0)
    im.save(jp, quality=90, exif=ex)

ok = []


def _pump(n=12):
    for _ in range(n):
        app.processEvents()


def _to_pil(qimg):
    return Image.frombytes("RGBA", (qimg.width(), qimg.height()),
                           qimg.constBits().tobytes(), "raw", "BGRA")


def _save(widget, name):
    pil = _to_pil(widget.grab().toImage())
    p = os.path.join(OUT, name)
    pil.save(p)
    good = os.path.getsize(p) > 8000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (name, pil.width, pil.height,
                                      os.path.getsize(p),
                                      "OK" if good else "FAIL"))


for theme, tag in ((tm.LIGHT, "浅"), (tm.DARK, "深")):
    assert tm.apply(app, theme), "切主题失败：%s" % theme
    _pump(6)
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.resize(1280, 860)
    mw.show()
    _pump(12)
    assert mw.open(jp), "打开失败"
    assert mw.wait_loaded(60000), "加载超时"
    _pump(12)
    QTest.qWait(160)
    mw.viewer._wake_dock()
    mw.viewer._dock_timer.stop()
    mw.viewer.btn_info.setChecked(True)
    _pump(10)
    QTest.qWait(120)
    assert mw.viewer.panel.width() == 256
    basic = mw.viewer.panel._lines.text()
    assert "长宽比" in basic and "百万像素" in basic, basic
    assert "拍摄信息" not in basic
    _save(mw, "w242-信息面板-%s.png" % tag)

    # 编辑页裁剪面板：成对比例按钮，选中 3:4
    mw.set_mode("edit")
    _pump(18)
    QTest.qWait(140)
    mw.page.tools.setCurrentRow(0)
    _pump(8)
    pair = [b for l, _r, b in mw.page._crop_pair_btns if l == "3:4"][0]
    pair.click()
    _pump(8)
    cv = mw.page.canvas
    cv.set_crop_rect_size(720, 540)
    mw.page._sync_crop_fields()
    _pump(8)
    assert abs(cv._crop_ratio - 0.75) < 1e-6
    assert pair.isChecked()
    _save(mw, "w242-裁剪-成对比例-%s.png" % tag)
    mw.close()
    _pump(6)

print("W242SHOTS PASS %d/%d" % (sum(ok), len(ok)))
assert all(ok), "存在截图失败"
